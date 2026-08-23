"""Unit tests for VideoGenerator progress helpers (11.A) and Fast Preview (11.B)."""

import unittest
from pathlib import Path
from unittest.mock import patch

from src.core.video_generator import VideoGenerationError, VideoGenerator
from src.models import LyricsModel


class TestLerpProgress(unittest.TestCase):
    def test_endpoints(self):
        self.assertAlmostEqual(VideoGenerator._lerp_progress(0.0, 0.05, 0.70), 0.05)
        self.assertAlmostEqual(VideoGenerator._lerp_progress(1.0, 0.05, 0.70), 0.70)

    def test_midpoint(self):
        self.assertAlmostEqual(VideoGenerator._lerp_progress(0.5, 0.70, 0.99), 0.845)

    def test_clamps_local(self):
        self.assertAlmostEqual(VideoGenerator._lerp_progress(-1.0, 0.1, 0.9), 0.1)
        self.assertAlmostEqual(VideoGenerator._lerp_progress(2.0, 0.1, 0.9), 0.9)


class TestAssVfFilter(unittest.TestCase):
    def setUp(self):
        self.gen = VideoGenerator(LyricsModel())

    def test_quotes_path_and_sets_playres(self):
        filt = self.gen._ass_vf_filter("subs.ass")
        self.assertTrue(filt.startswith("ass='"))
        self.assertIn("original_size=1920x1080", filt)


class TestBuildFastPreviewCommand(unittest.TestCase):
    def setUp(self):
        self.gen = VideoGenerator(LyricsModel())

    def test_video_scales_then_burns_ass(self):
        cmd = self.gen._build_fast_preview_command(
            "ffmpeg",
            "song.mp4",
            "subs.ass",
            "preview.mp4",
            is_video=True,
            duration=10.0,
        )
        joined = " ".join(cmd)
        self.assertIn("scale=854:480", joined)
        self.assertIn("original_size=1920x1080", joined)
        self.assertNotIn("lavfi", cmd)
        self.assertIn("superfast", cmd)
        self.assertNotIn("-shortest", cmd)

    def test_audio_uses_lavfi_color_and_shortest(self):
        cmd = self.gen._build_fast_preview_command(
            "ffmpeg",
            "song.mp3",
            "subs.ass",
            "preview.mp4",
            is_video=False,
            duration=12.5,
        )
        joined = " ".join(cmd)
        self.assertIn("lavfi", cmd)
        self.assertIn("-shortest", cmd)
        self.assertIn("color=c=black:s=854x480", joined)
        self.assertIn("d=12.500", joined)
        self.assertNotIn("scale=854:480", joined)

    def test_audio_without_duration_raises(self):
        with self.assertRaises(VideoGenerationError):
            self.gen._build_fast_preview_command(
                "ffmpeg",
                "song.mp3",
                "subs.ass",
                "preview.mp4",
                is_video=False,
                duration=None,
            )


class TestFastPreviewRouting(unittest.TestCase):
    def test_preview_with_ass_skips_moviepy(self):
        gen = VideoGenerator(LyricsModel())
        with patch.object(gen, "_generate_fast_preview") as mock_fast:
            gen.generate_video(
                media_file_path="song.mp4",
                output_path="out.mp4",
                is_preview=True,
                project_dir=Path("proj"),
                ass_file_path="subs.ass",
            )
        mock_fast.assert_called_once()
        kwargs = mock_fast.call_args.kwargs
        self.assertTrue(
            str(kwargs["output_path"]).replace("\\", "/").endswith("preview.mp4")
        )
        self.assertEqual(kwargs["ass_file_path"], "subs.ass")
        self.assertEqual(kwargs["media_file_path"], "song.mp4")


if __name__ == "__main__":
    unittest.main()
