"""Spike-only romanization for MMS_FA (display text is never rewritten)."""

from __future__ import annotations

import unicodedata
from typing import Sequence

from src.core.alignment.base import AlignToken


def fold_to_mms_char(unit: str) -> str:
    """NFKD + strip combining marks + lower. Empty if the unit is not Latin."""
    if not unit or unit == " ":
        return unit
    decomposed = unicodedata.normalize("NFKD", unit)
    stripped = "".join(
        char for char in decomposed if not unicodedata.combining(char)
    )
    return stripped.lower()


def romanize_tokens_for_mms(tokens: Sequence[AlignToken]) -> list[AlignToken]:
    """Map grapheme units to the MMS_FA Latin inventory without touching display."""
    romanized: list[AlignToken] = []
    for token in tokens:
        if token.kind != "lyric":
            romanized.append(token)
            continue
        folded = fold_to_mms_char(token.unit or "")
        romanized.append(
            AlignToken(
                kind=token.kind,
                unit=folded if folded else token.unit,
                block_id=token.block_id,
                word_index=token.word_index,
            )
        )
    return romanized
