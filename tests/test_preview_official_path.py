"""Plan 3.1 — official path is live ASS; QPainter is degrade-only."""

from __future__ import annotations

import unittest
from unittest.mock import MagicMock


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


if __name__ == "__main__":
    unittest.main()
