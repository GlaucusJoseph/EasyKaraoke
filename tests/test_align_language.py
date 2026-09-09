"""Tests for automatic language and script resolution (Phase 7)."""

from __future__ import annotations

import unittest
from unittest.mock import patch

from src.core.alignment.base import AlignmentBackend, AlignmentError
from src.core.alignment.romanize import MMS_DICT, RomanizedUnitizer
from src.core.alignment.script_detect import detect_script
from src.core.alignment.tokens import build_align_tokens
from src.core.alignment.wav2vec2 import lyric_dictionary_coverage
from src.core.auto_sync import (
    resolve_align_language,
    resolve_align_language_and_source,
    sync_lyrics_to_audio,
)
from src.models import LyricsModel
from tests.test_alignment_backend import ScriptedAlignmentBackend


class TestScriptDetection(unittest.TestCase):
    """Ring A: detect script from character distributions without torch."""

    def test_script_detection_for_romaji_kana_latin_cyrillic(self):
        """Tabulated cases: romaji with macrons, kana, english, spanish, cyrillic."""
        # Romaji with macrons -> latin
        self.assertEqual(detect_script("Ake no myōjō bakero TŌKYŌ"), "latin")
        # Standard english -> latin
        self.assertEqual(detect_script("Welcome to the hotel California"), "latin")
        # Spanish with tildes and ñ -> latin
        self.assertEqual(detect_script("Canción del mariachi en España"), "latin")
        # Hiragana -> kana
        self.assertEqual(detect_script("あけの みょうじょう"), "kana")
        # Katakana -> kana
        self.assertEqual(detect_script("カラオケ カタカナ"), "kana")
        # Cyrillic -> cyrillic
        self.assertEqual(detect_script("Привет мир это русская песня"), "cyrillic")

    def test_mixed_script_lyrics_pick_dominant_script(self):
        """Mixed text picks the majority script rather than collapsing."""
        # Mostly kana with English loanword
        self.assertEqual(detect_script("これはテストですよワンツー OK!"), "kana")
        # Mostly romaji with a short Japanese interjection
        self.assertEqual(detect_script("Ake no myojo bakero Tokyo! はい"), "latin")
        # Empty or numbers/punctuation defaults to latin safely
        self.assertEqual(detect_script("12345 !!! ..."), "latin")
        self.assertEqual(detect_script(""), "latin")


class TestLanguageResolution(unittest.TestCase):
    """Ring A/B: resolution logic for phonetic vs grapheme engines."""

    def test_explicit_user_language_always_wins(self):
        """An explicit language choice by the user is preserved in both engines."""
        # In grapheme engine
        lang, src = resolve_align_language_and_source("ja", align_engine="grapheme")
        self.assertEqual(lang, "ja")
        self.assertEqual(src, "user")

        lang, src = resolve_align_language_and_source("EN", align_engine="grapheme")
        self.assertEqual(lang, "en")
        self.assertEqual(src, "user")

        # In phonetic engine
        lang, src = resolve_align_language_and_source("ja", align_engine="mms_fa")
        self.assertEqual(lang, "ja")
        self.assertEqual(src, "user")

        lang, src = resolve_align_language_and_source("de", align_engine="mms_fa")
        self.assertEqual(lang, "de")
        self.assertEqual(src, "user")

    def test_auto_with_grapheme_engine_still_defaults_to_spanish(self):
        """Legacy behavior preserved: grapheme engine maps auto/empty/None to Spanish ('es')."""
        for candidate in (None, "", "auto", " AUTO "):
            lang, src = resolve_align_language_and_source(candidate, align_engine="grapheme")
            self.assertEqual(lang, "es")
            self.assertEqual(src, "default")
            # Public helper backward-compatibility
            self.assertEqual(resolve_align_language(candidate), "es")

    def test_auto_with_phonetic_engine_does_not_force_spanish(self):
        """Historic regression guarded: phonetic engine with auto detects script, never forces 'es'."""
        lyrics_romaji = "Ake no myōjō bakero TŌKYŌ"
        for eng in ("mms_fa", "phoneme_ipa"):
            lang, src = resolve_align_language_and_source(
                "auto",
                align_engine=eng,
                text=lyrics_romaji,
            )
            self.assertEqual(lang, "latin")
            self.assertEqual(src, "detected")
            self.assertNotEqual(lang, "es")

            # Without text provided, does not force Spanish either
            lang_no_text, src_no_text = resolve_align_language_and_source(
                "auto",
                align_engine=eng,
            )
            self.assertEqual(lang_no_text, "auto")
            self.assertEqual(src_no_text, "default")
            self.assertNotEqual(lang_no_text, "es")

    def test_romaji_coverage_without_declared_language(self):
        """Without declaring language, romaji text achieves >= 0.95 coverage with phonetic unitizer."""
        model = LyricsModel()
        model.add_block("Ake no myōjō bakero TŌKYŌ")
        unitizer = RomanizedUnitizer()
        tokens = build_align_tokens(model.get_blocks(), unitizer=unitizer)
        coverage = lyric_dictionary_coverage(tokens, MMS_DICT)
        self.assertGreaterEqual(coverage["in_dictionary_rate"], 0.95)
        self.assertEqual(coverage["oov"], 0)


class TestLanguageReportIntegration(unittest.TestCase):
    """Ring B: sync report exposes align_language_source and detected script."""

    def test_report_exposes_language_source(self):
        """Report includes align_language_source ('user', 'detected', or 'default')."""
        model = LyricsModel()
        model.add_block("First anchor", 1.0, 2.0)
        model.add_block("Ake no myōjō bakero TŌKYŌ")
        model.add_block("Last anchor", 8.0, 9.0)

        backend = ScriptedAlignmentBackend({2: (3.0, 6.0)})
        backend.kind = "romanized"
        backend.model_id = "mms_fa"

        with (
            patch("src.core.auto_sync.get_media_duration", return_value=10.0),
            patch("src.core.auto_sync.os.path.isfile", return_value=True),
            patch("src.core.auto_sync._run_whisperx_align"),
            patch("src.core.auto_sync._estimate_speech_intervals", return_value=[]),
        ):
            # Run with auto language on phonetic engine
            report = sync_lyrics_to_audio(
                model,
                "fake.wav",
                language="auto",
                device="cpu",
                alignment_backend=backend,
                align_engine="mms_fa",
                quality_mode="fast",
            )

        self.assertIn("align_language_source", report)
        self.assertEqual(report["align_language_source"], "detected")
        self.assertEqual(report["align_language"], "latin")


class TestPhonemeIpaDegradation(unittest.TestCase):
    """Ring B: phoneme_ipa alignment failure degrades to grapheme instead of aborting."""

    def test_phoneme_ipa_degradation_catch(self):
        """backend.kind == 'phoneme' + align failure → phonetic_unavailable, no raise."""

        class FailingPhonemeBackend(AlignmentBackend):
            kind = "phoneme"
            model_id = "wav2vec2_lv60_espeak_cv_ft"

            def align_global(self, audio, tokens, language, device, *, window=None):
                raise AlignmentError("simulated phoneme_ipa crash")

        model = LyricsModel()
        model.add_block("First anchor", 1.0, 2.0)
        model.add_block("Interior phrase to align")
        model.add_block("Last anchor", 8.0, 9.0)

        with (
            patch("src.core.auto_sync.get_media_duration", return_value=10.0),
            patch("src.core.auto_sync.os.path.isfile", return_value=True),
            patch("src.core.auto_sync._run_whisperx_align"),
            patch("src.core.auto_sync._estimate_speech_intervals", return_value=[]),
            patch(
                "src.core.alignment.g2p.text_to_ipa",
                side_effect=lambda word, language="es", **kw: list(word.lower()) or ["a"],
            ),
        ):
            report = sync_lyrics_to_audio(
                model,
                "fake.wav",
                language="auto",
                device="cpu",
                alignment_backend=FailingPhonemeBackend(),
                align_engine="phoneme_ipa",
                audio_source="vocals",
                quality_mode="fast",
                allow_degradation=True,
            )

        self.assertEqual(report.get("degradation_step"), "phonetic_unavailable")


if __name__ == "__main__":
    unittest.main()
