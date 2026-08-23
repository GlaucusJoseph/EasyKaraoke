"""Export video dialog for EasyKaraoke application."""

import logging
from pathlib import Path
from typing import Optional

from PyQt6.QtCore import QEvent, QThread, QTimer, pyqtSignal
from PyQt6.QtWidgets import (
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFileDialog,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from src.core.subtitle_generator import SubtitleGenerator
from src.core.video_generator import VideoGenerationError, VideoGenerator
from src.ui.components.progress_manager import ProgressManager
from src.utils.theme import get_color

logger = logging.getLogger(__name__)


class VideoExportWorker(QThread):
    """Worker thread for video export to avoid blocking UI."""

    # Signals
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
        lyrics_model=None,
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
            ass_file_path: Path to ASS subtitle file (will be generated if not provided)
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
                f"Starting video export: {self.media_file_path} -> {self.output_path}"
            )

            # Step 1: Generate ASS file if needed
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
                    logger.info(f"ASS file generated: {ass_file_path}")
                else:
                    logger.error("Failed to generate ASS file")
                    self.export_finished.emit(
                        False, "No se pudo generar el archivo de subtítulos ASS."
                    )
                    return

            # Step 2: Generate video with FFmpeg subtitles
            # Use use_ffmpeg_subtitles=True to generate base video and insert subtitles
            if ass_file_path:
                self.progress_updated.emit(0.1, "Generando video con subtítulos...")
                logger.info("Generating video with FFmpeg subtitles...")
                self.video_generator.generate_video(
                    media_file_path=self.media_file_path,
                    output_path=self.output_path,
                    video_size=self.video_size,
                    fps=self.fps,
                    video_bitrate=self.video_bitrate,
                    encoding_preset=self.encoding_preset,
                    is_preview=False,
                    ass_file_path=ass_file_path,
                    use_ffmpeg_subtitles=True,
                    progress_callback=self._on_progress_with_offset,
                )
            else:
                # Fallback: Generate video without subtitles (old method)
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
                # Try to clean up partial file
                try:
                    output_file = Path(self.output_path)
                    if output_file.exists():
                        output_file.unlink()
                        logger.info("Partial export file deleted")
                except Exception as e:
                    logger.warning(f"Could not delete partial file: {e}")
            else:
                self.export_finished.emit(True, "Video exportado exitosamente!")
                logger.info("Video export completed successfully")

        except VideoGenerationError as e:
            logger.error(f"Video generation error: {e}")
            self.export_finished.emit(False, f"Error al exportar video: {e}")
        except Exception as e:
            logger.exception("Unexpected error during video export")
            self.export_finished.emit(False, f"Error inesperado: {e}")

    def _on_progress_with_offset(self, progress: float, status: str):
        """Handle progress updates with offset (0.1 to 1.0 for video generation step)."""
        # Map progress from 0.0-1.0 to 0.1-1.0 (since ASS generation is 0.0-0.1)
        adjusted_progress = 0.1 + (progress * 0.9)
        self._on_progress(adjusted_progress, status)

    def _on_progress(self, progress: float, status: str):
        """Handle progress updates from video generator."""
        if not self._cancelled:
            self.progress_updated.emit(progress, status)


class ExportVideoDialog(QDialog):
    """Dialog for exporting karaoke video."""

    # Preset video sizes
    VIDEO_SIZE_PRESETS = {
        "1080p (1920x1080)": (1920, 1080),
        "720p (1280x720)": (1280, 720),
        "480p (854x480)": (854, 480),
        "Original": None,  # Use original video size
    }

    # FPS presets (common values)
    FPS_PRESETS = {
        "Original": None,  # Use original video FPS
        "24 fps (Cine)": 24,
        "25 fps (PAL)": 25,
        "30 fps (NTSC/Web)": 30,
        "50 fps (PAL HD)": 50,
        "60 fps (HD/Web)": 60,
    }

    # Video bitrate presets (in kbps)
    BITRATE_PRESETS = {
        "Original": None,  # Use original video bitrate or estimate
        "Alta (8000k) - Mejor calidad": "8000k",
        "Media (5000k) - Recomendado": "5000k",
        "Baja (3000k) - Archivo más pequeño": "3000k",
        "Muy baja (2000k) - Archivo pequeño": "2000k",
    }

    # Encoding preset (speed vs quality)
    ENCODING_PRESETS = {
        "Muy rápido (ultrafast) - Menor calidad": "ultrafast",
        "Rápido (veryfast) - Calidad media": "veryfast",
        "Medio (medium) - Balance recomendado": "medium",
        "Lento (slow) - Mayor calidad": "slow",
        "Muy lento (veryslow) - Máxima calidad": "veryslow",
    }

    def __init__(
        self,
        parent=None,
        lyrics_model=None,
        project_manager=None,
        media_file_path: Optional[str] = None,
    ):
        """Initialize export video dialog.

        Args:
            parent: Parent widget
            lyrics_model: LyricsModel instance with blocks and styles
            project_manager: ProjectManager instance
            media_file_path: Path to media file (audio/video)
        """
        super().__init__(parent)
        self.lyrics_model = lyrics_model
        self.project_manager = project_manager
        self.media_file_path = media_file_path
        self.worker: Optional[VideoExportWorker] = None
        self.progress_manager: Optional[ProgressManager] = None

        self.setWindowTitle(self.tr("Export Karaoke Video"))
        self.setModal(True)
        self.resize(550, 400)

        self._setup_ui()

    def _setup_ui(self):
        """Set up the dialog UI."""
        layout = QVBoxLayout()
        self.setLayout(layout)

        # Info section
        info_label = QLabel(
            "<b>"
            + self.tr("Export Karaoke Video")
            + "</b><br>"
            + self.tr(
                "This process will generate a video with styled subtitles synced with the audio."
            )
        )
        info_label.setWordWrap(True)
        info_label.setStyleSheet(
            f"padding: 10px; background-color: {get_color('background_secondary')}; "
            f"border-radius: 4px; color: {get_color('text_primary')};"
        )
        layout.addWidget(info_label)

        # Project info section
        if self.lyrics_model:
            positioned_count = len(self.lyrics_model.get_positioned_blocks())
            total_count = self.lyrics_model.count()

            info_text = (
                f"<b>{self.tr('Total blocks:')}</b> {total_count}<br>"
                f"<b>{self.tr('Synced blocks:')}</b> {positioned_count}"
            )

            if positioned_count == 0:
                error_color = get_color("alert_error")
                info_text += (
                    f"<br><br><span style='color: {error_color}; font-weight: bold;'>"
                    "⚠ " + self.tr("NO SYNCED BLOCKS") + "</span><br>"
                    f"<span style='color: {error_color};'>"
                    + self.tr(
                        "Video will be generated without subtitles. Use Manual Sync to sync lyrics."
                    )
                    + "</span>"
                )
            else:
                success_color = get_color("alert_success")
                info_text += (
                    f"<br><br><span style='color: {success_color}; font-weight: bold;'>"
                    "✓ "
                    + self.tr("%1 blocks ready to export").replace(
                        "%1", str(positioned_count)
                    )
                    + "</span>"
                )

                # Show first few blocks
                blocks = self.lyrics_model.get_positioned_blocks()
                info_text += (
                    "<br><br><small><b>" + self.tr("First blocks:") + "</b></small>"
                )
                for i, block in enumerate(blocks[:3]):
                    info_text += (
                        f"<br><small>[{block.start_time:.1f}s] "
                        f"{block.text[:40]}...</small>"
                    )
                if len(blocks) > 3:
                    info_text += (
                        "<br><small>... "
                        + self.tr("and %1 more").replace("%1", str(len(blocks) - 3))
                        + "</small>"
                    )

            project_info = QLabel(info_text)
            project_info.setWordWrap(True)
            project_info.setStyleSheet(
                f"padding: 8px; margin-top: 5px; "
                f"background-color: {get_color('background_secondary')}; "
                f"border-radius: 4px; color: {get_color('text_primary')};"
            )
            layout.addWidget(project_info)

        # Form for export settings
        form_layout = QFormLayout()

        # Output file selection
        output_layout = QHBoxLayout()
        self.output_path_edit = QLineEdit()
        self.output_path_edit.setPlaceholderText(
            self.tr("Select output location for video...")
        )
        output_layout.addWidget(self.output_path_edit)

        browse_button = QPushButton(self.tr("Browse..."))
        browse_button.clicked.connect(self._browse_output_path)
        output_layout.addWidget(browse_button)

        form_layout.addRow(self.tr("Output file:"), output_layout)

        # Video size selection
        self.size_combo = QComboBox()
        self.size_combo.addItems(self.VIDEO_SIZE_PRESETS.keys())
        self.size_combo.setCurrentText("1080p (1920x1080)")
        form_layout.addRow(self.tr("Resolution:"), self.size_combo)

        # FPS selection (ComboBox instead of SpinBox)
        self.fps_combo = QComboBox()
        self.fps_combo.addItems(self.FPS_PRESETS.keys())
        # Try to set "Original" as default if we have a video file
        default_fps = "30 fps (NTSC/Web)"
        if self.media_file_path:
            try:
                import os

                from moviepy.editor import VideoFileClip

                if os.path.exists(self.media_file_path):
                    clip = VideoFileClip(self.media_file_path)
                    if clip.video is not None:  # Has video track
                        default_fps = "Original"
                    clip.close()
            except Exception:
                pass
        self.fps_combo.setCurrentText(default_fps)
        form_layout.addRow(self.tr("Frames per second:"), self.fps_combo)

        # Video bitrate selection
        self.bitrate_combo = QComboBox()
        self.bitrate_combo.addItems(self.BITRATE_PRESETS.keys())
        # Try to set "Original" as default if we have a video file
        default_bitrate = "Media (5000k) - Recomendado"
        if self.media_file_path:
            try:
                import os

                from moviepy.editor import VideoFileClip

                if os.path.exists(self.media_file_path):
                    clip = VideoFileClip(self.media_file_path)
                    if clip.video is not None:  # Has video track
                        default_bitrate = "Original"
                    clip.close()
            except Exception:
                pass
        self.bitrate_combo.setCurrentText(default_bitrate)
        form_layout.addRow(self.tr("Video quality:"), self.bitrate_combo)

        # Encoding preset selection
        self.preset_combo = QComboBox()
        self.preset_combo.addItems(self.ENCODING_PRESETS.keys())
        self.preset_combo.setCurrentText("Medio (medium) - Balance recomendado")
        form_layout.addRow(self.tr("Encoding preset:"), self.preset_combo)

        layout.addLayout(form_layout)

        # Progress section (initially hidden)
        self.progress_widget = QWidget()
        progress_layout = QVBoxLayout()
        self.progress_widget.setLayout(progress_layout)

        self.progress_label = QLabel(self.tr("Preparing export..."))
        progress_layout.addWidget(self.progress_label)

        self.progress_bar = QProgressBar()
        self.progress_bar.setRange(0, 100)
        self.progress_bar.setValue(0)
        # Add CSS for pulse effect when progress stalls
        # Note: Qt doesn't support CSS animations, so we'll use a timer-based approach
        self._pulse_alpha = 255
        self._pulse_timer = None
        self.progress_bar.setStyleSheet(
            """
            QProgressBar {
                border: 2px solid grey;
                border-radius: 5px;
                text-align: center;
                background-color: %s;
            }
            QProgressBar::chunk {
                background-color: qlineargradient(x1:0, y1:0, x2:1, y2:0,
                    stop:0 #4CAF50, stop:0.5 #45a049, stop:1 #4CAF50);
                border-radius: 3px;
            }
        """
            % get_color("background_secondary")
        )
        progress_layout.addWidget(self.progress_bar)

        self.progress_widget.setVisible(False)
        layout.addWidget(self.progress_widget)

        # Buttons
        self.button_box = QDialogButtonBox()
        self.export_button = self.button_box.addButton(
            self.tr("Export"), QDialogButtonBox.ButtonRole.AcceptRole
        )
        self.cancel_button = self.button_box.addButton(
            QDialogButtonBox.StandardButton.Cancel
        )
        self.cancel_button.setText(self.tr("Cancel"))

        self.export_button.clicked.connect(self._start_export)
        self.cancel_button.clicked.connect(self._on_cancel_clicked)

        layout.addWidget(self.button_box)

        # Set default output path
        self._set_default_output_path()

    def changeEvent(self, event: QEvent):
        """Handle language change events."""
        if event.type() == QEvent.Type.LanguageChange:
            self._retranslate_ui()
        super().changeEvent(event)

    def _retranslate_ui(self):
        """Retranslate UI elements when language changes."""
        self.setWindowTitle(self.tr("Export Karaoke Video"))
        self.output_path_edit.setPlaceholderText(
            self.tr("Select output location for video...")
        )
        self.progress_label.setText(self.tr("Preparing export..."))
        if hasattr(self, "export_button"):
            self.export_button.setText(self.tr("Export"))
        if hasattr(self, "cancel_button"):
            self.cancel_button.setText(self.tr("Cancel"))

    def _set_default_output_path(self):
        """Set default output path based on project."""
        if self.project_manager and self.project_manager.is_project_open:
            project_path = self.project_manager.get_project_path()
            if project_path:
                # Create output directory in project folder
                output_dir = project_path / "output"
                try:
                    output_dir.mkdir(exist_ok=True, parents=True)
                    logger.info(f"Output directory created/verified: {output_dir}")
                except Exception as e:
                    logger.warning(f"Could not create output directory: {e}")
                    # Use project directory as fallback
                    output_dir = project_path

                # Generate filename with timestamp to avoid overwriting
                from datetime import datetime

                project_name = self.project_manager.get_project_name() or "karaoke"
                timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
                output_file = output_dir / f"{project_name}_{timestamp}.mp4"

                self.output_path_edit.setText(str(output_file))
                logger.debug(f"Default output path set to: {output_file}")

    def _browse_output_path(self):
        """Open file dialog to select output path."""
        file_path, _ = QFileDialog.getSaveFileName(
            self,
            "Guardar Video Karaoke",
            self.output_path_edit.text() or "",
            "Video Files (*.mp4);;All Files (*.*)",
        )

        if file_path:
            # Ensure .mp4 extension
            if not file_path.endswith(".mp4"):
                file_path += ".mp4"
            self.output_path_edit.setText(file_path)

    def _start_export(self):
        """Start video export process."""
        # Validate inputs
        output_path = self.output_path_edit.text().strip()
        if not output_path:
            QMessageBox.warning(
                self,
                self.tr("Validation Error"),
                self.tr("Please select an output location for the video file."),
            )
            return

        if not self.media_file_path:
            QMessageBox.warning(
                self,
                self.tr("Validation Error"),
                self.tr("No media file loaded. Please load an audio or video file."),
            )
            return

        # Verify media file exists
        media_path = Path(self.media_file_path)
        if not media_path.exists():
            QMessageBox.warning(
                self,
                self.tr("Validation Error"),
                self.tr("Media file does not exist:") + "\n" + self.media_file_path,
            )
            return

        if not self.lyrics_model:
            QMessageBox.warning(
                self,
                self.tr("Validation Error"),
                self.tr("No lyrics model available."),
            )
            return

        # Check if there are positioned blocks
        positioned_blocks = self.lyrics_model.get_positioned_blocks()
        if not positioned_blocks:
            result = QMessageBox.question(
                self,
                self.tr("Validation Error"),
                self.tr("No synced blocks. Generate video without subtitles?"),
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            )
            if result != QMessageBox.StandardButton.Yes:
                return

        # Ensure output directory exists
        output_file_path = Path(output_path)
        output_dir = output_file_path.parent
        try:
            output_dir.mkdir(parents=True, exist_ok=True)
            logger.info(f"Output directory ensured: {output_dir}")
        except Exception as e:
            QMessageBox.critical(
                self,
                self.tr("Export Error"),
                self.tr("Could not create output directory:")
                + f"\n{output_dir}\n\n"
                + self.tr("Error:")
                + f" {e}",
            )
            return

        # Get export settings
        size_preset = self.size_combo.currentText()
        video_size = self.VIDEO_SIZE_PRESETS.get(size_preset)

        # Get FPS - use original if selected
        fps_preset = self.fps_combo.currentText()
        fps = self.FPS_PRESETS.get(fps_preset)  # Will be None if "Original"

        # Get bitrate - use original if selected
        bitrate_preset = self.bitrate_combo.currentText()
        video_bitrate = self.BITRATE_PRESETS.get(
            bitrate_preset
        )  # Will be None if "Original"

        preset_name = self.preset_combo.currentText()
        encoding_preset = self.ENCODING_PRESETS.get(preset_name, "medium")
        subtitle_timing_offset_seconds = 0.0
        subtitle_uppercase = False
        try:
            if self.project_manager and self.project_manager.is_project_open:
                data = self.project_manager.get_project_data() or {}
                cfg = data.get("subtitle_settings", {}) or {}
                if bool(cfg.get("advance_subtitles", False)):
                    subtitle_timing_offset_seconds = -1.5
                subtitle_uppercase = bool(cfg.get("uppercase_subtitles", False))
        except Exception:
            subtitle_timing_offset_seconds = 0.0
            subtitle_uppercase = False

        # Show progress UI
        self.progress_widget.setVisible(True)
        self.export_button.setEnabled(False)
        self.size_combo.setEnabled(False)
        self.fps_combo.setEnabled(False)
        self.bitrate_combo.setEnabled(False)
        self.preset_combo.setEnabled(False)
        self.output_path_edit.setEnabled(False)

        # Create video generator
        try:
            # Log export details
            logger.info("=" * 60)
            logger.info("STARTING VIDEO EXPORT")
            logger.info(f"Media file: {self.media_file_path}")
            logger.info(f"Output file: {output_path}")
            logger.info(f"Video size: {video_size}")
            logger.info(f"FPS: {fps}")
            logger.info(f"Video bitrate: {video_bitrate}")
            logger.info(f"Encoding preset: {encoding_preset}")
            logger.info(f"Total blocks: {self.lyrics_model.count()}")
            logger.info(f"Positioned blocks: {len(positioned_blocks)}")

            # Log first few blocks
            for i, block in enumerate(positioned_blocks[:5]):
                logger.info(
                    f"  Block {block.id}: '{block.text[:40]}' "
                    f"[{block.start_time:.2f} - {block.end_time:.2f}]"
                )
            if len(positioned_blocks) > 5:
                logger.info(f"  ... and {len(positioned_blocks) - 5} more blocks")

            logger.info(f"Global styles: {self.lyrics_model.global_styles}")
            logger.info("=" * 60)

            # Snapshot so export never touches a live UI model (or shared refs).
            export_model = self.lyrics_model.clone()
            video_generator = VideoGenerator(export_model)

            # Get project directory for ASS file generation
            project_dir = None
            if self.project_manager and self.project_manager.is_project_open:
                project_dir = self.project_manager.get_project_path()

            # Always (re)generate ASS in the worker (cache will skip if unchanged)
            ass_file_path = None

            # Create worker thread
            self.worker = VideoExportWorker(
                video_generator=video_generator,
                media_file_path=self.media_file_path,
                output_path=output_path,
                video_size=video_size,
                fps=fps,
                video_bitrate=video_bitrate,
                encoding_preset=encoding_preset,
                lyrics_model=export_model,
                project_dir=project_dir,
                ass_file_path=ass_file_path,
                subtitle_timing_offset_seconds=subtitle_timing_offset_seconds,
                subtitle_uppercase=subtitle_uppercase,
            )

            # Create progress manager for smooth progress updates
            # Estimate duration: ~30 seconds per minute of video (rough estimate)
            estimated_duration = None
            if self.media_file_path:
                try:
                    import os

                    from moviepy.editor import AudioFileClip, VideoFileClip

                    if os.path.exists(self.media_file_path):
                        try:
                            clip = VideoFileClip(self.media_file_path)
                            duration = clip.duration
                            clip.close()
                        except Exception as e:
                            logger.debug(
                                "Video duration probe failed, trying audio: %s", e
                            )
                            try:
                                clip = AudioFileClip(self.media_file_path)
                                duration = clip.duration
                                clip.close()
                            except Exception as e2:
                                logger.debug(
                                    "Audio duration probe failed: %s", e2
                                )
                                duration = None
                        if duration:
                            # Estimate: ~30 seconds per minute of video
                            estimated_duration = duration * 0.5  # 30 seconds per minute
                except ImportError:
                    pass
                except Exception as e:
                    logger.debug(f"Could not estimate duration: {e}")

            self.progress_manager = ProgressManager(
                progress_callback=self._on_progress_updated,
                estimated_duration=estimated_duration,
            )
            self.progress_manager.progress_updated.connect(self._on_progress_updated)
            self.progress_manager.start()

            # Connect signals
            self.worker.progress_updated.connect(self.progress_manager.update_progress)
            self.worker.export_finished.connect(self._on_export_finished)

            # Start export
            self.worker.start()

        except VideoGenerationError as e:
            QMessageBox.critical(
                self,
                self.tr("Export Error"),
                self.tr("Could not start export:") + f" {e}",
            )
            self._reset_ui()
        except Exception as e:
            QMessageBox.critical(
                self,
                self.tr("Unexpected Error"),
                self.tr("An unexpected error occurred:") + f" {e}",
            )
            self._reset_ui()

    def _on_progress_updated(self, progress: float, status: str):
        """Handle progress updates from worker thread or progress manager.

        Args:
            progress: Progress value from 0.0 to 1.0
            status: Status message string
        """
        progress_value = int(progress * 100)
        self.progress_bar.setValue(progress_value)
        self.progress_label.setText(status)

        # Add visual indicator when progress might be stalled
        # Check if progress manager thinks we're stalled
        if self.progress_manager:
            if (
                hasattr(self.progress_manager, "pulse_active")
                and self.progress_manager.pulse_active
            ):
                # Start pulse animation
                self._start_pulse_animation()
            else:
                # Stop pulse animation
                self._stop_pulse_animation()

    def _start_pulse_animation(self):
        """Start pulse animation effect on progress bar."""
        if self._pulse_timer is None:
            self._pulse_alpha = 255
            self._pulse_direction = -1
            self._pulse_timer = QTimer()
            self._pulse_timer.timeout.connect(self._update_pulse)
            self._pulse_timer.start(50)  # Update every 50ms for smooth animation

    def _stop_pulse_animation(self):
        """Stop pulse animation effect."""
        if self._pulse_timer:
            self._pulse_timer.stop()
            self._pulse_timer = None
            # Reset to normal color
            self.progress_bar.setStyleSheet(
                """
                QProgressBar {
                    border: 2px solid grey;
                    border-radius: 5px;
                    text-align: center;
                    background-color: %s;
                }
                QProgressBar::chunk {
                    background-color: qlineargradient(x1:0, y1:0, x2:1, y2:0,
                        stop:0 #4CAF50, stop:0.5 #45a049, stop:1 #4CAF50);
                    border-radius: 3px;
                }
            """
                % get_color("background_secondary")
            )

    def _update_pulse(self):
        """Update pulse animation alpha value."""
        # Pulse between 180 and 255 alpha (brightness)
        self._pulse_alpha += self._pulse_direction * 15
        if self._pulse_alpha <= 180:
            self._pulse_alpha = 180
            self._pulse_direction = 1
        elif self._pulse_alpha >= 255:
            self._pulse_alpha = 255
            self._pulse_direction = -1

        # Convert alpha to color intensity (0-255 range)
        intensity = int(self._pulse_alpha)
        # Create a pulsing blue gradient
        r1, g1, b1 = 33, 150, 243  # Base blue
        r2, g2, b2 = 25, 118, 210  # Darker blue

        # Adjust intensity
        factor = intensity / 255.0
        r1_adj = int(r1 * factor)
        g1_adj = int(g1 * factor)
        b1_adj = int(b1 * factor)
        r2_adj = int(r2 * factor)
        g2_adj = int(g2 * factor)
        b2_adj = int(b2 * factor)

        self.progress_bar.setStyleSheet(
            """
            QProgressBar {
                border: 2px solid grey;
                border-radius: 5px;
                text-align: center;
                background-color: %s;
            }
            QProgressBar::chunk {
                background-color: qlineargradient(x1:0, y1:0, x2:1, y2:0,
                    stop:0 rgb(%d, %d, %d), stop:0.5 rgb(%d, %d, %d), stop:1 rgb(%d, %d, %d));
                border-radius: 3px;
            }
        """
            % (
                get_color("background_secondary"),
                r1_adj,
                g1_adj,
                b1_adj,
                r2_adj,
                g2_adj,
                b2_adj,
                r1_adj,
                g1_adj,
                b1_adj,
            )
        )

    def _on_export_finished(self, success: bool, message: str):
        """Handle export completion.

        Args:
            success: True if export succeeded
            message: Status or error message
        """
        # Stop progress manager
        if self.progress_manager:
            self.progress_manager.finish(success, message)
            self.progress_manager = None

        # Stop pulse animation
        self._stop_pulse_animation()

        if success:
            output_path = self.output_path_edit.text()
            output_file = Path(output_path)

            # Verify file was actually created
            if output_file.exists():
                file_size = output_file.stat().st_size
                size_mb = file_size / (1024 * 1024)

                QMessageBox.information(
                    self,
                    self.tr("Export successful"),
                    f"{message}\n\n"
                    + self.tr("File saved at:")
                    + f"\n{output_path}\n\n"
                    + self.tr("Size:")
                    + f" {size_mb:.2f} MB",
                )
                logger.info(
                    f"Video exported successfully: {output_path} ({size_mb:.2f} MB)"
                )
            else:
                QMessageBox.warning(
                    self,
                    self.tr("Export Error"),
                    self.tr("Export completed but file not found at:")
                    + f"\n{output_path}",
                )
                logger.warning(f"Export completed but file not found: {output_path}")

            self.accept()
        else:
            QMessageBox.critical(
                self,
                self.tr("Export Error"),
                message,
            )
            logger.error(f"Export failed: {message}")
            self._reset_ui()

        if self.worker is not None:
            self.worker.deleteLater()
            self.worker = None

    def _reset_ui(self):
        """Reset UI to initial state."""
        # Stop progress manager if active
        if self.progress_manager:
            self.progress_manager.stop()
            self.progress_manager = None

        # Stop pulse animation
        self._stop_pulse_animation()

        self.progress_widget.setVisible(False)
        self.export_button.setEnabled(True)
        self.size_combo.setEnabled(True)
        self.fps_combo.setEnabled(True)
        self.bitrate_combo.setEnabled(True)
        self.preset_combo.setEnabled(True)
        self.output_path_edit.setEnabled(True)
        self.progress_bar.setValue(0)
        self.progress_label.setText(self.tr("Preparing export..."))

    def _on_cancel_clicked(self):
        """Handle cancel button click."""
        # If export is running, ask for confirmation
        if self.worker and self.worker.isRunning():
            result = QMessageBox.question(
                self,
                self.tr("Cancel Export"),
                self.tr("Are you sure you want to cancel the export in progress?"),
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            )
            if result == QMessageBox.StandardButton.Yes:
                self.worker.cancel()
                if not self.worker.wait(5000):
                    logger.warning("Worker thread did not finish within timeout")
                else:
                    self.worker.deleteLater()
                    self.worker = None
                self.reject()
        else:
            self.reject()

    def closeEvent(self, event):
        """Handle dialog close event."""
        # Don't allow closing while export is in progress
        if self.worker and self.worker.isRunning():
            event.ignore()
            result = QMessageBox.question(
                self,
                self.tr("Export in progress"),
                self.tr("Export is in progress. Do you want to cancel?"),
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            )
            if result == QMessageBox.StandardButton.Yes:
                self.worker.cancel()
                if not self.worker.wait(5000):
                    logger.warning("Export worker did not finish; keeping dialog open")
                    event.ignore()
                    return
                self.worker.deleteLater()
                self.worker = None
                event.accept()
            else:
                event.ignore()
        else:
            event.accept()
