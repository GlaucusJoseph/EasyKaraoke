"""Tests for Phase 9: Default alignment engine decision, reversible opt-out, and degradation chain."""

from __future__ import annotations

import unittest
from unittest.mock import patch

import numpy as np

from src.core.alignment.base import AlignmentError, TokenAlignment
from src.core.alignment.factory import (
    DEFAULT_ALIGN_ENGINE,
    resolve_alignment_backend,
)
from src.core.alignment.mms import MMSForcedAlignBackend
from src.core.alignment.wav2vec2 import Wav2Vec2ForcedAlignBackend
from src.core.auto_sync import sync_lyrics_to_audio
from src.models import LyricsModel
from src.utils.config import (
    get_auto_sync_align_engine,
    save_auto_sync_align_engine,
)
from tests.test_phonetic_backend import MockMMSModel


class TestPhase9EngineDecisionAndReversibility(unittest.TestCase):
    """Ring A: Config migration, reversibility, and preference respect."""

    def test_existing_explicit_grapheme_preference_is_respected(self):
        """User's explicit choice for 'grapheme' is never overwritten."""
        mock_config = {"auto_sync_align_engine": "grapheme"}
        resolved = get_auto_sync_align_engine(mock_config)
        self.assertEqual(resolved, "grapheme")

    def test_user_can_switch_back_to_grapheme_at_runtime(self):
        """User can switch between 'mms_fa' and 'grapheme' without editing files."""
        # Save mms_fa
        save_auto_sync_align_engine("mms_fa")
        self.assertEqual(get_auto_sync_align_engine(), "mms_fa")
        backend_mms = resolve_alignment_backend()
        self.assertIsInstance(backend_mms, MMSForcedAlignBackend)

        # Switch back to grapheme
        save_auto_sync_align_engine("grapheme")
        self.assertEqual(get_auto_sync_align_engine(), "grapheme")
        backend_grapheme = resolve_alignment_backend()
        self.assertIsInstance(backend_grapheme, Wav2Vec2ForcedAlignBackend)

    def test_default_engine_decision_is_documented_and_retained(self):
        """Grapheme stays the factory's reserve backend; the product default is 'karaoke'."""
        self.assertEqual(DEFAULT_ALIGN_ENGINE, "grapheme")
        mock_empty_config = {}
        self.assertEqual(get_auto_sync_align_engine(mock_empty_config), "karaoke")


class TestPhase9DegradationAndMetrics(unittest.TestCase):
    """Ring B: Degradation order and metric exposure for all success gates."""

    def _run_sync(self, model: LyricsModel, backend=None, align_engine=None):
        dummy_audio = np.zeros(16000 * 10, dtype=np.float32)
        with (
            patch("src.core.auto_sync.get_media_duration", return_value=10.0),
            patch("src.core.auto_sync.os.path.isfile", return_value=True),
            patch("src.core.auto_sync._load_align_audio", return_value=dummy_audio),
            patch("src.core.auto_sync._run_whisperx_align", return_value={"segments": []}),
            patch("src.core.auto_sync._estimate_speech_intervals", return_value=[]),
        ):
            return sync_lyrics_to_audio(
                model,
                "fake.wav",
                language="auto",
                device="cpu",
                alignment_backend=backend,
                align_engine=align_engine,
                allow_degradation=True,
            )

    def test_degradation_chain_is_ordered_and_typed(self):
        """Failing phonetic engine records typed 'phonetic_unavailable' degradation."""
        class ErrorBackend(MMSForcedAlignBackend):
            def align_global(self, *args, **kwargs):
                raise AlignmentError("Simulated backend crash")

        model = LyricsModel()
        model.add_block("Anchor start", 0.5, 1.5, anchor=True)
        model.add_block("Middle phrase to align")
        model.add_block("Anchor end", 7.0, 9.0, anchor=True)

        report = self._run_sync(
            model,
            backend=ErrorBackend(model=MockMMSModel(28)),
            align_engine="mms_fa",
        )

        self.assertEqual(report.get("degradation_step"), "phonetic_unavailable")
        self.assertIn("invariants_ok", report)
        self.assertTrue(report["invariants_ok"])

    def test_all_success_gates_present_in_report(self):
        """Sync report exposes all metrics required by the success gate evaluation."""
        model = LyricsModel()
        model.add_block("First anchor phrase", 1.0, 3.0, anchor=True)
        model.add_block("Middle anchor phrase", 4.0, 6.0, anchor=True)

        backend = MMSForcedAlignBackend(model=MockMMSModel(28))
        report = self._run_sync(
            model,
            backend=backend,
            align_engine="mms_fa",
        )

        # Gate 1 & 7: Temporal order & invariants
        self.assertIn("invariants_ok", report)
        self.assertIn("invariant_violations", report)

        # Gate 2: Units kind & model id
        self.assertIn("align_units_kind", report)
        self.assertIn("align_model_id", report)
        self.assertEqual(report["align_units_kind"], "romanized")

        # Gate 3: Confidence metrics
        self.assertIn("mean_word_confidence", report)
        self.assertIn("low_conf_word_count", report)

        # Gate 4: Language resolution source
        self.assertIn("align_language", report)
        self.assertIn("align_language_source", report)

        # Gate 5: Stem role
        self.assertIn("stem_role_used", report)

        # Gate 6: Vocal activity prior
        self.assertIn("vocal_activity_coverage_s", report)
        self.assertIn("unmatched_activity_intervals", report)


if __name__ == "__main__":
    unittest.main()
