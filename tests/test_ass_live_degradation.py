"""Tests for live ASS degradation / fallback (plan 2.3)."""

from __future__ import annotations

import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

from src.services.ass_live_renderer import (
    AssLiveRendererHandle,
    FakeAssLiveRenderer,
    create_ass_live_renderer,
)
from src.ui.ass_live_messages import (
    ass_live_unavailable_body,
    ass_live_unavailable_title,
)
from src.ui.components.video_preview.ass_live_controller import AssLiveLayerController


class TestAssLiveDegradation(unittest.TestCase):
    def test_t2_3_a_force_fake_is_degraded_not_active(self) -> None:
        ctrl = AssLiveLayerController(force_fake=True)
        self.assertEqual(ctrl.backend, "fake")
        self.assertTrue(ctrl.degraded)
        self.assertFalse(ctrl.active)
        with patch.object(Path, "is_file", return_value=True):
            self.assertFalse(ctrl.bind_ass(Path("subs.ass")))
        self.assertFalse(ctrl.active)
        self.assertTrue(ctrl.degraded)

    def test_t2_3_a_factory_env_fake_no_raise(self) -> None:
        with patch.dict("os.environ", {"EASYKARAOKE_ASS_LIVE": "fake"}):
            handle = create_ass_live_renderer()
        self.assertEqual(handle.backend, "fake")
        self.assertIsInstance(handle.renderer, FakeAssLiveRenderer)

    def test_t2_3_a_controller_with_injected_fake_handle(self) -> None:
        fake = AssLiveRendererHandle(FakeAssLiveRenderer(), "fake")
        with patch(
            "src.ui.components.video_preview.ass_live_controller.create_ass_live_renderer",
            return_value=fake,
        ):
            ctrl = AssLiveLayerController()
        self.assertTrue(ctrl.degraded)
        self.assertFalse(ctrl.active)

    def test_messages_non_empty(self) -> None:
        def identity(s: str) -> str:
            return s

        self.assertTrue(ass_live_unavailable_title(identity))
        self.assertIn("Generate Preview", ass_live_unavailable_body(identity))


class TestMainWindowDegradeNotify(unittest.TestCase):
    def test_notify_once_no_crash(self) -> None:
        from src.ui.main_window import MainWindow

        win = MainWindow.__new__(MainWindow)
        win._ass_live_degrade_notified = False
        win.preview = MagicMock()
        win.preview.ass_live_active.return_value = False
        win.preview.ass_live_degraded.return_value = True
        win.tr = lambda s: s

        with patch("src.ui.main_window.QMessageBox.information") as mock_info:
            MainWindow._maybe_notify_ass_live_degraded(win)
            MainWindow._maybe_notify_ass_live_degraded(win)

        mock_info.assert_called_once()
        self.assertTrue(win._ass_live_degrade_notified)


if __name__ == "__main__":
    unittest.main()
