"""Tests for pure timing arithmetic (plan 2.1)."""

from __future__ import annotations

import unittest

from src.core.timing_ops import (
    DEFAULT_PLACE_DURATION,
    MIN_BLOCK_DURATION,
    MIN_WORD_DURATION,
    BlockTiming,
    apply_timing,
    clear_timing,
    distribute_words_evenly,
    fit_word_timings,
    move_block,
    place_block,
    resize_block_end,
    resize_block_start,
    timing_from_block,
    validate_block_timing,
)
from src.models import LyricsModel, WordTiming


class TestTimingOps(unittest.TestCase):
    def test_move_block_shifts_words_by_same_delta(self) -> None:
        timing = BlockTiming(
            1.0,
            3.0,
            (
                WordTiming("one", 1.0, 1.5),
                WordTiming("two", 1.5, 3.0),
            ),
        )

        moved = move_block(timing, delta=0.75, media_duration=10.0)

        self.assertEqual((moved.start_time, moved.end_time), (1.75, 3.75))
        self.assertEqual(
            [(wt.start_time, wt.end_time) for wt in moved.word_timings],
            [(1.75, 2.25), (2.25, 3.75)],
        )
        self.assertEqual((timing.start_time, timing.end_time), (1.0, 3.0))

    def test_timing_repairs_preserve_word_scores(self) -> None:
        timing = BlockTiming(
            0.0,
            2.0,
            (
                WordTiming("one", 0.0, 1.2, score=0.4),
                WordTiming("two", 1.0, 2.0, score=0.9),
            ),
        )

        repaired = fit_word_timings(
            timing.word_timings,
            start=0.0,
            end=2.0,
        )

        self.assertEqual([word.score for word in repaired], [0.4, 0.9])

    def test_move_block_clamps_at_zero(self) -> None:
        timing = BlockTiming(2.0, 4.0)

        moved = move_block(timing, delta=-10.0, media_duration=10.0)

        self.assertEqual(moved.start_time, 0.0)
        self.assertEqual(moved.end_time, 2.0)

    def test_move_block_clamps_at_media_end(self) -> None:
        timing = BlockTiming(2.0, 4.0)

        moved = move_block(timing, delta=10.0, media_duration=5.0)

        self.assertEqual(moved.start_time, 3.0)
        self.assertEqual(moved.end_time, 5.0)

    def test_resize_start_enforces_min_duration(self) -> None:
        timing = BlockTiming(0.5, 2.0)

        resized = resize_block_start(
            timing, new_start=1.95, media_duration=10.0
        )

        self.assertEqual(resized.start_time, 1.9)
        self.assertEqual(resized.end_time, 2.0)
        self.assertAlmostEqual(resized.duration(), MIN_BLOCK_DURATION)

    def test_resize_end_refits_words_inside_span(self) -> None:
        timing = BlockTiming(
            0.0,
            3.0,
            (
                WordTiming("one", -1.0, 1.0),
                WordTiming("two", 2.0, 4.0),
            ),
        )

        resized = resize_block_end(timing, new_end=1.5, media_duration=10.0)

        self.assertTrue(
            all(
                resized.start_time <= wt.start_time < wt.end_time <= resized.end_time
                for wt in resized.word_timings
            )
        )

    def test_resize_does_not_scale_words(self) -> None:
        timing = BlockTiming(
            0.0,
            2.0,
            (
                WordTiming("one", 0.2, 0.5),
                WordTiming("two", 0.8, 1.2),
            ),
        )

        resized = resize_block_end(timing, new_end=3.0, media_duration=10.0)

        self.assertEqual(
            [(wt.start_time, wt.end_time) for wt in resized.word_timings],
            [(0.2, 0.5), (0.8, 1.2)],
        )

    def test_place_block_makes_positioned(self) -> None:
        placed = place_block(at=2.0, media_duration=10.0)

        self.assertTrue(placed.is_positioned())
        self.assertEqual(placed.duration(), DEFAULT_PLACE_DURATION)

    def test_place_block_near_media_end_shrinks_or_shifts(self) -> None:
        placed = place_block(at=9.95, media_duration=10.0)

        self.assertLessEqual(placed.end_time, 10.0)
        self.assertGreater(placed.end_time, placed.start_time)
        self.assertAlmostEqual(placed.duration(), MIN_BLOCK_DURATION)

    def test_place_block_respects_max_end(self) -> None:
        placed = place_block(at=1.0, media_duration=10.0, max_end=2.0)

        self.assertLessEqual(placed.end_time, 2.0)
        self.assertGreater(placed.end_time, placed.start_time)

    def test_clear_timing_empties_words(self) -> None:
        cleared = clear_timing()

        self.assertFalse(cleared.is_positioned())
        self.assertEqual(cleared.word_timings, ())

    def test_fit_word_timings_splits_overlaps_at_midpoint(self) -> None:
        timings = (
            WordTiming("one", 0.0, 1.0),
            WordTiming("two", 0.5, 1.5),
            WordTiming("three", 1.0, 2.0),
        )

        fitted = fit_word_timings(timings, start=0.0, end=2.0)

        self.assertEqual(
            [(wt.start_time, wt.end_time) for wt in fitted],
            [(0.0, 0.75), (0.75, 1.375), (1.375, 2.0)],
        )

    def test_fit_word_timings_enforces_min_word_duration(self) -> None:
        fitted = fit_word_timings(
            (WordTiming("one", 1.99, 1.995),),
            start=0.0,
            end=2.0,
        )

        self.assertGreaterEqual(
            fitted[0].end_time - fitted[0].start_time,
            MIN_WORD_DURATION,
        )
        self.assertLessEqual(fitted[0].end_time, 2.0)

    def test_distribute_words_evenly_covers_span(self) -> None:
        distributed = distribute_words_evenly(
            ("one", "two", "three"), start=1.0, end=4.0
        )

        self.assertEqual(distributed[0].start_time, 1.0)
        self.assertEqual(distributed[-1].end_time, 4.0)
        self.assertEqual(distributed[0].end_time, distributed[1].start_time)
        self.assertEqual(distributed[1].end_time, distributed[2].start_time)

    def test_validate_rejects_word_count_mismatch(self) -> None:
        timing = BlockTiming(0.0, 2.0, (WordTiming("one", 0.0, 1.0),))

        valid, reason = validate_block_timing(timing, words=("one", "two"))

        self.assertFalse(valid)
        self.assertIsNotNone(reason)

    def test_validate_rejects_word_outside_block(self) -> None:
        timing = BlockTiming(0.0, 2.0, (WordTiming("one", 1.0, 3.0),))

        valid, reason = validate_block_timing(timing, words=("one",))

        self.assertFalse(valid)
        self.assertEqual(reason, "Word timing is outside block span")

    def test_validate_rejects_unordered_words(self) -> None:
        timing = BlockTiming(
            0.0,
            2.0,
            (
                WordTiming("one", 0.5, 0.8),
                WordTiming("two", 0.2, 0.4),
            ),
        )

        valid, reason = validate_block_timing(
            timing, words=("one", "two")
        )

        self.assertFalse(valid)
        self.assertEqual(reason, "Word timings are not ordered")

    def test_validate_accepts_empty_word_timings(self) -> None:
        valid, reason = validate_block_timing(
            BlockTiming(0.0, 1.0), words=("one", "two")
        )

        self.assertTrue(valid)
        self.assertIsNone(reason)

    def test_apply_timing_writes_words_into_model(self) -> None:
        model = LyricsModel()
        block = model.add_block("one two")
        timing = BlockTiming(
            1.0,
            3.0,
            (
                WordTiming("one", 1.0, 2.0),
                WordTiming("two", 2.0, 3.0),
            ),
        )

        self.assertTrue(apply_timing(model, block.id, timing))
        self.assertEqual(timing_from_block(block), timing)
        self.assertEqual(block.text, "one two")


if __name__ == "__main__":
    unittest.main()
