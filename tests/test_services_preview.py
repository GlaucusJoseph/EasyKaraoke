"""Unit tests for preview service orchestration (13.1)."""

from __future__ import annotations

import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

from src.models import LyricsModel
from src.services.preview import (
    PreviewJob,
    build_preview_worker,
    create_preview_worker,
    prepare_preview_job,
)
from src.workers.preview_worker import PreviewGenerationWorker


class TestPreviewService(unittest.TestCase):
    def setUp(self):
        self.model = LyricsModel()
        self.model.add_block("Hello", 0.0, 1.0)

    @patch("src.services.preview.generate_ass_from_project_settings")
    def test_prepare_preview_job_returns_job(self, mock_ass):
        mock_ass.return_value = Path("proj/subs.ass")
        job = prepare_preview_job(
            self.model, "song.mp3", "proj", {"subtitle_settings": {}}
        )
        self.assertIsInstance(job, PreviewJob)
        self.assertEqual(Path(job.ass_file_path), Path("proj/subs.ass"))
        self.assertEqual(job.media_file_path, "song.mp3")
        mock_ass.assert_called_once()

    @patch("src.services.preview.generate_ass_from_project_settings")
    def test_prepare_preview_job_none_on_ass_failure(self, mock_ass):
        mock_ass.return_value = None
        job = prepare_preview_job(self.model, "song.mp3", "proj", {})
        self.assertIsNone(job)

    @patch("src.services.preview.generate_ass_from_project_settings")
    def test_build_preview_worker_returns_worker(self, mock_ass):
        mock_ass.return_value = Path("proj/subs.ass")
        worker = build_preview_worker(
            self.model, "song.mp3", Path("proj"), {}
        )
        self.assertIsInstance(worker, PreviewGenerationWorker)
        self.assertEqual(worker.media_file_path, "song.mp3")
        self.assertEqual(Path(worker.ass_file_path), Path("proj/subs.ass"))

    def test_create_preview_worker_from_job(self):
        job = PreviewJob(
            lyrics_model=self.model,
            media_file_path="a.mp3",
            project_dir=Path("p"),
            ass_file_path="p/x.ass",
        )
        worker = create_preview_worker(job)
        self.assertIsInstance(worker, PreviewGenerationWorker)
        self.assertEqual(worker.ass_file_path, "p/x.ass")
