"""Tests for build_tools/corpus_analyze.py (corpus correction metrics)."""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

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

    def test_delta_timing_mean_ms_computed_when_report_has_timings(self):
        """delta_timing_mean_ms is a float when the sync report includes block timings."""
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            song = root / "TimedSong"
            song.mkdir()
            (song / "project.json").write_text(
                json.dumps(
                    {
                        "name": "TimedSong",
                        "blocks": [
                            {
                                "id": 1,
                                "text": "Yeah",
                                "start_time": 2.5,
                                "end_time": 3.5,
                                "timing_source": "manual",
                            },
                            {
                                "id": 2,
                                "text": "Auto",
                                "start_time": 4.0,
                                "end_time": 5.0,
                                "timing_source": "auto",
                            },
                        ],
                    }
                ),
                encoding="utf-8",
            )
            reports = song / "sync_reports"
            reports.mkdir()
            (reports / "20260909_120000_test.json").write_text(
                json.dumps(
                    {
                        "counts": {"exact": 1, "partial": 0, "failed": 0},
                        "blocks": [
                            {
                                "block_id": 1,
                                "status": "exact",
                                "text": "Yeah",
                                "start_time": 2.0,
                                "end_time": 3.0,
                            },
                        ],
                    }
                ),
                encoding="utf-8",
            )
            with patch("build_tools.corpus_analyze.REPO_ROOT", root):
                result = analyze_corpus(root)

        song_row = result["songs"][0]
        # abs(2.5 - 2.0) * 1000 = 500.0 ms (block 2 has no auto timing → skipped)
        self.assertAlmostEqual(song_row["delta_timing_mean_ms"], 500.0, places=0)


if __name__ == "__main__":
    unittest.main()
