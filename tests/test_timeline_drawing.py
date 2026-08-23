"""Tests for timeline drawing helpers."""

import unittest

from src.models import LyricBlock
from src.ui.components.timeline_widget.timeline_drawing import calculate_block_rows


class TestCalculateBlockRows(unittest.TestCase):
    """Unit tests for calculate_block_rows."""

    def test_empty(self):
        self.assertEqual(calculate_block_rows([]), {})

    def test_non_overlapping_same_row(self):
        a = LyricBlock(id=1, text="a", start_time=0.0, end_time=1.0)
        b = LyricBlock(id=2, text="b", start_time=1.0, end_time=2.0)
        rows = calculate_block_rows([a, b])
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0], [a, b])

    def test_overlapping_split_rows(self):
        a = LyricBlock(id=1, text="a", start_time=0.0, end_time=2.0)
        b = LyricBlock(id=2, text="b", start_time=1.0, end_time=3.0)
        rows = calculate_block_rows([a, b])
        self.assertEqual(len(rows), 2)
        self.assertEqual(rows[0], [a])
        self.assertEqual(rows[1], [b])


if __name__ == "__main__":
    unittest.main()
