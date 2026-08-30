"""Tests for undo and redo actions in the Edit menu (plan 5.2)."""

from __future__ import annotations

import unittest
from unittest.mock import MagicMock

from PyQt6.QtGui import QUndoStack
from PyQt6.QtWidgets import QApplication

from src.ui.components.menu_bar.menu_bar import MenuBar


class TestMenuBarUndo(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.app = QApplication.instance() or QApplication([])

    def test_edit_menu_contains_undo_and_redo_actions(self) -> None:
        menu_bar = MenuBar(
            project_manager=MagicMock(),
            undo_stack=QUndoStack(),
        )

        edit_menu = next(action.menu() for action in menu_bar.actions() if action.text() == "Edit")
        action_texts = [action.text() for action in edit_menu.actions()]

        self.assertIn("Deshacer", action_texts)
        self.assertIn("Rehacer", action_texts)
        self.assertEqual(menu_bar.undo_action.shortcut().toString(), "Ctrl+Z")
        self.assertEqual(menu_bar.redo_action.shortcut().toString(), "Ctrl+Y")


if __name__ == "__main__":
    unittest.main()
