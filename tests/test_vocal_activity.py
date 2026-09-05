"""Tests for pure vocal activity detection (Ring A)."""

from __future__ import annotations

import unittest

import numpy as np

from src.core.alignment.vocal_activity import (
    DEFAULT_MIN_SILENCE_DURATION_S,
    DEFAULT_MIN_SPEECH_DURATION_S,
    detect_vocal_activity,
    find_unmatched_activity_intervals,
    total_vocal_activity_duration,
)


def _generate_sine(
    duration_s: float,
    freq: float = 440.0,
    amplitude: float = 0.5,
    sr: int = 16000,
) -> np.ndarray:
    t = np.linspace(0.0, duration_s, int(sr * duration_s), endpoint=False, dtype=np.float32)
    return amplitude * np.sin(2.0 * np.pi * freq * t)


def _generate_silence(duration_s: float, sr: int = 16000) -> np.ndarray:
    return np.zeros(int(sr * duration_s), dtype=np.float32)


class TestVocalActivityDetection(unittest.TestCase):
    def test_vocal_activity_module_is_pure(self):
        """Vocal activity module must not import torch or align backends."""
        import os
        import subprocess
        import sys
        from pathlib import Path

        repo_root = Path(__file__).resolve().parents[1]
        env = os.environ.copy()
        env["PYTHONPATH"] = os.pathsep.join([str(repo_root), env.get("PYTHONPATH", "")])
        blocked = ("torch", "torchaudio", "whisperx", "transformers")
        script = (
            "import sys\n"
            "import src.core.alignment.vocal_activity\n"
            f"blocked = [m for m in {blocked!r} if m in sys.modules]\n"
            "raise SystemExit('blocked:' + ','.join(blocked) if blocked else 0)\n"
        )
        res = subprocess.run(
            [sys.executable, "-c", script],
            cwd=str(repo_root),
            env=env,
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(
            res.returncode,
            0,
            f"src.core.alignment.vocal_activity pulled blocked deps: {res.stdout}{res.stderr}",
        )

    def test_silence_only_returns_no_intervals(self):
        """Pure silence (zeros) must return an empty list of intervals."""
        sr = 16000
        silence = _generate_silence(4.0, sr=sr)
        intervals = detect_vocal_activity(silence, sr)
        self.assertEqual(intervals, [])

        # Low-level noise below floor should also return empty
        tiny_noise = np.random.default_rng(42).normal(0.0, 1e-6, size=sr * 2).astype(np.float32)
        intervals_noise = detect_vocal_activity(tiny_noise, sr)
        self.assertEqual(intervals_noise, [])

    def test_detects_known_activity_regions_in_synthetic_signal(self):
        """Signal with known active tone regions is detected within tolerance."""
        sr = 16000
        # 1.0s silence, 2.0s tone, 1.0s silence, 2.5s tone, 1.0s silence
        # Total: 7.5s
        # Active regions: [1.0, 3.0] and [4.0, 6.5]
        signal = np.concatenate(
            [
                _generate_silence(1.0, sr=sr),
                _generate_sine(2.0, freq=440.0, amplitude=0.4, sr=sr),
                _generate_silence(1.0, sr=sr),
                _generate_sine(2.5, freq=330.0, amplitude=0.5, sr=sr),
                _generate_silence(1.0, sr=sr),
            ]
        )

        intervals = detect_vocal_activity(signal, sr)
        self.assertEqual(len(intervals), 2)

        # Region 1: expected ~1.0 to ~3.0 (tolerance 0.05s)
        self.assertAlmostEqual(intervals[0][0], 1.0, delta=0.05)
        self.assertAlmostEqual(intervals[0][1], 3.0, delta=0.05)

        # Region 2: expected ~4.0 to ~6.5 (tolerance 0.05s)
        self.assertAlmostEqual(intervals[1][0], 4.0, delta=0.05)
        self.assertAlmostEqual(intervals[1][1], 6.5, delta=0.05)

    def test_short_gaps_are_closed_and_short_blips_dropped(self):
        """Gaps shorter than min_silence are closed; blips shorter than min_speech are dropped."""
        sr = 16000
        # Case A: Two tones of 0.8s separated by a 0.1s gap (< default min_silence 0.25s)
        # Should be merged into one single continuous interval of ~1.7s
        signal_gap = np.concatenate(
            [
                _generate_silence(0.5, sr=sr),
                _generate_sine(0.8, amplitude=0.5, sr=sr),
                _generate_silence(0.1, sr=sr),  # 0.1s gap < 0.25s
                _generate_sine(0.8, amplitude=0.5, sr=sr),
                _generate_silence(0.5, sr=sr),
            ]
        )
        intervals_gap = detect_vocal_activity(
            signal_gap,
            sr,
            min_silence_duration_s=DEFAULT_MIN_SILENCE_DURATION_S,
        )
        self.assertEqual(len(intervals_gap), 1)
        self.assertAlmostEqual(intervals_gap[0][0], 0.5, delta=0.05)
        self.assertAlmostEqual(intervals_gap[0][1], 2.2, delta=0.05)

        # Case B: An isolated blip of 0.05s (< default min_speech 0.15s)
        # surrounded by silence should be dropped
        signal_blip = np.concatenate(
            [
                _generate_silence(1.0, sr=sr),
                _generate_sine(0.05, amplitude=0.5, sr=sr),  # 0.05s blip
                _generate_silence(1.0, sr=sr),
            ]
        )
        intervals_blip = detect_vocal_activity(
            signal_blip,
            sr,
            min_speech_duration_s=DEFAULT_MIN_SPEECH_DURATION_S,
        )
        self.assertEqual(intervals_blip, [])

    def test_activity_is_scale_invariant(self):
        """Multiplying waveform by 0.1 or 0.02 does not change detected intervals."""
        sr = 16000
        signal = np.concatenate(
            [
                _generate_silence(0.8, sr=sr),
                _generate_sine(1.5, freq=500.0, amplitude=0.6, sr=sr),
                _generate_silence(0.8, sr=sr),
                _generate_sine(1.2, freq=600.0, amplitude=0.4, sr=sr),
                _generate_silence(0.8, sr=sr),
            ]
        )

        intervals_orig = detect_vocal_activity(signal, sr)
        intervals_scaled_01 = detect_vocal_activity(signal * 0.1, sr)
        intervals_scaled_02 = detect_vocal_activity(signal * 0.02, sr)

        self.assertEqual(intervals_orig, intervals_scaled_01)
        self.assertEqual(intervals_orig, intervals_scaled_02)

    def test_total_vocal_activity_duration(self):
        """Calculates total duration across intervals accurately."""
        intervals = [(1.0, 3.25), (4.5, 6.0), (8.0, 9.5)]
        # (3.25 - 1.0) = 2.25, (6.0 - 4.5) = 1.5, (9.5 - 8.0) = 1.5 => 5.25
        self.assertAlmostEqual(total_vocal_activity_duration(intervals), 5.25, places=3)
        self.assertEqual(total_vocal_activity_duration([]), 0.0)

    def test_unmatched_activity_intervals_detection(self):
        """Unmatched activity regions are identified when not covered by lyric blocks."""
        vocal_intervals = [(2.0, 6.0), (10.0, 15.0), (20.0, 24.0)]
        # Lyric blocks cover [2.0, 5.8] (well covered) and [20.0, 24.0] (covered)
        # [10.0, 15.0] is singing without lyrics!
        block_spans = [(2.0, 5.8), (20.0, 24.0)]

        unmatched = find_unmatched_activity_intervals(
            vocal_intervals,
            block_spans,
            min_unmatched_duration_s=1.0,
        )
        self.assertEqual(len(unmatched), 1)
        self.assertEqual(unmatched[0], (10.0, 15.0))


if __name__ == "__main__":
    unittest.main()
