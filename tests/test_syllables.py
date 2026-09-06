"""Unit tests for syllable-level alignment and ASS export (Fase 5)."""

from __future__ import annotations

import math
import tempfile
import unittest
from pathlib import Path

from src.core.alignment.syllables import (
    is_ipa_vowel,
    syllabify_phonemes,
    syllabify_word,
)
from src.core.subtitle_generator import SubtitleGenerator
from src.models import LyricBlock, LyricsModel, SyllableTiming, WordTiming


class TestSyllablesPurityAndRules(unittest.TestCase):
    """Ring A: Pure syllabification rules across languages."""

    def test_is_ipa_vowel(self):
        """Standard IPA vowels, extended vowels, and diphthong symbols are recognized."""
        vowels = ["a", "e", "i", "o", "u", "ɯ", "ə", "ɛ", "ɪ", "ʊ", "ʌ", "æ", "aɪ", "aː", "eː", "oː", "ɯː"]
        for v in vowels:
            self.assertTrue(is_ipa_vowel(v), f"Expected {v} to be recognized as vowel")

        consonants = ["k", "t", "s", "m", "n", "p", "b", "d", "ɡ", "r", "ɾ", "ɕ", "tɕ", "ɸ"]
        for c in consonants:
            self.assertFalse(is_ipa_vowel(c), f"Expected {c} to not be recognized as vowel")

    def test_syllabifies_by_vowel_nucleus_romaji(self):
        """Japanese Romaji words are syllabified into morae by vowel nucleus."""
        # karaoke -> ka - ra - o - ke
        karaoke_phones = [
            ("k", 0.0, 0.05, 0.9),
            ("a", 0.05, 0.20, 0.9),
            ("ɾ", 0.20, 0.25, 0.9),
            ("a", 0.25, 0.40, 0.9),
            ("o", 0.40, 0.60, 0.9),
            ("k", 0.60, 0.65, 0.9),
            ("e", 0.65, 0.80, 0.9),
        ]
        syls = syllabify_word("karaoke", karaoke_phones, word_start=0.0, word_end=0.80, language="ja")
        self.assertEqual(len(syls), 4)
        self.assertEqual([s.text for s in syls], ["ka", "ra", "o", "ke"])

        # tokyo -> to - kyo
        tokyo_phones = [
            ("t", 1.0, 1.05, 0.9),
            ("oː", 1.05, 1.25, 0.9),
            ("k", 1.25, 1.30, 0.9),
            ("j", 1.30, 1.35, 0.9),
            ("oː", 1.35, 1.60, 0.9),
        ]
        syls_tokyo = syllabify_word("tokyo", tokyo_phones, word_start=1.0, word_end=1.60, language="ja")
        self.assertEqual(len(syls_tokyo), 2)
        self.assertEqual([s.text for s in syls_tokyo], ["to", "kyo"])

    def test_syllabifies_by_vowel_nucleus_spanish(self):
        """Spanish words are syllabified following standard orthographic & phonetic rules."""
        # estrella -> es - tre - lla
        estrella_phones = [
            ("e", 0.0, 0.1, 0.9),
            ("s", 0.1, 0.2, 0.9),
            ("t", 0.2, 0.25, 0.9),
            ("ɾ", 0.25, 0.35, 0.9),
            ("e", 0.35, 0.50, 0.9),
            ("ʝ", 0.50, 0.60, 0.9),
            ("a", 0.60, 0.75, 0.9),
        ]
        syls = syllabify_word("estrella", estrella_phones, word_start=0.0, word_end=0.75, language="es")
        self.assertEqual(len(syls), 3)
        self.assertEqual([s.text for s in syls], ["es", "tre", "lla"])

        # mundo -> mun - do
        mundo_phones = [
            ("m", 0.0, 0.1, 0.9),
            ("u", 0.1, 0.25, 0.9),
            ("n", 0.25, 0.35, 0.9),
            ("d", 0.35, 0.40, 0.9),
            ("o", 0.40, 0.55, 0.9),
        ]
        syls_mundo = syllabify_word("mundo", mundo_phones, word_start=0.0, word_end=0.55, language="es")
        self.assertEqual(len(syls_mundo), 2)
        self.assertEqual([s.text for s in syls_mundo], ["mun", "do"])

    def test_syllabifies_by_vowel_nucleus_english(self):
        """English words are syllabified into syllables around vowel centers."""
        # together -> to - ge - ther
        together_phones = [
            ("t", 0.0, 0.05, 0.9),
            ("ə", 0.05, 0.15, 0.9),
            ("ɡ", 0.15, 0.20, 0.9),
            ("ɛ", 0.20, 0.35, 0.9),
            ("ð", 0.35, 0.40, 0.9),
            ("ɚ", 0.40, 0.60, 0.9),
        ]
        syls = syllabify_word("together", together_phones, word_start=0.0, word_end=0.60, language="en")
        self.assertEqual(len(syls), 3)
        self.assertEqual([s.text for s in syls], ["to", "ge", "ther"])

    def test_syllable_count_never_zero_for_nonempty_word(self):
        """Every nonempty word has at least 1 syllable, even without vowels."""
        for vowelless in ["shh", "psst", "txt", "123"]:
            phones = [("s", 0.0, 0.1, 0.8), ("t", 0.1, 0.2, 0.8)]
            syls = syllabify_word(vowelless, phones, word_start=0.0, word_end=0.2)
            self.assertGreaterEqual(len(syls), 1)
            self.assertEqual("".join(s.text for s in syls), vowelless)

    def test_syllables_never_change_display_words(self):
        """Concatenating syllable texts exactly reconstructs the original word."""
        words = ["karaoke", "tokyo", "estrella", "mundo", "together", "canción", "rock"]
        for w in words:
            # Generate dummy phones with vowels
            phones = [("k", 0.0, 0.1, 0.9), ("a", 0.1, 0.3, 0.9)]
            syls = syllabify_word(w, phones, word_start=0.0, word_end=0.5)
            self.assertEqual("".join(s.text for s in syls), w)

    def test_syllable_durations_sum_to_word_duration(self):
        """Exact arithmetic invariant: sum of syllable durations equals word duration."""
        phones = [
            ("k", 0.12, 0.18, 0.9),
            ("a", 0.18, 0.45, 0.9),
            ("ɾ", 0.45, 0.52, 0.9),
            ("a", 0.52, 0.88, 0.9),
        ]
        w_start, w_end = 0.12, 0.88
        syls = syllabify_word("kara", phones, word_start=w_start, word_end=w_end)
        total_duration = sum(s.duration() for s in syls)
        self.assertTrue(math.isclose(total_duration, w_end - w_start, abs_tol=1e-9))

    def test_syllables_are_monotonic_within_word(self):
        """Syllables are strictly contiguous and monotonic without gaps or reversals."""
        phones = [
            ("k", 1.0, 1.1, 0.9),
            ("a", 1.1, 1.3, 0.9),
            ("ɾ", 1.3, 1.4, 0.9),
            ("a", 1.4, 1.6, 0.9),
            ("o", 1.6, 1.8, 0.9),
            ("k", 1.8, 1.9, 0.9),
            ("e", 1.9, 2.2, 0.9),
        ]
        syls = syllabify_word("karaoke", phones, word_start=1.0, word_end=2.2)
        self.assertEqual(syls[0].start_time, 1.0)
        self.assertEqual(syls[-1].end_time, 2.2)
        for i in range(len(syls) - 1):
            self.assertLessEqual(syls[i].start_time, syls[i].end_time)
            self.assertAlmostEqual(syls[i].end_time, syls[i + 1].start_time, places=7)


class TestSyllablesModelAndASSExport(unittest.TestCase):
    """Ring A/B: Syllable serialization and ASS export with per-syllable kf tags."""

    def test_project_roundtrip_with_and_without_syllables(self):
        """WordTiming serialization and LyricBlock roundtrip gracefully with or without syllables."""
        # 1. Without syllables (legacy / reserve engines)
        wt_legacy = WordTiming("hola", 1.0, 2.0, score=0.95)
        dict_legacy = wt_legacy.to_dict()
        self.assertNotIn("syllables", dict_legacy)
        wt_restored_legacy = WordTiming.from_dict(dict_legacy)
        self.assertIsNone(wt_restored_legacy.syllables)

        # 2. With syllables (phonemic engine)
        s1 = SyllableTiming("ho", 1.0, 1.4, score=0.95)
        s2 = SyllableTiming("la", 1.4, 2.0, score=0.95)
        wt_syllabic = WordTiming("hola", 1.0, 2.0, score=0.95, syllables=[s1, s2])
        dict_syllabic = wt_syllabic.to_dict()
        self.assertIn("syllables", dict_syllabic)
        self.assertEqual(len(dict_syllabic["syllables"]), 2)

        wt_restored = WordTiming.from_dict(dict_syllabic)
        self.assertIsNotNone(wt_restored.syllables)
        self.assertEqual(len(wt_restored.syllables), 2)
        self.assertEqual(wt_restored.syllables[0].text, "ho")
        self.assertEqual(wt_restored.syllables[1].text, "la")
        self.assertEqual(wt_restored.syllables[0].start_time, 1.0)
        self.assertEqual(wt_restored.syllables[1].end_time, 2.0)

    def test_ass_falls_back_to_word_kf_without_syllables(self):
        r"""ASS export uses traditional word-level \kf when word.syllables is None."""
        model = LyricsModel()
        block = model.add_block("Hola mundo", 0.0, 2.0)
        block.word_timings = [
            WordTiming("Hola", 0.0, 0.8),
            WordTiming("mundo", 1.0, 2.0),
        ]
        with tempfile.TemporaryDirectory() as tmpdir:
            gen = SubtitleGenerator(model, Path(tmpdir))
            effect_text = gen._apply_karaoke_effect(block)
            self.assertIn(r"{\kf80}Hola", effect_text)
            self.assertIn(r"{\kf100}mundo", effect_text)

    def test_ass_syllable_kf_matches_word_total(self):
        r"""ASS export outputs per-syllable \kf tags whose centiseconds sum to the word total."""
        model = LyricsModel()
        block = model.add_block("karaoke", 0.0, 1.0)
        # 4 syllables: ka (20cs), ra (25cs), o (30cs), ke (25cs) = 100cs total
        syls = [
            SyllableTiming("ka", 0.0, 0.20),
            SyllableTiming("ra", 0.20, 0.45),
            SyllableTiming("o", 0.45, 0.75),
            SyllableTiming("ke", 0.75, 1.00),
        ]
        block.word_timings = [
            WordTiming("karaoke", 0.0, 1.00, syllables=syls)
        ]
        with tempfile.TemporaryDirectory() as tmpdir:
            gen = SubtitleGenerator(model, Path(tmpdir))
            effect_text = gen._apply_karaoke_effect(block)
            # Must contain each syllable with \kf
            self.assertIn(r"{\kf20}ka", effect_text)
            self.assertIn(r"{\kf25}ra", effect_text)
            self.assertIn(r"{\kf30}o", effect_text)
            self.assertIn(r"{\kf25}ke", effect_text)
            # Must NOT insert spaces inside the word
            self.assertIn(r"{\kf20}ka{\kf25}ra{\kf30}o{\kf25}ke", effect_text)


if __name__ == "__main__":
    unittest.main()
