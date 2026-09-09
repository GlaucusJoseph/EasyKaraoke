"""Tests for build_tools/corpus_analyze.py (corpus correction metrics)."""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from build_tools.corpus_analyze import analyze_corpus, render_summary


class TestCorpusAnalyze(unittest.TestCase):
    def test_correction_rate_and_summary_without_sync_report(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            song = root / "DemoSong"
            song.mkdir()
            (song / "project.json").write_text(
                json.dumps(
                    {
                        "name": "DemoSong",
                        "blocks": [
                            {
                                "text": "Yeah",
                                "start_time": 1.0,
                                "end_time": 2.0,
                                "timing_source": "manual",
                                "word_timings": [
                                    {
                                        "word": "Yeah",
                                        "start_time": 1.0,
                                        "end_time": 2.0,
                                        "score": 0.2,
                                    }
                                ],
                            },
                            {
                                "text": "Auto",
                                "start_time": 2.0,
                                "end_time": 3.0,
                                "timing_source": "auto",
                                "word_timings": [
                                    {
                                        "word": "Auto",
                                        "start_time": 2.0,
                                        "end_time": 3.0,
                                        "score": 0.9,
                                    }
                                ],
                            },
                        ],
                    }
                ),
                encoding="utf-8",
            )
            result = analyze_corpus(root)

        self.assertEqual(result["n_songs"], 1)
        song_row = result["songs"][0]
        self.assertEqual(song_row["n_blocks_total"], 2)
        self.assertEqual(song_row["n_blocks_manual"], 1)
        self.assertEqual(song_row["correction_rate"], 0.5)
        self.assertIsNone(song_row["delta_timing_mean_ms"])
        self.assertIsNotNone(song_row["low_score_correction_correlation"])
        self.assertLess(song_row["low_score_correction_correlation"], 0.0)
        summary = render_summary(result)
        self.assertIn("DemoSong", summary)
        self.assertIn("correction_rate=0.500", summary)
