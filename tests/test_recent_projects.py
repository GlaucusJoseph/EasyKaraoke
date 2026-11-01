"""Tests for the File > Recent Projects list (config + menu)."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

from PyQt6.QtWidgets import QApplication

from src.ui.components.menu_bar.menu_bar import MenuBar
from src.utils import config


class _TempConfigTestCase(unittest.TestCase):
    def setUp(self):
        self.temp_dir = Path(tempfile.mkdtemp())
        patcher = patch("src.utils.config.get_config_dir", return_value=self.temp_dir)
        patcher.start()
        self.addCleanup(patcher.stop)


class TestRecentProjectsConfig(_TempConfigTestCase):
    def test_empty_by_default(self):
        self.assertEqual(config.get_recent_projects(), [])

    def test_newest_first_without_duplicates(self):
        config.save_last_project("/songs/a")
        config.save_last_project("/songs/b")
        config.save_last_project("/songs/a")
        self.assertEqual(config.get_recent_projects(), ["/songs/a", "/songs/b"])
        self.assertEqual(config.get_last_project(), "/songs/a")

    def test_capped_at_max(self):
        for i in range(config.MAX_RECENT_PROJECTS + 3):
            config.save_last_project(f"/songs/{i}")
        recent = config.get_recent_projects()
        self.assertEqual(len(recent), config.MAX_RECENT_PROJECTS)
        self.assertEqual(recent[0], f"/songs/{config.MAX_RECENT_PROJECTS + 2}")

    def test_legacy_config_seeds_from_last_project(self):
        config.save_config({"last_project": "/songs/old"})
        self.assertEqual(config.get_recent_projects(), ["/songs/old"])

    def test_remove_and_clear(self):
        config.save_last_project("/songs/a")
        config.save_last_project("/songs/b")
        config.remove_recent_project("/songs/a")
        self.assertEqual(config.get_recent_projects(), ["/songs/b"])
        config.clear_recent_projects()
        self.assertEqual(config.get_recent_projects(), [])
        self.assertEqual(config.get_last_project(), "/songs/b")


class TestRecentProjectsMenu(_TempConfigTestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def _menu_bar(self):
        pm = MagicMock()
        pm.has_unsaved_changes.return_value = False
        pm.open_project.return_value = (True, None)
        return MenuBar(project_manager=pm), pm

    def test_empty_list_shows_disabled_placeholder(self):
        menu_bar, _ = self._menu_bar()
        menu_bar._populate_recent_menu()
        actions = menu_bar.recent_menu.actions()
        self.assertEqual(len(actions), 1)
        self.assertFalse(actions[0].isEnabled())

    def test_entry_opens_project(self):
        project_dir = self.temp_dir / "MySong"
        project_dir.mkdir()
        (project_dir / "project.json").write_text("{}", encoding="utf-8")
        config.save_last_project(str(project_dir))

        menu_bar, pm = self._menu_bar()
        menu_bar._populate_recent_menu()
        entry = menu_bar.recent_menu.actions()[0]
        self.assertEqual(entry.text(), "&1  MySong")
        self.assertEqual(entry.toolTip(), str(project_dir))

        entry.trigger()
        pm.open_project.assert_called_once_with(project_dir)


if __name__ == "__main__":
    unittest.main()
