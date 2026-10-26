"""Blocks mode of the lyrics tab: bulk group / slot assignment."""

import unittest
from unittest.mock import patch

from PyQt6.QtWidgets import QApplication, QMessageBox

from src.models import LyricsModel
from src.ui.components.lyrics_editor.blocks_view import (
    COL_GROUP,
    COL_SLOT,
    NEW_GROUP_KEY,
    BlocksView,
)
from src.ui.components.lyrics_editor.lyrics_editor import (
    MODE_BLOCKS,
    MODE_TEXT,
    LyricsEditor,
)
from src.ui.components.segmented import SegmentedControl


def _model() -> LyricsModel:
    model = LyricsModel()
    model.add_block("uno", 0.0, 4.0)
    model.add_block("dos\nsegunda línea", 3.0, 7.0)
    model.add_block("tres")
    model.ensure_group("Coro")
    return model


class TestBlocksView(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.model = _model()
        self.view = BlocksView()
        self.view.set_model(self.model)
        self.changes = []
        self.view.blocks_changed.connect(lambda: self.changes.append(True))

    def _select_rows(self, *rows):
        self.view.table.clearSelection()
        for row in rows:
            self.view.table.selectRow(row)

    def test_rows_and_group_combo(self):
        self.assertEqual(self.view.table.rowCount(), 3)
        self.assertEqual(self.view.table.item(1, 1).text(), "dos …")
        keys = [self.view.group_combo.itemData(i) for i in range(self.view.group_combo.count())]
        self.assertEqual(keys, ["", "Coro", NEW_GROUP_KEY])

    def test_assign_group_to_multiple_selection(self):
        self.view.table.setSelectionMode(self.view.table.SelectionMode.MultiSelection)
        self._select_rows(0, 2)
        self.assertEqual(self.view.selected_block_ids(), [1, 3])
        self.view.group_combo.setCurrentIndex(self.view.group_combo.findData("Coro"))
        self.view.assign_group_button.click()
        self.assertEqual([b.group for b in self.model.get_blocks()], ["Coro", None, "Coro"])
        self.assertEqual(self.view.table.item(0, COL_GROUP).text(), "Coro")
        self.assertEqual(self.changes, [True])

    def test_assign_slot_clears_legacy_position(self):
        block = self.model.get_block(2)
        block.styles = {"position": "center", "font_size": 60}
        self._select_rows(1)
        self.view.upper_button.click()
        self.assertEqual(block.slot, "upper")
        self.assertEqual(block.styles, {"font_size": 60})
        self.assertEqual(self.view.table.item(1, COL_SLOT).text(), "Upper")
        self._select_rows(1)
        self.view.default_slot_button.click()
        self.assertIsNone(block.slot)

    def test_single_selection_activates_block(self):
        activated = []
        self.view.block_activated.connect(activated.append)
        self._select_rows(2)
        self.assertEqual(activated, [3])

    def test_select_block_from_timeline_does_not_echo(self):
        activated = []
        self.view.block_activated.connect(activated.append)
        self.view.select_block(self.model.get_block(2))
        self.assertEqual(self.view.selected_block_ids(), [2])
        self.assertEqual(activated, [])

    def test_actions_disabled_without_selection(self):
        self.view.table.clearSelection()
        self.assertFalse(self.view.assign_group_button.isEnabled())
        self.assertTrue(self.view.auto_assign_button.isEnabled())

    def test_auto_assign_asks_before_overwriting(self):
        requested = []
        self.view.auto_assign_requested.connect(lambda: requested.append(True))
        self.view.auto_assign_button.click()
        self.assertEqual(requested, [True])
        self.model.get_block(1).slot = "lower"
        with patch.object(QMessageBox, "question", return_value=QMessageBox.StandardButton.No):
            self.view.auto_assign_button.click()
        self.assertEqual(requested, [True])


class TestLyricsEditorModes(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def test_switching_with_unsaved_text_can_be_cancelled(self):
        editor = LyricsEditor()
        editor.mode_switch.setEnabled(True)
        editor.text_edit.setPlainText("sin aplicar")
        with patch.object(
            QMessageBox, "question", return_value=QMessageBox.StandardButton.Cancel
        ):
            editor.mode_switch.button(MODE_BLOCKS).click()
        self.assertEqual(editor.mode_switch.current(), MODE_TEXT)
        self.assertEqual(editor.pages.currentIndex(), 0)

    def test_disabled_without_project(self):
        editor = LyricsEditor()
        self.assertFalse(editor.mode_switch.isEnabled())

    def test_discard_then_switch(self):
        editor = LyricsEditor()
        editor.mode_switch.setEnabled(True)
        editor.text_edit.setPlainText("sin aplicar")
        with patch.object(
            QMessageBox, "question", return_value=QMessageBox.StandardButton.Discard
        ):
            editor.mode_switch.button(MODE_BLOCKS).click()
        self.assertEqual(editor.pages.currentIndex(), 1)
        self.assertEqual(editor.get_text(), "")

    def test_blocks_parsed_feeds_blocks_view(self):
        editor = LyricsEditor()
        model = _model()
        editor.blocks_parsed.emit(model)
        self.assertEqual(editor.blocks_view.table.rowCount(), 3)


class TestSegmentedControl(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def test_emits_stable_keys_once(self):
        control = SegmentedControl([("a", "A"), ("b", "B")])
        seen = []
        control.current_changed.connect(seen.append)
        control.button("b").click()
        control.button("b").click()
        self.assertEqual(seen, ["b"])
        self.assertTrue(control.button("b").isChecked())
        control.set_label("a", "Otra")
        self.assertEqual(control.current(), "b")


if __name__ == "__main__":
    unittest.main()
