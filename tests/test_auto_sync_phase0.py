"""Phase 0 reference fixture tooling tests."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from build_tools.auto_sync_spike.build_reference_from_ass import (
    attach_project_word_timings,
    clean_ass_text,
    parse_ass_timestamp,
    read_dialogues,
    select_reference_word_timings,
)


class TestAssReferenceTooling(unittest.TestCase):
    def test_parses_ass_timestamp(self):
        self.assertAlmostEqual(parse_ass_timestamp("0:01:02.58"), 62.58)

    def test_cleans_override_tags_and_line_breaks(self):
        self.assertEqual(
            clean_ass_text(r"{\k20}Hola\Nmundo"),
            "Hola\nmundo",
        )

    def test_reads_dialogues_using_event_format(self):
        content = """[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
Dialogue: 0,0:00:10.51,0:00:14.22,Default,,0,0,0,,{\\kf20}Primera frase
Dialogue: 0,0:00:12.58,0:00:13.84,Default,,0,0,0,,Segunda frase
"""
        with tempfile.TemporaryDirectory() as temp_dir:
            path = Path(temp_dir) / "subtitles.ass"
            path.write_text(content, encoding="utf-8")
            rows = read_dialogues(path)

        self.assertEqual(len(rows), 2)
        self.assertEqual(rows[0]["text"], "Primera frase")
        self.assertAlmostEqual(rows[0]["ref_start"], 10.51)
        self.assertAlmostEqual(rows[1]["ref_end"], 13.84)


class TestProjectJsonWordTimings(unittest.TestCase):
    def test_selects_manual_or_anchor_words_only(self):
        manual = {
            "timing_source": "manual",
            "anchor": False,
            "word_timings": [
                {"word": "Yeah", "start_time": 1.0, "end_time": 1.5, "score": 0.9},
            ],
        }
        auto = {
            "timing_source": "auto",
            "anchor": False,
            "word_timings": [
                {"word": "skip", "start_time": 2.0, "end_time": 2.5},
            ],
        }
        anchored_auto = {
            "timing_source": "auto",
            "anchor": True,
            "word_timings": [
                {"word": "Anchor", "start_time": 3.0, "end_time": 3.4},
            ],
        }
        selected = select_reference_word_timings(manual)
        self.assertIsNotNone(selected)
        self.assertEqual(selected[0]["word"], "Yeah")
        self.assertEqual(selected[0]["ref_start"], 1.0)
        self.assertEqual(selected[0]["ref_end"], 1.5)
        self.assertEqual(selected[0]["timing_source"], "manual")
        self.assertEqual(selected[0]["score"], 0.9)
        self.assertIsNone(select_reference_word_timings(auto))
        anchored = select_reference_word_timings(anchored_auto)
        self.assertIsNotNone(anchored)
        self.assertEqual(anchored[0]["word"], "Anchor")
        self.assertTrue(anchored[0]["anchor"])

    def test_attach_project_word_timings_sets_quality_when_majority_manual(self):
        dialogues = [
            {"text": "A", "ref_start": 0.0, "ref_end": 1.0},
            {"text": "B", "ref_start": 1.0, "ref_end": 2.0},
        ]
        project = {
            "blocks": [
                {
                    "text": "A",
                    "timing_source": "manual",
                    "anchor": True,
                    "word_timings": [{"word": "A", "start_time": 0.1, "end_time": 0.9}],
                },
                {
                    "text": "B",
                    "timing_source": "auto",
                    "anchor": False,
                    "word_timings": [{"word": "B", "start_time": 1.1, "end_time": 1.9}],
                },
            ]
        }
        blocks, phrase_q, word_q = attach_project_word_timings(dialogues, project)
        self.assertEqual(phrase_q, "from_project_manual_corrected")
        self.assertEqual(word_q, "manual_corrected")
        self.assertEqual(len(blocks[0]["word_timings"]), 1)
        self.assertEqual(blocks[0]["word_timings"][0]["timing_source"], "manual")
        self.assertNotIn("word_timings", blocks[1])

    def test_without_project_json_quality_stays_ass_defaults(self):
        dialogues = [{"text": "A", "ref_start": 0.0, "ref_end": 1.0}]
        blocks, phrase_q, word_q = attach_project_word_timings(dialogues, None)
        self.assertEqual(blocks, dialogues)
        self.assertEqual(phrase_q, "from_ass_dialogue")
        self.assertEqual(word_q, "not_available")


if __name__ == "__main__":
    unittest.main()
