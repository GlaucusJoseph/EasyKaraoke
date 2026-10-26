"""Current-phrase highlight in the lyrics editor (PLAN_UI_REDISENO U5)."""

import unittest

from PyQt6.QtWidgets import QApplication

from src.ui.components.lyrics_editor.lyrics_editor import LyricsEditor


class TestLyricsHighlight(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def _editor(self, text: str) -> LyricsEditor:
        editor = LyricsEditor()
        editor.text_edit.setPlainText(text)
        return editor

    def test_highlights_every_line_of_the_paragraph(self):
        editor = self._editor("uno\n\ndos a\ndos b\n\n\ntres")
        editor.highlight_paragraph(1)
        lines = [s.cursor.block().text() for s in editor.text_edit.extraSelections()]
        self.assertEqual(lines, ["dos a", "dos b"])

    def test_out_of_range_or_none_clears(self):
        editor = self._editor("uno\n\ndos")
        editor.highlight_paragraph(0)
        editor.highlight_paragraph(None)
        self.assertEqual(editor.text_edit.extraSelections(), [])
        editor.highlight_paragraph(5)
        self.assertEqual(editor.text_edit.extraSelections(), [])

    def test_scrolls_to_the_phrase_unless_typing(self):
        editor = self._editor("\n\n".join(f"line {i}" for i in range(80)))
        editor.resize(300, 200)
        editor.show()
        editor.highlight_paragraph(60)
        self.assertGreater(editor.text_edit.verticalScrollBar().value(), 50)
        editor.text_edit.verticalScrollBar().setValue(0)
        editor._last_typed_at = __import__("time").monotonic()
        editor.highlight_paragraph(70)
        self.assertEqual(editor.text_edit.verticalScrollBar().value(), 0)
