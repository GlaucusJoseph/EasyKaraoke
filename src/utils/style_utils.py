"""Utilities for working with karaoke subtitle styles.

This module centralizes style merging logic so the UI and preview can use the
same deterministic rules.
"""

from __future__ import annotations

from copy import deepcopy
from typing import Any, Dict, Tuple, Union

DEFAULT_GLOBAL_STYLES: Dict[str, Any] = {
    "text_color": "#FFFFFF",  # White for sung words (primary color)
    "font_family": "Arial",
    "font_size": 48,
    "position": "Abajo",
    # Text outline / border (stroke)
    # Used by ASS generation (OutlineColour + Outline) and MoviePy (stroke_color/width)
    "stroke_color": "#000000",  # Black outline
    "stroke_width": 2,  # Outline width (pixels)
    # Karaoke colors: primary (sung) and secondary (not sung)
    # Primary color (text_color): White with black outline for sung words
    # Secondary color: Gray for unsung words (before they are sung)
    "karaoke_secondary_color": "#808080",  # Gray for unsung words
    # Effects are optional; keep empty by default
    "effects": {},
}

# Preset vertical percentages (horizontal always centered at 50)
POSITION_PRESET_Y = {
    "top": 15,
    "center": 50,
    "bottom": 85,
}

PositionValue = Union[Dict[str, Any], str, int, float, None]


def _clamp_percent(value: Any, default: int = 50) -> int:
    try:
        return max(0, min(100, int(value)))
    except (TypeError, ValueError):
        return default


def position_preset_to_percentage(position: str) -> Dict[str, int]:
    """Convert a position preset name to ``{"x", "y"}`` percentages (0–100).

    Accepts Spanish/English names (Abajo/Bottom, Centro/Center, Arriba/Top).
    Unknown values default to center.
    """
    p = str(position).strip().lower()
    x = 50
    if p in ("top", "arriba") or "arriba" in p:
        return {"x": x, "y": POSITION_PRESET_Y["top"]}
    if p in ("bottom", "abajo") or "abajo" in p or "bottom" in p:
        return {"x": x, "y": POSITION_PRESET_Y["bottom"]}
    if p in ("center", "centro", "middle"):
        return {"x": x, "y": POSITION_PRESET_Y["center"]}
    # Word-boundary "top" (avoid matching substrings like "stop")
    if p == "top" or p.startswith("top ") or p.endswith(" top"):
        return {"x": x, "y": POSITION_PRESET_Y["top"]}
    return {"x": x, "y": POSITION_PRESET_Y["center"]}


def normalize_position(position: PositionValue) -> Dict[str, int]:
    """Normalize any stored position value to ``{"x", "y"}`` percentages (0–100).

    Accepts:
    - dict with ``x`` / ``y`` keys
    - int/float (legacy vertical-only; horizontal centered)
    - str preset name
    - None → center
    """
    if position is None:
        return {"x": 50, "y": 50}
    if isinstance(position, dict):
        return {
            "x": _clamp_percent(position.get("x", 50)),
            "y": _clamp_percent(position.get("y", 50)),
        }
    if isinstance(position, (int, float)) and not isinstance(position, bool):
        return {"x": 50, "y": _clamp_percent(position)}
    return position_preset_to_percentage(str(position))


def percentage_to_position_preset_key(x: int, y: int) -> str:
    """Map percentages to an English preset key: Top, Center, Bottom, or Custom.

    UI layers should pass the result through ``tr()`` for display.
    """
    x_i = _clamp_percent(x)
    y_i = _clamp_percent(y)
    if 40 <= x_i <= 60:
        if y_i <= 25:
            return "Top"
        if y_i >= 75:
            return "Bottom"
        if 40 <= y_i <= 60:
            return "Center"
    return "Custom"


def position_to_pixel_coords(
    position: PositionValue,
    width: int = 1920,
    height: int = 1080,
) -> Tuple[int, int]:
    """Convert a position value to absolute pixel coordinates (center point)."""
    pos = normalize_position(position)
    x = int(width * pos["x"] / 100)
    y = int(height * pos["y"] / 100)
    return (x, y)


def position_to_ass_alignment(position: PositionValue) -> int:
    """Convert a position value to an ASS alignment code (1–9).

    When position is a dict (custom ``\\pos``), returns 5 (middle center).
    Preset names map to top/middle/bottom center (8 / 5 / 2).
    """
    if isinstance(position, dict):
        return 5
    pos = normalize_position(position)
    y = pos["y"]
    if y <= 25:
        return 8
    if y >= 75:
        return 2
    return 5


def deep_merge(*styles: Dict[str, Any]) -> Dict[str, Any]:
    """
    Merge style dictionaries left-to-right, where later dictionaries override earlier ones.

    - Nested dict values are merged recursively.
    - Non-dict values overwrite previous values.
    - None inputs are ignored.
    """
    result: Dict[str, Any] = {}
    for s in styles:
        if not s:
            continue
        result = _deep_merge_two(result, s)
    return result


def _deep_merge_two(a: Dict[str, Any], b: Dict[str, Any]) -> Dict[str, Any]:
    out: Dict[str, Any] = deepcopy(a)
    for k, v in b.items():
        if isinstance(v, dict) and isinstance(out.get(k), dict):
            out[k] = _deep_merge_two(out[k], v)  # type: ignore[arg-type]
        else:
            out[k] = deepcopy(v)
    return out
