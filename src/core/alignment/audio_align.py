"""Audio-clock helpers for comparing a vocals stem with the main mix."""

from __future__ import annotations

from typing import Optional


def _energy_envelope(audio, sample_rate: int, frame_ms: float):
    import numpy as np

    values = np.asarray(audio, dtype=np.float32).reshape(-1)
    frame_size = max(1, int(round(sample_rate * frame_ms / 1000.0)))
    frame_count = len(values) // frame_size
    if frame_count <= 0:
        return np.empty(0, dtype=np.float64), frame_size
    values = values[: frame_count * frame_size]
    envelope = np.mean(np.abs(values.reshape(frame_count, frame_size)), axis=1)
    if len(envelope) >= 5:
        envelope = np.convolve(envelope, np.ones(5) / 5.0, mode="same")
    return envelope.astype(np.float64), frame_size


def _normalized_correlation(left, right) -> float:
    import numpy as np

    if len(left) < 8 or len(right) < 8:
        return 0.0
    left = left - np.mean(left)
    right = right - np.mean(right)
    denominator = float(np.linalg.norm(left) * np.linalg.norm(right))
    if denominator <= 1e-12:
        return 0.0
    return float(np.dot(left, right) / denominator)


def estimate_stem_offset(
    mix,
    vocals,
    sample_rate: int,
    *,
    max_offset_s: float = 15.0,
    frame_ms: float = 20.0,
) -> tuple[Optional[float], float]:
    """Estimate the vocals delay relative to the mix.

    A positive result means that the stem content is delayed in its file
    relative to the mix clock, so mapped stem timings must subtract it.
    Confidence is the peak normalized correlation in the energy envelopes.
    ``(None, 0.0)`` means that the signals are not analyzable.
    """
    if sample_rate <= 0 or max_offset_s < 0 or frame_ms <= 0:
        raise ValueError("sample_rate, max_offset_s and frame_ms must be positive")

    mix_envelope, frame_size = _energy_envelope(mix, sample_rate, frame_ms)
    vocals_envelope, vocals_frame_size = _energy_envelope(
        vocals, sample_rate, frame_ms
    )
    if not len(mix_envelope) or not len(vocals_envelope):
        return None, 0.0
    if frame_size != vocals_frame_size:
        raise ValueError("mix and vocals must use the same sample rate")

    max_lag = int(round(max_offset_s * sample_rate / frame_size))
    best_lag = 0
    best_score = -1.0
    for lag in range(-max_lag, max_lag + 1):
        if lag >= 0:
            left = mix_envelope[: len(mix_envelope) - lag or None]
            right = vocals_envelope[lag:]
        else:
            left = mix_envelope[-lag:]
            right = vocals_envelope[: len(vocals_envelope) + lag or None]
        length = min(len(left), len(right))
        score = _normalized_correlation(left[:length], right[:length])
        if score > best_score:
            best_lag = lag
            best_score = score

    return best_lag * frame_size / sample_rate, max(0.0, best_score)
