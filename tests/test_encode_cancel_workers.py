"""Worker cancel must propagate to VideoGenerator.request_cancel (12.2 / 15.2)."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path
from unittest.mock import MagicMock, Mock

from PyQt6.QtWidgets import QApplication

from src.models import LyricsModel
from src.workers.preview_worker import PreviewGenerationWorker
from src.workers.video_export_worker import VideoExportWorker


class TestEncodeCancelWorkers(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance()
        if cls.app is None:
            cls.app = QApplication([])

    def test_export_cancel_calls_generator_request_cancel(self):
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

    def test_preview_cancel_before_run_sets_flag_only(self):
        """Before run(), there is no generator yet — cancel only sets the flag."""
        with tempfile.TemporaryDirectory() as tmp:
            worker = PreviewGenerationWorker(
                lyrics_model=LyricsModel(),
                media_file_path="/test/media.mp4",
                project_dir=Path(tmp),
                ass_file_path=str(Path(tmp) / "sub.ass"),
            )
            worker.cancel()
            self.assertTrue(worker.was_cancelled)
            self.assertIsNone(worker._video_generator)

    def test_preview_cancel_with_active_generator_requests_cancel(self):
        with tempfile.TemporaryDirectory() as tmp:
            worker = PreviewGenerationWorker(
                lyrics_model=LyricsModel(),
                media_file_path="/test/media.mp4",
                project_dir=Path(tmp),
                ass_file_path=str(Path(tmp) / "sub.ass"),
            )
            mock_gen = MagicMock()
            worker._video_generator = mock_gen

            worker.cancel()

            self.assertTrue(worker.was_cancelled)
            mock_gen.request_cancel.assert_called_once_with()


if __name__ == "__main__":
    unittest.main()
