"""Unit tests for the global alignment backend (no real models)."""

from __future__ import annotations

import unittest
from unittest.mock import patch

from src.core.alignment.base import (
    AlignedToken,
    AlignmentBackend,
    AlignmentError,
    AlignToken,
    TokenAlignment,
)
from src.core.alignment.cuts import (
    first_last_cuts_from_blocks,
    resolve_alignment_spans,
    resolve_anchor_cuts,
)
from src.core.alignment.tokens import (
    build_align_tokens,
    extract_token_spans,
    token_alignment_to_segments,
)
from src.core.alignment.wav2vec2 import lyric_dictionary_coverage
from src.core.auto_sync import ENGINE_GLOBAL, ENGINE_WINDOWS, sync_lyrics_to_audio
from src.models import LyricsModel


class ScriptedAlignmentBackend(AlignmentBackend):
    """Map every lyric token of a block onto a scripted [start, end] span."""

    def __init__(self, block_spans: dict[int, tuple[float, float]]) -> None:
        self.block_spans = block_spans
        self.calls: list[dict] = []

    def align_global(
        self,
        audio,
        tokens,
        language: str,
        device: str,
        *,
        window=None,
    ) -> TokenAlignment:
        self.calls.append(
            {
                "language": language,
                "device": device,
                "window": window,
                "n_tokens": len(list(tokens)),
            }
        )
        aligned = []
        for token in tokens:
            if token.kind != "lyric" or token.block_id is None:
                continue
            if token.block_id not in self.block_spans:
                continue
            start, end = self.block_spans[token.block_id]
            aligned.append(
                AlignedToken(token=token, start=start, end=end, score=1.0)
            )
        return TokenAlignment(
            tokens=aligned,
            duration=window[1] if window else 0.0,
        )


class FailingAlignmentBackend(AlignmentBackend):
    def align_global(self, audio, tokens, language, device, *, window=None):
        raise AlignmentError("boom")


class TestAlignTokens(unittest.TestCase):
    def test_inserts_stars_and_tracks_display_word_index(self):
        model = LyricsModel()
        model.add_block("Hola mundo")
        model.add_block("Adiós")
        tokens = build_align_tokens(model.get_blocks())
        self.assertEqual(tokens[0].kind, "star")
        self.assertEqual(tokens[-1].kind, "star")
        lyric = [token for token in tokens if token.kind == "lyric" and token.char != " "]
        self.assertEqual(lyric[0].char.lower(), "h")
        self.assertEqual(lyric[0].word_index, 0)
        mundo = [token for token in lyric if token.word_index == 1]
        self.assertEqual(mundo[0].char.lower(), "m")

    def test_reinforced_stars_insert_extra_wildcards(self):
        model = LyricsModel()
        model.add_block("A")
        model.add_block("B")
        once = build_align_tokens(model.get_blocks(), stars_between=1)
        twice = build_align_tokens(model.get_blocks(), stars_between=2)
        self.assertGreater(
            sum(1 for token in twice if token.kind == "star"),
            sum(1 for token in once if token.kind == "star"),
        )

    def test_empty_lyrics_raise(self):
        model = LyricsModel()
        model.add_block("   ")
        with self.assertRaises(ValueError):
            build_align_tokens(model.get_blocks())

    def test_extracts_sequential_repeated_target_spans(self):
        spans = extract_token_spans([0, 1, 1, 0, 2, 2, 0], [0.0] * 7, [1, 2])
        self.assertEqual(
            [(span["frame_start"], span["frame_end"]) for span in spans],
            [(1, 3), (4, 6)],
        )

    def test_extracts_bounded_confidence_from_log_scores(self):
        spans = extract_token_spans(
            [0, 1, 1, 0],
            [0.0, -0.69314718056, -0.69314718056, 0.0],
            [1],
        )
        self.assertAlmostEqual(spans[0]["score"], 0.5, places=6)


class TestAnchorCuts(unittest.TestCase):
    def test_first_last_from_positioned_blocks(self):
        model = LyricsModel()
        model.add_block("A", 10.51, 14.22)
        model.add_block("B")
        model.add_block("C")
        model.add_block("D", 231.18, 234.0)
        cuts = first_last_cuts_from_blocks(model.get_blocks())
        self.assertIsNotNone(cuts)
        spans = resolve_alignment_spans(4, cuts, duration=240.0)
        kinds = [span["kind"] for span in spans]
        self.assertEqual(kinds, ["frozen", "align", "frozen"])
        self.assertEqual(spans[1]["block_indices"], [1, 2])
        self.assertAlmostEqual(spans[1]["start"], 14.22)
        self.assertAlmostEqual(spans[1]["end"], 231.18)

    def test_missing_or_inverted_cuts_return_none(self):
        model = LyricsModel()
        model.add_block("A")
        model.add_block("B")
        self.assertIsNone(first_last_cuts_from_blocks(model.get_blocks()))
        model = LyricsModel()
        model.add_block("A", 10.0, 20.0)
        model.add_block("B", 12.0, 14.0)
        self.assertIsNone(first_last_cuts_from_blocks(model.get_blocks()))

    def test_unconstrained_span_is_full_duration(self):
        spans = resolve_alignment_spans(3, [], duration=10.0)
        self.assertEqual(spans[0]["kind"], "align")
        self.assertEqual(spans[0]["block_indices"], [0, 1, 2])
        self.assertEqual((spans[0]["start"], spans[0]["end"]), (0.0, 10.0))

    def test_resolve_anchor_cuts_legacy_first_last(self):
        model = LyricsModel()
        model.add_block("A", 1.0, 2.0)
        model.add_block("B")
        model.add_block("C", 8.0, 9.0)
        cuts, dropped, source = resolve_anchor_cuts(model.get_blocks())
        self.assertEqual(source, "legacy")
        self.assertEqual(dropped, [])
        self.assertEqual([cut.index for cut in cuts], [0, 2])

    def test_resolve_anchor_cuts_keeps_monotonic_explicit(self):
        model = LyricsModel()
        model.add_block("A", 1.0, 2.0, anchor=True)
        model.add_block("B")
        model.add_block("C", 5.0, 6.0, anchor=True)
        model.add_block("D")
        model.add_block("E", 8.0, 9.0, anchor=True)
        cuts, dropped, source = resolve_anchor_cuts(model.get_blocks())
        self.assertEqual(source, "explicit")
        self.assertEqual(dropped, [])
        self.assertEqual([cut.index for cut in cuts], [0, 2, 4])

    def test_resolve_anchor_cuts_drops_nonmonotonic_explicit(self):
        model = LyricsModel()
        model.add_block("A", 1.0, 2.0, anchor=True)
        inverted = model.add_block("B", 0.5, 0.8, anchor=True)
        model.add_block("C", 8.0, 9.0, anchor=True)
        cuts, dropped, source = resolve_anchor_cuts(model.get_blocks())
        self.assertEqual(source, "explicit")
        self.assertEqual(dropped, [inverted.id])
        self.assertEqual([cut.index for cut in cuts], [0, 2])

    def test_single_explicit_cut_opens_leading_and_trailing_windows(self):
        model = LyricsModel()
        model.add_block("A")
        model.add_block("B", 4.0, 5.0, anchor=True)
        model.add_block("C")
        cuts, dropped, source = resolve_anchor_cuts(model.get_blocks())
        self.assertEqual(source, "explicit")
        self.assertEqual(dropped, [])
        spans = resolve_alignment_spans(3, cuts, duration=10.0)
        self.assertEqual([span["kind"] for span in spans], ["align", "frozen", "align"])
        self.assertEqual(spans[0]["block_indices"], [0])
        self.assertEqual((spans[0]["start"], spans[0]["end"]), (0.0, 4.0))
        self.assertEqual(spans[2]["block_indices"], [2])
        self.assertEqual((spans[2]["start"], spans[2]["end"]), (5.0, 10.0))


class TestTokenAlignmentMapping(unittest.TestCase):
    def test_groups_tokens_by_block_identity(self):
        model = LyricsModel()
        first = model.add_block("Hola")
        second = model.add_block("Mundo")
        tokens = [
            AlignToken(kind="star"),
            AlignToken(kind="lyric", char="H", block_id=first.id, word_index=0),
            AlignToken(kind="lyric", char="M", block_id=second.id, word_index=0),
        ]
        alignment = TokenAlignment(
            tokens=[
                AlignedToken(token=tokens[1], start=1.0, end=1.4, score=1.0),
                AlignedToken(token=tokens[2], start=2.0, end=2.5, score=1.0),
            ],
            duration=5.0,
        )
        result = token_alignment_to_segments(model.get_blocks(), alignment)
        by_id = {seg["_block_id"]: seg for seg in result["segments"]}
        self.assertEqual(by_id[first.id]["start"], 1.0)
        self.assertEqual(by_id[second.id]["words"][0]["word"], "Mundo")

    def test_groups_token_scores_by_word_and_block(self):
        model = LyricsModel()
        block = model.add_block("Hola mundo")
        tokens = [
            AlignToken(kind="lyric", char="H", block_id=block.id, word_index=0),
            AlignToken(kind="lyric", char="o", block_id=block.id, word_index=0),
            AlignToken(kind="lyric", char="m", block_id=block.id, word_index=1),
        ]
        alignment = TokenAlignment(
            tokens=[
                AlignedToken(tokens[0], 1.0, 1.1, score=0.2),
                AlignedToken(tokens[1], 1.1, 1.2, score=0.4),
                AlignedToken(tokens[2], 1.4, 1.5, score=0.8),
            ],
            duration=2.0,
        )

        result = token_alignment_to_segments(model.get_blocks(), alignment)
        segment = result["segments"][0]
        self.assertAlmostEqual(segment["words"][0]["score"], 0.3)
        self.assertAlmostEqual(segment["words"][1]["score"], 0.8)
        self.assertAlmostEqual(segment["score"], (0.2 + 0.4 + 0.8) / 3)


class TestLyricDictionaryCoverage(unittest.TestCase):
    def test_latin_lyrics_cover_latin_dictionary(self):
        model = LyricsModel()
        model.add_block("Ake no myojo")
        tokens = build_align_tokens(model.get_blocks())
        latin = {chr(code): index for index, code in enumerate(range(ord("a"), ord("z") + 1), start=1)}
        latin["|"] = 0
        coverage = lyric_dictionary_coverage(tokens, latin)
        self.assertGreaterEqual(coverage["in_dictionary_rate"], 0.9)
        self.assertEqual(coverage["oov"], 0)

    def test_romaji_is_almost_all_oov_in_japanese_wav2vec2_latin_subset(self):
        # Real WhisperX ja vocab latin letters are only A, C, P, I (plus digits).
        model = LyricsModel()
        model.add_block("Ake no myojo bakero TOKYO")
        tokens = build_align_tokens(model.get_blocks())
        ja_latin = {"a": 16, "c": 17, "p": 18, "i": 2340, "|": 4, "-": 5}
        coverage = lyric_dictionary_coverage(tokens, ja_latin)
        self.assertGreater(coverage["lyric_chars"], 10)
        self.assertLess(coverage["in_dictionary_rate"], 0.25)

    def test_kana_lyrics_cover_kana_dictionary(self):
        model = LyricsModel()
        model.add_block("あけの")
        tokens = build_align_tokens(model.get_blocks())
        kana = {"あ": 22, "け": 33, "の": 61, "|": 4}
        coverage = lyric_dictionary_coverage(tokens, kana)
        self.assertEqual(coverage["oov"], 0)
        self.assertEqual(coverage["in_dictionary_rate"], 1.0)


class TestGlobalSyncMocked(unittest.TestCase):
    def _sync(
        self,
        model: LyricsModel,
        backend: AlignmentBackend,
        *,
        language: str = "es",
    ) -> dict:
        with (
            patch("src.core.auto_sync.get_media_duration", return_value=10.0),
            patch("src.core.auto_sync.os.path.isfile", return_value=True),
            patch("src.core.auto_sync._run_whisperx_align") as run_align,
            patch(
                "src.core.auto_sync._estimate_speech_intervals",
                return_value=[],
            ),
        ):
            report = sync_lyrics_to_audio(
                model,
                "fake.wav",
                language=language,
                device="cpu",
                alignment_backend=backend,
                quality_mode="fast",
            )
            run_align.assert_not_called()
            return report

    def test_interior_uses_backend_window_between_cuts(self):
        model = LyricsModel()
        first = model.add_block("first", 1.0, 2.0)
        middle = model.add_block("middle")
        last = model.add_block("last", 8.0, 9.0)
        backend = ScriptedAlignmentBackend({middle.id: (4.0, 5.0)})

        report = self._sync(model, backend)

        self.assertEqual(report["align_engine"], ENGINE_GLOBAL)
        self.assertIsNone(report["degradation_step"])
        self.assertEqual(len(backend.calls), 1)
        self.assertEqual(backend.calls[0]["window"], (2.0, 8.0))
        self.assertEqual((first.start_time, first.end_time), (1.0, 2.0))
        self.assertEqual((middle.start_time, middle.end_time), (4.0, 5.0))
        self.assertEqual(middle.word_timings[0].word, "middle")
        self.assertEqual((last.start_time, last.end_time), (8.0, 9.0))
        self.assertEqual(report["align_language"], "es")

    def test_requested_align_language_is_forwarded_and_not_rewritten_to_es(self):
        model = LyricsModel()
        model.add_block("first", 1.0, 2.0)
        middle = model.add_block("middle")
        model.add_block("last", 8.0, 9.0)
        backend = ScriptedAlignmentBackend({middle.id: (4.0, 5.0)})

        report = self._sync(model, backend, language="ja")

        self.assertEqual(backend.calls[0]["language"], "ja")
        self.assertEqual(report["align_language"], "ja")

    def test_auto_align_language_stays_spanish_default(self):
        model = LyricsModel()
        model.add_block("first", 1.0, 2.0)
        middle = model.add_block("middle")
        model.add_block("last", 8.0, 9.0)
        backend = ScriptedAlignmentBackend({middle.id: (4.0, 5.0)})

        report = self._sync(model, backend, language="auto")

        self.assertEqual(backend.calls[0]["language"], "es")
        self.assertEqual(report["align_language"], "es")

    def test_multiple_explicit_anchors_align_each_interior_window(self):
        model = LyricsModel()
        first = model.add_block("A", 1.0, 2.0, anchor=True)
        second = model.add_block("B")
        third = model.add_block("C", 5.0, 6.0, anchor=True)
        fourth = model.add_block("D")
        last = model.add_block("E", 8.0, 9.0, anchor=True)
        backend = ScriptedAlignmentBackend(
            {second.id: (3.0, 4.0), fourth.id: (6.5, 7.5)}
        )

        report = self._sync(model, backend)

        self.assertEqual(report["align_engine"], ENGINE_GLOBAL)
        self.assertEqual(report["anchor_mode"], "explicit")
        self.assertEqual(len(backend.calls), 2)
        self.assertEqual(backend.calls[0]["window"], (2.0, 5.0))
        self.assertEqual(backend.calls[1]["window"], (6.0, 8.0))
        self.assertEqual((first.start_time, first.end_time), (1.0, 2.0))
        self.assertEqual((second.start_time, second.end_time), (3.0, 4.0))
        self.assertEqual((third.start_time, third.end_time), (5.0, 6.0))
        self.assertEqual((fourth.start_time, fourth.end_time), (6.5, 7.5))
        self.assertEqual((last.start_time, last.end_time), (8.0, 9.0))
        self.assertEqual(report["anchors_preserved"], [first.id, third.id, last.id])

    def test_nonmonotonic_anchor_is_dropped_and_realigned(self):
        model = LyricsModel()
        first = model.add_block("A", 1.0, 2.0, anchor=True)
        inverted = model.add_block("B", 0.5, 0.8, anchor=True)
        last = model.add_block("C", 8.0, 9.0, anchor=True)
        backend = ScriptedAlignmentBackend({inverted.id: (4.0, 5.0)})

        report = self._sync(model, backend)

        self.assertEqual(report["dropped_anchor_ids"], [inverted.id])
        self.assertIn("nonmonotonic_anchor", report["blocks"][1]["reasons"])
        self.assertEqual((first.start_time, first.end_time), (1.0, 2.0))
        self.assertEqual((inverted.start_time, inverted.end_time), (4.0, 5.0))
        self.assertEqual((last.start_time, last.end_time), (8.0, 9.0))
        self.assertEqual(len(backend.calls), 1)
        self.assertEqual(backend.calls[0]["window"], (2.0, 8.0))

    def test_single_explicit_anchor_splits_leading_and_trailing(self):
        model = LyricsModel()
        leading = model.add_block("A")
        anchor = model.add_block("B", 4.0, 5.0, anchor=True)
        trailing = model.add_block("C")
        backend = ScriptedAlignmentBackend(
            {leading.id: (1.0, 2.0), trailing.id: (6.0, 7.0)}
        )

        report = self._sync(model, backend)

        self.assertEqual(report["anchor_mode"], "explicit")
        self.assertEqual(report["anchor_span"], [4.0, 5.0])
        self.assertEqual(len(backend.calls), 2)
        self.assertEqual(backend.calls[0]["window"], (0.0, 4.0))
        self.assertEqual(backend.calls[1]["window"], (5.0, 10.0))
        self.assertEqual((leading.start_time, leading.end_time), (1.0, 2.0))
        self.assertEqual((anchor.start_time, anchor.end_time), (4.0, 5.0))
        self.assertEqual((trailing.start_time, trailing.end_time), (6.0, 7.0))

    def test_backend_failure_degrades_to_windows(self):
        model = LyricsModel()
        model.add_block("first", 1.0, 2.0)
        middle = model.add_block("middle")
        model.add_block("last", 8.0, 9.0)
        backend = FailingAlignmentBackend()
        with (
            patch("src.core.auto_sync.get_media_duration", return_value=10.0),
            patch("src.core.auto_sync.os.path.isfile", return_value=True),
            patch(
                "src.core.auto_sync._run_whisperx_align",
                return_value={
                    "segments": [
                        {
                            "_block_id": middle.id,
                            "words": [{"word": "middle", "start": 4.0, "end": 5.0}],
                        }
                    ]
                },
            ),
            patch(
                "src.core.auto_sync._estimate_speech_intervals",
                return_value=[],
            ),
        ):
            report = sync_lyrics_to_audio(
                model,
                "fake.wav",
                language="es",
                device="cpu",
                alignment_backend=backend,
            )
        self.assertEqual(report["align_engine"], ENGINE_WINDOWS)
        self.assertEqual(report["degradation_step"], "global_failed")
        self.assertEqual((middle.start_time, middle.end_time), (4.0, 5.0))

    def test_no_anchors_never_calls_injected_backend(self):
        model = LyricsModel()
        model.add_block("first")
        model.add_block("last")
        backend = ScriptedAlignmentBackend({})
        with (
            patch("src.core.auto_sync.get_media_duration", return_value=4.0),
            patch("src.core.auto_sync.os.path.isfile", return_value=True),
            patch(
                "src.core.auto_sync._run_whisperx_align",
                return_value={
                    "segments": [
                        {
                            "_block_id": 1,
                            "words": [{"word": "first", "start": 0.2, "end": 0.8}],
                        },
                        {
                            "_block_id": 2,
                            "words": [{"word": "last", "start": 2.1, "end": 3.5}],
                        },
                    ]
                },
            ),
            patch(
                "src.core.auto_sync._estimate_speech_intervals",
                return_value=[],
            ),
        ):
            report = sync_lyrics_to_audio(
                model,
                "fake.wav",
                language="es",
                device="cpu",
                alignment_backend=backend,
            )
        self.assertEqual(backend.calls, [])
        self.assertEqual(report["align_engine"], ENGINE_WINDOWS)
        self.assertEqual(report["degradation_step"], "no_anchors")


if __name__ == "__main__":
    unittest.main()
