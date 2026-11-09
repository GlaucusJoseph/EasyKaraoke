"""Shared waveform loading for timeline and video preview.

Uses librosa in a QThread so UI stays responsive. Both callers receive the
same ``(samples, sample_rate)`` payload and adapt locally (list vs plot axis).
"""

from __future__ import annotations

from typing import Any, Optional, Tuple

from PyQt6.QtCore import QThread, pyqtSignal

try:
    import librosa
    import numpy as np

    LIBROSA_AVAILABLE = True
except ImportError:
    LIBROSA_AVAILABLE = False
    librosa = None  # type: ignore
    np = None  # type: ignore

DEFAULT_WAVEFORM_SR = 22050


def load_waveform_samples(
    file_path: str,
    sample_rate: int = DEFAULT_WAVEFORM_SR,
) -> Tuple[Any, float]:
    """Load mono audio samples via librosa.

    Returns:
        ``(samples, sample_rate)`` where samples is a numpy ndarray.

    Raises:
        RuntimeError: if librosa is not installed.
        Exception: whatever ``librosa.load`` raises on failure.
    """
    if not LIBROSA_AVAILABLE or librosa is None:
        raise RuntimeError("librosa is not available")
    y, sr = librosa.load(file_path, sr=sample_rate, mono=True)
    return y, float(sr)


class WaveformLoaderThread(QThread):
    """Load waveform data without blocking the UI.

    Signals:
        waveform_loaded(object, float): samples (ndarray), sample_rate
        loading_failed(str): error message
    """

    waveform_loaded = pyqtSignal(object, float)
    loading_failed = pyqtSignal(str)

    def __init__(
        self,
        file_path: str,
        sample_rate: int = DEFAULT_WAVEFORM_SR,
        parent: Optional[Any] = None,
    ):
        super().__init__(parent)
        self.file_path = file_path
        self.sample_rate = sample_rate

    def run(self) -> None:
        if not LIBROSA_AVAILABLE:
            self.loading_failed.emit("librosa is not available")
            return
        try:
            samples, sr = load_waveform_samples(self.file_path, self.sample_rate)
            self.waveform_loaded.emit(samples, sr)
        except Exception as e:  # noqa: BLE001 - worker boundary: report through the failure signal
            self.loading_failed.emit(str(e))
