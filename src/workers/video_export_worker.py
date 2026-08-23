"""Video export worker."""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Any, Optional

from PyQt6.QtCore import QThread, pyqtSignal

from src.core.subtitle_generator import SubtitleGenerator
from src.core.video_generator import VideoGenerationError, VideoGenerator

logger = logging.getLogger(__name__)


class VideoExportWorker(QThread):
    """Worker thread for video export to avoid blocking UI."""

    progress_updated = pyqtSignal(float, str)  # progress (0.0-1.0), status message
    export_finished = pyqtSignal(bool, str)  # success, message

    def __init__(
        self,
        video_generator: VideoGenerator,
        media_file_path: str,
        output_path: str,
        video_size: Optional[tuple[int, int]],
        fps: Optional[int],
        video_bitrate: Optional[str] = None,
        encoding_preset: str = "medium",
        lyrics_model: Any = None,
        project_dir: Optional[Path] = None,
        ass_file_path: Optional[str] = None,
        subtitle_timing_offset_seconds: float = 0.0,
        subtitle_uppercase: bool = False,
    ):
        """Initialize export worker.

        Args:
            video_generator: VideoGenerator instance
            media_file_path: Path to source media file
            output_path: Path for output video
            video_size: Optional video size tuple (width, height)
            fps: Optional frames per second (None = use original)
            video_bitrate: Optional video bitrate (e.g., "5000k", None = use original)
            encoding_preset: Encoding preset (e.g., "medium", "slow")
            lyrics_model: LyricsModel instance (for ASS generation)
            project_dir: Project directory (for ASS file location)
            ass_file_path: Path to ASS subtitle file (generated if not provided)
            subtitle_timing_offset_seconds: Offset applied when generating ASS
            subtitle_uppercase: Whether to uppercase subtitle text in ASS
        """
        super().__init__()
        self.video_generator = video_generator
        self.media_file_path = media_file_path
        self.output_path = output_path
        self.video_size = video_size
        self.fps = fps
        self.video_bitrate = video_bitrate
        self.encoding_preset = encoding_preset
        self.lyrics_model = lyrics_model
        self.project_dir = project_dir
        self.ass_file_path = ass_file_path
        self.subtitle_timing_offset_seconds = float(
            subtitle_timing_offset_seconds or 0.0
        )
        self.subtitle_uppercase = bool(subtitle_uppercase)
        self._cancelled = False

    def cancel(self):
        """Request cancellation of the export process."""
        self._cancelled = True
        logger.info("Export cancellation requested")

    def run(self):
        """Run video export in background thread."""
        try:
            if self._cancelled:
                self.export_finished.emit(False, "Exportación cancelada")
                return

            logger.info(
                "Starting video export: %s -> %s",
                self.media_file_path,
                self.output_path,
            )

            ass_file_path = self.ass_file_path
            if not ass_file_path and self.lyrics_model and self.project_dir:
                self.progress_updated.emit(
                    0.0, "Generando archivo de subtítulos ASS..."
                )
                logger.info("Generating ASS subtitle file...")
                subtitle_generator = SubtitleGenerator(
                    self.lyrics_model,
                    Path(self.project_dir),
                    timing_offset_seconds=self.subtitle_timing_offset_seconds,
                    uppercase=self.subtitle_uppercase,
                )
                if subtitle_generator.generate_ass_file():
                    ass_file_path = str(subtitle_generator.get_ass_file_path())
                    logger.info("ASS file generated: %s", ass_file_path)
                else:
                    logger.error("Failed to generate ASS file")
                    self.export_finished.emit(
                        False, "No se pudo generar el archivo de subtítulos ASS."
                    )
                    return

            if ass_file_path:
                self.progress_updated.emit(0.05, "Generando video con subtítulos...")
                logger.info("Generating video with FFmpeg ASS subtitles...")
                self.video_generator.generate_video(
                    media_file_path=self.media_file_path,
                    output_path=self.output_path,
                    video_size=self.video_size,
                    fps=self.fps,
                    video_bitrate=self.video_bitrate,
                    encoding_preset=self.encoding_preset,
                    is_preview=False,
                    ass_file_path=ass_file_path,
                    progress_callback=self._on_progress_with_offset,
                )
            else:
                logger.warning(
                    "No ASS file available, generating video without subtitles"
                )
                self.video_generator.generate_video(
                    media_file_path=self.media_file_path,
                    output_path=self.output_path,
                    video_size=self.video_size,
                    fps=self.fps,
                    video_bitrate=self.video_bitrate,
                    encoding_preset=self.encoding_preset,
                    progress_callback=self._on_progress,
                )

            if self._cancelled:
                self.export_finished.emit(False, "Exportación cancelada")
                try:
                    output_file = Path(self.output_path)
                    if output_file.exists():
                        output_file.unlink()
                        logger.info("Partial export file deleted")
                except Exception as e:
                    logger.warning("Could not delete partial file: %s", e)
            else:
                self.export_finished.emit(True, "Video exportado exitosamente!")
                logger.info("Video export completed successfully")

        except VideoGenerationError as e:
            logger.error("Video generation error: %s", e)
            self.export_finished.emit(False, f"Error al exportar video: {e}")
        except Exception as e:
            logger.exception("Unexpected error during video export")
            self.export_finished.emit(False, f"Error inesperado: {e}")

    def _on_progress_with_offset(self, progress: float, status: str):
        """Map video-gen progress 0–1 into overall 0.05–1.0 (ASS file was 0–0.05)."""
        adjusted_progress = 0.05 + (progress * 0.95)
        self._on_progress(adjusted_progress, status)

    def _on_progress(self, progress: float, status: str):
        """Handle progress updates from video generator."""
        if not self._cancelled:
            self.progress_updated.emit(progress, status)
