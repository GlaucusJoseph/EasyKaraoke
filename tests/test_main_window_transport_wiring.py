"""Tests for the unified playback wiring (plan 1.3)."""

from __future__ import annotations

import unittest
from unittest.mock import MagicMock, patch

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import QMessageBox

from src.core.timing_ops import BlockTiming
from src.models import LyricsModel, WordTiming
from src.ui.main_window import MainWindow
from src.ui.undo_commands import SetBlockTimingCommand, SetWordTimingsCommand


def _stub_main_window() -> MainWindow:
    window = MainWindow.__new__(MainWindow)
    window.tr = lambda text: text
    window.playback = MagicMock()
    window.preview = MagicMock()
    window.timeline_widget = MagicMock()
    window.timeline_widget.controls_widget = MagicMock()
    window.project_manager = MagicMock()
    window.control_panel = MagicMock()
    window._refresh_ass_live = MagicMock()
    window._sync_preview_overlay = MagicMock()
    window._update_save_status = MagicMock()
    window._ass_refresh = MagicMock()
    window.style_panel = MagicMock()
    window.lyrics_editor = MagicMock()
    window.undo_stack = MagicMock()
    window._pending_edit_before = None
    window._pending_edit_block_id = None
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
            "src.ui.main_window_auto_sync.QMessageBox", return_value=message_box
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

    def test_dubious_jump_opens_word_panel_and_seeks_word(self) -> None:
        window = _stub_main_window()
        window.word_timings_panel = MagicMock()
        window.word_timings_dock = MagicMock()
        window.playback.duration.return_value = 20.0
        model = LyricsModel()
        block = model.add_block("Hello world", 7.0, 8.0)
        block.word_timings = [
            WordTiming("Hello", 7.0, 7.4, score=0.9),
            WordTiming("world", 7.4, 8.0, score=0.1),
        ]
        window.timeline_widget.get_blocks_model.return_value = model
        go_button = object()
        message_box = MagicMock()
        message_box.addButton.side_effect = [go_button, object()]
        message_box.clickedButton.return_value = go_button

        with patch("src.ui.main_window_auto_sync.QMessageBox", return_value=message_box):
            MainWindow._show_auto_sync_quality_summary(
                window,
                {
                    "counts": {"exact": 0, "partial": 1, "failed": 0},
                    "dubious_block_ids": [block.id],
                    "dubious_word_targets": [
                        {"block_id": block.id, "word_index": 1}
                    ],
                    "low_conf_word_count": 1,
                },
            )

        window.timeline_widget.select_block.assert_called_once_with(block.id)
        window.word_timings_panel.open_for_block.assert_called_once_with(
            block,
            media_duration=20.0,
            focus_word_index=1,
        )
        window.word_timings_dock.show.assert_called_once_with()
        window.playback.seek.assert_called_once_with(7.4)
        self.assertEqual(
            message_box.addButton.call_args_list[0].args[0],
            "Go to first dubious word",
        )

    def test_quality_summary_mentions_no_anchor_degradation(self) -> None:
        window = _stub_main_window()
        model = LyricsModel()
        block = model.add_block("Dudoso", 7.0, 8.0)
        window.timeline_widget.get_blocks_model.return_value = model
        go_button = object()
        message_box = MagicMock()
        message_box.addButton.side_effect = [go_button, object()]
        message_box.clickedButton.return_value = object()

        with patch("src.ui.main_window_auto_sync.QMessageBox", return_value=message_box):
            MainWindow._show_auto_sync_quality_summary(
                window,
                {
                    "counts": {"exact": 0, "partial": 1, "failed": 0},
                    "dubious_block_ids": [block.id],
                    "degradation_step": "no_anchors",
                },
            )

        text = message_box.setText.call_args.args[0]
        self.assertIn("anchors", text.lower())

    def test_commit_pushes_single_command(self) -> None:
        window = _stub_main_window()
        model = LyricsModel()
        block = model.add_block("Hola", 1.0, 2.0)
        window.timeline_widget.get_blocks_model.return_value = model
        window.timeline_widget.get_block_timing.side_effect = [
            BlockTiming(1.0, 2.0),
            BlockTiming(2.0, 3.0),
        ]

        MainWindow._on_block_edit_started(window, block.id)
        block.start_time = 2.0
        block.end_time = 3.0
        MainWindow._on_block_timing_committed(window, 1, 1.0, 2.0)

        window.undo_stack.push.assert_called_once()
        command = window.undo_stack.push.call_args.args[0]
        self.assertIsInstance(command, SetBlockTimingCommand)

    def test_cancel_pushes_nothing(self) -> None:
        window = _stub_main_window()
        model = LyricsModel()
        block = model.add_block("Hola", 1.0, 2.0)
        window.timeline_widget.get_blocks_model.return_value = model
        window.timeline_widget.get_block_timing.side_effect = [
            BlockTiming(1.0, 2.0),
            BlockTiming(2.0, 3.0),
        ]

        MainWindow._on_block_edit_started(window, block.id)
        MainWindow._on_block_edit_cancelled(window, block.id)
        MainWindow._on_block_timing_committed(window, block.id, 2.0, 3.0)

        window.undo_stack.push.assert_not_called()

    def test_undo_triggers_persist_and_ass_flush(self) -> None:
        window = _stub_main_window()
        model = LyricsModel()
        block = model.add_block("Hola", 1.0, 2.0)
        window.timeline_widget.get_blocks_model.return_value = model
        window.timeline_widget.get_selected_block_id.return_value = block.id

        MainWindow._on_timing_command_applied(window)

        window.project_manager.update_project_data.assert_called_once_with(
            {"blocks": model.to_dict_list()}
        )
        window._ass_refresh.request.assert_called_once_with()
        window._ass_refresh.flush.assert_called_once_with()
        window.timeline_widget.update.assert_called_once_with()
        window.style_panel.set_selected_block.assert_called_once_with(block)

    def test_preview_does_not_persist(self) -> None:
        window = _stub_main_window()

        MainWindow._on_block_timing_preview(window, 1, 1.0, 2.0)

        window.project_manager.update_project_data.assert_not_called()
        window._sync_preview_overlay.assert_called_once_with()

    def test_preview_requests_debounced_refresh(self) -> None:
        window = _stub_main_window()

        MainWindow._on_block_timing_preview(window, 1, 1.0, 2.0)

        window._ass_refresh.request.assert_called_once_with()
        window._refresh_ass_live.assert_not_called()
        window._sync_preview_overlay.assert_called_once_with()

    def test_commit_flushes_refresh(self) -> None:
        window = _stub_main_window()
        model = LyricsModel()
        block = model.add_block("Hola", 1.0, 2.0)
        window.timeline_widget.get_blocks_model.return_value = model
        window.timeline_widget.get_block_timing.side_effect = [
            BlockTiming(1.0, 2.0),
            BlockTiming(2.0, 3.0),
        ]

        MainWindow._on_block_edit_started(window, block.id)
        block.start_time = 2.0
        block.end_time = 3.0
        window.undo_stack.push.side_effect = lambda command: command.redo()
        MainWindow._on_block_timing_committed(window, block.id, 2.0, 3.0)

        window._ass_refresh.flush.assert_called_once_with()
        window._refresh_ass_live.assert_not_called()

    def test_manual_edit_marks_source_manual(self) -> None:
        window = _stub_main_window()
        model = LyricsModel()
        block = model.add_block("Hola", 1.0, 2.0)
        window.timeline_widget.get_blocks_model.return_value = model
        window.timeline_widget.get_block_timing.side_effect = [
            BlockTiming(1.0, 2.0),
            BlockTiming(2.0, 3.0),
        ]
        window.undo_stack.push.side_effect = lambda command: command.redo()

        MainWindow._on_block_edit_started(window, block.id)
        MainWindow._on_block_timing_committed(window, block.id, 2.0, 3.0)

        self.assertEqual(block.timing_source, "manual")

    def test_auto_sync_marks_source_auto(self) -> None:
        model = LyricsModel()
        first = model.add_block("first", 1.0, 2.0)
        second = model.add_block("second", 2.0, 3.0)

        MainWindow._mark_auto_sync_provenance(model)

        self.assertEqual(first.timing_source, "auto")
        self.assertEqual(second.timing_source, "auto")

    def test_auto_sync_keeps_manual_anchor_source(self) -> None:
        model = LyricsModel()
        anchor = model.add_block(
            "anchor",
            1.0,
            2.0,
            timing_source="manual",
            anchor=True,
        )

        MainWindow._mark_auto_sync_provenance(model)

        self.assertEqual(anchor.timing_source, "manual")

    def test_preview_without_model_is_noop(self) -> None:
        window = _stub_main_window()
        window.timeline_widget.get_blocks_model.return_value = None

        MainWindow._on_block_timing_committed(window, 1, 1.0, 2.0)

        window.project_manager.update_project_data.assert_not_called()
        window._refresh_ass_live.assert_not_called()

    def test_nudge_does_not_persist_a_second_time(self) -> None:
        window = _stub_main_window()
        block = MagicMock()
        window.timeline_widget.shift_selected_block_time.return_value = block
        window.timeline_widget.get_blocks_model.return_value = MagicMock()

        MainWindow._adjust_selected_block_time(window, 0.1)

        window.project_manager.update_project_data.assert_not_called()

    def test_word_detail_opens_dock_for_positioned_block(self) -> None:
        window = _stub_main_window()
        model = LyricsModel()
        block = model.add_block("Hola mundo", 1.0, 3.0)
        window.timeline_widget.get_blocks_model.return_value = model
        window.word_timings_panel = MagicMock()
        window.word_timings_dock = MagicMock()
        window.playback.duration.return_value = 10.0

        MainWindow._on_timeline_word_detail_requested(window, block.id)

        window.word_timings_panel.open_for_block.assert_called_once_with(
            block,
            media_duration=10.0,
        )
        window.word_timings_dock.show.assert_called_once_with()
        window.playback.seek.assert_called_once_with(1.0)

    def test_word_detail_refuses_unpositioned_block(self) -> None:
        window = _stub_main_window()
        model = LyricsModel()
        block = model.add_block("Hola mundo")
        window.timeline_widget.get_blocks_model.return_value = model

        with patch("src.ui.main_window.QMessageBox.warning") as warning:
            MainWindow._on_timeline_word_detail_requested(window, block.id)

        warning.assert_called_once()
        window.playback.seek.assert_not_called()

    def test_word_commit_pushes_word_command(self) -> None:
        window = _stub_main_window()
        model = LyricsModel()
        block = model.add_block(
            "Hola mundo",
            1.0,
            3.0,
            word_timings=[WordTiming("Hola", 1.0, 2.0), WordTiming("mundo", 2.0, 3.0)],
        )
        window.timeline_widget.get_blocks_model.return_value = model
        after = (WordTiming("Hola", 1.2, 2.1), WordTiming("mundo", 2.1, 3.0))

        MainWindow._on_word_timings_committed(window, block.id, after)

        command = window.undo_stack.push.call_args.args[0]
        self.assertIsInstance(command, SetWordTimingsCommand)

    def test_word_clear_asks_confirmation(self) -> None:
        window = _stub_main_window()
        model = LyricsModel()
        block = model.add_block(
            "Hola",
            1.0,
            2.0,
            word_timings=[WordTiming("Hola", 1.0, 2.0)],
        )
        window.timeline_widget.get_blocks_model.return_value = model
        with patch(
            "src.ui.main_window.QMessageBox.question",
            return_value=QMessageBox.StandardButton.No,
        ) as question:
            MainWindow._on_word_timings_committed(window, block.id, ())

        question.assert_called_once()
        window.undo_stack.push.assert_not_called()

    def test_main_timeline_edit_refreshes_open_panel(self) -> None:
        window = _stub_main_window()
        model = LyricsModel()
        block = model.add_block("Hola", 1.0, 2.0)
        window.timeline_widget.get_blocks_model.return_value = model
        window.timeline_widget.get_selected_block_id.return_value = None
        window.word_timings_dock = MagicMock()
        window.word_timings_dock.isVisible.return_value = True
        window.word_timings_panel = MagicMock()
        window.word_timings_panel.current_block_id.return_value = block.id
        window.playback.duration.return_value = 10.0

        MainWindow._on_timing_command_applied(window, block.id)

        window.word_timings_panel.open_for_block.assert_called_once_with(
            block,
            media_duration=10.0,
        )

    def test_ctrl_z_undoes_and_ctrl_y_redoes(self) -> None:
        window = _stub_main_window()
        undo_event = MagicMock()
        undo_event.key.return_value = Qt.Key.Key_Z
        undo_event.modifiers.return_value = Qt.KeyboardModifier.ControlModifier
        redo_event = MagicMock()
        redo_event.key.return_value = Qt.Key.Key_Y
        redo_event.modifiers.return_value = Qt.KeyboardModifier.ControlModifier

        MainWindow.keyPressEvent(window, undo_event)
        MainWindow.keyPressEvent(window, redo_event)

        window.undo_stack.undo.assert_called_once_with()
        window.undo_stack.redo.assert_called_once_with()
        undo_event.accept.assert_called_once_with()
        redo_event.accept.assert_called_once_with()

    def test_ctrl_shift_z_redoes(self) -> None:
        window = _stub_main_window()
        event = MagicMock()
        event.key.return_value = Qt.Key.Key_Z
        event.modifiers.return_value = (
            Qt.KeyboardModifier.ControlModifier | Qt.KeyboardModifier.ShiftModifier
        )

        MainWindow.keyPressEvent(window, event)

        window.undo_stack.redo.assert_called_once_with()
        event.accept.assert_called_once_with()

    def test_m_places_selected_block_at_playhead(self) -> None:
        window = _stub_main_window()
        event = MagicMock()
        event.key.return_value = Qt.Key.Key_M
        event.modifiers.return_value = Qt.KeyboardModifier.NoModifier

        MainWindow.keyPressEvent(window, event)

        window.timeline_widget.place_selected_block_at.assert_called_once_with()
        event.accept.assert_called_once_with()

    def test_n_selects_unpositioned_without_seeking(self) -> None:
        window = _stub_main_window()
        event = MagicMock()
        event.key.return_value = Qt.Key.Key_N
        event.modifiers.return_value = Qt.KeyboardModifier.NoModifier
        block = MagicMock()
        block.is_positioned.return_value = False
        window.timeline_widget.select_next_unpositioned_block.return_value = block

        MainWindow.keyPressEvent(window, event)

        window.timeline_widget.select_next_unpositioned_block.assert_called_once_with()
        window.playback.seek.assert_not_called()
        event.accept.assert_called_once_with()

    def test_clear_timing_empties_words_and_source(self) -> None:
        window = _stub_main_window()
        model = LyricsModel()
        block = model.add_block(
            "Hola mundo",
            start_time=1.0,
            end_time=2.0,
        )
        block.word_timings = [WordTiming("Hola", 1.0, 1.5)]
        window.timeline_widget.get_blocks_model.return_value = model
        window.timeline_widget.get_block_timing.return_value = BlockTiming(
            1.0, 2.0, tuple(block.word_timings)
        )
        window.undo_stack.push.side_effect = lambda command: command.redo()

        with patch(
            "src.ui.main_window.QMessageBox.question",
            return_value=QMessageBox.StandardButton.Yes,
        ) as question:
            MainWindow._on_timeline_clear_timing_requested(window, block.id)

        question.assert_called_once()
        window.undo_stack.push.assert_called_once()
        self.assertEqual(block.word_timings, [])
        self.assertEqual(block.timing_source, "none")

    def test_clear_timing_cancelled_does_not_push(self) -> None:
        window = _stub_main_window()
        model = LyricsModel()
        block = model.add_block("Hola", start_time=1.0, end_time=2.0)
        block.word_timings = [WordTiming("Hola", 1.0, 1.5)]
        window.timeline_widget.get_blocks_model.return_value = model

        with patch(
            "src.ui.main_window.QMessageBox.question",
            return_value=QMessageBox.StandardButton.No,
        ):
            MainWindow._on_timeline_clear_timing_requested(window, block.id)

        window.undo_stack.push.assert_not_called()
        self.assertTrue(block.is_positioned())

    def test_anchor_toggle_flips_flag(self) -> None:
        window = _stub_main_window()
        model = LyricsModel()
        block = model.add_block("Anchor", start_time=1.0, end_time=2.0)
        window.timeline_widget.get_blocks_model.return_value = model

        MainWindow._on_timeline_anchor_toggle_requested(window, block.id)
        self.assertTrue(block.anchor)
        MainWindow._on_timeline_anchor_toggle_requested(window, block.id)
        self.assertFalse(block.anchor)



class TestUndoHistoryFollowsModel(unittest.TestCase):
    """Undo commands hold the model they edited; a replaced model drops them."""

    def _window(self) -> MainWindow:
        window = _stub_main_window()
        window._undo_model = None
        return window

    def test_new_model_clears_history(self) -> None:
        window = self._window()
        first, second = LyricsModel(), LyricsModel()

        MainWindow._reset_undo_for_model(window, first)
        MainWindow._reset_undo_for_model(window, second)

        self.assertEqual(window.undo_stack.clear.call_count, 2)
        self.assertIs(window._undo_model, second)

    def test_same_model_keeps_history(self) -> None:
        window = self._window()
        model = LyricsModel()
        MainWindow._reset_undo_for_model(window, model)
        window.undo_stack.clear.reset_mock()

        MainWindow._reset_undo_for_model(window, model)

        window.undo_stack.clear.assert_not_called()

    def test_stale_command_cannot_reach_replaced_model(self) -> None:
        """End to end with a real QUndoStack: Ctrl+Z after a re-parse is a no-op."""
        from PyQt6.QtGui import QUndoStack

        window = self._window()
        window.undo_stack = QUndoStack()
        old_model = LyricsModel()
        block = old_model.add_block("Hola", 1.0, 2.0)
        MainWindow._reset_undo_for_model(window, old_model)
        applied = MagicMock()
        window.undo_stack.push(
            SetBlockTimingCommand(
                model=old_model,
                block_id=block.id,
                before=BlockTiming(1.0, 2.0, ()),
                after=BlockTiming(3.0, 4.0, ()),
                on_applied=applied,
                text="Move phrase",
            )
        )
        applied.reset_mock()

        MainWindow._reset_undo_for_model(window, LyricsModel())
        window.undo_stack.undo()

        self.assertFalse(window.undo_stack.canUndo())
        applied.assert_not_called()


if __name__ == "__main__":
    unittest.main()
