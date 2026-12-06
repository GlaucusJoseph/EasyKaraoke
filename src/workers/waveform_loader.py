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
        except Exception as e:  # noqa: BLE001 - worker boundary: report through the failure signal
            if not self.isInterruptionRequested():
                self.loading_failed.emit(str(e))
            return
        if not self.isInterruptionRequested():
            self.waveform_loaded.emit(samples, sr)


# Loaders the UI gave up on, kept alive until their decode returns (a QThread
# destroyed while running aborts the process).
_retired_loaders: set[WaveformLoaderThread] = set()


def retire_waveform_loader(loader: Optional[WaveformLoaderThread]) -> None:
    """Detach a loader whose result is no longer wanted, without blocking.

    ``librosa.load`` cannot be interrupted, and ``quit()`` does nothing for a
    thread without an event loop, so waiting would freeze the UI until the
    decode ends and ``terminate()`` could kill it while holding interpreter
    locks. Instead the loader is disconnected, told not to emit, and deletes
    itself once ``run()`` returns.
    """
    if loader is None:
        return
    loader.requestInterruption()
    for signal in (loader.waveform_loaded, loader.loading_failed):
        try:
            signal.disconnect()
        except (TypeError, RuntimeError):
            pass  # nothing connected
    if not loader.isRunning():
        loader.deleteLater()
        return
    _retired_loaders.add(loader)

    def _finished() -> None:
        _retired_loaders.discard(loader)
        loader.deleteLater()

    loader.finished.connect(_finished)
    if loader.isFinished():
        _finished()  # ended between the isRunning() check and connect()
