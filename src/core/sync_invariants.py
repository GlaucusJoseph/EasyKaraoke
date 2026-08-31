"""Pure structural checks and defensive normalization for Auto-sync timings."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Iterable, Sequence

from src.models import LyricBlock

MIN_POSITIONED_DURATION_S = 0.02
DEFAULT_MAX_WORD_DURATION_S = 2.0
DEFAULT_MAX_BLOCK_DURATION_S = 20.0


@dataclass(frozen=True)
class SyncViolation:
    """A machine-readable timing invariant violation."""

    code: str
    block_id: int
    other_block_id: int | None = None
    detail: str = ""
    word_index: int | None = None

    def to_dict(self) -> dict:
        result = {
            "code": self.code,
            "block_id": self.block_id,
        }
        if self.other_block_id is not None:
            result["other_block_id"] = self.other_block_id
        if self.detail:
            result["detail"] = self.detail
        if self.word_index is not None:
            result["word_index"] = self.word_index
        return result


def _positioned_blocks(blocks: Sequence[LyricBlock]) -> list[LyricBlock]:
    return [block for block in blocks if block.is_positioned()]


def verify_monotonic(blocks: Sequence[LyricBlock]) -> list[SyncViolation]:
    """Return violations where a later positioned block starts earlier."""
    positioned = _positioned_blocks(blocks)
    return [
        SyncViolation(
            code="monotonicity",
            block_id=current.id,
            other_block_id=previous.id,
            detail="later block starts before previous block",
        )
        for previous, current in zip(positioned, positioned[1:])
        if current.start_time < previous.start_time
    ]


def verify_no_nesting(blocks: Sequence[LyricBlock]) -> list[SyncViolation]:
    """Return every pair where one positioned block strictly contains another."""
    positioned = _positioned_blocks(blocks)
    violations: list[SyncViolation] = []
    for index, outer in enumerate(positioned):
        for inner in positioned[index + 1 :]:
            outer_contains_inner = (
                outer.start_time < inner.start_time
                and inner.end_time < outer.end_time
            )
            inner_contains_outer = (
                inner.start_time < outer.start_time
                and outer.end_time < inner.end_time
            )
            if outer_contains_inner or inner_contains_outer:
                violations.append(
                    SyncViolation(
                        code="nesting",
                        block_id=inner.id,
                        other_block_id=outer.id,
                        detail="positioned block is contained by another",
                    )
                )
    return violations


def verify_identity_mapping(
    blocks: Sequence[LyricBlock], segments_in: Sequence[dict]
) -> bool:
    """Require a unique one-to-one mapping between text blocks and input IDs."""
    block_ids = [
        block.id for block in blocks if (block.text or "").strip()
    ]
    segment_ids = [segment.get("_block_id") for segment in segments_in]
    return (
        all(block_id is not None for block_id in segment_ids)
        and len(block_ids) == len(segment_ids)
        and len(set(block_ids)) == len(block_ids)
        and len(set(segment_ids)) == len(segment_ids)
        and set(block_ids) == set(segment_ids)
    )


def verify_duration_limits(
    blocks: Sequence[LyricBlock],
    *,
    max_word_duration: float = DEFAULT_MAX_WORD_DURATION_S,
    max_block_duration: float = DEFAULT_MAX_BLOCK_DURATION_S,
) -> list[SyncViolation]:
    """Return suspiciously long block or word spans without changing timings."""
    violations: list[SyncViolation] = []
    for block in _positioned_blocks(blocks):
        if block.duration() > max_block_duration:
            violations.append(
                SyncViolation(
                    code="block_duration_limit",
                    block_id=block.id,
                    detail=f"duration exceeds {max_block_duration:.3f}s",
                )
            )
        for index, word in enumerate(block.word_timings or []):
            if word.end_time - word.start_time > max_word_duration:
                violations.append(
                    SyncViolation(
                        code="word_duration_limit",
                        block_id=block.id,
                        detail=f"word {index} exceeds {max_word_duration:.3f}s",
                        word_index=index,
                    )
                )
    return violations


def clamp_suspicious_durations(
    blocks: Sequence[LyricBlock],
    *,
    max_word_duration: float = DEFAULT_MAX_WORD_DURATION_S,
    max_block_duration: float = DEFAULT_MAX_BLOCK_DURATION_S,
) -> list[int]:
    """Clamp extreme spans and return block IDs that were made dubious."""
    suspicious: set[int] = set()
    for block in _positioned_blocks(blocks):
        if block.duration() > max_block_duration:
            block.end_time = block.start_time + max_block_duration
            suspicious.add(block.id)
        for word in block.word_timings or []:
            if word.end_time - word.start_time > max_word_duration:
                word.end_time = min(
                    word.start_time + max_word_duration,
                    block.end_time,
                )
                suspicious.add(block.id)
    return sorted(suspicious)


def enforce_monotonic(blocks: Sequence[LyricBlock]) -> list[int]:
    """Shift overlapping positioned blocks forward in document order.

    The returned IDs identify blocks changed by this defensive safety net so
    callers can report the normalization instead of hiding it.
    """
    adjusted: list[int] = []
    previous_end: float | None = None
    for block in _positioned_blocks(blocks):
        if previous_end is not None and block.start_time < previous_end:
            delta = previous_end - block.start_time
            duration = max(
                block.end_time - block.start_time,
                MIN_POSITIONED_DURATION_S,
            )
            block.start_time = previous_end
            block.end_time = previous_end + duration
            for word in block.word_timings or []:
                word.start_time += delta
                word.end_time += delta
            adjusted.append(block.id)
        previous_end = block.end_time
    return adjusted


def violations_to_dict(violations: Iterable[SyncViolation]) -> list[dict]:
    """Serialize violations for quality reports and diagnostic JSON."""
    return [violation.to_dict() for violation in violations]
