"""Tests for timeline transport ownership (plan 1.2)."""

from __future__ import annotations

import unittest
from unittest.mock import MagicMock, patch

from src.models import LyricsModel
from src.ui.components.timeline_widget.timeline_widget import TimelineWidget


def _bare_timeline(*, duration: float = 10.0) -> TimelineWidget:
    widget = TimelineWidget.__new__(TimelineWidget)
    widget._duration = duration
    widget._current_position = 0.0
    widget._restricted_time_range = None
    widget._blocks_model = None
    widget._active_block_id = None
    widget.play_button = MagicMock()
    widget.stop_button = MagicMock()
    widget.speed_decrease_button = MagicMock()
    widget.speed_increase_button = MagicMock()
    widget.timeline_drawing_widget = MagicMock()
    widget._update_time_label = MagicMock()
    return widget


class TestTimelineTransport(unittest.TestCase):
    def test_set_playhead_position_does_not_emit_seek(self) -> None:
        widget = _bare_timeline()

        with patch.object(TimelineWidget, "seek_requested", MagicMock()) as signal:
            widget.set_playhead_position(4.0)

        signal.emit.assert_not_called()
        self.assertEqual(widget._current_position, 4.0)

    def test_set_playhead_position_clamps(self) -> None:
        widget = _bare_timeline()

        widget.set_playhead_position(-1.0)
        self.assertEqual(widget._current_position, 0.0)

        widget.set_playhead_position(15.0)
        self.assertEqual(widget._current_position, 10.0)

    def test_duration_enables_non_owning_transport_controls(self) -> None:
        widget = _bare_timeline()
        widget._owns_audio = False
        widget._update_scrollbar = MagicMock()

        widget.set_duration(10.0)

        widget.play_button.setEnabled.assert_called_once_with(True)
        widget.stop_button.setEnabled.assert_called_once_with(True)
        widget.speed_decrease_button.setEnabled.assert_called_once_with(True)
        widget.speed_increase_button.setEnabled.assert_called_once_with(True)

    def test_play_emits_transport_request(self) -> None:
        widget = _bare_timeline()
        widget._is_playing = False

        with patch.object(
            TimelineWidget, "transport_play_requested", MagicMock()
        ) as signal:
            widget.play()

        signal.emit.assert_called_once_with()
        self.assertTrue(widget._is_playing)

    def test_set_playhead_updates_active_block(self) -> None:
        model = LyricsModel()
        block = model.add_block("Hello", 2.0, 4.0)
        widget = _bare_timeline()
        widget._blocks_model = model

        widget.set_playhead_position(3.0)

        self.assertEqual(widget._active_block_id, block.id)

    def test_load_waveform_for_file_delegates_to_waveform_loader(self) -> None:
        widget = TimelineWidget.__new__(TimelineWidget)
        widget.load_waveform = MagicMock()

        widget.load_waveform_for_file("song.mp3")

        widget.load_waveform.assert_called_once_with("song.mp3")


if __name__ == "__main__":
    unittest.main()
