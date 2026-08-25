"""Cross-area regression densification (plan 5.2).

Battery already lives in specialized modules; these cases stitch the pillars
and keep cancel/encode contracts importable without native DLL.
"""

from __future__ import annotations

import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

from src.models import LyricsModel
from src.services.ass_live_renderer import FakeAssLiveRenderer, VideoRect
from src.utils.aspect_fit import fit_rect_keep_aspect
from src.utils.ass_playres import ASS_PLAYRES_SIZE, map_playres_point, quantize_letterbox


class TestAssLiveRegressionBattery(unittest.TestCase):
    def test_t5_2_a_letterbox_into_fake_video_rect(self) -> None:
        """Pilar B: quantized letterbox is what the renderer stores."""
        x, y, w, h = fit_rect_keep_aspect(1600, 900, 1920, 1080)
        qx, qy, qw, qh = quantize_letterbox(x, y, w, h)
        r = FakeAssLiveRenderer()
        r.set_video_rect(VideoRect(qx, qy, qw, qh))
        self.assertEqual(r.video_rect, VideoRect(qx, qy, qw, qh))
        self.assertEqual((qw, qh), (1600, 900))

    def test_t5_2_b_playres_center_on_letterbox_frame(self) -> None:
        """PlayRes mid maps to letterbox mid, not raw widget mid."""
        letterbox = fit_rect_keep_aspect(2000, 720, 1920, 1080)
        lx, ly, lw, lh = quantize_letterbox(*letterbox)
        cx, cy = ASS_PLAYRES_SIZE[0] / 2, ASS_PLAYRES_SIZE[1] / 2
        fx, fy = map_playres_point(cx, cy, frame_w=lw, frame_h=lh)
        self.assertAlmostEqual(fx, lw / 2)
        self.assertAlmostEqual(fy, lh / 2)
        self.assertGreater(lx, 0)

    def test_t5_2_c_refresh_no_project_dir_unbinds(self) -> None:
        from src.ui.main_window import MainWindow

        win = MainWindow.__new__(MainWindow)
        win.preview = MagicMock()
        win.timeline_widget = MagicMock()
        model = LyricsModel()
        model.add_block("Hi", 0.0, 1.0)
        win.timeline_widget.get_blocks_model.return_value = model
        win.project_manager = MagicMock()
        win.project_manager.get_project_path.return_value = None
        win._ass_live_degrade_notified = True

        MainWindow._refresh_ass_live(win, force=True)
        win.preview.bind_ass_live.assert_called_once_with(None)

    def test_t5_2_d_ensure_failure_unbinds(self) -> None:
        from src.ui.main_window import MainWindow

        win = MainWindow.__new__(MainWindow)
        win.preview = MagicMock()
        win.preview.ass_live_active.return_value = False
        win.preview.ass_live_degraded.return_value = False
        win.timeline_widget = MagicMock()
        model = LyricsModel()
        model.add_block("Hi", 0.0, 1.0)
        win.timeline_widget.get_blocks_model.return_value = model
        win.project_manager = MagicMock()
        win.project_manager.get_project_path.return_value = Path("/proj")
        win.project_manager.get_project_data.return_value = {}
        win._ass_live_degrade_notified = True

        with patch("src.ui.main_window.ensure_project_ass", side_effect=RuntimeError("boom")):
            MainWindow._refresh_ass_live(win, force=True)
        win.preview.bind_ass_live.assert_called_once_with(None)

    def test_t5_2_e_encode_cancel_api_still_present(self) -> None:
        """Cancel encode contracts from ciclo 2 must remain callable."""
        from src.workers.preview_worker import PreviewGenerationWorker
        from src.workers.video_export_worker import VideoExportWorker

        self.assertTrue(callable(getattr(PreviewGenerationWorker, "cancel", None)))
        self.assertTrue(callable(getattr(VideoExportWorker, "cancel", None)))


if __name__ == "__main__":
    unittest.main()
