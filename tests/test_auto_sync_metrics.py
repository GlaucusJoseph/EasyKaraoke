"""Structural metrics for Auto-sync evaluation fixtures."""

from __future__ import annotations

import unittest
from types import SimpleNamespace

from build_tools.auto_sync_compare import classify_change, render_comparison_table
from build_tools.auto_sync_spike.metrics import (
    GT_1S_MS,
    GT_2S_MS,
    linear_percentile,
    mae_ms,
    nested_reference_indices,
    order_metrics,
    phrase_onset_pairs_for_indices,
    span_order_metrics,
    summarize_run,
    tail_count,
    word_boundary_pairs,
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

    def test_word_boundary_metrics_and_confidence_are_reported(self):
        predicted = [
            _block(0.0, 2.0, [(0.1, 0.6), (0.7, 1.9)]),
        ]
        reference = [
            {
                "ref_start": 0.0,
                "ref_end": 2.0,
                "ref_words": [
                    {"start": 0.0, "end": 0.5},
                    {"start": 0.5, "end": 2.0},
                ],
            }
        ]

        boundaries = word_boundary_pairs(predicted, reference)
        self.assertEqual(boundaries, [(0.6, 0.5), (1.9, 2.0)])

        report = summarize_run(
            engine="test",
            model_name="mock",
            language="es",
            wall_clock_s=0.1,
            predicted_blocks=predicted,
            reference_blocks=reference,
            extra={
                "quality_report": {
                    "mean_word_confidence": 0.75,
                    "low_conf_word_count": 1,
                }
            },
        )
        self.assertAlmostEqual(report["word_boundary_mae_ms"], 100.0)
        self.assertEqual(report["word_boundary_pairs_n"], 2)
        self.assertEqual(report["mean_word_confidence"], 0.75)
        self.assertEqual(report["low_conf_word_count"], 1)

    def test_confidence_metrics_are_placeholders_without_quality_report(self):
        report = summarize_run(
            engine="test",
            model_name="mock",
            language="es",
            wall_clock_s=0.1,
            predicted_blocks=[],
            reference_blocks=[],
        )
        self.assertIsNone(report["mean_word_confidence"])
        self.assertIsNone(report["low_conf_word_count"])


class TestTailMetrics(unittest.TestCase):
    def test_percentiles_from_known_error_distribution(self):
        # Linear interpolation: p = q * (n-1) / 100, lerp between neighbors.
        values = [float(i * 10) for i in range(11)]  # 0, 10, ..., 100
        self.assertEqual(linear_percentile(values, 90.0), 90.0)
        self.assertEqual(linear_percentile(values, 95.0), 95.0)

        predicted = [
            _block(
                0.0,
                2.0,
                [(error_ms / 1000.0, error_ms / 1000.0 + 0.05) for error_ms in values],
            )
        ]
        reference = [
            {
                "ref_start": 0.0,
                "ref_end": 2.0,
                "ref_words": [{"start": 0.0, "end": 0.05} for _ in values],
            }
        ]
        report = summarize_run(
            engine="test",
            model_name="mock",
            language="es",
            wall_clock_s=0.1,
            predicted_blocks=predicted,
            reference_blocks=reference,
        )
        self.assertEqual(report["word_onset_p90_ae_ms"], 90.0)
        self.assertEqual(report["word_onset_p95_ae_ms"], 95.0)
        self.assertEqual(report["word_boundary_p90_ae_ms"], 90.0)
        self.assertEqual(report["word_boundary_p95_ae_ms"], 95.0)

    def test_tail_counts_use_inclusive_threshold(self):
        # Contract: gt_1s / gt_2s count absolute errors >= 1000 / 2000 ms.
        self.assertEqual(GT_1S_MS, 1000.0)
        self.assertEqual(GT_2S_MS, 2000.0)
        errors = [999.0, 1000.0, 1001.0, 1999.0, 2000.0, 2001.0]
        self.assertEqual(tail_count(errors, GT_1S_MS), 5)
        self.assertEqual(tail_count(errors, GT_2S_MS), 2)

        predicted = [
            _block(
                0.0,
                12.0,
                [(error_ms / 1000.0, error_ms / 1000.0 + 1.0) for error_ms in errors],
            )
        ]
        reference = [
            {
                "ref_start": 0.0,
                "ref_end": 12.0,
                "ref_words": [{"start": 0.0, "end": 1.0} for _ in errors],
            }
        ]
        report = summarize_run(
            engine="test",
            model_name="mock",
            language="es",
            wall_clock_s=0.1,
            predicted_blocks=predicted,
            reference_blocks=reference,
        )
        self.assertEqual(report["word_onset_gt_1s_count"], 5)
        self.assertEqual(report["word_onset_gt_2s_count"], 2)
        self.assertEqual(report["word_boundary_gt_1s_count"], 5)
        self.assertEqual(report["word_boundary_gt_2s_count"], 2)

    def test_metrics_are_null_without_word_reference(self):
        predicted = [_block(0.0, 2.0)]
        reference = [{"ref_start": 0.0, "ref_end": 2.0}]
        report = summarize_run(
            engine="test",
            model_name="mock",
            language="es",
            wall_clock_s=0.1,
            predicted_blocks=predicted,
            reference_blocks=reference,
        )
        self.assertIsNone(report["word_onset_mae_ms"])
        self.assertIsNone(report["word_onset_median_ae_ms"])
        self.assertIsNone(report["word_onset_p90_ae_ms"])
        self.assertIsNone(report["word_onset_p95_ae_ms"])
        self.assertIsNone(report["word_onset_gt_1s_count"])
        self.assertIsNone(report["word_onset_gt_2s_count"])
        self.assertIsNone(report["word_boundary_mae_ms"])
        self.assertIsNone(report["word_boundary_p90_ae_ms"])
        self.assertIsNone(report["word_boundary_p95_ae_ms"])
        self.assertIsNone(report["word_boundary_gt_1s_count"])
        self.assertIsNone(report["word_boundary_gt_2s_count"])
        self.assertIsNone(report["wildcard_unit_rate"])
        self.assertIsNone(report["align_units_kind"])
        self.assertEqual(report["phrase_onset_mae_ms"], 0.0)

    def test_bimodal_distribution_separates_median_and_mae(self):
        # Eight 100 ms errors + two 5000 ms outliers: median stays low, MAE and
        # p90 show the tail that the cycle actually cares about.
        errors_ms = [100.0] * 8 + [5000.0] * 2
        predicted = [
            _block(
                0.0,
                20.0,
                [(error_ms / 1000.0, error_ms / 1000.0 + 0.05) for error_ms in errors_ms],
            )
        ]
        reference = [
            {
                "ref_start": 0.0,
                "ref_end": 20.0,
                "ref_words": [{"start": 0.0, "end": 0.05} for _ in errors_ms],
            }
        ]
        report = summarize_run(
            engine="test",
            model_name="mock",
            language="es",
            wall_clock_s=0.1,
            predicted_blocks=predicted,
            reference_blocks=reference,
        )
        self.assertEqual(report["word_onset_median_ae_ms"], 100.0)
        self.assertEqual(report["word_onset_mae_ms"], 1080.0)
        self.assertEqual(report["word_onset_p90_ae_ms"], 5000.0)
        self.assertEqual(report["word_onset_p95_ae_ms"], 5000.0)
        self.assertEqual(report["word_onset_gt_1s_count"], 2)
        self.assertEqual(report["word_onset_gt_2s_count"], 2)
        self.assertGreater(report["word_onset_mae_ms"], report["word_onset_median_ae_ms"])


class TestResultComparator(unittest.TestCase):
    def test_compare_marks_regression_and_improvement(self):
        self.assertEqual(classify_change("lower", 984.1, 400.0), "improved")
        self.assertEqual(classify_change("lower", 400.0, 984.1), "regressed")
        self.assertEqual(classify_change("higher", 0.16, 0.55), "improved")
        self.assertEqual(classify_change("higher", 0.55, 0.16), "regressed")
        self.assertEqual(classify_change("lower", 139.2, 139.2), "same")

        table = render_comparison_table(
            [
                {
                    "word_onset_mae_ms": 984.1,
                    "mean_word_confidence": 0.1589,
                    "unit_dictionary_coverage": 0.128,
                },
                {
                    "word_onset_mae_ms": 400.0,
                    "mean_word_confidence": 0.55,
                    "unit_dictionary_coverage": 0.10,
                },
            ],
            labels=["baseline", "candidate"],
        )
        self.assertIn("improved", table)
        self.assertIn("regressed", table)
        self.assertRegex(table, r"word_onset_mae_ms.*improved")
        self.assertRegex(table, r"mean_word_confidence.*improved")
        self.assertRegex(table, r"unit_dictionary_coverage.*regressed")

    def test_compare_treats_float_noise_as_same(self):
        self.assertEqual(
            classify_change("higher", 0.1588572305561826, 0.1588572043654087),
            "same",
        )
        self.assertEqual(classify_change("lower", 984.1, 984.2), "regressed")

    def test_compare_handles_missing_metric_as_na(self):
        table = render_comparison_table(
            [
                {"word_onset_mae_ms": 984.1},
                {"word_onset_mae_ms": 400.0, "word_onset_p90_ae_ms": 210.0},
            ],
            labels=["old", "new"],
        )
        self.assertIn("n/a", table)
        self.assertRegex(table, r"word_onset_p90_ae_ms.*n/a")
        self.assertRegex(table, r"word_onset_mae_ms.*improved")

    def test_compare_includes_three_engines(self):
        """Comparator cleanly tabulates 3 engines (grapheme, mms_fa, phoneme_ipa)."""
        table = render_comparison_table(
            [
                {"word_onset_mae_ms": 1200.0, "mean_word_confidence": 0.30},
                {"word_onset_mae_ms": 600.0, "mean_word_confidence": 0.50},
                {"word_onset_mae_ms": 350.0, "mean_word_confidence": 0.70},
            ],
            labels=["grapheme", "mms_fa", "phoneme_ipa"],
        )
        self.assertIn("grapheme", table)
        self.assertIn("mms_fa", table)
        self.assertIn("phoneme_ipa", table)
        self.assertIn("improved", table)


if __name__ == "__main__":
    unittest.main()
