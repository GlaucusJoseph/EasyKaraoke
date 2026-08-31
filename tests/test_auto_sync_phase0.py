"""Phase 0 reference fixture tooling tests."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from build_tools.auto_sync_spike.build_reference_from_ass import (
    clean_ass_text,
    parse_ass_timestamp,
    read_dialogues,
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


if __name__ == "__main__":
    unittest.main()
