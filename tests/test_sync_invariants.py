"""Unit tests for Auto-sync structural invariants."""

from __future__ import annotations

import unittest

from src.core.sync_invariants import (
    clamp_suspicious_durations,
    enforce_monotonic,
    verify_duration_limits,
    verify_identity_mapping,
    verify_monotonic,
    verify_no_nesting,
)
from src.models import LyricsModel, WordTiming


class TestSyncInvariants(unittest.TestCase):
    def _model(self, *spans: tuple[float, float]) -> LyricsModel:
        model = LyricsModel()
        for index, (start, end) in enumerate(spans):
            model.add_block(chr(65 + index), start, end)
        return model

    def test_ordered_blocks_have_no_violations(self):
        blocks = self._model((1.0, 2.0), (2.0, 3.0))

        self.assertEqual(verify_monotonic(blocks.get_blocks()), [])
        self.assertEqual(verify_no_nesting(blocks.get_blocks()), [])

    def test_detects_inverted_starts(self):
        blocks = self._model((3.0, 4.0), (1.0, 2.0))

        violations = verify_monotonic(blocks.get_blocks())

        self.assertEqual([violation.code for violation in violations], ["monotonicity"])
        self.assertEqual(violations[0].block_id, 2)

    def test_detects_nested_and_partial_overlap_separately(self):
        blocks = self._model((1.0, 5.0), (2.0, 3.0), (4.0, 6.0))

        nesting = verify_no_nesting(blocks.get_blocks())
        monotonic = verify_monotonic(blocks.get_blocks())

        self.assertEqual(len(nesting), 1)
        self.assertEqual(monotonic, [])

    def test_identity_requires_exact_unique_ids(self):
        blocks = self._model((1.0, 2.0), (2.0, 3.0))

        self.assertTrue(
            verify_identity_mapping(
                blocks.get_blocks(),
                [{"_block_id": 1}, {"_block_id": 2}],
            )
        )
        self.assertFalse(
            verify_identity_mapping(
                blocks.get_blocks(),
                [{"_block_id": 1}, {"_block_id": 1}],
            )
        )
        self.assertFalse(
            verify_identity_mapping(
                blocks.get_blocks(),
                [{"_block_id": 1}],
            )
        )

    def test_enforce_monotonic_shifts_later_block_and_words(self):
        blocks = self._model((1.0, 4.0), (2.0, 3.0))
        blocks.get_blocks()[1].word_timings = [WordTiming("B", 2.1, 2.5)]

        adjusted = enforce_monotonic(blocks.get_blocks())

        self.assertEqual(adjusted, [2])
        self.assertEqual((blocks.get_blocks()[1].start_time, blocks.get_blocks()[1].end_time), (4.0, 5.0))
        self.assertEqual(
            (blocks.get_blocks()[1].word_timings[0].start_time, blocks.get_blocks()[1].word_timings[0].end_time),
            (4.1, 4.5),
        )

    def test_duration_limit_is_reported_and_clamped(self):
        blocks = self._model((1.0, 3.0))
        blocks.get_blocks()[0].word_timings = [WordTiming("A", 1.0, 3.0)]

        violations = verify_duration_limits(
            blocks.get_blocks(), max_word_duration=1.0
        )
        suspicious = clamp_suspicious_durations(
            blocks.get_blocks(), max_word_duration=1.0
        )

        self.assertEqual(len(violations), 1)
        self.assertEqual(violations[0].code, "word_duration_limit")
        self.assertEqual(violations[0].word_index, 0)
        self.assertEqual(suspicious, [1])
        self.assertEqual(blocks.get_blocks()[0].word_timings[0].end_time, 2.0)


if __name__ == "__main__":
    unittest.main()
