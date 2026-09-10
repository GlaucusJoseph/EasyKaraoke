#!/usr/bin/env python3
"""Analyze manual corrections in projects/ against the latest sync_report.

Compares project.json (user-corrected timings) with the newest sidecar in
sync_reports/ when present. Writes JSON to build_tools/corpus_analyze_result.json
and a human-readable summary to stdout.

  venv/Scripts/python build_tools/corpus_analyze.py
"""

from __future__ import annotations

import argparse
import json
import statistics
from collections import defaultdict
from pathlib import Path
from typing import Any, Optional

try:
    from build_tools.auto_sync_compare import load_results
except ImportError:  # running as `python build_tools/corpus_analyze.py`
    from auto_sync_compare import load_results

REPO_ROOT = Path(__file__).resolve().parents[1]
PROJECTS_DIR = REPO_ROOT / "projects"
DEFAULT_RESULT_PATH = Path(__file__).resolve().parent / "corpus_analyze_result.json"


def latest_sync_report(project_dir: Path) -> Optional[Path]:
    reports_dir = project_dir / "sync_reports"
    if not reports_dir.is_dir():
        return None
    reports = [
        path
        for path in reports_dir.glob("*.json")
        if path.is_file() and path.name != ".gitkeep"
    ]
    if not reports:
        return None
    return sorted(reports, key=lambda path: path.name)[-1]


def _block_mean_score(block: dict) -> Optional[float]:
    scores = [
        float(word["score"])
        for word in (block.get("word_timings") or [])
        if isinstance(word, dict) and word.get("score") is not None
    ]
    if not scores:
        return None
    return sum(scores) / len(scores)


def _pearson_score_vs_corrected(blocks: list[dict]) -> Optional[float]:
    pairs: list[tuple[float, float]] = []
    for block in blocks:
        score = _block_mean_score(block)
        if score is None:
            continue
        corrected = 1.0 if block.get("timing_source") == "manual" else 0.0
        pairs.append((score, corrected))
    if len(pairs) < 2:
        return None
    xs = [item[0] for item in pairs]
    ys = [item[1] for item in pairs]
    if len(set(xs)) < 2 or len(set(ys)) < 2:
        return None
    try:
        return float(statistics.correlation(xs, ys))
    except statistics.StatisticsError:
        return None


def _delta_timing_mean_ms(blocks: list[dict], report: Optional[dict]) -> Optional[float]:
    """Mean |start_corrected - start_auto| in ms using block_id matching."""
    if not report:
        return None
    auto_blocks = report.get("blocks") or report.get("segments") or []
    if not auto_blocks:
        return None
    # Build lookup by block_id for robustness
    auto_by_id: dict[int, dict] = {}
    for ab in auto_blocks:
        if isinstance(ab, dict) and ab.get("block_id") is not None:
            try:
                auto_by_id[int(ab["block_id"])] = ab
            except (TypeError, ValueError):
                continue
    if not auto_by_id:
        return None
    deltas: list[float] = []
    for block in blocks:
        bid = block.get("id")
        if bid is None:
            continue
        try:
            auto = auto_by_id.get(int(bid))
        except (TypeError, ValueError):
            continue
        if auto is None:
            continue
        auto_start = auto.get("start_time", auto.get("start"))
        corrected = block.get("start_time")
        if auto_start is None or corrected is None:
            continue
        try:
            deltas.append(abs(float(corrected) - float(auto_start)) * 1000.0)
        except (TypeError, ValueError):
            continue
    return (sum(deltas) / len(deltas)) if deltas else None


def analyze_project(project_dir: Path) -> dict[str, Any]:
    project_path = project_dir / "project.json"
    project = json.loads(project_path.read_text(encoding="utf-8"))
    blocks = [block for block in (project.get("blocks") or []) if isinstance(block, dict)]
    n_total = len(blocks)
    n_manual = sum(1 for block in blocks if block.get("timing_source") == "manual")
    n_auto = sum(1 for block in blocks if block.get("timing_source") == "auto")
    n_unspecified = n_total - n_manual - n_auto
    correction_rate = (n_manual / n_total) if n_total else 0.0

    report_path = latest_sync_report(project_dir)
    report = load_results([report_path])[0] if report_path is not None else None

    return {
        "song": project_dir.name,
        "n_blocks_total": n_total,
        "n_blocks_manual": n_manual,
        "n_blocks_auto": n_auto,
        "n_blocks_unspecified": n_unspecified,
        "correction_rate": round(correction_rate, 6),
        "delta_timing_mean_ms": _delta_timing_mean_ms(blocks, report),
        "low_score_correction_correlation": _pearson_score_vs_corrected(blocks),
        "sync_report": str(report_path.relative_to(REPO_ROOT)) if report_path else None,
        "align_engine": None if report is None else report.get("align_engine"),
        "align_language": None if report is None else report.get("align_language"),
        "degradation_step": None if report is None else report.get("degradation_step"),
        "wildcard_unit_rate": None if report is None else report.get("wildcard_unit_rate"),
        "manual_texts": [
            (block.get("text") or "").strip()
            for block in blocks
            if block.get("timing_source") == "manual"
        ],
    }


def analyze_corpus(projects_dir: Path = PROJECTS_DIR) -> dict[str, Any]:
    songs: list[dict[str, Any]] = []
    if projects_dir.is_dir():
        for project_dir in sorted(projects_dir.iterdir()):
            if not project_dir.is_dir():
                continue
            if not (project_dir / "project.json").is_file():
                continue
            songs.append(analyze_project(project_dir))

    engine_buckets: dict[tuple[Any, Any, Any], list[float]] = defaultdict(list)
    text_counts: dict[str, int] = defaultdict(int)
    for song in songs:
        key = (
            song.get("align_engine"),
            song.get("align_language"),
            song.get("degradation_step"),
        )
        if key != (None, None, None):
            engine_buckets[key].append(float(song["correction_rate"]))
        for text in song.get("manual_texts") or []:
            if text:
                text_counts[text] += 1

    by_engine = [
        {
            "align_engine": engine,
            "align_language": language,
            "degradation_step": degraded,
            "n_songs": len(rates),
            "correction_rate_mean": round(sum(rates) / len(rates), 6),
        }
        for (engine, language, degraded), rates in sorted(engine_buckets.items())
    ]
    frequent_manual = [
        {"text": text, "n_songs": count}
        for text, count in sorted(text_counts.items(), key=lambda item: (-item[1], item[0]))[:20]
    ]
    return {
        "n_songs": len(songs),
        "songs": songs,
        "by_engine_language_degradation": by_engine,
        "frequent_manual_texts": frequent_manual,
    }


def render_summary(result: dict[str, Any]) -> str:
    lines = [
        f"Corpus: {result['n_songs']} song(s)",
        "",
        "Per song:",
    ]
    for song in result.get("songs") or []:
        corr = song["correction_rate"]
        delta = song.get("delta_timing_mean_ms")
        pearson = song.get("low_score_correction_correlation")
        delta_s = "n/a" if delta is None else f"{delta:.1f}"
        pearson_s = "n/a" if pearson is None else f"{pearson:.3f}"
        lines.append(
            f"  {song['song']}: blocks={song['n_blocks_total']} "
            f"manual={song['n_blocks_manual']} "
            f"correction_rate={corr:.3f} "
            f"delta_timing_mean_ms={delta_s} "
            f"score_vs_manual={pearson_s} "
            f"report={song.get('sync_report') or 'none'}"
        )
    lines.append("")
    lines.append("By engine / language / degradation:")
    buckets = result.get("by_engine_language_degradation") or []
    if not buckets:
        lines.append("  (no sync_reports yet)")
    else:
        for bucket in buckets:
            lines.append(
                f"  engine={bucket['align_engine']} "
                f"lang={bucket['align_language']} "
                f"degraded={bucket['degradation_step']} "
                f"songs={bucket['n_songs']} "
                f"correction_rate_mean={bucket['correction_rate_mean']:.3f}"
            )
    lines.append("")
    lines.append("Frequent manually-corrected texts:")
    texts = result.get("frequent_manual_texts") or []
    if not texts:
        lines.append("  (none)")
    else:
        for item in texts[:10]:
            preview = item["text"].replace("\n", " / ")
            if len(preview) > 80:
                preview = preview[:77] + "..."
            lines.append(f"  [{item['n_songs']}] {preview}")
    return "\n".join(lines) + "\n"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--projects-dir",
        type=Path,
        default=PROJECTS_DIR,
        help="Root folder containing song project directories",
    )
    parser.add_argument(
        "--out",
        type=Path,
        default=DEFAULT_RESULT_PATH,
        help="JSON output path (gitignored by default)",
    )
    args = parser.parse_args()
    result = analyze_corpus(args.projects_dir)
    args.out.write_text(
        json.dumps(result, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    print(render_summary(result), end="")
    print(f"Wrote {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
