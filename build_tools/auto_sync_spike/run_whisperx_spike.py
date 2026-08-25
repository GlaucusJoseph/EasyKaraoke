#!/usr/bin/env python3
"""Spike: WhisperX forced align of fixed user lyrics (no ASR as text truth).

Run with the spike venv:
  build_tools/auto_sync_spike/.venv_spike/Scripts/python \\
    build_tools/auto_sync_spike/run_whisperx_spike.py

Modes:
  oracle  – segment windows from fixture phrase refs (upper bound of align quality)
  naive   – equal-split windows across audio duration (product-like, no ASR)
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path
from types import SimpleNamespace

SPIKE_DIR = Path(__file__).resolve().parent
REPO_ROOT = SPIKE_DIR.parents[1]
sys.path.insert(0, str(SPIKE_DIR))

from metrics import summarize_run  # noqa: E402

FIXTURES = SPIKE_DIR / "fixtures"
DEFAULT_REF = FIXTURES / "es_mix_synthetic.reference.json"


def _blocks_from_align(result: dict, texts: list[str]) -> list[SimpleNamespace]:
    """Map WhisperX align result segments → pseudo LyricBlocks for metrics."""
    segments = result.get("segments") or []
    out: list[SimpleNamespace] = []
    for i, text in enumerate(texts):
        if i < len(segments):
            seg = segments[i]
            words_raw = seg.get("words") or []
            wts = []
            for w in words_raw:
                if w.get("start") is None or w.get("end") is None:
                    continue
                wts.append(
                    SimpleNamespace(
                        word=str(w.get("word") or "").strip(),
                        start_time=float(w["start"]),
                        end_time=float(w["end"]),
                    )
                )
            start = float(seg.get("start", wts[0].start_time if wts else 0.0))
            end = float(seg.get("end", wts[-1].end_time if wts else 0.0))
            positioned = end > start and bool(wts)
            out.append(
                SimpleNamespace(
                    text=text,
                    start_time=start,
                    end_time=end,
                    word_timings=wts,
                    is_positioned=lambda p=positioned: p,
                )
            )
        else:
            out.append(
                SimpleNamespace(
                    text=text,
                    start_time=0.0,
                    end_time=0.0,
                    word_timings=[],
                    is_positioned=lambda: False,
                )
            )
    return out


def _build_segments(ref: dict, mode: str, duration: float) -> list[dict]:
    blocks = ref["blocks"]
    texts = [b["text"] for b in blocks]
    if mode == "oracle":
        return [
            {
                "text": b["text"],
                "start": float(b["ref_start"]),
                "end": float(b["ref_end"]),
            }
            for b in blocks
        ]
    # naive equal-split of full audio among lyric blocks
    n = len(blocks)
    if n == 0:
        return []
    slot = duration / n
    return [
        {"text": texts[i], "start": i * slot, "end": (i + 1) * slot}
        for i in range(n)
    ]


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--language", default="es")
    parser.add_argument("--mode", choices=("oracle", "naive"), default="naive")
    parser.add_argument("--device", default="cpu")
    parser.add_argument("--reference", type=Path, default=DEFAULT_REF)
    parser.add_argument(
        "--out",
        type=Path,
        default=None,
        help="Metrics JSON path (default: fixtures/spike_whisperx_<mode>_result.json)",
    )
    args = parser.parse_args()
    out = args.out or (FIXTURES / f"spike_whisperx_{args.mode}_result.json")

    import whisperx

    ref = json.loads(args.reference.read_text(encoding="utf-8"))
    audio_path = (FIXTURES / ref["audio"]).resolve()
    if not audio_path.is_file():
        print(f"ERROR: missing audio {audio_path}", file=sys.stderr)
        return 1

    texts = [b["text"] for b in ref["blocks"]]
    print(f"Loading audio {audio_path} …")
    t0 = time.perf_counter()
    audio = whisperx.load_audio(str(audio_path))
    # whisperx.load_audio returns float32 mono @ 16k
    duration = float(len(audio) / 16000.0)
    segments_in = _build_segments(ref, args.mode, duration)
    print(f"Loading align model language={args.language} device={args.device} …")
    model_a, metadata = whisperx.load_align_model(
        language_code=args.language, device=args.device
    )
    print(f"Aligning {len(segments_in)} segments (mode={args.mode}) …")
    result = whisperx.align(
        segments_in,
        model_a,
        metadata,
        audio,
        args.device,
        return_char_alignments=False,
    )
    wall = time.perf_counter() - t0

    predicted = _blocks_from_align(result, texts)
    report = summarize_run(
        engine=f"whisperx.align/{args.mode}",
        model_name=str(metadata.get("language", args.language)),
        language=args.language,
        wall_clock_s=wall,
        predicted_blocks=predicted,
        reference_blocks=ref["blocks"],
        extra={
            "fixture_id": ref.get("id"),
            "audio": str(audio_path),
            "device": args.device,
            "whisperx_version": getattr(whisperx, "__version__", "unknown"),
            "torch": __import__("torch").__version__,
            "mode": args.mode,
            "align_metadata_keys": sorted(metadata.keys()),
            "predicted": [
                {
                    "text": b.text,
                    "start": b.start_time,
                    "end": b.end_time,
                    "positioned": b.is_positioned(),
                    "n_words": len(b.word_timings or []),
                    "words": [
                        {"word": w.word, "start": w.start_time, "end": w.end_time}
                        for w in (b.word_timings or [])
                    ],
                }
                for b in predicted
            ],
        },
    )
    out.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    print(json.dumps(report, indent=2, ensure_ascii=False))
    print(f"\nWrote {out}")

    # Compare vs medium baseline if present
    baseline_path = FIXTURES / "baseline_legacy_medium_result.json"
    if baseline_path.is_file():
        base = json.loads(baseline_path.read_text(encoding="utf-8"))
        b_mae = base.get("phrase_onset_mae_ms")
        w_mae = report.get("phrase_onset_mae_ms")
        improved = (
            w_mae is not None and b_mae is not None and w_mae < b_mae
        )
        print(
            f"\nVs baseline medium phrase MAE: {b_mae} -> WhisperX {w_mae} "
            f"({'IMPROVED' if improved else 'CHECK'})"
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
