"""Unit tests for auto-sync matching logic (no Whisper calls)."""

import unittest

from src.core.auto_sync import (
    _apply_word_timings_phase2,
    _assign_blocks_phase1,
    _extract_word_timestamps,
)
from src.models import LyricsModel


def _w(word: str, start: float, end: float) -> dict:
    """Helper: one word timestamp dict."""
    return {"word": word, "start": start, "end": end}


class TestAutoSyncMatching(unittest.TestCase):
    """Test that matching assigns start_time, end_time and word_timings correctly."""

    def test_assign_blocks_phase1_sets_block_times(self):
        """Phase 1 sets block start_time and end_time from assigned words."""
        model = LyricsModel()
        model.add_block("Hello world", 0.0, 0.0)  # unpositioned
        model.add_block("Foo bar", 0.0, 0.0)
        blocks = model.get_blocks()

        word_timestamps = [
            _w("Hello", 0.0, 0.5),
            _w("world", 0.5, 1.0),
            _w("Foo", 1.0, 1.2),
            _w("bar", 1.2, 1.5),
        ]
        assigned = _assign_blocks_phase1(blocks, word_timestamps)

        self.assertEqual(len(assigned), 2)
        self.assertEqual(len(assigned[0]), 2)
        self.assertEqual(len(assigned[1]), 2)

        self.assertEqual(blocks[0].start_time, 0.0)
        self.assertEqual(blocks[0].end_time, 1.0)
        self.assertEqual(blocks[1].start_time, 1.0)
        self.assertEqual(blocks[1].end_time, 1.5)

    def test_apply_word_timings_phase2_fills_word_timings(self):
        """Phase 2 fills block.word_timings when counts match."""
        model = LyricsModel()
        model.add_block("Hello world", 0.0, 0.0)
        model.add_block("Foo bar", 0.0, 0.0)
        blocks = model.get_blocks()

        word_timestamps = [
            _w("Hello", 0.0, 0.5),
            _w("world", 0.5, 1.0),
            _w("Foo", 1.0, 1.2),
            _w("bar", 1.2, 1.5),
        ]
        assigned = _assign_blocks_phase1(blocks, word_timestamps)
        _apply_word_timings_phase2(blocks, assigned)

        self.assertEqual(len(blocks[0].word_timings), 2)
        self.assertEqual(blocks[0].word_timings[0].word, "Hello")
        self.assertEqual(blocks[0].word_timings[0].start_time, 0.0)
        self.assertEqual(blocks[0].word_timings[0].end_time, 0.5)
        self.assertEqual(blocks[0].word_timings[1].word, "world")
        self.assertEqual(blocks[0].word_timings[1].start_time, 0.5)
        self.assertEqual(blocks[0].word_timings[1].end_time, 1.0)

        self.assertEqual(len(blocks[1].word_timings), 2)
        self.assertEqual(blocks[1].word_timings[0].word, "Foo")
        self.assertEqual(blocks[1].word_timings[0].start_time, 1.0)
        self.assertEqual(blocks[1].word_timings[1].word, "bar")
        self.assertEqual(blocks[1].word_timings[1].end_time, 1.5)

        valid, err = blocks[0].validate_word_timings()
        self.assertTrue(valid, msg=err)
        valid, err = blocks[1].validate_word_timings()
        self.assertTrue(valid, msg=err)

    def test_phase2_interpolates_when_count_mismatch(self):
        """When assigned count != lyrics count, phase2 interpolates across block span."""
        model = LyricsModel()
        model.add_block("One two three", 0.0, 0.0)
        blocks = model.get_blocks()

        # Only two words from Whisper for a three-word block
        word_timestamps = [_w("One", 0.0, 0.3), _w("two", 0.3, 0.6)]
        assigned = _assign_blocks_phase1(blocks, word_timestamps)
        _apply_word_timings_phase2(blocks, assigned)

        self.assertEqual(len(assigned[0]), 2)
        self.assertEqual(len(blocks[0].get_words()), 3)
        self.assertEqual(len(blocks[0].word_timings), 3)
        self.assertEqual(blocks[0].word_timings[0].word, "One")
        self.assertEqual(blocks[0].word_timings[0].start_time, blocks[0].start_time)
        self.assertEqual(blocks[0].word_timings[-1].end_time, blocks[0].end_time)
        valid, err = blocks[0].validate_word_timings()
        self.assertTrue(valid, msg=err)

    def test_phase1_skips_non_matching_whisper_words(self):
        """Phase 1 skips Whisper words that don't match (e.g. filler) and assigns next."""
        model = LyricsModel()
        model.add_block("Hello world", 0.0, 0.0)
        blocks = model.get_blocks()

        # Whisper says "um" then "Hello" then "world"
        word_timestamps = [
            _w("um", 0.0, 0.1),
            _w("Hello", 0.1, 0.5),
            _w("world", 0.5, 1.0),
        ]
        assigned = _assign_blocks_phase1(blocks, word_timestamps)

        self.assertEqual(len(assigned[0]), 2)
        self.assertEqual(blocks[0].start_time, 0.1)
        self.assertEqual(blocks[0].end_time, 1.0)

    def test_extract_word_timestamps_from_fake_whisper_result(self):
        """_extract_word_timestamps builds flat list from fake Whisper result."""
        fake_result = {
            "segments": [
                {
                    "words": [
                        {"word": "Hello ", "start": 0.0, "end": 0.5},
                        {"word": "world", "start": 0.5, "end": 1.0},
                    ]
                },
                {
                    "words": [
                        {"word": "Foo", "start": 1.0, "end": 1.2},
                        {"word": " bar ", "start": 1.2, "end": 1.5},
                    ]
                },
            ]
        }
        words = _extract_word_timestamps(fake_result)
        self.assertEqual(len(words), 4)
        self.assertEqual(words[0], {"word": "Hello", "start": 0.0, "end": 0.5})
        self.assertEqual(words[1], {"word": "world", "start": 0.5, "end": 1.0})
        self.assertEqual(words[2], {"word": "Foo", "start": 1.0, "end": 1.2})
        self.assertEqual(words[3], {"word": "bar", "start": 1.2, "end": 1.5})

    def test_block_with_no_assigned_words_stays_unpositioned(self):
        """Block that gets no matching words keeps original (unpositioned) times."""
        model = LyricsModel()
        model.add_block("Hello world", 0.0, 0.0)
        model.add_block("xyz", 0.0, 0.0)  # no Whisper words for this
        blocks = model.get_blocks()

        word_timestamps = [
            _w("Hello", 0.0, 0.5),
            _w("world", 0.5, 1.0),
            # no words for "xyz"
        ]
        assigned = _assign_blocks_phase1(blocks, word_timestamps)

        self.assertEqual(blocks[0].start_time, 0.0)
        self.assertEqual(blocks[0].end_time, 1.0)
        self.assertEqual(len(assigned[1]), 0)
        self.assertEqual(blocks[1].start_time, 0.0)
        self.assertEqual(blocks[1].end_time, 0.0)
