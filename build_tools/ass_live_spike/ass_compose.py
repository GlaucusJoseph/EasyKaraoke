"""Compose libasslite image layers onto an RGBA framebuffer (spike helper).

libass ``ASS_Image.color`` is ``0xRRGGBBAA`` where the low byte is
*transparency* (0 = fully opaque), not coverage alpha. See libass test.c /
libass#724.
"""

from __future__ import annotations

from typing import Any, Iterable


def _unpack_rrggbb_opacity(color: int) -> tuple[int, int, int, int]:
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
    """Alpha-blend libasslite layers onto a packed RGBA buffer (row-major)."""
    buf = bytearray(width * height * 4)
    br, bg, bb, ba = background
    for i in range(0, len(buf), 4):
        buf[i] = br
        buf[i + 1] = bg
        buf[i + 2] = bb
        buf[i + 3] = ba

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
        cr, cg, cb, opacity = _unpack_rrggbb_opacity(int(layer.color))
        if opacity == 0:
            continue
        stride = int(getattr(layer, "stride", lw))
        for row in range(lh):
            dy = oy + row
            if dy < 0 or dy >= height:
                continue
            src_row = row * stride
            dst_row = dy * width * 4
            for col in range(lw):
                dx = ox + col
                if dx < 0 or dx >= width:
                    continue
                cov = bitmap[src_row + col]
                if cov == 0:
                    continue
                src_a = (cov * opacity) // 255
                if src_a == 0:
                    continue
                di = dst_row + dx * 4
                inv = 255 - src_a
                buf[di] = (cr * src_a + buf[di] * inv) // 255
                buf[di + 1] = (cg * src_a + buf[di + 1] * inv) // 255
                buf[di + 2] = (cb * src_a + buf[di + 2] * inv) // 255
                buf[di + 3] = min(255, src_a + (buf[di + 3] * inv) // 255)
    return buf


def rgba_to_ppm(path: str, width: int, height: int, rgba: bytes | bytearray) -> None:
    """Write a binary PPM (RGB) for headless smoke inspection without Pillow."""
    with open(path, "wb") as fh:
        fh.write(f"P6\n{width} {height}\n255\n".encode("ascii"))
        rgb = bytearray(width * height * 3)
        for i in range(width * height):
            rgb[i * 3] = rgba[i * 4]
            rgb[i * 3 + 1] = rgba[i * 4 + 1]
            rgb[i * 3 + 2] = rgba[i * 4 + 2]
        fh.write(rgb)
