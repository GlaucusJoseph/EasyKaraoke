"""Tests for timing provenance and explicit anchors (plan 6.1)."""

from __future__ import annotations

import unittest

from src.models import LyricBlock, LyricsModel, WordTiming


class TestTimingProvenance(unittest.TestCase):
    def test_roundtrip_preserves_source_and_anchor(self) -> None:
        block = LyricBlock(
            id=1,
            text="hello",
            start_time=1.0,
            end_time=2.0,
            timing_source="manual",
            anchor=True,
        )

        restored = LyricBlock.from_dict(block.to_dict())

        self.assertEqual(restored.timing_source, "manual")
        self.assertTrue(restored.anchor)
        self.assertEqual(restored.to_dict(), block.to_dict())

    def test_legacy_positioned_block_gets_unknown_source(self) -> None:
        block = LyricBlock.from_dict(
            {"id": 1, "text": "hello", "start_time": 1.0, "end_time": 2.0}
        )

        self.assertEqual(block.timing_source, "unknown")

    def test_legacy_unpositioned_block_gets_none_source(self) -> None:
        block = LyricBlock.from_dict(
            {"id": 1, "text": "hello", "start_time": 0.0, "end_time": 0.0}
        )

        self.assertEqual(block.timing_source, "none")

    def test_legacy_block_defaults_anchor_false(self) -> None:
        block = LyricBlock.from_dict({"id": 1, "text": "hello"})

        self.assertFalse(block.anchor)

    def test_mark_timing_source_forces_none_when_unpositioned(self) -> None:
        block = LyricBlock(id=1, text="hello")

        block.mark_timing_source("manual")

        self.assertEqual(block.timing_source, "none")

    def test_update_block_can_set_word_timings(self) -> None:
        model = LyricsModel()
        block = model.add_block("one two", start_time=0.0, end_time=2.0)
        word_timings = [
            WordTiming("one", 0.0, 1.0),
            WordTiming("two", 1.0, 2.0),
        ]

        self.assertTrue(model.update_block(block.id, word_timings=word_timings))
        self.assertEqual(block.word_timings, word_timings)

    def test_update_block_can_clear_word_timings(self) -> None:
        model = LyricsModel()
        block = model.add_block("one", start_time=0.0, end_time=1.0)
        block.word_timings = [WordTiming("one", 0.0, 1.0)]

        self.assertTrue(model.update_block(block.id, word_timings=[]))
        self.assertEqual(block.word_timings, [])

    def test_get_anchor_blocks_only_positioned(self) -> None:
        model = LyricsModel()
        positioned = model.add_block(
            "positioned", start_time=1.0, end_time=2.0, anchor=True
        )
        model.add_block("unpositioned", anchor=True)
        model.add_block("not anchor", start_time=2.0, end_time=3.0)

        self.assertEqual(model.get_anchor_blocks(), [positioned])


if __name__ == "__main__":
    unittest.main()
