"""Video export worker."""

from __future__ import annotations

import logging
import shutil
from pathlib import Path
from typing import Any, Optional

from PyQt6.QtCore import QThread, pyqtSignal

from src.core.background_effects import BackgroundEffects
from src.core.user_errors import QT_TRANSLATE_NOOP
from src.core.video_generator import (
    VideoGenerationCancelled,
    VideoGenerationError,
    VideoGenerator,
)
from src.services.subtitles import generate_ass_file
from src.workers.export_status import ExportStatus

logger = logging.getLogger(__name__)

# Export modes (dialog + worker contract)
EXPORT_MODE_VIDEO = "video"
EXPORT_MODE_ASS = "ass"
# Clean video (no burned subtitles) plus the ASS next to it, same file name.
EXPORT_MODE_VIDEO_ASS = "video_ass"
EXPORT_MODES = (EXPORT_MODE_VIDEO, EXPORT_MODE_ASS, EXPORT_MODE_VIDEO_ASS)


def sidecar_ass_path(video_path: str | Path) -> Path:
    """Subtitle file written next to a clean video (``song.mp4`` → ``song.ass``)."""
    return Path(video_path).with_suffix(".ass")


class VideoExportWorker(QThread):
    """Worker thread for video / ASS export to avoid blocking UI."""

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
        subtitle_fill_lead_seconds: float = 0.0,
        export_mode: str = EXPORT_MODE_VIDEO,
        audio_file_path: Optional[str] = None,
        subtitle_lyrics_display: str = "primary",
        subtitle_alt_on_top: bool = True,
        background_effects: Optional[BackgroundEffects] = None,
    ):
        """Initialize export worker.

        Args:
            video_generator: VideoGenerator instance
            media_file_path: Path to source media file
            output_path: Path for output file
            video_size: Optional video size tuple (width, height)
            fps: Optional frames per second (None = use original)
            video_bitrate: Optional video bitrate (e.g., "5000k", None = use original)
            encoding_preset: Encoding preset (e.g., "medium", "slow")
            lyrics_model: LyricsModel instance (for ASS generation)
            project_dir: Project directory (for ASS file location)
            ass_file_path: Path to ASS subtitle file (generated if not provided)
            subtitle_timing_offset_seconds: Offset applied when generating ASS
            subtitle_uppercase: Whether to uppercase subtitle text in ASS
            subtitle_fill_lead_seconds: Karaoke fill lead applied in the ASS
            export_mode: ``video`` (subtitles burned in) | ``ass`` (subtitles
                only) | ``video_ass`` (clean video + ASS file next to it)
            audio_file_path: Optional audio replacing the media's own audio
                (music-only stem for an instrumental karaoke)
            subtitle_lyrics_display: Bilingual lyrics shown in this export
                (``primary`` romaji, ``alt`` Japanese or ``both``)
            subtitle_alt_on_top: In ``both`` mode, Japanese row above romaji
            background_effects: Look of the background video (both video
                modes; the subtitles are never affected)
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
        self.subtitle_fill_lead_seconds = float(subtitle_fill_lead_seconds or 0.0)
        self.subtitle_lyrics_display = subtitle_lyrics_display or "primary"
        self.subtitle_alt_on_top = bool(subtitle_alt_on_top)
        self.export_mode = export_mode or EXPORT_MODE_VIDEO
        self.audio_file_path = audio_file_path or None
        self.background_effects = background_effects
        self._cancelled = False

    def cancel(self):
        """Request cancellation of the export process."""
        self._cancelled = True
        self.video_generator.request_cancel()
        logger.info("Export cancellation requested")

    def run(self):
        """Run export in background thread."""
        try:
            if self._cancelled:
                self.export_finished.emit(False, ExportStatus.CANCELLED)
                return

            mode = self.export_mode
            logger.info(
                "Starting export (%s): %s -> %s",
                mode,
                self.media_file_path,
                self.output_path,
            )

            if mode == EXPORT_MODE_ASS:
                self._export_ass()
            elif mode == EXPORT_MODE_VIDEO_ASS:
                self._export_video_with_separate_ass()
            else:
                self._export_video()

            if self._cancelled:
                self.export_finished.emit(False, ExportStatus.CANCELLED)
                partials = [Path(self.output_path)]
                if mode == EXPORT_MODE_VIDEO_ASS:
                    partials.append(sidecar_ass_path(self.output_path))
                for output_file in partials:
                    try:
                        if output_file.exists():
                            output_file.unlink()
                            logger.info("Partial export file deleted: %s", output_file)
                    except Exception as e:
                        logger.warning("Could not delete partial file: %s", e)
            else:
                if mode == EXPORT_MODE_ASS:
                    msg = ExportStatus.OK_ASS
                elif mode == EXPORT_MODE_VIDEO_ASS:
                    msg = ExportStatus.OK_VIDEO_ASS
                else:
                    msg = ExportStatus.OK_VIDEO
                self.export_finished.emit(True, msg)
                logger.info("Export completed successfully (%s)", mode)

        except VideoGenerationCancelled:
            logger.info("Export cancelled")
            self.export_finished.emit(False, ExportStatus.CANCELLED)
        except VideoGenerationError as e:
            logger.error("Export generation error: %s", e)
            self.export_finished.emit(False, ExportStatus.failed_message(e))
        except Exception as e:
            logger.exception("Unexpected error during export")
            self.export_finished.emit(False, ExportStatus.failed_message(e))

    def _ensure_ass_file(self) -> str:
        """Return path to a generated ASS file (reuse existing path if set)."""
        if self.ass_file_path:
            return self.ass_file_path

        if not self.lyrics_model or not self.project_dir:
            raise VideoGenerationError(
                QT_TRANSLATE_NOOP(
                    "CoreErrors",
                    "Cannot generate the ASS file: the lyrics or the project folder are "
                    "missing.",
                ),
            )

        self.progress_updated.emit(0.0, ExportStatus.GENERATING_ASS)
        logger.info("Generating ASS subtitle file...")
        ass_path = generate_ass_file(
            self.lyrics_model,
            Path(self.project_dir),
            timing_offset_seconds=self.subtitle_timing_offset_seconds,
            uppercase=self.subtitle_uppercase,
            force=True,
            fill_lead_seconds=self.subtitle_fill_lead_seconds,
            lyrics_display=self.subtitle_lyrics_display,
            alt_on_top=self.subtitle_alt_on_top,
        )
        if not ass_path:
            raise VideoGenerationError(
                QT_TRANSLATE_NOOP("CoreErrors", "Failed to generate the ASS subtitle file."),
            )
        path = str(ass_path)
        logger.info("ASS file generated: %s", path)
        return path

    def _export_ass(self) -> None:
        """Generate ASS and copy it to the chosen output path."""
        ass_src = self._ensure_ass_file()
        if self._cancelled:
            return
        self.progress_updated.emit(0.5, ExportStatus.COPYING_ASS)
        dest = Path(self.output_path)
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(ass_src, dest)
        self.progress_updated.emit(1.0, ExportStatus.ASS_READY)

    def _export_video_with_separate_ass(self) -> None:
        """Clean video (no subtitles burned in) plus its ASS file next to it."""
        ass_src = self._ensure_ass_file()
        if self._cancelled:
            return
        dest = sidecar_ass_path(self.output_path)
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(ass_src, dest)
        logger.info("ASS written next to the video: %s", dest)

        self.progress_updated.emit(0.05, ExportStatus.GENERATING_CLEAN_VIDEO)
        self.video_generator.generate_video(
            media_file_path=self.media_file_path,
            output_path=self.output_path,
            video_size=self.video_size,
            fps=self.fps,
            video_bitrate=self.video_bitrate,
            encoding_preset=self.encoding_preset,
            progress_callback=self._on_progress_with_offset,
            audio_file_path=self.audio_file_path,
            background_effects=self.background_effects,
        )

    def _export_video(self) -> None:
        """Full karaoke video encode (one-pass FFmpeg + optional ASS)."""
        ass_file_path = None
        if self.lyrics_model and self.project_dir:
            ass_file_path = self._ensure_ass_file()

        if ass_file_path:
            self.progress_updated.emit(0.05, ExportStatus.GENERATING_VIDEO)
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
                audio_file_path=self.audio_file_path,
                background_effects=self.background_effects,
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
                audio_file_path=self.audio_file_path,
                background_effects=self.background_effects,
            )

    def _on_progress_with_offset(self, progress: float, status: str):
        """Map video-gen progress 0–1 into overall 0.05–1.0 (ASS file was 0–0.05)."""
        adjusted_progress = 0.05 + (progress * 0.95)
        self._on_progress(adjusted_progress, status)

    def _on_progress(self, progress: float, status: str):
        """Handle progress updates from video generator."""
        if not self._cancelled:
            self.progress_updated.emit(progress, status)
