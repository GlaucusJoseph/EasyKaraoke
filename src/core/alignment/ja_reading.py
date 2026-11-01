"""Japanese script lyrics: kanji/kana → hiragana reading (furigana) → morae.

Reading uses fugashi + unidic-lite (UniDic). Each token's katakana reading from
UniDic is converted to hiragana, which is the furigana a karaoke sheet would
show above the kanji. Latin text inside a Japanese word (``baby`` in
``本音でぶつかり合おうよbaby``) has no reading and is dropped here; the
classifier keeps the word as Japanese and the English part is not timed.

Optional dependency: if fugashi is missing, ``japanese_reading`` returns ``""``
and Japanese-script words stay unaligned instead of crashing the Auto-sync.
"""

from __future__ import annotations

import re
from functools import lru_cache
from typing import Optional, Sequence

from src.core.alignment.align_text import _MORA_KANA

# Hiragana, katakana, katakana phonetic ext., CJK unified ideographs (+ ext A), iteration marks.
_JAPANESE_CHAR = re.compile(r"[぀-ヿㇰ-ㇿ㐀-䶿一-鿿ｦ-ﾟ々ヽヾ]")
_KATAKANA_TO_HIRAGANA = {chr(c): chr(c - 0x60) for c in range(0x30A1, 0x30F7)}


def is_japanese_script(word: str) -> bool:
    """True when the word contains any kana or kanji."""
    return bool(_JAPANESE_CHAR.search(word or ""))


@lru_cache(maxsize=1)
def _tagger():
    try:
        import fugashi  # type: ignore
    except ImportError:
        return None
    return fugashi.Tagger()


def _to_hiragana(text: str) -> str:
    return "".join(_KATAKANA_TO_HIRAGANA.get(c, c) for c in text)


def japanese_reading(word: str) -> str:
    """Hiragana reading of the Japanese-script part of ``word``.

    Empty string if the word has no Japanese script or no reader is installed.
    """
    if not is_japanese_script(word):
        return ""
    tagger = _tagger()
    if tagger is None:
        return ""
    out = []
    for token in tagger(word):
        surface = token.surface
        if not is_japanese_script(surface):
            continue  # Latin / punctuation inside the word: no reading
        kana = getattr(token.feature, "kana", None) or getattr(token.feature, "pron", None)
        if kana and kana != "*":
            out.append(_to_hiragana(kana))
        else:
            # Unknown word: keep the kana already in the surface (katakana → hiragana),
            # skip bare kanji that have no reading.
            kana_only = "".join(c for c in surface if re.match(r"[぀-ヿ]", c))
            out.append(_to_hiragana(kana_only))
    return "".join(out)


# Reverse of the romaji→kana table: hiragana string → canonical mora.
_KANA_TO_MORA: dict[str, str] = {}
for _mora, _kana in _MORA_KANA.items():
    if _mora in ("-",):
        continue
    _KANA_TO_MORA.setdefault(_kana, _mora)
_KANA_KEYS = sorted(_KANA_TO_MORA, key=len, reverse=True)
_SMALL_VOWEL = {"ぁ": "a", "ぃ": "i", "ぅ": "u", "ぇ": "e", "ぉ": "o"}


def kana_to_moras(reading: str) -> Optional[list[str]]:
    """Split a hiragana reading into canonical morae (``kana_to_moras("かいほう")``
    → ``["ka", "i", "ho", "u"]``). Returns None if something is unknown.

    Sokuon ``っ`` becomes ``Q``, ``ん`` becomes ``N``, the prolonging ``ー``
    repeats the previous vowel (``-``), matching ``romaji_moras``.
    """
    chunks = kana_mora_chunks(reading)
    return [mora for mora, _ in chunks] if chunks else None


def kana_mora_chunks(reading: str) -> Optional[list[tuple[str, str]]]:
    """``(mora, kana spelling)`` per mora of a hiragana reading, or None.

    ``kana_mora_chunks("つづく")`` → ``[("tsu", "つ"), ("du", "づ"), ("ku", "く")]``.
    """
    if not reading:
        return None
    chunks: list[tuple[str, str]] = []
    i = 0
    n = len(reading)
    while i < n:
        char = reading[i]
        if char == "っ":
            chunks.append(("Q", char))
            i += 1
            continue
        if char == "ー":
            chunks.append(("-", char))
            i += 1
            continue
        if char in _SMALL_VOWEL:
            # Loanword vowels written small on their own (ダセェ → da se e).
            chunks.append((_SMALL_VOWEL[char], char))
            i += 1
            continue
        for key in _KANA_KEYS:
            if reading.startswith(key, i):
                chunks.append((_KANA_TO_MORA[key], key))
                i += len(key)
                break
        else:
            # Small kana or kana outside the table: give up on this word.
            return None
    return chunks


def reading_for_word(word: str) -> Optional[tuple[str, list[str]]]:
    """``(hiragana, morae)`` for a Japanese-script word, or None."""
    reading = japanese_reading(word)
    morae = kana_to_moras(reading)
    if not morae:
        return None
    return reading, morae


def readings_for_line(words: Sequence[str]) -> list[Optional[str]]:
    """Per-word hiragana readings for a line, None where there is no reading."""
    return [japanese_reading(w) or None for w in words]
