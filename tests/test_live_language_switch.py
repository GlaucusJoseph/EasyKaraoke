"""Dynamic texts follow a language change made while they are on screen."""

from __future__ import annotations

import unittest
from pathlib import Path

from PyQt6.QtCore import QEvent, QTranslator
from PyQt6.QtWidgets import QApplication

from src.ui.components.control_panel.control_panel import ControlPanel
from src.ui.main_window_layout import MainToolbar
from src.workers.file_loader import FileLoadError, FileLoadStatus

QM_ES = Path(__file__).resolve().parents[1] / "resources" / "translations" / "easykaraoke_es.qm"


class TestLiveLanguageSwitch(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.translator = QTranslator()
        self.assertTrue(self.translator.load(str(QM_ES)))

    def tearDown(self):
        self.app.removeTranslator(self.translator)

    def _switch_to_spanish(self, *widgets):
        self.app.installTranslator(self.translator)
        for widget in widgets:
            QApplication.sendEvent(widget, QEvent(QEvent.Type.LanguageChange))

    def test_loading_status_follows_language(self):
        panel = ControlPanel()
        panel._set_info_state("loading")
        panel._on_loading_progress(FileLoadStatus.ANALYZING_DURATION)
        self.assertIn("Loading file...", panel.info_label.text())

        self._switch_to_spanish(panel)
        self.assertEqual(
            panel.info_label.text(),
            "Cargando archivo...\nAnalizando duración del archivo...",
        )

    def test_file_info_and_error_follow_language(self):
        panel = ControlPanel()
        panel._main_file_meta = ("song.mp3", "03:10", "4.0 MB")
        panel._refresh_info_label()
        self.assertIn("Duration:", panel.info_label.text())
        self._switch_to_spanish(panel)
        self.assertIn("Duración:", panel.info_label.text())

        self.app.removeTranslator(self.translator)
        panel._file_error = ("C:/x.mp3", FileLoadError.NOT_FOUND, "")
        panel._set_info_state("error")
        self._switch_to_spanish(panel)
        self.assertIn("El archivo no se encontró", panel.info_label.text())
        self.assertIn("C:/x.mp3", panel.info_label.text())

    def test_toolbar_placeholder_title_follows_language(self):
        toolbar = MainToolbar()
        toolbar.set_project(None)
        self.assertEqual(toolbar.project_title.text(), "No project")
        self._switch_to_spanish(toolbar)
        self.assertNotEqual(toolbar.project_title.text(), "No project")


if __name__ == "__main__":
    unittest.main()
