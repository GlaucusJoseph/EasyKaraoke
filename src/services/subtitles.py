"""Subtitle / ASS helpers used by MainWindow (preview, styles, settings)."""

from __future__ import annotations

import logging
import time
from pathlib import Path
from typing import Any, Optional, Union

from src.core.subtitle_generator import (
    LYRICS_DISPLAY_PRIMARY,
    SubtitleGenerator,
    normalize_lyrics_display,
)
from src.models import LyricsModel

logger = logging.getLogger(__name__)

ProjectDir = Union[str, Path]

# Karaoke fill painted ahead of the detected syllable time (seconds).
DEFAULT_FILL_LEAD_SECONDS = 0.15
MAX_FILL_LEAD_SECONDS = 0.5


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
        "fill_lead_seconds": normalize_fill_lead(
            cfg.get("fill_lead_seconds", DEFAULT_FILL_LEAD_SECONDS)
        ),
        # Bilingual lyrics: "primary" (romaji), "alt" (Japanese), "both" or
        # "furigana" (Japanese with the sung reading over each kanji).
        "lyrics_display": normalize_lyrics_display(
            cfg.get("lyrics_display", LYRICS_DISPLAY_PRIMARY)
        ),
        "alt_on_top": bool(cfg.get("alt_on_top", True)),
    }


def normalize_fill_lead(value: Any) -> float:
    """Clamp the karaoke fill lead to ``0..MAX_FILL_LEAD_SECONDS`` (2 decimals)."""
    try:
        lead = float(value)
    except (TypeError, ValueError):
        return DEFAULT_FILL_LEAD_SECONDS
    return round(max(0.0, min(MAX_FILL_LEAD_SECONDS, lead)), 2)


def generate_ass_file(
    blocks_model: LyricsModel,
    project_dir: ProjectDir,
    *,
    timing_offset_seconds: float = 0.0,
    uppercase: bool = False,
    force: bool = False,
    fill_lead_seconds: float = 0.0,
    lyrics_display: str = LYRICS_DISPLAY_PRIMARY,
    alt_on_top: bool = True,
) -> Optional[Path]:
    """Generate (or refresh) the project ASS file.

    Returns the ASS path on success, ``None`` on failure.
    Does **not** trigger FFmpeg burn / preview encode.
    """
    subtitle_generator = SubtitleGenerator(
        blocks_model,
        project_dir,
        timing_offset_seconds=timing_offset_seconds,
        uppercase=uppercase,
        fill_lead_seconds=fill_lead_seconds,
        lyrics_display=lyrics_display,
        alt_on_top=alt_on_top,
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
        fill_lead_seconds=settings["fill_lead_seconds"],
        lyrics_display=settings["lyrics_display"],
        alt_on_top=settings["alt_on_top"],
    )


def ensure_project_ass(
    lyrics_model: LyricsModel,
    project_dir: ProjectDir,
    project_data: Optional[dict],
    *,
    force: bool = False,
) -> Optional[Path]:
    """Ensure the project ``subtitles.ass`` is present and up to date.

    Single entry point for live-preview refresh and for callers that share the
    same project settings (styles / blocks / subtitle settings). Never starts
    an FFmpeg burn.

    Policy:
    - Style / block / settings changes → call with ``force=True``.
    - ``force=False`` may skip rewrite when SubtitleGenerator cache hash matches.

    Returns:
        Path to the ASS file, or ``None`` if generation failed.
    """
    t0 = time.perf_counter()
    path = generate_ass_from_project_settings(
        lyrics_model, project_dir, project_data, force=force
    )
    elapsed_ms = (time.perf_counter() - t0) * 1000.0
    if path is None:
        logger.debug(
            "ensure_project_ass failed force=%s duration_ms=%.1f",
            force,
            elapsed_ms,
        )
        return None
    logger.debug(
        "ensure_project_ass ok path=%s force=%s duration_ms=%.1f",
        path,
        force,
        elapsed_ms,
    )
    return path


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
