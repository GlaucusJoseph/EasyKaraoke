"""Grapheme-to-Phoneme (G2P) and PhonemicUnitizer for IPA forced alignment.

Transforms sanitized text into IPA phonemes matching the 392 vocabulary classes
of facebook/wav2vec2-lv-60-espeak-cv-ft. Pure module: no torch, torchaudio,
whisperx, or transformers.
"""

from __future__ import annotations

import json
import os
import re
import shutil
import unicodedata
from pathlib import Path
from typing import Callable, Optional, Sequence

from src.core.alignment.base import AlignToken
from src.core.alignment.units import sanitize_text_for_ctc
from src.models import LyricBlock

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


class G2PUnavailableError(RuntimeError):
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
    "de": "de",
    "fr": "fr-fr",
    "it": "it",
    "pt": "pt-br",
    "pt-br": "pt-br",
    "pt-pt": "pt",
    "ru": "ru",
    "ko": "ko",
    "zh": "cmn",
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

    if not is_phonemizer_available():
        raise G2PUnavailableError(
            "phonemizer Python package is not installed in the active environment. "
            "Install it via requirements or pip to use phonetic IPA alignment."
        )

    if not is_espeak_available():
        raise G2PUnavailableError(
            "espeak-ng binary is not available in PATH or system install directories. "
            "Install espeak-ng on your system to use phonetic IPA alignment."
        )

    _ensure_espeak_configured()

    from phonemizer import phonemize
    from phonemizer.separator import Separator

    espeak_lang = normalize_g2p_language(language)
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
            f"espeak-ng phonemization failed for word {clean_word!r} ({espeak_lang}): {exc}"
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

        for block in blocks:
            display_words = block.get_words()
            emitted_word = False

            for word_index, raw_word in enumerate(display_words):
                clean = sanitize_text_for_ctc(raw_word)
                if not clean:
                    continue

                phonemes = text_to_ipa(
                    clean,
                    language=self.language,
                    g2p_provider=self.g2p_provider,
                )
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
