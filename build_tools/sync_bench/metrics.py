"""Word-level metrics: prediction vs reference, matched by (block, word) index."""

from __future__ import annotations

import statistics
from typing import Optional, Sequence

ERROR_THRESHOLD_MS = 250.0


def _percentile(values: Sequence[float], p: float) -> Optional[float]:
    if not values:
        return None
    ordered = sorted(values)
    position = (len(ordered) - 1) * p
    low = int(position)
    high = min(low + 1, len(ordered) - 1)
    return ordered[low] + (ordered[high] - ordered[low]) * (position - low)


def word_pairs(reference: dict, predicted_blocks: Sequence[dict]) -> list[dict]:
    """Pair reference words with predicted words.

    ``predicted_blocks[i]["words"][j]`` is ``{"start", "end", "dubious"?}`` or None.
    """
    pairs = []
    for block_index, ref_block in enumerate(reference["blocks"]):
        pred_words = (
            predicted_blocks[block_index].get("words") or []
            if block_index < len(predicted_blocks)
            else []
        )
        for word_index, ref_word in enumerate(ref_block["words"]):
            if not ref_word:
                continue
            pred = pred_words[word_index] if word_index < len(pred_words) else None
            pairs.append(
                {
                    "block": block_index,
                    "word": word_index,
                    "text": ref_word["word"],
                    "ref_start": ref_word["start"],
                    "ref_end": ref_word["end"],
                    "pred_start": pred.get("start") if pred else None,
                    "pred_end": pred.get("end") if pred else None,
                    "dubious": bool(pred.get("dubious")) if pred else True,
                    "verified": bool(ref_word.get("verified", True)),
                }
            )
    return pairs


def summarize(pairs: Sequence[dict]) -> dict:
    """Aggregate KPIs. Missing predictions count as errors (infinite)."""
    total = len(pairs)
    if total == 0:
        return {"words": 0}
    onset_errors = []
    signed = []
    end_errors = []
    missing = 0
    for pair in pairs:
        if pair["pred_start"] is None:
            missing += 1
            onset_errors.append(float("inf"))
            continue
        delta = (pair["pred_start"] - pair["ref_start"]) * 1000.0
        signed.append(delta)
        onset_errors.append(abs(delta))
        if pair["pred_end"] is not None:
            end_errors.append(abs(pair["pred_end"] - pair["ref_end"]) * 1000.0)
    finite = [e for e in onset_errors if e != float("inf")]
    is_error = [e > ERROR_THRESHOLD_MS for e in onset_errors]
    flagged = [pair["dubious"] for pair in pairs]
    flagged_count = sum(flagged)
    error_count = sum(is_error)
    true_flags = sum(1 for f, e in zip(flagged, is_error) if f and e)
    return {
        "words": total,
        "missing": missing,
        "onset_within_100ms": round(sum(e <= 100 for e in onset_errors) / total, 4),
        "onset_within_250ms": round(sum(e <= 250 for e in onset_errors) / total, 4),
        "onset_within_500ms": round(sum(e <= 500 for e in onset_errors) / total, 4),
        "onset_mae_ms": round(statistics.fmean(finite), 1) if finite else None,
        "onset_median_ms": round(statistics.median(finite), 1) if finite else None,
        "onset_p90_ms": round(_percentile(finite, 0.9), 1) if finite else None,
        "onset_signed_median_ms": round(statistics.median(signed), 1) if signed else None,
        "end_mae_ms": round(statistics.fmean(end_errors), 1) if end_errors else None,
        "end_median_ms": round(statistics.median(end_errors), 1) if end_errors else None,
        "dubious_rate": round(flagged_count / total, 4),
        "dubious_recall": round(true_flags / error_count, 4) if error_count else None,
        "dubious_precision": round(true_flags / flagged_count, 4) if flagged_count else None,
    }
