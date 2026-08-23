"""Unit tests for VideoGenerator cancel / FFmpeg terminate (12.2)."""

from __future__ import annotations

import subprocess
import threading
import unittest
from unittest.mock import MagicMock, patch

from src.core.video_generator import (
    VideoGenerationCancelled,
    VideoGenerator,
)
from src.models import LyricsModel


class TestVideoGeneratorCancel(unittest.TestCase):
    def setUp(self):
        self.gen = VideoGenerator(LyricsModel())

    def test_request_cancel_sets_flag_and_terminates_process(self):
        mock_proc = MagicMock()
        mock_proc.poll.return_value = None
        self.gen._ffmpeg_process = mock_proc

        self.gen.request_cancel()

        self.assertTrue(self.gen.is_cancel_requested())
        mock_proc.terminate.assert_called_once()

    def test_request_cancel_kills_if_terminate_times_out(self):
        mock_proc = MagicMock()
        mock_proc.poll.return_value = None
        mock_proc.wait.side_effect = [
            subprocess.TimeoutExpired(cmd="ffmpeg", timeout=2.0),
            0,
        ]
        self.gen._ffmpeg_process = mock_proc

        self.gen.request_cancel()

        mock_proc.terminate.assert_called_once()
        mock_proc.kill.assert_called_once()

    def test_run_ffmpeg_aborts_when_already_cancelled(self):
        self.gen.request_cancel()
        with self.assertRaises(VideoGenerationCancelled):
            self.gen._run_ffmpeg_with_progress(
                ["ffmpeg", "-version"],
                duration=1.0,
                progress_callback=None,
                progress_start=0.0,
                progress_end=1.0,
                status="test",
                output_path="out.mp4",
                ffmpeg_path="ffmpeg",
            )

    def test_run_ffmpeg_terminates_on_cancel_during_loop(self):
        mock_proc = MagicMock()
        mock_proc.poll.return_value = None
        mock_proc.wait.return_value = 1
        mock_proc.stdout = iter([])
        mock_proc.stderr = iter([])

        cancelled_once = threading.Event()

        def progress_cb(_progress: float, _status: str) -> None:
            if not cancelled_once.is_set():
                cancelled_once.set()
                self.gen.request_cancel()

        with patch("subprocess.Popen", return_value=mock_proc):
            with self.assertRaises(VideoGenerationCancelled):
                self.gen._run_ffmpeg_with_progress(
                    ["ffmpeg", "-i", "in.mp4", "out.mp4"],
                    duration=None,
                    progress_callback=progress_cb,
                    progress_start=0.0,
                    progress_end=1.0,
                    status="encoding",
                    output_path="out.mp4",
                    ffmpeg_path="ffmpeg",
                )

        mock_proc.terminate.assert_called()
        self.assertTrue(self.gen.is_cancel_requested())
