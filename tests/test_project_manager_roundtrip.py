"""ProjectManager disk roundtrip: create → save → open."""

import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from src.core.project_errors import ProjectErrorCode
from src.core.project_manager import ProjectManager


class TestProjectManagerRoundtrip(unittest.TestCase):
    """Fase 9.2: persist lyrics/blocks/styles across save↔open."""

    def setUp(self):
        self._tmpdir = tempfile.TemporaryDirectory()
        self.root = Path(self._tmpdir.name)
        self.project_dir = self.root / "DemoSong"
        self._patcher = patch("src.core.project_manager.save_last_project")
        self.mock_save_last = self._patcher.start()

    def tearDown(self):
        self._patcher.stop()
        self._tmpdir.cleanup()

    def test_create_save_open_preserves_core_fields(self):
        pm = ProjectManager()
        self.assertTrue(pm.create_new_project(self.project_dir))
        self.assertTrue(pm.is_project_open)
        self.mock_save_last.assert_called()

        blocks = [
            {
                "id": 1,
                "text": "Hola mundo",
                "start_time": 1.0,
                "end_time": 2.5,
                "style_mode": "individual",
                "styles": {"position": "Abajo", "font_size": 60},
                "group": "Verse",
            }
        ]
        pm.update_project_data(
            {
                "lyrics_text": "Hola mundo",
                "media_file": "audio.mp3",
                "blocks": blocks,
                "global_styles": {"position": "Centro", "font_size": 48},
                "groups": {"Verse": {"styles": {"text_color": "#FF0000"}}},
                "settings": {"preview_fps": 24},
            }
        )
        ok, err = pm.save_project()
        self.assertTrue(ok, err)
        self.assertFalse(pm.has_unsaved_changes())

        pm2 = ProjectManager()
        ok, err = pm2.open_project(self.project_dir)
        self.assertTrue(ok, err)
        data = pm2.get_project_data()
        self.assertIsNotNone(data)

        self.assertEqual(data["name"], "DemoSong")
        self.assertEqual(data["lyrics_text"], "Hola mundo")
        self.assertEqual(data["media_file"], "audio.mp3")
        self.assertEqual(data["settings"]["preview_fps"], 24)
        self.assertEqual(data["version"], ProjectManager.CURRENT_VERSION)

        # Legacy positions migrate on open
        self.assertEqual(data["global_styles"]["position"], "center")
        self.assertEqual(data["blocks"][0]["styles"]["position"], "bottom")
        self.assertEqual(data["blocks"][0]["text"], "Hola mundo")
        self.assertEqual(data["blocks"][0]["start_time"], 1.0)
        self.assertEqual(data["blocks"][0]["group"], "Verse")
        self.assertEqual(
            data["groups"]["Verse"]["styles"]["text_color"], "#FF0000"
        )

        project_file = self.project_dir / ProjectManager.PROJECT_FILE
        self.assertTrue(project_file.is_file())

    def test_create_refuses_existing_project(self):
        pm = ProjectManager()
        self.assertTrue(pm.create_new_project(self.project_dir))
        pm2 = ProjectManager()
        self.assertFalse(pm2.create_new_project(self.project_dir))

    def test_open_missing_dir(self):
        pm = ProjectManager()
        ok, err = pm.open_project(self.root / "missing")
        self.assertFalse(ok)
        self.assertEqual(err.code, ProjectErrorCode.DIR_NOT_FOUND)

    def test_open_missing_project_json(self):
        empty = self.root / "empty_dir"
        empty.mkdir()
        pm = ProjectManager()
        ok, err = pm.open_project(empty)
        self.assertFalse(ok)
        self.assertEqual(err.code, ProjectErrorCode.PROJECT_FILE_MISSING)

    def test_project_roundtrip_preserves_all_three_stems(self):
        pm = ProjectManager()
        self.assertTrue(pm.create_new_project(self.project_dir))

        pm.update_project_data(
            {
                "stems": {
                    "mix": "audio/mix.mp3",
                    "vocals": "audio/vocals.wav",
                    "music": "audio/music.wav",
                }
            }
        )
        ok, err = pm.save_project()
        self.assertTrue(ok, err)

        pm2 = ProjectManager()
        ok, err = pm2.open_project(self.project_dir)
        self.assertTrue(ok, err)
        data = pm2.get_project_data()
        self.assertIsNotNone(data)
        self.assertIn("stems", data)
        self.assertEqual(data["stems"]["mix"], "audio/mix.mp3")
        self.assertEqual(data["stems"]["vocals"], "audio/vocals.wav")
        self.assertEqual(data["stems"]["music"], "audio/music.wav")
        # Legacy media_file stays synced with mix
        self.assertEqual(data["media_file"], "audio/mix.mp3")
        # Helper get_stems() returns StemSet
        stems = pm2.get_stems()
        self.assertEqual(stems.mix, "audio/mix.mp3")
        self.assertEqual(stems.vocals, "audio/vocals.wav")
        self.assertEqual(stems.music, "audio/music.wav")

    def test_legacy_project_without_stems_still_loads(self):
        # Construct a raw legacy project.json without 'stems' field
        self.project_dir.mkdir(parents=True, exist_ok=True)
        legacy_data = {
            "version": "1.0",
            "name": "LegacyProject",
            "created": "2025-01-01T00:00:00",
            "modified": "2025-01-01T00:00:00",
            "media_file": "legacy_song.mp3",
            "vocals_file": "legacy_vocals.wav",
            "music_file": "legacy_music.wav",
            "lyrics_text": "Legacy lyrics",
            "blocks": [],
            "global_styles": {},
            "groups": {},
            "settings": {},
        }
        project_file = self.project_dir / ProjectManager.PROJECT_FILE
        import json

        with open(project_file, "w", encoding="utf-8") as f:
            json.dump(legacy_data, f)

        pm = ProjectManager()
        ok, err = pm.open_project(self.project_dir)
        self.assertTrue(ok, err)
        data = pm.get_project_data()
        self.assertIsNotNone(data)
        self.assertIn("stems", data)
        self.assertEqual(data["stems"]["mix"], "legacy_song.mp3")
        self.assertEqual(data["stems"]["vocals"], "legacy_vocals.wav")
        self.assertEqual(data["stems"]["music"], "legacy_music.wav")
        self.assertEqual(data["media_file"], "legacy_song.mp3")

    def test_failed_save_leaves_previous_project_json_intact(self):
        pm = ProjectManager()
        self.assertTrue(pm.create_new_project(self.project_dir))
        project_file = self.project_dir / ProjectManager.PROJECT_FILE
        before = project_file.read_text(encoding="utf-8")

        pm.update_project_data({"settings": {"not_json": object()}})
        ok, err = pm.save_project()

        self.assertFalse(ok)
        self.assertEqual(err.code, ProjectErrorCode.SAVE_UNEXPECTED)
        self.assertEqual(project_file.read_text(encoding="utf-8"), before)
        self.assertEqual(sorted(p.name for p in self.project_dir.iterdir()),
                         ["project.json", "sync_reports"])

    def test_open_backs_up_project_json_before_rewriting_it(self):
        self.project_dir.mkdir(parents=True, exist_ok=True)
        project_file = self.project_dir / ProjectManager.PROJECT_FILE
        legacy_text = (
            '{"version": "1.0", "name": "Legacy", "media_file": "song.mp3",'
            ' "lyrics_text": "", "blocks": [], "global_styles": {},'
            ' "groups": {}, "settings": {}}'
        )
        project_file.write_text(legacy_text, encoding="utf-8")

        ok, err = ProjectManager().open_project(self.project_dir)

        self.assertTrue(ok, err)
        backup = self.project_dir / "project.json.bak"
        self.assertEqual(backup.read_text(encoding="utf-8"), legacy_text)
        self.assertNotEqual(project_file.read_text(encoding="utf-8"), legacy_text)

    def test_open_of_normalized_project_writes_no_backup(self):
        pm = ProjectManager()
        self.assertTrue(pm.create_new_project(self.project_dir))
        backup = self.project_dir / "project.json.bak"
        # The first open fills in default styles (a real rewrite → backup).
        ok, err = ProjectManager().open_project(self.project_dir)
        self.assertTrue(ok, err)
        backup.unlink(missing_ok=True)

        ok, err = ProjectManager().open_project(self.project_dir)

        self.assertTrue(ok, err)
        self.assertFalse(backup.exists())

    def test_project_from_newer_app_opens_with_notice_and_is_not_rewritten(self):
        self.project_dir.mkdir(parents=True, exist_ok=True)
        project_file = self.project_dir / ProjectManager.PROJECT_FILE
        newer_text = (
            '{"version": "9.0", "name": "Future", "lyrics_text": "", "blocks": [],'
            ' "global_styles": {}, "groups": {}, "settings": {}, "future_field": 1}'
        )
        project_file.write_text(newer_text, encoding="utf-8")

        pm = ProjectManager()
        ok, err = pm.open_project(self.project_dir)

        self.assertTrue(ok, err)
        self.assertEqual(pm.take_newer_version_notice(), "9.0")
        self.assertIsNone(pm.take_newer_version_notice())  # shown once
        self.assertEqual(project_file.read_text(encoding="utf-8"), newer_text)
        self.assertFalse((self.project_dir / "project.json.bak").exists())

    def test_current_project_gives_no_newer_notice(self):
        pm = ProjectManager()
        self.assertTrue(pm.create_new_project(self.project_dir))
        pm2 = ProjectManager()
        ok, err = pm2.open_project(self.project_dir)
        self.assertTrue(ok, err)
        self.assertIsNone(pm2.take_newer_version_notice())

    def test_create_new_project_ensures_sync_reports_dir(self):
        pm = ProjectManager()
        self.assertTrue(pm.create_new_project(self.project_dir))
        self.assertTrue((self.project_dir / "sync_reports").is_dir())

    def test_open_project_ensures_sync_reports_dir(self):
        pm = ProjectManager()
        self.assertTrue(pm.create_new_project(self.project_dir))
        reports = self.project_dir / "sync_reports"
        reports.rmdir()
        self.assertFalse(reports.exists())

        pm2 = ProjectManager()
        ok, err = pm2.open_project(self.project_dir)
        self.assertTrue(ok, err)
        self.assertTrue(reports.is_dir())


if __name__ == "__main__":
    unittest.main()
