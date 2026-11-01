"""Unit tests for lyrics parser (blocks + timing preservation)."""

import unittest

from src.core.parser import (
    parse_lyrics_to_blocks,
    parse_lyrics_to_model,
    parse_lyrics_with_preserved_timings,
)
from src.models import LyricsModel, WordTiming


class TestParseLyricsToBlocks(unittest.TestCase):
    def test_empty_and_whitespace(self):
        self.assertEqual(parse_lyrics_to_blocks(""), [])
        self.assertEqual(parse_lyrics_to_blocks("   \n\n  "), [])

    def test_single_block(self):
        self.assertEqual(parse_lyrics_to_blocks("Hello world"), ["Hello world"])

    def test_blank_line_separates_blocks(self):
        text = "Line one\n\nLine two"
        self.assertEqual(parse_lyrics_to_blocks(text), ["Line one", "Line two"])

    def test_multiline_within_block(self):
        text = "Hola,\ncomo estas?\n\nSegundo."
        self.assertEqual(
            parse_lyrics_to_blocks(text),
            ["Hola,\ncomo estas?", "Segundo."],
        )

    def test_crlf_normalized(self):
        text = "A\r\n\r\nB\r\n"
        self.assertEqual(parse_lyrics_to_blocks(text), ["A", "B"])

    def test_multiple_blank_lines(self):
        text = "A\n\n\n\nB"
        self.assertEqual(parse_lyrics_to_blocks(text), ["A", "B"])

    def test_trailing_blank_ignored(self):
        self.assertEqual(parse_lyrics_to_blocks("Only\n\n"), ["Only"])


class TestParseLyricsToModel(unittest.TestCase):
    def test_empty_model(self):
        model = parse_lyrics_to_model("")
        self.assertEqual(model.count(), 0)

    def test_assigns_ids_and_text(self):
        model = parse_lyrics_to_model("One\n\nTwo")
        blocks = model.get_blocks()
        self.assertEqual(len(blocks), 2)
        self.assertEqual(blocks[0].text, "One")
        self.assertEqual(blocks[1].text, "Two")
        self.assertEqual(blocks[0].id, 1)
        self.assertEqual(blocks[1].id, 2)
        self.assertFalse(blocks[0].is_positioned())


class TestParseLyricsWithPreservedTimings(unittest.TestCase):
    def _timed_model(self, *entries):
        """Build model from (text, start, end) tuples."""
        model = LyricsModel()
        for text, start, end in entries:
            model.add_block(text, start, end)
        return model

    def test_no_previous_is_plain_parse(self):
        prev = LyricsModel()
        model = parse_lyrics_with_preserved_timings("A\n\nB", prev)
        self.assertEqual(model.count(), 2)
        self.assertFalse(model.get_blocks()[0].is_positioned())

    def test_equal_blocks_keep_timings_and_word_timings(self):
        prev = self._timed_model(("Hello", 1.0, 2.0), ("World", 3.0, 4.0))
        prev.get_blocks()[0].word_timings = [WordTiming("Hello", 1.0, 2.0)]
        prev.get_blocks()[0].group = "Verse"
        prev.get_blocks()[0].styles = {"font_size": 60}
        prev.get_blocks()[0].style_mode = "individual"
        prev.get_blocks()[0].timing_source = "manual"
        prev.get_blocks()[0].anchor = True

        model = parse_lyrics_with_preserved_timings("Hello\n\nWorld", prev)
        blocks = model.get_blocks()
        self.assertEqual(blocks[0].start_time, 1.0)
        self.assertEqual(blocks[0].end_time, 2.0)
        self.assertEqual(len(blocks[0].word_timings), 1)
        self.assertEqual(blocks[0].group, "Verse")
        self.assertEqual(blocks[0].styles["font_size"], 60)
        self.assertEqual(blocks[0].style_mode, "individual")
        self.assertEqual(blocks[0].timing_source, "manual")
        self.assertTrue(blocks[0].anchor)
        self.assertEqual(blocks[1].start_time, 3.0)

    def test_whitespace_only_change_preserves_timings(self):
        prev = self._timed_model(("Hello world", 1.0, 2.0))
        model = parse_lyrics_with_preserved_timings("Hello\nworld", prev)
        block = model.get_blocks()[0]
        self.assertEqual(block.text, "Hello\nworld")
        self.assertEqual(block.start_time, 1.0)
        self.assertEqual(block.end_time, 2.0)

    def test_real_text_change_drops_timings(self):
        prev = self._timed_model(("Hello", 1.0, 2.0))
        model = parse_lyrics_with_preserved_timings("Goodbye", prev)
        block = model.get_blocks()[0]
        self.assertEqual(block.text, "Goodbye")
        self.assertFalse(block.is_positioned())

    def test_edited_block_keeps_group_slot_and_styles(self):
        prev = self._timed_model(("Hello", 1.0, 2.0))
        old = prev.get_blocks()[0]
        old.group, old.slot, old.styles = "Coro", "upper", {"font_size": 80}
        block = parse_lyrics_with_preserved_timings("Goodbye", prev).get_blocks()[0]
        self.assertFalse(block.is_positioned())
        self.assertEqual((block.group, block.slot), ("Coro", "upper"))
        self.assertEqual(block.styles, {"font_size": 80})
        self.assertIsNot(block.styles, old.styles)

    def test_equal_block_keeps_slot(self):
        prev = self._timed_model(("Hello", 1.0, 2.0))
        prev.get_blocks()[0].slot = "lower"
        block = parse_lyrics_with_preserved_timings("Hello", prev).get_blocks()[0]
        self.assertEqual(block.slot, "lower")

    def test_insert_block_keeps_neighbors(self):
        prev = self._timed_model(("A", 1.0, 2.0), ("C", 5.0, 6.0))
        model = parse_lyrics_with_preserved_timings("A\n\nB\n\nC", prev)
        blocks = model.get_blocks()
        self.assertEqual(len(blocks), 3)
        self.assertEqual(blocks[0].start_time, 1.0)
        self.assertFalse(blocks[1].is_positioned())
        self.assertEqual(blocks[2].start_time, 5.0)

    def test_delete_block_keeps_remaining(self):
        prev = self._timed_model(("A", 1.0, 2.0), ("B", 3.0, 4.0), ("C", 5.0, 6.0))
        model = parse_lyrics_with_preserved_timings("A\n\nC", prev)
        blocks = model.get_blocks()
        self.assertEqual(len(blocks), 2)
        self.assertEqual(blocks[0].start_time, 1.0)
        self.assertEqual(blocks[1].start_time, 5.0)

    def _word_timed_model(self, *entries):
        """Blocks from (text, start, end, [(word_start, word_end), ...])."""
        model = LyricsModel()
        for text, start, end, words in entries:
            block = model.add_block(text, start, end, timing_source="manual")
            block.word_timings = [
                WordTiming(word, ws, we) for word, (ws, we) in zip(text.split(), words)
            ]
        return model

    def test_splitting_a_phrase_keeps_word_timings(self):
        prev = self._word_timed_model(
            ("baka ne tonda\nhyonna onpa", 26.8, 30.0,
             [(26.95, 27.1), (27.14, 27.3), (27.32, 28.2), (28.63, 29.2), (29.28, 29.85)]),
        )
        prev.get_blocks()[0].slot = "upper"
        prev.get_blocks()[0].anchor = True
        model = parse_lyrics_with_preserved_timings("baka ne tonda\n\nhyonna onpa", prev)
        first, second = model.get_blocks()
        # Outer edges keep the original block edges (lead-in / tail).
        self.assertEqual((first.start_time, first.end_time), (26.8, 28.2))
        self.assertEqual((second.start_time, second.end_time), (28.63, 30.0))
        self.assertEqual([w.start_time for w in second.word_timings], [28.63, 29.28])
        self.assertEqual((first.slot, second.slot), ("upper", "upper"))
        self.assertEqual(first.timing_source, "manual")
        # The anchor stays on the piece that still starts the old phrase.
        self.assertTrue(first.anchor)
        self.assertFalse(second.anchor)

    def test_merging_phrases_keeps_word_timings(self):
        prev = self._word_timed_model(
            ("Kanzen hanzai", 29.9, 31.5, [(29.9, 30.5), (30.59, 31.4)]),
            ("konya So High", 31.58, 33.9, [(31.58, 32.2), (32.26, 32.5), (32.59, 33.8)]),
        )
        model = parse_lyrics_with_preserved_timings("Kanzen hanzai\nkonya So High", prev)
        (block,) = model.get_blocks()
        self.assertEqual((block.start_time, block.end_time), (29.9, 33.9))
        self.assertEqual(len(block.word_timings), 5)

    def test_split_with_a_changed_word_only_drops_that_piece(self):
        prev = self._word_timed_model(
            ("one two three four", 1.0, 5.0, [(1, 2), (2, 3), (3, 4), (4, 5)]),
        )
        prev.get_blocks()[0].group = "Verse"
        model = parse_lyrics_with_preserved_timings("one two\n\nthree FIVE", prev)
        first, second = model.get_blocks()
        self.assertEqual((first.start_time, first.end_time), (1.0, 3.0))
        self.assertFalse(second.is_positioned())
        self.assertEqual(second.group, "Verse")  # keeps its look, needs re-sync

    def test_split_without_word_timings_cannot_be_timed(self):
        prev = self._timed_model(("one two three four", 1.0, 5.0))
        model = parse_lyrics_with_preserved_timings("one two\n\nthree four", prev)
        self.assertFalse(any(b.is_positioned() for b in model.get_blocks()))

    def test_punctuation_change_while_splitting_keeps_timings(self):
        prev = self._word_timed_model(
            ("sawage! kakikesu you ni!", 53.9, 55.6, [(53.95, 54.4), (54.47, 54.5), (54.59, 54.6), (54.62, 55.5)]),
        )
        model = parse_lyrics_with_preserved_timings("sawage!\n\nkakikesu you ni", prev)
        first, second = model.get_blocks()
        self.assertTrue(first.is_positioned() and second.is_positioned())
        self.assertEqual(second.word_timings[-1].word, "ni")


if __name__ == "__main__":
    unittest.main()
