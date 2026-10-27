"""Golden / snippet tests for SubtitleGenerator ASS output."""

import tempfile
import unittest
from pathlib import Path

from src.core.subtitle_generator import SubtitleGenerator
from src.models import LyricsModel, WordTiming


class TestSubtitleGeneratorGoldenAss(unittest.TestCase):
    """Fase 9.3: assert stable ASS snippets (not full-file byte equality)."""

    def setUp(self):
        self._tmpdir = tempfile.TemporaryDirectory()
        self.project_dir = Path(self._tmpdir.name)

    def tearDown(self):
        self._tmpdir.cleanup()

    def _generate(self, model: LyricsModel, **kwargs) -> str:
        gen = SubtitleGenerator(model, self.project_dir, **kwargs)
        self.assertTrue(gen.generate_ass_file(force=True))
        path = gen.get_ass_file_path()
        self.assertTrue(path.is_file())
        return path.read_text(encoding="utf-8")

    def test_script_info_and_default_style(self):
        model = LyricsModel()
        model.add_block("Solo", 0.0, 1.0)
        ass = self._generate(model)

        self.assertIn("[Script Info]", ass)
        self.assertIn("PlayResX: 1920", ass)
        self.assertIn("PlayResY: 1080", ass)
        self.assertIn("[V4+ Styles]", ass)
        # Bundled Montserrat 72, outline 5 / shadow 2, bottom → alignment 2
        self.assertIn("Style: Default,Montserrat ExtraBold,72,", ass)
        self.assertRegex(
            ass, r"Style: Default,Montserrat ExtraBold,72,.*,1,5,2,2,10,10,10,1"
        )

    def test_individual_overrides_emit_font_secondary_and_shadow(self):
        model = LyricsModel()
        block = model.add_block("Hola", 0.0, 1.0, style_mode="individual")
        block.styles = {
            "font_family": "Other Font",
            "karaoke_secondary_color": "#FF0000",
            "shadow": 0,
        }
        ass = self._generate(model)
        dialogue = ass.split("Dialogue:")[-1]
        self.assertIn(r"\fnOther Font", dialogue)
        self.assertIn(r"\2c&H0000FF&", dialogue)
        self.assertIn(r"\shad0", dialogue)

    def test_group_style_name_escapes_commas(self):
        model = LyricsModel()
        model.add_block("Hola", 0.0, 1.0, group="A,B", style_mode="group")
        ass = self._generate(model)
        self.assertIn("Style: Group_A;B,", ass)
        self.assertIn(",Group_A;B,", ass)

    def test_dialogue_with_karaoke_kf_tags(self):
        model = LyricsModel()
        block = model.add_block("Hola mundo", 1.0, 3.0)
        block.word_timings = [
            WordTiming("Hola", 1.0, 1.5),
            WordTiming("mundo", 1.5, 2.5),
        ]

        ass = self._generate(model)

        self.assertIn("[Events]", ass)
        self.assertIn("Dialogue: 0,0:00:01.00,0:00:03.00,Default,", ass)
        self.assertIn(r"{\kf50}Hola", ass)
        self.assertIn(r"{\kf100}mundo", ass)
        # Unassigned blocks sit at the default (lower, 75%) slot
        self.assertIn(r"{\q2\an5\pos(960,810)}", ass)

    def test_fill_lead_paints_words_earlier_without_moving_dialogue(self):
        model = LyricsModel()
        block = model.add_block("Hola mundo", 2.0, 4.0)
        block.word_timings = [
            WordTiming("Hola", 2.0, 2.5),
            WordTiming("mundo", 2.5, 3.5),
        ]
        dialogue = self._generate(
            model, timing_offset_seconds=-1.5, fill_lead_seconds=0.2
        ).split("Dialogue:")[-1]
        # Appears 1.5 s early as before; first fill starts at 1.3 s instead of 1.5 s
        self.assertTrue(dialogue.startswith(" 0,0:00:00.50,0:00:04.00,"))
        self.assertIn(r"{\k130} {\kf50}Hola", dialogue)
        self.assertIn(r"{\kf100}mundo", dialogue)

    def test_fill_lead_clamps_when_phrase_appears_with_its_voice(self):
        model = LyricsModel()
        block = model.add_block("Hola", 2.0, 3.0)
        block.word_timings = [WordTiming("Hola", 2.0, 2.5)]
        dialogue = self._generate(model, fill_lead_seconds=0.2).split("Dialogue:")[-1]
        self.assertTrue(dialogue.startswith(" 0,0:00:02.00,"))
        self.assertNotIn(r"{\k", dialogue.split("Hola")[0].replace(r"{\kf", ""))

    def test_slot_positions_follow_layout(self):
        model = LyricsModel()
        model.layout = {"upper_y": 40, "lower_y": 80}
        model.add_block("Arriba", 0.0, 1.0, slot="upper")
        model.add_block("Abajo", 1.0, 2.0, slot="lower")
        ass = self._generate(model)
        self.assertIn(r"\pos(960,432)}Arriba", ass)
        self.assertIn(r"\pos(960,864)}Abajo", ass)

    def test_slide_uses_move_from_slot_without_pos(self):
        model = LyricsModel()
        block = model.add_block("Hola", 0.0, 1.0, slot="upper")
        block.styles = {
            "effects": {"slide": {"enabled": True, "direction": "left", "duration": 0.5}}
        }
        dialogue = self._generate(model).split("Dialogue:")[-1]
        self.assertIn(r"\move(480,486,960,486,0,500)", dialogue)
        self.assertNotIn(r"\pos(", dialogue)

    def test_legacy_block_position_is_kept_until_slot_assigned(self):
        model = LyricsModel()
        block = model.add_block("Legacy", 0.0, 1.0, style_mode="individual")
        block.styles = {"position": "center"}
        self.assertIn(r"\pos(960,540)}Legacy", self._generate(model))
        block.slot = "lower"
        self.assertIn(r"\pos(960,810)}Legacy", self._generate(model))

    def test_group_style_applies_regardless_of_style_mode(self):
        model = LyricsModel()
        model.set_group_styles("Coro", {"text_color": "#FF0000"})
        model.add_block("Hola", 0.0, 1.0, group="Coro", style_mode="global")
        dialogue = self._generate(model).split("Dialogue:")[-1]
        self.assertIn(",Group_Coro,", dialogue)
        self.assertNotIn(r"\c&", dialogue)

    def test_plain_text_without_word_timings(self):
        model = LyricsModel()
        model.add_block("Sin karaoke", 2.0, 4.0)
        ass = self._generate(model)

        self.assertIn("Dialogue: 0,0:00:02.00,0:00:04.00,Default,", ass)
        self.assertIn("Sin karaoke", ass)
        self.assertNotIn(r"{\kf", ass)

    def test_uppercase_option(self):
        model = LyricsModel()
        model.add_block("hola", 0.5, 1.5)
        ass = self._generate(model, uppercase=True)
        self.assertIn("HOLA", ass)
        self.assertNotIn("hola", ass.split("Dialogue:")[-1])


if __name__ == "__main__":
    unittest.main()
