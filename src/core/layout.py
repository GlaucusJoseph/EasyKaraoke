"""Automatic slot assignment based on on-screen overlap."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, Iterable, Tuple

from src.models.lyrics import LyricBlock, LyricsModel
from src.utils.layout import SLOT_LOWER, SLOT_UPPER
from src.utils.preview_overlay import effective_block_window

# Shortest time a phrase stays on screen when the next one in its line cuts it.
MIN_VISIBLE_SECONDS = 0.01


@dataclass(frozen=True)
class SlotAssignment:
    """Result of :func:`assign_slots`."""

    slots: Dict[int, str] = field(default_factory=dict)  # block id → slot
    # Blocks that overlap with BOTH slots still on screen (three lines at once).
    conflicts: int = 0

    def count(self, slot: str) -> int:
        return sum(1 for s in self.slots.values() if s == slot)


def assign_slots(
    blocks: Iterable[LyricBlock], timing_offset_seconds: float = 0.0
) -> SlotAssignment:
    """Assign upper/lower slots to positioned blocks.

    Blocks are visited by on-screen start time (pre-roll included). A block
    that overlaps the previous one takes the other slot; otherwise it starts
    a new chain in the upper slot. Unpositioned blocks are left out.
    """
    windows = sorted(
        (
            (*effective_block_window(b, timing_offset_seconds), b.id)
            for b in blocks
            if b.is_positioned()
        ),
        key=lambda w: (w[0], w[2]),
    )

    slots: Dict[int, str] = {}
    slot_end = {SLOT_UPPER: float("-inf"), SLOT_LOWER: float("-inf")}
    prev_slot = None
    prev_end = float("-inf")
    conflicts = 0

    for start, end, block_id in windows:
        if prev_slot is not None and prev_end > start:
            slot = SLOT_LOWER if prev_slot == SLOT_UPPER else SLOT_UPPER
            if slot_end[slot] > start:
                conflicts += 1
        else:
            slot = SLOT_UPPER
        slots[block_id] = slot
        slot_end[slot] = end
        prev_slot, prev_end = slot, end

    return SlotAssignment(slots=slots, conflicts=conflicts)


def compute_display_windows(
    model: LyricsModel, timing_offset_seconds: float = 0.0
) -> Dict[int, Tuple[float, float]]:
    """On-screen ``(start, end)`` of every positioned block.

    With pre-roll (negative offset) a phrase appears up to ``-offset`` seconds
    before it is sung, but never on top of the previous phrase drawn at the
    same height: it waits until that line is free (as DAM/Joysound do). If the
    line is still busy when the phrase must start being sung, the previous
    phrase is cut at that moment. Legacy positive offsets shift every window.
    """
    blocks = sorted(
        model.get_positioned_blocks(), key=lambda b: (b.start_time, b.id)
    )
    offset = float(timing_offset_seconds or 0.0)
    if offset >= 0:
        return {b.id: effective_block_window(b, offset) for b in blocks}

    preroll = -offset
    windows: Dict[int, Tuple[float, float]] = {}
    last_in_line: Dict[int, int] = {}  # vertical position (%) → block id
    for block in blocks:
        line = model.resolve_block_position(block)["y"]
        start = max(0.0, block.start_time - preroll)
        previous = last_in_line.get(line)
        if previous is not None:
            prev_start, prev_end = windows[previous]
            if prev_end > start:
                # Wait for the line to be free, but appear by the time it is sung
                start = max(start, min(prev_end, block.start_time))
                if prev_end > start:
                    windows[previous] = (
                        prev_start,
                        max(prev_start + MIN_VISIBLE_SECONDS, start),
                    )
        windows[block.id] = (start, max(block.end_time, start + MIN_VISIBLE_SECONDS))
        last_in_line[line] = block.id
    return windows
