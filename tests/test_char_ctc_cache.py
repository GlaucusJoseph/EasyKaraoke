"""Emission cache must never serve one song's emissions for another song."""

import gc

import numpy as np
import torch

from src.core.alignment.char_ctc import EMISSION_CACHE_SIZE, CharCTCAligner


class _StubModel(torch.nn.Module):
    def __init__(self):
        super().__init__()
        self.weight = torch.nn.Parameter(torch.zeros(1))


def _aligner():
    aligner = CharCTCAligner()
    aligner._model = _StubModel()
    aligner.device = "cpu"
    aligner._vocab = {"a": 1}
    aligner._blank_id = 0
    # Logits encode sample[1] / sample[0] (survives normalisation), so stale
    # emissions from another audio are visible.
    aligner._forward = lambda tensor: torch.stack(
        [torch.zeros(50), torch.full((50,), 0.1 * float(tensor[0, 1] / tensor[0, 0]))], dim=-1
    )
    return aligner


def test_new_audio_is_never_served_stale_emissions():
    aligner = _aligner()
    seen = set()
    for value in range(EMISSION_CACHE_SIZE * 3):
        audio = np.zeros(16000, dtype=np.float32)
        audio[0], audio[1] = 1.0, float(value)
        emissions, _times = aligner.emissions(audio)
        first = round(float(emissions[0, 1].exp()), 6)
        assert first not in seen
        seen.add(first)
        del audio, emissions
        gc.collect()
    assert len(aligner._cache) <= EMISSION_CACHE_SIZE


def test_same_audio_reuses_cached_emissions():
    aligner = _aligner()
    audio = np.random.default_rng(0).standard_normal(16000).astype(np.float32)
    first, _ = aligner.emissions(audio)
    again, _ = aligner.emissions(audio)
    assert first is again
