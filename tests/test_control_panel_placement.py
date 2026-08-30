"""Tests for the phase 7.1 placement action visibility."""

from __future__ import annotations

import unittest
from unittest.mock import MagicMock

from PyQt6.QtWidgets import QApplication

from src.models import LyricBlock
from src.ui.components.control_panel.control_panel import ControlPanel


class TestControlPanelPlacement(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.app = QApplication.instance() or QApplication([])

    def test_place_button_only_shows_for_selected_unpositioned_block(self) -> None:
        project_manager = MagicMock()
        project_manager.is_project_open = True
        panel = ControlPanel(project_manager=project_manager)
        panel._has_audio = True
        panel._has_blocks = True

        panel.set_selected_block(LyricBlock(id=1, text="unpositioned"))
        self.assertFalse(panel.place_block_button.isHidden())

        panel.set_selected_block(
            LyricBlock(id=2, text="positioned", start_time=1.0, end_time=2.0)
        )
        self.assertTrue(panel.place_block_button.isHidden())


if __name__ == "__main__":
    unittest.main()
