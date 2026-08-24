"""Tests for fit_rect_keep_aspect (plan 4.1)."""

from __future__ import annotations

import unittest

from src.utils.aspect_fit import aspect_ratio, fit_rect_keep_aspect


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

    def test_t4_1_g_fitted_aspect_matches_source(self) -> None:
        """Display size may change; aspect must never distort."""
        src_w, src_h = 1920.0, 1080.0
        src_ar = aspect_ratio(src_w, src_h)
        assert src_ar is not None
        for cw, ch in ((400, 800), (1920, 400), (1280, 720), (300, 300), (2560, 1440)):
            _x, _y, w, h = fit_rect_keep_aspect(cw, ch, src_w, src_h)
            self.assertAlmostEqual(aspect_ratio(w, h), src_ar, places=9)
            self.assertLessEqual(w, cw + 1e-9)
            self.assertLessEqual(h, ch + 1e-9)

    def test_t4_1_h_wider_window_grows_pillarbox_not_stretch(self) -> None:
        """Wider container (same height) → side bars grow; frame size unchanged."""
        src_w, src_h = 1920.0, 1080.0
        _x1, _y1, w1, h1 = fit_rect_keep_aspect(1280, 720, src_w, src_h)
        x2, y2, w2, h2 = fit_rect_keep_aspect(2000, 720, src_w, src_h)
        self.assertAlmostEqual(h1, 720.0)
        self.assertAlmostEqual(h2, 720.0)
        self.assertAlmostEqual(w1, 1280.0)
        self.assertAlmostEqual(w2, 1280.0)  # height-limited: frame does not stretch
        self.assertAlmostEqual(w2 / h2, src_w / src_h, places=9)
        self.assertGreater(x2, 0.0)  # pillarbox absorbs the extra width
        self.assertAlmostEqual(y2, 0.0)
        self.assertAlmostEqual(x2 * 2 + w2, 2000.0)

    def test_t4_1_j_larger_same_aspect_scales_frame_up(self) -> None:
        """Bigger container with same aspect → fitted frame grows, still 16:9."""
        src_w, src_h = 1920.0, 1080.0
        _x1, _y1, w1, h1 = fit_rect_keep_aspect(640, 360, src_w, src_h)
        _x2, _y2, w2, h2 = fit_rect_keep_aspect(1920, 1080, src_w, src_h)
        self.assertGreater(w2, w1)
        self.assertGreater(h2, h1)
        self.assertAlmostEqual(w1 / h1, src_w / src_h, places=9)
        self.assertAlmostEqual(w2 / h2, src_w / src_h, places=9)

    def test_t4_1_i_relative_anchor_stable_across_sizes(self) -> None:
        """Normalized point (0.5, 0.9) stays at that fraction of the fitted frame."""
        src_w, src_h = 1920.0, 1080.0
        for cw, ch in ((800, 600), (1600, 900), (400, 900), (1920, 1080)):
            x, y, w, h = fit_rect_keep_aspect(cw, ch, src_w, src_h)
            px, py = x + 0.5 * w, y + 0.9 * h
            self.assertAlmostEqual((px - x) / w, 0.5)
            self.assertAlmostEqual((py - y) / h, 0.9)


if __name__ == "__main__":
    unittest.main()
