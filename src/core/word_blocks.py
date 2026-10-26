"""Pure helpers for editing word-level timings."""

from __future__ import annotations

from typing import Sequence

from src.core.timing_ops import distribute_words_evenly, fit_word_timings
from src.models import LyricBlock, LyricsModel, WordTiming


def build_word_blocks_model(
    block: LyricBlock, word_timings: Sequence[WordTiming]
) -> LyricsModel:
    """Build one positioned temporary block per display word."""
    word_blocks_model = LyricsModel()
    words = block.get_words()
    existing = list(word_timings)
    distributed = distribute_words_evenly(
        words, start=block.start_time, end=block.end_time
    )
    word_blocks_model._word_parent_span = (block.start_time, block.end_time)
    # Index-aligned Auto-Sync confidences so the word view can flag dubious words.
    word_blocks_model._word_scores = [
        existing[i].score if i < len(existing) and existing[i] is not None else None
        for i in range(len(words))
    ]

    for index, word in enumerate(words):
        timing = (
            existing[index]
            if index < len(existing) and existing[index] is not None
            else distributed[index]
        )
        word_blocks_model.add_block(
            text=word,
            start_time=timing.start_time,
            end_time=timing.end_time,
        )
    return word_blocks_model


def apply_timings_to_word_blocks_model(
    word_blocks_model: LyricsModel,
    block: LyricBlock,
    word_timings: Sequence[WordTiming],
) -> None:
    """Apply word timings to the temporary model, repairing its range."""
    word_blocks = word_blocks_model.get_blocks()
    repaired = fit_word_timings(
        word_timings,
        start=block.start_time,
        end=block.end_time,
    )
    for index, word_block in enumerate(word_blocks):
        if index < len(repaired):
            timing = repaired[index]
            word_blocks_model.update_block(
                word_block.id,
                start_time=timing.start_time,
                end_time=timing.end_time,
            )
        else:
            word_blocks_model.update_block(
                word_block.id,
                start_time=block.start_time,
                end_time=block.start_time + 0.1,
            )


def upsert_word_timing(
    word_timings: list[WordTiming],
    index: int,
    word: str,
    start_time: float,
    end_time: float,
) -> list[WordTiming]:
    """Insert or replace a word timing at ``index``."""
    timing = WordTiming(word=word, start_time=start_time, end_time=end_time)
    if index < len(word_timings):
        word_timings[index] = timing
    else:
        word_timings.append(timing)
    return word_timings


def word_timings_from_block_model(
    word_blocks_model: LyricsModel,
    words: Sequence[str],
    previous: Sequence[WordTiming] = (),
) -> tuple[WordTiming, ...]:
    """Read temporary word blocks back into ordered, fitted timings.

    With ``previous`` timings, syllables are carried over (and rescaled by the
    fit) and untouched words keep their score; a moved word loses its
    Auto-Sync score because its timing is now the user's.
    """
    raw = tuple(
        _carry(words[index], word_block, previous[index] if index < len(previous) else None)
        for index, word_block in enumerate(word_blocks_model.get_blocks())
        if index < len(words)
    )
    blocks = word_blocks_model.get_blocks()
    parent_span = getattr(word_blocks_model, "_word_parent_span", None)
    if parent_span is None and blocks:
        parent_span = (
            min(block.start_time for block in blocks),
            max(block.end_time for block in blocks),
        )
    if parent_span is None:
        return raw
    return tuple(
        fit_word_timings(
            raw,
            start=float(parent_span[0]),
            end=float(parent_span[1]),
        )
    )


def _carry(word: str, word_block, previous: WordTiming | None) -> WordTiming:
    start, end = word_block.start_time, word_block.end_time
    if previous is None or previous.word != word:
        return WordTiming(word=word, start_time=start, end_time=end)
    moved = abs(previous.start_time - start) > 1e-6 or abs(previous.end_time - end) > 1e-6
    return WordTiming(
        word=word,
        start_time=start,
        end_time=end,
        score=None if moved else previous.score,
        syllables=previous.syllables,
    )


__all__ = [
    "apply_timings_to_word_blocks_model",
    "build_word_blocks_model",
    "upsert_word_timing",
    "word_timings_from_block_model",
]
