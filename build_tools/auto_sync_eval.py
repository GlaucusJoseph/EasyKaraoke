#!/usr/bin/env python3
"""Baseline the current product Auto-sync path on a chosen fixture.

Used in PLAN_AUTO_SYNC_INTRO_VENTANAS Fase 0 to photograph equal-split
failure on the intro fixture (block 0 onset ≈ 0 while ref_start ≈ 10 s).

  build_tools/auto_sync_spike/.venv_spike/Scripts/python \\
    build_tools/auto_sync_eval.py --fixture es_mix_synthetic_intro
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
SPIKE = REPO_ROOT / "build_tools" / "auto_sync_spike"
sys.path.insert(0, str(REPO_ROOT))
sys.path.insert(0, str(SPIKE))

from metrics import span_order_metrics, summarize_run  # noqa: E402

from src.core import auto_sync  # noqa: E402
from src.models import LyricsModel  # noqa: E402

FIXTURES = SPIKE / "fixtures"
BASELINE = FIXTURES / "baseline_legacy_medium_result.json"


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--fixture",
        default="es_mix_synthetic",
        help="Fixture id stem (default: es_mix_synthetic)",
    )
    parser.add_argument("--device", default="cpu")
    parser.add_argument(
        "--audio",
        type=Path,
        default=None,
        help="Optional audio override; otherwise use the reference audio field",
    )
    parser.add_argument(
        "--diagnostic-out",
        type=Path,
        default=None,
        help="Optional JSON path with input segments, align output and final blocks",
    )
    parser.add_argument(
        "--out",
        type=Path,
        default=None,
        help="Optional metrics JSON path",
    )
    args = parser.parse_args()

    try:
        import whisperx  # noqa: F401
    except ImportError:
        print("SKIP: whisperx not installed", file=sys.stderr)
        return 0

    ref_path = FIXTURES / f"{args.fixture}.reference.json"
    lyrics_path = FIXTURES / f"{args.fixture}.lyrics.json"
    out_path = args.out or FIXTURES / f"eval_whisperx_product_{args.fixture}_result.json"

    if not ref_path.is_file():
        print(f"ERROR: missing {ref_path}", file=sys.stderr)
        return 1

    ref = json.loads(ref_path.read_text(encoding="utf-8"))
    audio = (args.audio or (FIXTURES / ref["audio"])).resolve()
    if not audio.is_file():
        print(f"ERROR: missing {audio}", file=sys.stderr)
        return 1

    lyrics = json.loads(lyrics_path.read_text(encoding="utf-8"))
    model = LyricsModel()
    for block in lyrics["blocks"]:
        model.add_block(block["text"], 0.0, 0.0)

    captured: dict = {}
    original_align = auto_sync._run_whisperx_align

    def capture_align(audio_path, segments, *, language, device):
        captured["segments_in"] = [dict(segment) for segment in segments]
        result = original_align(
            audio_path,
            segments,
            language=language,
            device=device,
        )
        captured["align_result"] = result
        return result

    auto_sync._run_whisperx_align = capture_align
    try:
        t0 = time.perf_counter()
        report_q = auto_sync.sync_lyrics_to_audio(
            model, str(audio), language="es", device=args.device
        )
        wall = time.perf_counter() - t0
    finally:
        auto_sync._run_whisperx_align = original_align

    blocks = model.get_blocks()
    block0 = blocks[0] if blocks else None
    ref0 = ref["blocks"][0] if ref.get("blocks") else {}
    pred0_start = float(block0.start_time) if block0 else None
    ref0_start = float(ref0.get("ref_start", 0.0))
    onset0_err_ms = (
        round(abs(pred0_start - ref0_start) * 1000.0, 1)
        if pred0_start is not None
        else None
    )

    metrics = summarize_run(
        engine="whisperx.product_sync",
        model_name="wav2vec2-align",
        language="es",
        wall_clock_s=wall,
        predicted_blocks=blocks,
        reference_blocks=ref["blocks"],
        extra={
            "fixture_id": ref.get("id"),
            "intro_pad_s": ref.get("intro_pad_s", 0.0),
            "reference_order_metrics": span_order_metrics(
                (block["ref_start"], block["ref_end"])
                for block in ref["blocks"]
            ),
            "input_window_metrics": span_order_metrics(
                captured.get("segments_in", [])
            ),
            "quality_report": report_q,
            "block0_predicted_start": pred0_start,
            "block0_ref_start": ref0_start,
            "block0_onset_abs_err_ms": onset0_err_ms,
            "predicted": [
                {
                    "text": b.text,
                    "start": b.start_time,
                    "end": b.end_time,
                    "positioned": b.is_positioned(),
                    "n_words": len(b.word_timings or []),
                }
                for b in blocks
            ],
        },
    )
    out_path.write_text(json.dumps(metrics, indent=2, ensure_ascii=False), encoding="utf-8")
    print(json.dumps(metrics, indent=2, ensure_ascii=False))

    diagnostic_out = args.diagnostic_out or out_path.with_name(
        f"{out_path.stem}_diagnostic.json"
    )
    diagnostic = {
        "fixture_id": ref.get("id"),
        "engine": "whisperx.product_sync",
        "audio": str(audio),
        "segments_in": captured.get("segments_in", []),
        "align_result": captured.get("align_result"),
        "final_blocks": metrics["predicted"],
        "metrics": {
            key: metrics[key]
            for key in (
                "monotonicity_violations",
                "nesting_count",
                "overlap_count",
                "overlap_seconds",
                "max_word_duration",
                "phrase_onset_mae_ms",
                "phrase_onset_median_ae_ms",
            )
        },
        "reference_order_metrics": metrics["reference_order_metrics"],
        "input_window_metrics": metrics["input_window_metrics"],
        "quality_report": report_q,
    }
    diagnostic_out.write_text(
        json.dumps(diagnostic, indent=2, ensure_ascii=False),
        encoding="utf-8",
    )

    print(
        f"\nBlock0 onset: predicted={pred0_start} ref={ref0_start} "
        f"|err|={onset0_err_ms} ms"
    )
    print(
        f"Quality report counts: {report_q.get('counts')} "
        f"(structural + temporal flags; windows_fallback="
        f"{report_q.get('windows_fallback')})"
    )

    # Intro gate: first-block onset must land near voice (speech-timeline)
    INTRO_ONSET_MAX_MS = 1000.0
    if args.fixture == "es_mix_synthetic_intro":
        if onset0_err_ms is None or onset0_err_ms > INTRO_ONSET_MAX_MS:
            print(
                f"\nINTRO GATE FAIL: block0 |err|={onset0_err_ms} ms "
                f"(max {INTRO_ONSET_MAX_MS} ms)",
                file=sys.stderr,
            )
            return 3
        print(f"\nINTRO GATE OK: block0 |err|={onset0_err_ms} ms <= {INTRO_ONSET_MAX_MS}")

    # Gate vs legacy baseline only for the short no-intro fixture
    if args.fixture == "es_mix_synthetic" and BASELINE.is_file():
        base = json.loads(BASELINE.read_text(encoding="utf-8"))
        b_mae = base.get("phrase_onset_mae_ms")
        w_mae = metrics.get("phrase_onset_mae_ms")
        improved = w_mae is not None and b_mae is not None and w_mae < b_mae
        print(
            f"\nVs baseline medium phrase MAE: {b_mae} -> product {w_mae} "
            f"({'IMPROVED' if improved else 'CHECK/STOP'})"
        )
        if not improved:
            return 2

    print(f"\nWrote {out_path}")
    print(f"Wrote {diagnostic_out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
