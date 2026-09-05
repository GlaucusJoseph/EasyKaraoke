"""Tests for phonetic backend, romanization, and degradation (Fase 4)."""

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
from src.core.alignment.mms import MMSForcedAlignBackend
from src.core.alignment.romanize import (
    MMS_DICT,
    RomanizedUnitizer,
    fold_macron_vowels,
    prepare_mms_tokens,
)
from src.core.auto_sync import sync_lyrics_to_audio
from src.models import LyricsModel


class MockMMSModel(torch.nn.Module):
    def __init__(self, vocab_size: int = 28):
        super().__init__()
        self.vocab_size = vocab_size

    def forward(self, waveform, lengths=None):
        batch_size = waveform.shape[0]
        time_steps = max(20, waveform.shape[-1] // 320)
        emissions = torch.full((batch_size, time_steps, self.vocab_size), -10.0)
        emissions[:, :, 0] = -0.1  # blank
        # Give some character labels mild emissions
        for c_idx in range(1, min(10, self.vocab_size)):
            emissions[:, :, c_idx] = -1.5
        return emissions, None


class TestPhoneticUnitizer(unittest.TestCase):
    def test_romaji_units_are_not_wildcards(self):
        """myōjō folds macrons to standard ASCII in-dictionary letters."""
        folded = fold_macron_vowels("myōjō")
        self.assertEqual(folded, "myojo")
        for char in folded:
            self.assertIn(char, MMS_DICT)

    def test_word_boundary_without_pipe_token(self):
        """MMS_FA does not use space or pipe token; tokens are partitioned by word_index."""
        model = LyricsModel()
        model.add_block("Doya no kao")
        blocks = model.get_blocks()

        unitizer = RomanizedUnitizer()
        tokens = unitizer.unitize(blocks, stars_between=1)

        # Confirm tokens have no space or hyphen units in lyric tokens
        lyric_tokens = [t for t in tokens if t.kind == "lyric"]
        for t in lyric_tokens:
            self.assertNotEqual(t.unit, " ")
            self.assertNotEqual(t.unit, "-")
            self.assertIsNotNone(t.word_index)

        # Confirm word indices 0 ('Doya'), 1 ('no'), 2 ('kao')
        indices = [t.word_index for t in lyric_tokens]
        self.assertIn(0, indices)
        self.assertIn(1, indices)
        self.assertIn(2, indices)

        # Targets should start and end with star, and never contain blank (0)
        _, targets = prepare_mms_tokens(tokens)
        self.assertEqual(targets[0], 28)
        self.assertEqual(targets[-1], 28)
        self.assertNotIn(0, targets)


class TestPhoneticBackendContract(unittest.TestCase):
    def test_phonetic_backend_honors_alignment_contract(self):
        """Simulated emissions return a strictly monotonic TokenAlignment with scores in [0, 1]."""
        backend = MMSForcedAlignBackend(model=MockMMSModel(28))
        model = LyricsModel()
        model.add_block("karaoke")
        tokens = RomanizedUnitizer().unitize(model.get_blocks(), stars_between=1)

        dummy_audio = np.zeros(16000, dtype=np.float32)
        alignment = backend.align_global(dummy_audio, tokens, language="ja", device="cpu")

        self.assertIsInstance(alignment, TokenAlignment)
        self.assertGreater(len(alignment.tokens), 0)

        for i, item in enumerate(alignment.tokens):
            self.assertGreaterEqual(item.score, 0.0)
            self.assertLessEqual(item.score, 1.0)
            self.assertLessEqual(item.start, item.end)
            if i > 0:
                self.assertLessEqual(alignment.tokens[i - 1].start, item.start)

    def test_display_text_never_modified_by_phonetic_path(self):
        """block.text and get_words() are untouched before and after alignment."""
        backend = MMSForcedAlignBackend(model=MockMMSModel(28))
        model = LyricsModel()
        original_text = "Tōkyō no myōjō"
        model.add_block(original_text)
        block = model.get_blocks()[0]
        original_words = list(block.get_words())

        tokens = RomanizedUnitizer().unitize([block], stars_between=1)
        dummy_audio = np.zeros(16000, dtype=np.float32)
        backend.align_global(dummy_audio, tokens, language="ja", device="cpu")

        self.assertEqual(block.text, original_text)
        self.assertEqual(block.get_words(), original_words)


class TestPhoneticDegradationAndSafety(unittest.TestCase):
    def _sync(self, model: LyricsModel, backend=None, align_engine=None):
        dummy_audio = np.zeros(16000 * 10, dtype=np.float32)
        with (
            patch("src.core.auto_sync.get_media_duration", return_value=10.0),
            patch("src.core.auto_sync.os.path.isfile", return_value=True),
            patch(
                "src.core.auto_sync._load_align_audio",
                return_value=dummy_audio,
            ),
            patch(
                "src.core.auto_sync._run_whisperx_align",
                return_value={"segments": []},
            ),
            patch(
                "src.core.auto_sync._estimate_speech_intervals",
                return_value=[],
            ),
        ):
            return sync_lyrics_to_audio(
                model,
                "fake.wav",
                language="es",
                device="cpu",
                alignment_backend=backend,
                align_engine=align_engine,
                allow_degradation=True,
            )

    def test_phonetic_failure_degrades_with_typed_reason(self):
        """If phonetic backend raises an error, sync degrades gracefully to fallback."""

        class FailingBackend(MMSForcedAlignBackend):
            def align_global(self, *args, **kwargs):
                raise AlignmentError("Simulated OOM or dependency failure")

        model = LyricsModel()
        model.add_block("primera frase", 0.5, 2.0, anchor=True)
        model.add_block("segunda frase interior")
        model.add_block("tercera frase final", 6.0, 8.0, anchor=True)

        report = self._sync(
            model,
            backend=FailingBackend(model=MockMMSModel(28)),
        )

        # Degradation step should record the failure without crashing
        self.assertEqual(report.get("degradation_step"), "phonetic_unavailable")

    def test_report_exposes_units_kind_and_model_id(self):
        """The sync report includes align_units_kind, align_model_id, wildcard_unit_rate."""
        model = LyricsModel()
        model.add_block("frase de prueba", 1.0, 3.0, anchor=True)
        model.add_block("segunda de prueba", 4.0, 6.0, anchor=True)

        report = self._sync(
            model,
            align_engine="grapheme",
        )

        self.assertEqual(report.get("align_units_kind"), "grapheme")
        self.assertEqual(report.get("align_model_id"), "whisperx_wav2vec2")
        self.assertIsNotNone(report.get("wildcard_unit_rate"))


if __name__ == "__main__":
    unittest.main()
