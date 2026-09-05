"""Shared metrics for Auto-sync baseline / WhisperX eval."""

from __future__ import annotations

import statistics
from typing import Any, List, Optional, Sequence, Tuple


def _is_positioned(block: Any) -> bool:
    is_pos = getattr(block, "is_positioned", None)
    if callable(is_pos):
        return bool(is_pos())
    try:
        return float(getattr(block, "end_time", 0.0)) > float(
            getattr(block, "start_time", 0.0)
        )
    except (TypeError, ValueError):
        return False


def _span_order_metrics(spans: Sequence[Tuple[float, float]]) -> dict:
    monotonicity_violations = sum(
        1
        for previous, current in zip(spans, spans[1:])
        if current[0] < previous[0]
    )
    overlap_count = 0
    overlap_seconds = 0.0
    for previous, current in zip(spans, spans[1:]):
        overlap = min(previous[1], current[1]) - max(previous[0], current[0])
        if overlap > 0.0:
            overlap_count += 1
            overlap_seconds += overlap

    nesting_count = 0
    for outer_index, outer in enumerate(spans):
        for inner in spans[outer_index + 1 :]:
            if (
                (outer[0] < inner[0] and inner[1] < outer[1])
                or (inner[0] < outer[0] and outer[1] < inner[1])
            ):
                nesting_count += 1
    return {
        "monotonicity_violations": monotonicity_violations,
        "nesting_count": nesting_count,
        "overlap_count": overlap_count,
        "overlap_seconds": round(overlap_seconds, 3),
    }


def span_order_metrics(intervals: Sequence[Any]) -> dict:
    """Measure order metrics for ``(start, end)`` pairs or segment dicts."""
    spans = []
    for interval in intervals:
        if isinstance(interval, dict):
            start, end = interval.get("start"), interval.get("end")
        else:
            start, end = interval
        if start is not None and end is not None and float(end) > float(start):
            spans.append((float(start), float(end)))
    return _span_order_metrics(spans)


def order_metrics(predicted_blocks: Sequence[Any]) -> dict:
    """Measure structural timing order independently from onset accuracy."""
    positioned = [
        block for block in predicted_blocks if _is_positioned(block)
    ]
    spans = [
        (float(block.start_time), float(block.end_time))
        for block in positioned
    ]
    structural = _span_order_metrics(spans)

    word_durations = [
        float(word.end_time) - float(word.start_time)
        for block in positioned
        for word in (getattr(block, "word_timings", None) or [])
    ]
    return {
        **structural,
        "max_word_duration": round(max(word_durations), 3)
        if word_durations
        else None,
        "blocks_positioned_for_order": len(positioned),
    }


def mae_ms(pairs: Sequence[Tuple[float, float]]) -> Optional[float]:
    """Mean absolute error in milliseconds for (pred, ref) onset pairs."""
    if not pairs:
        return None
    return statistics.mean(abs(p - r) * 1000.0 for p, r in pairs)


def median_ae_ms(pairs: Sequence[Tuple[float, float]]) -> Optional[float]:
    if not pairs:
        return None
    return statistics.median(abs(p - r) * 1000.0 for p, r in pairs)


# Inclusive tail thresholds: an error of exactly 1000 ms is a visible 1 s miss.
GT_1S_MS = 1000.0
GT_2S_MS = 2000.0

# Optional fields filled by later phases; Phase 0 eval emits them as null.
OPTIONAL_ALIGN_FIELDS = (
    "wildcard_unit_rate",
    "align_units_kind",
    "unit_dictionary_coverage",
    "stem_role_used",
    "vocal_activity_coverage_s",
)


def absolute_errors_ms(pairs: Sequence[Tuple[float, float]]) -> List[float]:
    """Absolute errors in milliseconds for (pred, ref) pairs."""
    return [abs(pred - ref) * 1000.0 for pred, ref in pairs]


def linear_percentile(values: Sequence[float], p: float) -> Optional[float]:
    """Percentile with linear interpolation (NumPy ``method='linear'``).

    Rank is ``(p / 100) * (n - 1)``. Empty input returns ``None``.
    """
    if not values:
        return None
    if p < 0.0 or p > 100.0:
        raise ValueError(f"percentile p must be in [0, 100], got {p}")
    ordered = sorted(float(value) for value in values)
    count = len(ordered)
    if count == 1:
        return ordered[0]
    rank = (p / 100.0) * (count - 1)
    lower = int(rank)
    upper = min(lower + 1, count - 1)
    fraction = rank - lower
    return ordered[lower] + fraction * (ordered[upper] - ordered[lower])


def tail_count(errors_ms: Sequence[float], threshold_ms: float) -> int:
    """Count absolute errors at or above ``threshold_ms`` (inclusive)."""
    return sum(1 for error in errors_ms if error >= threshold_ms)


def _pair_tail_metrics(pairs: Sequence[Tuple[float, float]], prefix: str) -> dict:
    if not pairs:
        return {
            f"{prefix}_p90_ae_ms": None,
            f"{prefix}_p95_ae_ms": None,
            f"{prefix}_gt_1s_count": None,
            f"{prefix}_gt_2s_count": None,
        }
    errors = absolute_errors_ms(pairs)
    p90 = linear_percentile(errors, 90.0)
    p95 = linear_percentile(errors, 95.0)
    return {
        f"{prefix}_p90_ae_ms": round(p90, 1) if p90 is not None else None,
        f"{prefix}_p95_ae_ms": round(p95, 1) if p95 is not None else None,
        f"{prefix}_gt_1s_count": tail_count(errors, GT_1S_MS),
        f"{prefix}_gt_2s_count": tail_count(errors, GT_2S_MS),
    }


def nested_reference_indices(reference_blocks: Sequence[dict]) -> List[int]:
    """Return indices of reference phrases nested inside another phrase."""
    spans: List[Tuple[int, float, float]] = []
    for index, block in enumerate(reference_blocks):
        start = block.get("ref_start")
        end = block.get("ref_end")
        if start is None or end is None or float(end) <= float(start):
            continue
        spans.append((index, float(start), float(end)))
    nested: List[int] = []
    for index, start, end in spans:
        for other_index, other_start, other_end in spans:
            if index == other_index:
                continue
            if other_start < start and end < other_end:
                nested.append(index)
                break
    return nested


def phrase_onset_pairs_for_indices(
    predicted_blocks: Sequence[Any],
    reference_blocks: Sequence[dict],
    indices: Sequence[int],
) -> List[Tuple[float, float]]:
    """Onset pairs for a subset of phrase indices."""
    pairs: List[Tuple[float, float]] = []
    for index in indices:
        if index >= len(predicted_blocks) or index >= len(reference_blocks):
            continue
        block = predicted_blocks[index]
        ref = reference_blocks[index]
        is_pos = getattr(block, "is_positioned", None)
        positioned_flag = (
            is_pos()
            if callable(is_pos)
            else (
                float(getattr(block, "end_time", 0.0) or 0.0)
                > float(getattr(block, "start_time", 0.0) or 0.0)
            )
        )
        if positioned_flag:
            pairs.append((float(block.start_time), float(ref["ref_start"])))
    return pairs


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


def word_boundary_pairs(
    predicted_blocks: Sequence[Any],
    reference_blocks: Sequence[dict],
) -> List[Tuple[float, float]]:
    """Word end-time pairs when both sides have words (index-aligned)."""
    pairs: List[Tuple[float, float]] = []
    n = min(len(predicted_blocks), len(reference_blocks))
    for i in range(n):
        block = predicted_blocks[i]
        ref_words = reference_blocks[i].get("ref_words") or []
        wts = getattr(block, "word_timings", None) or []
        m = min(len(wts), len(ref_words))
        for j in range(m):
            pairs.append((float(wts[j].end_time), float(ref_words[j]["end"])))
    return pairs


def _confidence_metrics(quality_report: Optional[dict]) -> dict:
    """Read confidence aggregates when the product report provides them."""
    if not quality_report:
        return {
            "mean_word_confidence": None,
            "low_conf_word_count": None,
        }
    return {
        "mean_word_confidence": quality_report.get("mean_word_confidence"),
        "low_conf_word_count": quality_report.get("low_conf_word_count"),
    }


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
    boundary_pairs = word_boundary_pairs(predicted_blocks, reference_blocks)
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
        "word_boundary_mae_ms": (
            round(mae_ms(boundary_pairs), 1) if boundary_pairs else None
        ),
        "word_boundary_median_ae_ms": (
            round(median_ae_ms(boundary_pairs), 1) if boundary_pairs else None
        ),
        "word_pairs_n": len(word_pairs),
        "word_boundary_pairs_n": len(boundary_pairs),
        "phrase_pairs_n": len(phrase_pairs),
    }
    quality_report = (extra or {}).get("quality_report")
    report.update(_confidence_metrics(quality_report))
    report.update(order_metrics(predicted_blocks))
    if extra:
        report.update(extra)
    report.update(_pair_tail_metrics(word_pairs, "word_onset"))
    report.update(_pair_tail_metrics(boundary_pairs, "word_boundary"))
    for field in OPTIONAL_ALIGN_FIELDS:
        report[field] = (extra or {}).get(field)
    return report
