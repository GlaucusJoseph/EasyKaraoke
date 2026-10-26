"""Capa T: romaji morae, kana, ja/en classification, karaoke syllables (Ring A)."""

import pytest

from src.core.alignment.align_text import (
    acronym_letters,
    classify_block_words,
    mora_display_syllables,
    moras_to_kana,
    romaji_moras,
    spoken_text,
)


@pytest.mark.parametrize(
    "word,moras",
    [
        ("ikken", ["i", "Q", "ke", "N"]),
        ("Kamitsuita", ["ka", "mi", "tsu", "i", "ta"]),
        ("kēsu", ["ke", "-", "su"]),
        ("myōjō", ["myo", "-", "jo", "-"]),
        ("shinnen", ["shi", "N", "ne", "N"]),
        ("onna", ["o", "N", "na"]),
        ("matcha", ["ma", "Q", "cha"]),
        ("si", ["shi"]),
        ("doushita?", ["do", "u", "shi", "ta"]),
    ],
)
def test_romaji_moras(word, moras):
    assert romaji_moras(word) == moras


@pytest.mark.parametrize("word", ["Bye", "way!", "High", "break", "", "!!"])
def test_non_romaji_returns_none(word):
    assert romaji_moras(word) is None


def test_kana_long_vowels_and_specials():
    assert moras_to_kana(["myo", "-", "jo", "-"]) == "みょうじょう"
    assert moras_to_kana(["i", "Q", "ke", "N"]) == "いっけん"


@pytest.mark.parametrize(
    "word,syllables",
    [
        ("ikken", ["ik", "ken"]),
        ("Hyakubun", ["Hya", "ku", "bun"]),
        ("kēsu", ["kē", "su"]),
        ("doushita?", ["do", "u", "shi", "ta?"]),
        ("ronpa", ["ron", "pa"]),
        ("tte", ["tte"]),
        ("Bye", ["Bye"]),
    ],
)
def test_display_syllables_keep_spelling(word, syllables):
    assert mora_display_syllables(word) == syllables
    assert "".join(mora_display_syllables(word)) == word


def _langs(line):
    return [w.lang for w in classify_block_words(line.split())]


def test_english_phrases_inside_japanese_line():
    assert _langs("Sugu utsu nomu No way!") == ["ja", "ja", "ja", "en", "en"]
    assert _langs("konya So High") == ["ja", "en", "en"]
    assert _langs("By Bye Bye Bye BY bye bye bye") == ["en"] * 8


def test_ambiguous_particle_stays_japanese():
    assert _langs("Ake no myōjō bakerō") == ["ja", "ja", "ja", "ja"]


def test_acronyms_are_spelled_with_japanese_letter_names():
    words = classify_block_words("OPP kojinsa O.A".split())
    assert [w.kana for w in words] == ["おおぴいぴい", "こじんさ", "おおええ"]
    assert spoken_text("OVA") == "oo bui ee"
    assert mora_display_syllables("OPP") == ["O", "P", "P"]
    assert mora_display_syllables('"O.A!') == ['"O.', "A!"]


@pytest.mark.parametrize("word", ["BY", "NO", "TOKYO", "Bye", "ok"])
def test_words_that_are_not_acronyms(word):
    assert acronym_letters(word) is None
