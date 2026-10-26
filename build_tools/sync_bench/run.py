"""Run Auto-Sync engines over the benchmark songs and print word-level KPIs.

Usage (repo root)::

    venv/Scripts/python -m build_tools.sync_bench.run --engines current_ipa_firstlast hybrid
    venv/Scripts/python -m build_tools.sync_bench.run --songs identity_crisis --engines hybrid

Songs come from ``songs.json`` (tracked) plus ``songs.local.json`` (gitignored,
for UltraStar files and audio outside the repo). Results go to ``results/``.
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]))

from build_tools.sync_bench.engines import ENGINES  # noqa: E402
from build_tools.sync_bench.metrics import summarize, word_pairs  # noqa: E402
from build_tools.sync_bench.reference import (  # noqa: E402
    load_reference,
    reference_word_count,
)

RESULTS_DIR = HERE / "results"


def load_manifest() -> list[dict]:
    songs = json.loads((HERE / "songs.json").read_text(encoding="utf-8"))
    local = HERE / "songs.local.json"
    if local.exists():
        songs += json.loads(local.read_text(encoding="utf-8"))
    return songs


def run_one(engine_name: str, entry: dict) -> dict:
    reference = load_reference(entry, HERE)
    started = time.perf_counter()
    try:
        predicted = ENGINES[engine_name](reference)
        error = None
    except Exception as exc:  # noqa: BLE001
        predicted, error = [], f"{type(exc).__name__}: {exc}"
    elapsed = time.perf_counter() - started
    pairs = word_pairs(reference, predicted)
    result = {
        "engine": engine_name,
        "song": reference["song_id"],
        "ref_words": reference_word_count(reference),
        "wall_clock_s": round(elapsed, 1),
        "error": error,
        "summary": summarize(pairs),
        "pairs": pairs,
    }
    out = RESULTS_DIR / engine_name / f"{reference['song_id']}.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(result, ensure_ascii=False, indent=1), encoding="utf-8")
    return result


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--engines", nargs="+", default=["hybrid"])
    parser.add_argument("--songs", nargs="*", default=None)
    args = parser.parse_args()

    songs = [s for s in load_manifest() if not args.songs or s["id"] in args.songs]
    columns = (
        "onset_within_100ms",
        "onset_within_250ms",
        "onset_median_ms",
        "onset_mae_ms",
        "onset_signed_median_ms",
        "end_median_ms",
        "dubious_rate",
        "dubious_recall",
    )
    rows = []
    for engine in args.engines:
        for entry in songs:
            result = run_one(engine, entry)
            rows.append(result)
            summary = result["summary"]
            print(
                f"{engine:28s} {result['song']:22s} n={summary.get('words', 0):4d} "
                + " ".join(f"{c.replace('onset_', '')}={summary.get(c)}" for c in columns)
                + f" t={result['wall_clock_s']}s"
                + (f" ERROR={result['error']}" if result["error"] else ""),
                flush=True,
            )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
