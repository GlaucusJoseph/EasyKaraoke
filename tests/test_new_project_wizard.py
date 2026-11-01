"""Tests for the New Project wizard (name -> media files -> lyrics)."""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from PyQt6.QtCore import QTranslator
from PyQt6.QtWidgets import QApplication, QDialog

from src.core.project_manager import ProjectManager
from src.ui.components.menu_bar.menu_bar import MenuBar
from src.ui.dialogs.new_project_wizard import NewProjectWizard

ROOT = Path(__file__).resolve().parents[1]


class TestNewProjectWizard(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.location = Path(tempfile.mkdtemp())
        patcher = patch("src.utils.config.get_config_dir", return_value=self.location)
        patcher.start()
        self.addCleanup(patcher.stop)
        self.wizard = NewProjectWizard(location=self.location)

    def test_name_step_requires_a_valid_unused_name(self):
        page = self.wizard.name_page
        self.assertFalse(page.isComplete())
        page.name_edit.setText("Bad:Name")
        self.assertFalse(page.isComplete())
        page.name_edit.setText("  My Song  ")
        self.assertTrue(page.isComplete())
        self.assertEqual(self.wizard.project_dir(), self.location / "My Song")

        (self.location / "My Song").mkdir()
        (self.location / "My Song" / "project.json").write_text("{}", encoding="utf-8")
        page.name_edit.setText("My Song")
        self.assertFalse(page.isComplete())

    def test_files_step_requires_main_file(self):
        page = self.wizard.files_page
        page.vocals_row._set("/media/vocals.wav")
        self.assertFalse(page.isComplete())
        page.main_row._set("/media/song.mp4")
        self.assertTrue(page.isComplete())
        self.assertEqual(self.wizard.stem_set().mix, "/media/song.mp4")
        self.assertEqual(self.wizard.stem_set().vocals, "/media/vocals.wav")
        self.assertIsNone(self.wizard.stem_set().music)

    def test_menu_creates_project_from_wizard(self):
        self.wizard.name_page.name_edit.setText("Song")
        self.wizard.files_page.main_row._set("/media/song.mp4")
        self.wizard.lyrics_page.text_edit.setPlainText("Line one\n\nLine two\n")

        pm = ProjectManager()
        menu_bar = MenuBar(project_manager=pm)
        with patch(
            "src.ui.components.menu_bar.menu_bar.NewProjectWizard",
            return_value=self.wizard,
        ), patch.object(self.wizard, "exec", return_value=QDialog.DialogCode.Accepted):
            menu_bar._new_project()

        data = json.loads((self.location / "Song" / "project.json").read_text(encoding="utf-8"))
        self.assertEqual(data["media_file"], "/media/song.mp4")
        self.assertEqual(data["stems"]["mix"], "/media/song.mp4")
        self.assertEqual(data["lyrics_text"], "Line one\n\nLine two")
        self.assertTrue(pm.is_project_open)

    def test_spanish_catalog_translates_wizard(self):
        translator = QTranslator()
        self.assertTrue(
            translator.load(str(ROOT / "resources" / "translations" / "easykaraoke_es.qm"))
        )
        self.app.installTranslator(translator)
        try:
            wizard = NewProjectWizard(location=self.location)
            self.assertEqual(wizard.windowTitle(), "Nuevo proyecto")
            self.assertEqual(wizard.files_page.title(), "Archivos multimedia")
            self.assertEqual(wizard.files_page.main_row.label.text(), "No cargado")
        finally:
            self.app.removeTranslator(translator)


if __name__ == "__main__":
    unittest.main()
