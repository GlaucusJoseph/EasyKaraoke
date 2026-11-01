"""Utilities for working with karaoke subtitle styles.

This module centralizes style merging logic so the UI and preview can use the
same deterministic rules.
"""

from __future__ import annotations

from copy import deepcopy
from typing import Any, Dict, Optional, Tuple, Union

from src.utils.fonts import DEFAULT_FONT_FAMILY, DEFAULT_JAPANESE_FONT

# Stable English keys persisted in project.json (UI translates for display).
POSITION_PRESET_KEYS = ("top", "center", "bottom")
POSITION_CUSTOM_KEY = "custom"

# Map legacy / localized aliases → stable key
_POSITION_ALIASES = {
    "top": "top",
    "arriba": "top",
    "center": "center",
    "centro": "center",
    "middle": "center",
    "bottom": "bottom",
    "abajo": "bottom",
}

# Qt ``tr()`` source strings for preset keys (Title Case)
POSITION_TR_SOURCES = {
    "top": "Top",
    "center": "Center",
    "bottom": "Bottom",
    "custom": "Custom",
}

DEFAULT_GLOBAL_STYLES: Dict[str, Any] = {
    # Karaoke colors: primary (sung) and secondary (not sung yet)
    "text_color": "#3DA5FF",  # Sung words (ASS PrimaryColour)
    "karaoke_secondary_color": "#FFFFFF",  # Unsung words (ASS SecondaryColour)
    "font_family": DEFAULT_FONT_FAMILY,  # bundled in resources/fonts
    "font_size": 72,
    "position": "bottom",  # stable key (not localized)
    # Text outline / border (stroke): ASS OutlineColour + Outline
    "stroke_color": "#000000",
    "stroke_width": 5,
    # Drop shadow depth in pixels (ASS Shadow)
    "shadow": 2,
    # Effects are optional; keep empty by default
    "effects": {},
    # Japanese text of bilingual lyrics. ``None`` = same as the romaji value.
    "ja_font_family": DEFAULT_JAPANESE_FONT,
    "ja_font_size": None,
    "ja_text_color": None,
    "ja_karaoke_secondary_color": None,
    "ja_stroke_color": None,
    "ja_stroke_width": None,
    "ja_shadow": None,
}

# Japanese style key → the romaji key it replaces on Japanese rows.
JAPANESE_STYLE_KEYS: Dict[str, str] = {
    "ja_font_family": "font_family",
    "ja_font_size": "font_size",
    "ja_text_color": "text_color",
    "ja_karaoke_secondary_color": "karaoke_secondary_color",
    "ja_stroke_color": "stroke_color",
    "ja_stroke_width": "stroke_width",
    "ja_shadow": "shadow",
}


def japanese_row_styles(styles: Dict[str, Any]) -> Dict[str, Any]:
    """Styles of a Japanese row: the ``ja_*`` values replace their romaji
    counterparts; unset ones (``None``) keep the romaji value. The font
    never falls back to the romaji font (it may have no kanji)."""
    out = dict(styles)
    for ja_key, key in JAPANESE_STYLE_KEYS.items():
        value = styles.get(ja_key)
        if value is not None and value != "":
            out[key] = value
    out["font_family"] = styles.get("ja_font_family") or DEFAULT_JAPANESE_FONT
    return out

# Preset vertical percentages (horizontal always centered at 50)
POSITION_PRESET_Y = {
    "top": 15,
    "center": 50,
    "bottom": 85,
}

PositionValue = Union[Dict[str, Any], str, int, float, None]
StablePosition = Union[str, Dict[str, int]]


def _clamp_percent(value: Any, default: int = 50) -> int:
    try:
        return max(0, min(100, int(value)))
    except (TypeError, ValueError):
        return default


def resolve_position_preset_key(position: str) -> Optional[str]:
    """Map a preset name (ES/EN/legacy) to a stable key, or None if unknown."""
    p = str(position).strip().lower()
    if p in _POSITION_ALIASES:
        return _POSITION_ALIASES[p]
    if "arriba" in p:
        return "top"
    if "abajo" in p or "bottom" in p:
        return "bottom"
    if "centro" in p or "center" in p or "middle" in p:
        return "center"
    if p == "top" or p.startswith("top ") or p.endswith(" top"):
        return "top"
    return None


def position_preset_to_percentage(position: str) -> Dict[str, int]:
    """Convert a position preset name to ``{"x", "y"}`` percentages (0–100).

    Accepts stable keys (``bottom``) and legacy Spanish/English names
    (``Abajo``/``Bottom``). Unknown values default to center.
    """
    key = resolve_position_preset_key(position) or "center"
    return {"x": 50, "y": POSITION_PRESET_Y[key]}


def normalize_position(position: PositionValue) -> Dict[str, int]:
    """Normalize any stored position value to ``{"x", "y"}`` percentages (0–100).

    Accepts:
    - dict with ``x`` / ``y`` keys
    - int/float (legacy vertical-only; horizontal centered)
    - str preset name (stable or legacy)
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
    """Map percentages to a Qt ``tr()`` source label: Top, Center, Bottom, or Custom.

    Prefer :func:`percentage_to_stable_position_key` for persistence.
    """
    stable = percentage_to_stable_position_key(x, y)
    if stable is None:
        return "Custom"
    return POSITION_TR_SOURCES[stable]


def percentage_to_stable_position_key(x: int, y: int) -> Optional[str]:
    """Map percentages to stable key ``top``/``center``/``bottom``, or None if custom."""
    x_i = _clamp_percent(x)
    y_i = _clamp_percent(y)
    if 40 <= x_i <= 60:
        if y_i <= 25:
            return "top"
        if y_i >= 75:
            return "bottom"
        if 40 <= y_i <= 60:
            return "center"
    return None


def canonicalize_position(position: PositionValue) -> StablePosition:
    """Canonical form for persistence: ``top``/``center``/``bottom`` or ``{x,y}``.

    Legacy Spanish/English strings and ints are migrated to stable keys when they
    match a preset; otherwise a clamped percentage dict is stored.
    """
    if isinstance(position, str):
        key = resolve_position_preset_key(position)
        if key is not None:
            return key
    pos = normalize_position(position)
    key = percentage_to_stable_position_key(pos["x"], pos["y"])
    if key is not None:
        return key
    return pos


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
