"""Per-word alignment text for romaji lyrics (Capa T, PLAN_AUTO_SYNC_HIBRIDO).

Display lyrics stay untouched. Each display word gets:

- ``lang``: ``"ja"`` (parsable romaji) or ``"en"`` (loanword / English line);
- ``moras``: canonical romaji morae (``["ka", "mi", "Q", "te"]``; ``Q`` = sokuon,
  ``N`` = moraic nasal, ``-`` = long vowel) — also the karaoke syllable units;
- ``kana``: hiragana rendering for Whisper (English words keep Latin text);
- ``latin``: lowercase ``a-z`` text for romanized CTC (MMS_FA).

Pure module: no torch / whisper.
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass
from typing import Optional, Sequence

_VOWELS = "aiueo"

# Canonical mora → hiragana. Variants (Kunrei / Nihon-shiki) map onto these keys.
_MORA_KANA: dict[str, str] = {
    "a": "あ", "i": "い", "u": "う", "e": "え", "o": "お",
    "ka": "か", "ki": "き", "ku": "く", "ke": "け", "ko": "こ",
    "ga": "が", "gi": "ぎ", "gu": "ぐ", "ge": "げ", "go": "ご",
    "sa": "さ", "shi": "し", "su": "す", "se": "せ", "so": "そ",
    "za": "ざ", "ji": "じ", "zu": "ず", "ze": "ぜ", "zo": "ぞ",
    "ta": "た", "chi": "ち", "tsu": "つ", "te": "て", "to": "と",
    "da": "だ", "di": "ぢ", "du": "づ", "de": "で", "do": "ど",
    "na": "な", "ni": "に", "nu": "ぬ", "ne": "ね", "no": "の",
    "ha": "は", "hi": "ひ", "fu": "ふ", "he": "へ", "ho": "ほ",
    "ba": "ば", "bi": "び", "bu": "ぶ", "be": "べ", "bo": "ぼ",
    "pa": "ぱ", "pi": "ぴ", "pu": "ぷ", "pe": "ぺ", "po": "ぽ",
    "ma": "ま", "mi": "み", "mu": "む", "me": "め", "mo": "も",
    "ya": "や", "yu": "ゆ", "yo": "よ",
    "ra": "ら", "ri": "り", "ru": "る", "re": "れ", "ro": "ろ",
    "wa": "わ", "wo": "を", "wi": "うぃ", "we": "うぇ",
    "fa": "ふぁ", "fi": "ふぃ", "fe": "ふぇ", "fo": "ふぉ",
    "va": "ゔぁ", "vi": "ゔぃ", "vu": "ゔ", "ve": "ゔぇ", "vo": "ゔぉ",
    "ti": "てぃ", "tu": "とぅ", "dhi": "でぃ", "she": "しぇ", "je": "じぇ",
    "che": "ちぇ", "tse": "つぇ", "tsa": "つぁ", "ye": "いぇ",
    "N": "ん", "Q": "っ", "-": "ー",
}
for _row, _kana in (
    ("ky", "き"), ("gy", "ぎ"), ("ny", "に"), ("hy", "ひ"), ("by", "び"),
    ("py", "ぴ"), ("my", "み"), ("ry", "り"),
):
    for _v, _small in (("a", "ゃ"), ("u", "ゅ"), ("o", "ょ")):
        _MORA_KANA[_row + _v] = _kana + _small
for _row, _kana in (("sh", "し"), ("ch", "ち"), ("j", "じ")):
    for _v, _small in (("a", "ゃ"), ("u", "ゅ"), ("o", "ょ")):
        _MORA_KANA[_row + _v] = _kana + _small

_ALIASES: dict[str, str] = {
    "si": "shi", "zi": "ji", "tu": "tsu", "hu": "fu",
    "sya": "sha", "syu": "shu", "syo": "sho",
    "tya": "cha", "tyu": "chu", "tyo": "cho", "cya": "cha", "cyu": "chu", "cyo": "cho",
    "zya": "ja", "zyu": "ju", "zyo": "jo", "jya": "ja", "jyu": "ju", "jyo": "jo",
    "dya": "ja", "dyu": "ju", "dyo": "jo",
}
# Kunrei "ti"/"tu" are far rarer in lyrics than the Hepburn loan spellings
# ティ/トゥ, but both are valid — keep the loan reading, alias the rest.
_ALIASES.pop("tu")
_MORA_KEYS = sorted(set(_MORA_KANA) | set(_ALIASES), key=len, reverse=True)

_MACRONS = {
    "ā": "a-", "ī": "i-", "ū": "u-", "ē": "e-", "ō": "o-",
    "â": "a-", "î": "i-", "û": "u-", "ê": "e-", "ô": "o-",
}

# Valid-romaji spellings that are far more likely English in song lyrics.
ENGLISH_HINTS: frozenset[str] = frozenset(
    """
    bye my by the oh yeah hey ok okay i a you me we be he she so no go to do
    one done gone home come some time mine fine line nine wine rise ride side
    hide wide made fade take make wake fake same game name fame came hate date
    more sore here where were there sure pure tune zone tone bone note rose
    nose pose hope rope dope joke woke smoke sky fly cry way say day play stay
    love dance baby crazy lady lonely heart night light right fight dream
    """.split()
)


@dataclass(frozen=True)
class AlignWord:
    display: str
    lang: str  # "ja" | "en" | "none"
    moras: tuple[str, ...]
    kana: str
    latin: str


def _norm_char(char: str) -> str:
    char = unicodedata.normalize("NFC", char).lower()
    if char in _MACRONS:
        return _MACRONS[char]
    if char == "ー":
        return "-"
    return char if re.fullmatch(r"[a-z'\-]", char) else ""


def normalize_romaji(word: str) -> str:
    """Lowercase, strip punctuation, expand macrons to ``-``; keep apostrophes."""
    return "".join(_norm_char(c) for c in unicodedata.normalize("NFC", word or ""))


def _parse_moras(text: str) -> Optional[list[tuple[str, int]]]:
    """``[(mora, normalized_chars_consumed)]`` or None if not romaji."""
    if not text or not re.search(r"[a-z]", text):
        return None
    out: list[tuple[str, int]] = []
    i = 0
    n = len(text)
    while i < n:
        char = text[i]
        if char in "'":
            if out:
                out[-1] = (out[-1][0], out[-1][1] + 1)
            i += 1
            continue
        if char == "-":
            if not out:
                return None
            out.append(("-", 1))
            i += 1
            continue
        if (
            i + 1 < n
            and char not in _VOWELS
            and char != "n"
            and (text[i + 1] == char or text[i : i + 3] == "tch")
        ):
            out.append(("Q", 1))
            i += 1
            continue
        if char == "n":
            nxt = text[i + 1] if i + 1 < n else ""
            if nxt not in _VOWELS + "y" or nxt == "":
                after = text[i + 2] if i + 2 < n else ""
                if nxt == "n" and after not in _VOWELS + "y":
                    out.append(("N", 2))  # "nn" spelling of a single ん
                    i += 2
                else:
                    out.append(("N", 1))
                    i += 1
                continue
        for key in _MORA_KEYS:
            if text.startswith(key, i):
                out.append((_ALIASES.get(key, key), len(key)))
                i += len(key)
                break
        else:
            return None
    return out


def romaji_moras(word: str) -> Optional[list[str]]:
    """Split a romaji word into canonical morae, or None if not parsable."""
    parsed = _parse_moras(normalize_romaji(word))
    return [mora for mora, _ in parsed] if parsed else None


_LONG_VOWEL_KANA = {"a": "あ", "i": "い", "u": "う", "e": "ー", "o": "う"}


def moras_to_kana(moras: Sequence[str]) -> str:
    """Hiragana; long-vowel marks become the usual spelling (おう, えい, …)."""
    out = []
    previous = ""
    for mora in moras:
        if mora == "-":
            vowel = previous[-1:] if previous[-1:] in _VOWELS else ""
            out.append(_LONG_VOWEL_KANA.get(vowel, "ー"))
            continue
        out.append(_MORA_KANA[mora])
        previous = mora
    return "".join(out)


def _latin(word: str) -> str:
    text = unicodedata.normalize("NFKD", (word or "").lower())
    return re.sub(r"[^a-z']", "", text)


def _is_abbreviation(word: str) -> bool:
    """Letters split by inner punctuation (``O.A``, ``U.S.A``) are spelled out."""
    base = "".join(
        c for c in unicodedata.normalize("NFKD", word) if not unicodedata.combining(c)
    )
    return bool(re.search(r"[A-Za-z][^A-Za-z\s'\-][A-Za-z]", base))


def _japanese_script_word(word: str) -> Optional[tuple[str, tuple[str, ...]]]:
    """``(hiragana_reading, morae)`` for kanji/kana words, else None."""
    from src.core.alignment.ja_reading import is_japanese_script, reading_for_word

    if not is_japanese_script(word):
        return None
    found = reading_for_word(word)
    if found is None:
        return None
    reading, morae = found
    return reading, tuple(morae)


def classify_block_words(words: Sequence[str]) -> list[AlignWord]:
    """Classify one line's words; ambiguous words follow their neighbours."""
    raw: list[tuple[str, Optional[list[str]], str]] = []
    japanese: dict[int, tuple[str, tuple[str, ...]]] = {}
    for index, word in enumerate(words):
        script = _japanese_script_word(word)
        if script is not None:
            # Kanji/kana word: reading via UniDic, never romaji. Always "ja".
            japanese[index] = script
            raw.append((word, list(script[1]), "ja"))
            continue
        spoken = spoken_text(word)
        moras = romaji_moras(spoken)
        key = _latin(spoken)
        if not key:
            raw.append((word, None, "none"))
        elif moras is None or _is_abbreviation(spoken):
            raw.append((word, None, "en"))
        elif key in ENGLISH_HINTS:
            raw.append((word, moras, "?"))
        else:
            raw.append((word, moras, "ja"))

    langs = [lang for _, _, lang in raw]
    for index, lang in enumerate(langs):
        if lang != "?":
            continue
        decided = None
        for distance in range(1, len(langs)):
            # Right neighbour first: "No way", "So High" read as English.
            for neighbour in (index + distance, index - distance):
                if 0 <= neighbour < len(langs) and langs[neighbour] in ("ja", "en"):
                    decided = langs[neighbour]
                    break
            if decided:
                break
        langs[index] = decided or "en"

    result = []
    for index, ((word, moras, _), lang) in enumerate(zip(raw, langs)):
        if lang == "ja" and index in japanese:
            reading, jp_moras = japanese[index]
            result.append(AlignWord(word, "ja", jp_moras, reading, ""))
        elif lang == "ja" and moras:
            result.append(
                AlignWord(word, "ja", tuple(moras), moras_to_kana(moras), _latin(spoken_text(word)))
            )
        else:
            latin = _latin(spoken_text(word))
            result.append(AlignWord(word, lang, (), latin, latin))
    return result


def mora_display_syllables(display: str) -> list[str]:
    """Split a romaji display word into karaoke syllables (one vowel nucleus each).

    Sokuon, ``N`` and long-vowel marks attach to the previous mora (``ik|ken``,
    ``kon|ya``, ``kē|su``). Punctuation stays with its neighbour. Returns
    ``[display]`` when the word is not romaji. Acronyms split per letter.
    """
    letters = acronym_letters(display)
    if letters:
        return _split_acronym(display)
    parsed = _parse_moras(normalize_romaji(display))
    if not parsed:
        return [display]
    group_sizes: list[int] = []
    open_without_nucleus = False
    for mora, size in parsed:
        if open_without_nucleus:
            group_sizes[-1] += size
            open_without_nucleus = mora in ("N", "-", "Q")
        elif mora in ("N", "-", "Q") and group_sizes:
            group_sizes[-1] += size
        else:
            group_sizes.append(size)
            open_without_nucleus = mora in ("N", "-", "Q")
    if len(group_sizes) <= 1:
        return [display]

    syllables: list[str] = []
    current = ""
    consumed = 0
    group = 0
    for char in display:
        current += char
        consumed += len(_norm_char(char))
        if group < len(group_sizes) - 1 and consumed >= group_sizes[group]:
            if consumed != group_sizes[group]:
                return [display]
            syllables.append(current)
            current = ""
            consumed = 0
            group += 1
    syllables.append(current)
    if len(syllables) != len(group_sizes) or "".join(syllables) != display:
        return [display]
    return syllables


_DIGITS = ["zero", "ichi", "ni", "san", "yon", "go", "roku", "nana", "hachi", "kyuu"]
_HUNDREDS = {1: "hyaku", 3: "sanbyaku", 6: "roppyaku", 8: "happyaku"}
_THOUSANDS = {1: "sen", 3: "sanzen", 8: "hassen"}


def japanese_number_reading(value: int) -> str:
    """Romaji reading of ``0 <= value < 10000`` (digit by digit beyond)."""
    if value == 0:
        return "zero"
    if value >= 10000:
        return " ".join(_DIGITS[int(d)] for d in str(value))
    parts = []
    thousands, rest = divmod(value, 1000)
    hundreds, rest = divmod(rest, 100)
    tens, ones = divmod(rest, 10)
    if thousands:
        parts.append(_THOUSANDS.get(thousands, _DIGITS[thousands] + "sen"))
    if hundreds:
        parts.append(_HUNDREDS.get(hundreds, _DIGITS[hundreds] + "hyaku"))
    if tens:
        parts.append("juu" if tens == 1 else _DIGITS[tens] + "juu")
    if ones:
        parts.append(_DIGITS[ones])
    return "".join(parts)


# Japanese names of Latin letters, as acronyms are sung (OPP → ō pī pī).
_LETTER_NAMES = {
    "a": "ee", "b": "bii", "c": "shii", "d": "dii", "e": "ii", "f": "efu",
    "g": "jii", "h": "eichi", "i": "ai", "j": "jee", "k": "kee", "l": "eru",
    "m": "emu", "n": "enu", "o": "oo", "p": "pii", "q": "kyuu", "r": "aaru",
    "s": "esu", "t": "tii", "u": "yuu", "v": "bui", "w": "daburyuu",
    "x": "ekkusu", "y": "wai", "z": "zetto",
}


def acronym_letters(word: str) -> Optional[list[str]]:
    """Letters of a spelled-out acronym (``OPP``, ``OVA``, ``O.A``), else None.

    All-caps words of 2–4 letters (or dotted letters) that are not common
    English words; ``BY``/``NO`` and real words like ``TOKYO`` stay words.
    """
    core = re.sub(r"^[^\w]+|[^\w]+$", "", word or "")
    if re.fullmatch(r"[A-Z](\.[A-Z])+\.?", core):
        return [c.lower() for c in core if c.isalpha()]
    if re.fullmatch(r"[A-Z]{2,4}", core) and core.lower() not in ENGLISH_HINTS:
        return list(core.lower())
    return None


def spoken_text(word: str) -> str:
    """Display word → text as sung.

    Digit runs become Japanese readings (``9-miri`` → ``kyuu miri``) and
    acronyms are spelled with Japanese letter names (``OPP`` → ``oo pii pii``).
    Other words are returned unchanged.
    """
    letters = acronym_letters(word)
    if letters:
        return " ".join(_LETTER_NAMES[c] for c in letters)
    if not re.search(r"\d", word or ""):
        return word
    text = re.sub(r"\d+", lambda m: " " + japanese_number_reading(int(m.group())) + " ", word)
    text = re.sub(r"(?<=\s)-|-(?=\s)", " ", text)
    return re.sub(r"\s+", " ", text).strip()


def _split_acronym(display: str) -> list[str]:
    """``OPP`` → ``O|P|P``; ``O.A`` → ``O.|A``; edge punctuation stays attached."""
    parts: list[str] = []
    for char in display:
        if char.isalpha() and parts and any(c.isalpha() for c in parts[-1]):
            parts.append(char)
        elif parts:
            parts[-1] += char
        else:
            parts.append(char)
    # Leading punctuation joins the first letter.
    if parts and not any(c.isalpha() for c in parts[0]) and len(parts) > 1:
        parts[1] = parts[0] + parts[1]
        parts.pop(0)
    return parts

