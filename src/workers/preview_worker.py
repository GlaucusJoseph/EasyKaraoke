"""Preview video generation worker."""

from __future__ import annotations

import logging
import time
from pathlib import Path

from PyQt6.QtCore import QThread, pyqtSignal

from src.core.video_generator import (
    VideoGenerationCancelled,
    VideoGenerationError,
    VideoGenerator,
)
from src.models import LyricsModel
from src.workers.preview_status import PreviewStatus

logger = logging.getLogger(__name__)


class PreviewGenerationWorker(QThread):
    """Worker thread for generating preview video in background.

    Holds a cloned LyricsModel so the UI model is only read on the GUI thread.
    """

    progress_updated = pyqtSignal(float, str)  # progress (0.0-1.0), status message
    preview_finished = pyqtSignal(bool, str)  # success, message

    def __init__(
        self,
        lyrics_model: LyricsModel,
        media_file_path: str,
        project_dir: Path,
        ass_file_path: str,
    ):
        """Initialize preview generation worker.

        Args:
            lyrics_model: LyricsModel instance (cloned immediately; UI model unused after)
            media_file_path: Path to source media file
            project_dir: Project directory where preview will be saved
            ass_file_path: Path to ASS subtitle file
        """
        super().__init__()
        self._lyrics_model = lyrics_model.clone()
        self.media_file_path = media_file_path
        self.project_dir = project_dir
        self.ass_file_path = ass_file_path
        self._cancelled = False
        self._video_generator: VideoGenerator | None = None

    def cancel(self):
        """Request cancellation of the preview generation."""
        self._cancelled = True
        if self._video_generator is not None:
            self._video_generator.request_cancel()
        logger.info("Preview generation cancellation requested")

    @property
    def was_cancelled(self) -> bool:
        return self._cancelled

    def run(self):
        """Run preview generation in background thread."""
        try:
            if self._cancelled:
                self.preview_finished.emit(False, PreviewStatus.CANCELLED)
                return

            logger.info(f"Starting preview generation: {self.media_file_path}")

            video_generator = VideoGenerator(self._lyrics_model)
            self._video_generator = video_generator

            video_generator.generate_video(
                media_file_path=self.media_file_path,
                output_path="dummy.mp4",  # Will be overridden by is_preview=True
                is_preview=True,
                project_dir=self.project_dir,
                ass_file_path=self.ass_file_path,
                progress_callback=self._on_progress,
            )

            if self._cancelled:
                self.preview_finished.emit(False, PreviewStatus.CANCELLED)
                preview_file = self.project_dir / "preview.mp4"
                if preview_file.exists():
                    max_retries = 5
                    for retry in range(max_retries):
                        try:
                            preview_file.unlink()
                            logger.info("Partial preview file deleted")
                            break
                        except PermissionError:
                            if retry < max_retries - 1:
                                time.sleep(0.5)
                                logger.debug(
                                    "Retrying to delete preview file "
                                    "(attempt %s/%s)",
                                    retry + 1,
                                    max_retries,
                                )
                            else:
                                logger.warning(
                                    "Could not delete partial preview file after "
                                    "%s attempts: file may be in use",
                                    max_retries,
                                )
                        except Exception as e:
                            logger.warning(
                                "Could not delete partial preview file: %s", e
                            )
                            break
            else:
                self.preview_finished.emit(True, PreviewStatus.OK)
                logger.info("Preview generation completed successfully")

        except VideoGenerationCancelled:
            logger.info("Preview generation cancelled")
            self.preview_finished.emit(False, PreviewStatus.CANCELLED)
        except VideoGenerationError as e:
            logger.error("Preview generation error: %s", e)
            self.preview_finished.emit(False, PreviewStatus.failed_message(e))
        except Exception as e:
            logger.exception("Unexpected error during preview generation")
            self.preview_finished.emit(False, PreviewStatus.failed_message(e))

    def _on_progress(self, progress: float, status: str):
        """Handle progress updates from video generator."""
        if not self._cancelled:
            self.progress_updated.emit(progress, status)
