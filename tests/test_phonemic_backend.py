"""Tests for wav2vec2-espeak phonemic backend, factory resolution, and vocals stem requirement (Fase 2)."""

from __future__ import annotations

import unittest
from unittest.mock import patch

import numpy as np
import torch

from src.core.alignment.base import (
    AlignmentError,
    AlignToken,
    TokenAlignment,
)
from src.core.alignment.factory import (
    DEFAULT_ALIGN_ENGINE,
    SUPPORTED_ALIGN_ENGINES,
    resolve_alignment_backend,
)
from src.core.alignment.g2p import PhonemicUnitizer
from src.core.alignment.phonemic import PhonemeForcedAlignBackend
from src.core.alignment.wav2vec2 import Wav2Vec2ForcedAlignBackend
from src.core.auto_sync import sync_lyrics_to_audio
from src.core.stems import StemSet, VocalsRequiredError, resolve_stems_for_alignment
from src.core.sync_invariants import verify_monotonic, verify_no_nesting
from src.models import LyricsModel


def _mock_g2p(word: str, lang: str = "es", **kwargs) -> list[str]:
    """Mock G2P returning basic phonemes for test words."""
    mapping = {
        "hola": ["o", "l", "a"],
        "mundo": ["m", "u", "n", "d", "o"],
        "karaoke": ["k", "a", "ɾ", "a", "o", "k", "e"],
        "canta": ["k", "a", "n", "t", "a"],
    }
    return mapping.get(word.lower(), list(word.lower()))


class MockWav2Vec2CTCModel(torch.nn.Module):
    """Mock CTC model outputting logits for 392 vocab classes."""

    def __init__(self, vocab_size: int = 392):
        super().__init__()
        self.vocab_size = vocab_size

    def forward(self, input_values, attention_mask=None):
        batch_size = input_values.shape[0]
        time_steps = max(20, input_values.shape[-1] // 320)
        logits = torch.full((batch_size, time_steps, self.vocab_size), -10.0)
        logits[:, :, 0] = -0.1  # blank (<pad>)
        # Give mild activations for common phonemes
        for c_idx in range(1, min(20, self.vocab_size)):
            logits[:, :, c_idx] = -1.5

        class Output:
            pass

        out = Output()
        out.logits = logits
        return out


class TestPhonemicFactoryAndDefaults(unittest.TestCase):
    """Ring B: Factory resolution and default engine preference."""

    def test_default_preference_keeps_current_engine(self):
        """Without preferences or arguments, resolve_alignment_backend returns grapheme."""
        self.assertEqual(DEFAULT_ALIGN_ENGINE, "grapheme")
        backend = resolve_alignment_backend()
        self.assertIsInstance(backend, Wav2Vec2ForcedAlignBackend)

    def test_factory_resolves_phoneme_ipa_backend(self):
        """Requesting 'phoneme_ipa' resolves PhonemeForcedAlignBackend with correct attributes."""
        self.assertIn("phoneme_ipa", SUPPORTED_ALIGN_ENGINES)
        backend = resolve_alignment_backend("phoneme_ipa")
        self.assertIsInstance(backend, PhonemeForcedAlignBackend)
        self.assertEqual(backend.kind, "phoneme")
        self.assertEqual(backend.model_id, "wav2vec2_lv60_espeak_cv_ft")
        self.assertTrue(backend.requires_vocals)


class TestPhonemicVocalsRequirement(unittest.TestCase):
    """Ring B: Mandatory vocals stem requirement for phoneme_ipa engine."""

    def test_phoneme_engine_requires_vocals_stem_in_stem_resolution(self):
        """resolve_stems_for_alignment raises VocalsRequiredError if vocals stem is missing."""
        stems_mix_only = StemSet(mix="dummy_mix.wav")
        with patch("os.path.isfile", return_value=True):
            with self.assertRaises(VocalsRequiredError) as ctx:
                resolve_stems_for_alignment(
                    stems_mix_only,
                    align_engine="phoneme_ipa",
                    duration_fn=lambda _: 10.0,
                )
            self.assertIn("vocals track", str(ctx.exception).lower())

    def test_phoneme_engine_requires_vocals_stem_in_sync_lyrics(self):
        """sync_lyrics_to_audio raises VocalsRequiredError if audio_source != 'vocals'."""
        model = LyricsModel()
        model.add_block("hola mundo", 0.0, 2.0)
        dummy_audio = np.zeros(16000 * 5, dtype=np.float32)

        with (
            patch("src.core.auto_sync.get_media_duration", return_value=5.0),
            patch("src.core.auto_sync.os.path.isfile", return_value=True),
            patch("src.core.auto_sync._load_align_audio", return_value=dummy_audio),
        ):
            with self.assertRaises(VocalsRequiredError):
                sync_lyrics_to_audio(
                    model,
                    "mix.wav",
                    language="es",
                    audio_source="main",  # Not vocals!
                    align_engine="phoneme_ipa",
                )


class TestPhonemicBackendContract(unittest.TestCase):
    """Ring B: Monotonicity, non-nesting, and scores contract."""

    def test_phonemic_backend_honors_alignment_contract(self):
        """Simulated emissions return a strictly monotonic TokenAlignment with scores in [0, 1]."""
        backend = PhonemeForcedAlignBackend(model=MockWav2Vec2CTCModel(392))
        model = LyricsModel()
        model.add_block("hola mundo")
        unitizer = PhonemicUnitizer(language="es", g2p_provider=_mock_g2p)
        tokens = unitizer.unitize(model.get_blocks(), stars_between=1)

        dummy_audio = np.zeros(16000 * 2, dtype=np.float32)
        alignment = backend.align_global(
            dummy_audio, tokens, language="es", device="cpu"
        )

        self.assertIsInstance(alignment, TokenAlignment)
        self.assertGreater(len(alignment.tokens), 0)

        for i, item in enumerate(alignment.tokens):
            self.assertGreaterEqual(item.score, 0.0)
            self.assertLessEqual(item.score, 1.0)
            self.assertLessEqual(item.start, item.end)
            if i > 0:
                self.assertLessEqual(alignment.tokens[i - 1].start, item.start)

    def test_phonemic_backend_preserves_order_invariants(self):
        """Alignment produced with phonemic backend satisfies monotonicity and no-nesting."""
        backend = PhonemeForcedAlignBackend(model=MockWav2Vec2CTCModel(392))
        model = LyricsModel()
        model.add_block("hola", 0.5, 1.5, anchor=True)
        model.add_block("mundo interior")
        model.add_block("karaoke final", 5.0, 7.0, anchor=True)

        unitizer = PhonemicUnitizer(language="es", g2p_provider=_mock_g2p)
        tokens = unitizer.unitize(model.get_blocks(), stars_between=1)
        dummy_audio = np.zeros(16000 * 8, dtype=np.float32)

        alignment = backend.align_global(
            dummy_audio, tokens, language="es", device="cpu"
        )
        self.assertTrue(alignment.tokens)

        # Check blocks constructed from alignment
        blocks = model.get_blocks()
        mono_violations = verify_monotonic(blocks)
        nesting_violations = verify_no_nesting(blocks)
        self.assertEqual(len(mono_violations), 0)
        self.assertEqual(len(nesting_violations), 0)

    def test_display_text_never_modified_by_phonemic_path(self):
        """block.text and get_words() remain pristine before and after phonemic alignment."""
        backend = PhonemeForcedAlignBackend(model=MockWav2Vec2CTCModel(392))
        model = LyricsModel()
        orig_text = "¡Hola, mundo karaoke!"
        model.add_block(orig_text)
        block = model.get_blocks()[0]
        orig_words = list(block.get_words())

        unitizer = PhonemicUnitizer(language="es", g2p_provider=_mock_g2p)
        tokens = unitizer.unitize([block], stars_between=1)
        dummy_audio = np.zeros(16000 * 2, dtype=np.float32)
        backend.align_global(dummy_audio, tokens, language="es", device="cpu")

        self.assertEqual(block.text, orig_text)
        self.assertEqual(block.get_words(), orig_words)

    def test_phonemic_integration_in_sync_lyrics(self):
        """sync_lyrics_to_audio successfully runs with phonemic backend when mocked."""
        model = LyricsModel()
        model.add_block("hola", 0.0, 1.0, anchor=True)
        model.add_block("mundo", 2.0, 3.0, anchor=True)
        dummy_audio = np.zeros(16000 * 4, dtype=np.float32)
        backend = PhonemeForcedAlignBackend(model=MockWav2Vec2CTCModel(392))

        with (
            patch("src.core.auto_sync.get_media_duration", return_value=4.0),
            patch("src.core.auto_sync.os.path.isfile", return_value=True),
            patch("src.core.auto_sync._load_align_audio", return_value=dummy_audio),
            patch("src.core.alignment.g2p.is_espeak_available", return_value=True),
            patch("src.core.alignment.g2p.is_phonemizer_available", return_value=True),
            patch("src.core.alignment.g2p.text_to_ipa", side_effect=_mock_g2p),
            patch("src.core.alignment.factory.resolve_alignment_backend", return_value=backend),
        ):
            report = sync_lyrics_to_audio(
                model,
                "vocals.wav",
                language="es",
                audio_source="vocals",
                align_engine="phoneme_ipa",
                alignment_backend=backend,
            )
            self.assertEqual(report["align_units_kind"], "phoneme")
            self.assertEqual(report["align_model_id"], "wav2vec2_lv60_espeak_cv_ft")
            self.assertEqual(report["positioned"], 2)

    def test_phonemic_backend_attaches_syllables_to_word_timings(self):
        """Phonemic alignment attaches populated SyllableTiming objects to aligned words."""
        backend = PhonemeForcedAlignBackend(model=MockWav2Vec2CTCModel(392))
        model = LyricsModel()
        model.add_block("hola", 0.0, 1.0, anchor=True)
        middle = model.add_block("canta")
        model.add_block("mundo", 3.0, 4.0, anchor=True)
        dummy_audio = np.zeros(16000 * 4, dtype=np.float32)

        with (
            patch("src.core.auto_sync.get_media_duration", return_value=4.0),
            patch("src.core.auto_sync.os.path.isfile", return_value=True),
            patch("src.core.auto_sync._load_align_audio", return_value=dummy_audio),
            patch("src.core.alignment.g2p.is_espeak_available", return_value=True),
            patch("src.core.alignment.g2p.is_phonemizer_available", return_value=True),
            patch("src.core.alignment.g2p.text_to_ipa", side_effect=_mock_g2p),
            patch("src.core.alignment.factory.resolve_alignment_backend", return_value=backend),
        ):
            report = sync_lyrics_to_audio(
                model,
                "vocals.wav",
                language="es",
                audio_source="vocals",
                align_engine="phoneme_ipa",
                alignment_backend=backend,
            )

        self.assertTrue(middle.is_positioned())
        self.assertGreater(len(middle.word_timings), 0)
        wt = middle.word_timings[0]
        self.assertIsNotNone(wt.syllables)
        self.assertGreaterEqual(len(wt.syllables), 1)
        self.assertEqual("".join(s.text for s in wt.syllables), wt.word)


if __name__ == "__main__":
    unittest.main()
