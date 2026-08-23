"""Shared UI time formatting helpers.

ASS/subtitle times stay in ``subtitle_generator`` (HH:MM:SS.CC).
"""

from __future__ import annotations


def _parts(seconds: float) -> tuple[int, int, int]:
    """Return ``(minutes, secs, milliseconds)`` from a non-negative duration."""
    if seconds < 0 or seconds != seconds:  # NaN
        seconds = 0.0
    total = float(seconds)
    minutes = int(total // 60)
    secs = int(total % 60)
    milliseconds = int((total % 1) * 1000)
    return minutes, secs, milliseconds


def format_time(seconds: float) -> str:
    """Format as ``MM:SS`` (zero-padded minutes) for clocks and duration labels."""
    minutes, secs, _ = _parts(seconds)
    return f"{minutes:02d}:{secs:02d}"


def format_time_ms(seconds: float) -> str:
    """Format as ``M:SS.mmm`` for sync dialogs (precise, unpadded minutes)."""
    minutes, secs, milliseconds = _parts(seconds)
    return f"{minutes}:{secs:02d}.{milliseconds:03d}"


def format_time_timeline(seconds: float) -> str:
    """Format as ``MM:SS:mmm`` for timeline markers (legacy ``:`` before ms)."""
    minutes, secs, milliseconds = _parts(seconds)
    return f"{minutes:02d}:{secs:02d}:{milliseconds:03d}"
