"""Tests for timeline timing transactions (plan 3.1)."""

from __future__ import annotations

import unittest
from unittest.mock import MagicMock, patch

from PyQt6.QtCore import Qt

from src.models import LyricsModel, WordTiming
from src.ui.components.timeline_widget.timeline_widget import TimelineWidget


class FakePoint:
    def __init__(self, x: float, y: float) -> None:
        self._x = x
        self._y = y

    def x(self) -> float:
        return self._x

    def y(self) -> float:
        return self._y


class FakeMouseEvent:
    def __init__(self, x: float, y: float = 20.0) -> None:
        self._point = FakePoint(x, y)

    def button(self):
        return Qt.MouseButton.LeftButton

    def position(self) -> FakePoint:
        return self._point


class FakeKeyEvent:
    def __init__(self, key) -> None:
        self._key = key
        self.accepted = False

    def key(self):
        return self._key

    def accept(self) -> None:
        self.accepted = True


def _transaction_timeline() -> tuple[TimelineWidget, LyricsModel]:
    model = LyricsModel()
    model.add_block(
        "one two three",
        start_time=1.0,
        end_time=3.0,
    ).word_timings = [
        WordTiming("one", 1.0, 1.5),
        WordTiming("two", 1.5, 2.0),
        WordTiming("three", 2.0, 3.0),
    ]
    widget = TimelineWidget.__new__(TimelineWidget)
    widget._duration = 10.0
    widget._current_position = 0.0
    widget._blocks_model = model
    widget._selected_block_id = None
    widget._active_block_id = None
    widget._dragging_block_id = None
    widget._dragging_position = False
    widget._drag_start_x = 0.0
    widget._drag_start_time = 0.0
    widget._resize_edge = None
    widget._drag_original_timing = None
    widget._rail_chip_id = None
    widget._rail_dragging = False
    widget._rail_drop_time = None
    widget._rail_press_position = None
    widget._top_margin = 10
    widget._timeline_height = 60
    widget._block_spacing = 5
    widget._update_timeline_display = MagicMock()
    widget._save_blocks_to_project = MagicMock()
    widget.update = MagicMock()
    widget.setCursor = MagicMock()
    widget.timeline_drawing_widget = MagicMock()
    widget._get_timeline_area = MagicMock(return_value=(0.0, 100.0))
    widget._x_to_time = lambda x, _timeline_x, _width: x / 10.0
    widget._snap_to_marker = lambda value: value
    widget._find_block_at_position = MagicMock(
        return_value=(model.get_block(1), 0, 0.0, 100.0)
    )
    return widget, model


class TestTimelineTransactions(unittest.TestCase):
    def test_press_emits_edit_started_and_snapshots(self) -> None:
        widget, model = _transaction_timeline()
        block = model.get_block(1)
        assert block is not None

        with patch.object(
            TimelineWidget, "block_edit_started", MagicMock()
        ) as started, patch.object(TimelineWidget, "block_selected", MagicMock()):
            widget._handle_drawing_widget_mouse_press(FakeMouseEvent(20.0))

        started.emit.assert_called_once_with(block.id)
        self.assertEqual(widget._drag_original_timing.start_time, 1.0)
        self.assertEqual(widget._drag_original_timing.end_time, 3.0)

    def test_move_emits_preview_not_committed(self) -> None:
        widget, model = _transaction_timeline()
        block = model.get_block(1)
        assert block is not None
        widget._dragging_block_id = block.id
        widget._drag_start_x = 10.0
        widget._drag_start_time = block.start_time
        widget._drag_original_timing = widget.get_block_timing(block.id)

        with patch.object(
            TimelineWidget, "block_timing_preview", MagicMock()
        ) as preview, patch.object(
            TimelineWidget, "block_timing_committed", MagicMock()
        ) as committed, patch.object(
            TimelineWidget, "block_timing_changed", MagicMock()
        ):
            widget._handle_drawing_widget_mouse_move(FakeMouseEvent(20.0))
            widget._handle_drawing_widget_mouse_move(FakeMouseEvent(30.0))

        self.assertEqual(preview.emit.call_count, 2)
        committed.emit.assert_not_called()
        widget._save_blocks_to_project.assert_not_called()
        self.assertEqual(block.start_time, 3.0)
        self.assertEqual(block.word_timings[0].start_time, 3.0)

    def test_release_emits_committed_once(self) -> None:
        widget, model = _transaction_timeline()
        block = model.get_block(1)
        assert block is not None
        widget._dragging_block_id = block.id
        widget._drag_original_timing = widget.get_block_timing(block.id)

        with patch.object(
            TimelineWidget, "block_timing_committed", MagicMock()
        ) as committed:
            widget._handle_drawing_widget_mouse_release(FakeMouseEvent(20.0))

        committed.emit.assert_called_once_with(block.id, 1.0, 3.0)
        self.assertIsNone(widget._drag_original_timing)

    def test_escape_restores_original_timing(self) -> None:
        widget, model = _transaction_timeline()
        block = model.get_block(1)
        assert block is not None
        original = widget.get_block_timing(block.id)
        widget._dragging_block_id = block.id
        widget._drag_original_timing = original
        block.start_time = 4.0
        block.end_time = 6.0
        block.word_timings[0].start_time = 4.0

        with patch.object(
            TimelineWidget, "block_edit_cancelled", MagicMock()
        ) as cancelled:
            self.assertTrue(widget.cancel_active_edit())

        cancelled.emit.assert_called_once_with(block.id)
        self.assertEqual(widget.get_block_timing(block.id), original)

    def test_escape_key_is_consumed_when_edit_is_active(self) -> None:
        widget, model = _transaction_timeline()
        block = model.get_block(1)
        assert block is not None
        widget._dragging_block_id = block.id
        widget._drag_original_timing = widget.get_block_timing(block.id)

        event = FakeKeyEvent(Qt.Key.Key_Escape)
        with patch.object(TimelineWidget, "block_edit_cancelled", MagicMock()):
            widget.keyPressEvent(event)

        self.assertTrue(event.accepted)

    def test_arrow_keys_nudge_selected_block(self) -> None:
        widget, _model = _transaction_timeline()
        widget.shift_selected_block_time = MagicMock()

        up_event = FakeKeyEvent(Qt.Key.Key_Up)
        down_event = FakeKeyEvent(Qt.Key.Key_Down)
        widget.keyPressEvent(up_event)
        widget.keyPressEvent(down_event)

        widget.shift_selected_block_time.assert_any_call(0.1)
        widget.shift_selected_block_time.assert_any_call(-0.1)
        self.assertTrue(up_event.accepted)
        self.assertTrue(down_event.accepted)

    def test_drag_moves_word_timings(self) -> None:
        widget, model = _transaction_timeline()
        block = model.get_block(1)
        assert block is not None
        widget._dragging_block_id = block.id
        widget._drag_start_x = 10.0
        widget._drag_start_time = 1.0
        widget._drag_original_timing = widget.get_block_timing(block.id)

        with patch.object(
            TimelineWidget, "block_timing_preview", MagicMock()
        ), patch.object(TimelineWidget, "block_timing_changed", MagicMock()):
            widget._handle_drawing_widget_mouse_move(FakeMouseEvent(20.0))

        self.assertEqual(
            [(wt.start_time, wt.end_time) for wt in block.word_timings],
            [(2.0, 2.5), (2.5, 3.0), (3.0, 4.0)],
        )

    def test_shift_selected_block_moves_words_and_commits(self) -> None:
        widget, model = _transaction_timeline()
        block = model.get_block(1)
        assert block is not None
        widget._selected_block_id = block.id

        with patch.object(
            TimelineWidget, "block_edit_started", MagicMock()
        ) as started, patch.object(
            TimelineWidget, "block_timing_committed", MagicMock()
        ) as committed:
            result = widget.shift_selected_block_time(0.5)

        self.assertIs(result, block)
        self.assertEqual(block.start_time, 1.5)
        self.assertEqual(block.word_timings[0].start_time, 1.5)
        started.emit.assert_called_once_with(block.id)
        committed.emit.assert_called_once_with(block.id, 1.5, 3.5)

    def test_resize_keeps_opposite_edge(self) -> None:
        widget, model = _transaction_timeline()
        block = model.get_block(1)
        assert block is not None
        widget._dragging_block_id = block.id
        widget._drag_start_x = 10.0
        widget._drag_start_time = block.start_time
        widget._resize_edge = "left"
        widget._drag_original_timing = widget.get_block_timing(block.id)

        with patch.object(
            TimelineWidget, "block_timing_preview", MagicMock()
        ), patch.object(TimelineWidget, "block_timing_changed", MagicMock()):
            widget._handle_drawing_widget_mouse_move(FakeMouseEvent(25.0))

        self.assertEqual(block.end_time, 3.0)
        self.assertEqual(block.start_time, 2.5)


if __name__ == "__main__":
    unittest.main()
