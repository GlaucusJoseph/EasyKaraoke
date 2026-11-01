"""Japanese script lyrics (kanji/kana) → furigana reading → morae."""

import pytest

fugashi = pytest.importorskip("fugashi")

from src.core.alignment.align_text import classify_block_words  # noqa: E402
from src.core.alignment.ja_reading import (  # noqa: E402
    is_japanese_script,
    japanese_reading,
    kana_to_moras,
)


def test_is_japanese_script_detects_kanji_and_kana_only():
    assert is_japanese_script("静寂")
    assert is_japanese_script("ただ")
    assert not is_japanese_script("baby")
    assert not is_japanese_script("seijaku")


def test_reading_is_furigana_hiragana():
    assert japanese_reading("静寂") == "せいじゃく"
    assert japanese_reading("解放") == "かいほう"
    assert japanese_reading("勘違い") == "かんちがい"


def test_unknown_katakana_word_keeps_its_kana():
    # UniDic has no reading for ダセェ; the katakana surface must still count.
    assert "だせぇ" in japanese_reading("ダセェ")


def test_reading_drops_latin_inside_word():
    assert japanese_reading("baby") == ""
    assert "baby" not in japanese_reading("本音でぶつかり合おうよbaby")


def test_kana_to_moras_handles_sokuon_n_and_yoon():
    assert kana_to_moras("かいほう") == ["ka", "i", "ho", "u"]
    assert kana_to_moras("せいじゃく") == ["se", "i", "ja", "ku"]
    assert kana_to_moras("っ") == ["Q"]
    assert kana_to_moras("ん") == ["N"]
    assert kana_to_moras("ー") == ["-"]
    assert kana_to_moras("だせぇ") == ["da", "se", "e"]
    assert kana_to_moras("") is None


def test_classify_japanese_word_is_ja_with_kana_not_romaji():
    (word,) = classify_block_words(["静寂の中"])
    assert word.lang == "ja"
    assert word.kana == "せいじゃくのなか"
    assert word.moras[:4] == ("se", "i", "ja", "ku")


def test_classify_mixed_japanese_and_english_line():
    words = classify_block_words(["本音でぶつかり合おうよbaby", "yo"])
    assert words[0].lang == "ja"
    assert "baby" not in words[0].kana


def test_romaji_lines_unchanged():
    words = classify_block_words(["seijaku", "no", "naka"])
    assert [w.lang for w in words] == ["ja", "ja", "ja"]
    assert words[0].kana == "せいじゃく"
