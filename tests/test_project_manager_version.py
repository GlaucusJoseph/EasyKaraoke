"""Tests for semantic project version comparison and migration."""

import unittest
from unittest.mock import patch

from packaging.version import Version

from src.core.project_errors import ProjectErrorCode
from src.core.project_manager import ProjectManager, parse_project_version


class TestProjectVersionSemantics(unittest.TestCase):
    """Lexicographic string compare is wrong; packaging Version is correct."""

    def test_one_ten_greater_than_one_two(self):
        self.assertGreater(Version("1.10"), Version("1.2"))
        self.assertGreater(parse_project_version("1.10"), parse_project_version("1.2"))
        # Document the bug we fixed: string compare lies
        self.assertTrue("1.10" < "1.2")

    def test_version_needs_migration(self):
        self.assertTrue(ProjectManager.version_needs_migration("1.2", "1.10"))
        self.assertFalse(ProjectManager.version_needs_migration("1.10", "1.10"))
        self.assertFalse(ProjectManager.version_needs_migration("1.11", "1.10"))
        self.assertTrue(ProjectManager.version_needs_migration("0.9", "1.0"))


class TestMigrateProjectVersion(unittest.TestCase):
    def setUp(self):
        self.pm = ProjectManager()

    def test_migrate_when_semantically_older(self):
        """1.2 must migrate when CURRENT is 1.10 (string compare would skip)."""
        data = {
            "version": "1.2",
            "name": "Demo",
            "created": "2020-01-01T00:00:00",
            "blocks": [{"id": 1, "text": "Hi"}],
            "lyrics_text": "Hi",
        }
        with patch.object(ProjectManager, "CURRENT_VERSION", "1.10"):
            result = self.pm._migrate_project(data)

        self.assertEqual(result["version"], "1.10")
        self.assertEqual(result["name"], "Demo")
        self.assertEqual(result["lyrics_text"], "Hi")
        self.assertEqual(len(result["blocks"]), 1)
        self.assertEqual(result["blocks"][0]["id"], 1)
        self.assertEqual(result["blocks"][0]["text"], "Hi")
        # _ensure_style_fields infers style_mode when missing
        self.assertEqual(result["blocks"][0]["style_mode"], "global")

    def test_no_template_rebuild_when_version_current(self):
        """Same semantic version: do not rebuild from default template."""
        data = {
            "version": "1.10",
            "name": "Demo",
            "created": "2020-01-01T00:00:00",
            "modified": "2020-01-02T00:00:00",
            "blocks": [{"id": 1, "text": "Hi", "style_mode": "global"}],
            "lyrics_text": "Hi",
            "media_file": "song.mp3",
            "global_styles": {"font_size": 40},
            "groups": {},
            "settings": {"x": 1},
        }
        with patch.object(ProjectManager, "CURRENT_VERSION", "1.10"):
            result = self.pm._migrate_project(data)

        self.assertEqual(result["version"], "1.10")
        self.assertEqual(result["media_file"], "song.mp3")
        self.assertEqual(result["settings"], {"x": 1})
        self.assertEqual(result["global_styles"]["font_size"], 40)

    def test_validate_rejects_below_min_supported(self):
        err = self.pm._validate_project(
            {"version": "0.5", "name": "Old"}
        )
        self.assertIsNotNone(err)
        self.assertEqual(err.code, ProjectErrorCode.VERSION_TOO_OLD)
        self.assertEqual(err.params["version"], "0.5")

    def test_validate_accepts_current_min(self):
        err = self.pm._validate_project(
            {"version": ProjectManager.CURRENT_VERSION, "name": "Ok"}
        )
        self.assertIsNone(err)


class TestProjectManagerNoQt(unittest.TestCase):
    """Fase 8.1: ProjectManager must stay free of Qt."""

    def test_plain_python_class(self):
        self.assertEqual(ProjectManager.__bases__, (object,))

    def test_module_has_no_pyqt_import(self):
        import inspect

        import src.core.project_manager as pm_mod

        source = inspect.getsource(pm_mod)
        self.assertNotIn("PyQt", source)
        self.assertNotIn("QObject", source)


class TestPositionKeyMigration(unittest.TestCase):
    """Fase 8.3: legacy position labels → stable keys on load."""

    def setUp(self):
        self.pm = ProjectManager()

    def test_ghost_placeholder_groups_are_dropped(self):
        data = {
            "groups": {"(No groups)": {"styles": {}}, "(Sin grupos)": {}, "Coro": {}},
            "blocks": [],
        }
        result = self.pm._ensure_style_fields(data)
        self.assertEqual(list(result["groups"]), ["Coro"])
        self.assertEqual(result["layout"], {"upper_y": 45, "lower_y": 75})

    def test_ensure_style_fields_migrates_abajo(self):
        data = {
            "version": ProjectManager.CURRENT_VERSION,
            "name": "Legacy",
            "global_styles": {"position": "Abajo", "font_size": 40},
            "groups": {
                "coro": {"styles": {"position": "Arriba"}},
            },
            "blocks": [
                {
                    "id": 1,
                    "text": "Hi",
                    "style_mode": "individual",
                    "styles": {"position": "Centro"},
                },
                {
                    "id": 2,
                    "text": "Custom",
                    "style_mode": "individual",
                    "styles": {"position": {"x": 12, "y": 88}},
                },
            ],
        }
        result = self.pm._ensure_style_fields(data)

        self.assertEqual(result["global_styles"]["position"], "bottom")
        self.assertEqual(result["groups"]["coro"]["styles"]["position"], "top")
        self.assertEqual(result["blocks"][0]["styles"]["position"], "center")
        self.assertEqual(
            result["blocks"][1]["styles"]["position"], {"x": 12, "y": 88}
        )


if __name__ == "__main__":
    unittest.main()
