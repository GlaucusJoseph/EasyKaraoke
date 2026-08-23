"""Tests for subtitle service helpers."""

import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

from src.models import LyricsModel
from src.services.subtitles import (
    estimate_preview_encode_seconds,
    generate_ass_from_project_settings,
    subtitle_settings_from_project,
)


class TestSubtitleSettingsFromProject(unittest.TestCase):
    def test_defaults(self):
        s = subtitle_settings_from_project(None)
        self.assertFalse(s["advance_subtitles"])
        self.assertFalse(s["uppercase_subtitles"])
        self.assertEqual(s["timing_offset_seconds"], 0.0)

    def test_advance_sets_offset(self):
        s = subtitle_settings_from_project(
            {"subtitle_settings": {"advance_subtitles": True, "uppercase_subtitles": True}}
        )
        self.assertTrue(s["advance_subtitles"])
        self.assertTrue(s["uppercase_subtitles"])
        self.assertEqual(s["timing_offset_seconds"], -1.5)


class TestGenerateAssFromProjectSettings(unittest.TestCase):
    @patch("src.services.subtitles.SubtitleGenerator")
    def test_returns_path_on_success(self, mock_gen_cls):
        mock_gen = MagicMock()
        mock_gen.generate_ass_file.return_value = True
        mock_gen.get_ass_file_path.return_value = "/tmp/subs.ass"
        mock_gen_cls.return_value = mock_gen

        model = LyricsModel()
        path = generate_ass_from_project_settings(model, "/proj", {})
        self.assertEqual(path, Path("/tmp/subs.ass"))
        mock_gen.generate_ass_file.assert_called_once_with()

    @patch("src.services.subtitles.SubtitleGenerator")
    def test_force_flag(self, mock_gen_cls):
        mock_gen = MagicMock()
        mock_gen.generate_ass_file.return_value = True
        mock_gen.get_ass_file_path.return_value = "/tmp/subs.ass"
        mock_gen_cls.return_value = mock_gen

        generate_ass_from_project_settings(LyricsModel(), "/proj", {}, force=True)
        mock_gen.generate_ass_file.assert_called_once_with(force=True)

    @patch("src.services.subtitles.SubtitleGenerator")
    def test_returns_none_on_failure(self, mock_gen_cls):
        mock_gen = MagicMock()
        mock_gen.generate_ass_file.return_value = False
        mock_gen_cls.return_value = mock_gen
        self.assertIsNone(generate_ass_from_project_settings(LyricsModel(), "/proj", {}))


class TestEstimatePreviewEncode(unittest.TestCase):
    @patch("src.core.media.get_media_duration", return_value=60.0)
    def test_scales_duration(self, _mock):
        self.assertAlmostEqual(estimate_preview_encode_seconds("x.mp4"), 10.8)

    @patch("src.core.media.get_media_duration", return_value=None)
    def test_none_when_no_duration(self, _mock):
        self.assertIsNone(estimate_preview_encode_seconds("x.mp4"))


if __name__ == "__main__":
    unittest.main()
