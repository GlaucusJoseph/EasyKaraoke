"""Pure lyric→CTC token helpers. Display text stays intact."""

from __future__ import annotations

import math
from typing import Optional, Sequence

from src.core.alignment.base import (
    AlignToken,
    TokenAlignment,
)
from src.core.alignment.units import GraphemeUnitizer, TextUnitizer, sanitize_text_for_ctc
from src.models import LyricBlock

__all__ = [
    "build_align_tokens",
    "extract_token_spans",
    "sanitize_text_for_ctc",
    "segments_in_for_blocks",
    "token_alignment_to_segments",
]


def build_align_tokens(
    blocks: Sequence[LyricBlock],
    *,
    stars_between: int = 1,
    unitizer: Optional[TextUnitizer] = None,
) -> list[AlignToken]:
    """Concatenate block lyrics with ``<star>`` wildcards around/between phrases.

    Default ``unitizer`` is ``GraphemeUnitizer`` (legacy one-token-per-character).
    """
    active = unitizer if unitizer is not None else GraphemeUnitizer()
    return active.unitize(blocks, stars_between=stars_between)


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
    *,
    unit_kind: Optional[str] = None,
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
            token_str = token.unit or token.char or ""
            entry["words"].setdefault(token.word_index, []).append(
                (token_str, item.start, item.end, float(item.score))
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
            w_text = display_words[word_index]
            w_start = min(start for _, start, _, _ in timings)
            w_end = max(end for _, _, end, _ in timings)
            w_score = sum(score for _, _, _, score in timings) / len(timings)
            word_dict: dict = {
                "word": w_text,
                "start": w_start,
                "end": w_end,
                "score": w_score,
            }
            effective_kind = unit_kind or getattr(alignment, "unit_kind", None)
            if effective_kind == "phoneme":
                from src.core.alignment.syllables import is_ipa_vowel, syllabify_word

                if any(is_ipa_vowel(t[0]) for t in timings):
                    syls = syllabify_word(w_text, timings, w_start, w_end)
                    if syls:
                        word_dict["syllables"] = [s.to_dict() for s in syls]
            words.append(word_dict)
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
