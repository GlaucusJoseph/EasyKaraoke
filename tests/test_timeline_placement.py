"""Tests for placing unpositioned timeline blocks (plan 7.1)."""

from __future__ import annotations

import unittest
from unittest.mock import MagicMock, patch

from PyQt6.QtCore import Qt

from src.core.timing_ops import DEFAULT_PLACE_DURATION
from src.models import LyricsModel
from src.ui.components.timeline_widget.timeline_widget import TimelineWidget


def _placement_timeline() -> tuple[TimelineWidget, LyricsModel]:
    model = LyricsModel()
    widget = TimelineWidget.__new__(TimelineWidget)
    widget._duration = 10.0
    widget._current_position = 0.0
    widget._blocks_model = model
    widget._selected_block_id = None
    widget.update = MagicMock()
    return widget, model


class TestTimelinePlacement(unittest.TestCase):
    def test_place_makes_block_positioned(self) -> None:
        widget, model = _placement_timeline()
        block = model.add_block("one")
        widget._selected_block_id = block.id

        with patch.object(TimelineWidget, "block_edit_started", MagicMock()), patch.object(
            TimelineWidget, "block_timing_committed", MagicMock()
        ):
            placed = widget.place_selected_block_at(2.0)

        assert placed is not None
        self.assertTrue(placed.is_positioned())
        self.assertAlmostEqual(
            placed.end_time - placed.start_time, DEFAULT_PLACE_DURATION
        )

    def test_place_clamps_to_next_positioned_block(self) -> None:
        widget, model = _placement_timeline()
        block = model.add_block("one")
        model.add_block("next", start_time=2.0, end_time=3.0)
        widget._selected_block_id = block.id

        with patch.object(TimelineWidget, "block_edit_started", MagicMock()), patch.object(
            TimelineWidget, "block_timing_committed", MagicMock()
        ):
            placed = widget.place_selected_block_at(1.0)

        assert placed is not None
        self.assertLessEqual(placed.end_time, 2.0)

    def test_place_at_media_end_still_valid(self) -> None:
        widget, model = _placement_timeline()
        block = model.add_block("one")
        widget._selected_block_id = block.id

        with patch.object(TimelineWidget, "block_edit_started", MagicMock()), patch.object(
            TimelineWidget, "block_timing_committed", MagicMock()
        ):
            placed = widget.place_selected_block_at(10.0)

        assert placed is not None
        self.assertLessEqual(placed.end_time, 10.0)
        self.assertGreater(placed.end_time, placed.start_time)

    def test_place_emits_committed_once(self) -> None:
        widget, model = _placement_timeline()
        block = model.add_block("one")
        widget._selected_block_id = block.id

        with patch.object(TimelineWidget, "block_edit_started", MagicMock()), patch.object(
            TimelineWidget, "block_timing_committed", MagicMock()
        ) as committed:
            widget.place_selected_block_at(2.0)

        committed.emit.assert_called_once_with(
            block.id, 2.0, 2.0 + DEFAULT_PLACE_DURATION
        )

    def test_place_on_positioned_block_moves_keeping_duration(self) -> None:
        widget, model = _placement_timeline()
        block = model.add_block("one", start_time=1.0, end_time=3.0)
        widget._selected_block_id = block.id

        with patch.object(TimelineWidget, "block_edit_started", MagicMock()), patch.object(
            TimelineWidget, "block_timing_committed", MagicMock()
        ):
            placed = widget.place_selected_block_at(5.0)

        assert placed is not None
        self.assertEqual((placed.start_time, placed.end_time), (5.0, 7.0))

    def test_select_next_unpositioned_skips_positioned(self) -> None:
        widget, model = _placement_timeline()
        model.add_block("positioned", start_time=1.0, end_time=2.0)
        unpositioned = model.add_block("unpositioned")

        with patch.object(TimelineWidget, "block_selected", MagicMock()):
            selected = widget.select_next_unpositioned_block()

        self.assertIs(selected, unpositioned)
        self.assertEqual(widget._selected_block_id, unpositioned.id)

    def test_place_without_selection_returns_none(self) -> None:
        widget, _model = _placement_timeline()
        self.assertIsNone(widget.place_selected_block_at())

    def test_m_from_timeline_focus_places_block(self) -> None:
        widget, _model = _placement_timeline()
        widget.place_selected_block_at = MagicMock()
        event = MagicMock()
        event.key.return_value = Qt.Key.Key_M
        event.modifiers.return_value = Qt.KeyboardModifier.NoModifier

        TimelineWidget.keyPressEvent(widget, event)

        widget.place_selected_block_at.assert_called_once_with()
        event.accept.assert_called_once_with()


if __name__ == "__main__":
    unittest.main()
