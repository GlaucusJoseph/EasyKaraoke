"""libass layer compositing: numpy version must match the per-pixel formula."""

import random
import unittest
from types import SimpleNamespace

from src.utils.ass_compose import compose_layers_rgba, unpack_rrggbb_opacity


def _reference(width, height, layers, background):
    """Original pure-Python implementation (kept as the spec)."""
    buf = bytearray(bytes(background) * (width * height))
    for layer in layers:
        lw, lh = int(layer.width), int(layer.height)
        if lw <= 0 or lh <= 0 or not layer.bitmap:
            continue
        cr, cg, cb, opacity = unpack_rrggbb_opacity(int(layer.color))
        if opacity == 0:
            continue
        for row in range(lh):
            dy = layer.dst_y + row
            if dy < 0 or dy >= height:
                continue
            for col in range(lw):
                dx = layer.dst_x + col
                if dx < 0 or dx >= width:
                    continue
                src_a = layer.bitmap[row * layer.stride + col] * opacity // 255
                if src_a == 0:
                    continue
                di = (dy * width + dx) * 4
                inv = 255 - src_a
                buf[di] = (cr * src_a + buf[di] * inv) // 255
                buf[di + 1] = (cg * src_a + buf[di + 1] * inv) // 255
                buf[di + 2] = (cb * src_a + buf[di + 2] * inv) // 255
                buf[di + 3] = min(255, src_a + (buf[di + 3] * inv) // 255)
    return buf


def _layer(rng, width, height):
    lw, lh = rng.randint(1, 12), rng.randint(1, 12)
    stride = lw + rng.randint(0, 4)
    return SimpleNamespace(
        width=lw,
        height=lh,
        stride=stride,
        dst_x=rng.randint(-6, width),
        dst_y=rng.randint(-6, height),
        color=rng.getrandbits(32),
        bitmap=bytes(rng.choice((0, 0, 255, rng.randint(0, 255))) for _ in range(stride * lh)),
    )


class TestComposeLayers(unittest.TestCase):
    def test_matches_reference_with_clipping_and_overlap(self):
        rng = random.Random(1234)
        for background in ((0, 0, 0, 0), (10, 20, 30, 255)):
            for _ in range(20):
                layers = [_layer(rng, 24, 16) for _ in range(6)]
                self.assertEqual(
                    compose_layers_rgba(24, 16, layers, background=background),
                    _reference(24, 16, layers, background),
                )

    def test_empty_and_transparent_layers(self):
        layers = [
            SimpleNamespace(width=0, height=3, stride=0, dst_x=0, dst_y=0, color=0, bitmap=b""),
            SimpleNamespace(
                width=2, height=1, stride=2, dst_x=0, dst_y=0, color=0xFFFFFFFF, bitmap=b"\xff\xff"
            ),
        ]
        out = compose_layers_rgba(2, 1, layers, background=(1, 2, 3, 4))
        self.assertEqual(out, bytearray([1, 2, 3, 4, 1, 2, 3, 4]))


if __name__ == "__main__":
    unittest.main()
