"""Compose libass image layers onto an RGBA framebuffer.

libass ``ASS_Image.color`` is ``0xRRGGBBAA`` where the low byte is
*transparency* (0 = fully opaque), not coverage alpha. See libass test.c /
libass#724.
"""

from __future__ import annotations

from typing import Any, Iterable

import numpy as np


def unpack_rrggbb_opacity(color: int) -> tuple[int, int, int, int]:
    """Return (r, g, b, opacity) with opacity 0..255 (255 = fully opaque)."""
    r = (color >> 24) & 0xFF
    g = (color >> 16) & 0xFF
    b = (color >> 8) & 0xFF
    transparency = color & 0xFF
    opacity = 255 - transparency
    return r, g, b, opacity


def compose_layers_rgba(
    width: int,
    height: int,
    layers: Iterable[Any],
    *,
    background: tuple[int, int, int, int] = (0, 0, 0, 255),
) -> bytearray:
    """Alpha-blend libass layers onto a packed RGBA buffer (row-major).

    Vectorized with numpy: this runs on the GUI thread for every preview
    update, so a per-pixel Python loop made the karaoke fill stutter.
    Integer math matches the original per-pixel formula exactly (pixels
    with zero coverage are left unchanged by it).
    """
    frame = np.empty((height, width, 4), dtype=np.uint8)
    frame[:] = background

    for layer in layers:
        lw = int(layer.width)
        lh = int(layer.height)
        if lw <= 0 or lh <= 0:
            continue
        bitmap = layer.bitmap
        if not bitmap:
            continue
        ox = int(layer.dst_x)
        oy = int(layer.dst_y)
        cr, cg, cb, opacity = unpack_rrggbb_opacity(int(layer.color))
        if opacity == 0:
            continue
        # Visible part of the layer inside the frame
        x0, y0 = max(0, -ox), max(0, -oy)
        x1, y1 = min(lw, width - ox), min(lh, height - oy)
        if x0 >= x1 or y0 >= y1:
            continue
        stride = int(getattr(layer, "stride", lw))
        src = np.frombuffer(bitmap, dtype=np.uint8)
        if src.size < stride * lh:  # last row may be stored without padding
            src = np.pad(src, (0, stride * lh - src.size))
        cov = src[: stride * lh].reshape(lh, stride)[y0:y1, x0:x1].astype(np.uint32)

        src_a = cov * opacity // 255
        inv = 255 - src_a
        region = frame[oy + y0 : oy + y1, ox + x0 : ox + x1]
        dst = region.astype(np.uint32)
        for channel, value in enumerate((cr, cg, cb)):
            dst[..., channel] = (value * src_a + dst[..., channel] * inv) // 255
        dst[..., 3] = np.minimum(255, src_a + dst[..., 3] * inv // 255)
        region[:] = dst
    return bytearray(frame.tobytes())
