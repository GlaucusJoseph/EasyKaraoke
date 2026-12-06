"""Tests for export video dialog."""

import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from PyQt6.QtWidgets import QApplication, QMessageBox

from src.models import LyricsModel
from src.ui.dialogs.export_video_dialog import ExportVideoDialog
from src.workers import VideoExportWorker


class TestExportVideoDialog(unittest.TestCase):
    """Test cases for ExportVideoDialog."""

    @classmethod
    def setUpClass(cls):
        """Set up QApplication for all tests."""
        # Create QApplication if it doesn't exist
        cls.app = QApplication.instance()
        if cls.app is None:
            cls.app = QApplication([])

    def setUp(self):
        """Set up test fixtures."""
        # Create a mock lyrics model
        self.lyrics_model = LyricsModel()
        self.lyrics_model.global_styles = {
            "text_color": "#FFFFFF",
            "font_family": "Arial",
            "font_size": 48,
        }

        # Add some test blocks
        self.lyrics_model.add_block("Line 1", 0.0, 2.0)
        self.lyrics_model.add_block("Line 2", 2.0, 4.0)
        self.lyrics_model.add_block("Line 3", 4.0, 6.0)

        # Create a mock project manager
        self.project_manager = Mock()
        self.project_manager.is_project_open = True
        self.project_manager.get_project_path.return_value = Path("/test/project")
        self.project_manager.get_project_name.return_value = "test_project"

    def test_dialog_initialization(self):
        """Test dialog initialization."""
        dialog = ExportVideoDialog(
            lyrics_model=self.lyrics_model,
            project_manager=self.project_manager,
            media_file_path="/test/media.mp4",
        )

        self.assertIsNotNone(dialog)
        self.assertEqual(dialog.lyrics_model, self.lyrics_model)
        self.assertEqual(dialog.project_manager, self.project_manager)
        self.assertEqual(dialog.media_file_path, "/test/media.mp4")

    def test_default_output_path_generation(self):
        """Test that default output path is generated correctly."""
        with patch("pathlib.Path.mkdir"):
            dialog = ExportVideoDialog(
                lyrics_model=self.lyrics_model,
                project_manager=self.project_manager,
                media_file_path="/test/media.mp4",
            )

            output_path = dialog.output_path()

            # Should contain project name
            self.assertIn("test_project", output_path)
            # Should be in output directory
            self.assertIn("output", output_path)
            # Should have .mp4 extension
            self.assertTrue(output_path.endswith(".mp4"))

    def test_video_size_presets(self):
        """Test video size preset options."""
        dialog = ExportVideoDialog(
            lyrics_model=self.lyrics_model,
            project_manager=self.project_manager,
        )

        # Check that presets are available
        self.assertGreater(dialog.size_combo.count(), 0)

        # Check specific presets
        presets = ExportVideoDialog.VIDEO_SIZE_PRESETS
        self.assertIn("1080p (1920x1080)", presets)
        self.assertIn("720p (1280x720)", presets)
        self.assertEqual(presets["1080p (1920x1080)"], (1920, 1080))

    def test_fps_presets(self):
        """Test FPS combo has presets and default is valid."""
        dialog = ExportVideoDialog(
            lyrics_model=self.lyrics_model,
            project_manager=self.project_manager,
        )

        # FPS is a ComboBox with presets, not a spinbox
        self.assertGreater(dialog.fps_combo.count(), 0)
        presets = ExportVideoDialog.FPS_PRESETS
        self.assertIn("30 fps (NTSC/Web)", presets)
        self.assertEqual(presets["30 fps (NTSC/Web)"], 30)
        self.assertIn("24 fps (Cinema)", presets)
        self.assertIn("60 fps (HD/Web)", presets)
        # Default should be one of the preset keys
        current = dialog.fps_combo.currentText()
        self.assertIn(current, presets)

    def test_validation_no_output_path(self):
        """Test validation when no output path is provided."""
        dialog = ExportVideoDialog(
            lyrics_model=self.lyrics_model,
            project_manager=self.project_manager,
            media_file_path="/test/media.mp4",
        )

        # Clear output path
        dialog.set_output_path("")

        # Mock QMessageBox to avoid showing actual dialog
        with patch(
            "src.ui.dialogs.export_video_dialog.QMessageBox.warning"
        ) as mock_warning:
            dialog._start_export()
            mock_warning.assert_called_once()

    def test_validation_no_media_file(self):
        """Test validation when no media file is loaded."""
        dialog = ExportVideoDialog(
            lyrics_model=self.lyrics_model,
            project_manager=self.project_manager,
            media_file_path=None,  # No media file
        )

        dialog.set_output_path("/test/output.mp4")

        with patch(
            "src.ui.dialogs.export_video_dialog.QMessageBox.warning"
        ) as mock_warning:
            dialog._start_export()
            mock_warning.assert_called_once()

    def test_progress_update(self):
        """Test progress update handling."""
        dialog = ExportVideoDialog(
            lyrics_model=self.lyrics_model,
            project_manager=self.project_manager,
        )

        # Simulate progress update
        dialog._on_progress_updated(0.5, "Processing...")

        self.assertEqual(dialog.progress_bar.value(), 50)
        self.assertEqual(dialog.progress_label.text(), "Processing...")

    def test_ui_reset(self):
        """Test UI reset after export."""
        dialog = ExportVideoDialog(
            lyrics_model=self.lyrics_model,
            project_manager=self.project_manager,
        )

        # Disable some controls (as if export started)
        dialog.export_button.setEnabled(False)
        dialog.size_combo.setEnabled(False)
        dialog.progress_widget.setVisible(True)

        # Reset UI
        dialog._reset_ui()

        # Verify controls are re-enabled (video mode → video knobs on)
        self.assertTrue(dialog.export_button.isEnabled())
        self.assertTrue(dialog.size_combo.isEnabled())
        self.assertFalse(dialog.progress_widget.isVisible())

    def test_export_modes_available(self):
        dialog = ExportVideoDialog(
            lyrics_model=self.lyrics_model,
            project_manager=self.project_manager,
        )
        self.assertEqual(dialog.current_export_mode(), "video")
        self.assertEqual(dialog.mode_combo.count(), 3)

    def test_mode_disables_video_settings_for_ass(self):
        dialog = ExportVideoDialog(
            lyrics_model=self.lyrics_model,
            project_manager=self.project_manager,
            media_file_path="/test/media.mp4",
        )
        # Select ASS mode (index 1)
        dialog.mode_combo.setCurrentIndex(1)
        self.assertEqual(dialog.current_export_mode(), "ass")
        self.assertFalse(dialog.size_combo.isEnabled())
        self.assertFalse(dialog.profile_combo.isEnabled())
        self.assertTrue(dialog.output_path().endswith(".ass"))

    def test_quality_profile_applies_web_settings(self):
        dialog = ExportVideoDialog(
            lyrics_model=self.lyrics_model,
            project_manager=self.project_manager,
        )
        dialog.profile_combo.setCurrentText("Web")
        self.assertEqual(dialog.size_combo.currentText(), "720p (1280x720)")
        self.assertEqual(dialog.fps_combo.currentText(), "30 fps (NTSC/Web)")
        self.assertIn("5000k", dialog.bitrate_combo.currentText())


class TestVideoExportWorker(unittest.TestCase):
    """Test cases for VideoExportWorker."""

    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance()
        if cls.app is None:
            cls.app = QApplication([])

    def test_worker_initialization(self):
        """Test worker thread initialization."""
        mock_generator = Mock()

        worker = VideoExportWorker(
            video_generator=mock_generator,
            media_file_path="/test/media.mp4",
            output_path="/test/output.mp4",
            video_size=(1920, 1080),
            fps=30,
        )

        self.assertEqual(worker.video_generator, mock_generator)
        self.assertEqual(worker.media_file_path, "/test/media.mp4")
        self.assertEqual(worker.output_path, "/test/output.mp4")
        self.assertEqual(worker.video_size, (1920, 1080))
        self.assertEqual(worker.fps, 30)
        self.assertEqual(worker.export_mode, "video")

    def test_worker_cancellation(self):
        """Test worker cancellation propagates to VideoGenerator.request_cancel."""
        mock_generator = Mock()

        worker = VideoExportWorker(
            video_generator=mock_generator,
            media_file_path="/test/media.mp4",
            output_path="/test/output.mp4",
            video_size=(1920, 1080),
            fps=30,
        )

        self.assertFalse(worker._cancelled)

        worker.cancel()

        self.assertTrue(worker._cancelled)
        mock_generator.request_cancel.assert_called_once_with()

    def test_worker_ass_mode_copies_generated_file(self):
        import tempfile

        mock_generator = Mock()
        lyrics = LyricsModel()
        lyrics.add_block("Hi", 0.0, 1.0)

        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            out = tmp_path / "song.ass"
            with patch(
                "src.workers.video_export_worker.generate_ass_file",
                return_value=tmp_path / "subtitles.ass",
            ), patch(
                "src.workers.video_export_worker.shutil.copy2"
            ) as mock_copy:
                worker = VideoExportWorker(
                    video_generator=mock_generator,
                    media_file_path="/test/media.mp4",
                    output_path=str(out),
                    video_size=None,
                    fps=None,
                    lyrics_model=lyrics,
                    project_dir=tmp_path,
                    export_mode="ass",
                )
                finished = []
                worker.export_finished.connect(
                    lambda ok, msg: finished.append((ok, msg))
                )
                worker.run()

                self.assertTrue(finished and finished[0][0])
                mock_copy.assert_called_once()
                mock_generator.generate_video.assert_not_called()

    def test_worker_video_ass_mode_writes_clean_video_and_ass_beside_it(self):
        import tempfile

        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            src_ass = tmp_path / "generated.ass"
            src_ass.write_text("[Script Info]", encoding="utf-8")
            out = tmp_path / "exports" / "song.mp4"
            mock_generator = Mock()
            worker = VideoExportWorker(
                video_generator=mock_generator,
                media_file_path="/test/media.mp4",
                output_path=str(out),
                video_size=None,
                fps=None,
                ass_file_path=str(src_ass),
                export_mode="video_ass",
                audio_file_path="music.wav",
            )
            finished = []
            worker.export_finished.connect(lambda ok, msg: finished.append((ok, msg)))
            worker.run()

            self.assertEqual(finished, [(True, "ok_video_ass")])
            self.assertEqual(
                (tmp_path / "exports" / "song.ass").read_text(encoding="utf-8"),
                "[Script Info]",
            )
            kwargs = mock_generator.generate_video.call_args.kwargs
            # The video is clean: no subtitles burned in.
            self.assertIsNone(kwargs.get("ass_file_path"))
            self.assertEqual(kwargs["output_path"], str(out))
            self.assertEqual(kwargs["audio_file_path"], "music.wav")


class TestExportVideoIntegration(unittest.TestCase):
    """Integration tests for export video functionality."""

    @classmethod
    def setUpClass(cls):
        """Set up QApplication for all tests."""
        cls.app = QApplication.instance()
        if cls.app is None:
            cls.app = QApplication([])

    def test_export_with_no_positioned_blocks(self):
        """Test export with lyrics model that has no positioned blocks."""
        # Create model with unpositioned blocks
        lyrics_model = LyricsModel()
        lyrics_model.add_block("Line 1")  # No timing
        lyrics_model.add_block("Line 2")  # No timing

        project_manager = Mock()
        project_manager.is_project_open = True
        project_manager.get_project_path.return_value = Path("/test/project")
        project_manager.get_project_name.return_value = "test"

        dialog = ExportVideoDialog(
            lyrics_model=lyrics_model,
            project_manager=project_manager,
            media_file_path="/test/media.mp4",
        )

        # Should have 0 positioned blocks
        positioned_blocks = lyrics_model.get_positioned_blocks()
        self.assertEqual(len(positioned_blocks), 0)

        # Dialog should still be created
        self.assertIsNotNone(dialog)

    def test_export_with_positioned_blocks(self):
        """Test export with lyrics model that has positioned blocks."""
        lyrics_model = LyricsModel()
        lyrics_model.add_block("Line 1", 0.0, 2.0)
        lyrics_model.add_block("Line 2", 2.0, 4.0)

        project_manager = Mock()
        project_manager.is_project_open = True
        project_manager.get_project_path.return_value = Path("/test/project")
        project_manager.get_project_name.return_value = "test"

        dialog = ExportVideoDialog(
            lyrics_model=lyrics_model,
            project_manager=project_manager,
            media_file_path="/test/media.mp4",
        )

        # Should have 2 positioned blocks
        positioned_blocks = lyrics_model.get_positioned_blocks()
        self.assertEqual(len(positioned_blocks), 2)

        # Dialog should be created
        self.assertIsNotNone(dialog)

    def test_music_track_defaults_to_karaoke_when_available(self):
        import tempfile

        with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as music:
            music_path = music.name
        try:
            dialog = ExportVideoDialog(
                lyrics_model=LyricsModel(),
                media_file_path="/test/media.mp4",
                music_file_path=music_path,
            )
            self.assertEqual(dialog.current_audio_file(), music_path)
            dialog.audio_combo.setCurrentIndex(0)
            self.assertIsNone(dialog.current_audio_file())
        finally:
            Path(music_path).unlink()

    def test_music_option_disabled_without_stem(self):
        dialog = ExportVideoDialog(
            lyrics_model=LyricsModel(),
            media_file_path="/test/media.mp4",
            music_file_path="/missing/music.wav",
        )
        self.assertIsNone(dialog.current_audio_file())
        self.assertFalse(dialog.audio_combo.model().item(1).isEnabled())

    def test_audio_choice_disabled_for_ass_export(self):
        dialog = ExportVideoDialog(lyrics_model=LyricsModel())
        dialog.mode_combo.setCurrentIndex(dialog.mode_combo.findData("ass"))
        self.assertFalse(dialog.audio_combo.isEnabled())

    def test_export_modes_are_video_subtitles_and_video_with_separate_subtitles(self):
        dialog = ExportVideoDialog(lyrics_model=LyricsModel())
        modes = [dialog.mode_combo.itemData(i) for i in range(dialog.mode_combo.count())]
        self.assertEqual(modes, ["video", "ass", "video_ass"])

    def test_video_with_separate_subtitles_keeps_video_settings(self):
        dialog = ExportVideoDialog(lyrics_model=LyricsModel())
        dialog.mode_combo.setCurrentIndex(dialog.mode_combo.findData("video_ass"))
        self.assertTrue(dialog.audio_combo.isEnabled())
        self.assertTrue(dialog.size_combo.isEnabled())
        self.assertEqual(dialog._extension_for_mode(), ".mp4")


class TestExportCancel(unittest.TestCase):
    """Cancel never blocks the UI; the dialog closes once the worker is done."""

    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def _dialog(self) -> ExportVideoDialog:
        project_manager = Mock()
        project_manager.is_project_open = True
        project_manager.get_project_path.return_value = Path("/test/project")
        project_manager.get_project_name.return_value = "test_project"
        dialog = ExportVideoDialog(
            lyrics_model=LyricsModel(),
            project_manager=project_manager,
            media_file_path="/test/media.mp4",
        )
        dialog.worker = Mock()
        dialog.worker.isRunning.return_value = True
        return dialog

    def test_confirmed_cancel_signals_worker_without_waiting_or_closing(self):
        dialog = self._dialog()
        worker = dialog.worker
        with patch(
            "src.ui.dialogs.export_video_dialog.QMessageBox.question",
            return_value=QMessageBox.StandardButton.Yes,
        ), patch.object(dialog, "reject") as reject:
            dialog._on_cancel_clicked()

        worker.cancel.assert_called_once_with()
        worker.wait.assert_not_called()
        reject.assert_not_called()
        self.assertFalse(dialog.cancel_button.isEnabled())

    def test_finish_after_cancel_closes_without_result_dialogs(self):
        dialog = self._dialog()
        worker = dialog.worker
        dialog._cancel_requested = True
        with patch("src.ui.dialogs.export_video_dialog.QMessageBox") as boxes, patch.object(
            dialog, "reject"
        ) as reject:
            dialog._on_export_finished(True, "done")

        reject.assert_called_once_with()
        boxes.information.assert_not_called()
        boxes.critical.assert_not_called()
        worker.deleteLater.assert_called_once_with()
        self.assertIsNone(dialog.worker)


if __name__ == "__main__":
    unittest.main()
