"""Run Auto-Sync engines over the benchmark songs and print word-level KPIs.

Usage (repo root)::

    venv/Scripts/python -m build_tools.sync_bench.run --engines current_ipa_firstlast hybrid
    venv/Scripts/python -m build_tools.sync_bench.run --songs identity_crisis --engines hybrid
    venv/Scripts/python -m build_tools.sync_bench.run --corpus jamendo --languages es de --per-language 5

Songs come from ``songs.json`` (tracked) plus ``songs.local.json`` (gitignored,
for UltraStar files and audio outside the repo). ``--corpus jamendo`` uses the
JamendoLyrics MultiLang set instead (en/es/de/fr, see ``jamendo.py``).
Results go to ``results/``.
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
    ensure_vocals,
    load_reference,
    reference_word_count,
)

RESULTS_DIR = HERE / "results"
SEPARATION_CACHE = HERE / "cache" / "sep"
COLUMNS = (
    "onset_within_100ms",
    "onset_within_250ms",
    "onset_median_ms",
    "onset_mae_ms",
    "onset_signed_median_ms",
    "end_median_ms",
    "dubious_rate",
    "dubious_recall",
)


def aggregate(results: list[dict]) -> dict[tuple[str, str], dict]:
    """Pooled KPIs per ``(engine, scope)``: ``"ALL"``, each language, and the
    same scopes restricted to human-verified words (``"<scope>/verified"``).

    Pooling the word pairs weights every song by its reference word count.
    """
    pooled: dict[tuple[str, str], list[dict]] = {}
    for result in results:
        verified = [p for p in result["pairs"] if p.get("verified", True)]
        for scope in ("ALL", result.get("language", "ja")):
            pooled.setdefault((result["engine"], scope), []).extend(result["pairs"])
            pooled.setdefault((result["engine"], f"{scope}/verified"), []).extend(verified)
    return {key: summarize(pairs) for key, pairs in pooled.items()}


def format_row(label: str, song: str, summary: dict, extra: str = "") -> str:
    return (
        f"{label:28s} {song:22s} n={summary.get('words', 0):4d} "
        + " ".join(f"{c.replace('onset_', '')}={summary.get(c)}" for c in COLUMNS)
        + extra
    )


def load_manifest() -> list[dict]:
    songs = json.loads((HERE / "songs.json").read_text(encoding="utf-8"))
    local = HERE / "songs.local.json"
    if local.exists():
        songs += json.loads(local.read_text(encoding="utf-8"))
    return songs


def load_corpus(name: str) -> list[dict]:
    if name == "jamendo":
        from build_tools.sync_bench.jamendo import manifest_entries

        return manifest_entries()
    return load_manifest()


def select_songs(
    songs: list[dict],
    ids: list[str] | None = None,
    languages: list[str] | None = None,
    per_language: int | None = None,
) -> list[dict]:
    """Filter by id / language, keeping at most ``per_language`` songs each."""
    selected, counts = [], {}
    for song in songs:
        language = song.get("language", "ja")
        if ids and song["id"] not in ids:
            continue
        if languages and language not in languages:
            continue
        if per_language is not None and counts.get(language, 0) >= per_language:
            continue
        counts[language] = counts.get(language, 0) + 1
        selected.append(song)
    return selected


def run_one(engine_name: str, entry: dict) -> dict:
    reference = load_reference(entry, HERE)
    started = time.perf_counter()
    try:
        ensure_vocals(reference, SEPARATION_CACHE)
        predicted = ENGINES[engine_name](reference)
        error = None
    except Exception as exc:  # noqa: BLE001
        predicted, error = [], f"{type(exc).__name__}: {exc}"
    elapsed = time.perf_counter() - started
    pairs = word_pairs(reference, predicted)
    result = {
        "engine": engine_name,
        "song": reference["song_id"],
        "language": reference.get("language", "ja"),
        "vocals_separated": bool(reference.get("vocals_separated")),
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


def load_saved(engine_name: str, entry: dict) -> dict | None:
    """Saved result re-scored against the *current* reference (no engine run).

    Predictions are rebuilt from the stored pairs, so reference changes (e.g.
    the ``verified`` flag, trust level) apply without re-aligning.
    """
    path = RESULTS_DIR / engine_name / f"{entry['id']}.json"
    if not path.exists():
        return None
    saved = json.loads(path.read_text(encoding="utf-8"))
    reference = load_reference(entry, HERE)
    predicted = [{"words": []} for _ in reference["blocks"]]
    for pair in saved["pairs"]:
        if pair.get("pred_start") is None or pair["block"] >= len(predicted):
            continue
        words = predicted[pair["block"]]["words"]
        words.extend([None] * (pair["word"] + 1 - len(words)))
        words[pair["word"]] = {
            "start": pair["pred_start"],
            "end": pair["pred_end"],
            "dubious": pair.get("dubious", False),
        }
    pairs = word_pairs(reference, predicted)
    return {
        **saved,
        "language": reference.get("language", "ja"),
        "summary": summarize(pairs),
        "pairs": pairs,
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--engines", nargs="+", default=["hybrid"])
    parser.add_argument("--songs", nargs="*", default=None)
    parser.add_argument(
        "--summary-only",
        action="store_true",
        help="re-score saved results against current references; run no engine",
    )
    parser.add_argument(
        "--corpus",
        choices=("default", "jamendo"),
        default="default",
        help="default = songs.json (+ songs.local.json); jamendo = JamendoLyrics",
    )
    parser.add_argument(
        "--resume",
        action="store_true",
        help="reuse saved results (re-scored) and only run missing engine/song pairs",
    )
    parser.add_argument("--languages", nargs="*", default=None)
    parser.add_argument(
        "--per-language", type=int, default=None, help="cap songs per language"
    )
    parser.add_argument(
        "--reverse",
        action="store_true",
        help="process songs last-to-first (a 2nd --resume process meets the 1st halfway)",
    )
    args = parser.parse_args()

    songs = select_songs(
        load_corpus(args.corpus), args.songs, args.languages, args.per_language
    )
    if args.reverse:
        songs.reverse()
    rows = []
    for engine in args.engines:
        for entry in songs:
            result = None
            if args.summary_only or args.resume:
                result = load_saved(engine, entry)
            if result is None:
                if args.summary_only:
                    print(f"{engine:28s} {entry['id']:22s} (no saved result)")
                    continue
                result = run_one(engine, entry)
            rows.append(result)
            print(
                format_row(
                    engine,
                    result["song"],
                    result["summary"],
                    f" t={result['wall_clock_s']}s"
                    + (f" ERROR={result['error']}" if result["error"] else ""),
                ),
                flush=True,
            )
    if len(rows) > 1:
        print()
        for (engine, scope), summary in sorted(aggregate(rows).items()):
            print(format_row(engine, f"[{scope}]", summary), flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
