"""Tests for the unified playback wiring (plan 1.3)."""

from __future__ import annotations

import unittest
from unittest.mock import MagicMock, patch

from src.models import LyricsModel
from src.ui.main_window import MainWindow


def _stub_main_window() -> MainWindow:
    window = MainWindow.__new__(MainWindow)
    window.tr = lambda text: text
    window.playback = MagicMock()
    window.preview = MagicMock()
    window.timeline_widget = MagicMock()
    window.timeline_widget.controls_widget = MagicMock()
    window.project_manager = MagicMock()
    window.control_panel = MagicMock()
    return window


class TestMainWindowTransportWiring(unittest.TestCase):
    def test_toggle_playback_delegates_to_coordinator(self) -> None:
        window = _stub_main_window()

        MainWindow._toggle_playback(window)

        window.playback.toggle.assert_called_once_with()

    def test_main_window_hides_duplicate_timeline_controls(self) -> None:
        window = _stub_main_window()

        MainWindow._hide_timeline_transport_controls(window)

        window.timeline_widget.controls_widget.hide.assert_called_once_with()

    def test_navigate_next_seeks_via_coordinator(self) -> None:
        window = _stub_main_window()
        block = MagicMock(start_time=12.5)
        window.timeline_widget.select_adjacent_positioned_block.return_value = block

        MainWindow._navigate_to_next_block(window)

        window.playback.seek.assert_called_once_with(12.5)

    def test_dubious_jump_seeks_via_coordinator(self) -> None:
        window = _stub_main_window()
        model = LyricsModel()
        block = model.add_block("Dudoso", 7.0, 8.0)
        window.timeline_widget.get_blocks_model.return_value = model
        go_button = object()
        message_box = MagicMock()
        message_box.addButton.side_effect = [go_button, object()]
        message_box.clickedButton.return_value = go_button

        with patch(
            "src.ui.main_window.QMessageBox", return_value=message_box
        ) as message_box_class:
            MainWindow._show_auto_sync_quality_summary(
                window,
                {
                    "counts": {"exact": 0, "partial": 1, "failed": 0},
                    "dubious_block_ids": [block.id],
                },
            )

        message_box_class.assert_called_once_with(window)
        window.timeline_widget.select_block.assert_called_once_with(block.id)
        window.playback.seek.assert_called_once_with(block.start_time)

    def test_open_manual_sync_pauses_main_transport(self) -> None:
        window = _stub_main_window()
        window.project_manager.get_project_data.return_value = {
            "blocks": [
                {"id": 1, "text": "Hola", "start_time": 0.0, "end_time": 1.0}
            ]
        }
        window.control_panel.get_current_file_path.return_value = "song.mp3"
        events: list[str] = []
        window.playback.pause.side_effect = lambda: events.append("pause")
        dialog = MagicMock()
        dialog.exec.side_effect = lambda: events.append("exec")

        with patch("src.ui.main_window.ManualSyncDialog", return_value=dialog):
            MainWindow._on_manual_sync_requested(window)

        self.assertEqual(events, ["pause", "exec"])


if __name__ == "__main__":
    unittest.main()
