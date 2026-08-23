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
        # Default position bottom → ASS alignment 2; Arial 48 from defaults
        self.assertIn("Style: Default,Arial,48,", ass)
        self.assertRegex(ass, r"Style: Default,Arial,48,.*,2,10,10,10,1")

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
        self.assertIn(r"{\q2}", ass)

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
