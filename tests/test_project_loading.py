"""The project-loading dialog blocks the window until the media is in."""

from __future__ import annotations

import unittest
from unittest.mock import MagicMock

from PyQt6.QtCore import QObject, pyqtSignal
from PyQt6.QtGui import QCloseEvent
from PyQt6.QtWidgets import QApplication

from src.ui.dialogs.project_loading_dialog import STEP_WAVEFORM, ProjectLoadingDialog
from src.ui.main_window import MainWindow
from src.workers.file_loader import FileLoadStatus


class _FakeLoader(QObject):
    """Control panel / timeline stand-in: loading flags + finished signal."""

    finished_signal = pyqtSignal()

    def __init__(self, media=False, waveform=False, status=None):
        super().__init__()
        self.media = media
        self.waveform = waveform
        self.status = status

    def is_loading_media(self):
        return self.media

    def media_load_status(self):
        return self.status

    def is_waveform_loading(self):
        return self.waveform


class TestProjectLoadingDialog(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def test_cannot_be_closed_until_finished(self):
        dialog = ProjectLoadingDialog()
        dialog.show()
        dialog.reject()  # Esc
        self.assertTrue(dialog.isVisible())
        event = QCloseEvent()
        dialog.closeEvent(event)
        self.assertFalse(event.isAccepted())
        dialog.finish()
        self.assertFalse(dialog.isVisible())

    def test_escape_button_appears_only_after_timeout(self):
        dialog = ProjectLoadingDialog()
        self.assertTrue(dialog.continue_button.isHidden())
        dialog._offer_escape()
        self.assertFalse(dialog.continue_button.isHidden())


class TestMainWindowProjectLoading(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def _window(self, panel, timeline):
        window = MainWindow.__new__(MainWindow)
        QObject.__init__(window)  # signals need a live QObject
        window._project_loading_dialog = None
        window._pending_sync_tip_model = None
        window.control_panel = panel
        window.timeline_widget = timeline
        window.ready = []
        window.project_ready.connect(lambda: window.ready.append(True))
        return window

    def test_nothing_to_load_is_ready_at_once(self):
        window = self._window(_FakeLoader(), _FakeLoader())
        MainWindow._start_project_loading(window)
        self.assertIsNone(window._project_loading_dialog)
        self.assertEqual(window.ready, [True])

    def test_dialog_follows_steps_and_closes_when_all_loaded(self):
        panel = _FakeLoader(media=True, status=FileLoadStatus.ANALYZING_DURATION)
        timeline = _FakeLoader()
        window = self._window(panel, timeline)
        MainWindow._start_project_loading(window)
        dialog = window._project_loading_dialog
        self.assertIsNotNone(dialog)
        self.assertEqual(dialog.step(), FileLoadStatus.ANALYZING_DURATION)

        # Media probed -> waveform starts in the background.
        panel.media, timeline.waveform = False, True
        MainWindow._update_project_loading(window)
        self.assertEqual(dialog.step(), STEP_WAVEFORM)
        self.assertEqual(window.ready, [])

        timeline.waveform = False
        MainWindow._update_project_loading(window)
        self.assertIsNone(window._project_loading_dialog)
        self.assertEqual(window.ready, [True])

    def test_sync_tip_waits_for_the_project(self):
        window = self._window(_FakeLoader(media=True), _FakeLoader())
        MainWindow._start_project_loading(window)
        model = MagicMock()
        model.count.return_value = 3
        MainWindow._show_sync_flow_tip_once(window, model)
        self.assertIs(window._pending_sync_tip_model, model)


class TestControlPanelLoadingFlag(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def test_superseded_loader_does_not_end_the_current_load(self):
        from src.ui.components.control_panel.control_panel import ControlPanel

        panel = ControlPanel()
        current, old = object(), object()
        panel._file_loader_thread = current
        panel._media_loading = True
        finished = []
        panel.media_loading_finished.connect(lambda: finished.append(True))

        panel._on_loader_finished(old)
        self.assertTrue(panel.is_loading_media())
        self.assertEqual(finished, [])

        panel._on_loader_finished(current)
        self.assertFalse(panel.is_loading_media())
        self.assertEqual(finished, [True])


if __name__ == "__main__":
    unittest.main()
