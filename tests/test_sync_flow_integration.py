"""End-to-end sync flow coverage without starting the full GUI."""

from __future__ import annotations

import unittest
from unittest.mock import MagicMock, patch

from PyQt6.QtCore import Qt
from PyQt6.QtGui import QUndoStack
from PyQt6.QtWidgets import QMessageBox

from src.core.stems import StemSet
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

    def test_full_sync_flow_with_phonetic_engine_and_stems(self) -> None:
        """Integration: stem resolution -> phonetic sync -> timing commit -> ASS generation."""
        import tempfile
        from pathlib import Path

        import numpy as np

        from src.core.alignment.base import TokenAlignment
        from src.core.alignment.tokens import AlignToken
        from src.core.auto_sync import sync_lyrics_to_audio
        from src.core.stems import StemSet, resolve_stems_for_alignment
        from src.core.subtitle_generator import SubtitleGenerator
        from tests.test_alignment_backend import ScriptedAlignmentBackend

        # 1. Stem set resolution
        stems = StemSet(mix="audio.mp3", vocals="audio_vocals.wav")
        choice = resolve_stems_for_alignment(
            stems,
            duration_fn=lambda path: 20.0,
            load_audio_fn=lambda path: None,
            offset_estimator_fn=lambda a, b, sr=16000: (0.0, 0.95),
            sample_rate=16000,
            isfile_fn=lambda path: True,
        )
        self.assertEqual(choice.audio_source, "vocals")

        # 2. Lyrics model with romaji
        model = LyricsModel()
        model.add_block("First anchor phrase", 1.0, 2.5, anchor=True)
        model.add_block("Tōkyō no myōjō")
        model.add_block("Last anchor phrase", 12.0, 14.0, anchor=True)

        backend = ScriptedAlignmentBackend({2: (4.0, 8.0)})
        backend.kind = "romanized"
        backend.model_id = "mms_fa"

        with (
            patch("src.core.auto_sync.get_media_duration", return_value=20.0),
            patch("src.core.auto_sync.os.path.isfile", return_value=True),
            patch("src.core.auto_sync._load_align_audio", return_value=np.zeros(16000 * 20, dtype=np.float32)),
            patch("src.core.auto_sync._run_whisperx_align"),
            patch("src.core.auto_sync._estimate_speech_intervals", return_value=[]),
        ):
            report = sync_lyrics_to_audio(
                model,
                choice.path,
                language="auto",
                device="cpu",
                alignment_backend=backend,
                align_engine="mms_fa",
                audio_source=choice.audio_source,
                audio_meta=choice.to_report(),
                quality_mode="fast",
            )

        self.assertEqual(report["align_engine"], "mms_fa")
        self.assertEqual(report["align_units_kind"], "romanized")
        self.assertEqual(report["align_language"], "latin")
        self.assertEqual(report["stem_role_used"], "vocals")
        self.assertTrue(report["invariants_ok"])

        # 3. Verify middle block positioned by core sync
        blocks = model.get_blocks()
        self.assertEqual(blocks[1].start_time, 4.0)
        self.assertEqual(blocks[1].end_time, 8.0)
        self.assertTrue(blocks[1].is_positioned())

        # 4. Apply through MainWindow callback to verify UI timing_source
        auto_data = model.to_dict_list()
        widget = _timeline(model)
        window = _window(widget)
        window._show_auto_sync_quality_summary = MagicMock()
        worker = MagicMock(was_cancelled=False, quality_report=report)
        window._auto_sync_worker = worker
        MainWindow._on_auto_sync_finished(window, True, "ok", auto_data)
        self.assertEqual(model.get_blocks()[1].timing_source, "auto")

        # 5. Generate ASS subtitles from the synced model
        with tempfile.TemporaryDirectory() as tmpdir:
            generator = SubtitleGenerator(model, Path(tmpdir))
            generator.generate_ass_file(force=True)
            ass_path = Path(tmpdir) / "subtitles.ass"
            self.assertTrue(ass_path.exists())
            content = ass_path.read_text(encoding="utf-8")
            self.assertIn("Dialogue:", content)
            self.assertIn("Tōkyō", content)
            self.assertIn("myōjō", content)
            self.assertIn(r"\kf", content)

    def test_auto_sync_prompts_and_falls_back_when_vocals_missing_for_phoneme_engine(self) -> None:
        """When phoneme_ipa is selected without vocals, prompt offers grapheme fallback."""
        model = LyricsModel()
        model.add_block("Some phrase", 0.0, 0.0)
        widget = _timeline(model)
        widget.get_blocks_model = MagicMock(return_value=model)
        window = _window(widget)
        window.control_panel.get_current_file_path.return_value = "mix.wav"
        window.control_panel.get_stem_set.return_value = StemSet(mix="mix.wav", vocals=None)
        window._auto_sync_progress_dialog = MagicMock()

        # Case 1: User accepts fallback (Yes) -> AutoSyncWorker initialized with grapheme
        with (
            patch("os.path.isfile", side_effect=lambda p: p == "mix.wav"),
            patch("src.ui.main_window.get_auto_sync_align_engine", return_value="phoneme_ipa"),
            patch("src.ui.main_window.QProgressDialog"),
            patch.object(QMessageBox, "question", return_value=QMessageBox.StandardButton.Yes) as mock_q,
            patch("src.ui.main_window.AutoSyncWorker") as mock_worker_cls,
        ):
            mock_worker = MagicMock()
            mock_worker_cls.return_value = mock_worker
            MainWindow._on_auto_sync_requested(window)

            mock_q.assert_called_once()
            self.assertIn("pista de voz", mock_q.call_args[0][2].lower())
            mock_worker_cls.assert_called_once()
            self.assertEqual(mock_worker_cls.call_args.kwargs.get("align_engine"), "grapheme")
            mock_worker.start.assert_called_once()

        # Case 2: User rejects fallback (No) -> AutoSyncWorker never started
        window._auto_sync_worker = None
        with (
            patch("os.path.isfile", side_effect=lambda p: p == "mix.wav"),
            patch("src.ui.main_window.get_auto_sync_align_engine", return_value="phoneme_ipa"),
            patch("src.ui.main_window.QProgressDialog"),
            patch.object(QMessageBox, "question", return_value=QMessageBox.StandardButton.No) as mock_q_no,
            patch("src.ui.main_window.AutoSyncWorker") as mock_worker_cls_no,
        ):
            MainWindow._on_auto_sync_requested(window)
            mock_q_no.assert_called_once()
            mock_worker_cls_no.assert_not_called()


if __name__ == "__main__":
    unittest.main()
