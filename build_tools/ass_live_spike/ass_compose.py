"""Compose libasslite image layers (spike) — re-exports production helper."""

from __future__ import annotations

from src.utils.ass_compose import compose_layers_rgba, unpack_rrggbb_opacity

# Back-compat name used by smoke_headless.
_unpack_rrggbb_opacity = unpack_rrggbb_opacity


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


__all__ = [
    "compose_layers_rgba",
    "unpack_rrggbb_opacity",
    "_unpack_rrggbb_opacity",
    "rgba_to_ppm",
]
