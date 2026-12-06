"""Background video effects: filter strings and their place in the FFmpeg chain."""

import unittest
from unittest.mock import patch

from src.core.background_effects import BackgroundEffects
from src.core.video_generator import VideoGenerator
from src.models import LyricsModel


class TestBackgroundEffectsFilters(unittest.TestCase):
    def test_default_is_inactive_and_adds_nothing(self):
        effects = BackgroundEffects()
        self.assertFalse(effects.is_active)
        self.assertFalse(effects.needs_scale)
        self.assertEqual(effects.pre_scale_filters(), [])
        self.assertEqual(effects.post_scale_filters(1080), [])

    def test_post_scale_order(self):
        effects = BackgroundEffects(dim=0.4, blur=6.0, flip=True, grayscale=True)
        self.assertEqual(
            effects.post_scale_filters(1080),
            [
                "hflip",
                "gblur=sigma=6.00",
                "hue=s=0",
                "colorchannelmixer=rr=0.60:gg=0.60:bb=0.60",
            ],
        )

    def test_blur_scales_with_output_height(self):
        effects = BackgroundEffects(blur=6.0)
        self.assertEqual(effects.post_scale_filters(720), ["gblur=sigma=4.00"])

    def test_zoom_is_an_even_centered_crop(self):
        effects = BackgroundEffects(zoom=1.1)
        self.assertTrue(effects.is_active)
        self.assertTrue(effects.needs_scale)
        self.assertEqual(
            effects.pre_scale_filters(), ["crop=trunc(iw/1.1/2)*2:trunc(ih/1.1/2)*2"]
        )


class TestBackgroundEffectsCommand(unittest.TestCase):
    def setUp(self):
        self.gen = VideoGenerator(LyricsModel())

    def _vf(self, *, is_video=True, scale=True, effects=None, ass="subs.ass"):
        cmd = self.gen._build_ffmpeg_video_command(
            "ffmpeg",
            "song.mp4" if is_video else "song.mp3",
            "out.mp4",
            is_video=is_video,
            duration=10.0,
            size=(1280, 720),
            fps=30,
            video_bitrate="4000k",
            audio_bitrate="192k",
            encoding_preset="medium",
            ass_file_path=ass,
            scale=scale,
            background_effects=effects,
        )
        return cmd[cmd.index("-vf") + 1] if "-vf" in cmd else None

    def test_no_effects_keeps_command_unchanged(self):
        self.assertEqual(self._vf(effects=BackgroundEffects()), self._vf(effects=None))

    def test_chain_order_and_subtitles_last(self):
        effects = BackgroundEffects(dim=0.2, blur=14.0, flip=True, grayscale=True, zoom=1.2)
        parts = self._vf(effects=effects).split(",")
        names = [p.split("=", 1)[0] for p in parts]
        self.assertEqual(
            names, ["crop", "scale", "hflip", "gblur", "hue", "colorchannelmixer", "ass"]
        )
        self.assertIn("scale=1280:720", parts)

    def test_effects_without_scale_or_subtitles(self):
        vf = self._vf(scale=False, ass=None, effects=BackgroundEffects(flip=True))
        self.assertEqual(vf, "hflip")

    def test_audio_only_media_ignores_effects(self):
        effects = BackgroundEffects(dim=0.6, flip=True)
        self.assertEqual(
            self._vf(is_video=False, effects=effects),
            self._vf(is_video=False, effects=None),
        )


class TestZoomWithOriginalSize(unittest.TestCase):
    """Zoom crops the frame, so "Original" size still scales back to the source."""

    def setUp(self):
        self.gen = VideoGenerator(LyricsModel())

    def _run(self, effects):
        captured = {}

        def build(*args, **kwargs):
            captured.update(kwargs)
            return ["ffmpeg"]

        with patch.object(self.gen, "_check_ffmpeg_available", return_value=True), patch.object(
            self.gen, "_find_ffmpeg_executable", return_value="ffmpeg"
        ), patch.object(
            self.gen, "_probe_video_stream", return_value={"size": (1440, 1080), "fps": 25.0}
        ), patch.object(
            self.gen, "_build_ffmpeg_video_command", side_effect=build
        ), patch.object(
            self.gen, "_run_ffmpeg_with_progress"
        ), patch(
            "src.core.media.get_media_duration", return_value=10.0
        ), patch(
            "src.core.video_generator.Path.exists", return_value=True
        ), patch(
            "src.core.video_generator.Path.mkdir"
        ), patch(
            "src.core.video_generator.os.replace"
        ):
            self.gen.generate_video(
                media_file_path="song.mp4",
                output_path="out.mp4",
                video_size=None,
                background_effects=effects,
            )
        return captured

    def test_zoom_forces_scale_to_source_size(self):
        kwargs = self._run(BackgroundEffects(zoom=1.1))
        self.assertTrue(kwargs["scale"])
        self.assertEqual(kwargs["size"], (1440, 1080))
        self.assertEqual(kwargs["background_effects"], BackgroundEffects(zoom=1.1))

    def test_without_zoom_original_size_is_not_scaled(self):
        kwargs = self._run(BackgroundEffects(dim=0.4))
        self.assertFalse(kwargs["scale"])

    def test_inactive_effects_are_dropped(self):
        kwargs = self._run(BackgroundEffects())
        self.assertIsNone(kwargs["background_effects"])


if __name__ == "__main__":
    unittest.main()
