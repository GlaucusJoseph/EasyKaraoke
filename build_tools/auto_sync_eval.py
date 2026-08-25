#!/usr/bin/env python3
"""Evaluate WhisperX product sync vs Fase 0 baseline metrics.

Requires whisperx (spike venv or installed extras) and fixture audio:

  build_tools/auto_sync_spike/.venv_spike/Scripts/python \\
    build_tools/auto_sync_eval.py

Compares phrase MAE to baseline_legacy_medium_result.json when present.
"""

from __future__ import annotations

import json
import sys
import time
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
SPIKE = REPO_ROOT / "build_tools" / "auto_sync_spike"
sys.path.insert(0, str(REPO_ROOT))
sys.path.insert(0, str(SPIKE))

from metrics import summarize_run  # noqa: E402
from src.core.auto_sync import sync_lyrics_to_audio  # noqa: E402
from src.models import LyricsModel  # noqa: E402

FIXTURES = SPIKE / "fixtures"
REF = FIXTURES / "es_mix_synthetic.reference.json"
LYRICS = FIXTURES / "es_mix_synthetic.lyrics.json"
OUT = FIXTURES / "eval_whisperx_product_result.json"
BASELINE = FIXTURES / "baseline_legacy_medium_result.json"


def main() -> int:
    try:
        import whisperx  # noqa: F401
    except ImportError:
        print("SKIP: whisperx not installed", file=sys.stderr)
        return 0

    ref = json.loads(REF.read_text(encoding="utf-8"))
    audio = (FIXTURES / ref["audio"]).resolve()
    if not audio.is_file():
        print(f"ERROR: missing {audio}", file=sys.stderr)
        return 1

    lyrics = json.loads(LYRICS.read_text(encoding="utf-8"))
    model = LyricsModel()
    for block in lyrics["blocks"]:
        model.add_block(block["text"], 0.0, 0.0)

    t0 = time.perf_counter()
    report_q = sync_lyrics_to_audio(
        model, str(audio), language="es", device="cpu"
    )
    wall = time.perf_counter() - t0

    metrics = summarize_run(
        engine="whisperx.product_sync",
        model_name="wav2vec2-align",
        language="es",
        wall_clock_s=wall,
        predicted_blocks=model.get_blocks(),
        reference_blocks=ref["blocks"],
        extra={"quality_report": report_q},
    )
    OUT.write_text(json.dumps(metrics, indent=2, ensure_ascii=False), encoding="utf-8")
    print(json.dumps(metrics, indent=2, ensure_ascii=False))

    if BASELINE.is_file():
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
    print(f"\nWrote {OUT}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
