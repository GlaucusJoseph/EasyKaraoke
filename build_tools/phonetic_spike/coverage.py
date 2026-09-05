"""Dictionary coverage screen for phonetic-spike candidates (no alignment)."""

from __future__ import annotations

from typing import Any, Mapping, Sequence

from src.core.alignment.wav2vec2 import lyric_dictionary_coverage

COVERAGE_THRESHOLD = 0.95


def unit_coverage_report(
    tokens: Sequence[Any],
    dictionary: Mapping[str, int],
    *,
    blank_id: int = 0,
) -> dict[str, Any]:
    """Reuse the product coverage helper and add spike field names."""
    raw = lyric_dictionary_coverage(
        tokens,
        dict(dictionary),
        blank_id=blank_id,
    )
    total = raw["lyric_chars"]
    oov = raw["oov"]
    rate = raw["in_dictionary_rate"]
    return {
        **raw,
        "unit_dictionary_coverage": rate,
        "wildcard_unit_rate": (oov / total) if total else None,
    }


def passes_coverage_screen(
    report: Mapping[str, Any],
    *,
    threshold: float = COVERAGE_THRESHOLD,
) -> bool:
    rate = report.get("unit_dictionary_coverage")
    return rate is not None and float(rate) >= threshold
