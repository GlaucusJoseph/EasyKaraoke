"""Tests for UI time formatting helpers."""

import unittest

from src.utils.time_format import format_time, format_time_timeline


class TestFormatTime(unittest.TestCase):
    def test_mmss(self):
        self.assertEqual(format_time(0), "00:00")
        self.assertEqual(format_time(65), "01:05")
        self.assertEqual(format_time(5.9), "00:05")

    def test_timeline_style(self):
        self.assertEqual(format_time_timeline(0), "00:00:000")
        self.assertEqual(format_time_timeline(65.123), "01:05:123")


if __name__ == "__main__":
    unittest.main()
