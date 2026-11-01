"""StylePanel: Project / Groups / Phrase sections over the inheritance model."""

import unittest
from unittest.mock import patch

from PyQt6.QtWidgets import QApplication, QInputDialog, QMessageBox

from src.models import LyricsModel
from src.ui.components.style_panel.section_block import normalize_slide_direction
from src.ui.components.style_panel.style_panel import (
    SECTION_BLOCK,
    SECTION_GROUPS,
    StylePanel,
)


def _model() -> LyricsModel:
    model = LyricsModel()
    model.add_block("uno", 0.0, 1.0, group="Coro")
    model.add_block("dos", 1.0, 2.0)
    model.set_group_styles("Coro", {"text_color": "#FF0000"})
    return model


class TestStylePanel(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.model = _model()
        self.panel = StylePanel()
        self.panel.set_project_state(True)
        self.panel.set_blocks_model(self.model)
        self.saved = []
        self.panel.style_changed.connect(self.saved.append)

    def _flush(self):
        self.panel._save_timer.stop()
        self.panel._save_timer.timeout.emit()

    def test_project_edit_writes_global_styles_debounced(self):
        form = self.panel.project_section.form
        form.rows["stroke_width"].editor.setValue(7)
        form.rows["font_size"].editor.setValue(80)
        self.assertEqual(self.model.global_styles["stroke_width"], 7)
        self.assertEqual(self.model.global_styles["font_size"], 80)
        self.assertEqual(self.saved, [])
        self.assertTrue(self.panel._save_timer.isActive())
        self._flush()
        self.assertEqual(self.saved, [-1])

    def test_slot_heights_edit_layout(self):
        self.panel.project_section.upper_spin.setValue(30)
        self.assertEqual(self.model.layout["upper_y"], 30)

    def test_group_colors_inherit_and_reset(self):
        self.panel.section_switch.button(SECTION_GROUPS).click()
        section = self.panel.groups_section
        self.assertEqual(section.current_group(), "Coro")
        row = section.form.rows["text_color"]
        self.assertTrue(row.reset.isVisibleTo(section))
        self.assertEqual(section.form.rows["stroke_color"].origin.text(), "Global")
        row.reset.click()
        self.assertEqual(self.model.get_group_styles("Coro"), {})
        section.form.field_changed.emit("stroke_color", "#00FF00")
        self.assertEqual(self.model.get_group_styles("Coro"), {"stroke_color": "#00FF00"})

    def test_group_rename_and_delete(self):
        section = self.panel.groups_section
        with patch.object(QInputDialog, "getText", return_value=("Solista", True)):
            section.rename_button.click()
        self.assertEqual(self.model.get_block(1).group, "Solista")
        self.assertEqual(section.current_group(), "Solista")
        with patch.object(QMessageBox, "question", return_value=QMessageBox.StandardButton.Yes):
            section.delete_button.click()
        self.assertIsNone(self.model.get_block(1).group)
        self.assertEqual(self.model.get_groups(), [])

    def test_block_overrides_show_origin_and_reset(self):
        block = self.model.get_block(1)
        self.panel.section_switch.button(SECTION_BLOCK).click()
        self.panel.set_selected_block(block)
        form = self.panel.block_section.form
        self.assertEqual(form.rows["text_color"].origin.text(), "Group")
        self.assertEqual(form.rows["font_size"].origin.text(), "Global")
        form.rows["font_size"].editor.setValue(90)
        self.assertEqual(block.styles, {"font_size": 90})
        form.field_reset.emit("font_size")
        self.assertEqual(block.styles, {})

    def test_block_effects_use_stable_direction(self):
        block = self.model.get_block(2)
        self.panel.set_selected_block(block)
        slide = self.panel.block_section.slide
        slide.direction.setCurrentIndex(slide.direction.findData("top"))
        slide.enabled.setChecked(True)
        self.assertEqual(block.styles["effects"]["slide"]["direction"], "top")
        self.assertTrue(block.styles["effects"]["slide"]["enabled"])

    def test_japanese_switch_only_for_bilingual_lyrics(self):
        form = self.panel.project_section.form
        self.assertFalse(form.script_switch.isVisibleTo(self.panel))
        self.model.add_block("seijaku", 3.0, 4.0, alt_text="静寂")
        self.panel.set_blocks_model(self.model)
        self.assertTrue(form.script_switch.isVisibleTo(self.panel))

    def test_japanese_styles_edit_reset_and_sync(self):
        self.model.add_block("seijaku", 3.0, 4.0, alt_text="静寂")
        self.panel.set_blocks_model(self.model)
        project = self.panel.project_section.form
        # Unset Japanese values follow the romaji ones.
        self.assertIn("romaji", project.rows["ja_text_color"].origin.text().lower())
        project.script_switch.button("japanese").click()
        self.assertEqual(self.panel.groups_section.form.current_script(), "japanese")
        self.assertEqual(self.panel.swatch._text, "カラオケ")
        project.rows["ja_stroke_width"].editor.setValue(9)
        self.assertEqual(self.model.global_styles["ja_stroke_width"], 9)
        self.assertTrue(project.rows["ja_stroke_width"].reset.isVisibleTo(self.panel))
        project.rows["ja_stroke_width"].reset.click()
        self.assertNotIn("ja_stroke_width", self.model.global_styles)
        # Romaji rows of the project form still have no reset (nothing to inherit).
        self.assertFalse(project.rows["stroke_width"].reset.isVisibleTo(self.panel))

    def test_japanese_size_follows_romaji_until_set(self):
        self.model.add_block("seijaku", 3.0, 4.0, alt_text="静寂")
        self.panel.set_blocks_model(self.model)
        project = self.panel.project_section.form
        size = project.rows["ja_font_size"]
        self.assertEqual(size.editor.value(), self.model.global_styles["font_size"])
        self.assertIn("romaji", size.origin.text().lower())
        size.editor.setValue(110)
        self.assertEqual(self.model.global_styles["ja_font_size"], 110)
        self.assertNotIn("romaji", size.origin.text().lower())
        size.reset.click()
        self.assertNotIn("ja_font_size", self.model.global_styles)

    def test_no_project_disables_sections(self):
        self.panel.set_project_state(False)
        self.assertFalse(self.panel.section_switch.isEnabled())
        self.assertFalse(self.panel.project_section.isEnabled())


class TestHelpers(unittest.TestCase):
    def test_normalize_slide_direction(self):
        self.assertEqual(normalize_slide_direction("Izquierda"), "left")
        self.assertEqual(normalize_slide_direction("Bottom"), "bottom")
        self.assertEqual(normalize_slide_direction(None), "left")

    def test_model_rename_rejects_existing(self):
        model = _model()
        model.ensure_group("Otro")
        self.assertFalse(model.rename_group("Coro", "Otro"))
        self.assertTrue(model.rename_group("Coro", "Nuevo"))
        self.assertEqual(model.get_group_styles("Nuevo"), {"text_color": "#FF0000"})


if __name__ == "__main__":
    unittest.main()
