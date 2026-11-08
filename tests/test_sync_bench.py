"""Benchmark harness: UltraStar parsing, references and word metrics (Ring A)."""

import json

import pytest

from build_tools.sync_bench.metrics import summarize, word_pairs
from build_tools.sync_bench.reference import (
    ensure_vocals,
    load_reference,
    reference_from_project,
)
from build_tools.sync_bench.run import aggregate
from build_tools.sync_bench.ultrastar import parse_ultrastar, syllables_to_words

_US = """#TITLE:Test
#ARTIST:Nobody
#BPM:150
#GAP:1000
: 0 4 5 Ka
: 4 4 5 mi
: 8 2 5  no
- 12
: 16 4 5 Yeah
* 20 4 5 ~
E
"""


def test_ultrastar_timing_and_words():
    parsed = parse_ultrastar(_US)
    beat = 60.0 / (150 * 4)
    assert len(parsed["phrases"]) == 2
    first = syllables_to_words(parsed["phrases"][0])
    assert [w["text"] for w in first] == ["Kami", "no"]
    assert abs(first[0]["start"] - 1.0) < 1e-9
    assert abs(first[0]["end"] - (1.0 + 8 * beat)) < 1e-9
    second = syllables_to_words(parsed["phrases"][1])
    assert [w["text"] for w in second] == ["Yeah"]
    assert abs(second[0]["end"] - (1.0 + 24 * beat)) < 1e-9  # "~" extends


def test_metrics_counts_missing_as_error_and_dubious_recall():
    reference = {
        "blocks": [
            {
                "words": [
                    {"word": "a", "start": 1.0, "end": 1.5},
                    {"word": "b", "start": 2.0, "end": 2.5},
                    None,
                ]
            }
        ]
    }
    predicted = [
        {
            "words": [
                {"start": 1.05, "end": 1.5, "dubious": False},
                {"start": 2.6, "end": 3.0, "dubious": True},
                {"start": 9.0, "end": 9.5},
            ]
        }
    ]
    summary = summarize(word_pairs(reference, predicted))
    assert summary["words"] == 2
    assert summary["onset_within_100ms"] == 0.5
    assert summary["dubious_recall"] == 1.0
    assert summary["dubious_precision"] == 1.0
    assert summarize(word_pairs(reference, []))["missing"] == 2


def _write_project(folder, **extra):
    data = {
        "blocks": [
            {
                "text": "ka mi",
                "start_time": 1.0,
                "end_time": 2.0,
                "timing_source": "manual",
                "word_timings": [
                    {"start_time": 1.0, "end_time": 1.4},
                    {"start_time": 1.5, "end_time": 2.0},
                ],
            },
            {
                "text": "no",
                "start_time": 3.0,
                "end_time": 3.5,
                "timing_source": "auto",
                "word_timings": [{"start_time": 3.0, "end_time": 3.5, "score": 1.0}],
            },
        ],
        **extra,
    }
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "project.json").write_text(json.dumps(data), encoding="utf-8")
    return folder


def test_project_mix_defaults_to_project_media_and_vocals_are_optional(tmp_path):
    project = _write_project(tmp_path / "song", stems={"mix": "media/song.mp4"})
    reference = reference_from_project(project)
    assert reference["audio"] is None
    assert reference["mix"] == str(project / "media" / "song.mp4")
    assert [w["word"] for w in reference["blocks"][0]["words"]] == ["ka", "mi"]
    # Manual line → verified; untouched engine output (has a score) → not.
    assert all(w["verified"] for w in reference["blocks"][0]["words"])
    assert reference["blocks"][1]["words"][0]["verified"] is False


def test_manifest_mix_overrides_project_mix(tmp_path):
    _write_project(tmp_path / "song", media_file="song.mp4", vocals_file="v.wav")
    entry = {"kind": "project", "project": "song", "mix": "other.wav"}
    reference = load_reference(entry, tmp_path)
    assert reference["mix"] == str(tmp_path / "other.wav")
    assert reference["audio"] == str(tmp_path / "song" / "v.wav")


def test_ensure_vocals_separates_mix_only_when_needed(tmp_path):
    calls = []

    def fake_separate(mix, cache_dir):
        calls.append((mix, cache_dir))
        return "sep/vocals.wav"

    reference = {"song_id": "s", "audio": None, "mix": "song.mp4", "blocks": []}
    ensure_vocals(reference, tmp_path, separate=fake_separate)
    assert reference["audio"] == "sep/vocals.wav"
    assert reference["vocals_separated"] is True
    assert calls == [("song.mp4", tmp_path)]

    ensure_vocals(reference, tmp_path, separate=fake_separate)  # already has vocals
    assert len(calls) == 1

    with pytest.raises(ValueError):
        ensure_vocals({"song_id": "x", "audio": None, "blocks": []}, tmp_path)


def test_aggregate_pools_words_per_language():
    def result(song, language, ok):
        start = 1.0 if ok else 3.0
        return {
            "engine": "hybrid",
            "song": song,
            "language": language,
            "pairs": [
                {"ref_start": 1.0, "ref_end": 1.5, "pred_start": start,
                 "pred_end": start + 0.5, "dubious": False}
            ],
        }

    unverified = result("c", "ja", False)
    unverified["pairs"][0]["verified"] = False
    stats = aggregate([result("a", "ja", True), result("b", "es", False), unverified])
    assert stats[("hybrid", "ALL")]["words"] == 3
    assert stats[("hybrid", "ALL/verified")]["words"] == 2
    assert stats[("hybrid", "ja/verified")]["onset_within_100ms"] == 1.0
    stats = aggregate([result("a", "ja", True), result("b", "es", False)])
    assert stats[("hybrid", "ALL")]["words"] == 2
    assert stats[("hybrid", "ALL")]["onset_within_100ms"] == 0.5
    assert stats[("hybrid", "ja")]["onset_within_100ms"] == 1.0
    assert stats[("hybrid", "es")]["onset_within_100ms"] == 0.0


def test_summary_only_rescoring_matches_saved_predictions(tmp_path, monkeypatch):
    from build_tools.sync_bench import run

    project = _write_project(tmp_path / "song", media_file="song.mp4")
    entry = {"id": "song", "kind": "project", "project": str(project)}
    reference = load_reference(entry, tmp_path)
    predicted = [
        {"words": [{"start": 1.02, "end": 1.4}, {"start": 1.9, "end": 2.0}]},
        {"words": [{"start": 3.0, "end": 3.5, "dubious": True}]},
    ]
    pairs = word_pairs(reference, predicted)
    saved_dir = tmp_path / "results" / "hybrid"
    saved_dir.mkdir(parents=True)
    (saved_dir / "song.json").write_text(
        json.dumps({"engine": "hybrid", "song": "song", "pairs": pairs}), encoding="utf-8"
    )
    monkeypatch.setattr(run, "RESULTS_DIR", tmp_path / "results")

    rescored = run.load_saved("hybrid", entry)
    assert rescored["summary"] == summarize(pairs)
    assert [p["verified"] for p in rescored["pairs"]] == [True, True, False]
    assert run.load_saved("grapheme", entry) is None


def _jamendo_row(name, language="es"):
    return {
        "name": name,
        "language": language,
        "file_name": f"mp3/{name}.mp3",
        "words": [
            {"start": 1.0, "end": 1.2, "text": "que", "line_end": False},
            {"start": 1.2, "end": 1.6, "text": "bueno", "line_end": True},
            {"start": 2.0, "end": 2.0, "text": "", "line_end": False},  # dropped
            {"start": 2.1, "end": 2.5, "text": "baila", "line_end": True},
        ],
    }


def test_jamendo_words_grouped_into_lines_and_referenced_by_manifest(tmp_path):
    from build_tools.sync_bench.jamendo import manifest_entries

    subset = tmp_path / "subsets" / "es"
    (subset / "mp3").mkdir(parents=True)
    rows = [_jamendo_row("A"), _jamendo_row("B")]
    (subset / "metadata.jsonl").write_text(
        "\n".join(json.dumps(r) for r in rows), encoding="utf-8"
    )
    (subset / "mp3" / "A.mp3").write_bytes(b"ID3")  # B has no audio → skipped

    entries = manifest_entries(tmp_path)
    assert [e["id"] for e in entries] == ["jl_es_A"]
    reference = load_reference(entries[0], tmp_path)
    assert [b["text"] for b in reference["blocks"]] == ["que bueno", "baila"]
    assert reference["audio"] is None
    assert reference["mix"] == str(subset / "mp3" / "A.mp3")
    assert all(w["verified"] for b in reference["blocks"] for w in b["words"])
    assert manifest_entries(tmp_path, languages={"de"}) == []


def test_select_songs_filters_language_and_caps_per_language():
    from build_tools.sync_bench.run import select_songs

    songs = [{"id": f"{lang}{i}", "language": lang} for lang in ("es", "de") for i in range(3)]
    assert [s["id"] for s in select_songs(songs, per_language=2)] == ["es0", "es1", "de0", "de1"]
    assert [s["id"] for s in select_songs(songs, languages=["de"])] == ["de0", "de1", "de2"]
    assert [s["id"] for s in select_songs(songs, ids=["es2"])] == ["es2"]
