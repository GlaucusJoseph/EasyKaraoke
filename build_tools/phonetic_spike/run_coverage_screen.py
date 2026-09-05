#!/usr/bin/env python3
"""Escalón 1: dictionary coverage for phonetic-spike candidates.

Does not run forced alignment and does not download MMS_FA weights.
WhisperX ES metadata may use the local torch hub cache.

  venv/Scripts/python build_tools/phonetic_spike/run_coverage_screen.py --all-fixtures
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO_ROOT))

from build_tools.phonetic_spike.coverage import (  # noqa: E402
    COVERAGE_THRESHOLD,
    passes_coverage_screen,
    unit_coverage_report,
)
from build_tools.phonetic_spike.dictionaries import try_load_dictionary  # noqa: E402
from build_tools.phonetic_spike.romanize import romanize_tokens_for_mms  # noqa: E402
from src.core.alignment.model_registry import (  # noqa: E402
    MODELS,
    PRIMARY_SPIKE_CANDIDATE,
    SECONDARY_SPIKE_CANDIDATE,
)
from src.core.alignment.units import GraphemeUnitizer  # noqa: E402
from src.models import LyricsModel  # noqa: E402

SPIKE_FIXTURES = REPO_ROOT / "build_tools" / "auto_sync_spike" / "fixtures"

FIXTURE_LYRICS = {
    "identity_crisis": REPO_ROOT / "example" / "temporal" / "identity_crisis.lyrics.json",
    "original_satire": SPIKE_FIXTURES / "original_satire.lyrics.json",
    "es_mix_synthetic": SPIKE_FIXTURES / "es_mix_synthetic.lyrics.json",
}

SCREEN_CANDIDATES = (
    "whisperx_wav2vec2",
    PRIMARY_SPIKE_CANDIDATE,
    SECONDARY_SPIKE_CANDIDATE,
)


def _load_blocks(lyrics_path: Path) -> list:
    payload = json.loads(lyrics_path.read_text(encoding="utf-8"))
    model = LyricsModel()
    for block in payload["blocks"]:
        model.add_block(block["text"])
    return model.get_blocks()


def _unitize(model_id: str, blocks) -> list:
    tokens = GraphemeUnitizer().unitize(blocks)
    if model_id == "mms_fa":
        return romanize_tokens_for_mms(tokens)
    return tokens


def render_table(rows: list[dict]) -> str:
    header = (
        "| fixture | candidate | coverage | wildcard | lyric units | "
        f"pass (≥ {COVERAGE_THRESHOLD:.2f}) | note |"
    )
    sep = "| --- | --- | --- | --- | --- | --- | --- |"
    lines = [header, sep]
    for row in rows:
        coverage = row.get("unit_dictionary_coverage")
        wildcard = row.get("wildcard_unit_rate")
        coverage_s = "n/a" if coverage is None else f"{coverage:.4f}"
        wildcard_s = "n/a" if wildcard is None else f"{wildcard:.4f}"
        units = row.get("lyric_chars")
        units_s = "n/a" if units is None else str(units)
        passed = row.get("passed")
        pass_s = "n/a" if passed is None else ("yes" if passed else "no")
        lines.append(
            f"| {row['fixture']} | {row['candidate']} | {coverage_s} | "
            f"{wildcard_s} | {units_s} | {pass_s} | {row.get('note', '')} |"
        )
    return "\n".join(lines) + "\n"


def screen_fixtures(
    *,
    fixtures: list[str],
    candidates: list[str],
) -> tuple[list[dict], int]:
    rows: list[dict] = []
    skip_count = 0
    for fixture_id in fixtures:
        lyrics_path = FIXTURE_LYRICS[fixture_id]
        if not lyrics_path.is_file():
            skip_count += 1
            for model_id in candidates:
                rows.append(
                    {
                        "fixture": fixture_id,
                        "candidate": model_id,
                        "unit_dictionary_coverage": None,
                        "wildcard_unit_rate": None,
                        "lyric_chars": None,
                        "passed": None,
                        "note": f"SKIP: missing {lyrics_path}",
                    }
                )
            continue
        blocks = _load_blocks(lyrics_path)
        dictionary_cache: dict[str, tuple] = {}
        for model_id in candidates:
            if model_id not in dictionary_cache:
                dictionary_cache[model_id] = try_load_dictionary(model_id)
            dictionary, blank_id, skip = dictionary_cache[model_id]
            if skip is not None:
                skip_count += 1
                rows.append(
                    {
                        "fixture": fixture_id,
                        "candidate": model_id,
                        "unit_dictionary_coverage": None,
                        "wildcard_unit_rate": None,
                        "lyric_chars": None,
                        "passed": None,
                        "note": skip,
                    }
                )
                continue
            tokens = _unitize(model_id, blocks)
            report = unit_coverage_report(tokens, dictionary, blank_id=blank_id)
            passed = passes_coverage_screen(report)
            rows.append(
                {
                    "fixture": fixture_id,
                    "candidate": model_id,
                    "unit_dictionary_coverage": report["unit_dictionary_coverage"],
                    "wildcard_unit_rate": report["wildcard_unit_rate"],
                    "lyric_chars": report["lyric_chars"],
                    "passed": passed,
                    "note": MODELS[model_id].unit_kind,
                }
            )
    return rows, skip_count


def main(argv: list[str] | None = None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--all-fixtures",
        action="store_true",
        help="Screen identity_crisis, original_satire, es_mix_synthetic",
    )
    parser.add_argument(
        "--fixture",
        action="append",
        dest="fixtures",
        default=None,
        help="Fixture id (repeatable)",
    )
    parser.add_argument(
        "--candidate",
        action="append",
        dest="candidates",
        default=None,
        help="Model registry id (repeatable)",
    )
    args = parser.parse_args(argv)

    fixtures = args.fixtures or list(FIXTURE_LYRICS)
    if not args.all_fixtures and args.fixtures is None:
        fixtures = list(FIXTURE_LYRICS)
    unknown = [name for name in fixtures if name not in FIXTURE_LYRICS]
    if unknown:
        print("ERROR: unknown fixtures " + ", ".join(unknown), file=sys.stderr)
        return 1

    candidates = args.candidates or [name for name in SCREEN_CANDIDATES if name in MODELS]
    rows, skip_count = screen_fixtures(fixtures=fixtures, candidates=candidates)
    table = render_table(rows)
    print(table, end="")
    if skip_count and skip_count == len(rows):
        print("SKIP: no dictionary/audio coverage rows could be computed", file=sys.stderr)
        return 0
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
