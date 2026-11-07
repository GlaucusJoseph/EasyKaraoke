"""Unit tests for VideoGenerator progress helpers, Fast Preview, and FFmpeg export."""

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

    def test_escapes_path_and_sets_playres(self):
        filt = self.gen._ass_vf_filter("subs.ass")
        self.assertTrue(filt.startswith("ass="))
        self.assertIn("subs.ass:original_size=1920x1080", filt)

    def test_points_libass_at_bundled_fonts(self):
        filt = self.gen._ass_vf_filter("subs.ass")
        self.assertIn(":fontsdir=", filt)
        self.assertTrue(filt.endswith("resources/fonts"))

    def test_escapes_drive_colon_and_apostrophe(self):
        # Regression: "I Love Yoooooou'26" broke the old '...'-quoted filter.
        esc = VideoGenerator._escape_filter_path("C:\\proj\\I Love You'26\\subs.ass")
        self.assertEqual(esc, "C\\\\:/proj/I Love You\\\\\\'26/subs.ass")

    def test_escapes_filtergraph_separators(self):
        esc = VideoGenerator._escape_filter_path("a,b;c[d]")
        self.assertEqual(esc, "a\\,b\\;c\\[d\\]")


class TestExportAudioTrack(unittest.TestCase):
    """Instrumental karaoke: replace the media's audio with the music stem."""

    def setUp(self):
        self.gen = VideoGenerator(LyricsModel())

    def _cmd(self, is_video, audio=None):
        return self.gen._build_ffmpeg_video_command(
            "ffmpeg",
            "song.mp4",
            "out.mp4",
            is_video=is_video,
            duration=10.0,
            size=(1920, 1080),
            fps=30,
            video_bitrate="5000k",
            audio_bitrate="192k",
            encoding_preset="medium",
            ass_file_path=None,
            scale=False,
            audio_file_path=audio,
        )

    def test_video_keeps_picture_and_maps_music_audio(self):
        cmd = self._cmd(True, "music.wav")
        inputs = [cmd[i + 1] for i, arg in enumerate(cmd) if arg == "-i"]
        self.assertEqual([Path(p).name for p in inputs], ["song.mp4", "music.wav"])
        joined = " ".join(cmd)
        self.assertIn("-map 0:v:0 -map 1:a:0", joined)

    def test_video_without_music_is_unchanged(self):
        cmd = self._cmd(True)
        self.assertNotIn("-map", cmd)
        self.assertEqual(cmd.count("-i"), 1)

    def test_audio_source_uses_music_instead_of_media(self):
        cmd = self._cmd(False, "music.wav")
        inputs = [cmd[i + 1] for i, arg in enumerate(cmd) if arg == "-i"]
        self.assertTrue(inputs[0].startswith("color="))
        self.assertEqual(Path(inputs[1]).name, "music.wav")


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


class TestBuildFfmpegVideoCommand(unittest.TestCase):
    def setUp(self):
        self.gen = VideoGenerator(LyricsModel())

    def test_export_video_with_scale_and_ass(self):
        cmd = self.gen._build_ffmpeg_video_command(
            "ffmpeg",
            "song.mp4",
            "out.mp4",
            is_video=True,
            duration=10.0,
            size=(1280, 720),
            fps=30,
            video_bitrate="4000k",
            audio_bitrate="192k",
            encoding_preset="medium",
            ass_file_path="subs.ass",
            scale=True,
        )
        joined = " ".join(cmd)
        self.assertIn("scale=1280:720", joined)
        self.assertIn("original_size=1920x1080", joined)
        self.assertIn("medium", cmd)
        self.assertIn("4000k", cmd)
        self.assertNotIn("lavfi", cmd)

    def test_export_video_without_scale_keeps_source_size(self):
        cmd = self.gen._build_ffmpeg_video_command(
            "ffmpeg",
            "song.mp4",
            "out.mp4",
            is_video=True,
            duration=10.0,
            size=(1920, 1080),
            fps=30,
            video_bitrate="5000k",
            audio_bitrate="192k",
            encoding_preset="medium",
            ass_file_path=None,
            scale=False,
        )
        joined = " ".join(cmd)
        self.assertNotIn("scale=", joined)
        self.assertNotIn("-vf", cmd)

    def test_export_audio_color_background(self):
        cmd = self.gen._build_ffmpeg_video_command(
            "ffmpeg",
            "song.mp3",
            "out.mp4",
            is_video=False,
            duration=8.0,
            size=(1920, 1080),
            fps=30,
            video_bitrate="5000k",
            audio_bitrate="192k",
            encoding_preset="medium",
            ass_file_path="subs.ass",
            scale=True,
        )
        joined = " ".join(cmd)
        self.assertIn("lavfi", cmd)
        self.assertIn("-shortest", cmd)
        self.assertIn("color=c=black:s=1920x1080", joined)
        self.assertIn("original_size=1920x1080", joined)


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

    def test_export_uses_ffmpeg_path(self):
        gen = VideoGenerator(LyricsModel())
        with patch.object(gen, "_generate_ffmpeg_video") as mock_export:
            gen.generate_video(
                media_file_path="song.mp4",
                output_path="out.mp4",
                video_size=(1280, 720),
                fps=30,
                ass_file_path="subs.ass",
            )
        mock_export.assert_called_once()
        kwargs = mock_export.call_args.kwargs
        self.assertEqual(kwargs["media_file_path"], "song.mp4")
        self.assertEqual(kwargs["ass_file_path"], "subs.ass")
        self.assertFalse(kwargs["is_preview"])


if __name__ == "__main__":
    unittest.main()
