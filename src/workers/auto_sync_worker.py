"""WhisperX auto-sync worker."""

from __future__ import annotations

import logging
from typing import Optional

from PyQt6.QtCore import QThread, pyqtSignal

from src.core.model_memory import release_sync_models
from src.models import LyricsModel
from src.workers.auto_sync_status import AutoSyncStatus

logger = logging.getLogger(__name__)


class AutoSyncWorker(QThread):
    """Worker thread for WhisperX auto-sync (sync_lyrics_to_audio).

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
        quality_mode: str = "balanced",
        *,
        audio_source: Optional[str] = None,
        audio_meta: Optional[dict] = None,
        align_engine: Optional[str] = None,
    ):
        super().__init__()
        # Snapshot on the caller (GUI) thread before start(); never hold UI model.
        self._lyrics_model = lyrics_model.clone_for_sync()
        self.audio_path = audio_path
        self.language = language
        self.model_name = model_name
        self.quality_mode = quality_mode
        self.audio_source = audio_source
        self.audio_meta = audio_meta
        self.align_engine = align_engine
        self._cancelled = False
        self._quality_report: Optional[dict] = None

    def cancel(self):
        """Request discard of result when align finishes (cannot abort mid-run)."""
        self._cancelled = True

    @property
    def was_cancelled(self) -> bool:
        """True if cancel/discard was requested (result must not be applied)."""
        return self._cancelled

    @property
    def quality_report(self) -> Optional[dict]:
        """Quality metadata from the last successful sync run."""
        return self._quality_report

    def run(self):
        try:
            if self._cancelled:
                self.sync_finished.emit(False, AutoSyncStatus.CANCELLED, None)
                return
            self.progress_updated.emit(AutoSyncStatus.LOADING_MODEL)
            from src.core.auto_sync import sync_lyrics_to_audio

            if self._cancelled:
                self.sync_finished.emit(False, AutoSyncStatus.CANCELLED, None)
                return

            def on_progress(code: str) -> None:
                if self._cancelled:
                    return
                self.progress_updated.emit(code)

            report = sync_lyrics_to_audio(
                self._lyrics_model,
                self.audio_path,
                language=self.language,
                model_name=self.model_name,
                quality_mode=self.quality_mode,
                progress_callback=on_progress,
                audio_source=self.audio_source,
                audio_meta=self.audio_meta,
                align_engine=self.align_engine,
            )
            if self._cancelled:
                self.sync_finished.emit(False, AutoSyncStatus.CANCELLED, None)
                return
            self._quality_report = report
            if self._cancelled:
                self.sync_finished.emit(False, AutoSyncStatus.CANCELLED, None)
                return
            self.sync_finished.emit(
                True, AutoSyncStatus.OK, self._lyrics_model.to_dict_list()
            )
        except Exception as e:
            logger.exception("Auto-sync failed")
            self.sync_finished.emit(False, AutoSyncStatus.failed_message(e), None)
        finally:
            # Free the models this sync loaded; the next sync reloads them.
            release_sync_models()
