"""PlayRes → display mapping (plan 4.2)."""

from __future__ import annotations

import unittest

from src.utils.aspect_fit import fit_rect_keep_aspect
from src.utils.ass_playres import (
    ASS_PLAYRES_SIZE,
    map_playres_point,
    playres_point_in_widget,
    quantize_letterbox,
    rgba_ink_bbox,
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
        expected_x = lx + playres_x * lw / ASS_PLAYRES_SIZE[0]
        self.assertAlmostEqual(correct[0], expected_x)

    def test_t4_2_c_bottom_anchor_near_frame_bottom(self) -> None:
        fx, fy = map_playres_point(960, 1000, frame_w=854, frame_h=480)
        self.assertAlmostEqual(fx, 854 * 960 / 1920)
        self.assertAlmostEqual(fy, 480 * 1000 / 1080)
        self.assertGreater(fy, 480 * 0.85)

    def test_t4_2_d_quantize_letterbox_consistent(self) -> None:
        qx, qy, qw, qh = quantize_letterbox(10.4, 20.6, 1280.4, 720.6)
        self.assertEqual((qx, qy, qw, qh), (10, 21, 1280, 721))

    def test_t4_2_e_playres_matches_ffmpeg_constant(self) -> None:
        from src.core.video_generator import VideoGenerator

        self.assertEqual(
            VideoGenerator.ASS_PLAYRES,
            f"{ASS_PLAYRES_SIZE[0]}x{ASS_PLAYRES_SIZE[1]}",
        )

    def test_t4_2_f_ink_bbox_helper(self) -> None:
        # 4x4: single opaque pixel at (2, 3)
        rgba = bytearray(4 * 4 * 4)
        i = (3 * 4 + 2) * 4
        rgba[i : i + 4] = b"\xff\xff\xff\xff"
        self.assertEqual(rgba_ink_bbox(bytes(rgba), 4, 4), (2, 3, 2, 3))


class TestAssPlayresLibassGeometry(unittest.TestCase):
    """Geometric tolerance vs PlayRes — not pixel-perfect FFmpeg (flaky/overkill)."""

    def test_t4_2_g_bottom_text_ink_in_lower_band(self) -> None:
        try:
            import libasslite  # noqa: F401
            import libasslite_bundle  # noqa: F401
        except ImportError:
            self.skipTest("libasslite not installed")

        import tempfile
        from pathlib import Path

        from src.core.subtitle_generator import SubtitleGenerator
        from src.models import LyricsModel, WordTiming
        from src.services.ass_live_renderer import create_ass_live_renderer

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            model = LyricsModel()
            block = model.add_block("Hola", 1.0, 2.0)
            block.word_timings = [WordTiming("Hola", 1.0, 2.0)]
            gen = SubtitleGenerator(model, root)
            self.assertTrue(gen.generate_ass_file(force=True))
            ass = Path(gen.get_ass_file_path())

            handle = create_ass_live_renderer(force_libass=True)
            self.assertEqual(handle.backend, "libass")
            r = handle.renderer
            r.load_ass(ass)
            r.seek(1.5)
            fw, fh = 854, 480  # preview burn size
            bg = (0, 0, 0, 0)
            buf = r.render_frame_rgba(fw, fh, background=bg)
            bbox = rgba_ink_bbox(buf, fw, fh, background=bg)
            r.shutdown()

        self.assertIsNotNone(bbox)
        assert bbox is not None
        _min_x, min_y, _max_x, max_y = bbox
        # Bottom-aligned karaoke should sit in the lower half of the frame.
        self.assertGreaterEqual(min_y, fh * 0.35)
        self.assertGreaterEqual(max_y, fh * 0.55)
        self.assertLess(max_y, fh)


if __name__ == "__main__":
    unittest.main()
