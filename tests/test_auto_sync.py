"""Unit tests for WhisperX auto-sync mapping (no real models)."""

from __future__ import annotations

import unittest
from unittest.mock import patch

from src.core.alignment.base import AlignedToken, TokenAlignment
from src.core.alignment.cuts import AnchorCut
from src.core.auto_sync import (
    AutoSyncError,
    _align_with_global_cuts,
    _apply_align_result_to_blocks,
    _build_equal_split_segments,
    _build_speech_clock_segments,
    _map_align_words_to_display,
    _normalize_for_match,
    _refine_word_timings_with_backend,
    _repair_word_timings,
    _resolve_anchor_span,
    _resolve_block_overlaps,
    _sanitize_text_for_ctc,
    build_quality_report,
    resolve_align_language,
    resolve_quality_profile,
    resolve_sync_audio_path,
    sync_lyrics_to_audio,
    write_sync_diagnostic,
)
from src.models import LyricBlock, LyricsModel, WordTiming


class TestNormalizeAndRepair(unittest.TestCase):
    def test_normalize_strips_spanish_punct(self):
        self.assertEqual(_normalize_for_match("¡Hola,"), "hola")
        self.assertEqual(_normalize_for_match("mundo!"), "mundo")

    def test_sanitize_ctc_strips_punct_keeps_accents(self):
        self.assertEqual(_sanitize_text_for_ctc("¡Hola, mundo!"), "Hola mundo")
        self.assertEqual(_sanitize_text_for_ctc("canción"), "canción")
        self.assertEqual(_sanitize_text_for_ctc("rock-and-roll"), "rock-and-roll")

    def test_sanitize_ctc_empty_passthrough(self):
        self.assertEqual(_sanitize_text_for_ctc(""), "")
        self.assertEqual(_sanitize_text_for_ctc("   "), "")

    def test_sanitize_ctc_excludes_digits_from_ctc_target(self):
        self.assertEqual(_sanitize_text_for_ctc("1・2"), "")
        self.assertEqual(_sanitize_text_for_ctc("O.A 42"), "O A")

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

    def test_equal_split_inside_span(self):
        model = LyricsModel()
        model.add_block("A", 0.0, 0.0)
        model.add_block("B", 0.0, 0.0)
        segs = _build_equal_split_segments(
            model.get_blocks(), 20.0, t0=10.0, t1=14.0
        )
        self.assertEqual(len(segs), 2)
        self.assertAlmostEqual(segs[0]["start"], 10.0)
        self.assertAlmostEqual(segs[0]["end"], 12.0)
        self.assertAlmostEqual(segs[1]["start"], 12.0)
        self.assertAlmostEqual(segs[1]["end"], 14.0)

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


class TestSpeechClockAndAnchors(unittest.TestCase):
    def test_quality_profiles_change_effort_without_changing_backend(self):
        fast = resolve_quality_profile("fast")
        balanced = resolve_quality_profile("balanced")
        maximum = resolve_quality_profile("max")

        self.assertEqual(fast.stars_between_options, (1,))
        self.assertEqual(balanced.stars_between_options, (1, 2))
        self.assertEqual(maximum.stars_between_options, (2, 1))
        self.assertEqual(fast.word_refinement_passes, 0)
        self.assertEqual(balanced.word_refinement_passes, 1)
        self.assertEqual(maximum.word_refinement_passes, 2)
        self.assertTrue(maximum.extra_scoring)
        self.assertEqual(resolve_quality_profile("unknown").mode, "balanced")

    def test_align_language_keeps_requested_code_and_defaults_auto_to_es(self):
        self.assertEqual(resolve_align_language("ja"), "ja")
        self.assertEqual(resolve_align_language("EN"), "en")
        self.assertEqual(resolve_align_language("es"), "es")
        self.assertEqual(resolve_align_language(None), "es")
        self.assertEqual(resolve_align_language(""), "es")
        self.assertEqual(resolve_align_language("auto"), "es")
        self.assertEqual(resolve_align_language(" AUTO "), "es")

    def test_global_offset_shifts_backend_window_and_output_to_mix_clock(self):
        model = LyricsModel()
        first = model.add_block("First", 2.0, 3.0)
        middle = model.add_block("Middle", 0.0, 0.0)
        last = model.add_block("Last", 17.0, 18.0)
        cuts = [
            AnchorCut(index=0, start=2.0, end=3.0),
            AnchorCut(index=2, start=17.0, end=18.0),
        ]
        received_windows = []

        def fake_align(interior, _backend, _audio, **kwargs):
            received_windows.append(kwargs["window"])
            interior[0].start_time = 9.0
            interior[0].end_time = 10.0
            return [
                {
                    "_block_id": interior[0].id,
                    "start": 9.0,
                    "end": 10.0,
                    "words": [],
                }
            ]

        with patch(
            "src.core.auto_sync._align_span_with_backend",
            side_effect=fake_align,
        ):
            segments, degraded, fallback = _align_with_global_cuts(
                model.get_blocks(),
                cuts,
                object(),
                object(),
                language="es",
                device="cpu",
                duration=20.0,
                progress=lambda _step: None,
                audio_time_offset_s=5.0,
            )

        self.assertEqual(received_windows, [(8.0, 22.0)])
        self.assertAlmostEqual(middle.start_time, 4.0)
        self.assertAlmostEqual(middle.end_time, 5.0)
        aligned_segment = next(
            segment for segment in segments if segment["_block_id"] == middle.id
        )
        self.assertAlmostEqual(aligned_segment["start"], 4.0)
        self.assertAlmostEqual(aligned_segment["end"], 5.0)
        self.assertIsNone(degraded)
        self.assertFalse(fallback)
        self.assertAlmostEqual(first.start_time, 2.0)
        self.assertAlmostEqual(last.start_time, 17.0)

    def test_resolve_anchor_span_requires_first_and_last(self):
        model = LyricsModel()
        model.add_block("First", 0.0, 0.0)
        model.add_block("Mid", 0.0, 0.0)
        model.add_block("Last", 0.0, 0.0)
        blocks = model.get_blocks()
        self.assertIsNone(_resolve_anchor_span(blocks))
        blocks[0].start_time = 10.0
        blocks[0].end_time = 12.0
        self.assertIsNone(_resolve_anchor_span(blocks))
        blocks[-1].start_time = 18.0
        blocks[-1].end_time = 20.0
        span = _resolve_anchor_span(blocks)
        self.assertEqual(span, (10.0, 20.0))

    def test_resolve_anchor_span_invalid_when_t1_le_t0(self):
        model = LyricsModel()
        model.add_block("A", 5.0, 6.0)
        model.add_block("B", 4.0, 4.5)
        self.assertIsNone(_resolve_anchor_span(model.get_blocks()))

    def test_speech_clock_empty_intervals_fallback_full(self):
        model = LyricsModel()
        model.add_block("Uno", 0.0, 0.0)
        model.add_block("Dos", 0.0, 0.0)
        segs, fallback = _build_speech_clock_segments(
            model.get_blocks(), [], duration=10.0
        )
        self.assertTrue(fallback)
        self.assertEqual(len(segs), 2)
        self.assertAlmostEqual(segs[0]["start"], 0.0)
        self.assertAlmostEqual(segs[1]["end"], 10.0)

    def test_speech_clock_empty_intervals_fallback_span(self):
        model = LyricsModel()
        model.add_block("Uno", 0.0, 0.0)
        model.add_block("Dos", 0.0, 0.0)
        segs, fallback = _build_speech_clock_segments(
            model.get_blocks(),
            [],
            duration=30.0,
            span=(10.0, 20.0),
        )
        self.assertTrue(fallback)
        self.assertAlmostEqual(segs[0]["start"], 10.0)
        self.assertAlmostEqual(segs[1]["end"], 20.0)

    def test_speech_clock_maps_blocks_after_intro(self):
        model = LyricsModel()
        for text in ("A", "B", "C", "D"):
            model.add_block(text, 0.0, 0.0)
        segs, fallback = _build_speech_clock_segments(
            model.get_blocks(),
            [(10.0, 20.0)],
            duration=21.0,
            margin_s=0.5,
        )
        self.assertFalse(fallback)
        self.assertEqual(len(segs), 4)
        # First window should start near voice onset, not at 0
        self.assertGreaterEqual(segs[0]["start"], 9.0)
        self.assertLess(segs[0]["start"], 11.0)
        self.assertGreater(segs[0]["end"], 11.0)

    def test_speech_clock_with_anchors_clips_intervals(self):
        model = LyricsModel()
        model.add_block("A", 0.0, 0.0)
        model.add_block("B", 0.0, 0.0)
        segs, fallback = _build_speech_clock_segments(
            model.get_blocks(),
            [(0.0, 30.0)],
            duration=30.0,
            span=(10.0, 20.0),
            margin_s=0.0,
        )
        self.assertFalse(fallback)
        self.assertGreaterEqual(segs[0]["start"], 10.0)
        self.assertLessEqual(segs[-1]["end"], 20.0)


class TestWordRefinement(unittest.TestCase):
    def test_refinement_is_bounded_and_accepts_better_score(self):
        model = LyricsModel()
        block = model.add_block("One two", 1.0, 3.0)
        block.word_timings = [
            WordTiming("One", 1.0, 1.8, score=0.2),
            WordTiming("two", 2.0, 3.0, score=0.2),
        ]

        class Backend:
            def align_global(self, _audio, tokens, _language, _device, *, window):
                aligned = []
                for token in tokens:
                    if token.kind != "lyric" or token.word_index is None:
                        continue
                    start, end = (
                        (window[0] + 0.2, window[0] + 0.4)
                        if token.word_index == 0
                        else (window[0] + 0.8, window[0] + 1.1)
                    )
                    aligned.append(AlignedToken(token, start, end, score=0.9))
                return TokenAlignment(aligned, window[1])

        refined = _refine_word_timings_with_backend(
            model.get_blocks(),
            Backend(),
            object(),
            language="es",
            device="cpu",
            passes=1,
        )

        self.assertEqual(refined, [block.id])
        self.assertEqual((block.start_time, block.end_time), (1.0, 3.0))
        self.assertEqual([word.word for word in block.word_timings], ["One", "two"])
        self.assertAlmostEqual(block.word_timings[0].start_time, 1.2)
        self.assertAlmostEqual(block.word_timings[1].end_time, 2.1)
        self.assertTrue(all(word.score == 0.9 for word in block.word_timings))

    def test_refinement_rejects_lower_score(self):
        model = LyricsModel()
        block = model.add_block("One two", 1.0, 3.0)
        original = [
            WordTiming("One", 1.0, 1.8, score=0.9),
            WordTiming("two", 2.0, 3.0, score=0.9),
        ]
        block.word_timings = original

        class Backend:
            def align_global(self, _audio, tokens, _language, _device, *, window):
                aligned = [
                    AlignedToken(
                        token,
                        window[0] + (0.2 if token.word_index == 0 else 0.8),
                        window[0] + (0.4 if token.word_index == 0 else 1.1),
                        score=0.1,
                    )
                    for token in tokens
                    if token.kind == "lyric" and token.word_index is not None
                ]
                return TokenAlignment(aligned, window[1])

        refined = _refine_word_timings_with_backend(
            model.get_blocks(),
            Backend(),
            object(),
            language="es",
            device="cpu",
            passes=1,
        )

        self.assertEqual(refined, [])
        self.assertEqual(block.word_timings, original)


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
                    "_block_id": blocks[0].id,
                    "start": 0.05,
                    "end": 0.95,
                    "words": [
                        {"word": "Hello", "start": 0.05, "end": 0.4},
                        {"word": "world", "start": 0.45, "end": 0.95},
                    ],
                },
                {
                    "_block_id": blocks[1].id,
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

    def test_apply_maps_swapped_output_by_identity_not_index(self):
        model = LyricsModel()
        model.add_block("Hello", 0.0, 0.0)
        model.add_block("World", 0.0, 0.0)
        blocks = model.get_blocks()
        segments_in = [
            {"text": "Hello", "start": 0.0, "end": 1.0, "_block_id": 1},
            {"text": "World", "start": 1.0, "end": 2.0, "_block_id": 2},
        ]
        align_result = {
            "segments": [
                {
                    "_block_id": 2,
                    "words": [{"word": "World", "start": 2.0, "end": 2.5}],
                },
                {
                    "_block_id": 1,
                    "words": [{"word": "Hello", "start": 1.0, "end": 1.5}],
                },
            ]
        }

        _apply_align_result_to_blocks(blocks, align_result, segments_in)

        self.assertEqual(blocks[0].start_time, 1.0)
        self.assertEqual(blocks[1].start_time, 2.0)

    def test_apply_rejects_missing_output_identity(self):
        model = LyricsModel()
        model.add_block("Hello", 0.0, 0.0)
        blocks = model.get_blocks()
        segments_in = [{"text": "Hello", "start": 0.0, "end": 1.0, "_block_id": 1}]

        with self.assertRaises(AutoSyncError):
            _apply_align_result_to_blocks(
                blocks,
                {"segments": [{"words": [{"word": "Hello", "start": 0.1, "end": 0.5}]}]},
                segments_in,
            )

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

    @patch("src.core.auto_sync._estimate_speech_intervals", return_value=[])
    @patch("src.core.auto_sync._run_whisperx_align")
    @patch("src.core.auto_sync.get_media_duration", return_value=4.0)
    def test_sync_maps_mocked_align(self, _dur, run_align, _speech):
        model = LyricsModel()
        model.add_block("¡Hola,", 0.0, 0.0)
        model.add_block("mundo!", 0.0, 0.0)
        blocks = model.get_blocks()
        run_align.return_value = {
            "segments": [
                {
                    "_block_id": 1,
                    "words": [{"word": "Hola", "start": 0.2, "end": 0.8}],
                },
                {
                    "_block_id": 2,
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
        self.assertTrue(report["windows_fallback"])
        self.assertEqual(report["degradation_step"], "no_anchors")
        self.assertEqual(report["align_engine"], "windows_degraded")
        # Fallback downgrades structural "exact" → partial / dubious
        self.assertEqual(report["counts"]["partial"], 2)
        self.assertEqual(report["counts"]["exact"], 0)
        run_align.assert_called_once()
        _args, kwargs = run_align.call_args
        self.assertEqual(kwargs["language"], "es")

    @patch(
        "src.core.auto_sync._estimate_speech_intervals",
        return_value=[(10.0, 20.0)],
    )
    @patch("src.core.auto_sync._run_whisperx_align")
    @patch("src.core.auto_sync.get_media_duration", return_value=21.0)
    def test_sync_uses_speech_clock_windows(self, _dur, run_align, _speech):
        model = LyricsModel()
        model.add_block("Hola", 0.0, 0.0)
        model.add_block("Mundo", 0.0, 0.0)
        run_align.return_value = {
            "segments": [
                {
                    "_block_id": 1,
                    "words": [{"word": "Hola", "start": 10.2, "end": 12.0}],
                },
                {
                    "_block_id": 2,
                    "words": [{"word": "Mundo", "start": 15.0, "end": 18.0}],
                },
            ]
        }
        with patch("src.core.auto_sync.os.path.isfile", return_value=True):
            report = sync_lyrics_to_audio(
                model, "fake.wav", language="es", device="cpu"
            )
        self.assertFalse(report["windows_fallback"])
        self.assertEqual(report["degradation_step"], "no_anchors")
        self.assertEqual(report["align_engine"], "windows_degraded")
        segs = run_align.call_args[0][1]
        self.assertGreaterEqual(segs[0]["start"], 9.0)
        self.assertLess(segs[0]["start"], 11.0)

    @patch("src.core.auto_sync._run_whisperx_align")
    @patch("src.core.auto_sync.get_media_duration", return_value=25.0)
    def test_sync_freezes_first_last_without_windows(self, _dur, run_align):
        model = LyricsModel()
        model.add_block("Hola", 11.0, 12.0)
        model.add_block("Mundo", 18.0, 19.0)
        blocks = model.get_blocks()
        with patch("src.core.auto_sync.os.path.isfile", return_value=True):
            report = sync_lyrics_to_audio(
                model, "fake.wav", language="es", device="cpu"
            )
        self.assertEqual(report["anchor_span"], [11.0, 19.0])
        self.assertEqual(report["align_engine"], "wav2vec2.forced_align.global_star")
        self.assertIsNone(report["degradation_step"])
        self.assertEqual((blocks[0].start_time, blocks[0].end_time), (11.0, 12.0))
        self.assertEqual((blocks[1].start_time, blocks[1].end_time), (18.0, 19.0))
        run_align.assert_not_called()

    @patch("src.core.auto_sync._estimate_speech_intervals")
    def test_import_error_becomes_auto_sync_error(self, estimate):
        estimate.side_effect = AutoSyncError("WhisperX no está instalado.")
        model = LyricsModel()
        model.add_block("Hola", 0.0, 0.0)
        # speech fails → fallback equal-split → align import fails
        with patch("src.core.auto_sync.os.path.isfile", return_value=True):
            with patch("src.core.auto_sync.get_media_duration", return_value=1.0):
                with patch(
                    "src.core.auto_sync._run_whisperx_align",
                    side_effect=AutoSyncError("WhisperX no está instalado."),
                ):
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

    def test_degradation_step_marks_exact_as_dubious(self):
        model = LyricsModel()
        model.add_block("Hello world", 0.0, 1.0)
        blocks = model.get_blocks()
        blocks[0].word_timings = [
            WordTiming("Hello", 0.0, 0.5),
            WordTiming("world", 0.5, 1.0),
        ]
        report = build_quality_report(model, degradation_step="no_anchors")
        self.assertEqual(report["counts"]["exact"], 0)
        self.assertEqual(report["counts"]["partial"], 1)
        self.assertIn("degraded:no_anchors", report["blocks"][0]["reasons"])
        self.assertEqual(report["degradation_step"], "no_anchors")

    def test_windows_fallback_marks_exact_as_dubious(self):
        model = LyricsModel()
        model.add_block("Hello world", 0.0, 1.0)
        blocks = model.get_blocks()
        blocks[0].word_timings = [
            WordTiming("Hello", 0.0, 0.5),
            WordTiming("world", 0.5, 1.0),
        ]
        report = build_quality_report(model, windows_fallback=True)
        self.assertEqual(report["counts"]["exact"], 0)
        self.assertEqual(report["counts"]["partial"], 1)
        self.assertIn("windows_fallback", report["blocks"][0]["reasons"])
        self.assertTrue(report["windows_fallback"])

    def test_onset_stuck_to_window_edge_is_dubious(self):
        model = LyricsModel()
        model.add_block("Hello world", 0.0, 1.0)
        blocks = model.get_blocks()
        blocks[0].word_timings = [
            WordTiming("Hello", 0.0, 0.5),
            WordTiming("world", 0.5, 1.0),
        ]
        segs = [
            {
                "text": "Hello world",
                "start": 0.0,
                "end": 2.0,
                "_block_id": blocks[0].id,
            }
        ]
        report = build_quality_report(model, segments_in=segs)
        self.assertEqual(report["counts"]["exact"], 0)
        self.assertEqual(report["counts"]["partial"], 1)
        self.assertIn("onset_stuck_to_window_edge", report["blocks"][0]["reasons"])

    def test_quality_report_exposes_word_confidence(self):
        model = LyricsModel()
        block = model.add_block("Hello world", 0.0, 1.0)
        block.word_timings = [
            WordTiming("Hello", 0.0, 0.5, score=0.8),
            WordTiming("world", 0.5, 1.0, score=0.2),
        ]

        report = build_quality_report(model)

        self.assertAlmostEqual(report["mean_word_confidence"], 0.5)
        self.assertEqual(report["low_conf_word_count"], 1)
        self.assertEqual(report["blocks"][0]["word_confidences"], [0.8, 0.2])
        self.assertEqual(report["blocks"][0]["mean_word_confidence"], 0.5)
        self.assertEqual(report["blocks"][0]["low_conf_word_indices"], [1])
        self.assertEqual(report["blocks"][0]["dubious_word_indices"], [1])
        self.assertEqual(report["counts"]["exact"], 0)
        self.assertEqual(report["counts"]["partial"], 1)
        self.assertIn("low_word_confidence", report["blocks"][0]["reasons"])
        self.assertEqual(
            report["dubious_word_targets"],
            [{"block_id": block.id, "word_index": 1}],
        )

    def test_high_word_confidence_keeps_exact_status(self):
        model = LyricsModel()
        block = model.add_block("Hello world", 0.0, 1.0)
        block.word_timings = [
            WordTiming("Hello", 0.0, 0.5, score=0.9),
            WordTiming("world", 0.5, 1.0, score=0.8),
        ]
        report = build_quality_report(model)
        self.assertEqual(report["counts"]["exact"], 1)
        self.assertEqual(report["dubious_word_targets"], [])
        self.assertEqual(report["blocks"][0]["dubious_word_indices"], [])

    def test_clamped_word_is_listed_as_dubious_target(self):
        model = LyricsModel()
        block = model.add_block("Hello world", 0.0, 3.0)
        block.word_timings = [
            WordTiming("Hello", 0.0, 0.5, score=0.9),
            WordTiming("world", 0.5, 2.6, score=0.9),
        ]
        report = build_quality_report(model)
        self.assertEqual(report["counts"]["partial"], 1)
        self.assertEqual(
            report["dubious_word_targets"],
            [{"block_id": block.id, "word_index": 1}],
        )
        self.assertEqual(report["blocks"][0]["dubious_word_indices"], [1])

    def test_sync_report_blocks_include_start_end_time(self):
        """Each block entry in the quality/sync report must include start_time and end_time."""
        model = LyricsModel()
        model.add_block("Hello", 1.0, 2.0)
        blocks = model.get_blocks()
        blocks[0].word_timings = [WordTiming("Hello", 1.0, 2.0)]
        report = build_quality_report(model)
        entry = report["blocks"][0]
        self.assertIn("start_time", entry)
        self.assertIn("end_time", entry)
        self.assertEqual(entry["start_time"], 1.0)
        self.assertEqual(entry["end_time"], 2.0)

    def test_resolve_sync_audio_prefers_vocals(self):
        with (
            patch("src.core.auto_sync.os.path.isfile", side_effect=lambda p: True),
            patch("src.core.auto_sync.get_media_duration", return_value=10.0),
            patch("src.core.auto_sync._load_align_audio", return_value=[]),
            patch(
                "src.core.auto_sync.estimate_stem_offset",
                return_value=(0.0, 1.0),
            ),
        ):
            choice = resolve_sync_audio_path("main.wav", "vocals.wav")
        self.assertEqual(choice.path, "vocals.wav")
        self.assertEqual(choice.audio_source, "vocals")
        self.assertTrue(choice.vocals_coherent)
        self.assertIsNone(choice.reject_reason)
        self.assertTrue(choice.vocals_offset_applied)
        self.assertEqual(choice.vocals_offset_estimated_s, 0.0)

    def test_resolve_sync_audio_falls_back_to_main(self):
        def exists(p):
            return p == "main.wav"

        with patch("src.core.auto_sync.os.path.isfile", side_effect=exists):
            choice = resolve_sync_audio_path("main.wav", "missing_vocals.wav")
        self.assertEqual(choice.path, "main.wav")
        self.assertEqual(choice.audio_source, "main")

    def test_resolve_sync_audio_rejects_duration_mismatch(self):
        def duration(path):
            return 12.0 if path == "main.wav" else 4.0

        with (
            patch("src.core.auto_sync.os.path.isfile", return_value=True),
            patch("src.core.auto_sync.get_media_duration", side_effect=duration),
        ):
            choice = resolve_sync_audio_path("main.wav", "vocals.wav")
        self.assertEqual(choice.path, "main.wav")
        self.assertEqual(choice.audio_source, "main")
        self.assertFalse(choice.vocals_coherent)
        self.assertEqual(choice.reject_reason, "duration_mismatch")
        self.assertEqual(choice.to_report()["vocals_reject_reason"], "duration_mismatch")

    def test_resolve_sync_audio_rejects_duration_probe_failure(self):
        with (
            patch("src.core.auto_sync.os.path.isfile", return_value=True),
            patch("src.core.auto_sync.get_media_duration", return_value=None),
        ):
            choice = resolve_sync_audio_path("main.wav", "vocals.wav")

        self.assertEqual(choice.path, "main.wav")
        self.assertEqual(choice.reject_reason, "duration_probe_failed")
        self.assertFalse(choice.vocals_coherent)

    def test_resolve_sync_audio_applies_reliable_offset(self):
        with (
            patch("src.core.auto_sync.os.path.isfile", return_value=True),
            patch("src.core.auto_sync.get_media_duration", return_value=10.0),
            patch("src.core.auto_sync._load_align_audio", return_value=[]),
            patch(
                "src.core.auto_sync.estimate_stem_offset",
                return_value=(1.25, 0.8),
            ),
        ):
            choice = resolve_sync_audio_path("main.wav", "vocals.wav")

        self.assertEqual(choice.path, "vocals.wav")
        self.assertEqual(choice.vocals_offset_estimated_s, 1.25)
        self.assertEqual(choice.vocals_offset_confidence, 0.8)
        self.assertTrue(choice.vocals_offset_applied)

    def test_resolve_sync_audio_rejects_unreliable_offset(self):
        with (
            patch("src.core.auto_sync.os.path.isfile", return_value=True),
            patch("src.core.auto_sync.get_media_duration", return_value=10.0),
            patch("src.core.auto_sync._load_align_audio", return_value=[]),
            patch(
                "src.core.auto_sync.estimate_stem_offset",
                return_value=(1.25, 0.2),
            ),
        ):
            choice = resolve_sync_audio_path("main.wav", "vocals.wav")

        self.assertEqual(choice.path, "main.wav")
        self.assertEqual(choice.reject_reason, "offset_unreliable")
        self.assertFalse(choice.vocals_offset_applied)

    def test_resolve_sync_audio_rejects_offset_out_of_range(self):
        with (
            patch("src.core.auto_sync.os.path.isfile", return_value=True),
            patch("src.core.auto_sync.get_media_duration", return_value=30.0),
            patch("src.core.auto_sync._load_align_audio", return_value=[]),
            patch(
                "src.core.auto_sync.estimate_stem_offset",
                return_value=(20.0, 0.9),
            ),
        ):
            choice = resolve_sync_audio_path("main.wav", "vocals.wav")

        self.assertEqual(choice.path, "main.wav")
        self.assertEqual(choice.reject_reason, "offset_out_of_range")

    @patch("src.core.auto_sync._estimate_speech_intervals", return_value=[])
    @patch("src.core.auto_sync._run_whisperx_align")
    @patch("src.core.auto_sync.get_media_duration", return_value=4.0)
    def test_sync_maps_vocals_output_to_mix_clock(self, _dur, run_align, _speech):
        model = LyricsModel()
        block = model.add_block("Hola", 0.0, 0.0)
        run_align.return_value = {
            "segments": [
                {
                    "_block_id": block.id,
                    "words": [{"word": "Hola", "start": 2.0, "end": 3.0}],
                }
            ]
        }

        with patch("src.core.auto_sync.os.path.isfile", return_value=True):
            report = sync_lyrics_to_audio(
                model,
                "vocals.wav",
                language="es",
                device="cpu",
                audio_source="vocals",
                audio_meta={
                    "vocals_offset_estimated_s": 1.25,
                    "vocals_offset_applied": True,
                },
            )

        self.assertAlmostEqual(block.start_time, 0.75)
        self.assertAlmostEqual(block.end_time, 1.75)
        self.assertTrue(report["vocals_offset_applied"])
        self.assertEqual(report["vocals_offset_estimated_s"], 1.25)

    def test_quality_report_records_vocals_rejection(self):
        model = LyricsModel()
        model.add_block("Hello world", 0.0, 1.0)
        blocks = model.get_blocks()
        blocks[0].word_timings = [
            WordTiming("Hello", 0.0, 0.5),
            WordTiming("world", 0.5, 1.0),
        ]
        report = build_quality_report(
            model,
            audio_source="main",
            vocals_coherent=False,
            vocals_reject_reason="duration_mismatch",
        )
        self.assertEqual(report["audio_source"], "main")
        self.assertFalse(report["vocals_coherent"])
        self.assertEqual(report["vocals_reject_reason"], "duration_mismatch")

    def test_write_sync_diagnostic_opt_in(self):
        import json
        import tempfile
        from pathlib import Path

        with tempfile.TemporaryDirectory() as tmp:
            dest = Path(tmp) / "diag.json"
            written = write_sync_diagnostic(
                {"align_engine": "windows_degraded", "degradation_step": "no_anchors"},
                path=str(dest),
            )
            self.assertEqual(written, str(dest))
            payload = json.loads(dest.read_text(encoding="utf-8"))
            self.assertEqual(payload["degradation_step"], "no_anchors")

    def test_write_sync_diagnostic_noop_without_path(self):
        self.assertIsNone(write_sync_diagnostic({"x": 1}, path=""))

    @patch("src.core.auto_sync._estimate_speech_intervals", return_value=[])
    @patch("src.core.auto_sync._run_whisperx_align")
    @patch("src.core.auto_sync.get_media_duration", return_value=2.0)
    def test_zero_positioned_raises(self, _dur, run_align, _speech):
        model = LyricsModel()
        model.add_block("Hola", 0.0, 0.0)
        run_align.return_value = {"segments": [{"_block_id": 1, "words": []}]}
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

    def test_global_align_with_first_last_if_available(self):
        try:
            import torchaudio  # noqa: F401
            import whisperx  # noqa: F401
        except ImportError:
            self.skipTest("whisperx/torchaudio not installed")
        if not hasattr(__import__("torchaudio").functional, "forced_align"):
            self.skipTest("torchaudio.functional.forced_align missing")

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

        lines = (
            "Hola amigos del karaoke",
            "Cantemos juntos esta noche",
            "La musica suena fuerte",
            "Y el ritmo no se detiene",
        )
        model = LyricsModel()
        model.add_block(lines[0], 0.0, 2.568)
        model.add_block(lines[1])
        model.add_block(lines[2])
        model.add_block(lines[3], 8.976, 11.496)

        report = sync_lyrics_to_audio(model, str(audio), language="es", device="cpu")
        self.assertEqual(report["align_engine"], "wav2vec2.forced_align.global_star")
        self.assertIsNone(report["degradation_step"])
        blocks = model.get_blocks()
        self.assertEqual((blocks[0].start_time, blocks[0].end_time), (0.0, 2.568))
        self.assertEqual((blocks[-1].start_time, blocks[-1].end_time), (8.976, 11.496))
        self.assertTrue(report["invariants_ok"] or not report["invariant_violations"])
        for previous, current in zip(blocks, blocks[1:]):
            self.assertLessEqual(previous.start_time, current.start_time)
            self.assertFalse(
                previous.start_time < current.start_time
                and current.end_time < previous.end_time
            )


if __name__ == "__main__":
    unittest.main()
