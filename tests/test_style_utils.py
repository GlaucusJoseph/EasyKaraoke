"""Unit tests for style_utils (deep_merge, defaults, position helpers)."""

import unittest

from src.utils.style_utils import (
    DEFAULT_GLOBAL_STYLES,
    canonicalize_position,
    deep_merge,
    normalize_position,
    percentage_to_position_preset_key,
    percentage_to_stable_position_key,
    position_preset_to_percentage,
    position_to_ass_alignment,
    position_to_pixel_coords,
)
from src.utils.fonts import CURATED_FONTS, font_files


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

    def test_default_position_is_stable_key(self):
        self.assertEqual(DEFAULT_GLOBAL_STYLES["position"], "bottom")

    def test_default_font_is_bundled(self):
        family = DEFAULT_GLOBAL_STYLES["font_family"]
        self.assertIn(family, CURATED_FONTS)
        self.assertTrue(
            any(p.name == "Montserrat-ExtraBold.ttf" for p in font_files())
        )


class TestCanonicalizePosition(unittest.TestCase):
    """Fase 8.3: persist stable English keys (or custom {x,y})."""

    def test_legacy_spanish_to_stable(self):
        self.assertEqual(canonicalize_position("Abajo"), "bottom")
        self.assertEqual(canonicalize_position("Arriba"), "top")
        self.assertEqual(canonicalize_position("Centro"), "center")

    def test_english_aliases(self):
        self.assertEqual(canonicalize_position("Bottom"), "bottom")
        self.assertEqual(canonicalize_position("bottom"), "bottom")

    def test_preset_dict_collapses_to_key(self):
        self.assertEqual(canonicalize_position({"x": 50, "y": 85}), "bottom")
        self.assertEqual(canonicalize_position({"x": 50, "y": 15}), "top")
        self.assertEqual(canonicalize_position({"x": 50, "y": 50}), "center")

    def test_custom_dict_kept(self):
        self.assertEqual(
            canonicalize_position({"x": 10, "y": 90}), {"x": 10, "y": 90}
        )

    def test_legacy_int_bottom(self):
        self.assertEqual(canonicalize_position(85), "bottom")

    def test_stable_percentage_helper(self):
        self.assertEqual(percentage_to_stable_position_key(50, 85), "bottom")
        self.assertIsNone(percentage_to_stable_position_key(10, 50))


class TestNormalizePosition(unittest.TestCase):
    def test_dict_clamped(self):
        self.assertEqual(
            normalize_position({"x": -10, "y": 150}), {"x": 0, "y": 100}
        )

    def test_legacy_int(self):
        self.assertEqual(normalize_position(85), {"x": 50, "y": 85})

    def test_presets_es_en(self):
        self.assertEqual(normalize_position("Abajo"), {"x": 50, "y": 85})
        self.assertEqual(normalize_position("Bottom"), {"x": 50, "y": 85})
        self.assertEqual(normalize_position("Arriba"), {"x": 50, "y": 15})
        self.assertEqual(normalize_position("Top"), {"x": 50, "y": 15})
        self.assertEqual(normalize_position("Centro"), {"x": 50, "y": 50})

    def test_none_is_center(self):
        self.assertEqual(normalize_position(None), {"x": 50, "y": 50})

    def test_preset_helper(self):
        self.assertEqual(
            position_preset_to_percentage("abajo"), {"x": 50, "y": 85}
        )

    def test_percentage_to_key(self):
        self.assertEqual(percentage_to_position_preset_key(50, 15), "Top")
        self.assertEqual(percentage_to_position_preset_key(50, 85), "Bottom")
        self.assertEqual(percentage_to_position_preset_key(50, 50), "Center")
        self.assertEqual(percentage_to_position_preset_key(10, 50), "Custom")

    def test_pixel_coords(self):
        self.assertEqual(position_to_pixel_coords("Centro"), (960, 540))
        self.assertEqual(position_to_pixel_coords({"x": 0, "y": 0}), (0, 0))

    def test_ass_alignment(self):
        self.assertEqual(position_to_ass_alignment("Arriba"), 8)
        self.assertEqual(position_to_ass_alignment("Abajo"), 2)
        self.assertEqual(position_to_ass_alignment("Centro"), 5)
        self.assertEqual(position_to_ass_alignment({"x": 10, "y": 90}), 5)


if __name__ == "__main__":
    unittest.main()
