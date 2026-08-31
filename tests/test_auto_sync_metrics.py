"""Structural metrics for Auto-sync evaluation fixtures."""

from __future__ import annotations

import unittest
from types import SimpleNamespace

from build_tools.auto_sync_spike.metrics import (
    mae_ms,
    nested_reference_indices,
    order_metrics,
    phrase_onset_pairs_for_indices,
    span_order_metrics,
)


def _block(start: float, end: float, words: list[tuple[float, float]] = ()):
    return SimpleNamespace(
        start_time=start,
        end_time=end,
        word_timings=[
            SimpleNamespace(start_time=word_start, end_time=word_end)
            for word_start, word_end in words
        ],
        is_positioned=lambda: end > start,
    )


class TestOrderMetrics(unittest.TestCase):
    def test_span_metrics_accept_segment_dicts(self):
        metrics = span_order_metrics(
            [
                {"start": 0.0, "end": 2.0},
                {"start": 1.0, "end": 3.0},
            ]
        )

        self.assertEqual(metrics["monotonicity_violations"], 0)
        self.assertEqual(metrics["nesting_count"], 0)
        self.assertEqual(metrics["overlap_count"], 1)
        self.assertEqual(metrics["overlap_seconds"], 1.0)

    def test_ordered_non_overlapping_blocks(self):
        metrics = order_metrics(
            [
                _block(1.0, 2.0, [(1.1, 1.4)]),
                _block(2.2, 3.0, [(2.3, 2.9)]),
            ]
        )

        self.assertEqual(metrics["monotonicity_violations"], 0)
        self.assertEqual(metrics["nesting_count"], 0)
        self.assertEqual(metrics["overlap_count"], 0)
        self.assertEqual(metrics["overlap_seconds"], 0.0)
        self.assertEqual(metrics["max_word_duration"], 0.6)

    def test_detects_inversion_nesting_and_neighbor_overlap(self):
        metrics = order_metrics(
            [
                _block(10.0, 14.0),
                _block(12.5, 13.8),
                _block(11.0, 15.0),
            ]
        )

        self.assertEqual(metrics["monotonicity_violations"], 1)
        self.assertEqual(metrics["nesting_count"], 2)
        self.assertEqual(metrics["overlap_count"], 2)
        self.assertAlmostEqual(metrics["overlap_seconds"], 2.6)

    def test_ignores_unpositioned_blocks(self):
        metrics = order_metrics(
            [
                _block(0.0, 0.0),
                _block(1.0, 2.0),
                _block(0.0, 0.0),
            ]
        )

        self.assertEqual(metrics["blocks_positioned_for_order"], 1)
        self.assertEqual(metrics["monotonicity_violations"], 0)
        self.assertIsNone(metrics["max_word_duration"])

    def test_nested_reference_indices_and_interior_mae(self):
        references = [
            {"ref_start": 10.51, "ref_end": 14.22},
            {"ref_start": 12.58, "ref_end": 13.84},
            {"ref_start": 15.29, "ref_end": 16.70},
            {"ref_start": 231.18, "ref_end": 234.0},
        ]
        self.assertEqual(nested_reference_indices(references), [1])

        predicted = [
            _block(10.51, 14.22),
            _block(14.22, 15.0),
            _block(15.4, 16.7),
            _block(231.18, 234.0),
        ]
        interior = phrase_onset_pairs_for_indices(predicted, references, [1, 2])
        clean = phrase_onset_pairs_for_indices(predicted, references, [2])
        self.assertAlmostEqual(mae_ms(interior), 875.0, places=1)
        self.assertAlmostEqual(mae_ms(clean), 110.0, places=1)


if __name__ == "__main__":
    unittest.main()
