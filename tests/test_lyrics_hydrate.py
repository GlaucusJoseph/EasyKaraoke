"""Tests for lyrics model hydration from project data."""

import unittest

from src.core.lyrics_hydrate import (
    apply_project_styles_to_lyrics_model,
    lyrics_model_from_project_data,
)
from src.models import LyricsModel
from src.utils.style_utils import DEFAULT_GLOBAL_STYLES


class TestLyricsHydrate(unittest.TestCase):
    def test_lyrics_model_from_project_data_loads_blocks_and_styles(self):
        project = {
            "blocks": [
                {
                    "id": 1,
                    "text": "Hello",
                    "start_time": 0.0,
                    "end_time": 1.0,
                    "style_mode": "global",
                }
            ],
            "global_styles": {"font_size": 60},
            "groups": {"Verse": {"styles": {"text_color": "#FF0000"}, "color": "#00FF00"}},
            "global_color": "#123456",
        }
        model = lyrics_model_from_project_data(project)
        self.assertEqual(model.count(), 1)
        self.assertEqual(model.get_block(1).text, "Hello")
        self.assertEqual(model.global_styles["font_size"], 60)
        # Defaults preserved for keys not overridden
        self.assertEqual(
            model.global_styles["font_family"], DEFAULT_GLOBAL_STYLES["font_family"]
        )
        self.assertEqual(model.get_group_color("Verse"), "#00FF00")
        self.assertEqual(model.get_global_color(), "#123456")

    def test_apply_styles_on_existing_model(self):
        model = LyricsModel()
        model.add_block("Hi", 0.0, 1.0)
        apply_project_styles_to_lyrics_model(
            model, {"global_styles": {"stroke_width": 5}}
        )
        self.assertEqual(model.global_styles["stroke_width"], 5)
        self.assertEqual(model.count(), 1)

    def test_empty_project_uses_defaults(self):
        model = lyrics_model_from_project_data({})
        self.assertEqual(model.count(), 0)
        self.assertEqual(model.global_styles["font_size"], DEFAULT_GLOBAL_STYLES["font_size"])


if __name__ == "__main__":
    unittest.main()
