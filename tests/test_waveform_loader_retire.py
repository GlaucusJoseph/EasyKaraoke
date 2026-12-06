"""Replacing a waveform loader never blocks, kills, or applies a stale result."""

from __future__ import annotations

import threading
import time
import unittest
from unittest.mock import MagicMock, patch

import numpy as np
from PyQt6.QtWidgets import QApplication

from src.workers import waveform_loader
from src.workers.waveform_loader import WaveformLoaderThread, retire_waveform_loader


def _pump_until(condition, timeout: float = 5.0) -> bool:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        QApplication.processEvents()
        if condition():
            return True
        time.sleep(0.01)
    return False


class TestRetireWaveformLoader(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def test_retire_running_loader_returns_at_once_and_drops_result(self):
        release = threading.Event()

        def slow_decode(path, sample_rate):
            release.wait(5)
            return np.zeros(10, dtype=np.float32), float(sample_rate)

        loaded = MagicMock()
        with patch.object(waveform_loader, "LIBROSA_AVAILABLE", True), patch.object(
            waveform_loader, "load_waveform_samples", side_effect=slow_decode
        ):
            loader = WaveformLoaderThread("song.wav")
            loader.waveform_loaded.connect(loaded)
            loader.start()
            self.assertTrue(_pump_until(loader.isRunning))

            started = time.monotonic()
            retire_waveform_loader(loader)
            self.assertLess(time.monotonic() - started, 0.5)
            self.assertIn(loader, waveform_loader._retired_loaders)

            release.set()
            self.assertTrue(
                _pump_until(lambda: loader not in waveform_loader._retired_loaders)
            )
        loaded.assert_not_called()

    def test_retire_none_is_a_no_op(self):
        retire_waveform_loader(None)


if __name__ == "__main__":
    unittest.main()
