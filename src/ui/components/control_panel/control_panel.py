"""Control panel component for the EasyKaraoke application."""

from pathlib import Path
from typing import Optional

from PyQt6.QtCore import QEvent, Qt, QThread, pyqtSignal
from PyQt6.QtWidgets import (
    QFileDialog,
    QLabel,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from src.ui.components.control_panel.manage_files_dialog import ManageFilesDialog
from src.ui.dialogs.manual_sync_info_dialog import ManualSyncInfoDialog
from src.utils.theme import get_color


class FileLoaderThread(QThread):
    """Worker thread for loading and processing media files without blocking UI."""

    # Signals
    file_processed = pyqtSignal(
        str, str, float, str
    )  # file_path, file_name, duration, size_str
    loading_failed = pyqtSignal(str, str)  # file_path, error_message
    progress_updated = pyqtSignal(str)  # status message

    def __init__(self, file_path: str, parent=None):
        """Initialize file loader thread.

        Args:
            file_path: Path to the file to load
        """
        super().__init__(parent)
        self.file_path = file_path
        self._cancelled = False

    def cancel(self):
        """Request cancellation of the loading process."""
        self._cancelled = True

    def run(self):
        """Load and process file in background thread."""
        try:
            if self._cancelled:
                return

            file_path_obj = Path(self.file_path)
            file_name = file_path_obj.name

            # Get file size
            from PyQt6.QtCore import QCoreApplication

            self.progress_updated.emit(
                QCoreApplication.translate(
                    "ControlPanel", "Obteniendo información del archivo..."
                )
            )
            try:
                file_size = file_path_obj.stat().st_size
                size_str = self._format_file_size(file_size)
            except OSError:
                size_str = "N/A"

            if self._cancelled:
                return

            # Get duration using MoviePy
            from PyQt6.QtCore import QCoreApplication

            self.progress_updated.emit(
                QCoreApplication.translate(
                    "ControlPanel", "Analizando duración del archivo..."
                )
            )
            duration = self._get_file_duration(self.file_path)

            if self._cancelled:
                return

            # Emit success signal
            self.file_processed.emit(
                self.file_path, file_name, duration or 0.0, size_str
            )

        except FileNotFoundError:
            from PyQt6.QtCore import QCoreApplication

            msg = (
                QCoreApplication.translate(
                    "ControlPanel",
                    "El archivo no se encontró:\n%1\n\nEl archivo puede haber sido movido o eliminado.",
                )
                % self.file_path
            )
            self.loading_failed.emit(self.file_path, msg)
        except PermissionError:
            from PyQt6.QtCore import QCoreApplication

            msg = (
                QCoreApplication.translate(
                    "ControlPanel",
                    "No tienes permisos para acceder al archivo:\n%1\n\nVerifica los permisos del archivo o ejecuta la aplicación con permisos de administrador.",
                )
                % self.file_path
            )
            self.loading_failed.emit(self.file_path, msg)
        except Exception as e:
            from PyQt6.QtCore import QCoreApplication

            msg = QCoreApplication.translate(
                "ControlPanel",
                "Error inesperado al cargar el archivo:\n%1\n\nArchivo: %2\n\nAsegúrate de que el archivo no esté corrupto y que sea un formato de audio o video válido.",
            ) % (str(e), self.file_path)
            self.loading_failed.emit(self.file_path, msg)

    def _get_file_duration(self, file_path: str) -> Optional[float]:
        """Get file duration in seconds using MoviePy."""
        if not MOVIEPY_AVAILABLE or VideoFileClip is None:
            return self._get_audio_duration_pydub(file_path)

        try:
            clip = VideoFileClip(file_path)
            duration = clip.duration
            clip.close()  # Release resources
            return duration
        except Exception:
            # Try alternative method with pydub for audio files
            return self._get_audio_duration_pydub(file_path)

    def _get_audio_duration_pydub(self, file_path: str) -> Optional[float]:
        """Get audio file duration using pydub as fallback."""
        if not PYDUB_AVAILABLE or AudioSegment is None:
            return None

        try:
            audio = AudioSegment.from_file(file_path)
            duration_seconds = (
                len(audio) / 1000.0
            )  # pydub returns duration in milliseconds
            return duration_seconds
        except Exception:
            return None

    def _format_file_size(self, size_bytes: int) -> str:
        """Format file size in bytes to human-readable format."""
        for unit in ["B", "KB", "MB", "GB"]:
            if size_bytes < 1024.0:
                return f"{size_bytes:.1f} {unit}"
            size_bytes /= 1024.0
        return f"{size_bytes:.1f} TB"


try:
    # MoviePy 2.x uses different import path
    from moviepy import VideoFileClip  # type: ignore

    MOVIEPY_AVAILABLE = True
except ImportError:
    # Fallback for older versions
    try:
        from moviepy.editor import VideoFileClip  # type: ignore

        MOVIEPY_AVAILABLE = True
    except ImportError:
        VideoFileClip = None
        MOVIEPY_AVAILABLE = False

try:
    from pydub import AudioSegment  # type: ignore

    PYDUB_AVAILABLE = True
except ImportError:
    AudioSegment = None  # type: ignore
    PYDUB_AVAILABLE = False


class ControlPanel(QWidget):
    """Control panel for loading media files."""

    # Signal emitted when a file is loaded
    file_loaded = pyqtSignal(str)  # Emits file path

    # Signal emitted when manual synchronization is requested
    manual_sync_requested = pyqtSignal()

    # Signal emitted when auto-sync (Whisper) is requested
    auto_sync_requested = pyqtSignal()

    # Signal emitted when export video is requested
    export_video_requested = pyqtSignal()

    # Signal emitted when generate preview is requested
    generate_preview_requested = pyqtSignal()

    # Signal emitted when calibrate positions is requested
    calibrate_positions_requested = pyqtSignal()

    # Signal emitted when settings dialog is requested
    subtitle_settings_requested = pyqtSignal()

    # Signal emitted when bulk apply styles dialog is requested
    bulk_apply_styles_requested = pyqtSignal()

    def __init__(self, parent=None, project_manager=None):
        """Initialize the control panel widget."""
        super().__init__(parent)
        self.project_manager = project_manager
        self.current_file_path: Optional[str] = None
        self.vocals_file_path: Optional[str] = None
        self.music_file_path: Optional[str] = None
        # Display info for the main file (rebuilt whenever any file changes)
        self._main_file_info: str = ""
        self._has_audio = False
        self._has_blocks = False
        self._file_loader_thread: Optional[FileLoaderThread] = None
        self._setup_ui()

    def _setup_ui(self):
        """Set up the UI."""
        layout = QVBoxLayout()
        self.setLayout(layout)

        # Manage files button
        self.load_button = QPushButton(self.tr("Manage Files"))
        self.load_button.clicked.connect(self._open_manage_files)
        self.load_button.setToolTip(
            self.tr(
                "Manage project media files:\n"
                "• Main file (video/audio) — used for preview and export\n"
                "• Vocals only — used for Auto-sync with Whisper\n"
                "• Music only — reserved for future use"
            )
        )
        layout.addWidget(self.load_button)

        # File information label
        self.info_label = QLabel(self.tr("No file loaded"))
        self.info_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.info_label.setWordWrap(True)
        self.info_label.setStyleSheet(
            f"color: {get_color('text_tertiary')}; padding: 10px;"
        )
        layout.addWidget(self.info_label)

        # Progress bar for file loading (initially hidden)
        self.progress_bar = QProgressBar()
        self.progress_bar.setRange(0, 0)  # Indeterminate progress
        self.progress_bar.setVisible(False)
        layout.addWidget(self.progress_bar)

        # Buttons order:
        # 1) Sincronización manual
        # 2) Auto-sync (Whisper)
        # 3) Configuración
        # 4) Aplicar estilos (masivo)
        # 5) Calibrar posiciones
        # 6) Generar Preview
        # 7) Exportar video

        # Manual sync button (initially hidden)
        self.manual_sync_button = QPushButton(self.tr("Manual Sync"))
        self.manual_sync_button.clicked.connect(self._on_manual_sync_clicked)
        self.manual_sync_button.setVisible(False)
        self.manual_sync_button.setToolTip(
            self.tr(
                "Manually synchronize lyrics with audio\n"
                "Press SPACE or click while listening to the audio\n"
                "to mark the start of each lyrics block"
            )
        )
        layout.addWidget(self.manual_sync_button)

        # Auto-sync button (Whisper, initially hidden)
        self.auto_sync_button = QPushButton(self.tr("Auto-sync"))
        self.auto_sync_button.clicked.connect(self._on_auto_sync_clicked)
        self.auto_sync_button.setVisible(False)
        self.auto_sync_button.setToolTip(
            self.tr(
                "Automatically synchronize lyrics with audio using Whisper.\n"
                "Requires blocks with text and a loaded audio/video file.\n"
                "You can refine the result with Manual Sync.\n"
                "Cancel discards the result when Whisper finishes "
                "(cannot interrupt transcription mid-run)."
            )
        )
        layout.addWidget(self.auto_sync_button)

        # Settings button (subtitle configuration)
        self.subtitle_settings_button = QPushButton(self.tr("Settings"))
        self.subtitle_settings_button.clicked.connect(
            self._on_subtitle_settings_clicked
        )
        self.subtitle_settings_button.setVisible(False)
        self.subtitle_settings_button.setToolTip(
            self.tr(
                "Configuración de subtítulos (afecta preview y exportación)\n"
                "- Adelantar aparición\n"
                "- Convertir a MAYÚSCULAS"
            )
        )
        layout.addWidget(self.subtitle_settings_button)

        # Bulk apply styles button (initially hidden)
        self.bulk_apply_styles_button = QPushButton(self.tr("Apply Styles"))
        self.bulk_apply_styles_button.clicked.connect(
            self._on_bulk_apply_styles_clicked
        )
        self.bulk_apply_styles_button.setVisible(False)
        self.bulk_apply_styles_button.setToolTip(
            self.tr(
                "Aplicar cambios de estilo de forma masiva a todos los bloques en modo Individual.\n"
                "Cada opción tiene su propio botón 'Aplicar'."
            )
        )
        layout.addWidget(self.bulk_apply_styles_button)

        # Calibrate positions button (initially hidden)
        self.calibrate_positions_button = QPushButton(self.tr("Calibrate Positions"))
        self.calibrate_positions_button.clicked.connect(
            self._on_calibrate_positions_clicked
        )
        self.calibrate_positions_button.setVisible(False)
        self.calibrate_positions_button.setToolTip(
            self.tr(
                "Asignar posiciones alternadas a todos los bloques (Bottom/Center)\n"
                "sin cambiar el texto ni los timings."
            )
        )
        layout.addWidget(self.calibrate_positions_button)

        # Generate preview button (initially hidden)
        self.generate_preview_button = QPushButton(self.tr("Generate Preview"))
        self.generate_preview_button.clicked.connect(self._on_generate_preview_clicked)
        self.generate_preview_button.setVisible(False)
        self.generate_preview_button.setToolTip(
            self.tr(
                "Generate a preview video with current styles and subtitles\n"
                "The preview will be shown in the video preview panel"
            )
        )
        layout.addWidget(self.generate_preview_button)

        # Export video button (initially hidden)
        self.export_video_button = QPushButton(self.tr("Export Video"))
        self.export_video_button.setProperty("primary", True)
        self.export_video_button.clicked.connect(self._on_export_video_clicked)
        self.export_video_button.setVisible(False)
        self.export_video_button.setToolTip(
            self.tr(
                "Generate the final karaoke video with styled subtitles\n"
                "You can choose resolution, quality and output format\n"
                "The process may take several minutes depending on the video"
            )
        )
        layout.addWidget(self.export_video_button)

        # Add stretch to push content to top
        layout.addStretch()

    def _open_manage_files(self):
        """Open the Manage Files dialog and handle any changes."""
        dialog = ManageFilesDialog(
            self,
            main_file=self.current_file_path,
            vocals_file=self.vocals_file_path,
            music_file=self.music_file_path,
        )
        if dialog.exec() != ManageFilesDialog.DialogCode.Accepted:
            return

        new_main = dialog.get_main_file()
        new_vocals = dialog.get_vocals_file()
        new_music = dialog.get_music_file()

        # Handle vocals / music changes (simple path storage, no heavy load needed)
        extra_changed = False
        if new_vocals != self.vocals_file_path:
            self.vocals_file_path = new_vocals
            extra_changed = True
        if new_music != self.music_file_path:
            self.music_file_path = new_music
            extra_changed = True
        if extra_changed:
            self._save_extra_files_to_project()
            self._refresh_info_label()

        # Handle main file change (needs FileLoaderThread for duration/size)
        main_changed = new_main != self.current_file_path
        if main_changed and new_main:
            validation_error = self._validate_file(new_main)
            if validation_error:
                QMessageBox.warning(
                    self,
                    self.tr("Validation Error"),
                    self.tr("Cannot load file:") + "\n\n" + validation_error,
                )
                return
            self._start_loading_file(new_main)

    def _start_loading_file(self, file_path: str):
        """Cancel any running loader and start FileLoaderThread for file_path."""
        if self._file_loader_thread and self._file_loader_thread.isRunning():
            self._file_loader_thread.cancel()
            self._file_loader_thread.wait(1000)

        self.progress_bar.setVisible(True)
        self.progress_bar.setRange(0, 0)
        self.info_label.setText(self.tr("Loading file..."))
        self.info_label.setStyleSheet(f"color: {get_color('alert_info')}; padding: 10px;")
        self.load_button.setEnabled(False)

        self._file_loader_thread = FileLoaderThread(file_path)
        self._file_loader_thread.file_processed.connect(self._on_file_loaded)
        self._file_loader_thread.loading_failed.connect(self._on_file_load_failed)
        self._file_loader_thread.progress_updated.connect(self._on_loading_progress)
        self._file_loader_thread.finished.connect(self._on_loader_finished)
        self._file_loader_thread.start()

    def _save_extra_files_to_project(self):
        """Persist vocals_file and music_file paths in project data."""
        if not self.project_manager or not self.project_manager.is_project_open:
            return
        project_path = self.project_manager.get_project_path()
        update = {}
        for key, path in [
            ("vocals_file", self.vocals_file_path),
            ("music_file", self.music_file_path),
        ]:
            if path:
                if project_path:
                    try:
                        update[key] = str(Path(path).relative_to(project_path))
                    except ValueError:
                        update[key] = path
                else:
                    update[key] = path
            else:
                update[key] = None
        self.project_manager.update_project_data(update)

    def _refresh_info_label(self):
        """Rebuild the file info label from stored main file info + extra files."""
        lines = []
        if self._main_file_info:
            lines.append(self._main_file_info)
        if self.vocals_file_path:
            name = Path(self.vocals_file_path).name
            lines.append(f"<b>{self.tr('Vocales:')}</b> {name}")
        if self.music_file_path:
            name = Path(self.music_file_path).name
            lines.append(f"<b>{self.tr('Música:')}</b> {name}")
        if lines:
            self.info_label.setText("<br>".join(lines))
            self.info_label.setStyleSheet(
                f"color: {get_color('text_primary')}; padding: 10px;"
            )

    def _validate_file(self, file_path: str) -> Optional[str]:
        """
        Validate a file before loading.

        Args:
            file_path: Path to the file to validate

        Returns:
            Error message if validation fails, None if valid
        """
        file_path_obj = Path(file_path)

        # Check if file exists
        if not file_path_obj.exists():
            return self.tr("File not found:") + "\n" + file_path

        # Check if it's a file (not a directory)
        if not file_path_obj.is_file():
            return self.tr("The path is not a file:") + "\n" + file_path

        # Check file size (max 2GB)
        try:
            file_size = file_path_obj.stat().st_size
            max_size = 2 * 1024 * 1024 * 1024  # 2GB
            if file_size > max_size:
                size_mb = file_size / (1024 * 1024)
                return self.tr("File too large (%1 MB). Maximum size is 2 GB.").replace(
                    "%1", f"{size_mb:.1f}"
                )
            if file_size == 0:
                return self.tr("File is empty (0 bytes).")
        except OSError as e:
            return self.tr("Cannot access file:") + "\n" + str(e)

        # Check file extension
        valid_extensions = {
            ".mp3",
            ".wav",
            ".m4a",
            ".aac",
            ".ogg",
            ".flac",  # Audio
            ".mp4",
            ".avi",
            ".mkv",
            ".mov",
            ".wmv",
            ".flv",
            ".webm",  # Video
        }
        file_ext = file_path_obj.suffix.lower()
        if file_ext not in valid_extensions:
            return (
                self.tr("Unsupported format: %1").replace("%1", file_ext)
                + "\n\n"
                + self.tr(
                    "Supported: Audio: MP3, WAV, M4A, AAC, OGG, FLAC. Video: MP4, AVI, MKV, MOV, WMV, FLV, WEBM"
                )
            )

        # Check if file is readable
        try:
            with open(file_path, "rb") as f:
                f.read(1)  # Try to read first byte
        except PermissionError:
            return self.tr("No permission to read file:") + "\n" + file_path
        except Exception as e:
            return self.tr("Error reading file:") + "\n" + str(e)

        return None  # File is valid

    def _on_file_loaded(
        self, file_path: str, file_name: str, duration: float, size_str: str
    ):
        """Handle successful file loading from thread."""
        self.current_file_path = file_path

        # Format duration
        duration_str = self._format_duration(duration) if duration else "N/A"

        # Store main file display info and rebuild label (includes vocals/music)
        self._main_file_info = (
            f"<b>{self.tr('File:')}</b> {file_name}<br>"
            f"<b>{self.tr('Duration:')}</b> {duration_str}<br>"
            f"<b>{self.tr('Size:')}</b> {size_str}"
        )
        self._refresh_info_label()

        # Update project data if project manager is available
        # Only update if the media_file path has actually changed
        if self.project_manager and self.project_manager.is_project_open:
            # Get current media_file from project
            project_data = self.project_manager.get_project_data()
            current_media_file = (
                project_data.get("media_file") if project_data else None
            )

            # Save relative path to project
            project_path = self.project_manager.get_project_path()
            if project_path:
                try:
                    relative_path = Path(file_path).relative_to(project_path)
                    new_media_file = str(relative_path)
                except ValueError:
                    # File is outside project directory, use absolute path
                    relative_path = Path(file_path)
                    new_media_file = str(relative_path)
            else:
                relative_path = Path(file_path)
                new_media_file = str(relative_path)

            # Check if the path has actually changed
            # Compare both the stored path and resolve it to the actual file path
            path_changed = True
            if current_media_file:
                # Try to resolve current path to see if it points to the same file
                try:
                    if project_path:
                        # Try relative path first
                        current_resolved = project_path / current_media_file
                        if not current_resolved.exists():
                            # Try absolute path
                            current_resolved = Path(current_media_file)
                    else:
                        current_resolved = Path(current_media_file)

                    # Compare resolved paths
                    if current_resolved.exists() and Path(file_path).exists():
                        # Use resolve() to normalize paths for comparison
                        if current_resolved.resolve() == Path(file_path).resolve():
                            path_changed = False
                except (ValueError, OSError):
                    # If we can't resolve, compare strings
                    if current_media_file == new_media_file:
                        path_changed = False
            else:
                # No current media file, so it's a change
                path_changed = True

            # Only update if the path has changed
            if path_changed:
                self.project_manager.update_project_data({"media_file": new_media_file})

        # Mark that we have audio loaded
        self._has_audio = True
        self._update_manual_sync_button_visibility()

        # Emit signal for other components
        self.file_loaded.emit(file_path)

    def _on_file_load_failed(self, file_path: str, error_message: str):
        """Handle file loading failure from thread."""
        self._show_file_error(error_message)

    def _on_loading_progress(self, status_message: str):
        """Handle progress updates during file loading."""
        self.info_label.setText(f"{self.tr('Cargando archivo...')}\n{status_message}")
        self.info_label.setStyleSheet(
            f"color: {get_color('alert_info')}; padding: 10px;"
        )

    def _on_loader_finished(self):
        """Handle file loader thread completion."""
        # Hide progress bar
        self.progress_bar.setVisible(False)
        self.load_button.setEnabled(True)

    def _show_file_error(self, error_message: str):
        """Show file error message in UI and optionally in message box."""
        self.info_label.setText(
            f"<b style='color: red;'>{self.tr('Error')}:</b><br>{error_message}"
        )
        self.info_label.setStyleSheet(
            f"color: {get_color('alert_error')}; padding: 10px;"
        )
        self._has_audio = False
        self._update_manual_sync_button_visibility()
        QMessageBox.critical(self, self.tr("Error al Cargar Archivo"), error_message)

    def _format_duration(self, seconds: float) -> str:
        """Format duration in seconds to MM:SS format."""
        minutes = int(seconds // 60)
        secs = int(seconds % 60)
        return f"{minutes:02d}:{secs:02d}"

    def _format_file_size(self, size_bytes: int) -> str:
        """Format file size in bytes to human-readable format."""
        for unit in ["B", "KB", "MB", "GB"]:
            if size_bytes < 1024.0:
                return f"{size_bytes:.1f} {unit}"
            size_bytes /= 1024.0
        return f"{size_bytes:.1f} TB"

    def set_project_state(self, has_project: bool):
        """Update widget state based on project status."""
        # Cancel any ongoing file loading
        if self._file_loader_thread and self._file_loader_thread.isRunning():
            self._file_loader_thread.cancel()
            self._file_loader_thread.wait(1000)

        self.load_button.setEnabled(has_project)
        if not has_project:
            self.info_label.setText(self.tr("Open a project to begin"))
            self.info_label.setStyleSheet("color: gray; padding: 10px;")
            self.progress_bar.setVisible(False)
            self.current_file_path = None
            self.vocals_file_path = None
            self.music_file_path = None
            self._main_file_info = ""
            self._has_audio = False
            self._has_blocks = False
            self._update_manual_sync_button_visibility()
        else:
            # Try to load media file from project if it exists
            self._load_file_from_project()

    def _load_file_from_project(self):
        """Load media file (and extra files) from project data if they exist."""
        if not self.project_manager or not self.project_manager.is_project_open:
            return

        project_data = self.project_manager.get_project_data()
        if not project_data:
            return

        project_path = self.project_manager.get_project_path()

        # Restore extra file paths (vocals, music) — no heavy load needed
        for attr, key in [("vocals_file_path", "vocals_file"), ("music_file_path", "music_file")]:
            stored = project_data.get(key)
            resolved = None
            if stored:
                if project_path:
                    candidate = project_path / stored
                    if candidate.exists():
                        resolved = str(candidate)
                if not resolved and Path(stored).exists():
                    resolved = stored
            setattr(self, attr, resolved)

        # Load main file
        media_file = project_data.get("media_file")
        if not media_file:
            return

        file_path = None
        if project_path:
            candidate = project_path / media_file
            if candidate.exists():
                file_path = str(candidate)
        if not file_path and Path(media_file).exists():
            file_path = media_file

        if file_path:
            self.info_label.setText(self.tr("Loading project file..."))
            self.info_label.setStyleSheet(
                f"color: {get_color('alert_info')}; padding: 10px;"
            )
            self._start_loading_file(file_path)

    def get_current_file_path(self) -> Optional[str]:
        """Get the path of the main (video/audio) file."""
        return self.current_file_path

    def get_vocals_file_path(self) -> Optional[str]:
        """Get the path of the vocals-only file, if set."""
        return self.vocals_file_path

    def get_music_file_path(self) -> Optional[str]:
        """Get the path of the music-only file, if set."""
        return self.music_file_path

    def set_has_blocks(self, has_blocks: bool):
        """Update whether blocks have been parsed.

        Args:
            has_blocks: True if lyrics have been parsed into blocks
        """
        self._has_blocks = has_blocks
        self._update_manual_sync_button_visibility()

    def _update_manual_sync_button_visibility(self):
        """Update visibility of manual sync button based on current state."""
        # Button should be visible only when:
        # 1. Project is open
        # 2. Audio is loaded
        # 3. Blocks have been parsed
        has_project = self.project_manager and self.project_manager.is_project_open
        should_show = has_project and self._has_audio and self._has_blocks
        self.manual_sync_button.setVisible(should_show)
        if hasattr(self, "auto_sync_button"):
            self.auto_sync_button.setVisible(should_show)

        # Generate preview / calibrate / export video buttons have same requirements
        self.generate_preview_button.setVisible(should_show)
        if hasattr(self, "calibrate_positions_button"):
            self.calibrate_positions_button.setVisible(should_show)
        if hasattr(self, "subtitle_settings_button"):
            self.subtitle_settings_button.setVisible(should_show)
        if hasattr(self, "bulk_apply_styles_button"):
            self.bulk_apply_styles_button.setVisible(should_show)
        self.export_video_button.setVisible(should_show)

    def changeEvent(self, event: QEvent):
        """Handle language change events."""
        if event.type() == QEvent.Type.LanguageChange:
            self._retranslate_ui()
        super().changeEvent(event)

    def _retranslate_ui(self):
        """Retranslate UI elements when language changes."""
        # Update buttons
        self.load_button.setText(self.tr("Manage Files"))
        self.load_button.setToolTip(
            self.tr(
                "Manage project media files:\n"
                "• Main file (video/audio) — used for preview and export\n"
                "• Vocals only — used for Auto-sync with Whisper\n"
                "• Music only — reserved for future use"
            )
        )
        if hasattr(self, "manual_sync_button"):
            self.manual_sync_button.setText(self.tr("Manual Sync"))
            self.manual_sync_button.setToolTip(
                self.tr(
                    "Manually synchronize lyrics with audio\n"
                    "Press SPACE or click while listening to the audio\n"
                    "to mark the start of each lyrics block"
                )
            )
        if hasattr(self, "auto_sync_button"):
            self.auto_sync_button.setText(self.tr("Auto-sync"))
            self.auto_sync_button.setToolTip(
                self.tr(
                    "Automatically synchronize lyrics with audio using Whisper.\n"
                    "Requires blocks with text and a loaded audio/video file.\n"
                    "You can refine the result with Manual Sync.\n"
                    "Cancel discards the result when Whisper finishes "
                    "(transcription cannot be interrupted mid-run)."
                )
            )
        if hasattr(self, "generate_preview_button"):
            self.generate_preview_button.setText(self.tr("Generate Preview"))
            self.generate_preview_button.setToolTip(
                self.tr(
                    "Generate a preview video with current styles and subtitles\n"
                    "The preview will be shown in the video preview panel"
                )
            )
        if hasattr(self, "calibrate_positions_button"):
            self.calibrate_positions_button.setText(self.tr("Calibrate Positions"))
            self.calibrate_positions_button.setToolTip(
                self.tr(
                    "Asignar posiciones alternadas a todos los bloques (Bottom/Center)\n"
                    "sin cambiar el texto ni los timings."
                )
            )
        if hasattr(self, "subtitle_settings_button"):
            self.subtitle_settings_button.setText(self.tr("Settings"))
            self.subtitle_settings_button.setToolTip(
                self.tr(
                    "Configuración de subtítulos (afecta preview y exportación)\n"
                    "- Adelantar aparición\n"
                    "- Convertir a MAYÚSCULAS"
                )
            )
        if hasattr(self, "bulk_apply_styles_button"):
            self.bulk_apply_styles_button.setText(self.tr("Apply Styles"))
            self.bulk_apply_styles_button.setToolTip(
                self.tr(
                    "Aplicar cambios de estilo de forma masiva a todos los bloques en modo Individual.\n"
                    "Cada opción tiene su propio botón 'Aplicar'."
                )
            )
        if hasattr(self, "export_video_button"):
            self.export_video_button.setText(self.tr("Export Video"))
            self.export_video_button.setToolTip(
                self.tr(
                    "Generate the final karaoke video with styled subtitles\n"
                    "You can choose resolution, quality and output format\n"
                    "The process may take several minutes depending on the video"
                )
            )
        # Update speed label - find it in the layout
        # Update info label if it's showing default text
        current_text = self.info_label.text()
        if current_text in ["No hay archivo cargado", "No file loaded"]:
            self.info_label.setText(self.tr("No file loaded"))
        elif current_text in [
            "Abre un proyecto para comenzar",
            "Open a project to begin",
        ]:
            self.info_label.setText(self.tr("Open a project to begin"))
        elif current_text in ["Cargando archivo...", "Loading file..."]:
            self.info_label.setText(self.tr("Loading file..."))
        elif current_text in [
            "Cargando archivo del proyecto...",
            "Loading project file...",
        ]:
            self.info_label.setText(self.tr("Loading project file..."))

    def _on_manual_sync_clicked(self):
        """Handle manual sync button click."""
        # Show info dialog
        dialog = ManualSyncInfoDialog(self)
        result = dialog.exec()

        if result == dialog.DialogCode.Accepted:
            # User clicked "Comenzar" - emit signal to start manual sync
            self.manual_sync_requested.emit()

    def _on_auto_sync_clicked(self):
        """Handle auto-sync button click; emit signal for main window to run Whisper."""
        self.auto_sync_requested.emit()

    def _on_generate_preview_clicked(self):
        """Handle generate preview button click."""
        # Emit signal to request preview generation
        self.generate_preview_requested.emit()

    def _on_calibrate_positions_clicked(self):
        """Handle calibrate positions button click with confirmation."""
        msg = (
            self.tr("This will recalibrate the position of ALL blocks.")
            + "\n\n"
            + self.tr("What it will do:")
            + "\n"
            + "- "
            + self.tr("Change all blocks to Individual style")
            + "\n"
            + "- "
            + self.tr(
                "Assign alternating position: Bottom / Center / Bottom / Center ..."
            )
            + "\n"
            + "- "
            + self.tr("Only position is modified (text and timings unchanged)")
            + "\n\n"
            + self.tr("Note: Custom per-block positions will be replaced.")
            + "\n\n"
            + self.tr("Do you want to continue?")
        )
        result = QMessageBox.question(
            self,
            self.tr("Calibrate Positions"),
            msg,
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if result == QMessageBox.StandardButton.Yes:
            self.calibrate_positions_requested.emit()

    def _on_subtitle_settings_clicked(self):
        """Open subtitle settings dialog (handled by MainWindow)."""
        self.subtitle_settings_requested.emit()

    def _on_bulk_apply_styles_clicked(self):
        """Open bulk apply styles dialog (handled by MainWindow)."""
        self.bulk_apply_styles_requested.emit()

    def _on_export_video_clicked(self):
        """Handle export video button click."""
        # Emit signal to request video export
        self.export_video_requested.emit()
