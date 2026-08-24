"""Plan 3.1/3.2 — official path is live ASS; QPainter is degrade-only; burn optional."""

from __future__ import annotations

import unittest
from unittest.mock import MagicMock, patch


class TestPreviewOfficialPath(unittest.TestCase):
    def test_t3_1_a_painter_cleared_when_ass_live_active(self) -> None:
        from src.ui.components.video_preview.video_preview import VideoPreview

        preview = VideoPreview.__new__(VideoPreview)
        preview.graphics_view = MagicMock()
        preview.graphics_view.ass_live.active = True
        preview.graphics_view.width.return_value = 100
        preview.graphics_view.height.return_value = 50
        preview.graphics_view.scene = MagicMock()
        preview.graphics_view.letterbox_rect.return_value = (10.0, 20.0, 100.0, 50.0)
        preview.graphics_view._layout_video_and_ass = MagicMock()
        overlay = MagicMock()
        preview.graphics_view.ensure_subtitle_item.return_value = overlay
        preview.media_player = None
        preview._overlay_enabled = True
        preview._blocks_model = MagicMock()

        VideoPreview._refresh_subtitle_overlay(preview, 1.0)

        overlay.clear.assert_called()
        preview.graphics_view.ass_live.paint_at.assert_called_once_with(
            1.0,
            frame_w=100,
            frame_h=50,
            origin_x=10.0,
            origin_y=20.0,
            scene=preview.graphics_view.scene,
        )

    def test_t3_2_generate_preview_finished_keeps_live(self) -> None:
        from src.ui.main_window_preview import PreviewGenerationMixin

        class Stub(PreviewGenerationMixin):
            def __init__(self):
                self.preview = MagicMock()
                self.control_panel = MagicMock()
                self.control_panel.get_current_file_path.return_value = "/m.mp4"
                self._preview_progress_dialog = None
                self._preview_progress_manager = None
                self._preview_worker = None

            def tr(self, s):
                return s

            def _sync_preview_overlay(self):
                pass

            def _refresh_ass_live(self, *, force=False):
                self._refreshed = force

            def _release_preview_worker(self):
                pass

        stub = Stub()
        with patch("src.ui.main_window_preview.logger"), patch(
            "src.ui.main_window_preview.QMessageBox"
        ):
            Stub._on_preview_finished(stub, True, "ok")
        stub.preview.load_live_media.assert_called_with("/m.mp4")
        self.assertTrue(getattr(stub, "_refreshed", False))


if __name__ == "__main__":
    unittest.main()
