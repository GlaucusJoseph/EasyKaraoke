"""Wiring tests for live ASS preview (plan 2.2)."""

from __future__ import annotations

import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

from src.models import LyricsModel
from src.ui.components.video_preview.ass_live_controller import AssLiveLayerController


class TestAssLiveLayerController(unittest.TestCase):
    def test_bind_ass_none_clears(self) -> None:
        ctrl = AssLiveLayerController(force_fake=True)
        self.assertFalse(ctrl.bind_ass(None))
        self.assertFalse(ctrl.active)

    def test_fake_backend_not_active_for_paint(self) -> None:
        ctrl = AssLiveLayerController(force_fake=True)
        # Even with a path, fake backend keeps painter path (active=False).
        with patch.object(Path, "is_file", return_value=True):
            self.assertFalse(ctrl.bind_ass(Path("x.ass")))
        self.assertFalse(ctrl.active)


class TestMainWindowAssLiveWiring(unittest.TestCase):
    """T2.2.a–c — handlers call ensure + bind without invalid ASS."""

    def _make_window(self):
        # Avoid constructing full QMainWindow / Qt widgets.
        from src.ui.main_window import MainWindow

        win = MainWindow.__new__(MainWindow)
        win.preview = MagicMock()
        win.preview.ass_live_active.return_value = False
        win.preview.ass_live_degraded.return_value = False
        win.timeline_widget = MagicMock()
        win.project_manager = MagicMock()
        win.project_manager.get_project_path.return_value = Path("/proj")
        win.project_manager.get_project_data.return_value = {}
        win._ass_live_degrade_notified = True  # skip QMessageBox in unit tests
        win._bound_ass_path = None
        return win

    @patch("src.ui.main_window.ensure_project_ass")
    def test_t2_2_a_style_refresh_ensure_and_bind(self, mock_ensure):
        from src.ui.main_window import MainWindow

        win = self._make_window()
        model = LyricsModel()
        model.add_block("Hi", 0.0, 1.0)
        win.timeline_widget.get_blocks_model.return_value = model
        mock_ensure.return_value = Path("/proj/subtitles.ass")

        MainWindow._refresh_ass_live(win, force=True)

        mock_ensure.assert_called_once()
        self.assertTrue(mock_ensure.call_args.kwargs.get("force"))
        win.preview.bind_ass_live.assert_called_once_with(Path("/proj/subtitles.ass"))

    @patch("src.ui.main_window.ensure_project_ass")
    def test_t2_2_b_media_path_binds_ass(self, mock_ensure):
        from src.ui.main_window import MainWindow

        win = self._make_window()
        model = LyricsModel()
        model.add_block("Hi", 1.0, 2.0)
        win.timeline_widget.get_blocks_model.return_value = model
        mock_ensure.return_value = Path("/proj/subtitles.ass")

        MainWindow._refresh_ass_live(win, force=True)
        win.preview.bind_ass_live.assert_called_with(Path("/proj/subtitles.ass"))

    @patch("src.ui.main_window.ensure_project_ass")
    def test_t2_2_c_no_blocks_skips_invalid_load(self, mock_ensure):
        from src.ui.main_window import MainWindow

        win = self._make_window()
        win.timeline_widget.get_blocks_model.return_value = LyricsModel()

        MainWindow._refresh_ass_live(win, force=True)

        mock_ensure.assert_not_called()
        win.preview.bind_ass_live.assert_called_once_with(None)

    @patch("src.ui.main_window.ensure_project_ass")
    def test_refresh_reloads_when_path_unchanged(self, mock_ensure):
        from src.ui.main_window import MainWindow

        win = self._make_window()
        model = LyricsModel()
        model.add_block("Hi", 0.0, 1.0)
        win.timeline_widget.get_blocks_model.return_value = model
        ass_path = Path("/proj/subtitles.ass")
        mock_ensure.return_value = ass_path

        MainWindow._refresh_ass_live(win, force=True)
        MainWindow._refresh_ass_live(win, force=True)

        win.preview.bind_ass_live.assert_called_once_with(ass_path)
        win.preview.reload_ass_live.assert_called_once_with()

    @patch("src.ui.main_window.ensure_project_ass")
    def test_refresh_binds_when_path_changes(self, mock_ensure):
        from src.ui.main_window import MainWindow

        win = self._make_window()
        model = LyricsModel()
        model.add_block("Hi", 0.0, 1.0)
        win.timeline_widget.get_blocks_model.return_value = model
        first_path = Path("/proj/first.ass")
        second_path = Path("/proj/second.ass")
        mock_ensure.side_effect = [first_path, second_path]

        MainWindow._refresh_ass_live(win, force=True)
        MainWindow._refresh_ass_live(win, force=True)

        self.assertEqual(
            win.preview.bind_ass_live.call_args_list,
            [((first_path,), {}), ((second_path,), {})],
        )
        win.preview.reload_ass_live.assert_not_called()


if __name__ == "__main__":
    unittest.main()
