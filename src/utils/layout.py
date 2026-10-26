"""Screen layout of lyric blocks (vertical slots), independent from styles.

Each block sits in one of two slots. When consecutive blocks overlap on
screen (e.g. pre-roll), they alternate slots so the next line is already
visible while the current one is being sung; readers always go top → bottom.
"""

from __future__ import annotations

from typing import Any, Dict, Optional, Tuple

SLOT_UPPER = "upper"
SLOT_LOWER = "lower"
SLOTS = (SLOT_UPPER, SLOT_LOWER)

# Slot used by blocks that were never assigned one.
DEFAULT_SLOT = SLOT_LOWER

# Vertical centre of each slot, in % of the frame height.
DEFAULT_LAYOUT: Dict[str, int] = {
    "upper_y": 45,
    "lower_y": 75,
}


def _clamp_percent(value: Any, default: int) -> int:
    try:
        return max(0, min(100, int(value)))
    except (TypeError, ValueError):
        return default


def normalize_slot(slot: Any) -> Optional[str]:
    """Return a valid slot key, or None (unassigned)."""
    return slot if slot in SLOTS else None


def normalize_layout(layout: Optional[Dict[str, Any]]) -> Dict[str, int]:
    """Fill missing keys with defaults and clamp to 0–100."""
    data = layout if isinstance(layout, dict) else {}
    return {
        key: _clamp_percent(data.get(key, default), default)
        for key, default in DEFAULT_LAYOUT.items()
    }


def slot_y_percent(layout: Optional[Dict[str, Any]], slot: Optional[str]) -> int:
    """Vertical centre (%) of ``slot``; unassigned blocks use ``DEFAULT_SLOT``."""
    resolved = normalize_slot(slot) or DEFAULT_SLOT
    return normalize_layout(layout)[f"{resolved}_y"]


def slot_pixel_coords(
    layout: Optional[Dict[str, Any]],
    slot: Optional[str],
    width: int = 1920,
    height: int = 1080,
) -> Tuple[int, int]:
    """Absolute centre point of ``slot`` (horizontally centred)."""
    return (width // 2, int(height * slot_y_percent(layout, slot) / 100))
