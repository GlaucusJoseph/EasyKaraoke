"""Utilities for working with karaoke subtitle styles.

This module centralizes style merging logic so the UI and preview can use the
same deterministic rules.
"""

from __future__ import annotations

from copy import deepcopy
from typing import Any, Dict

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
