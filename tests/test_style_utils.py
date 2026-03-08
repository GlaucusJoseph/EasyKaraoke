"""Unit tests for style_utils (deep_merge and defaults)."""

import unittest

from src.utils.style_utils import (
    DEFAULT_GLOBAL_STYLES,
    deep_merge,
)


class TestDeepMerge(unittest.TestCase):
    """Tests for deep_merge."""

    def test_empty_input_returns_empty(self):
        result = deep_merge()
        self.assertEqual(result, {})

    def test_single_dict(self):
        a = {"a": 1, "b": 2}
        result = deep_merge(a)
        self.assertEqual(result, {"a": 1, "b": 2})

    def test_none_ignored(self):
        result = deep_merge(None, {"x": 1}, None)
        self.assertEqual(result, {"x": 1})

    def test_two_dicts_later_overrides(self):
        a = {"font_size": 48, "color": "#FFF"}
        b = {"font_size": 24}
        result = deep_merge(a, b)
        self.assertEqual(result["font_size"], 24)
        self.assertEqual(result["color"], "#FFF")

    def test_nested_merge(self):
        a = {"styles": {"font_size": 48, "color": "#FFF"}}
        b = {"styles": {"font_size": 24}}
        result = deep_merge(a, b)
        self.assertEqual(result["styles"]["font_size"], 24)
        self.assertEqual(result["styles"]["color"], "#FFF")

    def test_nested_non_dict_overwrites(self):
        a = {"styles": {"font_size": 48}}
        b = {"styles": "not a dict"}
        result = deep_merge(a, b)
        self.assertEqual(result["styles"], "not a dict")

    def test_three_dicts_merge_order(self):
        a = {"a": 1}
        b = {"b": 2, "a": 10}
        c = {"c": 3, "a": 100}
        result = deep_merge(a, b, c)
        self.assertEqual(result["a"], 100)
        self.assertEqual(result["b"], 2)
        self.assertEqual(result["c"], 3)

    def test_result_is_copy_original_unchanged(self):
        a = {"x": 1}
        b = {"y": 2}
        result = deep_merge(a, b)
        result["x"] = 999
        self.assertEqual(a["x"], 1)


class TestDefaultGlobalStyles(unittest.TestCase):
    """Test DEFAULT_GLOBAL_STYLES has expected keys."""

    def test_has_required_keys(self):
        self.assertIn("text_color", DEFAULT_GLOBAL_STYLES)
        self.assertIn("font_family", DEFAULT_GLOBAL_STYLES)
        self.assertIn("font_size", DEFAULT_GLOBAL_STYLES)
        self.assertIn("stroke_color", DEFAULT_GLOBAL_STYLES)
        self.assertIn("stroke_width", DEFAULT_GLOBAL_STYLES)
        self.assertIn("karaoke_secondary_color", DEFAULT_GLOBAL_STYLES)
        self.assertIn("effects", DEFAULT_GLOBAL_STYLES)

    def test_effects_is_dict(self):
        self.assertIsInstance(DEFAULT_GLOBAL_STYLES["effects"], dict)


if __name__ == "__main__":
    unittest.main()
