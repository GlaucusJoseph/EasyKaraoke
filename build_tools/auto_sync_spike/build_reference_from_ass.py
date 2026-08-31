#!/usr/bin/env python3
"""Create a Phase 0 reference/lyrics pair from an ASS subtitle file.

The ASS file is read from a user-provided local path and is never copied into
the repository. Audio remains a separate, gitignored fixture asset.
"""

from __future__ import annotations

import argparse
import json
import re
from pathlib import Path


_OVERRIDE_TAG_RE = re.compile(r"\{[^}]*\}")


def parse_ass_timestamp(value: str) -> float:
    """Convert ASS ``H:MM:SS.cc`` timestamps to seconds."""
    hours, minutes, seconds = value.strip().split(":")
    whole, centiseconds = seconds.split(".", 1)
    return (
        int(hours) * 3600
        + int(minutes) * 60
        + int(whole)
        + int(centiseconds[:2].ljust(2, "0")) / 100.0
    )


def clean_ass_text(value: str) -> str:
    """Remove ASS drawing/override tags while preserving displayed text."""
    cleaned = _OVERRIDE_TAG_RE.sub("", value)
    cleaned = cleaned.replace(r"\N", "\n").replace(r"\n", "\n").replace(r"\h", " ")
    return cleaned.strip()


def read_dialogues(path: Path) -> list[dict]:
    """Read dialogue rows using the Events ``Format`` declaration when present."""
    fields = [
        "layer",
        "start",
        "end",
        "style",
        "name",
        "marginl",
        "marginr",
        "marginv",
        "effect",
        "text",
    ]
    dialogues: list[dict] = []
    for raw_line in path.read_text(encoding="utf-8-sig").splitlines():
        line = raw_line.strip()
        if line.lower().startswith("format:"):
            fields = [field.strip().lower() for field in line.split(":", 1)[1].split(",")]
            continue
        if not line.lower().startswith("dialogue:"):
            continue
        values = line.split(":", 1)[1].split(",", len(fields) - 1)
        row = dict(zip(fields, (value.strip() for value in values)))
        text = clean_ass_text(row.get("text", ""))
        if not text or "start" not in row or "end" not in row:
            continue
        dialogues.append(
            {
                "text": text,
                "ref_start": parse_ass_timestamp(row["start"]),
                "ref_end": parse_ass_timestamp(row["end"]),
            }
        )
    return dialogues


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--ass", type=Path, required=True, help="Local ASS reference file")
    parser.add_argument("--fixture-id", required=True)
    parser.add_argument("--audio", default=None, help="Fixture-relative audio path")
    parser.add_argument("--language", default="es")
    parser.add_argument("--out-dir", type=Path, default=Path(__file__).parent / "fixtures")
    args = parser.parse_args()

    dialogues = read_dialogues(args.ass)
    if not dialogues:
        parser.error("ASS contains no usable Dialogue rows")

    out_dir = args.out_dir
    out_dir.mkdir(parents=True, exist_ok=True)
    audio = args.audio or f"audio/{args.fixture_id}.wav"
    reference = {
        "id": args.fixture_id,
        "language": args.language,
        "audio": audio,
        "audio_note": (
            "Local user-provided audio; phrase timings derived from ASS. "
            "Word timings are not included and remain weak/unknown."
        ),
        "phrase_ref_quality": "from_ass_dialogue",
        "word_ref_quality": "not_available",
        "blocks": dialogues,
    }
    lyrics = {
        "blocks": [
            {"text": row["text"], "start_time": 0.0, "end_time": 0.0}
            for row in dialogues
        ]
    }
    (out_dir / f"{args.fixture_id}.reference.json").write_text(
        json.dumps(reference, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    (out_dir / f"{args.fixture_id}.lyrics.json").write_text(
        json.dumps(lyrics, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    print(f"Wrote {len(dialogues)} dialogue blocks for {args.fixture_id}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
