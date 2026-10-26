"""Dubious-word review helpers (PLAN_AUTO_SYNC_HIBRIDO Fase 7). Pure.

A word is dubious when Auto-Sync left a confidence below the threshold.
Accepting a word records human confirmation as ``score = 1.0``; manually
edited words lose their score and stop being dubious too.
"""

from __future__ import annotations

from dataclasses import dataclass, replace
from typing import Optional, Sequence

from src.models import LyricBlock, WordTiming

DEFAULT_DUBIOUS_THRESHOLD = 0.5
ACCEPTED_SCORE = 1.0


@dataclass(frozen=True)
class DubiousTarget:
    block_id: int
    word_index: int
    start_time: float


def is_dubious(word: WordTiming, threshold: float = DEFAULT_DUBIOUS_THRESHOLD) -> bool:
    return word.score is not None and float(word.score) < threshold


def dubious_targets(
    blocks: Sequence[LyricBlock], threshold: float = DEFAULT_DUBIOUS_THRESHOLD
) -> list[DubiousTarget]:
    """Every dubious word of positioned blocks, in time order."""
    targets = [
        DubiousTarget(block.id, index, float(word.start_time))
        for block in blocks
        if block.is_positioned()
        for index, word in enumerate(block.word_timings or [])
        if is_dubious(word, threshold)
    ]
    return sorted(targets, key=lambda t: (t.start_time, t.block_id, t.word_index))


def next_dubious_target(
    blocks: Sequence[LyricBlock],
    after_time: float,
    *,
    threshold: float = DEFAULT_DUBIOUS_THRESHOLD,
) -> Optional[DubiousTarget]:
    """First dubious word starting after ``after_time``; wraps to the first one."""
    targets = dubious_targets(blocks, threshold)
    for target in targets:
        if target.start_time > after_time + 1e-3:
            return target
    return targets[0] if targets else None


def accept_word(timings: Sequence[WordTiming], index: int) -> tuple[WordTiming, ...]:
    """Mark word ``index`` as human-confirmed without moving it."""
    return tuple(
        replace(word, score=ACCEPTED_SCORE) if i == index else word
        for i, word in enumerate(timings)
    )
