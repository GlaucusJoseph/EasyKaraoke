#!/usr/bin/env python3
"""Spike: speech-timeline windows vs equal-split for WhisperX align.

Modes:
  equal_split  – product-like: equal split of full audio duration
  speech_clock – ASR → speech intervals (text discarded) → equal split on
                 speech clock → map back to wall-clock windows (+ margin)
  anchors_span – span [first.ref_start, last.ref_end] + speech_clock inside
                 (falls back to equal-split inside span if no intervals)

Run (spike venv):

  build_tools/auto_sync_spike/.venv_spike/Scripts/python \\
    build_tools/auto_sync_spike/run_speech_timeline_spike.py \\
    --fixture es_mix_synthetic_intro --mode speech_clock

  # compare all modes on intro + short:
  ... --fixture es_mix_synthetic_intro --mode all
  ... --fixture es_mix_synthetic --mode all
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path
from types import SimpleNamespace
from typing import List, Optional, Sequence, Tuple

SPIKE_DIR = Path(__file__).resolve().parent
REPO_ROOT = SPIKE_DIR.parents[1]
sys.path.insert(0, str(SPIKE_DIR))

from metrics import summarize_run  # noqa: E402

FIXTURES = SPIKE_DIR / "fixtures"
Interval = Tuple[float, float]

ASR_MODEL = "base"
MARGIN_S = 0.5


def _blocks_from_align(result: dict, texts: list[str]) -> list[SimpleNamespace]:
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


def _merge_intervals(raw: Sequence[Interval], *, gap_merge_s: float = 0.3) -> List[Interval]:
    cleaned = [(float(a), float(b)) for a, b in raw if b > a]
    if not cleaned:
        return []
    cleaned.sort(key=lambda x: x[0])
    out = [cleaned[0]]
    for a, b in cleaned[1:]:
        la, lb = out[-1]
        if a <= lb + gap_merge_s:
            out[-1] = (la, max(lb, b))
        else:
            out.append((a, b))
    return out


def _clip_intervals(intervals: Sequence[Interval], span: Interval) -> List[Interval]:
    t0, t1 = span
    out: List[Interval] = []
    for a, b in intervals:
        aa, bb = max(a, t0), min(b, t1)
        if bb > aa:
            out.append((aa, bb))
    return out


def _speech_to_wall(speech_t: float, intervals: Sequence[Interval]) -> float:
    """Map cumulative speech-time → wall-clock using concatenated intervals."""
    if not intervals:
        return speech_t
    remaining = max(0.0, speech_t)
    last_end = intervals[0][0]
    for a, b in intervals:
        dur = b - a
        if remaining <= dur:
            return a + remaining
        remaining -= dur
        last_end = b
    return last_end


def _equal_split_windows(
    texts: Sequence[str],
    t0: float,
    t1: float,
) -> List[dict]:
    n = len(texts)
    if n == 0 or t1 <= t0:
        return []
    slot = (t1 - t0) / n
    return [
        {"text": texts[i], "start": t0 + i * slot, "end": t0 + (i + 1) * slot}
        for i in range(n)
    ]


def _speech_clock_windows(
    texts: Sequence[str],
    intervals: Sequence[Interval],
    *,
    duration: float,
    margin_s: float = MARGIN_S,
    span: Optional[Interval] = None,
) -> Tuple[List[dict], dict]:
    """Equal-split on speech clock; fallback equal-split on span/full."""
    meta = {"windows_fallback": False, "n_intervals": len(intervals), "speech_s": 0.0}
    n = len(texts)
    if n == 0:
        return [], meta

    work = list(intervals)
    if span is not None:
        work = _clip_intervals(work, span)
        meta["span"] = [span[0], span[1]]

    speech_s = sum(b - a for a, b in work)
    meta["speech_s"] = round(speech_s, 4)
    meta["n_intervals"] = len(work)

    if speech_s <= 0.05 or not work:
        meta["windows_fallback"] = True
        if span is not None:
            return _equal_split_windows(texts, span[0], span[1]), meta
        return _equal_split_windows(texts, 0.0, duration), meta

    slot = speech_s / n
    windows: List[dict] = []
    for i in range(n):
        s0 = _speech_to_wall(i * slot, work)
        s1 = _speech_to_wall((i + 1) * slot, work)
        start = max(0.0, s0 - margin_s)
        end = min(duration, max(s1 + margin_s, start + 0.05))
        # Keep monotonic non-overlapping-ish windows for align
        if i > 0 and start < windows[-1]["end"] - margin_s:
            start = max(start, windows[-1]["start"])
        windows.append({"text": texts[i], "start": start, "end": end})
    return windows, meta


def _estimate_speech_intervals(
    audio,
    *,
    language: str,
    device: str,
    model_name: str = ASR_MODEL,
) -> Tuple[List[Interval], dict]:
    import whisperx

    print(f"Loading ASR model={model_name} language={language} device={device} …")
    model = whisperx.load_model(
        model_name,
        device,
        compute_type="int8" if device == "cpu" else "float16",
        language=language,
    )
    print("Transcribing for speech intervals (text will be discarded) …")
    result = model.transcribe(audio, batch_size=8 if device != "cpu" else 4)
    segs = result.get("segments") or []
    raw = [
        (float(s["start"]), float(s["end"]))
        for s in segs
        if s.get("start") is not None and s.get("end") is not None
    ]
    merged = _merge_intervals(raw)
    info = {
        "asr_model": model_name,
        "asr_segments_raw": len(raw),
        "asr_intervals_merged": len(merged),
        "asr_text_discarded": True,
        "intervals": [{"start": a, "end": b} for a, b in merged],
        # keep a peek of ASR text only for spike debugging (not used for match)
        "asr_preview": [
            {"start": float(s["start"]), "end": float(s["end"]), "text": (s.get("text") or "")[:80]}
            for s in segs[:8]
        ],
    }
    return merged, info


def _build_segments(
    ref: dict,
    mode: str,
    duration: float,
    intervals: Sequence[Interval],
) -> Tuple[List[dict], dict]:
    texts = [b["text"] for b in ref["blocks"]]
    if mode == "equal_split":
        segs = _equal_split_windows(texts, 0.0, duration)
        return segs, {"windows_fallback": False, "mode": mode}

    span = None
    if mode == "anchors_span":
        first = ref["blocks"][0]
        last = ref["blocks"][-1]
        span = (float(first["ref_start"]), float(last["ref_end"]))
        if span[1] <= span[0]:
            span = None

    segs, meta = _speech_clock_windows(
        texts, intervals, duration=duration, margin_s=MARGIN_S, span=span
    )
    meta["mode"] = mode
    return segs, meta


def _run_mode(
    *,
    whisperx,
    audio,
    duration: float,
    ref: dict,
    mode: str,
    language: str,
    device: str,
    intervals: Sequence[Interval],
    asr_info: dict,
    audio_path: Path,
) -> dict:
    texts = [b["text"] for b in ref["blocks"]]
    segments_in, win_meta = _build_segments(ref, mode, duration, intervals)
    print(f"\n=== mode={mode} windows ===")
    for i, s in enumerate(segments_in):
        print(f"  [{i}] {s['start']:.3f}–{s['end']:.3f}  {s['text'][:40]}")
    print(f"  meta={win_meta}")

    t0 = time.perf_counter()
    print(f"Loading align model language={language} …")
    model_a, metadata = whisperx.load_align_model(
        language_code=language, device=device
    )
    print(f"Aligning {len(segments_in)} segments …")
    result = whisperx.align(
        segments_in,
        model_a,
        metadata,
        audio,
        device,
        return_char_alignments=False,
    )
    wall = time.perf_counter() - t0

    predicted = _blocks_from_align(result, texts)
    block0 = predicted[0] if predicted else None
    ref0 = ref["blocks"][0]
    pred0 = float(block0.start_time) if block0 else None
    ref0_s = float(ref0["ref_start"])
    onset0_err = (
        round(abs(pred0 - ref0_s) * 1000.0, 1) if pred0 is not None else None
    )

    import importlib.metadata as md

    try:
        wx_ver = md.version("whisperx")
    except Exception:  # noqa: BLE001
        wx_ver = "unknown"

    report = summarize_run(
        engine=f"whisperx.speech_timeline/{mode}",
        model_name=str(metadata.get("language", language)),
        language=language,
        wall_clock_s=wall,
        predicted_blocks=predicted,
        reference_blocks=ref["blocks"],
        extra={
            "fixture_id": ref.get("id"),
            "audio": str(audio_path),
            "device": device,
            "whisperx_version": wx_ver,
            "mode": mode,
            "margin_s": MARGIN_S,
            "windows": segments_in,
            "windows_meta": win_meta,
            "asr_info": asr_info if mode != "equal_split" else {"skipped": True},
            "block0_predicted_start": pred0,
            "block0_ref_start": ref0_s,
            "block0_onset_abs_err_ms": onset0_err,
            "predicted": [
                {
                    "text": b.text,
                    "start": b.start_time,
                    "end": b.end_time,
                    "positioned": b.is_positioned(),
                    "n_words": len(b.word_timings or []),
                }
                for b in predicted
            ],
        },
    )
    return report


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--language", default="es")
    parser.add_argument(
        "--mode",
        choices=("equal_split", "speech_clock", "anchors_span", "all"),
        default="all",
    )
    parser.add_argument("--device", default="cpu")
    parser.add_argument("--fixture", default="es_mix_synthetic_intro")
    parser.add_argument("--asr-model", default=ASR_MODEL)
    parser.add_argument("--out-dir", type=Path, default=FIXTURES)
    args = parser.parse_args()

    import whisperx

    ref_path = FIXTURES / f"{args.fixture}.reference.json"
    if not ref_path.is_file():
        print(f"ERROR: missing {ref_path}", file=sys.stderr)
        return 1
    ref = json.loads(ref_path.read_text(encoding="utf-8"))
    audio_path = (FIXTURES / ref["audio"]).resolve()
    if not audio_path.is_file():
        print(f"ERROR: missing audio {audio_path}", file=sys.stderr)
        return 1

    print(f"Loading audio {audio_path} …")
    audio = whisperx.load_audio(str(audio_path))
    duration = float(len(audio) / 16000.0)
    print(f"duration={duration:.3f}s fixture={ref.get('id')}")

    modes = (
        ["equal_split", "speech_clock", "anchors_span"]
        if args.mode == "all"
        else [args.mode]
    )

    need_asr = any(m != "equal_split" for m in modes)
    intervals: List[Interval] = []
    asr_info: dict = {"skipped": True}
    if need_asr:
        intervals, asr_info = _estimate_speech_intervals(
            audio,
            language=args.language,
            device=args.device,
            model_name=args.asr_model,
        )
        print(f"ASR intervals ({len(intervals)}): {intervals}")
        for p in asr_info.get("asr_preview") or []:
            print(f"  ASR peek {p['start']:.2f}–{p['end']:.2f}: {p['text']!r}")

    summaries = []
    for mode in modes:
        report = _run_mode(
            whisperx=whisperx,
            audio=audio,
            duration=duration,
            ref=ref,
            mode=mode,
            language=args.language,
            device=args.device,
            intervals=intervals,
            asr_info=asr_info,
            audio_path=audio_path,
        )
        out = args.out_dir / f"spike_speech_timeline_{args.fixture}_{mode}_result.json"
        out.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
        print(
            f"\n[{mode}] phrase_MAE={report.get('phrase_onset_mae_ms')} ms  "
            f"block0_err={report.get('block0_onset_abs_err_ms')} ms  "
            f"pred0={report.get('block0_predicted_start')} "
            f"ref0={report.get('block0_ref_start')}"
        )
        print(f"Wrote {out}")
        summaries.append(
            {
                "mode": mode,
                "phrase_onset_mae_ms": report.get("phrase_onset_mae_ms"),
                "block0_onset_abs_err_ms": report.get("block0_onset_abs_err_ms"),
                "block0_predicted_start": report.get("block0_predicted_start"),
                "block0_ref_start": report.get("block0_ref_start"),
                "windows_fallback": (report.get("windows_meta") or {}).get(
                    "windows_fallback"
                ),
            }
        )

    summary_path = args.out_dir / f"spike_speech_timeline_{args.fixture}_summary.json"
    summary_path.write_text(
        json.dumps(
            {
                "fixture_id": ref.get("id"),
                "whisperx_version": asr_info.get("whisperx_version")
                or __import__("importlib.metadata", fromlist=["version"]).version(
                    "whisperx"
                ),
                "modes": summaries,
            },
            indent=2,
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    print(f"\nSummary -> {summary_path}")
    print(json.dumps(summaries, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
