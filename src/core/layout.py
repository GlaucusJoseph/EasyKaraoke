"""Automatic slot assignment based on on-screen overlap."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, Iterable

from src.models.lyrics import LyricBlock
from src.utils.layout import SLOT_LOWER, SLOT_UPPER
from src.utils.preview_overlay import effective_block_window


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
