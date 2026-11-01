"""Grapheme-to-Phoneme (G2P) and PhonemicUnitizer for IPA forced alignment.

Transforms sanitized text into IPA phonemes matching the 392 vocabulary classes
of facebook/wav2vec2-lv-60-espeak-cv-ft. Pure module: no torch, torchaudio,
whisperx, or transformers.
"""

from __future__ import annotations

import json
import logging
import os
import re
import shutil
import unicodedata
from pathlib import Path
from typing import Callable, Optional, Sequence

from src.core.alignment.base import AlignToken
from src.core.alignment.units import sanitize_text_for_ctc
from src.core.user_errors import QT_TRANSLATE_NOOP, UserFacingError
from src.models import LyricBlock

logger = logging.getLogger(__name__)

VOCAB_PATH = Path(__file__).resolve().parent / "espeak_vocab.json"


def _load_vocab() -> dict[str, int]:
    if not VOCAB_PATH.exists():
        raise FileNotFoundError(f"Missing espeak vocabulary file: {VOCAB_PATH}")
    with open(VOCAB_PATH, "r", encoding="utf-8") as f:
        return json.load(f)


ESPEAK_VOCAB: dict[str, int] = _load_vocab()
ESPEAK_BLANK_ID: int = ESPEAK_VOCAB.get("<pad>", 0)
ESPEAK_BOS_ID: int = ESPEAK_VOCAB.get("<s>", 1)
ESPEAK_EOS_ID: int = ESPEAK_VOCAB.get("</s>", 2)
ESPEAK_STAR_ID: int = ESPEAK_VOCAB.get("<unk>", 3)


class G2PUnavailableError(UserFacingError, RuntimeError):
    """Raised when G2P cannot run due to missing phonemizer library or espeak-ng binary."""


def is_phonemizer_available() -> bool:
    """Check if phonemizer Python library can be imported."""
    try:
        import phonemizer  # noqa: F401

        return True
    except (ImportError, Exception):  # noqa: BLE001
        return False


def _find_espeak_library() -> Optional[str]:
    """Find espeak-ng DLL or binary on the system."""
    for env_var in ("PHONEMIZER_ESPEAK_LIBRARY", "PHONEMIZER_ESPEAK_PATH"):
        val = os.environ.get(env_var)
        if val and Path(val).exists():
            return val
    if shutil.which("espeak-ng") is not None:
        return shutil.which("espeak-ng")
    if shutil.which("espeak") is not None:
        return shutil.which("espeak")

    win_candidates = [
        Path(os.environ.get("ProgramFiles", "C:\\Program Files"))
        / "eSpeak NG"
        / "libespeak-ng.dll",
        Path(os.environ.get("ProgramFiles(x86)", "C:\\Program Files (x86)"))
        / "eSpeak NG"
        / "libespeak-ng.dll",
        Path(os.environ.get("ProgramFiles", "C:\\Program Files"))
        / "eSpeak NG"
        / "espeak-ng.exe",
        Path(os.environ.get("ProgramFiles(x86)", "C:\\Program Files (x86)"))
        / "eSpeak NG"
        / "espeak-ng.exe",
        Path(os.environ.get("ProgramFiles", "C:\\Program Files"))
        / "eSpeak"
        / "command_line"
        / "espeak.exe",
    ]
    for p in win_candidates:
        if p.exists():
            return str(p)
    return None


def _ensure_espeak_configured() -> None:
    """Ensure phonemizer can locate espeak-ng on Windows if not already in PATH/env."""
    current_lib = os.environ.get("PHONEMIZER_ESPEAK_LIBRARY")
    if current_lib and Path(current_lib).exists():
        return
    lib = _find_espeak_library()
    if lib and lib.lower().endswith(".dll"):
        os.environ["PHONEMIZER_ESPEAK_LIBRARY"] = lib
        try:
            from phonemizer.backend.espeak.wrapper import EspeakWrapper

            EspeakWrapper.set_library(lib)
        except Exception:  # noqa: BLE001
            pass


def is_espeak_available() -> bool:
    """Check if espeak-ng or espeak executable or library is available in PATH or system."""
    return _find_espeak_library() is not None


# Language code mapping to espeak-ng voice identifiers
_LANGUAGE_MAP: dict[str, str] = {
    "es": "es",
    "es-es": "es",
    "es-419": "es-la",
    "es-la": "es-la",
    "en": "en-us",
    "en-us": "en-us",
    "en-gb": "en-029",
    "ja": "ja",
    "jp": "ja",
    "japanese": "ja",
    "kana": "ja",
    "de": "de",
    "fr": "fr-fr",
    "it": "it",
    "pt": "pt-br",
    "pt-br": "pt-br",
    "pt-pt": "pt",
    "ru": "ru",
    "cyrillic": "ru",
    "ko": "ko",
    "hangul": "ko",
    "zh": "cmn",
    "cjk": "cmn",
    "latin": "en-us",  # script detect fallback: Latin-script without declared language
    "greek": "el",
    "arabic": "ar",
}


def normalize_g2p_language(language: str) -> str:
    """Map ISO/BCP47 language code to espeak-ng language voice identifier."""
    cleaned = (language or "es").strip().lower().replace("_", "-")
    if cleaned in _LANGUAGE_MAP:
        return _LANGUAGE_MAP[cleaned]
    # Try primary subtag
    primary = cleaned.split("-")[0]
    return _LANGUAGE_MAP.get(primary, primary)


# Fold table: maps non-canonical IPA symbols or diacritics to tokens in ESPEAK_VOCAB.
# Every target value in this dictionary MUST exist in ESPEAK_VOCAB.
IPA_FOLD_MAP: dict[str, str] = {
    # Precomposed nasal vowels to decomposed (which exist in ESPEAK_VOCAB)
    "ã": "a\u0303",  # id 330
    "ẽ": "e\u0303",  # id 360
    "ĩ": "i\u0303",  # id 314
    "õ": "o\u0303",  # id 292
    "ũ": "u\u0303",  # id 191
    # Vowels with accents/length
    "á": "a",
    "é": "e",
    "í": "i",
    "ó": "o",
    "ú": "u",
    # Alternative length colon to IPA length mark
    "i:": "iː",
    "u:": "uː",
    "a:": "aː",
    "e:": "eː",
    "o:": "oː",
    "ɑ:": "ɑː",
    "ɔ:": "ɔː",
    "ɜ:": "ɜː",
    "y:": "yː",
    "ø:": "øː",
    # Rhotic vowels to model equivalents
    "ɝ": "ɜː",
    # Syllabic consonants without mark
    "m̩": "m",
    # Voiceless vowel allophones to voiced
    "i̥": "i",
    "u̥": "u",
    "ɯ̥": "ɯ",
    # Non-standard dental / alveolar mappings
    "t̪": "t",
    "d̪": "d",
    "n̪": "n",
    "s̪": "s",
    # Flaps / taps
    "ɾ": "ɾ",
    "r": "r",
}


def fold_ipa_phone(phone: str) -> str:
    """Normalize and fold a single IPA phone symbol to model vocabulary tokens.

    Strips prosodic markers (stress marks ˈ, ˌ), tie bars (͡, ͜), and normalizes
    nasals and length markers.
    """
    if not phone:
        return ""

    # Strip primary and secondary stress marks and syllable periods
    cleaned = phone.replace("ˈ", "").replace("ˌ", "").replace("'", "")
    # Strip tie bars often found in affricates
    cleaned = cleaned.replace("\u0361", "").replace("\u035c", "")
    # Strip standalone syllable separators
    if cleaned != "." and cleaned.startswith("."):
        cleaned = cleaned.lstrip(".")
    if cleaned != "." and cleaned.endswith("."):
        cleaned = cleaned.rstrip(".")

    # Direct match in vocabulary
    if cleaned in ESPEAK_VOCAB:
        return cleaned

    # Check fold map
    if cleaned in IPA_FOLD_MAP:
        return IPA_FOLD_MAP[cleaned]

    # Decompose unicode to check for combining tilde
    nfd = unicodedata.normalize("NFD", cleaned)
    if nfd in IPA_FOLD_MAP:
        return IPA_FOLD_MAP[nfd]

    # If length mark ː or : was used on a short vowel and not matched
    if cleaned.endswith("ː") or cleaned.endswith(":"):
        base = cleaned[:-1]
        if base in ESPEAK_VOCAB:
            return base

    return cleaned


def tokenize_ipa_string(ipa_str: str) -> list[str]:
    """Tokenize an IPA transcription string into a sequence of model phoneme tokens."""
    if not ipa_str:
        return []

    # If space-separated (standard phonemizer phone delimiter)
    if " " in ipa_str:
        raw_phones = [p.strip() for p in ipa_str.split(" ") if p.strip()]
    else:
        raw_phones = list(ipa_str)

    tokens: list[str] = []
    for raw in raw_phones:
        if raw in ("_", "-"):
            continue
        folded = fold_ipa_phone(raw)
        if folded and folded not in ("_", "-"):
            tokens.append(folded)
    return tokens


_ROMAJI_VOWELS = {"a", "i", "u", "e", "o"}

_ROMAJI_LONG_VOWELS: dict[str, str] = {
    "ā": "aː",
    "ī": "iː",
    "ū": "ɯː",
    "ē": "eː",
    "ō": "oː",
    "â": "aː",
    "î": "iː",
    "û": "ɯː",
    "ê": "eː",
    "ô": "oː",
}

_ROMAJI_MORA_MAP: dict[str, list[str]] = {
    # Special morae & variations (Hepburn, Kunrei, Nihon-shiki)
    "tsu": ["ts", "ɯ"],
    "chi": ["tɕ", "i"],
    "shi": ["ɕ", "i"],
    "fu": ["ɸ", "ɯ"],
    "hu": ["ɸ", "ɯ"],
    "ji": ["dʑ", "i"],
    "zi": ["dʑ", "i"],
    "ti": ["tɕ", "i"],
    "tu": ["ts", "ɯ"],
    "di": ["dʑ", "i"],
    "du": ["z", "ɯ"],
    "si": ["ɕ", "i"],
    # Yōon (palatalized morae)
    "kya": ["k", "j", "a"],
    "kyu": ["k", "j", "ɯ"],
    "kyo": ["k", "j", "o"],
    "kye": ["k", "j", "e"],
    "gya": ["ɡ", "j", "a"],
    "gyu": ["ɡ", "j", "ɯ"],
    "gyo": ["ɡ", "j", "o"],
    "gye": ["ɡ", "j", "e"],
    "sha": ["ɕ", "a"],
    "shu": ["ɕ", "ɯ"],
    "sho": ["ɕ", "o"],
    "she": ["ɕ", "e"],
    "sya": ["ɕ", "a"],
    "syu": ["ɕ", "ɯ"],
    "syo": ["ɕ", "o"],
    "cha": ["tɕ", "a"],
    "chu": ["tɕ", "ɯ"],
    "cho": ["tɕ", "o"],
    "che": ["tɕ", "e"],
    "tya": ["tɕ", "a"],
    "tyu": ["tɕ", "ɯ"],
    "tyo": ["tɕ", "o"],
    "ja": ["dʑ", "a"],
    "ju": ["dʑ", "ɯ"],
    "jo": ["dʑ", "o"],
    "je": ["dʑ", "e"],
    "zya": ["dʑ", "a"],
    "zyu": ["dʑ", "ɯ"],
    "zyo": ["dʑ", "o"],
    "dja": ["dʑ", "a"],
    "dju": ["dʑ", "ɯ"],
    "djo": ["dʑ", "o"],
    "nya": ["n", "j", "a"],
    "nyu": ["n", "j", "ɯ"],
    "nyo": ["n", "j", "o"],
    "nye": ["n", "j", "e"],
    "hya": ["ç", "a"],
    "hyu": ["ç", "ɯ"],
    "hyo": ["ç", "o"],
    "hye": ["ç", "e"],
    "bya": ["b", "j", "a"],
    "byu": ["b", "j", "ɯ"],
    "byo": ["b", "j", "o"],
    "pya": ["p", "j", "a"],
    "pyu": ["p", "j", "ɯ"],
    "pyo": ["p", "j", "o"],
    "pye": ["p", "j", "e"],
    "mya": ["m", "j", "a"],
    "myu": ["m", "j", "ɯ"],
    "myo": ["m", "j", "o"],
    "mye": ["m", "j", "e"],
    "rya": ["ɾ", "j", "a"],
    "ryu": ["ɾ", "j", "ɯ"],
    "ryo": ["ɾ", "j", "o"],
    "rye": ["ɾ", "j", "e"],
    # CV syllables
    "ka": ["k", "a"],
    "ki": ["k", "i"],
    "ku": ["k", "ɯ"],
    "ke": ["k", "e"],
    "ko": ["k", "o"],
    "ga": ["ɡ", "a"],
    "gi": ["ɡ", "i"],
    "gu": ["ɡ", "ɯ"],
    "ge": ["ɡ", "e"],
    "go": ["ɡ", "o"],
    "sa": ["s", "a"],
    "su": ["s", "ɯ"],
    "se": ["s", "e"],
    "so": ["s", "o"],
    "za": ["z", "a"],
    "zu": ["z", "ɯ"],
    "ze": ["z", "e"],
    "zo": ["z", "o"],
    "ta": ["t", "a"],
    "te": ["t", "e"],
    "to": ["t", "o"],
    "da": ["d", "a"],
    "de": ["d", "e"],
    "do": ["d", "o"],
    "na": ["n", "a"],
    "ni": ["n", "i"],
    "nu": ["n", "ɯ"],
    "ne": ["n", "e"],
    "no": ["n", "o"],
    "ha": ["h", "a"],
    "hi": ["h", "i"],
    "he": ["h", "e"],
    "ho": ["h", "o"],
    "ba": ["b", "a"],
    "bi": ["b", "i"],
    "bu": ["b", "ɯ"],
    "be": ["b", "e"],
    "bo": ["b", "o"],
    "pa": ["p", "a"],
    "pi": ["p", "i"],
    "pu": ["p", "ɯ"],
    "pe": ["p", "e"],
    "po": ["p", "o"],
    "ma": ["m", "a"],
    "mi": ["m", "i"],
    "mu": ["m", "ɯ"],
    "me": ["m", "e"],
    "mo": ["m", "o"],
    "ya": ["j", "a"],
    "yu": ["j", "ɯ"],
    "yo": ["j", "o"],
    "ra": ["ɾ", "a"],
    "ri": ["ɾ", "i"],
    "ru": ["ɾ", "ɯ"],
    "re": ["ɾ", "e"],
    "ro": ["ɾ", "o"],
    "wa": ["w", "a"],
    "wo": ["o"],
    "wi": ["w", "i"],
    "we": ["w", "e"],
    "fa": ["ɸ", "a"],
    "fi": ["ɸ", "i"],
    "fe": ["ɸ", "e"],
    "fo": ["ɸ", "o"],
    "va": ["b", "a"],
    "vi": ["b", "i"],
    "vu": ["b", "ɯ"],
    "ve": ["b", "e"],
    "vo": ["b", "o"],
    # Single vowels
    "a": ["a"],
    "i": ["i"],
    "u": ["ɯ"],
    "e": ["e"],
    "o": ["o"],
}


def romaji_to_ipa(word: str) -> Optional[list[str]]:
    """Convert a Japanese Romaji word to a sequence of model IPA phonemes.

    Returns None if the word cannot be parsed as valid Romaji mora sequence
    (e.g. English loanwords like 'break', 'always', 'friday').
    """
    if not word:
        return None

    # Replace digits if isolated or attached
    digit_map = {
        "0": "zero",
        "1": "ichi",
        "2": "ni",
        "3": "san",
        "4": "yon",
        "5": "go",
        "6": "roku",
        "7": "nana",
        "8": "hachi",
        "9": "kyuu",
    }
    w = word.lower().strip()
    for d, d_name in digit_map.items():
        w = re.sub(rf"\b{d}\b", d_name, w)
        w = w.replace(f"{d}-", f"{d_name}").replace(f"{d}・", f"{d_name} ")

    w = w.replace("・", " ").strip()
    if " " in w:
        sub_tokens: list[str] = []
        for part in w.split():
            part_ipa = romaji_to_ipa(part)
            if part_ipa is None:
                return None
            sub_tokens.extend(part_ipa)
        return sub_tokens

    # Replace macrons / circumflexes
    for char, long_ipa in _ROMAJI_LONG_VOWELS.items():
        w = w.replace(char, long_ipa)

    # Chōonpu or hyphen lengthens vowel
    w = w.replace("ー", "ː").replace("-", "ː")

    # If word contains characters that cannot be romaji
    if re.search(r"[^a-zː'\u00e0-\u00ff]", w):
        return None

    phonemes: list[str] = []
    i = 0
    n = len(w)

    while i < n:
        # Check for sokuon / geminate consonant (double consonant or tch/cch)
        if i + 1 < n and w[i] in "kstpbdzgjfr" and (
            w[i] == w[i + 1] or w[i : i + 3] in ("tch", "cch")
        ):
            gem = "t" if w[i : i + 3] in ("tch", "cch") else w[i]
            gem_phone = _ROMAJI_MORA_MAP.get(gem + "a", [gem])[0]
            phonemes.append(gem_phone)
            i += 1
            continue

        # Check for moraic nasal coda 'n' / 'n''
        if w[i] == "n":
            is_end = (i + 1 == n)
            next_c = w[i + 1] if not is_end else ""
            if is_end or next_c == "'" or (next_c not in ("a", "i", "u", "e", "o", "ː", "y")):
                phonemes.append("n")
                i += 2 if next_c == "'" else 1
                continue

        # Try matching longest mora prefix (lengths 3, 2, 1)
        matched = False
        for l in (3, 2, 1):
            if i + l <= n:
                sub = w[i : i + l]
                if sub in _ROMAJI_MORA_MAP:
                    mora_phones = list(_ROMAJI_MORA_MAP[sub])
                    i += l

                    # Check for explicit length mark 'ː'
                    if i < n and w[i] == "ː":
                        last_v = mora_phones[-1]
                        mora_phones[-1] = f"{last_v}ː" if not last_v.endswith("ː") else last_v
                        i += 1
                    # Check for phonetic vowel elongation ('ou' / 'oo' -> 'oː', 'ei' / 'ee' -> 'eː', etc.)
                    elif i < n:
                        last_v = mora_phones[-1]
                        if last_v == "o" and w[i] in ("u", "o"):
                            if i + 1 == n or (w[i + 1] not in ("a", "i", "u", "e", "o", "y")):
                                mora_phones[-1] = "oː"
                                i += 1
                        elif last_v == "e" and w[i] in ("e", "i"):
                            if i + 1 == n or (w[i + 1] not in ("a", "i", "u", "e", "o", "y")):
                                mora_phones[-1] = "eː"
                                i += 1
                        elif last_v in ("a", "i", "ɯ") and w[i] == ("u" if last_v == "ɯ" else last_v):
                            if i + 1 == n or (w[i + 1] not in ("a", "i", "u", "e", "o", "y")):
                                mora_phones[-1] = f"{last_v}ː"
                                i += 1

                    phonemes.extend(mora_phones)
                    matched = True
                    break

        if not matched:
            return None

    return phonemes


def text_to_ipa(
    word: str,
    language: str = "es",
    *,
    g2p_provider: Optional[Callable[[str, str], list[str]]] = None,
) -> list[str]:
    """Transcribe a word into IPA phonemes using phonemizer/espeak-ng or injected provider.

    Raises G2PUnavailableError if required system or library dependencies are missing.
    """
    clean_word = sanitize_text_for_ctc(word)
    if not clean_word:
        return []
    # If word has only hyphens/apostrophes/spaces, it has no phonetic content
    if not re.search(r"\w", clean_word, flags=re.UNICODE):
        return []

    if g2p_provider is not None:
        raw_phonemes = g2p_provider(clean_word, language)
        return [
            fold_ipa_phone(p)
            for p in raw_phonemes
            if fold_ipa_phone(p) and fold_ipa_phone(p) not in (" ", "-", "_")
        ]

    espeak_lang = normalize_g2p_language(language)

    # Japanese handling: Romaji / Kana / English loanwords
    if espeak_lang == "ja":
        has_japanese_script = bool(
            re.search(r"[\u3040-\u30ff\u31f0-\u31ff\u4e00-\u9fff]", clean_word)
        )
        if not has_japanese_script:
            # Skip romaji for abbreviations: letters separated by non-alpha chars
            # e.g. "O.A" -> clean_word="O A"; skip so en-us handles it.
            # Trailing punct only ("ne!") is NOT an abbreviation.
            is_abbreviation = bool(re.search(r"[A-Za-z][^A-Za-z\s][A-Za-z]", word))
            if not is_abbreviation:
                romaji_phones = romaji_to_ipa(clean_word)
                if romaji_phones is not None:
                    return [
                        fold_ipa_phone(p)
                        for p in romaji_phones
                        if fold_ipa_phone(p) and fold_ipa_phone(p) not in (" ", "-", "_")
                    ]
            # English loanword fallback (incl. abbreviations)
            espeak_lang = "en-us"

    if not is_phonemizer_available():
        raise G2PUnavailableError(
            QT_TRANSLATE_NOOP(
                "CoreErrors",
                "phonemizer Python package is not installed in the active environment. Install "
                "it via requirements or pip to use phonetic IPA alignment.",
            ),
        )

    if not is_espeak_available():
        raise G2PUnavailableError(
            QT_TRANSLATE_NOOP(
                "CoreErrors",
                "espeak-ng binary is not available in PATH or system install directories. "
                "Install espeak-ng on your system to use phonetic IPA alignment.",
            ),
        )

    _ensure_espeak_configured()

    from phonemizer import phonemize
    from phonemizer.separator import Separator

    try:
        raw_out = phonemize(
            clean_word,
            language=espeak_lang,
            backend="espeak",
            separator=Separator(phone=" ", word=" _ "),
            strip=True,
            preserve_punctuation=False,
            with_stress=False,
        )
    except Exception as exc:  # noqa: BLE001
        raise G2PUnavailableError(
            QT_TRANSLATE_NOOP(
                "CoreErrors",
                "espeak-ng phonemization failed for word '{word}' ({language}): {error}",
            ),
            word=clean_word,
            language=espeak_lang,
            error=exc,
        ) from exc

    return tokenize_ipa_string(raw_out)


class PhonemicUnitizer:
    """Converts lyric blocks to IPA phonemic units for wav2vec2-lv-60-espeak-cv-ft.

    Preserves block_id and word_index on each emitted token without altering
    display text. Inserts <star> wildcard gaps between blocks for global alignment.
    """

    kind: str = "phoneme"
    requires_language: bool = True

    def __init__(
        self,
        language: str = "es",
        *,
        g2p_provider: Optional[Callable[[str, str], list[str]]] = None,
    ) -> None:
        self.language = language
        self.g2p_provider = g2p_provider

    def unitize(
        self,
        blocks: Sequence[LyricBlock],
        *,
        stars_between: int = 1,
    ) -> list[AlignToken]:
        if stars_between < 1:
            raise ValueError("stars_between must be >= 1")

        tokens: list[AlignToken] = []

        def add_star() -> None:
            tokens.append(AlignToken(kind="star"))

        def add_stars() -> None:
            for _ in range(stars_between):
                add_star()

        add_star()
        emitted_any = False
        last_g2p_error: Optional[G2PUnavailableError] = None

        for block in blocks:
            display_words = block.get_words()
            emitted_word = False

            for word_index, raw_word in enumerate(display_words):
                clean = sanitize_text_for_ctc(raw_word)
                if not clean:
                    continue

                try:
                    phonemes = text_to_ipa(
                        clean,
                        language=self.language,
                        g2p_provider=self.g2p_provider,
                    )
                except G2PUnavailableError as exc:
                    logger.warning(
                        "G2P failed for word %r (language=%r): %s; emitting <star>",
                        clean,
                        self.language,
                        exc,
                    )
                    tokens.append(AlignToken(kind="star"))
                    emitted_word = True
                    last_g2p_error = exc
                    continue
                if not phonemes:
                    continue

                emitted_word_tokens = False
                for phone in phonemes:
                    if phone in (" ", "-"):
                        continue
                    tokens.append(
                        AlignToken(
                            kind="lyric",
                            unit=phone,
                            block_id=block.id,
                            word_index=word_index,
                        )
                    )
                    emitted_word_tokens = True

                if emitted_word_tokens:
                    emitted_word = True
                    emitted_any = True

            if emitted_word:
                add_stars()

        if not emitted_any:
            if last_g2p_error is not None:
                raise last_g2p_error
            raise ValueError("No usable lyric tokens")

        return tokens


def prepare_phonemic_tokens(
    tokens: Sequence[AlignToken],
) -> tuple[list[AlignToken], list[int]]:
    """Convert AlignToken sequence to target token IDs for CTC forced alignment.

    Stars map to ESPEAK_STAR_ID (<unk>, index 3). Phoneme tokens are mapped
    via ESPEAK_VOCAB; unknown phonemes fall back to ESPEAK_STAR_ID.
    """
    filtered_tokens: list[AlignToken] = []
    target_ids: list[int] = []

    for token in tokens:
        if token.kind == "star":
            filtered_tokens.append(token)
            target_ids.append(ESPEAK_STAR_ID)
            continue

        unit = token.unit or ""
        folded = fold_ipa_phone(unit)
        if not folded or folded == " " or folded == "-":
            continue

        target_id = ESPEAK_VOCAB.get(folded, ESPEAK_STAR_ID)
        mapped_token = AlignToken(
            kind="lyric",
            unit=folded,
            block_id=token.block_id,
            word_index=token.word_index,
        )
        filtered_tokens.append(mapped_token)
        target_ids.append(target_id)

    return filtered_tokens, target_ids


def wildcard_unit_rate(
    tokens: Sequence[AlignToken],
    target_ids: Sequence[int],
) -> float:
    """Calculate the proportion of lyric tokens that fell back to the wildcard/star token."""
    lyric_count = 0
    wildcard_count = 0
    for token, tid in zip(tokens, target_ids):
        if token.kind == "lyric":
            lyric_count += 1
            if tid == ESPEAK_STAR_ID:
                wildcard_count += 1
    if lyric_count == 0:
        return 0.0
    return wildcard_count / lyric_count
