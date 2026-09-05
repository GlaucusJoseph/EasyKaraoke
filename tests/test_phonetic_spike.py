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


class TestMMSBackend(unittest.TestCase):
    def test_mms_tokens_preparation_filters_spaces_and_blanks(self):
        from build_tools.phonetic_spike.backend import prepare_mms_tokens

        model = LyricsModel()
        model.add_block("kochira-sama ni wa")
        raw_tokens = GraphemeUnitizer().unitize(model.get_blocks(), stars_between=1)
        mms_tokens, target_ids = prepare_mms_tokens(raw_tokens)

        # No lyric token should be space or hyphen
        lyric_units = [t.unit for t in mms_tokens if t.kind == "lyric"]
        self.assertNotIn(" ", lyric_units)
        self.assertNotIn("-", lyric_units)
        # Target IDs should never include 0 (blank_id)
        self.assertNotIn(0, target_ids)
        # Should start and end with star token (28)
        self.assertEqual(target_ids[0], 28)
        self.assertEqual(target_ids[-1], 28)

    def test_mms_backend_mock_alignment_is_monotonic(self):
        import numpy as np
        import torch

        from build_tools.phonetic_spike.backend import MMSForcedAlignBackend

        class MockMMSModel(torch.nn.Module):
            def __init__(self, vocab_size: int = 28):
                super().__init__()
                self.vocab_size = vocab_size

            def forward(self, waveform, lengths=None):
                batch_size = waveform.shape[0]
                time_steps = max(10, waveform.shape[-1] // 320)
                # Deterministic emissions
                emissions = torch.full((batch_size, time_steps, self.vocab_size), -10.0)
                emissions[:, :, 0] = -0.5  # blank high by default
                return emissions, None

        mock_model = MockMMSModel(28)
        backend = MMSForcedAlignBackend(model=mock_model)

        model = LyricsModel()
        model.add_block("hola")
        tokens = GraphemeUnitizer().unitize(model.get_blocks(), stars_between=1)

        # 1 second of audio
        dummy_audio = np.zeros(16000, dtype=np.float32)
        alignment = backend.align_global(dummy_audio, tokens, language="es", device="cpu")

        self.assertGreater(len(alignment.tokens), 0)
        starts = [t.start for t in alignment.tokens]
        ends = [t.end for t in alignment.tokens]
        # Verify monotonic non-decreasing
        for i in range(len(starts) - 1):
            self.assertLessEqual(starts[i], starts[i + 1])
            self.assertLessEqual(starts[i], ends[i])


if __name__ == "__main__":
    unittest.main()

