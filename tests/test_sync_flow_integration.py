"""End-to-end sync flow coverage without starting the full GUI."""

from __future__ import annotations

import unittest
from unittest.mock import MagicMock, patch

from PyQt6.QtCore import Qt
from PyQt6.QtGui import QUndoStack

from src.models import LyricsModel, WordTiming
from src.ui.components.timeline_widget.timeline_widget import TimelineWidget
from src.ui.main_window import MainWindow


def _timeline(model: LyricsModel) -> TimelineWidget:
    widget = TimelineWidget.__new__(TimelineWidget)
    widget._duration = 20.0
    widget._current_position = 0.0
    widget._blocks_model = model
    widget._selected_block_id = None
    widget._active_block_id = None
    widget._dragging_block_id = None
    widget._top_margin = 10
    widget._bottom_margin = 10
    widget._timeline_height = 60
    widget._block_row_height = 40
    widget._block_spacing = 5
    widget.setMinimumHeight = MagicMock()
    widget.update = MagicMock()
    widget.repaint = MagicMock()
    return widget


def _window(widget: TimelineWidget) -> MainWindow:
    window = MainWindow.__new__(MainWindow)
    window.tr = lambda text: text
    window.timeline_widget = widget
    window.playback = MagicMock()
    window.playback.duration.return_value = 20.0
    window.preview = MagicMock()
    window.project_manager = MagicMock()
    window.control_panel = MagicMock()
    window.style_panel = MagicMock()
    window._refresh_ass_live = MagicMock()
    window._sync_preview_overlay = MagicMock()
    window._update_save_status = MagicMock()
    window._ass_refresh = MagicMock()
    window.undo_stack = QUndoStack()
    window._pending_edit_before = None
    window._pending_edit_block_id = None
    window._auto_sync_worker = None
    window._auto_sync_progress_dialog = None
    return window


class TestSyncFlowIntegration(unittest.TestCase):
    def test_complete_sync_flow_roundtrips_after_two_undos(self) -> None:
        model = LyricsModel()
        first = model.add_block("first")
        middle = model.add_block("middle")
        last = model.add_block("last")
        widget = _timeline(model)
        window = _window(widget)

        for block, position in ((first, 1.0), (last, 7.0)):
            widget._selected_block_id = block.id
            with patch.object(TimelineWidget, "block_edit_started", MagicMock()), patch.object(
                TimelineWidget, "block_timing_committed", MagicMock()
            ):
                widget.place_selected_block_at(position)
        first.anchor = True
        last.anchor = True
        first.mark_timing_source("manual")
        last.mark_timing_source("manual")

        auto_data = model.to_dict_list()
        auto_data[1]["start_time"] = 3.0
        auto_data[1]["end_time"] = 5.0
        worker = MagicMock(was_cancelled=False, quality_report={"counts": {}})
        window._auto_sync_worker = worker
        with patch("src.ui.main_window.QMessageBox.information"):
            MainWindow._on_auto_sync_finished(window, True, "ok", auto_data)

        first = model.get_block(first.id)
        middle = model.get_block(middle.id)
        last = model.get_block(last.id)
        assert first is not None and middle is not None and last is not None
        self.assertTrue(first.anchor and last.anchor)
        self.assertEqual(first.timing_source, "manual")
        self.assertEqual(last.timing_source, "manual")
        self.assertEqual(middle.timing_source, "auto")

        before_middle = widget.get_block_timing(middle.id)
        MainWindow._on_block_edit_started(window, middle.id)
        middle.start_time = 4.0
        middle.end_time = 6.0
        MainWindow._on_block_timing_committed(window, middle.id, 4.0, 6.0)
        word_timings = (
            WordTiming("middle", 4.0, 5.0),
        )
        MainWindow._on_word_timings_committed(window, middle.id, word_timings)

        self.assertEqual(tuple(middle.word_timings), word_timings)
        self.assertEqual(window.undo_stack.count(), 2)

        for _ in range(2):
            event = MagicMock()
            event.key.return_value = Qt.Key.Key_Z
            event.modifiers.return_value = Qt.KeyboardModifier.ControlModifier
            MainWindow.keyPressEvent(window, event)

        self.assertEqual(widget.get_block_timing(middle.id), before_middle)
        self.assertEqual(middle.word_timings, [])
        self.assertTrue(first.anchor and last.anchor)

        serialized = model.to_dict_list()
        restored = LyricsModel()
        restored.from_dict_list(serialized)
        self.assertEqual(restored.to_dict_list(), serialized)
        self.assertEqual(window.project_manager.update_project_data.call_count, 5)


if __name__ == "__main__":
    unittest.main()
