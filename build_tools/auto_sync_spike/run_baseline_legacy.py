#!/usr/bin/env python3
"""Run the historical openai-whisper Auto-sync and print baseline metrics.

Usage (from repo root, venv active):
  python build_tools/auto_sync_spike/run_baseline_legacy.py
  python build_tools/auto_sync_spike/run_baseline_legacy.py --model medium
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
import time
import types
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


def load_legacy_sync(commit: str):
    """Load ``sync_lyrics_to_audio`` from the historical Git revision."""
    source = subprocess.run(
        ["git", "show", f"{commit}:src/core/auto_sync.py"],
        cwd=REPO_ROOT,
        check=True,
        capture_output=True,
        text=True,
        encoding="utf-8",
    ).stdout
    module = types.ModuleType("legacy_auto_sync")
    exec(compile(source, f"{commit}:src/core/auto_sync.py", "exec"), module.__dict__)
    return module.sync_lyrics_to_audio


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
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model", default="base", help="Whisper model name")
    parser.add_argument("--language", default="es")
    parser.add_argument(
        "--commit",
        default="422ee68",
        help="Historical Git revision containing the legacy engine",
    )
    parser.add_argument("--reference", type=Path, default=DEFAULT_REF)
    parser.add_argument("--lyrics", type=Path, default=DEFAULT_LYRICS)
    parser.add_argument("--audio", type=Path, default=None)
    parser.add_argument(
        "--out",
        type=Path,
        default=FIXTURES / "baseline_legacy_result.json",
        help="Where to write the metrics JSON",
    )
    args = parser.parse_args()

    ref = json.loads(args.reference.read_text(encoding="utf-8"))
    audio = (args.audio or (FIXTURES / ref["audio"])).resolve()
    if not audio.is_file():
        print(f"ERROR: missing audio {audio}", file=sys.stderr)
        return 1

    model = load_lyrics(args.lyrics)
    legacy_sync = load_legacy_sync(args.commit)
    t0 = time.perf_counter()
    legacy_sync(
        model,
        str(audio),
        language=args.language or None,
        model_name=args.model,
    )
    wall = time.perf_counter() - t0

    report = summarize_run(
        engine=f"openai-whisper+greedy_match@{args.commit}",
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
            "legacy_commit": args.commit,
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
