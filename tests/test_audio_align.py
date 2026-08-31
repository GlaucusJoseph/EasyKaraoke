"""Tests for the pure vocals-stem clock estimator."""

from __future__ import annotations

import unittest

import numpy as np

from src.core.alignment.audio_align import estimate_stem_offset


class TestStemOffset(unittest.TestCase):
    def test_aligned_signals_have_zero_offset(self):
        rng = np.random.default_rng(42)
        mix = rng.normal(size=4000).astype(np.float32)

        offset, confidence = estimate_stem_offset(mix, mix.copy(), 1000)

        self.assertAlmostEqual(offset, 0.0)
        self.assertGreater(confidence, 0.99)

    def test_positive_offset_means_vocals_are_delayed(self):
        rng = np.random.default_rng(42)
        mix = rng.normal(size=4000).astype(np.float32)
        shift_samples = 400
        vocals = np.concatenate(
            [np.zeros(shift_samples, dtype=np.float32), mix[:-shift_samples]]
        )

        offset, confidence = estimate_stem_offset(mix, vocals, 1000)

        self.assertAlmostEqual(offset, 0.4, places=2)
        self.assertGreater(confidence, 0.9)

    def test_empty_signal_is_not_reliable(self):
        offset, confidence = estimate_stem_offset(
            np.zeros(0, dtype=np.float32),
            np.zeros(0, dtype=np.float32),
            1000,
        )

        self.assertIsNone(offset)
        self.assertEqual(confidence, 0.0)


if __name__ == "__main__":
    unittest.main()
