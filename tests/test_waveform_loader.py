"""Tests for shared waveform loader helpers."""

import unittest
from unittest.mock import MagicMock, patch

from PyQt6.QtWidgets import QApplication

from src.ui.components import waveform_loader as wl


class TestLoadWaveformSamples(unittest.TestCase):
    def test_raises_when_librosa_unavailable(self):
        with patch.object(wl, "LIBROSA_AVAILABLE", False), patch.object(
            wl, "librosa", None
        ):
            with self.assertRaises(RuntimeError) as ctx:
                wl.load_waveform_samples("any.wav")
            self.assertIn("librosa", str(ctx.exception).lower())

    def test_calls_librosa_load_mono(self):
        fake_y = MagicMock()
        fake_librosa = MagicMock()
        fake_librosa.load.return_value = (fake_y, 22050)

        with patch.object(wl, "LIBROSA_AVAILABLE", True), patch.object(
            wl, "librosa", fake_librosa
        ):
            samples, sr = wl.load_waveform_samples("song.mp3", sample_rate=11025)
            self.assertIs(samples, fake_y)
            self.assertEqual(sr, 22050.0)
            fake_librosa.load.assert_called_once_with(
                "song.mp3", sr=11025, mono=True
            )


class TestWaveformLoaderThreadRun(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance()
        if cls.app is None:
            cls.app = QApplication([])

    def test_emits_failed_when_librosa_missing(self):
        thread = wl.WaveformLoaderThread("x.wav")
        failed = []
        loaded = []
        thread.loading_failed.connect(failed.append)
        thread.waveform_loaded.connect(lambda *a: loaded.append(a))

        with patch.object(wl, "LIBROSA_AVAILABLE", False):
            thread.run()

        self.assertEqual(len(failed), 1)
        self.assertIn("librosa", failed[0].lower())
        self.assertEqual(loaded, [])

    def test_emits_loaded_on_success(self):
        thread = wl.WaveformLoaderThread("x.wav")
        failed = []
        loaded = []
        thread.loading_failed.connect(failed.append)
        thread.waveform_loaded.connect(lambda *a: loaded.append(a))

        fake_samples = object()
        with patch.object(wl, "LIBROSA_AVAILABLE", True), patch.object(
            wl,
            "load_waveform_samples",
            return_value=(fake_samples, 22050.0),
        ):
            thread.run()

        self.assertEqual(failed, [])
        self.assertEqual(len(loaded), 1)
        self.assertIs(loaded[0][0], fake_samples)
        self.assertEqual(loaded[0][1], 22050.0)

    def test_emits_failed_on_load_error(self):
        thread = wl.WaveformLoaderThread("bad.wav")
        failed = []
        thread.loading_failed.connect(failed.append)

        with patch.object(wl, "LIBROSA_AVAILABLE", True), patch.object(
            wl,
            "load_waveform_samples",
            side_effect=OSError("boom"),
        ):
            thread.run()

        self.assertEqual(failed, ["boom"])


if __name__ == "__main__":
    unittest.main()
