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


def select_reference_word_timings(block: dict) -> list[dict] | None:
    """Keep word timings from blocks that are human-corrected or anchored."""
    timing_source = block.get("timing_source")
    anchor = bool(block.get("anchor"))
    words = block.get("word_timings") or []
    if not words:
        return None
    if timing_source != "manual" and not anchor:
        return None
    selected: list[dict] = []
    for word in words:
        if not isinstance(word, dict):
            continue
        word_source = word.get("timing_source", timing_source)
        word_anchor = bool(word.get("anchor", False)) or anchor
        if word_source != "manual" and not word_anchor:
            continue
        entry: dict = {
            "word": word.get("word"),
            "ref_start": word.get("start_time"),
            "ref_end": word.get("end_time"),
            "timing_source": word_source,
            "anchor": word_anchor,
        }
        if "score" in word:
            entry["score"] = word["score"]
        selected.append(entry)
    return selected or None


def attach_project_word_timings(
    dialogues: list[dict],
    project_data: dict | None,
) -> tuple[list[dict], str, str]:
    """Overlay manual/anchor word timings from project.json onto ASS dialogues.

    Without ``project_data`` the ASS phrase reference is unchanged.
    """
    if not project_data:
        return dialogues, "from_ass_dialogue", "not_available"

    project_blocks = project_data.get("blocks") or []
    merged: list[dict] = []
    for index, dialogue in enumerate(dialogues):
        block_out = dict(dialogue)
        if index < len(project_blocks):
            words = select_reference_word_timings(project_blocks[index])
            if words:
                block_out["word_timings"] = words
        merged.append(block_out)

    n_manual = sum(
        1 for block in project_blocks if select_reference_word_timings(block)
    )
    if project_blocks and (n_manual / len(project_blocks)) >= 0.5:
        return merged, "from_project_manual_corrected", "manual_corrected"
    return merged, "from_ass_dialogue", "not_available"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--ass", type=Path, required=True, help="Local ASS reference file")
    parser.add_argument("--fixture-id", required=True)
    parser.add_argument("--audio", default=None, help="Fixture-relative audio path")
    parser.add_argument("--language", default="es")
    parser.add_argument("--out-dir", type=Path, default=Path(__file__).parent / "fixtures")
    parser.add_argument(
        "--project-json",
        type=Path,
        default=None,
        help="Optional project.json with word_timings / timing_source / anchor",
    )
    args = parser.parse_args()

    dialogues = read_dialogues(args.ass)
    if not dialogues:
        parser.error("ASS contains no usable Dialogue rows")

    project_data = None
    if args.project_json is not None:
        project_data = json.loads(args.project_json.read_text(encoding="utf-8"))
    blocks, phrase_ref_quality, word_ref_quality = attach_project_word_timings(
        dialogues, project_data
    )

    out_dir = args.out_dir
    out_dir.mkdir(parents=True, exist_ok=True)
    audio = args.audio or f"audio/{args.fixture_id}.wav"
    if word_ref_quality == "manual_corrected":
        audio_note = (
            "Local user-provided audio; phrase timings derived from ASS. "
            "Word timings taken from project.json manual/anchor corrections."
        )
    elif any("word_timings" in block for block in blocks):
        audio_note = (
            "Local user-provided audio; phrase timings derived from ASS. "
            "Some word timings taken from project.json manual/anchor corrections."
        )
    else:
        audio_note = (
            "Local user-provided audio; phrase timings derived from ASS. "
            "Word timings are not included and remain weak/unknown."
        )
    reference = {
        "id": args.fixture_id,
        "language": args.language,
        "audio": audio,
        "audio_note": audio_note,
        "phrase_ref_quality": phrase_ref_quality,
        "word_ref_quality": word_ref_quality,
        "blocks": blocks,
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
