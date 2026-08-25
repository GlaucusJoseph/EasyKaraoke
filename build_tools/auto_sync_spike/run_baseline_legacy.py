#!/usr/bin/env python3
"""Run legacy openai-whisper Auto-sync once and print baseline metrics.

Usage (from repo root, venv active):
  python build_tools/auto_sync_spike/run_baseline_legacy.py
  python build_tools/auto_sync_spike/run_baseline_legacy.py --model medium
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO_ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from metrics import summarize_run  # noqa: E402
from src.core.auto_sync import sync_lyrics_to_audio  # noqa: E402
from src.models import LyricsModel  # noqa: E402

FIXTURES = Path(__file__).resolve().parent / "fixtures"
DEFAULT_REF = FIXTURES / "es_mix_synthetic.reference.json"
DEFAULT_LYRICS = FIXTURES / "es_mix_synthetic.lyrics.json"


def load_lyrics(path: Path) -> LyricsModel:
    data = json.loads(path.read_text(encoding="utf-8"))
    model = LyricsModel()
    for block in data["blocks"]:
        model.add_block(
            block["text"],
            float(block.get("start_time", 0.0)),
            float(block.get("end_time", 0.0)),
        )
    return model


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model", default="base", help="Whisper model name")
    parser.add_argument("--language", default="es")
    parser.add_argument("--reference", type=Path, default=DEFAULT_REF)
    parser.add_argument("--lyrics", type=Path, default=DEFAULT_LYRICS)
    parser.add_argument(
        "--out",
        type=Path,
        default=FIXTURES / "baseline_legacy_result.json",
        help="Where to write the metrics JSON",
    )
    args = parser.parse_args()

    ref = json.loads(args.reference.read_text(encoding="utf-8"))
    audio = (FIXTURES / ref["audio"]).resolve()
    if not audio.is_file():
        print(f"ERROR: missing audio {audio}", file=sys.stderr)
        return 1

    model = load_lyrics(args.lyrics)
    t0 = time.perf_counter()
    sync_lyrics_to_audio(
        model,
        str(audio),
        language=args.language or None,
        model_name=args.model,
    )
    wall = time.perf_counter() - t0

    report = summarize_run(
        engine="openai-whisper+greedy_match",
        model_name=args.model,
        language=args.language,
        wall_clock_s=wall,
        predicted_blocks=model.get_blocks(),
        reference_blocks=ref["blocks"],
        extra={
            "fixture_id": ref.get("id"),
            "audio": str(audio),
            "phrase_ref_quality": ref.get("phrase_ref_quality"),
            "word_ref_quality": ref.get("word_ref_quality"),
            "predicted": [
                {
                    "text": b.text,
                    "start": b.start_time,
                    "end": b.end_time,
                    "positioned": b.is_positioned(),
                    "n_words": len(b.word_timings or []),
                }
                for b in model.get_blocks()
            ],
        },
    )
    args.out.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    print(json.dumps(report, indent=2, ensure_ascii=False))
    print(f"\nWrote {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
