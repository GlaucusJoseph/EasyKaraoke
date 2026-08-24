"""Geometry helpers for letterboxed video + ASS display (plan 4.1).

Invariant: the fitted rect always has the same aspect ratio as the source.
Display *size* changes with the container (scale to fit); aspect never distorts.
"""

from __future__ import annotations


def fit_rect_keep_aspect(
    container_w: float,
    container_h: float,
    src_w: float,
    src_h: float,
) -> tuple[float, float, float, float]:
    """Fit ``src`` into ``container`` preserving aspect; return (x, y, w, h).

    Letterbox or pillarbox with black bars implied by the unused container area.
    Degenerate inputs (any size <= 0) yield an empty rect at the origin.
    """
    if container_w <= 0 or container_h <= 0 or src_w <= 0 or src_h <= 0:
        return (0.0, 0.0, 0.0, 0.0)

    container_aspect = container_w / container_h
    src_aspect = src_w / src_h

    if src_aspect > container_aspect:
        # Source wider → fit width, letterbox top/bottom
        out_w = container_w
        out_h = container_w / src_aspect
        x = 0.0
        y = (container_h - out_h) / 2.0
    else:
        # Source taller or equal → fit height, pillarbox left/right
        out_h = container_h
        out_w = container_h * src_aspect
        x = (container_w - out_w) / 2.0
        y = 0.0

    return (x, y, out_w, out_h)


def aspect_ratio(width: float, height: float) -> float | None:
    """Return width/height, or None if degenerate."""
    if width <= 0 or height <= 0:
        return None
    return width / height
