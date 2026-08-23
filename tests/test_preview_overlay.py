"""Tests for live preview overlay timing helpers (11.F)."""

from __future__ import annotations

import unittest

from src.models.lyrics import LyricsModel, WordTiming
from src.utils.preview_overlay import (
    build_overlay_words,
    effective_block_window,
    find_active_block,
    sorted_positioned_blocks,
)


class TestPreviewOverlayHelpers(unittest.TestCase):
    def setUp(self):
        self.model = LyricsModel()
        self.block = self.model.add_block("hola mundo cruel", 10.0, 14.0)
        self.block.word_timings = [
            WordTiming("hola", 10.0, 11.0),
            WordTiming("mundo", 11.0, 12.5),
            WordTiming("cruel", 12.5, 14.0),
        ]

    def test_effective_window_preroll(self):
        start, end = effective_block_window(self.block, timing_offset_seconds=-1.5)
        self.assertAlmostEqual(start, 8.5)
        self.assertAlmostEqual(end, 14.0)

    def test_effective_window_legacy_shift(self):
        start, end = effective_block_window(self.block, timing_offset_seconds=0.5)
        self.assertAlmostEqual(start, 10.5)
        self.assertAlmostEqual(end, 14.5)

    def test_find_active_block_with_preroll(self):
        blocks = sorted_positioned_blocks(self.model.get_blocks())
        # With -1.5 preroll, block is visible from 8.5
        self.assertIs(find_active_block(blocks, 9.0, -1.5), self.block)
        self.assertIsNone(find_active_block(blocks, 9.0, 0.0))

    def test_karaoke_words_from_timings(self):
        styles = self.model.resolve_block_styles(self.block)
        words = build_overlay_words(self.block, 11.2, styles)
        self.assertEqual([w.text for w in words], ["hola", "mundo", "cruel"])
        self.assertTrue(words[0].sung)
        self.assertTrue(words[1].sung)
        self.assertFalse(words[2].sung)

    def test_uppercase_and_highlight_progress_fallback(self):
        self.block.word_timings = []
        styles = self.model.resolve_block_styles(self.block)
        styles = {
            **styles,
            "effects": {"highlight": {"enabled": True, "color": "#FFFF00"}},
        }
        # Mid-block without word timings → ~half sung
        words = build_overlay_words(
            self.block, 12.0, styles, uppercase=True, timing_offset_seconds=0.0
        )
        self.assertTrue(all(w.text.isupper() for w in words))
        sung = sum(1 for w in words if w.sung)
        self.assertGreaterEqual(sung, 1)
        self.assertLess(sung, len(words))

    def test_plain_line_all_primary(self):
        self.block.word_timings = []
        styles = self.model.resolve_block_styles(self.block)
        words = build_overlay_words(self.block, 11.0, styles)
        self.assertTrue(all(w.sung for w in words))


if __name__ == "__main__":
    unittest.main()
