"""Text → alignable units. Pure: no torch / whisperx / transformers."""

from __future__ import annotations

import re
from typing import Protocol, Sequence

from src.core.alignment.base import AlignToken
from src.models import LyricBlock


def sanitize_text_for_ctc(text: str) -> str:
    """Sanitize lyric text for wav2vec2/CTC align only (display stays intact).

    Strips punctuation / symbols and digits that become OOV wildcards in
    WhisperX align (upstream issues #1220 / #1449). Letters (incl. accents),
    apostrophe and hyphen are kept; whitespace is collapsed. A display word
    that contains only removed characters is excluded from the CTC target and
    can therefore use the safe interpolation fallback.
    """
    raw = (text or "").strip()
    if not raw:
        return raw
    raw = re.sub(r"\d", " ", raw)
    cleaned = re.sub(r"[^\w\s'\-]", " ", raw, flags=re.UNICODE)
    cleaned = re.sub(r"_", " ", cleaned)
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    return cleaned


class TextUnitizer(Protocol):
    """Turn lyric blocks into a monotone CTC target sequence."""

    kind: str
    requires_language: bool

    def unitize(
        self,
        blocks: Sequence[LyricBlock],
        *,
        stars_between: int = 1,
    ) -> list[AlignToken]:
        """Emit alignable units plus ``<star>`` wildcards. Display text is untouched."""


class GraphemeUnitizer:
    """Legacy behaviour: one CTC token per sanitized character."""

    kind = "grapheme"
    requires_language = True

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
        for block in blocks:
            display_words = block.get_words()
            emitted_word = False
            for word_index, raw_word in enumerate(display_words):
                clean = sanitize_text_for_ctc(raw_word)
                if not clean:
                    continue
                if emitted_word:
                    tokens.append(
                        AlignToken(
                            kind="lyric",
                            unit=" ",
                            block_id=block.id,
                            word_index=None,
                        )
                    )
                for char in clean:
                    tokens.append(
                        AlignToken(
                            kind="lyric",
                            unit=char,
                            block_id=block.id,
                            word_index=word_index,
                        )
                    )
                emitted_word = True
            if emitted_word:
                add_stars()

        if not any(token.kind == "lyric" for token in tokens):
            raise ValueError("No usable lyric tokens")
        return tokens
