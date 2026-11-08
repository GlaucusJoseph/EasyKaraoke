"""UltraStar ``.txt`` → benchmark reference.

UltraStar notes are timed in beats: ``t = GAP/1000 + beat * 60 / (BPM * 4)``.
A syllable starting with a space opens a new word; ``-`` lines break phrases.
The UltraStar text itself becomes the lyrics, so no remapping is needed.
"""

from __future__ import annotations

from pathlib import Path
from typing import Optional

_NOTE_TYPES = {":", "*", "F", "R", "G"}


def _read_text(path: Path) -> str:
    raw = path.read_bytes()
    for encoding in ("utf-8-sig", "cp1252", "latin-1"):
        try:
            return raw.decode(encoding)
        except UnicodeDecodeError:
            continue
    return raw.decode("utf-8", errors="replace")


def parse_ultrastar(text: str) -> dict:
    """Parse headers and phrases → ``{"headers", "phrases": [[syllable...]]}``.

    Each syllable is ``{"text", "start", "end"}`` in seconds (GAP applied).
    """
    headers: dict[str, str] = {}
    notes: list[tuple[str, int, int, str]] = []
    breaks: list[int] = []
    for raw_line in text.splitlines():
        line = raw_line.rstrip("\r\n")
        if not line:
            continue
        if line.startswith("#"):
            key, _, value = line[1:].partition(":")
            headers[key.strip().upper()] = value.strip()
            continue
        if line.startswith("E"):
            break
        tag = line[0]
        if tag in _NOTE_TYPES:
            parts = line[1:].lstrip(" ").split(" ", 3)
            if len(parts) < 3:
                continue
            start_beat, length = int(parts[0]), int(parts[1])
            syllable = parts[3] if len(parts) > 3 else ""
            notes.append((tag, start_beat, length, syllable))
        elif tag == "-":
            fields = line[1:].split()
            breaks.append(int(fields[0]) if fields else (notes[-1][1] if notes else 0))
    if "BPM" not in headers:
        raise ValueError("UltraStar file without #BPM")
    bpm = float(headers["BPM"].replace(",", "."))
    gap_s = float(headers.get("GAP", "0").replace(",", ".")) / 1000.0
    beat_s = 60.0 / (bpm * 4.0)

    phrases: list[list[dict]] = [[]]
    break_iter = iter(sorted(breaks))
    next_break = next(break_iter, None)
    for _tag, start_beat, length, syllable in notes:
        while next_break is not None and start_beat >= next_break:
            if phrases[-1]:
                phrases.append([])
            next_break = next(break_iter, None)
        start = gap_s + start_beat * beat_s
        end = gap_s + (start_beat + max(length, 1)) * beat_s
        phrases[-1].append({"text": syllable, "start": start, "end": end})
    return {"headers": headers, "phrases": [p for p in phrases if p]}


def syllables_to_words(syllables: list[dict]) -> list[dict]:
    """Join syllables into words; ``~`` continuation syllables extend the word."""
    words: list[dict] = []
    for syllable in syllables:
        text = syllable["text"]
        new_word = not words or text.startswith(" ") or words[-1]["text"].endswith(" ")
        clean = text.strip()
        if clean in ("~", "-", ""):
            if words:
                words[-1]["end"] = syllable["end"]
            continue
        clean = clean.lstrip("~")
        if new_word:
            words.append(
                {
                    "text": clean,
                    "start": syllable["start"],
                    "end": syllable["end"],
                    "syllables": [dict(syllable, text=clean)],
                }
            )
        else:
            words[-1]["text"] += clean
            words[-1]["end"] = syllable["end"]
            words[-1]["syllables"].append(dict(syllable, text=clean))
    return words


def reference_from_ultrastar(
    txt_path: str | Path,
    *,
    audio: Optional[str] = None,
    song_id: Optional[str] = None,
    language: str = "ja",
    offset_s: float = 0.0,
) -> dict:
    """Reference with UltraStar phrases as lyric blocks."""
    path = Path(txt_path)
    parsed = parse_ultrastar(_read_text(path))
    blocks = []
    for phrase in parsed["phrases"]:
        words = syllables_to_words(phrase)
        if not words:
            continue
        blocks.append(
            {
                "text": " ".join(word["text"] for word in words),
                "start": words[0]["start"] + offset_s,
                "end": words[-1]["end"] + offset_s,
                "words": [
                    {
                        "word": word["text"],
                        "start": word["start"] + offset_s,
                        "end": word["end"] + offset_s,
                        "syllables": [
                            {
                                "text": s["text"],
                                "start": s["start"] + offset_s,
                                "end": s["end"] + offset_s,
                            }
                            for s in word["syllables"]
                        ],
                    }
                    for word in words
                ],
            }
        )
    return {
        "song_id": song_id or path.stem,
        "language": language,
        "audio": audio,
        "blocks": blocks,
        "source": "ultrastar",
        "headers": parsed["headers"],
    }
