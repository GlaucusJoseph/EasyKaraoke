"""Benchmark harness: UltraStar parsing and word metrics (Ring A)."""

from build_tools.sync_bench.metrics import summarize, word_pairs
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
