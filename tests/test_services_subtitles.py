"""Tests for subtitle service helpers."""

import hashlib
import tempfile
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

from src.models import LyricsModel
from src.services.subtitles import (
    ensure_project_ass,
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

    def test_fill_lead_default_and_clamp(self):
        self.assertEqual(subtitle_settings_from_project(None)["fill_lead_seconds"], 0.15)
        for raw, expected in ((0.3, 0.3), (2.0, 0.5), (-1, 0.0), ("x", 0.15)):
            s = subtitle_settings_from_project(
                {"subtitle_settings": {"fill_lead_seconds": raw}}
            )
            self.assertEqual(s["fill_lead_seconds"], expected)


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


class TestEnsureProjectAss(unittest.TestCase):
    """Plan T1.2.a–d: ensure_project_ass integration on real tmpdir."""

    def setUp(self):
        self._tmpdir = tempfile.TemporaryDirectory()
        self.project_dir = Path(self._tmpdir.name)
        self.model = LyricsModel()
        self.model.add_block("Hola mundo", 1.0, 3.0)

    def tearDown(self):
        self._tmpdir.cleanup()

    def test_t1_2_a_writes_nonempty_ass(self):
        path = ensure_project_ass(self.model, self.project_dir, {}, force=True)
        self.assertIsNotNone(path)
        assert path is not None
        self.assertTrue(path.is_file())
        content = path.read_text(encoding="utf-8")
        self.assertIn("[Script Info]", content)
        self.assertGreater(len(content), 50)

    def test_t1_2_b_stable_hash_between_force_calls(self):
        p1 = ensure_project_ass(self.model, self.project_dir, {}, force=True)
        assert p1 is not None
        h1 = hashlib.sha256(p1.read_bytes()).hexdigest()
        p2 = ensure_project_ass(self.model, self.project_dir, {}, force=True)
        assert p2 is not None
        h2 = hashlib.sha256(p2.read_bytes()).hexdigest()
        self.assertEqual(p1, p2)
        self.assertEqual(h1, h2)

    def test_t1_2_c_force_false_skips_rewrite_when_cache_ok(self):
        first = ensure_project_ass(self.model, self.project_dir, {}, force=True)
        assert first is not None
        mtime1 = first.stat().st_mtime_ns
        content1 = first.read_bytes()
        second = ensure_project_ass(self.model, self.project_dir, {}, force=False)
        assert second is not None
        self.assertEqual(first, second)
        self.assertEqual(second.read_bytes(), content1)
        # Cache hit should not rewrite the file (mtime unchanged).
        self.assertEqual(second.stat().st_mtime_ns, mtime1)

    def test_t1_2_d_generator_failure_returns_none(self):
        with patch(
            "src.services.subtitles.generate_ass_from_project_settings",
            return_value=None,
        ):
            self.assertIsNone(
                ensure_project_ass(self.model, self.project_dir, {}, force=True)
            )


class TestEstimatePreviewEncode(unittest.TestCase):
    @patch("src.core.media.get_media_duration", return_value=60.0)
    def test_scales_duration(self, _mock):
        self.assertAlmostEqual(estimate_preview_encode_seconds("x.mp4"), 10.8)

    @patch("src.core.media.get_media_duration", return_value=None)
    def test_none_when_no_duration(self, _mock):
        self.assertIsNone(estimate_preview_encode_seconds("x.mp4"))


if __name__ == "__main__":
    unittest.main()
