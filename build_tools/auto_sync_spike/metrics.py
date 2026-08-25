"""Shared metrics for Auto-sync baseline / WhisperX eval."""

from __future__ import annotations

import statistics
from typing import Any, Iterable, List, Optional, Sequence, Tuple


def mae_ms(pairs: Sequence[Tuple[float, float]]) -> Optional[float]:
    """Mean absolute error in milliseconds for (pred, ref) onset pairs."""
    if not pairs:
        return None
    return statistics.mean(abs(p - r) * 1000.0 for p, r in pairs)


def median_ae_ms(pairs: Sequence[Tuple[float, float]]) -> Optional[float]:
    if not pairs:
        return None
    return statistics.median(abs(p - r) * 1000.0 for p, r in pairs)


def phrase_onset_pairs(
    predicted_blocks: Sequence[Any],
    reference_blocks: Sequence[dict],
) -> Tuple[List[Tuple[float, float]], int, int]:
    """Match by index: positioned predicted vs reference phrases.

    Returns (onset_pairs, positioned_count, failed_count).
    """
    pairs: List[Tuple[float, float]] = []
    positioned = 0
    failed = 0
    n = min(len(predicted_blocks), len(reference_blocks))
    for i in range(n):
        block = predicted_blocks[i]
        ref = reference_blocks[i]
        is_pos = getattr(block, "is_positioned", None)
        positioned_flag = is_pos() if callable(is_pos) else (
            float(getattr(block, "end_time", 0.0) or 0.0)
            > float(getattr(block, "start_time", 0.0) or 0.0)
        )
        if positioned_flag:
            positioned += 1
            pairs.append((float(block.start_time), float(ref["ref_start"])))
        else:
            failed += 1
    # Extra predicted without ref, or leftover refs, count as failed if unpositioned already handled
    for i in range(n, len(predicted_blocks)):
        block = predicted_blocks[i]
        is_pos = getattr(block, "is_positioned", None)
        if not (is_pos() if callable(is_pos) else False):
            failed += 1
    return pairs, positioned, failed


def word_onset_pairs(
    predicted_blocks: Sequence[Any],
    reference_blocks: Sequence[dict],
) -> List[Tuple[float, float]]:
    """Word-level onset pairs when both sides have words (index-aligned)."""
    pairs: List[Tuple[float, float]] = []
    n = min(len(predicted_blocks), len(reference_blocks))
    for i in range(n):
        block = predicted_blocks[i]
        ref_words = reference_blocks[i].get("ref_words") or []
        wts = getattr(block, "word_timings", None) or []
        m = min(len(wts), len(ref_words))
        for j in range(m):
            pairs.append((float(wts[j].start_time), float(ref_words[j]["start"])))
    return pairs


def summarize_run(
    *,
    engine: str,
    model_name: str,
    language: Optional[str],
    wall_clock_s: float,
    predicted_blocks: Sequence[Any],
    reference_blocks: Sequence[dict],
    extra: Optional[dict] = None,
) -> dict:
    total = len(reference_blocks)
    phrase_pairs, positioned, failed = phrase_onset_pairs(
        predicted_blocks, reference_blocks
    )
    word_pairs = word_onset_pairs(predicted_blocks, reference_blocks)
    report = {
        "engine": engine,
        "model_name": model_name,
        "language": language,
        "wall_clock_s": round(wall_clock_s, 3),
        "blocks_total": total,
        "blocks_positioned": positioned,
        "blocks_failed": failed,
        "blocks_positioned_pct": round(100.0 * positioned / total, 1) if total else 0.0,
        "phrase_onset_mae_ms": (
            round(mae_ms(phrase_pairs), 1) if phrase_pairs else None
        ),
        "phrase_onset_median_ae_ms": (
            round(median_ae_ms(phrase_pairs), 1) if phrase_pairs else None
        ),
        "word_onset_mae_ms": round(mae_ms(word_pairs), 1) if word_pairs else None,
        "word_onset_median_ae_ms": (
            round(median_ae_ms(word_pairs), 1) if word_pairs else None
        ),
        "word_pairs_n": len(word_pairs),
        "phrase_pairs_n": len(phrase_pairs),
    }
    if extra:
        report.update(extra)
    return report
