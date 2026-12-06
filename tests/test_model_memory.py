"""Sync models are dropped when a sync ends (RAM), and rebuilt on demand."""

from __future__ import annotations

import unittest
from unittest.mock import MagicMock, patch

from src.core import hybrid_sync, separation
from src.core.model_memory import release_sync_models


class TestReleaseSyncModels(unittest.TestCase):
    def tearDown(self):
        hybrid_sync._ALIGNER_CACHE.clear()
        separation._SEPARATOR = None

    def test_releases_cached_aligners_and_separator(self):
        hybrid_sync._ALIGNER_CACHE.update({"kana": MagicMock(), "romaji": MagicMock()})
        separation._SEPARATOR = MagicMock()

        self.assertEqual(release_sync_models(), 3)

        self.assertEqual(hybrid_sync._ALIGNER_CACHE, {})
        self.assertIsNone(separation._SEPARATOR)

    def test_nothing_loaded_is_a_no_op(self):
        self.assertEqual(release_sync_models(), 0)

    def test_aligner_is_rebuilt_after_release(self):
        with patch("src.core.alignment.model_registry.assert_usable_in_product"), patch.object(
            hybrid_sync, "CharCTCAligner", side_effect=lambda: MagicMock()
        ):
            first = hybrid_sync._aligner("romaji")
            release_sync_models()
            second = hybrid_sync._aligner("romaji")
        self.assertIsNot(first, second)


class TestWorkersReleaseModels(unittest.TestCase):
    def test_auto_sync_worker_releases_even_when_sync_fails(self):
        from src.workers.auto_sync_worker import AutoSyncWorker

        worker = AutoSyncWorker(lyrics_model=MagicMock(), audio_path="song.wav")
        with patch(
            "src.core.auto_sync.sync_lyrics_to_audio", side_effect=RuntimeError("boom")
        ), patch("src.workers.auto_sync_worker.release_sync_models") as release:
            worker.run()
        release.assert_called_once_with()

    def test_block_resync_worker_releases_models(self):
        from src.workers.block_resync_worker import BlockResyncWorker

        worker = BlockResyncWorker(MagicMock(id=1), "song.wav", language="ja")
        with patch(
            "src.core.auto_sync.resync_block_to_audio", return_value=[]
        ), patch("src.workers.block_resync_worker.release_sync_models") as release:
            worker.run()
        release.assert_called_once_with()


if __name__ == "__main__":
    unittest.main()
