"""Pure helper tests for the global forced-alignment spike."""

from __future__ import annotations

import unittest

import numpy as np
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


class TestGlobalAlignAnchorCuts(unittest.TestCase):
    def test_first_last_cuts_and_interior_window(self):
        from build_tools.auto_sync_spike.run_global_align_spike import (
            first_last_anchor_cuts,
            merge_span_segments,
            resolve_alignment_spans,
        )

        reference = [
            {"ref_start": 10.51, "ref_end": 14.22},
            {"ref_start": 12.58, "ref_end": 13.84},
            {"ref_start": 15.29, "ref_end": 16.70},
            {"ref_start": 231.18, "ref_end": 234.0},
        ]
        cuts = first_last_anchor_cuts(reference)
        self.assertEqual(cuts[0].index, 0)
        self.assertEqual(cuts[1].index, 3)
        spans = resolve_alignment_spans(4, cuts, duration=240.0)
        kinds = [span["kind"] for span in spans]
        self.assertEqual(kinds, ["frozen", "align", "frozen"])
        self.assertEqual(spans[1]["block_indices"], [1, 2])
        self.assertAlmostEqual(spans[1]["start"], 14.22)
        self.assertAlmostEqual(spans[1]["end"], 231.18)

        model = LyricsModel()
        for text in ("A", "B", "C", "D"):
            model.add_block(text)
        merged = merge_span_segments(
            model.get_blocks(),
            spans,
            {
                1: [
                    {
                        "_block_id": 2,
                        "text": "B",
                        "start": 14.5,
                        "end": 15.0,
                        "words": [],
                    },
                    {
                        "_block_id": 3,
                        "text": "C",
                        "start": 15.5,
                        "end": 16.0,
                        "words": [],
                    },
                ]
            },
        )
        self.assertEqual(merged[0]["start"], 10.51)
        self.assertEqual(merged[0]["end"], 14.22)
        self.assertTrue(merged[0]["frozen"])
        self.assertEqual(merged[1]["start"], 14.5)
        self.assertEqual(merged[-1]["start"], 231.18)
        self.assertTrue(merged[-1]["frozen"])

    def test_rejects_inverted_first_last_anchors(self):
        from build_tools.auto_sync_spike.run_global_align_spike import (
            first_last_anchor_cuts,
        )

        with self.assertRaises(ValueError):
            first_last_anchor_cuts(
                [
                    {"ref_start": 10.0, "ref_end": 20.0},
                    {"ref_start": 12.0, "ref_end": 14.0},
                ]
            )

    def test_slice_emissions_keeps_absolute_times(self):
        from build_tools.auto_sync_spike.run_global_align_spike import slice_emissions

        emissions = torch.arange(6, dtype=torch.float32).unsqueeze(-1)
        frame_times = np.array([0.0, 1.0, 2.0, 3.0, 4.0, 5.0])
        sliced, times = slice_emissions(emissions, frame_times, 2.0, 4.0)
        self.assertEqual(sliced.shape[0], 2)
        np.testing.assert_array_equal(times, np.array([2.0, 3.0]))


if __name__ == "__main__":
    unittest.main()
