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


class TestHeldSyllableAbsorbsResize(unittest.TestCase):
    def _word(self):
        from src.models import SyllableTiming

        bounds = [0.0, 0.15, 0.3, 0.45, 0.6, 0.75, 3.5]  # final "i" held ~2.75s
        texts = ["ko", "wa", "sa", "se", "na", "i"]
        return [SyllableTiming(texts[i], bounds[i], bounds[i + 1]) for i in range(6)]

    def test_trimming_a_held_word_keeps_the_sung_syllables_pace(self) -> None:
        from src.core.timing_ops import _rescale_syllables

        out = _rescale_syllables(self._word(), 0.0, 1.0)
        for s in out[:-1]:
            self.assertAlmostEqual(s.end_time - s.start_time, 0.15)
        self.assertAlmostEqual(out[-1].start_time, 0.75)
        self.assertAlmostEqual(out[-1].end_time, 1.0)

    def test_extending_a_held_word_lengthens_only_the_held_syllable(self) -> None:
        from src.core.timing_ops import _rescale_syllables

        out = _rescale_syllables(self._word(), 0.0, 4.5)
        self.assertAlmostEqual(out[-1].start_time, 0.75)
        self.assertAlmostEqual(out[-1].end_time, 4.5)

    def test_trimming_below_the_held_note_shares_the_rest_proportionally(self) -> None:
        from src.core.timing_ops import _rescale_syllables

        out = _rescale_syllables(self._word(), 0.0, 0.45)
        self.assertAlmostEqual(out[-1].end_time, 0.45)
        durations = [s.end_time - s.start_time for s in out]
        for d in durations:
            self.assertAlmostEqual(d, 0.075)


class TestMoveBlockKeepsSyllables(unittest.TestCase):
    def test_moving_a_block_shifts_its_syllables(self) -> None:
        from src.core.timing_ops import BlockTiming, move_block
        from src.models import SyllableTiming

        word = WordTiming(
            "kami", 1.0, 2.0,
            syllables=[SyllableTiming("ka", 1.0, 1.4), SyllableTiming("mi", 1.4, 2.0)],
        )
        moved = move_block(BlockTiming(1.0, 2.0, (word,)), delta=0.5, media_duration=10.0)
        syllables = moved.word_timings[0].syllables
        self.assertEqual([s.text for s in syllables], ["ka", "mi"])
        self.assertAlmostEqual(syllables[0].start_time, 1.5)
        self.assertAlmostEqual(syllables[1].start_time, 1.9)
        self.assertAlmostEqual(syllables[1].end_time, 2.5)


class TestCompressedSyllablesAreSpread(unittest.TestCase):
    def _syllables(self, bounds, texts):
        from src.models import SyllableTiming

        return [SyllableTiming(texts[i], bounds[i], bounds[i + 1]) for i in range(len(texts))]

    def test_squeezed_syllables_before_a_held_note_get_a_singable_length(self) -> None:
        from src.core.timing_ops import SPREAD_SYLLABLE_S, _rescale_syllables

        # RESISTANCE "utae": the aligner gave u:0.02 ta:0.04 e:1.65.
        syl = self._syllables([154.70, 154.72, 154.76, 156.41], ["u", "ta", "e"])
        out = _rescale_syllables(syl, 154.70, 156.41)
        self.assertAlmostEqual(out[0].end_time - out[0].start_time, SPREAD_SYLLABLE_S)
        self.assertAlmostEqual(out[1].end_time - out[1].start_time, SPREAD_SYLLABLE_S)
        self.assertAlmostEqual(out[2].start_time, 154.70 + 2 * SPREAD_SYLLABLE_S)
        self.assertAlmostEqual(out[2].end_time, 156.41)

    def test_a_short_word_is_shared_evenly_instead(self) -> None:
        from src.core.timing_ops import _rescale_syllables

        syl = self._syllables([1.0, 1.04, 1.28], ["ko", "no"])
        out = _rescale_syllables(syl, 1.0, 1.28)
        for s in out:
            self.assertAlmostEqual(s.end_time - s.start_time, 0.14)

    def test_singable_syllables_are_left_alone(self) -> None:
        from src.core.timing_ops import _rescale_syllables

        syl = self._syllables([0.0, 0.08, 0.2, 0.9], ["ka", "mi", "sa"])
        out = _rescale_syllables(syl, 0.0, 0.9)
        for got, want in zip(out, syl):
            self.assertAlmostEqual(got.start_time, want.start_time)
            self.assertAlmostEqual(got.end_time, want.end_time)

    def test_auto_sync_output_is_spread_too(self) -> None:
        from src.core.timing_ops import fit_word_timings

        word = WordTiming(
            "utae", 0.0, 1.71,
            syllables=self._syllables([0.0, 0.02, 0.06, 1.71], ["u", "ta", "e"]),
        )
        (fitted,) = fit_word_timings((word,), start=0.0, end=1.71)
        self.assertGreaterEqual(
            min(s.end_time - s.start_time for s in fitted.syllables), 0.149
        )
