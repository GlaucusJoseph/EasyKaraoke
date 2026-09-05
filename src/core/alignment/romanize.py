"""Romanized and phonetic tokenization for MMS_FA alignment.

Pure module: no torch, torchaudio, or heavy dependencies.
"""

from __future__ import annotations

import unicodedata
from typing import Sequence

from src.core.alignment.base import AlignToken
from src.core.alignment.units import sanitize_text_for_ctc
from src.models import LyricBlock

MMS_LABELS: tuple[str, ...] = (
    "-",
    "a",
    "i",
    "e",
    "n",
    "o",
    "u",
    "t",
    "s",
    "r",
    "m",
    "k",
    "l",
    "d",
    "g",
    "h",
    "y",
    "b",
    "p",
    "w",
    "c",
    "v",
    "j",
    "z",
    "f",
    "'",
    "q",
    "x",
    "*",
)
MMS_DICT: dict[str, int] = {char: idx for idx, char in enumerate(MMS_LABELS)}
MMS_BLANK_ID: int = MMS_DICT["-"]  # 0
MMS_STAR_ID: int = MMS_DICT["*"]  # 28

_MACRON_MAP: dict[str, str] = {
    "ā": "a",
    "ē": "e",
    "ī": "i",
    "ō": "o",
    "ū": "u",
    "Ā": "a",
    "Ē": "e",
    "Ī": "i",
    "Ō": "o",
    "Ū": "u",
}


def fold_macron_vowels(text: str) -> str:
    """Fold macron vowels (Hepburn romaji) to basic ASCII vowels for alignment."""
    chars: list[str] = []
    for char in text:
        if char in _MACRON_MAP:
            chars.append(_MACRON_MAP[char])
        else:
            decomp = unicodedata.normalize("NFKD", char)
            if len(decomp) > 1 and decomp[0] in "aeiouAEIOU":
                chars.append(decomp[0].lower())
            else:
                chars.append(char)
    return "".join(chars)


def prepare_mms_tokens(
    tokens: Sequence[AlignToken],
) -> tuple[list[AlignToken], list[int]]:
    """Convert tokens to MMS targets, omitting spaces and CTC blank tokens.

    MMS_FA does not use a pipe '|' word delimiter. Spaces and hyphens (blank)
    are excluded from the CTC target sequence while retaining word_index on
    each character token.
    """
    filtered_tokens: list[AlignToken] = []
    target_ids: list[int] = []

    for token in tokens:
        if token.kind == "star":
            filtered_tokens.append(token)
            target_ids.append(MMS_STAR_ID)
            continue

        unit = token.unit or ""
        if unit == " " or unit == "-":
            continue

        # Fold macrons and map to dictionary
        folded = fold_macron_vowels(unit).lower()
        if not folded:
            continue

        for char in folded:
            label = MMS_DICT.get(char, MMS_STAR_ID)
            if label == MMS_BLANK_ID:
                label = MMS_STAR_ID

            char_token = AlignToken(
                kind="lyric",
                unit=char,
                block_id=token.block_id,
                word_index=token.word_index,
            )
            filtered_tokens.append(char_token)
            target_ids.append(label)

    return filtered_tokens, target_ids


class RomanizedUnitizer:
    """Converts lyric blocks to romanized character units for MMS_FA.

    Does not insert space tokens; words are partitioned by word_index.
    Inserts <star> wildcard gaps between blocks for robust global alignment.
    """

    kind: str = "romanized"
    requires_language: bool = False

    def unitize(
        self,
        blocks: Sequence[LyricBlock],
        *,
        stars_between: int = 1,
    ) -> list[AlignToken]:
        tokens: list[AlignToken] = []

        def add_stars() -> None:
            for _ in range(stars_between):
                tokens.append(AlignToken(kind="star", unit="*"))

        add_stars()

        for block in blocks:
            clean_words = [
                sanitize_text_for_ctc(word) for word in block.get_words()
            ]
            clean_words = [word for word in clean_words if word]
            if not clean_words:
                continue

            emitted_any = False
            for word_index, word in enumerate(clean_words):
                folded_word = fold_macron_vowels(word).lower()
                for char in folded_word:
                    # Skip spaces and hyphens from MMS CTC targets
                    if char == " " or char == "-":
                        continue
                    tokens.append(
                        AlignToken(
                            kind="lyric",
                            unit=char,
                            block_id=block.id,
                            word_index=word_index,
                        )
                    )
                    emitted_any = True

            if emitted_any:
                add_stars()

        return tokens
