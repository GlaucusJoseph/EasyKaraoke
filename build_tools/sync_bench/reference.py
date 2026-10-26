"""Benchmark references: songs with word-level ground truth.

A reference is a plain dict::

    {
        "song_id": str,
        "language": str,
        "audio": str,           # vocals (or mix) path used for alignment
        "blocks": [
            {"text": str, "words": [{"word", "start", "end"} | None, ...]},
        ],
    }

``words[i]`` is ``None`` when that word has no trustworthy timing (it is then
ignored by the metrics). Word order follows ``LyricBlock.get_words()``.
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Optional

REPO_ROOT = Path(__file__).resolve().parents[2]


def split_words(text: str) -> list[str]:
    """Same tokenization as ``LyricBlock.get_words``."""
    return re.findall(r"\S+", text or "")


def _resolve(path: str, base: Path) -> str:
    candidate = Path(path)
    if not candidate.is_absolute():
        candidate = base / candidate
    return str(candidate)


def reference_from_project(
    project_dir: str | Path,
    *,
    song_id: Optional[str] = None,
    trusted: str = "all",
    audio: Optional[str] = None,
    language: str = "ja",
) -> dict:
    """Build a reference from a corrected EasyKaraoke ``project.json``.

    ``trusted``:
      - ``"all"``: every positioned block is ground truth (fully manual project).
      - ``"manual"``: only blocks with ``timing_source == "manual"`` or ``anchor``.
    """
    project_dir = Path(project_dir)
    if not project_dir.is_absolute():
        project_dir = REPO_ROOT / project_dir
    data = json.loads((project_dir / "project.json").read_text(encoding="utf-8"))
    audio_path = audio or data.get("vocals_file") or (data.get("stems") or {}).get("vocals")
    if not audio_path:
        raise ValueError(f"{project_dir}: no vocals stem in project")
    blocks = []
    for block in data["blocks"]:
        words = split_words(block.get("text", ""))
        timings = block.get("word_timings") or []
        is_trusted = trusted == "all" or (
            block.get("timing_source") == "manual" or bool(block.get("anchor"))
        )
        ref_words: list[Optional[dict]] = [None] * len(words)
        if is_trusted and len(timings) == len(words):
            for index, timing in enumerate(timings):
                start = float(timing["start_time"])
                end = float(timing["end_time"])
                if end > start:
                    ref_words[index] = {
                        "word": words[index],
                        "start": start,
                        "end": end,
                    }
        blocks.append(
            {
                "text": block.get("text", ""),
                "words": ref_words,
                "start": float(block.get("start_time", 0.0)),
                "end": float(block.get("end_time", 0.0)),
            }
        )
    return {
        "song_id": song_id or project_dir.name,
        "language": language,
        "audio": _resolve(audio_path, project_dir),
        "blocks": blocks,
    }


def load_reference(entry: dict, manifest_dir: Path) -> dict:
    """Load one manifest entry (``project`` or ``ultrastar`` kind).

    Optional ``mix`` adds the full-mix path next to the vocals ``audio``.
    """
    reference = _load_reference(entry, manifest_dir)
    if entry.get("mix"):
        reference["mix"] = _resolve(entry["mix"], manifest_dir)
    return reference


def _load_reference(entry: dict, manifest_dir: Path) -> dict:
    kind = entry.get("kind", "project")
    if kind == "project":
        return reference_from_project(
            _resolve(entry["project"], manifest_dir),
            song_id=entry.get("id"),
            trusted=entry.get("trusted", "all"),
            audio=_resolve(entry["audio"], manifest_dir) if entry.get("audio") else None,
            language=entry.get("language", "ja"),
        )
    if kind == "ultrastar":
        from build_tools.sync_bench.ultrastar import reference_from_ultrastar

        return reference_from_ultrastar(
            _resolve(entry["txt"], manifest_dir),
            audio=_resolve(entry["audio"], manifest_dir),
            song_id=entry.get("id"),
            language=entry.get("language", "ja"),
            offset_s=float(entry.get("offset_s", 0.0)),
        )
    raise ValueError(f"unknown reference kind {kind!r}")


def reference_word_count(reference: dict) -> int:
    return sum(1 for block in reference["blocks"] for word in block["words"] if word)
