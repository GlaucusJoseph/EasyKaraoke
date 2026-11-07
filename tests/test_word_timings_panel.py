"""Tests for the non-modal word timings panel contract."""

from __future__ import annotations

import unittest
from unittest.mock import MagicMock, patch

from src.models import LyricBlock, WordTiming
from src.ui.components.word_timings_panel.word_timings_panel import (
    WordTimingsPanel,
    word_count_mismatch,
)


def _panel(block: LyricBlock | None = None) -> WordTimingsPanel:
    panel = WordTimingsPanel.__new__(WordTimingsPanel)
    panel._block = block
    panel._media_duration = 10.0
    panel._auto_snapshot = None
    panel._range_playback_requested = False
    panel._saved_playback_rate = None
    panel.playback = MagicMock()
    panel.timeline_widget = MagicMock()
    panel.header_label = MagicMock()
    panel.warning_label = MagicMock()
    panel.reset_button = MagicMock()
    panel.clear_button = MagicMock()
    panel.distribute_button = MagicMock()
    panel.close_button = MagicMock()
    panel.next_dubious_button = MagicMock()
    panel.accept_button = MagicMock()
    panel.tr = lambda text: f"translated:{text}"
    return panel


class TestWordTimingsPanel(unittest.TestCase):
    def test_retranslate_updates_persistent_controls(self) -> None:
        panel = _panel()

        panel._retranslate_ui()

        panel.distribute_button.setText.assert_called_once_with(
            "translated:Distribute evenly"
        )
        panel.reset_button.setText.assert_called_once_with(
            "translated:Restore (Auto-sync)"
        )
        panel.clear_button.setText.assert_called_once_with(
            "translated:Clear word timings"
        )
        panel.close_button.setText.assert_called_once_with("translated:Close")
        panel.next_dubious_button.setText.assert_called_once_with(
            "translated:Next dubious word (F8)"
        )
        panel.accept_button.setText.assert_called_once_with("translated:Accept word")

    def test_open_for_block_configures_restricted_range(self) -> None:
        block = LyricBlock(id=7, text="one two", start_time=2.0, end_time=4.0)
        panel = _panel()

        panel.open_for_block(block, media_duration=12.0)

        panel.timeline_widget.set_restricted_time_range.assert_called_once_with(2.0, 4.0)

    def test_open_for_block_enables_word_mode(self) -> None:
        block = LyricBlock(id=7, text="one two", start_time=2.0, end_time=4.0)
        panel = _panel()

        panel.open_for_block(block, media_duration=12.0)

        panel.timeline_widget.set_word_sync_mode.assert_called_once_with(
            enabled=True,
            show_word_blocks=True,
            word_blocks_selectable=True,
        )

    def test_open_for_block_slows_playback_only_on_first_open(self) -> None:
        block = LyricBlock(id=7, text="one two", start_time=2.0, end_time=4.0)
        panel = _panel()
        panel.playback.rate.return_value = 1.0

        panel.open_for_block(block, media_duration=12.0)
        panel.timeline_widget.set_playback_speed.assert_called_once_with(0.25)

        # The user picks 0.5x, then an edit refreshes the open panel.
        panel.timeline_widget.set_playback_speed.reset_mock()
        panel.open_for_block(block, media_duration=12.0)
        panel.timeline_widget.set_playback_speed.assert_not_called()

        panel.clear()
        panel.playback.set_rate.assert_called_with(1.0)

    def test_open_for_block_selects_focus_word(self) -> None:
        block = LyricBlock(id=7, text="one two", start_time=2.0, end_time=4.0)
        block.word_timings = [
            WordTiming("one", 2.0, 3.0),
            WordTiming("two", 3.0, 4.0),
        ]
        panel = _panel()
        word_model = MagicMock()
        word_model.get_blocks.return_value = [
            LyricBlock(id=11, text="one", start_time=2.0, end_time=3.0),
            LyricBlock(id=12, text="two", start_time=3.0, end_time=4.0),
        ]
        panel.timeline_widget.get_blocks_model.return_value = word_model

        panel.open_for_block(block, media_duration=12.0, focus_word_index=1)

        panel.timeline_widget.select_block.assert_called_once_with(12)

    def test_internal_commit_emits_word_timings(self) -> None:
        block = LyricBlock(id=7, text="one two", start_time=0.0, end_time=2.0)
        panel = _panel(block)
        model = MagicMock()
        model.get_blocks.return_value = [
            LyricBlock(id=1, text="one", start_time=0.0, end_time=1.0),
            LyricBlock(id=2, text="two", start_time=1.0, end_time=2.0),
        ]
        panel.timeline_widget.get_blocks_model.return_value = model
        signal = MagicMock()

        with patch.object(WordTimingsPanel, "word_timings_committed", signal):
            panel._on_timeline_timing_committed(1, 0.1, 1.1)

        signal.emit.assert_called_once()
        self.assertEqual(signal.emit.call_args.args[0], 7)
        self.assertEqual(len(signal.emit.call_args.args[1]), 2)

    def test_distribute_emits_even_timings(self) -> None:
        block = LyricBlock(id=7, text="one two", start_time=2.0, end_time=4.0)
        panel = _panel(block)
        signal = MagicMock()

        with patch.object(WordTimingsPanel, "word_timings_committed", signal):
            panel._distribute_words()

        timings = signal.emit.call_args.args[1]
        self.assertEqual(timings[0].start_time, 2.0)
        self.assertEqual(timings[-1].end_time, 4.0)

    def test_clear_emits_empty_tuple(self) -> None:
        panel = _panel(LyricBlock(id=7, text="one", start_time=0.0, end_time=1.0))
        signal = MagicMock()

        with patch.object(WordTimingsPanel, "word_timings_committed", signal):
            panel._clear_word_timings()

        self.assertEqual(signal.emit.call_args.args, (7, ()))

    def test_seek_is_clamped_to_block_range(self) -> None:
        block = LyricBlock(id=7, text="one", start_time=2.0, end_time=4.0)
        panel = _panel(block)

        panel._seek_in_block(10.0)

        panel.playback.seek.assert_called_once_with(4.0)

    def test_panel_playback_stays_inside_block_range(self) -> None:
        block = LyricBlock(id=7, text="one", start_time=2.0, end_time=4.0)
        panel = _panel(block)

        panel._play_block()
        panel._on_playback_position_changed(4.0)

        panel.playback.seek.assert_called_once_with(2.0)
        panel.playback.play.assert_called_once_with()
        panel.playback.pause.assert_called_once_with()

    def test_panel_creates_no_media_player(self) -> None:
        panel = _panel()

        self.assertNotIn("media_player", panel.__dict__)

    def test_word_count_mismatch_shows_warning_without_touching_text(self) -> None:
        block = LyricBlock(
            id=7,
            text="one two",
            start_time=2.0,
            end_time=4.0,
            word_timings=[WordTiming("one", 2.0, 3.0)],
        )
        original_text = block.text
        panel = _panel()

        panel.open_for_block(block, media_duration=12.0)

        self.assertTrue(word_count_mismatch(block))
        panel.warning_label.setVisible.assert_called_once_with(True)
        self.assertEqual(block.text, original_text)


if __name__ == "__main__":
    unittest.main()


class TestAcceptWords(unittest.TestCase):
    def _block(self):
        return LyricBlock(
            id=3,
            text="ka mi",
            start_time=0.0,
            end_time=1.0,
            word_timings=[
                WordTiming("ka", 0.0, 0.5, score=0.3),
                WordTiming("mi", 0.5, 1.0, score=0.3),
            ],
        )

    def test_accept_selected_word_only(self) -> None:
        panel = _panel(self._block())
        word_model = MagicMock()
        word_model.get_blocks.return_value = [MagicMock(id=11), MagicMock(id=12)]
        panel.timeline_widget.get_blocks_model.return_value = word_model
        panel.timeline_widget.get_selected_block_id.return_value = 12
        emitted = []
        panel._emit_timings = emitted.append
        panel._accept_words()
        self.assertEqual([w.score for w in emitted[0]], [0.3, 1.0])

    def test_accept_without_selection_confirms_all_dubious(self) -> None:
        panel = _panel(self._block())
        panel.timeline_widget.get_blocks_model.return_value = None
        panel.timeline_widget.get_selected_block_id.return_value = None
        emitted = []
        panel._emit_timings = emitted.append
        panel._accept_words()
        self.assertEqual([w.score for w in emitted[0]], [1.0, 1.0])
