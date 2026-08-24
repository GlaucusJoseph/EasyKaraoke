"""Smoke tests for StylePanel mode UI builders."""

import unittest

from PyQt6.QtWidgets import QApplication

from src.ui.components.style_panel.mode_global import build_global_mode
from src.ui.components.style_panel.mode_group import build_group_mode
from src.ui.components.style_panel.mode_individual import build_individual_mode
from src.ui.components.style_panel.style_panel import StylePanel


class TestStylePanelModes(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance()
        if cls.app is None:
            cls.app = QApplication([])

    def test_build_global_mode(self):
        widgets = build_global_mode(lambda s: s)
        self.assertEqual(widgets.font_size_spinbox.value(), 48)
        self.assertIsNotNone(widgets.group)

    def test_build_group_mode(self):
        widgets = build_group_mode(lambda s: s)
        self.assertEqual(widgets.blocks_count_label.text(), "0 blocks")
        self.assertIsNotNone(widgets.styles_combo)

    def test_build_individual_mode(self):
        widgets = build_individual_mode(lambda s: s)
        self.assertFalse(widgets.fade_in_duration.isEnabled())
        self.assertFalse(widgets.create_group_button.isVisible())

    def test_style_panel_constructs(self):
        panel = StylePanel()
        self.assertEqual(panel._current_mode, "global")
        self.assertIsNotNone(panel.global_styles_group)
        self.assertIsNotNone(panel.group_styles_group)
        self.assertIsNotNone(panel.effects_group)


if __name__ == "__main__":
    unittest.main()
