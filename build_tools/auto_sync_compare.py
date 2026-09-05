#!/usr/bin/env python3
"""Compare N Auto-sync eval result JSONs into a markdown table.

The first result is the baseline. Later columns are marked improved /
regressed / same against it. Missing metrics render as n/a rather than 0.

  venv/Scripts/python build_tools/auto_sync_compare.py \\
    example/temporal/phase0_baseline_identity_result.json \\
    example/temporal/phase3_candidate_identity_result.json \\
    --labels baseline,candidate
"""

from __future__ import annotations

import argparse
import json
import math
import sys
from pathlib import Path
from typing import Any, Iterable, Optional, Sequence

# (metric_key, direction) — direction is "lower" or "higher" is better.
CYCLE_METRICS: tuple[tuple[str, str], ...] = (
    ("word_onset_mae_ms", "lower"),
    ("word_onset_median_ae_ms", "lower"),
    ("word_onset_p90_ae_ms", "lower"),
    ("word_onset_p95_ae_ms", "lower"),
    ("word_onset_gt_1s_count", "lower"),
    ("word_onset_gt_2s_count", "lower"),
    ("word_boundary_mae_ms", "lower"),
    ("word_boundary_p90_ae_ms", "lower"),
    ("word_boundary_p95_ae_ms", "lower"),
    ("word_boundary_gt_1s_count", "lower"),
    ("word_boundary_gt_2s_count", "lower"),
    ("phrase_onset_mae_ms", "lower"),
    ("phrase_onset_median_ae_ms", "lower"),
    ("mean_word_confidence", "higher"),
    ("unit_dictionary_coverage", "higher"),
    ("wildcard_unit_rate", "lower"),
    ("nesting_count", "lower"),
    ("monotonicity_violations", "lower"),
    ("wall_clock_s", "lower"),
)


def classify_change(direction: str, baseline: Any, value: Any) -> str:
    """Return improved / regressed / same / n/a for one metric pair."""
    if baseline is None or value is None:
        return "n/a"
    if direction not in ("lower", "higher"):
        raise ValueError(f"direction must be 'lower' or 'higher', got {direction!r}")
    baseline_f = float(baseline)
    value_f = float(value)
    if math.isclose(baseline_f, value_f, rel_tol=1e-6, abs_tol=1e-9):
        return "same"
    if direction == "lower":
        return "improved" if value_f < baseline_f else "regressed"
    return "improved" if value_f > baseline_f else "regressed"


def _format_cell(value: Any) -> str:
    if value is None:
        return "n/a"
    return str(value)


def _format_verdict(direction: str, baseline: Any, value: Any) -> str:
    status = classify_change(direction, baseline, value)
    if status in ("n/a", "same"):
        return status
    delta = float(value) - float(baseline)
    sign = "+" if delta > 0 else ""
    return f"{status} ({sign}{delta:g})"


def render_comparison_table(
    results: Sequence[dict],
    labels: Optional[Sequence[str]] = None,
    metrics: Sequence[tuple[str, str]] = CYCLE_METRICS,
) -> str:
    """Render a markdown table comparing ``results`` against the first column."""
    if not results:
        raise ValueError("at least one result is required")
    if labels is None:
        labels = [f"run_{index}" for index in range(len(results))]
    if len(labels) != len(results):
        raise ValueError(
            f"label count ({len(labels)}) must match result count ({len(results)})"
        )

    header = ["metric", "direction", labels[0]]
    for label in labels[1:]:
        header.extend([label, f"vs {labels[0]}"])

    lines = [
        "| " + " | ".join(header) + " |",
        "| " + " | ".join("---" for _ in header) + " |",
    ]
    baseline = results[0]
    for key, direction in metrics:
        direction_label = f"{direction} is better"
        cells = [key, direction_label, _format_cell(baseline.get(key))]
        for result in results[1:]:
            value = result.get(key)
            cells.append(_format_cell(value))
            cells.append(_format_verdict(direction, baseline.get(key), value))
        lines.append("| " + " | ".join(cells) + " |")
    return "\n".join(lines) + "\n"


def load_results(paths: Iterable[Path]) -> list[dict]:
    loaded: list[dict] = []
    for path in paths:
        payload = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(payload, dict):
            raise ValueError(f"{path} is not a JSON object")
        loaded.append(payload)
    return loaded


def parse_labels(raw: Optional[str], count: int) -> list[str]:
    if raw is None:
        return [f"run_{index}" for index in range(count)]
    labels = [part.strip() for part in raw.split(",")]
    if len(labels) != count:
        raise ValueError(
            f"--labels has {len(labels)} entries but {count} result files were given"
        )
    return labels


def main(argv: Optional[Sequence[str]] = None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "results",
        nargs="+",
        type=Path,
        help="Eval result JSON paths; the first is the baseline",
    )
    parser.add_argument(
        "--labels",
        default=None,
        help="Comma-separated column labels matching the result files",
    )
    parser.add_argument(
        "--out",
        type=Path,
        default=None,
        help="Optional markdown output path (also printed to stdout)",
    )
    args = parser.parse_args(argv)

    missing = [str(path) for path in args.results if not path.is_file()]
    if missing:
        print("ERROR: missing " + ", ".join(missing), file=sys.stderr)
        return 1

    try:
        labels = parse_labels(args.labels, len(args.results))
        table = render_comparison_table(load_results(args.results), labels)
    except (OSError, ValueError, json.JSONDecodeError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1

    print(table, end="")
    if args.out is not None:
        args.out.write_text(table, encoding="utf-8")
        print(f"Wrote {args.out}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
