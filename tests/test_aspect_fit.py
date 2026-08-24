"""Tests for fit_rect_keep_aspect (plan 4.1)."""

from __future__ import annotations

import unittest

from src.utils.aspect_fit import fit_rect_keep_aspect


class TestFitRectKeepAspect(unittest.TestCase):
    def test_t4_1_a_16_9_in_4_3_letterbox(self) -> None:
        # 800x600 container (4:3), 16:9 source → width-limited
        x, y, w, h = fit_rect_keep_aspect(800, 600, 1920, 1080)
        self.assertAlmostEqual(w, 800.0)
        self.assertAlmostEqual(h, 800.0 * 9 / 16)
        self.assertAlmostEqual(x, 0.0)
        self.assertAlmostEqual(y, (600.0 - h) / 2.0)

    def test_t4_1_b_4_3_in_16_9_pillarbox(self) -> None:
        x, y, w, h = fit_rect_keep_aspect(1600, 900, 800, 600)
        self.assertAlmostEqual(h, 900.0)
        self.assertAlmostEqual(w, 900.0 * 4 / 3)
        self.assertAlmostEqual(y, 0.0)
        self.assertAlmostEqual(x, (1600.0 - w) / 2.0)

    def test_t4_1_c_same_aspect(self) -> None:
        x, y, w, h = fit_rect_keep_aspect(1280, 720, 1920, 1080)
        self.assertAlmostEqual(x, 0.0)
        self.assertAlmostEqual(y, 0.0)
        self.assertAlmostEqual(w, 1280.0)
        self.assertAlmostEqual(h, 720.0)

    def test_t4_1_d_zero_container(self) -> None:
        self.assertEqual(fit_rect_keep_aspect(0, 100, 1920, 1080), (0.0, 0.0, 0.0, 0.0))
        self.assertEqual(fit_rect_keep_aspect(100, 0, 1920, 1080), (0.0, 0.0, 0.0, 0.0))

    def test_t4_1_e_zero_source(self) -> None:
        self.assertEqual(fit_rect_keep_aspect(800, 600, 0, 1080), (0.0, 0.0, 0.0, 0.0))


if __name__ == "__main__":
    unittest.main()
