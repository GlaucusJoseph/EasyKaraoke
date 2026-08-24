"""Subtitle / ASS helpers used by MainWindow (preview, styles, settings)."""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Any, Optional, Union

from src.core.subtitle_generator import SubtitleGenerator
from src.models import LyricsModel

logger = logging.getLogger(__name__)

ProjectDir = Union[str, Path]


def subtitle_settings_from_project(project_data: Optional[dict]) -> dict[str, Any]:
    """Resolve subtitle settings from project data with safe defaults."""
    data = project_data or {}
    cfg = data.get("subtitle_settings", {}) or {}
    advance = bool(cfg.get("advance_subtitles", False))
    uppercase = bool(cfg.get("uppercase_subtitles", False))
    offset = -1.5 if advance else 0.0
    return {
        "advance_subtitles": advance,
        "uppercase_subtitles": uppercase,
        "timing_offset_seconds": offset,
    }


def generate_ass_file(
    blocks_model: LyricsModel,
    project_dir: ProjectDir,
    *,
    timing_offset_seconds: float = 0.0,
    uppercase: bool = False,
    force: bool = False,
) -> Optional[Path]:
    """Generate (or refresh) the project ASS file.

    Returns the ASS path on success, ``None`` on failure.
    """
    subtitle_generator = SubtitleGenerator(
        blocks_model,
        project_dir,
        timing_offset_seconds=timing_offset_seconds,
        uppercase=uppercase,
    )
    ok = (
        subtitle_generator.generate_ass_file(force=True)
        if force
        else subtitle_generator.generate_ass_file()
    )
    if not ok:
        return None
    return Path(subtitle_generator.get_ass_file_path())


def generate_ass_from_project_settings(
    blocks_model: LyricsModel,
    project_dir: ProjectDir,
    project_data: Optional[dict],
    *,
    force: bool = False,
) -> Optional[Path]:
    """Generate ASS using subtitle settings stored in the project."""
    settings = subtitle_settings_from_project(project_data)
    return generate_ass_file(
        blocks_model,
        project_dir,
        timing_offset_seconds=settings["timing_offset_seconds"],
        uppercase=settings["uppercase_subtitles"],
        force=force,
    )


def estimate_preview_encode_seconds(media_file_path: str) -> Optional[float]:
    """Rough encode-time estimate for ProgressManager (~0.18× media duration).

    Fast preview / export are a single FFmpeg pass, so the factor is lower than
    the old two-encode MoviePy+ASS pipeline (~0.33×).
    """
    try:
        from src.core.media import get_media_duration

        duration = get_media_duration(media_file_path)
        if duration:
            return duration * 0.18
    except Exception as e:
        logger.debug("Could not estimate preview duration: %s", e)
    return None
