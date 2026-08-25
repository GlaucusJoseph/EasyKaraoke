"""Unit tests for WhisperX auto-sync mapping (no real models)."""

from __future__ import annotations

import unittest
from unittest.mock import patch

from src.core.auto_sync import (
    AutoSyncError,
    _apply_align_result_to_blocks,
    _build_equal_split_segments,
    _map_align_words_to_display,
    _normalize_for_match,
    _repair_word_timings,
    _resolve_block_overlaps,
    build_quality_report,
    sync_lyrics_to_audio,
)
from src.models import LyricBlock, LyricsModel, WordTiming


class TestNormalizeAndRepair(unittest.TestCase):
    def test_normalize_strips_spanish_punct(self):
        self.assertEqual(_normalize_for_match("¡Hola,"), "hola")
        self.assertEqual(_normalize_for_match("mundo!"), "mundo")

    def test_repair_clamps_and_splits_overlap(self):
        raw = [
            WordTiming("a", 0.0, 0.6),
            WordTiming("b", 0.5, 1.0),
        ]
        repaired = _repair_word_timings(raw, 0.0, 1.0)
        self.assertEqual(len(repaired), 2)
        self.assertLessEqual(repaired[0].end_time, repaired[1].start_time + 1e-9)
        self.assertGreater(repaired[0].end_time, repaired[0].start_time)


class TestEqualSplitAndMapping(unittest.TestCase):
    def test_equal_split_segments(self):
        model = LyricsModel()
        model.add_block("Uno dos", 0.0, 0.0)
        model.add_block("Tres", 0.0, 0.0)
        segs = _build_equal_split_segments(model.get_blocks(), 10.0)
        self.assertEqual(len(segs), 2)
        self.assertEqual(segs[0]["start"], 0.0)
        self.assertEqual(segs[0]["end"], 5.0)
        self.assertEqual(segs[1]["start"], 5.0)
        self.assertEqual(segs[1]["end"], 10.0)
        self.assertEqual(segs[0]["text"], "Uno dos")

    def test_map_preserves_display_words_with_punct(self):
        display = ["¡Hola,", "mundo!"]
        align = [
            {"word": "Hola", "start": 0.1, "end": 0.4},
            {"word": "mundo", "start": 0.45, "end": 0.9},
        ]
        wts = _map_align_words_to_display(display, align, 0.0, 1.0)
        self.assertEqual([w.word for w in wts], display)
        self.assertAlmostEqual(wts[0].start_time, 0.1)
        self.assertAlmostEqual(wts[1].end_time, 0.9)

    def test_map_interpolates_on_count_mismatch(self):
        display = ["Uno", "dos", "tres"]
        align = [
            {"word": "Uno", "start": 0.0, "end": 0.3},
            {"word": "tres", "start": 0.6, "end": 0.9},
        ]
        wts = _map_align_words_to_display(display, align, 0.0, 1.0)
        self.assertEqual(len(wts), 3)
        self.assertEqual(wts[0].word, "Uno")
        self.assertEqual(wts[-1].word, "tres")
        self.assertAlmostEqual(wts[0].start_time, 0.0)
        self.assertAlmostEqual(wts[-1].end_time, 0.9)


class TestApplyAlignAndOverlaps(unittest.TestCase):
    def test_apply_align_sets_block_times_and_words(self):
        model = LyricsModel()
        model.add_block("Hello world", 0.0, 0.0)
        model.add_block("Foo bar", 0.0, 0.0)
        blocks = model.get_blocks()
        segments_in = [
            {"text": "Hello world", "start": 0.0, "end": 1.0, "_block_id": blocks[0].id},
            {"text": "Foo bar", "start": 1.0, "end": 2.0, "_block_id": blocks[1].id},
        ]
        align_result = {
            "segments": [
                {
                    "start": 0.05,
                    "end": 0.95,
                    "words": [
                        {"word": "Hello", "start": 0.05, "end": 0.4},
                        {"word": "world", "start": 0.45, "end": 0.95},
                    ],
                },
                {
                    "start": 1.1,
                    "end": 1.8,
                    "words": [
                        {"word": "Foo", "start": 1.1, "end": 1.4},
                        {"word": "bar", "start": 1.45, "end": 1.8},
                    ],
                },
            ]
        }
        _apply_align_result_to_blocks(blocks, align_result, segments_in)
        self.assertTrue(blocks[0].is_positioned())
        self.assertEqual(blocks[0].word_timings[0].word, "Hello")
        self.assertEqual(len(blocks[1].word_timings), 2)
        valid, err = blocks[0].validate_word_timings()
        self.assertTrue(valid, msg=err)

    def test_resolve_overlaps_splits_midpoint(self):
        a = LyricBlock(id=1, text="A", start_time=0.0, end_time=1.5)
        b = LyricBlock(id=2, text="B", start_time=1.0, end_time=2.0)
        _resolve_block_overlaps([a, b])
        self.assertTrue(a.is_positioned())
        self.assertTrue(b.is_positioned())
        self.assertLessEqual(a.end_time, b.start_time + 1e-9)
        self.assertAlmostEqual(a.end_time, b.start_time)


class TestSyncLyricsToAudioMocked(unittest.TestCase):
    def test_missing_audio_raises(self):
        model = LyricsModel()
        model.add_block("Hola", 0.0, 0.0)
        with self.assertRaises(AutoSyncError):
            sync_lyrics_to_audio(model, "C:/no/such/file.wav", language="es")

    @patch("src.core.auto_sync._run_whisperx_align")
    @patch("src.core.auto_sync.get_media_duration", return_value=4.0)
    def test_sync_maps_mocked_align(self, _dur, run_align):
        model = LyricsModel()
        model.add_block("¡Hola,", 0.0, 0.0)
        model.add_block("mundo!", 0.0, 0.0)
        blocks = model.get_blocks()
        run_align.return_value = {
            "segments": [
                {
                    "words": [{"word": "Hola", "start": 0.2, "end": 0.8}],
                },
                {
                    "words": [{"word": "mundo", "start": 2.1, "end": 3.5}],
                },
            ]
        }
        with patch("src.core.auto_sync.os.path.isfile", return_value=True):
            report = sync_lyrics_to_audio(
                model, "fake.wav", language="es", device="cpu"
            )

        self.assertTrue(blocks[0].is_positioned())
        self.assertEqual(blocks[0].word_timings[0].word, "¡Hola,")
        self.assertEqual(blocks[1].word_timings[0].word, "mundo!")
        self.assertEqual(report["positioned"], 2)
        self.assertEqual(report["counts"]["exact"], 2)
        run_align.assert_called_once()
        _args, kwargs = run_align.call_args
        self.assertEqual(kwargs["language"], "es")

    @patch("src.core.auto_sync._import_whisperx")
    def test_import_error_becomes_auto_sync_error(self, import_wx):
        import_wx.side_effect = AutoSyncError("WhisperX no está instalado.")
        model = LyricsModel()
        model.add_block("Hola", 0.0, 0.0)
        with patch("src.core.auto_sync.os.path.isfile", return_value=True):
            with patch("src.core.auto_sync.get_media_duration", return_value=1.0):
                with self.assertRaises(AutoSyncError):
                    sync_lyrics_to_audio(model, "fake.wav", language="es")


class TestQualityReport(unittest.TestCase):
    def test_classifies_exact_partial_failed(self):
        model = LyricsModel()
        model.add_block("Hello world", 0.0, 1.0)
        model.add_block("Partial only", 1.0, 2.0)
        model.add_block("Failed", 0.0, 0.0)
        blocks = model.get_blocks()
        blocks[0].word_timings = [
            WordTiming("Hello", 0.0, 0.5),
            WordTiming("world", 0.5, 1.0),
        ]
        # positioned but no word timings → partial
        report = build_quality_report(model)
        self.assertEqual(report["counts"]["exact"], 1)
        self.assertEqual(report["counts"]["partial"], 1)
        self.assertEqual(report["counts"]["failed"], 1)
        self.assertEqual(report["dubious_block_ids"], [blocks[1].id, blocks[2].id])

    @patch("src.core.auto_sync._run_whisperx_align")
    @patch("src.core.auto_sync.get_media_duration", return_value=2.0)
    def test_zero_positioned_raises(self, _dur, run_align):
        model = LyricsModel()
        model.add_block("Hola", 0.0, 0.0)
        run_align.return_value = {"segments": [{"words": []}]}
        with patch("src.core.auto_sync.os.path.isfile", return_value=True):
            with self.assertRaises(AutoSyncError):
                sync_lyrics_to_audio(model, "fake.wav", language="es", device="cpu")


class TestWhisperXIntegrationOptional(unittest.TestCase):
    """Real WhisperX align; skipped when package/models unavailable."""

    def test_fixture_align_if_available(self):
        try:
            import whisperx  # noqa: F401
        except ImportError:
            self.skipTest("whisperx not installed")

        from pathlib import Path

        audio = (
            Path(__file__).resolve().parents[1]
            / "build_tools"
            / "auto_sync_spike"
            / "fixtures"
            / "audio"
            / "es_mix_synthetic.wav"
        )
        if not audio.is_file():
            self.skipTest("synthetic fixture audio missing")

        model = LyricsModel()
        for line in (
            "Hola amigos del karaoke",
            "Cantemos juntos esta noche",
            "La musica suena fuerte",
            "Y el ritmo no se detiene",
        ):
            model.add_block(line, 0.0, 0.0)

        sync_lyrics_to_audio(model, str(audio), language="es", device="cpu")
        positioned = sum(1 for b in model.get_blocks() if b.is_positioned())
        self.assertGreaterEqual(positioned, 3)


if __name__ == "__main__":
    unittest.main()
