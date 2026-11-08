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

# Project ``song_language`` values (stored in project.json).
SONG_LANGUAGE_AUTO = "auto"
SONG_LANGUAGE_JA = "ja"
SONG_LANGUAGE_MULTI = "multi"
SONG_LANGUAGES = (SONG_LANGUAGE_AUTO, SONG_LANGUAGE_JA, SONG_LANGUAGE_MULTI)


def normalize_song_language(value: object) -> str:
    return value if value in SONG_LANGUAGES else SONG_LANGUAGE_AUTO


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


# Frequent function words per language. Shared words (e.g. "que", "la") score
# for every language that has them; the winner must clearly beat the runner-up.
_FUNCTION_WORDS = {
    "es": (
        "el la los las que y en un una es por con para mi tu me te se lo como más "
        "pero yo todo cuando porque está eres soy quiero mí sí hay esta este nada "
        "del al muy sin ya donde también siempre"
    ),
    "en": (
        "the and you i to of in it is my me that your on for we be don't i'm can "
        "all with so just know are what this but it's like when will your'e oh "
        "never got let"
    ),
    "de": (
        "und ich die der das du nicht ist ein eine mich mir dich dir wir es zu auf "
        "mit sie den dem auch noch nur wie was wenn bin hab kann sich ein immer "
        "kein mein dein"
    ),
    "fr": (
        "le la les et je tu de un une des pas qui est dans pour mon ma moi toi sur "
        "ne on nous vous il elle c'est j'ai plus au avec tout mais comme suis "
        "ce sont fait"
    ),
    "it": (
        "il di che e la un una non per mi ti sono sei io ma con come più della nel "
        "tutto questo anche ho gli le cosa"
    ),
    "pt": (
        "o os as que e não um uma eu você meu minha com para por mais mas se tudo "
        "ao do da no na é sou também"
    ),
}
_FUNCTION_SETS = {lang: frozenset(words.split()) for lang, words in _FUNCTION_WORDS.items()}
DETECT_MIN_HITS = 8
DETECT_MIN_RATIO = 1.3


def _tokens(text: str) -> list[str]:
    import re
    import unicodedata

    text = unicodedata.normalize("NFKC", text).lower().replace("’", "'")
    tokens: list[str] = []
    for raw in re.findall(r"[^\W\d_]+(?:'[^\W\d_]+)*'?", text):
        tokens.append(raw)
        if "'" in raw:  # c'est → c'est, c, est
            tokens.extend(part for part in raw.split("'") if part)
    return tokens


def detect_lyrics_language(blocks: Sequence[LyricBlock]) -> Optional[str]:
    """Main language of non-Japanese lyrics (es/en/de/fr/it/pt) or None.

    Counts frequent function words; None when there are too few or no
    language clearly wins (mixed lyrics). Only used to fine-tune timing.
    """
    tokens = _tokens(" ".join(b.text or "" for b in blocks))
    scores = sorted(
        ((sum(t in words for t in tokens), lang) for lang, words in _FUNCTION_SETS.items()),
        reverse=True,
    )
    (best, lang), (second, _) = scores[0], scores[1]
    if best < DETECT_MIN_HITS or best < DETECT_MIN_RATIO * second:
        return None
    return lang


def resolve_karaoke_language(
    blocks: Sequence[LyricBlock], requested: Optional[str]
) -> tuple[str, str]:
    """``(language, source)`` for the karaoke engine.

    ``requested`` is the project's song language: ``auto`` (default),
    ``ja`` (Japanese models) or ``multi`` (multilingual model), or a legacy
    language code. A manual choice is always respected; only ``auto`` looks
    at the lyrics. ``language`` is ``"ja"``, a detected / given code, or
    ``"auto"`` when the language of non-Japanese lyrics is unclear.
    ``source`` is ``"user"`` or ``"detected"``.
    """
    lang = (requested or "").strip().lower()
    if lang.startswith("ja"):
        return "ja", "user"
    if lang == SONG_LANGUAGE_MULTI:
        return detect_lyrics_language(blocks) or "auto", "user"
    if lang in AUTO_VALUES:
        if lyrics_look_japanese(blocks):
            return "ja", "detected"
        return detect_lyrics_language(blocks) or "auto", "detected"
    return lang, "user"


def alignment_language_for(
    blocks: Sequence[LyricBlock], song_language: Optional[str]
) -> Optional[str]:
    """Language code for the single-model fallback engines (None = their auto)."""
    lang = (song_language or "").strip().lower()
    if lang.startswith("ja"):
        return "ja"
    if lang in AUTO_VALUES or lang == SONG_LANGUAGE_MULTI:
        if lang != SONG_LANGUAGE_MULTI and lyrics_look_japanese(blocks):
            return "ja"
        return detect_lyrics_language(blocks)
    return lang
