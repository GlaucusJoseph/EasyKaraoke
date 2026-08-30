"""Tests for the unpositioned-block rail (plan 7.2)."""

from __future__ import annotations

import unittest
from unittest.mock import MagicMock, patch

from src.models import LyricsModel
from src.ui.components.timeline_widget.timeline_rail import (
    RAIL_HEIGHT,
    chip_at,
    layout_rail_chips,
)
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
    def __init__(self, x: float, y: float) -> None:
        self._point = FakePoint(x, y)

    def button(self):
        from PyQt6.QtCore import Qt

        return Qt.MouseButton.LeftButton

    def position(self) -> FakePoint:
        return self._point


def _rail_widget() -> tuple[TimelineWidget, LyricsModel]:
    model = LyricsModel()
    widget = TimelineWidget.__new__(TimelineWidget)
    widget._duration = 10.0
    widget._current_position = 0.0
    widget._blocks_model = model
    widget._selected_block_id = None
    widget._top_margin = 10
    widget._timeline_height = 60
    widget._block_spacing = 5
    widget._dragging_block_id = None
    widget._dragging_position = False
    widget._rail_chip_id = None
    widget._rail_dragging = False
    widget._rail_drop_time = None
    widget._rail_press_position = None
    widget._get_timeline_area = lambda: (0, 100)
    widget._x_to_time = lambda x, _timeline_x, _timeline_width: x / 10
    widget._snap_to_marker = lambda value: value
    widget.timeline_drawing_widget = MagicMock()
    widget.timeline_drawing_widget.height.return_value = 200
    widget._update_timeline_display = MagicMock()
    widget.update = MagicMock()
    return widget, model


class TestTimelineRailLayout(unittest.TestCase):
    def test_layout_returns_chip_per_unpositioned_block(self) -> None:
        model = LyricsModel()
        blocks = [model.add_block(f"Block {index}") for index in range(3)]

        chips, overflow = layout_rail_chips(
            blocks, rail_x=100, rail_width=600
        )

        self.assertEqual(len(chips), 3)
        self.assertEqual(overflow, 0)

    def test_layout_caps_chips_and_reports_overflow(self) -> None:
        model = LyricsModel()
        blocks = [model.add_block(f"Block {index}") for index in range(12)]

        chips, overflow = layout_rail_chips(
            blocks, rail_x=100, rail_width=600, max_chips=8
        )

        self.assertEqual(len(chips), 8)
        self.assertEqual(overflow, 4)

    def test_layout_empty_when_all_positioned(self) -> None:
        model = LyricsModel()
        blocks = [model.add_block("A", start_time=1.0, end_time=2.0)]

        chips, overflow = layout_rail_chips(
            blocks, rail_x=100, rail_width=600
        )

        self.assertEqual(chips, ())
        self.assertEqual(overflow, 0)

    def test_chip_at_hits_inside_bounds(self) -> None:
        model = LyricsModel()
        chips, _ = layout_rail_chips(
            [model.add_block("A")], rail_x=100, rail_width=200
        )

        self.assertIs(chip_at(chips, 110, 52, rail_y=40), chips[0])

    def test_chip_at_misses_outside_rail(self) -> None:
        model = LyricsModel()
        chips, _ = layout_rail_chips(
            [model.add_block("A")], rail_x=100, rail_width=200
        )

        self.assertIsNone(
            chip_at(chips, 110, 40 + RAIL_HEIGHT, rail_y=40)
        )
        self.assertIsNone(chip_at(chips, 90, 45, rail_y=40))

    def test_labels_are_elided_source_text_unchanged(self) -> None:
        model = LyricsModel()
        source = "This is a very long lyric block label"
        block = model.add_block(source)

        chips, _ = layout_rail_chips(
            [block], rail_x=100, rail_width=60
        )

        self.assertNotEqual(chips[0].label, source)
        self.assertTrue(chips[0].label.endswith("…"))
        self.assertEqual(block.text, source)


class TestTimelineRailInteraction(unittest.TestCase):
    def test_clicking_chip_selects_block(self) -> None:
        widget, model = _rail_widget()
        block = model.add_block("A")
        with patch.object(TimelineWidget, "block_selected", MagicMock()):
            widget._handle_drawing_widget_mouse_press(FakeMouseEvent(75, 80))

        self.assertEqual(widget.get_selected_block_id(), block.id)

    def test_double_clicking_chip_places_block(self) -> None:
        widget, model = _rail_widget()
        block = model.add_block("A")
        widget.place_selected_block_at = MagicMock()

        with patch.object(TimelineWidget, "block_selected", MagicMock()):
            widget._handle_drawing_widget_mouse_double_click(
                FakeMouseEvent(75, 80)
            )

        self.assertEqual(widget.get_selected_block_id(), block.id)
        widget.place_selected_block_at.assert_called_once_with()

    def test_drag_chip_to_timeline_places_at_drop_time(self) -> None:
        widget, model = _rail_widget()
        block = model.add_block("A")
        with (
            patch.object(TimelineWidget, "block_selected", MagicMock()),
            patch.object(TimelineWidget, "block_edit_started", MagicMock()),
            patch.object(
                TimelineWidget, "block_timing_committed", MagicMock()
            ) as committed,
        ):
            widget._handle_drawing_widget_mouse_press(FakeMouseEvent(75, 80))
            widget._handle_drawing_widget_mouse_move(FakeMouseEvent(50, 120))
            widget._handle_drawing_widget_mouse_release(FakeMouseEvent(50, 120))

        self.assertTrue(block.is_positioned())
        self.assertAlmostEqual(block.start_time, 5.0)
        committed.emit.assert_called_once()

    def test_drag_chip_outside_timeline_cancels(self) -> None:
        widget, model = _rail_widget()
        block = model.add_block("A")
        with (
            patch.object(TimelineWidget, "block_selected", MagicMock()),
            patch.object(TimelineWidget, "block_edit_started", MagicMock()),
            patch.object(TimelineWidget, "block_edit_cancelled", MagicMock()) as cancelled,
            patch.object(
                TimelineWidget, "block_timing_committed", MagicMock()
            ) as committed,
        ):
            widget._handle_drawing_widget_mouse_press(FakeMouseEvent(75, 80))
            widget._handle_drawing_widget_mouse_move(FakeMouseEvent(50, 80))
            widget._handle_drawing_widget_mouse_release(FakeMouseEvent(50, 80))

        self.assertFalse(block.is_positioned())
        committed.emit.assert_not_called()
        cancelled.emit.assert_called_once_with(block.id)

    def test_drag_chip_commits_once_and_is_undoable(self) -> None:
        widget, model = _rail_widget()
        block = model.add_block("A")
        with (
            patch.object(TimelineWidget, "block_selected", MagicMock()),
            patch.object(TimelineWidget, "block_edit_started", MagicMock()) as started,
            patch.object(
                TimelineWidget, "block_timing_committed", MagicMock()
            ) as committed,
        ):
            widget._handle_drawing_widget_mouse_press(FakeMouseEvent(75, 80))
            widget._handle_drawing_widget_mouse_move(FakeMouseEvent(50, 120))
            widget._handle_drawing_widget_mouse_release(FakeMouseEvent(50, 120))

        started.emit.assert_called_once_with(block.id)
        committed.emit.assert_called_once_with(
            block.id, block.start_time, block.end_time
        )


if __name__ == "__main__":
    unittest.main()
