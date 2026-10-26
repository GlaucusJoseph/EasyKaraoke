"""Hydrate LyricsModel from project.json-shaped data.

Centralizes the repeated “load blocks + merge styles/groups/color” pattern
used by MainWindow, LyricsEditor, and export/sync entry points.
"""

from __future__ import annotations

from typing import Any, Dict, Optional

from src.models import LyricsModel
from src.utils.layout import normalize_layout
from src.utils.style_utils import DEFAULT_GLOBAL_STYLES, deep_merge


def apply_project_styles_to_lyrics_model(
    lyrics_model: LyricsModel,
    project_data: Optional[Dict[str, Any]],
) -> LyricsModel:
    """Apply ``global_styles``, ``groups``, ``global_color`` and ``layout``.

    Styles are deep-merged onto ``DEFAULT_GLOBAL_STYLES`` so required keys exist.
    Returns the same model instance for chaining.
    """
    data = project_data or {}
    loaded_global_styles = data.get("global_styles", {}) or {}
    lyrics_model.global_styles = deep_merge(DEFAULT_GLOBAL_STYLES, loaded_global_styles)
    lyrics_model.set_groups(data.get("groups", {}) or {})
    if "global_color" in data:
        lyrics_model.set_global_color(data["global_color"])
    lyrics_model.layout = normalize_layout(data.get("layout"))
    return lyrics_model


def lyrics_model_from_project_data(
    project_data: Optional[Dict[str, Any]],
) -> LyricsModel:
    """Build a LyricsModel from project dict (blocks + style configuration)."""
    data = project_data or {}
    model = LyricsModel()
    model.from_dict_list(data.get("blocks", []) or [])
    return apply_project_styles_to_lyrics_model(model, data)
