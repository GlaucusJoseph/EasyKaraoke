"""Pure helpers for live karaoke subtitle overlay (preview, no FFmpeg burn)."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Iterable, List, Optional, Sequence, Tuple

from src.models.lyrics import LyricBlock, WordTiming


@dataclass(frozen=True)
class OverlayWord:
    """One display word with karaoke state at a playback time."""

    text: str
    sung: bool  # True = primary/sung color; False = secondary/waiting


def effective_block_window(
    block: LyricBlock, timing_offset_seconds: float = 0.0
) -> Tuple[float, float]:
    """Match SubtitleGenerator dialogue window (legacy shift vs pre-roll)."""
    offset = float(timing_offset_seconds or 0.0)
    if offset < 0:
        start = block.start_time + offset  # offset negative → earlier
        end = block.end_time
    else:
        start = block.start_time + offset
        end = block.end_time + offset

    if start < 0:
        start = 0.0
    if end <= start:
        end = start + 0.01
    return start, end


def find_active_block(
    blocks: Sequence[LyricBlock],
    current_time: float,
    timing_offset_seconds: float = 0.0,
) -> Optional[LyricBlock]:
    """Return the first positioned block whose effective window contains ``t``."""
    for block in blocks:
        if not block.is_positioned():
            continue
        start, end = effective_block_window(block, timing_offset_seconds)
        if start <= current_time <= end:
            return block
    return None


def _display_text(text: str, uppercase: bool) -> str:
    return text.upper() if uppercase else text


def karaoke_words_from_timings(
    words: Sequence[str],
    timings: Sequence[WordTiming],
    current_time: float,
) -> List[OverlayWord]:
    """Map word timings to sung/unsung colors at ``current_time``."""
    result: List[OverlayWord] = []
    n = min(len(words), len(timings))
    for i in range(n):
        # Sung once the word has started (approx ASS \\kf fill)
        sung = current_time >= timings[i].start_time
        result.append(OverlayWord(text=words[i], sung=sung))
    for i in range(n, len(words)):
        result.append(OverlayWord(text=words[i], sung=False))
    return result


def karaoke_words_from_progress(text: str, progress: float) -> List[OverlayWord]:
    """Split ``text`` into words; first ``progress`` fraction marked sung."""
    parts = text.split()
    if not parts:
        return []
    progress = max(0.0, min(1.0, float(progress)))
    sung_count = int(round(progress * len(parts)))
    return [OverlayWord(text=w, sung=(i < sung_count)) for i, w in enumerate(parts)]


def build_overlay_words(
    block: LyricBlock,
    current_time: float,
    styles: dict,
    *,
    uppercase: bool = False,
    timing_offset_seconds: float = 0.0,
) -> List[OverlayWord]:
    """Build karaoke word list for overlay painting.

    Prefer ``word_timings`` when present and aligned; else effects.highlight
    progress across the effective block window; else plain (all primary color).
    """
    raw_words = block.get_words()
    display_words = [_display_text(w, uppercase) for w in raw_words]

    if block.has_word_timings() and len(block.word_timings) == len(raw_words):
        offset = float(timing_offset_seconds or 0.0)
        adjusted = [
            WordTiming(
                word=wt.word,
                start_time=max(0.0, wt.start_time + offset),
                end_time=max(0.0, wt.end_time + offset),
            )
            for wt in block.word_timings
        ]
        return karaoke_words_from_timings(display_words, adjusted, current_time)

    effects = (styles or {}).get("effects", {}) or {}
    highlight = effects.get("highlight", {}) or {}
    if highlight.get("enabled"):
        start, end = effective_block_window(block, timing_offset_seconds)
        duration = end - start
        progress = (current_time - start) / duration if duration > 0 else 1.0
        text = (
            " ".join(display_words)
            if display_words
            else _display_text(block.text, uppercase)
        )
        return karaoke_words_from_progress(text, progress)

    text = (
        " ".join(display_words)
        if display_words
        else _display_text(block.text, uppercase)
    )
    if not text:
        return []
    return [OverlayWord(text=w, sung=True) for w in text.split()]


def sorted_positioned_blocks(blocks: Iterable[LyricBlock]) -> List[LyricBlock]:
    """Positioned blocks sorted by start time (stable overlay lookup)."""
    positioned = [b for b in blocks if b.is_positioned()]
    return sorted(positioned, key=lambda b: b.start_time)
