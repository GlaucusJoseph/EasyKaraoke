"""Deprecated shim — prefer ``src.workers.waveform_loader``."""

from src.workers.waveform_loader import (  # noqa: F401
    DEFAULT_WAVEFORM_SR,
    LIBROSA_AVAILABLE,
    WaveformLoaderThread,
    load_waveform_samples,
)
