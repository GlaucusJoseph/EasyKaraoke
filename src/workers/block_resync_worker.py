"""Single-phrase Auto-Sync worker."""

from __future__ import annotations

import copy
import logging
from typing import Optional

from PyQt6.QtCore import QThread, pyqtSignal

from src.core.model_memory import release_sync_models
from src.models import LyricBlock
from src.workers.auto_sync_status import AutoSyncStatus

logger = logging.getLogger(__name__)


class BlockResyncWorker(QThread):
    """Re-sync one phrase, or one word's syllables, off the GUI thread.

    Works on a copy of the block; the GUI applies the returned word timings
    as one undoable command. Messages are AutoSyncStatus codes.
    """

    progress_updated = pyqtSignal(str)  # AutoSyncStatus progress code
    # success, status_code (or failed:detail), block_id, word timings tuple | None
    resync_finished = pyqtSignal(bool, str, int, object)

    def __init__(
        self,
        block: LyricBlock,
        audio_path: str,
        *,
        language: Optional[str] = None,
        audio_source: Optional[str] = None,
        audio_meta: Optional[dict] = None,
        word_index: Optional[int] = None,
    ):
        super().__init__()
        # Snapshot on the GUI thread before start(); never touch the UI model.
        self._block = copy.deepcopy(block)
        self.audio_path = audio_path
        self.language = language
        self.audio_source = audio_source
        self.audio_meta = audio_meta
        # Set: only that word's syllables are re-synced.
        self.word_index = word_index
        self._cancelled = False

    @property
    def block_id(self) -> int:
        return self._block.id

    def cancel(self) -> None:
        """Discard the result when alignment finishes (cannot abort mid-run)."""
        self._cancelled = True

    @property
    def was_cancelled(self) -> bool:
        return self._cancelled

    def run(self) -> None:
        block_id = self._block.id
        try:
            self.progress_updated.emit(AutoSyncStatus.LOADING_MODEL)
            from src.core.auto_sync import resync_block_to_audio

            def on_progress(code: str) -> None:
                if not self._cancelled:
                    self.progress_updated.emit(code)

            timings = resync_block_to_audio(
                self._block,
                self.audio_path,
                language=self.language,
                audio_source=self.audio_source,
                audio_meta=self.audio_meta,
                progress_callback=on_progress,
                word_index=self.word_index,
            )
            if self._cancelled:
                self.resync_finished.emit(False, AutoSyncStatus.CANCELLED, block_id, None)
                return
            self.resync_finished.emit(True, AutoSyncStatus.OK, block_id, tuple(timings))
        except Exception as e:  # noqa: BLE001
            logger.exception("Phrase re-sync failed")
            self.resync_finished.emit(False, AutoSyncStatus.failed_message(e), block_id, None)
        finally:
            # Free the models this re-sync loaded; the next one reloads them.
            release_sync_models()
