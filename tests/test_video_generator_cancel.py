"""Unit tests for VideoGenerator cancel / FFmpeg terminate (12.2)."""

from __future__ import annotations

import subprocess
import threading
import unittest
from unittest.mock import MagicMock, patch

from src.core.video_generator import (
    VideoGenerationCancelled,
    VideoGenerator,
    hidden_subprocess_kwargs,
)
from src.models import LyricsModel


class TestHiddenSubprocessKwargs(unittest.TestCase):
    def test_windows_hides_console(self):
        with patch("src.core.video_generator.sys.platform", "win32"):
            kwargs = hidden_subprocess_kwargs()
        self.assertIn("creationflags", kwargs)
        self.assertEqual(
            kwargs["creationflags"],
            getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000),
        )

    def test_non_windows_empty(self):
        with patch("src.core.video_generator.sys.platform", "linux"):
            self.assertEqual(hidden_subprocess_kwargs(), {})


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

    def test_run_ffmpeg_passes_hidden_console_kwargs(self):
        mock_proc = MagicMock()
        mock_proc.poll.return_value = 0
        mock_proc.wait.return_value = 0
        mock_proc.stdout = iter([])
        mock_proc.stderr = iter([])

        with patch("subprocess.Popen", return_value=mock_proc) as mock_popen:
            with patch(
                "src.core.video_generator.hidden_subprocess_kwargs",
                return_value={"creationflags": 0x08000000},
            ):
                try:
                    self.gen._run_ffmpeg_with_progress(
                        ["ffmpeg", "-i", "in.mp4", "out.mp4"],
                        duration=1.0,
                        progress_callback=None,
                        progress_start=0.0,
                        progress_end=1.0,
                        status="encoding",
                        output_path="out.mp4",
                        ffmpeg_path="ffmpeg",
                    )
                except Exception:
                    pass  # only assert Popen kwargs (output path may be missing)
        mock_popen.assert_called_once()
        self.assertEqual(
            mock_popen.call_args.kwargs.get("creationflags"),
            0x08000000,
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
