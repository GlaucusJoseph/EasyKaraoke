"""Pure layout helpers for the timeline's unpositioned-block rail."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Optional, Sequence

from PyQt6.QtCore import QCoreApplication

RAIL_HEIGHT = 26
RAIL_CHIP_MAX = 8
_CHIP_GAP = 4
_CHIP_MIN_WIDTH = 60
_CHIP_MAX_WIDTH = 180


@dataclass(frozen=True)
class RailChip:
    """Displayed rail chip geometry and its source block id."""

    block_id: int
    label: str
    x: int
    width: int


def _chip_label(text: str, width: int) -> str:
    """Create an elided display label without changing the source text."""
    label = " ".join((text or "").splitlines()).strip() or QCoreApplication.translate("TimelineRail", "(no text)")
    max_chars = max(8, width // 8)
    if len(label) <= max_chars:
        return label
    return f"{label[: max_chars - 1]}…"


def layout_rail_chips(
    blocks: Sequence,
    *,
    rail_x: int,
    rail_width: int,
    max_chips: int = RAIL_CHIP_MAX,
) -> tuple[tuple[RailChip, ...], int]:
    """Return visible chips and the number hidden due to the capacity limit."""
    unpositioned = [block for block in blocks if not block.is_positioned()]
    visible = unpositioned[: max(0, max_chips)]
    overflow = max(0, len(unpositioned) - len(visible))
    if not visible or rail_width <= 0:
        return (), overflow

    available = max(1, rail_width - _CHIP_GAP * (len(visible) - 1))
    chip_width = min(
        _CHIP_MAX_WIDTH,
        max(_CHIP_MIN_WIDTH, available // len(visible)),
    )
    chips = tuple(
        RailChip(
            block_id=block.id,
            label=_chip_label(block.text, chip_width),
            x=rail_x + index * (chip_width + _CHIP_GAP),
            width=chip_width,
        )
        for index, block in enumerate(visible)
    )
    return chips, overflow


def chip_at(
    chips: Sequence[RailChip],
    x: int,
    y: int,
    *,
    rail_y: int,
    rail_height: int = RAIL_HEIGHT,
) -> Optional[RailChip]:
    """Return the chip under ``(x, y)`` or ``None`` outside the rail."""
    if y < rail_y or y >= rail_y + rail_height:
        return None
    return next(
        (chip for chip in chips if chip.x <= x < chip.x + chip.width),
        None,
    )
