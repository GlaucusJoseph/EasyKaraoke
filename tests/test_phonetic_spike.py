"""Phonetic spike: coverage screen, metric reuse, and product isolation."""

from __future__ import annotations

import subprocess
import sys
import unittest
from pathlib import Path

from build_tools.auto_sync_spike import metrics as product_metrics
from build_tools.phonetic_spike import eval_metrics as spike_metrics
from build_tools.phonetic_spike.coverage import (
    passes_coverage_screen,
    unit_coverage_report,
)
from build_tools.phonetic_spike.dictionaries import try_load_dictionary
from build_tools.phonetic_spike.romanize import romanize_tokens_for_mms
from src.core.alignment.units import GraphemeUnitizer
from src.models import LyricsModel

REPO_ROOT = Path(__file__).resolve().parents[1]
SPIKE_DIR = REPO_ROOT / "build_tools" / "phonetic_spike"


def _tokens_for(text: str):
    model = LyricsModel()
    model.add_block(text)
    return GraphemeUnitizer().unitize(model.get_blocks())


class TestCoverageScreen(unittest.TestCase):
    def test_coverage_screen_rejects_low_dictionary_match(self):
        tokens = _tokens_for("hola")
        report = unit_coverage_report(tokens, {"x": 1, "[pad]": 0}, blank_id=0)
        self.assertLess(report["unit_dictionary_coverage"], 0.95)
        self.assertFalse(passes_coverage_screen(report))

    def test_coverage_screen_accepts_full_match(self):
        tokens = _tokens_for("hola")
        dictionary = {letter: index + 1 for index, letter in enumerate("hola")}
        dictionary["[pad]"] = 0
        report = unit_coverage_report(tokens, dictionary, blank_id=0)
        self.assertEqual(report["unit_dictionary_coverage"], 1.0)
        self.assertEqual(report["wildcard_unit_rate"], 0.0)
        self.assertTrue(passes_coverage_screen(report))

    def test_mms_romanize_folds_macrons_without_rewriting_display(self):
        model = LyricsModel()
        model.add_block("myōjō")
        blocks = model.get_blocks()
        tokens = romanize_tokens_for_mms(GraphemeUnitizer().unitize(blocks))
        units = [
            token.unit
            for token in tokens
            if token.kind == "lyric" and token.unit != " "
        ]
        self.assertEqual("".join(units), "myojo")
        self.assertEqual(blocks[0].text, "myōjō")


class TestSpikeIsolation(unittest.TestCase):
    def test_spike_metrics_reuse_product_metric_functions(self):
        self.assertIs(spike_metrics.summarize_run, product_metrics.summarize_run)
        self.assertIs(spike_metrics.mae_ms, product_metrics.mae_ms)
        self.assertIs(spike_metrics.linear_percentile, product_metrics.linear_percentile)

    def test_spike_is_not_imported_by_product_code(self):
        offenders = []
        for path in (REPO_ROOT / "src").rglob("*.py"):
            text = path.read_text(encoding="utf-8")
            if "phonetic_spike" in text:
                offenders.append(str(path.relative_to(REPO_ROOT)))
        self.assertEqual(offenders, [])

    def test_spike_runner_skips_cleanly_without_deps(self):
        missing_audio = REPO_ROOT / "does_not_exist_audio.wav"
        result = subprocess.run(
            [
                sys.executable,
                str(SPIKE_DIR / "run_phonetic_spike.py"),
                "--candidate",
                "mms_fa",
                "--audio",
                str(missing_audio),
            ],
            cwd=str(REPO_ROOT),
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("SKIP", result.stderr)

        unknown = try_load_dictionary("not_a_real_model")
        self.assertIsNone(unknown[0])
        self.assertIn("SKIP", unknown[2] or "")


if __name__ == "__main__":
    unittest.main()
