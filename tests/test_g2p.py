"""Tests for G2P (Grapheme-to-Phoneme) and PhonemicUnitizer (Fase 1).

Ring A / Ring B: Pure unit and mock tests. Does NOT require espeak-ng binary
or phonemizer library to be installed in the CI environment.
"""

from __future__ import annotations

import unittest
from unittest.mock import patch

from src.core.alignment.base import AlignToken
from src.core.alignment.g2p import (
    ESPEAK_BLANK_ID,
    ESPEAK_STAR_ID,
    ESPEAK_VOCAB,
    IPA_FOLD_MAP,
    G2PUnavailableError,
    PhonemicUnitizer,
    fold_ipa_phone,
    is_espeak_available,
    is_phonemizer_available,
    normalize_g2p_language,
    prepare_phonemic_tokens,
    romaji_to_ipa,
    text_to_ipa,
    tokenize_ipa_string,
    wildcard_unit_rate,
)
from src.models import LyricBlock

# Golden transcription fixtures for Spanish, English, and Japanese
KNOWN_TRANSCRIPTIONS: dict[tuple[str, str], list[str]] = {
    ("es", "hola"): ["o", "l", "a"],
    ("es", "mundo"): ["m", "u", "n", "d", "o"],
    ("es", "cantar"): ["k", "a", "n", "t", "a", "ɾ"],
    ("en", "sing"): ["s", "ɪ", "ŋ"],
    ("en", "voice"): ["v", "ɔɪ", "s"],
    ("en", "beat"): ["b", "iː", "t"],
    ("ja", "sakura"): ["s", "a", "k", "ɯ", "ɾ", "a"],
    ("ja", "karaoke"): ["k", "a", "ɾ", "a", "o", "k", "e"],
}


def _mock_g2p_provider(word: str, language: str) -> list[str]:
    """Mock G2P provider returning golden IPA transcriptions for known words."""
    norm_lang = language.split("-")[0].lower()
    key = (norm_lang, word.lower())
    if key in KNOWN_TRANSCRIPTIONS:
        return list(KNOWN_TRANSCRIPTIONS[key])
    # Fallback mock: break characters into simple ASCII IPA
    return list(word.lower())


class TestG2PContractsAndDegradation(unittest.TestCase):
    """Ring A: Typed error handling, environment detection, and boundaries."""

    def test_g2p_raises_typed_error_without_espeak_binary(self):
        """When espeak-ng is not available, text_to_ipa raises G2PUnavailableError."""
        with (
            patch("src.core.alignment.g2p.is_espeak_available", return_value=False),
            patch("src.core.alignment.g2p.is_phonemizer_available", return_value=True),
        ):
            with self.assertRaises(G2PUnavailableError) as ctx:
                text_to_ipa("hola", language="es")
            self.assertIn("espeak", str(ctx.exception).lower())

    def test_g2p_raises_typed_error_without_phonemizer_lib(self):
        """When phonemizer Python library is missing, raises G2PUnavailableError."""
        with (
            patch("src.core.alignment.g2p.is_phonemizer_available", return_value=False),
            patch("src.core.alignment.g2p.is_espeak_available", return_value=True),
        ):
            with self.assertRaises(G2PUnavailableError) as ctx:
                text_to_ipa("hola", language="es")
            self.assertIn("phonemizer", str(ctx.exception).lower())

    def test_g2p_unavailable_error_inheritance(self):
        """G2PUnavailableError must be a RuntimeError for typed catching."""
        self.assertTrue(issubclass(G2PUnavailableError, RuntimeError))

    def test_normalize_g2p_language(self):
        """Language codes map correctly to espeak-ng language tags."""
        self.assertEqual(normalize_g2p_language("es"), "es")
        self.assertEqual(normalize_g2p_language("es-ES"), "es")
        self.assertEqual(normalize_g2p_language("en"), "en-us")
        self.assertEqual(normalize_g2p_language("en-US"), "en-us")
        self.assertEqual(normalize_g2p_language("ja"), "ja")
        self.assertEqual(normalize_g2p_language("de"), "de")
        self.assertEqual(normalize_g2p_language("fr"), "fr-fr")
        self.assertEqual(normalize_g2p_language("it"), "it")
        self.assertEqual(normalize_g2p_language("pt"), "pt-br")

    def test_latin_script_language_maps_to_espeak_safe_voice(self):
        """Script names from detect_script() must map to voices espeak-ng accepts."""
        self.assertEqual(normalize_g2p_language("latin"), "en-us")
        self.assertNotEqual(normalize_g2p_language("latin"), "latin")
        self.assertEqual(normalize_g2p_language("greek"), "el")
        self.assertEqual(normalize_g2p_language("arabic"), "ar")
        self.assertEqual(normalize_g2p_language("hangul"), "ko")
        self.assertEqual(normalize_g2p_language("cjk"), "cmn")
        self.assertEqual(normalize_g2p_language("kana"), "ja")
        self.assertEqual(normalize_g2p_language("cyrillic"), "ru")


class TestIPAFoldTableAndVocabulary(unittest.TestCase):
    """Ring A: IPA fold table, vocabulary coverage, and normalization."""

    def test_espeak_vocab_has_392_tokens(self):
        """wav2vec2-lv-60-espeak-cv-ft vocabulary must contain exactly 392 classes."""
        self.assertEqual(len(ESPEAK_VOCAB), 392)
        self.assertEqual(ESPEAK_BLANK_ID, 0)
        self.assertEqual(ESPEAK_VOCAB["<pad>"], 0)
        self.assertEqual(ESPEAK_VOCAB["<s>"], 1)
        self.assertEqual(ESPEAK_VOCAB["</s>"], 2)
        self.assertEqual(ESPEAK_STAR_ID, 3)
        self.assertEqual(ESPEAK_VOCAB["<unk>"], 3)

    def test_ipa_fold_table_covers_model_vocabulary(self):
        """Every target phoneme produced by fold_ipa_phone exists in ESPEAK_VOCAB."""
        for raw_symbol, folded_target in IPA_FOLD_MAP.items():
            self.assertIn(
                folded_target,
                ESPEAK_VOCAB,
                f"Fold target {folded_target!r} (from {raw_symbol!r}) is not in ESPEAK_VOCAB",
            )

    def test_fold_ipa_strips_stress_and_ties(self):
        """Stress marks and tie bars are stripped without corrupting phonemes."""
        self.assertEqual(fold_ipa_phone("ˈs"), "s")
        self.assertEqual(fold_ipa_phone("ˌt"), "t")
        self.assertEqual(fold_ipa_phone("t͡ʃ"), "tʃ")
        self.assertEqual(fold_ipa_phone("d͡ʒ"), "dʒ")
        self.assertEqual(fold_ipa_phone("t͡s"), "ts")

    def test_fold_ipa_maps_precomposed_nasals(self):
        """Precomposed nasal vowels fold to the model's decomposed counterparts."""
        self.assertEqual(fold_ipa_phone("ã"), "a\u0303")
        self.assertEqual(fold_ipa_phone("ẽ"), "e\u0303")
        self.assertEqual(fold_ipa_phone("õ"), "o\u0303")
        self.assertIn("a\u0303", ESPEAK_VOCAB)
        self.assertIn("e\u0303", ESPEAK_VOCAB)
        self.assertIn("o\u0303", ESPEAK_VOCAB)

    def test_tokenize_ipa_string(self):
        """Tokenize space-separated or compound IPA string into model tokens."""
        # Space-separated
        self.assertEqual(
            tokenize_ipa_string("o l a"),
            ["o", "l", "a"],
        )
        # Affricates and long vowels preserved
        self.assertEqual(
            tokenize_ipa_string("tʃ a ŋ k"),
            ["tʃ", "a", "ŋ", "k"],
        )
        self.assertEqual(
            tokenize_ipa_string("b iː t"),
            ["b", "iː", "t"],
        )


class TestPhonemicUnitizer(unittest.TestCase):
    """Ring A / Ring B: PhonemicUnitizer protocol, word indexing, and stars."""

    def test_text_to_ipa_matches_known_transcription(self):
        """Golden test: known words in es/en/ja produce expected IPA phoneme sequence."""
        for (lang, word), expected_ipa in KNOWN_TRANSCRIPTIONS.items():
            result = text_to_ipa(word, language=lang, g2p_provider=_mock_g2p_provider)
            self.assertEqual(
                result,
                expected_ipa,
                f"Word {word!r} in {lang} produced {result}, expected {expected_ipa}",
            )

    def test_g2p_preserves_word_index(self):
        """Unitizer preserves block_id and word_index on every emitted lyric token."""
        unitizer = PhonemicUnitizer(
            language="es",
            g2p_provider=_mock_g2p_provider,
        )
        blocks = [
            LyricBlock(id=1, text="hola mundo", start_time=0.0, end_time=4.0),
            LyricBlock(id=2, text="cantar", start_time=5.0, end_time=8.0),
        ]
        tokens = unitizer.unitize(blocks, stars_between=2)

        lyric_tokens = [t for t in tokens if t.kind == "lyric"]
        self.assertTrue(lyric_tokens)

        # Block 1 word 0: "hola" -> ['o', 'l', 'a']
        b1_w0 = [t for t in lyric_tokens if t.block_id == 1 and t.word_index == 0]
        self.assertEqual([t.unit for t in b1_w0], ["o", "l", "a"])

        # Block 1 word 1: "mundo" -> ['m', 'u', 'n', 'd', 'o']
        b1_w1 = [t for t in lyric_tokens if t.block_id == 1 and t.word_index == 1]
        self.assertEqual([t.unit for t in b1_w1], ["m", "u", "n", "d", "o"])

        # Block 2 word 0: "cantar" -> ['k', 'a', 'n', 't', 'a', 'ɾ']
        b2_w0 = [t for t in lyric_tokens if t.block_id == 2 and t.word_index == 0]
        self.assertEqual([t.unit for t in b2_w0], ["k", "a", "n", "t", "a", "ɾ"])

    def test_unitizer_inserts_stars_between_blocks(self):
        """Stars are inserted at start and between consecutive blocks."""
        unitizer = PhonemicUnitizer(
            language="es",
            g2p_provider=_mock_g2p_provider,
        )
        blocks = [
            LyricBlock(id=1, text="hola", start_time=0.0, end_time=2.0),
            LyricBlock(id=2, text="mundo", start_time=3.0, end_time=5.0),
        ]
        tokens = unitizer.unitize(blocks, stars_between=3)

        # Leading star
        self.assertEqual(tokens[0].kind, "star")

        # Trailing stars after block 1 and block 2
        star_indices = [idx for idx, t in enumerate(tokens) if t.kind == "star"]
        self.assertGreaterEqual(len(star_indices), 7)  # 1 initial + 3 + 3

    def test_unitizer_raises_for_empty_blocks(self):
        """Blocks with no usable lyric text raise ValueError."""
        unitizer = PhonemicUnitizer(language="es", g2p_provider=_mock_g2p_provider)
        with self.assertRaises(ValueError):
            unitizer.unitize([LyricBlock(id=1, text="  ---  ", start_time=0.0, end_time=1.0)])

    def test_unitizer_fails_with_typed_error_when_backend_unavailable(self):
        """When espeak is missing and no mock provided, unitize raises G2PUnavailableError."""
        unitizer = PhonemicUnitizer(language="es")  # No mock injected
        with patch("src.core.alignment.g2p.is_espeak_available", return_value=False):
            with self.assertRaises(G2PUnavailableError):
                unitizer.unitize([LyricBlock(id=1, text="hola", start_time=0.0, end_time=2.0)])

    def test_g2p_per_word_isolation(self):
        """A single word that fails G2P emits <star> and does not abort the rest."""

        def fake_text_to_ipa(word, language="es", *, g2p_provider=None):
            if word.lower() == "utakata":
                raise G2PUnavailableError('language "latin" is not supported')
            return _mock_g2p_provider(word, language)

        unitizer = PhonemicUnitizer(language="latin")
        blocks = [
            LyricBlock(id=1, text="Utakata hola mundo", start_time=0.0, end_time=4.0),
        ]
        with patch("src.core.alignment.g2p.text_to_ipa", side_effect=fake_text_to_ipa):
            with self.assertLogs("src.core.alignment.g2p", level="WARNING") as log_ctx:
                tokens = unitizer.unitize(blocks)

        lyric_tokens = [t for t in tokens if t.kind == "lyric"]
        star_tokens = [t for t in tokens if t.kind == "star"]
        self.assertGreaterEqual(len(star_tokens), 1)
        self.assertTrue(any("Utakata" in msg or "utakata" in msg.lower() for msg in log_ctx.output))

        hola = [t.unit for t in lyric_tokens if t.word_index == 1]
        mundo = [t.unit for t in lyric_tokens if t.word_index == 2]
        self.assertEqual(hola, ["h", "o", "l", "a"])
        self.assertEqual(mundo, ["m", "u", "n", "d", "o"])
        self.assertFalse(any(t.word_index == 0 and t.kind == "lyric" for t in tokens))

    def test_text_to_ipa_ja_oa_abbreviation_not_romaji_vowels(self):
        """text_to_ipa('O.A', language='ja') must not produce ['o','a'].

        After the fix, either returns None / empty (espeak unavailable)
        or falls through to en-us and produces a valid English pronunciation.
        """
        # Patch espeak as unavailable so we can test the routing logic cleanly
        with patch("src.core.alignment.g2p.is_phonemizer_available", return_value=False):
            with patch("src.core.alignment.g2p.is_espeak_available", return_value=False):
                # Before fix: text_to_ipa("O.A", "ja") returns ["o","a"] (romaji path)
                # After fix: raises G2PUnavailableError (routed to en-us, but espeak unavailable)
                try:
                    result = text_to_ipa("O.A", language="ja")
                    # If we reach here without error, the romaji bug is still present
                    self.assertNotEqual(
                        result,
                        ["o", "a"],
                        "O.A was incorrectly routed to romaji and parsed as ['o','a']",
                    )
                except G2PUnavailableError:
                    pass  # Expected after fix: en-us path was taken, espeak unavailable


class TestPreparePhonemicTokens(unittest.TestCase):
    """Ring A: CTC target ID encoding and wildcard rate."""

    def test_prepare_phonemic_tokens_maps_to_target_ids(self):
        """AlignTokens convert to valid target IDs; stars map to ESPEAK_STAR_ID."""
        raw_tokens = [
            AlignToken(kind="star"),
            AlignToken(kind="lyric", unit="o", block_id=1, word_index=0),
            AlignToken(kind="lyric", unit="l", block_id=1, word_index=0),
            AlignToken(kind="lyric", unit="a", block_id=1, word_index=0),
            AlignToken(kind="star"),
        ]
        tokens, target_ids = prepare_phonemic_tokens(raw_tokens)
        self.assertEqual(len(tokens), 5)
        self.assertEqual(len(target_ids), 5)
        self.assertEqual(target_ids[0], ESPEAK_STAR_ID)
        self.assertEqual(target_ids[1], ESPEAK_VOCAB["o"])
        self.assertEqual(target_ids[2], ESPEAK_VOCAB["l"])
        self.assertEqual(target_ids[3], ESPEAK_VOCAB["a"])
        self.assertEqual(target_ids[4], ESPEAK_STAR_ID)

    def test_wildcard_unit_rate_calculation(self):
        """wildcard_unit_rate accurately tracks fraction of OOV/wildcard lyric tokens."""
        raw_tokens = [
            AlignToken(kind="star"),
            AlignToken(kind="lyric", unit="o", block_id=1, word_index=0),
            AlignToken(kind="lyric", unit="UNMAPPABLE_XYZ", block_id=1, word_index=0),
            AlignToken(kind="star"),
        ]
        tokens, target_ids = prepare_phonemic_tokens(raw_tokens)
        rate = wildcard_unit_rate(tokens, target_ids)
        # 1 unmappable lyric token out of 2 total lyric tokens = 0.5 (stars not counted in denominator)
        self.assertAlmostEqual(rate, 0.5)


class TestRomajiToIPA(unittest.TestCase):
    """Ring A: Pure Romaji-to-IPA mapping and English loanword fallback."""

    def test_romaji_to_ipa_matches_japanese_phonology(self):
        """Standard Romaji words convert directly to expected model IPA tokens."""
        expected = {
            "sakura": ["s", "a", "k", "ɯ", "ɾ", "a"],
            "karaoke": ["k", "a", "ɾ", "a", "o", "k", "e"],
            "utakata": ["ɯ", "t", "a", "k", "a", "t", "a"],
            "hojicha": ["h", "o", "dʑ", "i", "tɕ", "a"],
            "mattari": ["m", "a", "t", "t", "a", "ɾ", "i"],
            "shite": ["ɕ", "i", "t", "e"],
            "doushita": ["d", "oː", "ɕ", "i", "t", "a"],
            "kēsu": ["k", "eː", "s", "ɯ"],
            "kanzen": ["k", "a", "n", "z", "e", "n"],
            "hyakubun": ["ç", "a", "k", "ɯ", "b", "ɯ", "n"],
        }
        for word, expected_phones in expected.items():
            result = romaji_to_ipa(word)
            self.assertEqual(result, expected_phones, f"Failed for {word}")
            for p in result:
                self.assertIn(p, ESPEAK_VOCAB, f"Phone {p!r} from {word} not in ESPEAK_VOCAB")

    def test_romaji_to_ipa_expands_digits(self):
        """Digits in Romaji phrases expand to Japanese readings."""
        result = romaji_to_ipa("1・2")
        self.assertEqual(result, ["i", "tɕ", "i", "n", "i"])

    def test_romaji_to_ipa_rejects_english_words(self):
        """English loanwords that violate Romaji phonotactics return None."""
        self.assertIsNone(romaji_to_ipa("break"))
        self.assertIsNone(romaji_to_ipa("always"))
        self.assertIsNone(romaji_to_ipa("friday"))
        self.assertIsNone(romaji_to_ipa("thursday"))
        self.assertIsNone(romaji_to_ipa("yeah"))
        self.assertIsNone(romaji_to_ipa("bye"))
        self.assertIsNone(romaji_to_ipa("Bye"))

    def test_text_to_ipa_ja_uses_romaji_purely(self):
        """text_to_ipa for Japanese romaji works purely without needing espeak-ng."""
        result = text_to_ipa("sakura", language="ja")
        self.assertEqual(result, ["s", "a", "k", "ɯ", "ɾ", "a"])

    def test_romaji_to_ipa_rejects_bye_as_english(self):
        """'bye' must return None so en-us fallback handles it, not romaji びぇ."""
        # Currently FAILS: returns ["b", "j", "e"] (mora map entry for びぇ)
        # Will PASS after removing "bye" from _ROMAJI_MORA_MAP
        self.assertIsNone(romaji_to_ipa("bye"))
        self.assertIsNone(romaji_to_ipa("Bye"))

    def test_romaji_to_ipa_still_handles_bya_byu_byo(self):
        """Removing 'bye' must not affect real yōon び variants."""
        self.assertEqual(romaji_to_ipa("bya"), ["b", "j", "a"])
        self.assertEqual(romaji_to_ipa("byu"), ["b", "j", "ɯ"])
        self.assertEqual(romaji_to_ipa("byo"), ["b", "j", "o"])
        for phone in romaji_to_ipa("bya"):
            self.assertIn(phone, ESPEAK_VOCAB)

    def test_text_to_ipa_ja_abbreviation_does_not_parse_as_romaji(self):
        """Abbreviations like 'O.A' must not be tokenized as Japanese vowels.

        sanitize_text_for_ctc("O.A") produces "O A"; the two-vowel sequence
        ["o","a"] is phonetically wrong for an English abbreviation.
        After the fix, the path falls through to en-us (or star if unavailable).
        """
        from src.core.alignment.units import sanitize_text_for_ctc

        # Document the sanitize behavior (must remain unchanged):
        self.assertEqual(sanitize_text_for_ctc("O.A"), "O A")
        # Document that "O A" parses as romaji (the root cause):
        self.assertEqual(romaji_to_ipa("O A"), ["o", "a"])  # bug carrier
        # This test passes today because it documents the current state.
        # The fix happens in text_to_ipa, not in romaji_to_ipa itself.


class TestTextToIpaJaCodeSwitch(unittest.TestCase):
    """Ring A: Verify that abbreviations and code-switch words route correctly."""

    def test_oa_abbreviation_does_not_produce_romaji_vowels(self):
        """'O.A' in a ja song must NOT produce ['o','a'] romaji tokens."""
        with (
            patch("src.core.alignment.g2p.is_phonemizer_available", return_value=False),
            patch("src.core.alignment.g2p.is_espeak_available", return_value=False),
        ):
            with self.assertRaises(G2PUnavailableError):
                # After fix: routes to en-us, espeak unavailable → raises
                text_to_ipa("O.A", language="ja")

    def test_ne_with_exclamation_still_romaji(self):
        """'ne!' in a ja song must still produce romaji ['n','e'] (trailing punct only)."""
        result = text_to_ipa("ne!", language="ja")
        self.assertEqual(result, ["n", "e"])

    def test_dj_abbreviation_routes_to_english(self):
        """'D.J.' is an abbreviation; must not be parsed as romaji."""
        with (
            patch("src.core.alignment.g2p.is_phonemizer_available", return_value=False),
            patch("src.core.alignment.g2p.is_espeak_available", return_value=False),
        ):
            with self.assertRaises(G2PUnavailableError):
                text_to_ipa("D.J.", language="ja")

    def test_plain_romaji_word_not_affected(self):
        """Plain romaji words (no internal punct) still use romaji path."""
        result = text_to_ipa("tamaranai", language="ja")
        # Expected: pure romaji parse, no espeak needed
        self.assertIsNotNone(result)
        self.assertGreater(len(result), 0)


if __name__ == "__main__":
    unittest.main()
