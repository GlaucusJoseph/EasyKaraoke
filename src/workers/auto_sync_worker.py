"""Whisper auto-sync worker."""

from __future__ import annotations

import logging
from typing import Optional

from PyQt6.QtCore import QThread, pyqtSignal

from src.models import LyricsModel
from src.workers.auto_sync_status import AutoSyncStatus

logger = logging.getLogger(__name__)


class AutoSyncWorker(QThread):
    """Worker thread for Whisper auto-sync (sync_lyrics_to_audio).

    Works on a cloned LyricsModel so the UI model is never mutated off-thread.
    On success, emits serialized blocks for the GUI to apply.

    Progress / finish messages are stable status codes (see AutoSyncStatus),
    not localized strings — the UI translates them.
    """

    progress_updated = pyqtSignal(str)  # AutoSyncStatus progress code
    # success, status_code (or failed:detail), blocks_data (list[dict] | None)
    sync_finished = pyqtSignal(bool, str, object)

    def __init__(
        self,
        lyrics_model: LyricsModel,
        audio_path: str,
        language: Optional[str] = None,
        model_name: str = "base",
    ):
        super().__init__()
        # Snapshot on the caller (GUI) thread before start(); never hold UI model.
        self._lyrics_model = lyrics_model.clone_for_sync()
        self.audio_path = audio_path
        self.language = language
        self.model_name = model_name
        self._cancelled = False

    def cancel(self):
        """Request discard of result when Whisper finishes (cannot abort mid-run)."""
        self._cancelled = True

    @property
    def was_cancelled(self) -> bool:
        """True if cancel/discard was requested (result must not be applied)."""
        return self._cancelled

    def run(self):
        try:
            if self._cancelled:
                self.sync_finished.emit(False, AutoSyncStatus.CANCELLED, None)
                return
            self.progress_updated.emit(AutoSyncStatus.LOADING_WHISPER)
            from src.core.auto_sync import sync_lyrics_to_audio

            if self._cancelled:
                self.sync_finished.emit(False, AutoSyncStatus.CANCELLED, None)
                return
            self.progress_updated.emit(AutoSyncStatus.TRANSCRIBING)
            sync_lyrics_to_audio(
                self._lyrics_model,
                self.audio_path,
                language=self.language,
                model_name=self.model_name,
            )
            if self._cancelled:
                # Contrato 2.2: cancel tras Whisper → no entregar datos a la UI.
                self.sync_finished.emit(False, AutoSyncStatus.CANCELLED, None)
                return
            self.sync_finished.emit(
                True, AutoSyncStatus.OK, self._lyrics_model.to_dict_list()
            )
        except Exception as e:
            logger.exception("Auto-sync failed")
            self.sync_finished.emit(False, AutoSyncStatus.failed_message(e), None)
