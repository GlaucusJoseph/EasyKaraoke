"""Tests for explicit auto-sync anchors (plan 6.3)."""

from __future__ import annotations

import unittest
from unittest.mock import patch

from src.core.auto_sync import sync_lyrics_to_audio
from src.models import LyricsModel, WordTiming
from tests.test_alignment_backend import ScriptedAlignmentBackend


class TestExplicitAutoSyncAnchors(unittest.TestCase):
    def _sync(self, model: LyricsModel, aligned_segments: list[dict]) -> dict:
        blocks = [block for block in model.get_blocks() if (block.text or "").strip()]
        spans = {}
        whisperx_segments = []
        for block, segment in zip(blocks, aligned_segments):
            words = segment.get("words") or []
            whisperx_segments.append({**segment, "_block_id": block.id})
            if words:
                spans[block.id] = (
                    float(words[0]["start"]),
                    float(words[-1]["end"]),
                )
        backend = ScriptedAlignmentBackend(spans)
        with (
            patch("src.core.auto_sync._estimate_speech_intervals", return_value=[]),
            patch(
                "src.core.auto_sync._run_whisperx_align",
                return_value={"segments": whisperx_segments},
            ),
            patch("src.core.auto_sync.get_media_duration", return_value=10.0),
            patch("src.core.auto_sync.os.path.isfile", return_value=True),
        ):
            return sync_lyrics_to_audio(
                model,
                "fake.wav",
                language="es",
                device="cpu",
                alignment_backend=backend,
            )

    def test_explicit_anchors_define_span(self) -> None:
        model = LyricsModel()
        model.add_block("first", 1.0, 2.0, anchor=True)
        model.add_block("middle")
        model.add_block("last", 8.0, 9.0, anchor=True)

        report = self._sync(
            model,
            [
                {"words": [{"word": "first", "start": 1.1, "end": 1.8}]},
                {"words": [{"word": "middle", "start": 4.0, "end": 5.0}]},
                {"words": [{"word": "last", "start": 8.1, "end": 8.8}]},
            ],
        )

        self.assertEqual(report["anchor_span"], [1.0, 9.0])
        self.assertEqual(report["anchor_mode"], "explicit")
        self.assertEqual(report["align_engine"], "wav2vec2.forced_align.global_star")

    def test_single_explicit_anchor_is_a_hard_cut(self) -> None:
        model = LyricsModel()
        first = model.add_block("first", 2.0, 3.0, anchor=True)
        last = model.add_block("last", 7.0, 8.0)

        report = self._sync(
            model,
            [
                {"words": [{"word": "first", "start": 2.1, "end": 2.8}]},
                {"words": [{"word": "last", "start": 5.0, "end": 6.0}]},
            ],
        )

        self.assertEqual(report["anchor_span"], [2.0, 3.0])
        self.assertEqual(report["anchor_mode"], "explicit")
        self.assertEqual(report["align_engine"], "wav2vec2.forced_align.global_star")
        self.assertEqual((first.start_time, first.end_time), (2.0, 3.0))
        self.assertEqual((last.start_time, last.end_time), (5.0, 6.0))

    def test_no_anchors_and_unpositioned_edges_gives_none(self) -> None:
        model = LyricsModel()
        model.add_block("first")
        model.add_block("last")

        report = self._sync(
            model,
            [
                {"words": [{"word": "first", "start": 1.0, "end": 2.0}]},
                {"words": [{"word": "last", "start": 3.0, "end": 4.0}]},
            ],
        )

        self.assertIsNone(report["anchor_span"])
        self.assertEqual(report["anchor_mode"], "none")
        self.assertEqual(report["align_engine"], "windows_degraded")
        self.assertEqual(report["degradation_step"], "no_anchors")

    def test_anchored_block_timings_are_preserved(self) -> None:
        model = LyricsModel()
        anchor = model.add_block("first", 1.0, 2.0, anchor=True)
        anchor.word_timings = [WordTiming("first", 1.2, 1.8)]
        model.add_block("middle")
        model.add_block("last", 8.0, 9.0, anchor=True)

        report = self._sync(
            model,
            [
                {"words": [{"word": "first", "start": 0.1, "end": 0.4}]},
                {"words": [{"word": "middle", "start": 4.0, "end": 5.0}]},
                {"words": [{"word": "last", "start": 9.1, "end": 9.8}]},
            ],
        )

        self.assertEqual((anchor.start_time, anchor.end_time), (1.0, 2.0))
        self.assertEqual(
            [(word.start_time, word.end_time) for word in anchor.word_timings],
            [(1.2, 1.8)],
        )
        self.assertEqual(report["anchors_preserved"], [anchor.id, 3])

    def test_non_anchored_blocks_are_retimed(self) -> None:
        model = LyricsModel()
        model.add_block("first", 1.0, 2.0, anchor=True)
        middle = model.add_block("middle")
        model.add_block("last", 8.0, 9.0, anchor=True)

        self._sync(
            model,
            [
                {"words": [{"word": "first", "start": 1.1, "end": 1.8}]},
                {"words": [{"word": "middle", "start": 4.0, "end": 5.0}]},
                {"words": [{"word": "last", "start": 8.1, "end": 8.8}]},
            ],
        )

        self.assertEqual((middle.start_time, middle.end_time), (4.0, 5.0))


if __name__ == "__main__":
    unittest.main()
