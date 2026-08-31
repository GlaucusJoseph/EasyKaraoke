"""Unit tests for lyrics models: WordTiming, LyricBlock, LyricsModel."""

import unittest

from src.models.lyrics import (
    LyricBlock,
    LyricsModel,
    WordTiming,
)


class TestWordTiming(unittest.TestCase):
    """Tests for WordTiming dataclass."""

    def test_duration(self):
        wt = WordTiming("hello", 0.0, 0.5)
        self.assertEqual(wt.duration(), 0.5)

    def test_duration_negative_clamped_to_zero(self):
        wt = WordTiming("x", 1.0, 0.5)
        self.assertEqual(wt.duration(), 0.0)

    def test_to_dict(self):
        wt = WordTiming("world", 1.2, 2.0)
        d = wt.to_dict()
        self.assertEqual(d["word"], "world")
        self.assertEqual(d["start_time"], 1.2)
        self.assertEqual(d["end_time"], 2.0)

    def test_from_dict(self):
        d = {"word": "foo", "start_time": 0.1, "end_time": 0.3}
        wt = WordTiming.from_dict(d)
        self.assertEqual(wt.word, "foo")
        self.assertEqual(wt.start_time, 0.1)
        self.assertEqual(wt.end_time, 0.3)

    def test_from_dict_missing_keys_use_defaults(self):
        wt = WordTiming.from_dict({})
        self.assertEqual(wt.word, "")
        self.assertEqual(wt.start_time, 0.0)
        self.assertEqual(wt.end_time, 0.0)
        self.assertIsNone(wt.score)

    def test_score_roundtrip_is_optional(self):
        wt = WordTiming("foo", 0.1, 0.3, score=0.75)
        restored = WordTiming.from_dict(wt.to_dict())
        self.assertEqual(restored.score, 0.75)


class TestLyricBlock(unittest.TestCase):
    """Tests for LyricBlock dataclass."""

    def test_get_words_simple(self):
        block = LyricBlock(id=1, text="Hello world")
        self.assertEqual(block.get_words(), ["Hello", "world"])

    def test_get_words_preserves_punctuation(self):
        block = LyricBlock(id=1, text="¡Hola, mundo!")
        self.assertEqual(block.get_words(), ["¡Hola,", "mundo!"])

    def test_get_words_multiple_spaces(self):
        block = LyricBlock(id=1, text="one   two")
        self.assertEqual(block.get_words(), ["one", "two"])

    def test_is_positioned_true(self):
        block = LyricBlock(id=1, text="x", start_time=0.0, end_time=1.0)
        self.assertTrue(block.is_positioned())

    def test_is_positioned_false_zero_end(self):
        block = LyricBlock(id=1, text="x", start_time=0.0, end_time=0.0)
        self.assertFalse(block.is_positioned())

    def test_is_positioned_false_end_before_start(self):
        block = LyricBlock(id=1, text="x", start_time=1.0, end_time=0.5)
        self.assertFalse(block.is_positioned())

    def test_has_word_timings(self):
        block = LyricBlock(
            id=1,
            text="hi",
            word_timings=[WordTiming("hi", 0.0, 0.2)],
        )
        self.assertTrue(block.has_word_timings())
        empty = LyricBlock(id=2, text="no")
        self.assertFalse(empty.has_word_timings())

    def test_duration(self):
        block = LyricBlock(id=1, text="x", start_time=1.0, end_time=3.0)
        self.assertEqual(block.duration(), 2.0)

    def test_validate_word_timings_empty_valid(self):
        block = LyricBlock(id=1, text="hello")
        valid, err = block.validate_word_timings()
        self.assertTrue(valid)
        self.assertIsNone(err)

    def test_validate_word_timings_valid_sequential(self):
        block = LyricBlock(
            id=1,
            text="One two",
            start_time=0.0,
            end_time=1.0,
            word_timings=[
                WordTiming("One", 0.0, 0.3),
                WordTiming("two", 0.3, 1.0),
            ],
        )
        valid, err = block.validate_word_timings()
        self.assertTrue(valid, msg=err)
        self.assertIsNone(err)

    def test_validate_word_timings_word_starts_before_block(self):
        """Slight boundary mismatch (Whisper noise) is accepted; auto_sync repairs."""
        block = LyricBlock(
            id=1,
            text="x",
            start_time=1.0,
            end_time=2.0,
            word_timings=[WordTiming("x", 0.5, 1.5)],
        )
        valid, err = block.validate_word_timings()
        self.assertTrue(valid, msg=err)
        self.assertIsNone(err)

    def test_validate_word_timings_word_ends_after_block(self):
        """Slight boundary mismatch (Whisper noise) is accepted; auto_sync repairs."""
        block = LyricBlock(
            id=1,
            text="x",
            start_time=0.0,
            end_time=1.0,
            word_timings=[WordTiming("x", 0.0, 1.5)],
        )
        valid, err = block.validate_word_timings()
        self.assertTrue(valid, msg=err)
        self.assertIsNone(err)

    def test_validate_word_timings_invalid_timing_start_ge_end(self):
        block = LyricBlock(
            id=1,
            text="x",
            start_time=0.0,
            end_time=1.0,
            word_timings=[WordTiming("x", 0.5, 0.5)],
        )
        valid, err = block.validate_word_timings()
        self.assertFalse(valid)
        self.assertIn("zero or negative duration", err)

    def test_validate_word_timings_overlap_too_much(self):
        """Small overlaps from Whisper are accepted; auto_sync repairs before render."""
        block = LyricBlock(
            id=1,
            text="A B",
            start_time=0.0,
            end_time=1.0,
            word_timings=[
                WordTiming("A", 0.0, 0.8),
                WordTiming("B", 0.2, 1.0),  # starts 0.6s before A ends
            ],
        )
        valid, err = block.validate_word_timings()
        self.assertTrue(valid, msg=err)
        self.assertIsNone(err)

    def test_validate_word_timings_not_sequential(self):
        block = LyricBlock(
            id=1,
            text="A B",
            start_time=0.0,
            end_time=1.0,
            word_timings=[
                WordTiming("A", 0.5, 0.8),
                WordTiming("B", 0.0, 0.4),  # B starts before A
            ],
        )
        valid, err = block.validate_word_timings()
        self.assertFalse(valid)
        self.assertIn("sequential", err)

    def test_to_dict_and_from_dict_roundtrip(self):
        block = LyricBlock(
            id=42,
            text="Hello world",
            start_time=0.5,
            end_time=2.0,
            group="Verse",
            styles={"font_size": 36},
            style_mode="individual",
            word_timings=[
                WordTiming("Hello", 0.5, 1.0),
                WordTiming("world", 1.0, 2.0),
            ],
        )
        data = block.to_dict()
        restored = LyricBlock.from_dict(data)
        self.assertEqual(restored.id, block.id)
        self.assertEqual(restored.text, block.text)
        self.assertEqual(restored.start_time, block.start_time)
        self.assertEqual(restored.end_time, block.end_time)
        self.assertEqual(restored.group, block.group)
        self.assertEqual(restored.styles, block.styles)
        self.assertEqual(restored.style_mode, block.style_mode)
        self.assertEqual(len(restored.word_timings), 2)
        self.assertEqual(restored.word_timings[0].word, "Hello")
        self.assertEqual(restored.word_timings[1].word, "world")


class TestLyricsModel(unittest.TestCase):
    """Tests for LyricsModel."""

    def test_add_block_returns_block_with_id(self):
        model = LyricsModel()
        b = model.add_block("First line", 0.0, 2.0)
        self.assertIsNotNone(b)
        self.assertEqual(b.id, 1)
        self.assertEqual(b.text, "First line")
        self.assertEqual(b.start_time, 0.0)
        self.assertEqual(b.end_time, 2.0)

    def test_add_block_increments_id(self):
        model = LyricsModel()
        model.add_block("A")
        b2 = model.add_block("B")
        self.assertEqual(b2.id, 2)

    def test_remove_block(self):
        model = LyricsModel()
        model.add_block("One")
        model.add_block("Two")
        removed = model.remove_block(1)
        self.assertTrue(removed)
        self.assertEqual(model.count(), 1)
        self.assertEqual(model.get_blocks()[0].text, "Two")

    def test_remove_block_unknown_id_returns_false(self):
        model = LyricsModel()
        model.add_block("One")
        removed = model.remove_block(999)
        self.assertFalse(removed)
        self.assertEqual(model.count(), 1)

    def test_get_block(self):
        model = LyricsModel()
        model.add_block("A")
        b2 = model.add_block("B")
        self.assertEqual(model.get_block(2), b2)
        self.assertIsNone(model.get_block(99))

    def test_update_block(self):
        model = LyricsModel()
        model.add_block("Original", 0.0, 1.0)
        ok = model.update_block(1, text="Updated", start_time=2.0)
        self.assertTrue(ok)
        block = model.get_block(1)
        self.assertEqual(block.text, "Updated")
        self.assertEqual(block.start_time, 2.0)
        self.assertEqual(block.end_time, 1.0)

    def test_update_block_not_found_returns_false(self):
        model = LyricsModel()
        ok = model.update_block(1, text="No")
        self.assertFalse(ok)

    def test_get_blocks_returns_copy(self):
        model = LyricsModel()
        model.add_block("One")
        blocks = model.get_blocks()
        blocks.clear()
        self.assertEqual(model.count(), 1)

    def test_get_positioned_blocks(self):
        model = LyricsModel()
        model.add_block("Unpositioned")  # 0, 0
        model.add_block("Positioned", 1.0, 3.0)
        positioned = model.get_positioned_blocks()
        self.assertEqual(len(positioned), 1)
        self.assertEqual(positioned[0].text, "Positioned")

    def test_get_unpositioned_blocks(self):
        model = LyricsModel()
        model.add_block("No time")
        model.add_block("With time", 0.0, 2.0)
        unpos = model.get_unpositioned_blocks()
        self.assertEqual(len(unpos), 1)
        self.assertEqual(unpos[0].text, "No time")

    def test_clear(self):
        model = LyricsModel()
        model.add_block("A")
        model.add_block("B")
        model.clear()
        self.assertEqual(model.count(), 0)
        b = model.add_block("C")
        self.assertEqual(b.id, 1)

    def test_count(self):
        model = LyricsModel()
        self.assertEqual(model.count(), 0)
        model.add_block("1")
        model.add_block("2")
        self.assertEqual(model.count(), 2)

    def test_to_dict_list_and_from_dict_list_roundtrip(self):
        model = LyricsModel()
        model.add_block("Line one", 0.0, 2.0)
        model.add_block("Line two", 2.0, 4.0)
        data = model.to_dict_list()
        self.assertEqual(len(data), 2)

        other = LyricsModel()
        other.from_dict_list(data)
        self.assertEqual(other.count(), 2)
        blocks = other.get_blocks()
        self.assertEqual(blocks[0].text, "Line one")
        self.assertEqual(blocks[0].start_time, 0.0)
        self.assertEqual(blocks[1].text, "Line two")
        self.assertEqual(blocks[1].end_time, 4.0)

    def test_get_blocks_by_group(self):
        model = LyricsModel()
        model.add_block("A", group="Chorus")
        model.add_block("B", group="Verse")
        model.add_block("C", group="Chorus")
        chorus = model.get_blocks_by_group("Chorus")
        self.assertEqual(len(chorus), 2)
        texts = {b.text for b in chorus}
        self.assertEqual(texts, {"A", "C"})

    def test_resolve_block_styles_global_mode(self):
        model = LyricsModel()
        model.global_styles = {"font_size": 48, "text_color": "#FFF"}
        block = LyricBlock(id=1, text="x", style_mode="global")
        resolved = model.resolve_block_styles(block)
        self.assertIn("font_size", resolved)
        self.assertEqual(resolved["font_size"], 48)
        self.assertEqual(resolved["text_color"], "#FFF")

    def test_get_group_color_deterministic(self):
        model = LyricsModel()
        c1 = model.get_group_color("Chorus")
        c2 = model.get_group_color("Chorus")
        self.assertEqual(c1, c2)
        self.assertTrue(c1.startswith("#"))
        self.assertEqual(len(c1), 7)

    def test_set_group_color(self):
        model = LyricsModel()
        model.set_group_color("Verse", "#FF0000")
        self.assertEqual(model.get_group_color("Verse"), "#FF0000")

    def test_clone_for_sync_isolates_mutations(self):
        """Worker must mutate a clone; UI model timings stay unchanged."""
        model = LyricsModel()
        model.add_block("Hello world", 0.0, 0.0)
        clone = model.clone_for_sync()
        self.assertIsNot(clone, model)
        self.assertIsNot(clone.get_blocks()[0], model.get_blocks()[0])

        clone_block = clone.get_blocks()[0]
        clone_block.start_time = 1.5
        clone_block.end_time = 2.5

        ui_block = model.get_blocks()[0]
        self.assertEqual(ui_block.start_time, 0.0)
        self.assertEqual(ui_block.end_time, 0.0)

    def test_clone_copies_styles(self):
        model = LyricsModel()
        model.add_block("Hi", 0.0, 1.0)
        model.global_styles = {"font_size": 99, "text_color": "#ABC"}
        model.set_group_color("Verse", "#FF0000")
        clone = model.clone()
        self.assertEqual(clone.global_styles.get("font_size"), 99)
        self.assertEqual(clone.get_group_color("Verse"), "#FF0000")
        clone.global_styles["font_size"] = 1
        self.assertEqual(model.global_styles.get("font_size"), 99)


if __name__ == "__main__":
    unittest.main()
