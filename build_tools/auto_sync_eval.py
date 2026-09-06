#!/usr/bin/env python3
"""Baseline the current product Auto-sync path on a chosen fixture.

Used in PLAN_AUTO_SYNC_PRECISION_PALABRA Fase 0 to photograph the final
global-with-hard-cuts product path. The first and last reference phrases are
seeded as frozen anchors by default; ``--anchors none`` explicitly exercises
the degraded windows path.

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
    parser.add_argument(
        "--reference-json",
        type=Path,
        default=None,
        help="Optional reference JSON override for local evaluation",
    )
    parser.add_argument(
        "--lyrics-json",
        type=Path,
        default=None,
        help="Optional lyrics JSON override for local evaluation",
    )
    parser.add_argument("--device", default="cpu")
    parser.add_argument(
        "--anchors",
        choices=("none", "first-last"),
        default="first-last",
        help="Seed first/last reference phrases as hard anchors (default: first-last).",
    )
    parser.add_argument(
        "--audio",
        type=Path,
        default=None,
        help="Optional audio override; otherwise use the reference audio field",
    )
    parser.add_argument(
        "--mix-audio",
        type=Path,
        default=None,
        help="Optional mix path used to validate and remap an --audio vocals stem",
    )
    parser.add_argument(
        "--audio-source",
        choices=("main", "vocals", "instrumental"),
        default=None,
        help="Explicit stem role override for evaluation (e.g. 'vocals')",
    )
    parser.add_argument(
        "--quality-mode",
        choices=("fast", "balanced", "max"),
        default="balanced",
        help="Auto-sync effort profile (default: balanced)",
    )
    parser.add_argument(
        "--language",
        default=None,
        help="Override the reference wav2vec2 language code (default: reference JSON)",
    )
    parser.add_argument(
        "--align-engine",
        "--engine",
        default=None,
        help="Override alignment backend engine ('grapheme', 'mms_fa', 'phoneme_ipa')",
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

    ref_path = args.reference_json or FIXTURES / f"{args.fixture}.reference.json"
    lyrics_path = args.lyrics_json or FIXTURES / f"{args.fixture}.lyrics.json"
    out_path = args.out or FIXTURES / f"eval_whisperx_product_{args.fixture}_result.json"

    if not ref_path.is_file():
        print(f"ERROR: missing {ref_path}", file=sys.stderr)
        return 1

    ref = json.loads(ref_path.read_text(encoding="utf-8"))
    audio = (args.audio or (FIXTURES / ref["audio"])).resolve()
    if not audio.is_file():
        print(f"ERROR: missing {audio}", file=sys.stderr)
        return 1
    sync_audio = audio
    audio_source = None
    audio_meta = None
    if args.mix_audio is not None:
        mix_audio = args.mix_audio.resolve()
        if not mix_audio.is_file():
            print(f"ERROR: missing mix audio {mix_audio}", file=sys.stderr)
            return 1
        if mix_audio != audio:
            try:
                choice = auto_sync.resolve_sync_audio_path(
                    str(mix_audio),
                    str(audio),
                )
            except Exception as exc:  # noqa: BLE001
                print(f"ERROR: could not resolve mix/stem audio: {exc}", file=sys.stderr)
                return 1
            sync_audio = Path(choice.path).resolve()
            audio_source = choice.audio_source
            audio_meta = choice.to_report()

    if args.audio_source is not None:
        audio_source = args.audio_source
        if audio_source == "vocals" and audio_meta is None:
            audio_meta = {"audio_source": "vocals", "stem_role_used": "vocals"}

    lyrics = json.loads(lyrics_path.read_text(encoding="utf-8"))
    model = LyricsModel()
    use_anchors = args.anchors == "first-last"
    last_index = len(lyrics["blocks"]) - 1
    for index, block in enumerate(lyrics["blocks"]):
        is_anchor = use_anchors and index in (0, last_index)
        model.add_block(
            block["text"],
            float(ref["blocks"][index]["ref_start"]) if is_anchor else 0.0,
            float(ref["blocks"][index]["ref_end"]) if is_anchor else 0.0,
            anchor=is_anchor,
        )

    language = args.language or ref.get("language", "es")

    captured: dict = {}
    original_align = auto_sync._run_whisperx_align
    original_global_align = auto_sync._align_span_with_backend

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

    def capture_global_align(
        interior,
        backend,
        audio,
        *,
        language,
        device,
        window,
        stars_between_options=(1, 2),
        score_candidates=False,
        vocal_intervals=None,
        **kwargs,
    ):
        result = original_global_align(
            interior,
            backend,
            audio,
            language=language,
            device=device,
            window=window,
            stars_between_options=stars_between_options,
            score_candidates=score_candidates,
            vocal_intervals=vocal_intervals,
            **kwargs,
        )
        captured.setdefault("global_segments", []).extend(result)
        return result

    auto_sync._run_whisperx_align = capture_align
    auto_sync._align_span_with_backend = capture_global_align
    try:
        t0 = time.perf_counter()
        report_q = auto_sync.sync_lyrics_to_audio(
            model,
            str(sync_audio),
            language=language,
            device=args.device,
            audio_source=audio_source,
            audio_meta=audio_meta,
            quality_mode=args.quality_mode,
            align_engine=args.align_engine,
        )
        wall = time.perf_counter() - t0
    finally:
        auto_sync._run_whisperx_align = original_align
        auto_sync._align_span_with_backend = original_global_align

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
        language=language,
        wall_clock_s=wall,
        predicted_blocks=blocks,
        reference_blocks=ref["blocks"],
        extra={
            "fixture_id": ref.get("id"),
            "requested_audio": str(audio),
            "selected_audio": str(sync_audio),
            "intro_pad_s": ref.get("intro_pad_s", 0.0),
            "reference_order_metrics": span_order_metrics(
                (block["ref_start"], block["ref_end"])
                for block in ref["blocks"]
            ),
            "input_window_metrics": span_order_metrics(
                captured.get("segments_in", [])
            ),
            "quality_report": report_q,
            "vocal_activity_coverage_s": report_q.get("vocal_activity_coverage_s"),
            "unmatched_activity_intervals": report_q.get("unmatched_activity_intervals"),
            "stem_role_used": report_q.get("stem_role_used"),
            "align_units_kind": report_q.get("align_units_kind"),
            "wildcard_unit_rate": report_q.get("wildcard_unit_rate"),
            "align_language": report_q.get("align_language"),
            "align_language_source": report_q.get("align_language_source"),
            "anchors": args.anchors,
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
        "language": language,
        "segments_in": captured.get("segments_in", []),
        "align_result": captured.get("align_result"),
        "global_segments": captured.get("global_segments", []),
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
                "word_onset_mae_ms",
                "word_onset_median_ae_ms",
                "word_onset_p90_ae_ms",
                "word_onset_p95_ae_ms",
                "word_onset_gt_1s_count",
                "word_onset_gt_2s_count",
                "word_boundary_mae_ms",
                "word_boundary_p90_ae_ms",
                "word_boundary_p95_ae_ms",
                "word_boundary_gt_1s_count",
                "word_boundary_gt_2s_count",
                "mean_word_confidence",
                "low_conf_word_count",
                "wildcard_unit_rate",
                "align_units_kind",
                "unit_dictionary_coverage",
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
    if (
        args.fixture == "es_mix_synthetic"
        and args.anchors == "none"
        and BASELINE.is_file()
    ):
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
