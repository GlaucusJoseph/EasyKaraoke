"""Auto-sync cancel contract: discarded result must not be applied."""

import unittest
from unittest.mock import patch

from PyQt6.QtWidgets import QApplication

from src.models import LyricsModel
from src.workers import AutoSyncWorker
from src.workers.auto_sync_status import AutoSyncStatus


class TestAutoSyncCancelContract(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance()
        if cls.app is None:
            cls.app = QApplication([])

    def test_cancel_after_whisper_emits_no_blocks(self):
        """If cancel is set during/after sync, worker must not emit blocks_data."""
        model = LyricsModel()
        model.add_block("Hello world", 0.0, 0.0)
        worker = AutoSyncWorker(model, audio_path="fake.wav")
        results = []

        def on_finished(success, message, blocks_data):
            results.append((success, message, blocks_data))

        worker.sync_finished.connect(on_finished)

        def fake_sync(lyrics_model, audio_path, language=None, model_name="base", **kwargs):
            lyrics_model.get_blocks()[0].start_time = 1.5
            lyrics_model.get_blocks()[0].end_time = 2.5
            worker.cancel()

        with patch(
            "src.core.auto_sync.sync_lyrics_to_audio",
            side_effect=fake_sync,
        ):
            worker.run()

        self.assertEqual(len(results), 1)
        success, message, blocks_data = results[0]
        self.assertFalse(success)
        self.assertEqual(message, AutoSyncStatus.CANCELLED)
        self.assertIsNone(blocks_data)
        self.assertTrue(worker.was_cancelled)
        # UI model never touched
        self.assertEqual(model.get_blocks()[0].start_time, 0.0)
        self.assertEqual(model.get_blocks()[0].end_time, 0.0)

    def test_progress_codes_are_whisperx_stages(self):
        model = LyricsModel()
        model.add_block("Hello", 0.0, 0.0)
        worker = AutoSyncWorker(model, audio_path="fake.wav")
        codes = []
        worker.progress_updated.connect(codes.append)

        def fake_sync(*args, **kwargs):
            cb = kwargs.get("progress_callback")
            if cb:
                cb(AutoSyncStatus.ESTIMATING_SPEECH)
                cb(AutoSyncStatus.ALIGNING)
                cb(AutoSyncStatus.MAPPING)
            return {"counts": {"exact": 0, "partial": 0, "failed": 0}}

        with patch("src.core.auto_sync.sync_lyrics_to_audio", side_effect=fake_sync):
            worker.run()

        self.assertIn(AutoSyncStatus.LOADING_MODEL, codes)
        self.assertIn(AutoSyncStatus.ESTIMATING_SPEECH, codes)
        self.assertIn(AutoSyncStatus.ALIGNING, codes)
        self.assertIn(AutoSyncStatus.MAPPING, codes)

    def test_success_emits_blocks_when_not_cancelled(self):
        model = LyricsModel()
        model.add_block("Hello world", 0.0, 0.0)
        worker = AutoSyncWorker(model, audio_path="fake.wav")
        results = []
        worker.sync_finished.connect(lambda *a: results.append(a))

        def fake_sync(lyrics_model, audio_path, language=None, model_name="base", **kwargs):
            lyrics_model.get_blocks()[0].start_time = 1.0
            lyrics_model.get_blocks()[0].end_time = 2.0

        with patch(
            "src.core.auto_sync.sync_lyrics_to_audio",
            side_effect=fake_sync,
        ):
            worker.run()

        success, message, blocks_data = results[0]
        self.assertTrue(success)
        self.assertEqual(message, AutoSyncStatus.OK)
        self.assertIsInstance(blocks_data, list)
        self.assertEqual(blocks_data[0]["start_time"], 1.0)
        self.assertEqual(model.get_blocks()[0].start_time, 0.0)

    def test_cancel_discards_phonetic_run(self):
        """Worker configured with align_engine='mms_fa' discards blocks if cancelled."""
        model = LyricsModel()
        model.add_block("Tōkyō no myōjō", 0.0, 0.0)
        worker = AutoSyncWorker(
            model,
            audio_path="fake.wav",
            align_engine="mms_fa",
        )
        results = []
        worker.sync_finished.connect(lambda *a: results.append(a))

        def fake_sync(lyrics_model, audio_path, **kwargs):
            self.assertEqual(kwargs.get("align_engine"), "mms_fa")
            lyrics_model.get_blocks()[0].start_time = 2.0
            lyrics_model.get_blocks()[0].end_time = 4.0
            worker.cancel()

        with patch("src.core.auto_sync.sync_lyrics_to_audio", side_effect=fake_sync):
            worker.run()

        self.assertTrue(worker.was_cancelled)
        self.assertEqual(len(results), 1)
        success, message, blocks_data = results[0]
        self.assertFalse(success)
        self.assertEqual(message, AutoSyncStatus.CANCELLED)
        self.assertIsNone(blocks_data)
        self.assertEqual(model.get_blocks()[0].start_time, 0.0)


if __name__ == "__main__":
    unittest.main()
