"""Tests for shared style field builder."""

import unittest

from PyQt6.QtWidgets import QApplication, QFormLayout, QWidget

from src.ui.components.style_panel.style_fields import add_basic_style_fields
from src.utils.style_utils import POSITION_CUSTOM_KEY, POSITION_PRESET_KEYS


class TestStyleFields(unittest.TestCase):
    """Smoke tests for add_basic_style_fields."""

    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance()
        if cls.app is None:
            cls.app = QApplication([])

    def test_builds_expected_widgets(self):
        host = QWidget()
        form = QFormLayout(host)
        fields = add_basic_style_fields(form, lambda s: s)

        self.assertEqual(fields.font_size_spinbox.value(), 48)
        self.assertEqual(fields.stroke_width_spinbox.value(), 2)
        self.assertEqual(fields.position_combo.count(), 4)
        for i, key in enumerate((*POSITION_PRESET_KEYS, POSITION_CUSTOM_KEY)):
            self.assertEqual(fields.position_combo.itemData(i), key)
        self.assertFalse(fields.custom_position_widget.isVisible())
        self.assertGreaterEqual(form.rowCount(), 6)

    def test_tooltips_optional(self):
        host = QWidget()
        form = QFormLayout(host)
        fields = add_basic_style_fields(
            form, lambda s: s, include_tooltips=False
        )
        self.assertEqual(fields.color_button.toolTip(), "")
        self.assertEqual(fields.font_button.toolTip(), "")


if __name__ == "__main__":
    unittest.main()
