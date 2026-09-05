#!/usr/bin/env python3
"""Escalón 2: phonetic forced-alignment spike.

Exits 0 with SKIP when torchaudio, candidate weights, or fixture audio
are missing. Does not write product timings.

Usage:
  venv/Scripts/python build_tools/phonetic_spike/run_phonetic_spike.py \
    --candidate mms_fa \
    --fixture identity_crisis_manual_words \
    --out example/temporal/phase3_mms_fa_identity_result.json
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import time
import tracemalloc
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO_ROOT))

from build_tools.auto_sync_spike.metrics import summarize_run  # noqa: E402
from build_tools.phonetic_spike.backend import (  # noqa: E402
    MMSForcedAlignBackend,
    prepare_mms_tokens,
)
from build_tools.phonetic_spike.coverage import unit_coverage_report  # noqa: E402
from build_tools.phonetic_spike.dictionaries import try_load_dictionary  # noqa: E402
from src.core.alignment.cuts import resolve_anchor_cuts  # noqa: E402
from src.core.alignment.units import GraphemeUnitizer  # noqa: E402
from src.core.auto_sync import _align_with_global_cuts  # noqa: E402
from src.models import LyricsModel  # noqa: E402

SPIKE_FIXTURES = REPO_ROOT / "build_tools" / "auto_sync_spike" / "fixtures"

FIXTURE_REGISTRY = {
    "identity_crisis_manual_words": {
        "lyrics": REPO_ROOT / "example" / "temporal" / "identity_crisis.lyrics.json",
        "reference": REPO_ROOT / "example" / "temporal" / "identity_crisis.reference.json",
        "audio": REPO_ROOT / "example" / "bueno" / "IdentityCrisis_20260130_174735.mp4",
        "language": "ja",
    },
    "identity_crisis": {
        "lyrics": REPO_ROOT / "example" / "temporal" / "identity_crisis.lyrics.json",
        "reference": REPO_ROOT / "example" / "temporal" / "identity_crisis.reference.json",
        "audio": REPO_ROOT / "example" / "bueno" / "IdentityCrisis_20260130_174735.mp4",
        "language": "ja",
    },
    "original_satire": {
        "lyrics": SPIKE_FIXTURES / "original_satire.lyrics.json",
        "reference": SPIKE_FIXTURES / "original_satire.reference.json",
        "audio": REPO_ROOT / "example" / "malo" / "1_Original Satire (128kbit_AAC)_(Vocals).wav",
        "language": "ja",
    },
    "es_mix_synthetic": {
        "lyrics": SPIKE_FIXTURES / "es_mix_synthetic.lyrics.json",
        "reference": SPIKE_FIXTURES / "es_mix_synthetic.reference.json",
        "audio": SPIKE_FIXTURES / "audio" / "es_mix_synthetic.wav",
        "language": "es",
    },
}


def _check_mms_fa_weights() -> bool:
    try:
        from torch.hub import get_dir

        hub_dir = get_dir()
        checkpoint = os.path.join(hub_dir, "checkpoints", "model.pt")
        return os.path.isfile(checkpoint) and os.path.getsize(checkpoint) > 100_000_000
    except Exception:
        return False


def _build_model_with_anchors(lyrics_data: dict, ref_data: dict, use_anchors: bool) -> LyricsModel:
    model = LyricsModel()
    blocks_raw = lyrics_data.get("blocks", [])
    ref_blocks = ref_data.get("blocks", [])
    last_idx = len(blocks_raw) - 1

    for idx, block in enumerate(blocks_raw):
        is_anchor = use_anchors and idx in (0, last_idx)
        ref_b = ref_blocks[idx] if idx < len(ref_blocks) else {}
        ref_start = float(ref_b.get("ref_start", 0.0)) if is_anchor else 0.0
        ref_end = float(ref_b.get("ref_end", 0.0)) if is_anchor else 0.0
        model.add_block(
            block.get("text", ""),
            ref_start,
            ref_end,
            anchor=is_anchor,
        )
    return model


def main(argv: list[str] | None = None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--candidate", required=True)
    parser.add_argument("--fixture", default="identity_crisis_manual_words")
    parser.add_argument("--audio", type=Path, default=None)
    parser.add_argument("--out", type=Path, default=None)
    parser.add_argument("--anchors", choices=("first-last", "none"), default="first-last")
    parser.add_argument("--stars-between", type=int, default=1)
    parser.add_argument("--device", default="cpu")
    args = parser.parse_args(argv)

    if args.candidate != "mms_fa":
        print(f"SKIP: candidate {args.candidate!r} not implemented in spike", file=sys.stderr)
        return 0

    try:
        import torchaudio
    except ImportError:
        print("SKIP: torchaudio not installed", file=sys.stderr)
        return 0

    if not hasattr(torchaudio.functional, "forced_align"):
        print("SKIP: torchaudio.functional.forced_align is unavailable", file=sys.stderr)
        return 0

    if not _check_mms_fa_weights():
        print("SKIP: candidate weights for mms_fa not found in torch hub cache", file=sys.stderr)
        return 0

    fixture_meta = FIXTURE_REGISTRY.get(args.fixture)
    if not fixture_meta:
        print(f"Error: unknown fixture {args.fixture!r}", file=sys.stderr)
        return 1

    audio_path = args.audio or fixture_meta["audio"]
    if not audio_path.is_file():
        print(f"SKIP: missing audio file {audio_path}", file=sys.stderr)
        return 0

    lyrics_path = fixture_meta["lyrics"]
    ref_path = fixture_meta["reference"]
    if not lyrics_path.is_file() or not ref_path.is_file():
        print(f"SKIP: missing lyrics or reference at {lyrics_path} / {ref_path}", file=sys.stderr)
        return 0

    try:
        import whisperx
    except ImportError:
        print("SKIP: whisperx not installed for audio loading", file=sys.stderr)
        return 0

    lyrics_data = json.loads(lyrics_path.read_text(encoding="utf-8"))
    ref_data = json.loads(ref_path.read_text(encoding="utf-8"))

    audio = whisperx.load_audio(str(audio_path))
    duration = float(len(audio) / 16000.0)

    use_anchors = args.anchors == "first-last"
    model = _build_model_with_anchors(lyrics_data, ref_data, use_anchors=use_anchors)
    blocks = model.get_blocks()

    cuts, _, _ = resolve_anchor_cuts(blocks)
    backend = MMSForcedAlignBackend()

    # Pre-compute dictionary coverage
    raw_tokens = GraphemeUnitizer().unitize(blocks, stars_between=args.stars_between)
    mms_tokens, _ = prepare_mms_tokens(raw_tokens)
    dict_labels, _, _ = try_load_dictionary("mms_fa")
    cov_report = unit_coverage_report(mms_tokens, dict_labels or {}, blank_id=0)

    tracemalloc.start()
    t0 = time.perf_counter()

    segments, degraded, fallback = _align_with_global_cuts(
        blocks,
        cuts,
        backend,
        audio,
        language=fixture_meta["language"],
        device=args.device,
        duration=duration,
        progress=lambda _: None,
        audio_path=str(audio_path),
        stars_between_options=(args.stars_between,),
    )

    wall_s = round(time.perf_counter() - t0, 3)
    _, peak_bytes = tracemalloc.get_traced_memory()
    tracemalloc.stop()
    peak_ram_mb = round(peak_bytes / (1024 * 1024), 1)

    word_scores = [
        float(w.score)
        for b in blocks
        for w in (b.word_timings or [])
        if getattr(w, "score", None) is not None
    ]
    mean_word_conf = (
        sum(word_scores) / len(word_scores) if word_scores else None
    )
    low_conf_count = sum(1 for s in word_scores if s < 0.2)

    extra_metrics = {
        "fixture_id": args.fixture,
        "candidate": args.candidate,
        "stars_between": args.stars_between,
        "anchors": args.anchors,
        "degraded": degraded,
        "fallback": fallback,
        "peak_ram_mb": peak_ram_mb,
        "unit_dictionary_coverage": cov_report["unit_dictionary_coverage"],
        "wildcard_unit_rate": cov_report["wildcard_unit_rate"],
        "align_units_kind": "romanized",
        "align_model_id": "mms_fa",
        "quality_report": {
            "mean_word_confidence": mean_word_conf,
            "low_conf_word_count": low_conf_count,
        },
    }

    summary = summarize_run(
        engine="mms_fa.spike",
        model_name="mms_fa",
        language=fixture_meta["language"],
        wall_clock_s=wall_s,
        predicted_blocks=blocks,
        reference_blocks=ref_data.get("blocks", []),
        extra=extra_metrics,
    )

    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(json.dumps(summary, indent=2, ensure_ascii=False), encoding="utf-8")
        print(f"Result written to {args.out}")

    print(f"\n--- {args.candidate} on {args.fixture} ---")
    print(f"wall_clock_s:               {summary.get('wall_clock_s')}")
    print(f"phrase_onset_mae_ms:        {summary.get('phrase_onset_mae_ms')}")
    print(f"phrase_onset_median_ae_ms: {summary.get('phrase_onset_median_ae_ms')}")
    print(f"word_onset_mae_ms:          {summary.get('word_onset_mae_ms')}")
    print(f"word_onset_median_ae_ms:    {summary.get('word_onset_median_ae_ms')}")
    print(f"word_onset_p90_ae_ms:       {summary.get('word_onset_p90_ae_ms')}")
    print(f"word_onset_p95_ae_ms:       {summary.get('word_onset_p95_ae_ms')}")
    print(f"word_onset_gt_1s_count:     {summary.get('word_onset_gt_1s_count')}")
    print(f"word_onset_gt_2s_count:     {summary.get('word_onset_gt_2s_count')}")
    print(f"mean_word_confidence:       {summary.get('mean_word_confidence')}")
    print(f"unit_dictionary_coverage:   {summary.get('unit_dictionary_coverage')}")
    print(f"monotonicity_violations:    {summary.get('monotonicity_violations')}")
    print(f"nesting_count:              {summary.get('nesting_count')}")
    print(f"peak_ram_mb:                {summary.get('peak_ram_mb')}")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
