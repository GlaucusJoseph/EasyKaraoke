"""Tests for manual sync word-sync helpers."""

import unittest

from src.models import LyricBlock, WordTiming
from src.ui.dialogs.manual_sync_word import (
    apply_timings_to_word_blocks_model,
    build_word_blocks_model,
    highlight_word_in_block_html,
    upsert_word_timing,
)


class TestBuildWordBlocksModel(unittest.TestCase):
    def test_placeholders_when_no_timings(self):
        block = LyricBlock(id=1, text="one two", start_time=0.0, end_time=2.0)
        model = build_word_blocks_model(block, [])
        words = model.get_blocks()
        self.assertEqual(len(words), 2)
        self.assertEqual(words[0].text, "one")
        self.assertEqual(words[1].text, "two")
        self.assertAlmostEqual(words[0].start_time, 0.0)
        self.assertAlmostEqual(words[0].end_time, 1.0)
        self.assertAlmostEqual(words[1].start_time, 1.0)
        self.assertAlmostEqual(words[1].end_time, 2.0)

    def test_uses_existing_timings(self):
        block = LyricBlock(id=1, text="one two", start_time=0.0, end_time=10.0)
        timings = [
            WordTiming("one", 1.0, 2.0),
            WordTiming("two", 3.0, 4.0),
        ]
        model = build_word_blocks_model(block, timings)
        words = model.get_blocks()
        self.assertEqual(words[0].start_time, 1.0)
        self.assertEqual(words[1].end_time, 4.0)


class TestApplyTimings(unittest.TestCase):
    def test_updates_existing_blocks(self):
        block = LyricBlock(id=1, text="a b", start_time=0.0, end_time=4.0)
        model = build_word_blocks_model(block, [])
        timings = [WordTiming("a", 0.5, 1.5)]
        apply_timings_to_word_blocks_model(model, block, timings)
        words = model.get_blocks()
        self.assertEqual(words[0].start_time, 0.5)
        self.assertEqual(words[0].end_time, 1.5)
        # second word still placeholder at block start
        self.assertEqual(words[1].start_time, 0.0)
        self.assertEqual(words[1].end_time, 0.1)


class TestHighlightAndUpsert(unittest.TestCase):
    def test_highlight_current_word(self):
        html = highlight_word_in_block_html("hello world", 1)
        self.assertIn("world", html)
        self.assertIn("background-color", html)
        self.assertIn("hello", html)

    def test_upsert_append_and_replace(self):
        timings: list[WordTiming] = []
        upsert_word_timing(timings, 0, "a", 0.0, 1.0)
        self.assertEqual(len(timings), 1)
        upsert_word_timing(timings, 0, "a", 0.5, 1.5)
        self.assertEqual(len(timings), 1)
        self.assertEqual(timings[0].start_time, 0.5)


if __name__ == "__main__":
    unittest.main()
