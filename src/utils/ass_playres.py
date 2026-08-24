"""ASS PlayRes constants and mapping to display frames (plan 4.2).

ASS is authored at PlayRes 1920×1080 (see SubtitleGenerator / FFmpeg
``original_size=1920x1080``). Live libass and export both scale that space
into the *video frame* size — for live preview that is the letterbox rect,
never the raw widget size (which may include black bars).
"""

from __future__ import annotations

# Must stay in sync with SubtitleGenerator PlayResX/Y and VideoGenerator.ASS_PLAYRES.
ASS_PLAYRES_SIZE: tuple[int, int] = (1920, 1080)


def map_playres_point(
    x: float,
    y: float,
    *,
    frame_w: float,
    frame_h: float,
    playres_w: float = float(ASS_PLAYRES_SIZE[0]),
    playres_h: float = float(ASS_PLAYRES_SIZE[1]),
) -> tuple[float, float]:
    """Map a PlayRes coordinate into a display/frame buffer of ``frame_w``×``frame_h``."""
    if playres_w <= 0 or playres_h <= 0 or frame_w <= 0 or frame_h <= 0:
        return (0.0, 0.0)
    return (x * frame_w / playres_w, y * frame_h / playres_h)


def playres_point_in_widget(
    x: float,
    y: float,
    *,
    letterbox: tuple[float, float, float, float],
    playres_w: float = float(ASS_PLAYRES_SIZE[0]),
    playres_h: float = float(ASS_PLAYRES_SIZE[1]),
) -> tuple[float, float]:
    """Map PlayRes → letterbox frame, then offset by letterbox origin in the widget."""
    lx, ly, lw, lh = letterbox
    fx, fy = map_playres_point(
        x, y, frame_w=lw, frame_h=lh, playres_w=playres_w, playres_h=playres_h
    )
    return (lx + fx, ly + fy)
