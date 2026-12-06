"""Export writes to a partial file: a failed/cancelled run keeps the old video."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from src.core.user_errors import QT_TRANSLATE_NOOP
from src.core.video_generator import (
    VideoGenerationCancelled,
    VideoGenerationError,
    VideoGenerator,
    partial_output_path,
)
from src.models import LyricsModel


class TestPartialOutputPath(unittest.TestCase):
    def test_extension_stays_last(self):
        self.assertEqual(
            partial_output_path(Path("out/My Song.mp4")), Path("out/My Song.partial.mp4")
        )


class TestExportKeepsPreviousVideo(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        root = Path(self._tmp.name)
        self.media = root / "song.mp4"
        self.media.write_bytes(b"media")
        self.output = root / "output" / "song.mp4"
        self.output.parent.mkdir()
        self.output.write_bytes(b"previous good video")
        self.gen = VideoGenerator(LyricsModel())

    def tearDown(self):
        self._tmp.cleanup()

    def _export(self, run_side_effect):
        commands = []

        def build(ffmpeg, media, output, **kwargs):
            commands.append(output)
            return ["ffmpeg", output]

        with patch.object(self.gen, "_check_ffmpeg_available", return_value=True), patch.object(
            self.gen, "_find_ffmpeg_executable", return_value="ffmpeg"
        ), patch.object(
            self.gen, "_probe_video_stream", return_value={"size": (640, 360), "fps": 25.0}
        ), patch.object(
            self.gen, "_build_ffmpeg_video_command", side_effect=build
        ), patch.object(
            self.gen, "_run_ffmpeg_with_progress", side_effect=run_side_effect
        ), patch("src.core.media.get_media_duration", return_value=10.0):
            self.gen.generate_video(str(self.media), str(self.output))
        return commands

    def test_success_replaces_output(self):
        def encode(cmd, **kwargs):
            Path(kwargs["output_path"]).write_bytes(b"new video")

        commands = self._export(encode)

        self.assertEqual(commands, [str(partial_output_path(self.output))])
        self.assertEqual(self.output.read_bytes(), b"new video")
        self.assertFalse(partial_output_path(self.output).exists())

    def test_cancel_keeps_previous_video_and_removes_partial(self):
        def encode(cmd, **kwargs):
            Path(kwargs["output_path"]).write_bytes(b"trunc")
            raise VideoGenerationCancelled(QT_TRANSLATE_NOOP("CoreErrors", "cancelled"))

        with self.assertRaises(VideoGenerationCancelled):
            self._export(encode)

        self.assertEqual(self.output.read_bytes(), b"previous good video")
        self.assertFalse(partial_output_path(self.output).exists())

    def test_ffmpeg_failure_keeps_previous_video(self):
        def encode(cmd, **kwargs):
            Path(kwargs["output_path"]).write_bytes(b"trunc")
            raise VideoGenerationError(QT_TRANSLATE_NOOP("CoreErrors", "failed"))

        with self.assertRaises(VideoGenerationError):
            self._export(encode)

        self.assertEqual(self.output.read_bytes(), b"previous good video")
        self.assertFalse(partial_output_path(self.output).exists())


if __name__ == "__main__":
    unittest.main()
