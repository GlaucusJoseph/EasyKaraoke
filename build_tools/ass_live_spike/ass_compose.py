"""Compose libasslite image layers onto an RGBA framebuffer (spike helper)."""

from __future__ import annotations

from typing import Any, Iterable


def _unpack_rrggbbaa(color: int) -> tuple[int, int, int, int]:
    """libasslite documents layer color as 0xRRGGBBAA."""
    r = (color >> 24) & 0xFF
    g = (color >> 16) & 0xFF
    b = (color >> 8) & 0xFF
    a = color & 0xFF
    return r, g, b, a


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
        ox = int(getattr(layer, "dst_x", getattr(layer, "x", 0)))
        oy = int(getattr(layer, "dst_y", getattr(layer, "y", 0)))
        cr, cg, cb, ca = _unpack_rrggbbaa(int(layer.color))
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
                src_a = bitmap[src_row + col]
                if src_a == 0:
                    continue
                # Combine glyph alpha with style color alpha.
                out_a = (src_a * ca) // 255
                if out_a == 0:
                    continue
                di = dst_row + dx * 4
                inv = 255 - out_a
                buf[di] = (cr * out_a + buf[di] * inv) // 255
                buf[di + 1] = (cg * out_a + buf[di + 1] * inv) // 255
                buf[di + 2] = (cb * out_a + buf[di + 2] * inv) // 255
                buf[di + 3] = min(255, out_a + (buf[di + 3] * inv) // 255)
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
