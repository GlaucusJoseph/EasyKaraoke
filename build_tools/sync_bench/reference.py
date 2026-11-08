"""Benchmark references: songs with word-level ground truth.

A reference is a plain dict::

    {
        "song_id": str,
        "language": str,
        "audio": str | None,    # vocals path (None: separated from "mix" later)
        "mix": str,             # optional full mix (the song as users give it)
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
from typing import Callable, Optional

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
    stems = data.get("stems") or {}
    audio_path = audio or data.get("vocals_file") or stems.get("vocals")
    mix_path = stems.get("mix") or data.get("media_file")
    blocks = []
    for block in data["blocks"]:
        words = split_words(block.get("text", ""))
        timings = block.get("word_timings") or []
        manual_block = block.get("timing_source") == "manual" or bool(block.get("anchor"))
        is_trusted = trusted == "all" or manual_block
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
                        # Human-touched: the line was moved by hand, or the word
                        # has no engine score (edited words lose it; hand-timed
                        # projects never had one). Accepted-as-is engine output
                        # is not "verified": it would favor the engine that
                        # produced it.
                        "verified": manual_block or timing.get("score") is None,
                    }
        blocks.append(
            {
                "text": block.get("text", ""),
                "words": ref_words,
                "start": float(block.get("start_time", 0.0)),
                "end": float(block.get("end_time", 0.0)),
                # Display-only Japanese script / kana reading (the app's
                # "Auto" language detection looks at them).
                "alt_text": block.get("alt_text"),
                "reading_text": block.get("reading_text"),
            }
        )
    reference = {
        "song_id": song_id or project_dir.name,
        "language": language,
        "audio": _resolve(audio_path, project_dir) if audio_path else None,
        "blocks": blocks,
    }
    if mix_path:
        reference["mix"] = _resolve(mix_path, project_dir)
    return reference


def load_reference(entry: dict, manifest_dir: Path) -> dict:
    """Load one manifest entry (``project`` or ``ultrastar`` kind).

    Optional ``mix`` sets (or overrides the project's) full-mix path.
    """
    reference = _load_reference(entry, manifest_dir)
    if entry.get("mix"):
        reference["mix"] = _resolve(entry["mix"], manifest_dir)
    return reference


def ensure_vocals(
    reference: dict,
    cache_dir: str | Path,
    *,
    separate: Optional[Callable[[str, str | Path], str]] = None,
) -> dict:
    """Fill ``reference["audio"]`` by separating the mix when no vocals stem exists.

    Mirrors the product: users give the full song, the app separates the voice.
    The separated stem is cached (keyed by file + model) under ``cache_dir``.
    """
    if reference.get("audio"):
        return reference
    mix = reference.get("mix")
    if not mix:
        raise ValueError(f"{reference['song_id']}: neither vocals nor mix audio")
    if separate is None:
        from src.core.separation import separate_vocals as separate
    reference["audio"] = separate(mix, cache_dir)
    reference["vocals_separated"] = True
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
            audio=_resolve(entry["audio"], manifest_dir) if entry.get("audio") else None,
            song_id=entry.get("id"),
            language=entry.get("language", "ja"),
            offset_s=float(entry.get("offset_s", 0.0)),
        )
    if kind == "jamendo":
        from build_tools.sync_bench.jamendo import reference_from_jamendo

        return reference_from_jamendo(entry["metadata"], entry["name"])
    raise ValueError(f"unknown reference kind {kind!r}")


def reference_word_count(reference: dict) -> int:
    return sum(1 for block in reference["blocks"] for word in block["words"] if word)
