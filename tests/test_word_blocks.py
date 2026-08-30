"""Tests for the pure word-timing helpers (plan 8.1)."""

from __future__ import annotations

import unittest

from src.core.word_blocks import (
    build_word_blocks_model,
    word_timings_from_block_model,
)
from src.models import LyricBlock, WordTiming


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


if __name__ == "__main__":
    unittest.main()
