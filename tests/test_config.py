"""Unit tests for config module (load/save and preferences)."""

import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from src.utils import config


class TestConfigWithTempDir(unittest.TestCase):
    """Tests that use a temporary config directory to avoid touching real config."""

    def setUp(self):
        self.temp_dir = tempfile.mkdtemp()
        self.config_dir = Path(self.temp_dir) / "EasyKaraoke"
        self.config_dir.mkdir(parents=True, exist_ok=True)
        self.config_patcher = patch(
            "src.utils.config.get_config_dir",
            return_value=self.config_dir,
        )
        self.config_patcher.start()

    def tearDown(self):
        self.config_patcher.stop()

    def test_get_config_file(self):
        p = config.get_config_file()
        self.assertEqual(p, self.config_dir / "config.json")

    def test_load_config_missing_returns_empty(self):
        # config.json does not exist yet
        cfg = config.load_config()
        self.assertEqual(cfg, {})

    def test_save_and_load_config(self):
        data = {"last_project": "/path/to/project", "auto_save_enabled": False}
        config.save_config(data)
        loaded = config.load_config()
        self.assertEqual(loaded["last_project"], "/path/to/project")
        self.assertEqual(loaded["auto_save_enabled"], False)

    def test_load_config_invalid_json_returns_empty(self):
        config_file = config.get_config_file()
        config_file.write_text("not valid json {", encoding="utf-8")
        cfg = config.load_config()
        self.assertEqual(cfg, {})

    def test_get_last_project(self):
        config.save_config({})
        self.assertIsNone(config.get_last_project())
        config.save_last_project("/my/project")
        self.assertEqual(config.get_last_project(), "/my/project")

    def test_save_last_project(self):
        config.save_config({})
        config.save_last_project("/new/project")
        cfg = config.load_config()
        self.assertEqual(cfg.get("last_project"), "/new/project")

    def test_get_auto_save_enabled_default_true(self):
        config.save_config({})
        self.assertTrue(config.get_auto_save_enabled())

    def test_save_and_get_auto_save_enabled(self):
        config.save_auto_save_enabled(False)
        self.assertFalse(config.get_auto_save_enabled())
        config.save_auto_save_enabled(True)
        self.assertTrue(config.get_auto_save_enabled())

    def test_get_auto_save_interval_default(self):
        config.save_config({})
        self.assertEqual(config.get_auto_save_interval(), 30)

    def test_save_and_get_auto_save_interval(self):
        config.save_auto_save_interval(60)
        self.assertEqual(config.get_auto_save_interval(), 60)

    def test_get_language_none_by_default(self):
        config.save_config({})
        self.assertIsNone(config.get_language())

    def test_save_and_get_language(self):
        config.save_language("es")
        self.assertEqual(config.get_language(), "es")


    def test_whisper_model_default_base(self):
        config.save_config({})
        # Legacy getter maps default quality (balanced) → small
        self.assertEqual(config.get_whisper_model(), "small")

    def test_save_and_get_whisper_model(self):
        config.save_whisper_model("small")
        self.assertEqual(config.get_whisper_model(), "small")
        config.save_whisper_model("medium")
        self.assertEqual(config.get_whisper_model(), "medium")
        self.assertEqual(config.get_auto_sync_quality_mode(), "max")

    def test_whisper_audio_language(self):
        config.save_config({})
        self.assertIsNone(config.get_whisper_audio_language())
        config.save_whisper_audio_language("es")
        self.assertEqual(config.get_whisper_audio_language(), "es")
        config.save_whisper_audio_language(None)
        self.assertIsNone(config.get_whisper_audio_language())


class TestConfigDir(unittest.TestCase):
    """Tests for get_config_dir (with patch to avoid creating real dirs)."""

    @unittest.skipIf(os.name != "nt", "WindowsPath not available on POSIX")
    def test_get_config_dir_windows(self):
        with patch("os.name", "nt"), patch(
            "pathlib.Path.home", return_value=Path.home()
        ), patch.dict(
            "os.environ", {"APPDATA": "C:\\Users\\x\\AppData\\Roaming"}, clear=False
        ), patch.object(Path, "mkdir"):
            d = config.get_config_dir()
            self.assertIn("EasyKaraoke", str(d))
            self.assertTrue(d.name == "EasyKaraoke")

    @unittest.skipIf(os.name != "posix", "PosixPath not available on Windows")
    def test_get_config_dir_posix(self):
        with patch("os.name", "posix"), patch(
            "pathlib.Path.home", return_value=Path("/home/user")
        ), patch.object(Path, "mkdir"):
            d = config.get_config_dir()
            self.assertEqual(d, Path("/home/user/.config/EasyKaraoke"))


class TestWhisperConstants(unittest.TestCase):
    """Test WhisperX / quality-mode prefs."""

    def test_whisper_models_tuple(self):
        self.assertIn("base", config.WHISPER_MODELS)
        self.assertIn("small", config.WHISPER_MODELS)
        self.assertIn("medium", config.WHISPER_MODELS)

    def test_quality_modes(self):
        self.assertEqual(
            set(config.AUTO_SYNC_QUALITY_MODES), {"fast", "balanced", "max"}
        )

    def test_quality_mode_default_and_legacy_migration(self):
        with patch.object(config, "load_config", return_value={}):
            self.assertEqual(config.get_auto_sync_quality_mode(), "balanced")
        with patch.object(
            config, "load_config", return_value={"whisper_model": "medium"}
        ):
            self.assertEqual(config.get_auto_sync_quality_mode(), "max")
        with patch.object(
            config, "load_config", return_value={"auto_sync_quality_mode": "fast"}
        ):
            self.assertEqual(config.get_auto_sync_quality_mode(), "fast")

    def test_save_quality_mode_persists(self):
        stored = {}

        def fake_load():
            return dict(stored)

        def fake_save(cfg):
            stored.clear()
            stored.update(cfg)

        with patch.object(config, "load_config", side_effect=fake_load), patch.object(
            config, "save_config", side_effect=fake_save
        ):
            config.save_auto_sync_quality_mode("max")
            self.assertEqual(stored.get("auto_sync_quality_mode"), "max")
            config.save_auto_sync_quality_mode("nope")
            self.assertEqual(stored.get("auto_sync_quality_mode"), "balanced")


if __name__ == "__main__":
    unittest.main()
