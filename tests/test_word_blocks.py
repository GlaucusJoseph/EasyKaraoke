"""Tests for the pure word-timing helpers (plan 8.1)."""

from __future__ import annotations

import unittest

from src.core.word_blocks import (
    apply_timings_to_word_blocks_model,
    build_word_blocks_model,
    upsert_word_timing,
    word_timings_from_block_model,
)
from src.models import LyricBlock, WordTiming
from src.ui.components.word_timings_panel.word_timings_panel import (
    highlight_word_in_block_html,
)


class TestWordBlocks(unittest.TestCase):
    def test_build_word_blocks_model_one_block_per_word(self) -> None:
        block = LyricBlock(id=1, text="one two three", start_time=0.0, end_time=3.0)

        model = build_word_blocks_model(block, [])

        self.assertEqual(model.count(), len(block.get_words()))

    def test_build_uses_existing_timings_when_present(self) -> None:
        block = LyricBlock(id=1, text="one two", start_time=0.0, end_time=4.0)
        timings = [WordTiming("one", 1.0, 1.5), WordTiming("two", 2.0, 3.0)]

        model = build_word_blocks_model(block, timings)

        self.assertEqual(model.get_blocks()[0].start_time, 1.0)
        self.assertEqual(model.get_blocks()[1].end_time, 3.0)

    def test_build_distributes_when_no_timings(self) -> None:
        block = LyricBlock(id=1, text="one two", start_time=2.0, end_time=4.0)

        model = build_word_blocks_model(block, [])
        words = model.get_blocks()

        self.assertEqual(
            [(word.start_time, word.end_time) for word in words],
            [(2.0, 3.0), (3.0, 4.0)],
        )

    def test_word_timings_from_model_roundtrip(self) -> None:
        block = LyricBlock(id=1, text="one two", start_time=0.0, end_time=4.0)
        timings = [WordTiming("one", 0.5, 1.5), WordTiming("two", 2.0, 3.5)]

        model = build_word_blocks_model(block, timings)

        self.assertEqual(word_timings_from_block_model(model, block.get_words()), tuple(timings))

    def test_word_timings_from_model_refits_out_of_range(self) -> None:
        block = LyricBlock(id=1, text="one two", start_time=1.0, end_time=3.0)
        model = build_word_blocks_model(block, [])
        model_blocks = model.get_blocks()
        model_blocks[0].start_time = 0.0
        model_blocks[0].end_time = 2.0
        model_blocks[1].start_time = 2.0
        model_blocks[1].end_time = 4.0

        timings = word_timings_from_block_model(model, block.get_words())

        self.assertEqual(timings[0].start_time, 1.0)
        self.assertEqual(timings[-1].end_time, 3.0)

    def test_word_order_follows_get_words(self) -> None:
        block = LyricBlock(id=1, text="¡Hola, mundo!", start_time=0.0, end_time=2.0)

        model = build_word_blocks_model(block, [])

        self.assertEqual(
            [word.text for word in model.get_blocks()],
            block.get_words(),
        )

    def test_apply_timings_updates_existing_blocks(self) -> None:
        block = LyricBlock(id=1, text="one two", start_time=0.0, end_time=4.0)
        model = build_word_blocks_model(block, [])

        apply_timings_to_word_blocks_model(
            model,
            block,
            [WordTiming("one", 0.5, 1.5)],
        )

        self.assertEqual(model.get_blocks()[0].start_time, 0.5)
        self.assertEqual(model.get_blocks()[1].end_time, 0.1)

    def test_upsert_word_timing_replaces_and_appends(self) -> None:
        timings: list[WordTiming] = []

        upsert_word_timing(timings, 0, "one", 0.0, 1.0)
        upsert_word_timing(timings, 0, "one", 0.5, 1.5)

        self.assertEqual(len(timings), 1)
        self.assertEqual(timings[0].start_time, 0.5)

    def test_highlight_word_in_block_html(self) -> None:
        html = highlight_word_in_block_html("hello world", 1)

        self.assertIn("world", html)
        self.assertIn("background-color", html)


if __name__ == "__main__":
    unittest.main()


class TestCarryOverOnWordEdit(unittest.TestCase):
    def test_moved_word_keeps_rescaled_syllables_and_drops_score(self) -> None:
        from src.models import SyllableTiming

        block = LyricBlock(id=1, text="kami no", start_time=0.0, end_time=2.0)
        previous = (
            WordTiming(
                "kami", 0.0, 1.0, score=0.3,
                syllables=[SyllableTiming("ka", 0.0, 0.5), SyllableTiming("mi", 0.5, 1.0)],
            ),
            WordTiming("no", 1.0, 2.0, score=0.9),
        )
        model = build_word_blocks_model(block, previous)
        first = model.get_blocks()[0]
        model.update_block(first.id, start_time=0.2, end_time=1.0)
        timings = word_timings_from_block_model(model, block.get_words(), previous)
        self.assertIsNone(timings[0].score)
        self.assertEqual(timings[1].score, 0.9)
        syllables = timings[0].syllables
        self.assertEqual([s.text for s in syllables], ["ka", "mi"])
        self.assertAlmostEqual(syllables[0].start_time, 0.2)
        self.assertAlmostEqual(syllables[-1].end_time, 1.0)
