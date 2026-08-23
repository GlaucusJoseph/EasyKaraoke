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


if __name__ == "__main__":
    unittest.main()
