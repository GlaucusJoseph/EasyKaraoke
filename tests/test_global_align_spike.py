"""Pure helper tests for the global forced-alignment spike."""

from __future__ import annotations

import unittest

import torch

from build_tools.auto_sync_spike.run_global_align_spike import (
    build_target_sequence,
    extract_token_spans,
)
from src.models import LyricsModel


class TestGlobalAlignHelpers(unittest.TestCase):
    def test_target_sequence_inserts_wildcards_and_tracks_words(self):
        model = LyricsModel()
        model.add_block("Hola mundo")
        model.add_block("Adiós")

        targets, metadata = build_target_sequence(
            model.get_blocks(),
            {"h": 1, "o": 2, "l": 3, "a": 4, "|": 5, "m": 6, "u": 7, "n": 8, "d": 9},
            wildcard_id=10,
        )

        self.assertEqual(targets.shape[0], 1)
        self.assertEqual(targets[0, 0].item(), 10)
        self.assertEqual(targets[0, -1].item(), 10)
        lyric_metadata = [item for item in metadata if item["kind"] == "lyric"]
        self.assertEqual(lyric_metadata[0]["word_index"], 0)
        self.assertEqual(lyric_metadata[5]["word_index"], 1)

    def test_target_never_contains_blank_label(self):
        model = LyricsModel()
        model.add_block("A")

        targets, _ = build_target_sequence(
            model.get_blocks(),
            {"a": 0},
            wildcard_id=3,
            blank_id=0,
        )

        self.assertNotIn(0, targets[0].tolist())

    def test_extracts_sequential_repeated_target_spans(self):
        labels = torch.tensor([0, 1, 1, 0, 2, 2, 0])
        scores = torch.zeros(7)
        targets = torch.tensor([1, 2])

        spans = extract_token_spans(labels, scores, targets)

        self.assertEqual(
            [(span["frame_start"], span["frame_end"]) for span in spans],
            [(1, 3), (4, 6)],
        )


if __name__ == "__main__":
    unittest.main()
