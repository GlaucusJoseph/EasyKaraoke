"""Which karaoke profile a song gets: Japanese (hybrid) or other (w2v-BERT).

The language preference may be "Auto". The lyrics decide then, and they also
protect Japanese projects from a wrong preference: a song whose lyrics are
clearly Japanese always gets the Japanese profile.

Japanese evidence (calibrated 2026-11-08): Japanese script stored with the
block (``alt_text`` / ``reading_text``), kana or kanji in the timing text, or
romaji for >= ``ROMAJI_MIN_SHARE`` of the words. Own Japanese projects without
Japanese script score 0.85-0.93; JamendoLyrics es/fr/de/en score <= 0.51.
"""

from __future__ import annotations

from typing import Optional, Sequence

from src.models import LyricBlock

ROMAJI_MIN_SHARE = 0.6
AUTO_VALUES = ("", "auto")


def lyrics_look_japanese(blocks: Sequence[LyricBlock]) -> bool:
    from src.core.alignment.align_text import classify_block_words
    from src.core.alignment.ja_reading import is_japanese_script

    if any((b.alt_text or "").strip() or (b.reading_text or "").strip() for b in blocks):
        return True
    words = [w for b in blocks for w in b.get_words()]
    if any(is_japanese_script(w) for w in words):
        return True
    counted = japanese = 0
    for block in blocks:
        for word in classify_block_words(block.get_words()):
            if word.lang == "none":
                continue
            counted += 1
            japanese += word.lang == "ja"
    return counted > 0 and japanese / counted >= ROMAJI_MIN_SHARE


def resolve_karaoke_language(
    blocks: Sequence[LyricBlock], requested: Optional[str]
) -> tuple[str, str]:
    """``(language, source)`` for the karaoke engine.

    ``language`` is ``"ja"`` or the requested code (``"auto"`` when unknown);
    ``source`` is ``"user"`` (preference used as given) or ``"detected"``.
    """
    lang = (requested or "").strip().lower()
    if lang.startswith("ja"):
        return "ja", "user"
    if lyrics_look_japanese(blocks):
        return "ja", "detected"
    if lang in AUTO_VALUES:
        return "auto", "detected"
    return lang, "user"
