"""Pure lyric→CTC token helpers. Display text stays intact."""

from __future__ import annotations

import math
import re
from typing import Sequence

from src.core.alignment.base import (
    AlignToken,
    TokenAlignment,
)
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


def build_align_tokens(
    blocks: Sequence[LyricBlock],
    *,
    stars_between: int = 1,
) -> list[AlignToken]:
    """Concatenate block lyrics with ``<star>`` wildcards around/between phrases."""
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
                        char=" ",
                        block_id=block.id,
                        word_index=None,
                    )
                )
            for char in clean:
                tokens.append(
                    AlignToken(
                        kind="lyric",
                        char=char,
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


def extract_token_spans(
    path_labels: Sequence[int],
    path_scores: Sequence[float],
    target_labels: Sequence[int],
) -> list[dict | None]:
    """Recover sequential target spans and confidence from a CTC path.

    ``path_scores`` are log-softmax scores from the backend. The returned
    ``score`` is the exponentiated mean, bounded to 0..1.
    """
    labels = list(path_labels)
    scores = list(path_scores)
    spans: list[dict | None] = []
    cursor = 0
    for target in target_labels:
        while cursor < len(labels) and labels[cursor] != target:
            cursor += 1
        if cursor >= len(labels):
            spans.append(None)
            continue
        start = cursor
        while cursor < len(labels) and labels[cursor] == target:
            cursor += 1
        spans.append(
            {
                "frame_start": start,
                "frame_end": cursor,
                # The backend aligns log-softmax emissions. Convert the mean
                # log score to a bounded 0..1 confidence for downstream use.
                "score": math.exp(
                    min(
                        0.0,
                        float(sum(scores[start:cursor]) / max(1, cursor - start)),
                    )
                ),
            }
        )
    return spans


def token_alignment_to_segments(
    blocks: Sequence[LyricBlock],
    alignment: TokenAlignment,
) -> dict:
    """Group aligned tokens into segments with word and block confidence."""
    by_block: dict[int, dict] = {}
    for item in alignment.tokens:
        token = item.token
        if token.kind != "lyric" or token.block_id is None:
            continue
        entry = by_block.setdefault(
            token.block_id,
            {"spans": [], "words": {}, "scores": []},
        )
        entry["spans"].append((item.start, item.end))
        entry["scores"].append(float(item.score))
        if token.word_index is not None:
            entry["words"].setdefault(token.word_index, []).append(
                (item.start, item.end, float(item.score))
            )

    segments = []
    for block in blocks:
        entry = by_block.get(block.id)
        if not entry or not entry["spans"]:
            continue
        display_words = block.get_words()
        words = []
        for word_index, timings in sorted(entry["words"].items()):
            if word_index >= len(display_words):
                continue
            words.append(
                {
                    "word": display_words[word_index],
                    "start": min(start for start, _, _ in timings),
                    "end": max(end for _, end, _ in timings),
                    "score": sum(score for _, _, score in timings) / len(timings),
                }
            )
        segments.append(
            {
                "_block_id": block.id,
                "text": block.text,
                "start": min(start for start, _ in entry["spans"]),
                "end": max(end for _, end in entry["spans"]),
                "words": words,
                "score": sum(entry["scores"]) / len(entry["scores"]),
            }
        )
    return {"segments": segments}


def segments_in_for_blocks(
    blocks: Sequence[LyricBlock],
    start: float,
    end: float,
) -> list[dict]:
    """Identity-keyed input segments covering ``[start, end]``."""
    return [
        {
            "text": block.text,
            "start": float(start),
            "end": float(end),
            "_block_id": block.id,
        }
        for block in blocks
        if (block.text or "").strip()
    ]
