"""PlayRes → display mapping (plan 4.2)."""

from __future__ import annotations

import unittest

from src.utils.aspect_fit import fit_rect_keep_aspect
from src.utils.ass_playres import (
    ASS_PLAYRES_SIZE,
    map_playres_point,
    playres_point_in_widget,
)


class TestAssPlayresMap(unittest.TestCase):
    def test_t4_2_a_center_maps_to_frame_center(self) -> None:
        px, py = ASS_PLAYRES_SIZE[0] / 2, ASS_PLAYRES_SIZE[1] / 2
        fx, fy = map_playres_point(px, py, frame_w=1280, frame_h=720)
        self.assertAlmostEqual(fx, 640.0)
        self.assertAlmostEqual(fy, 360.0)

    def test_t4_2_b_uses_letterbox_not_raw_widget(self) -> None:
        """Wide widget: ASS frame = letterbox; a left PlayRes point must not use full width."""
        widget_w, widget_h = 2000.0, 720.0
        letterbox = fit_rect_keep_aspect(widget_w, widget_h, 1920, 1080)
        lx, _ly, lw, lh = letterbox
        self.assertAlmostEqual(lw, 1280.0)
        self.assertGreater(lx, 0.0)

        playres_x, playres_y = 100.0, 540.0
        correct = playres_point_in_widget(
            playres_x, playres_y, letterbox=letterbox
        )
        wrong_full_widget = map_playres_point(
            playres_x, playres_y, frame_w=widget_w, frame_h=widget_h
        )
        self.assertNotAlmostEqual(correct[0], wrong_full_widget[0])
        # Correct absolute X = letterbox origin + scaled X inside frame
        expected_x = lx + playres_x * lw / ASS_PLAYRES_SIZE[0]
        self.assertAlmostEqual(correct[0], expected_x)

    def test_t4_2_c_bottom_anchor_near_frame_bottom(self) -> None:
        fx, fy = map_playres_point(960, 1000, frame_w=854, frame_h=480)
        self.assertAlmostEqual(fx, 854 * 960 / 1920)
        self.assertAlmostEqual(fy, 480 * 1000 / 1080)
        self.assertGreater(fy, 480 * 0.85)


if __name__ == "__main__":
    unittest.main()
