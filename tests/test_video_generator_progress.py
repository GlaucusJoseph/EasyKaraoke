"""Unit tests for VideoGenerator progress helpers (Fase 11.A)."""

import unittest

from src.core.video_generator import VideoGenerator


class TestLerpProgress(unittest.TestCase):
    def test_endpoints(self):
        self.assertAlmostEqual(VideoGenerator._lerp_progress(0.0, 0.05, 0.70), 0.05)
        self.assertAlmostEqual(VideoGenerator._lerp_progress(1.0, 0.05, 0.70), 0.70)

    def test_midpoint(self):
        self.assertAlmostEqual(VideoGenerator._lerp_progress(0.5, 0.70, 0.99), 0.845)

    def test_clamps_local(self):
        self.assertAlmostEqual(VideoGenerator._lerp_progress(-1.0, 0.1, 0.9), 0.1)
        self.assertAlmostEqual(VideoGenerator._lerp_progress(2.0, 0.1, 0.9), 0.9)


if __name__ == "__main__":
    unittest.main()
