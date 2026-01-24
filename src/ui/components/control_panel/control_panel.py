"""Control panel component for the EasyKaraoke application."""

import logging
from pathlib import Path
from typing import Optional

# Configure logging
logger = logging.getLogger(__name__)

from PySide6.QtCore import QEvent, Qt, QThread, Signal
from PySide6.QtWidgets import (
    QComboBox,
    QFileDialog,
    QHBoxLayout,
    QLabel,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from src.ui.dialogs.manual_sync_info_dialog import ManualSyncInfoDialog


class FileLoaderThread(QThread):
    """Worker thread for loading and processing media files without blocking UI."""

    # Signals
    file_processed = Signal(
        str, str, float, str
    )  # file_path, file_name, duration, size_str
    loading_failed = Signal(str, str)  # file_path, error_message
    progress_updated = Signal(str)  # status message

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
        self._cancelled = True

    def run(self):
        """Load and process file in background thread."""
        try:
            if self._cancelled:
                return

            file_path_obj = Path(self.file_path)
            file_name = file_path_obj.name

            # Get file size
            from PySide6.QtCore import QCoreApplication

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

            # Get duration with aggressive timeout
            from PySide6.QtCore import QCoreApplication

            self.progress_updated.emit(
                QCoreApplication.translate(
                    "ControlPanel", "Analizando duración del archivo..."
                )
            )
            duration = self._get_file_duration_fast(self.file_path)

            if self._cancelled:
                return

            # Emit success signal
            self.file_processed.emit(
                self.file_path, file_name, duration or 0.0, size_str
            )

        except FileNotFoundError:
            from PySide6.QtCore import QCoreApplication

            msg = (
                QCoreApplication.translate(
                    "ControlPanel",
                    "El archivo no se encontró:\n%1\n\nEl archivo puede haber sido movido o eliminado.",
                )
                % self.file_path
            )
            self.loading_failed.emit(self.file_path, msg)
        except PermissionError:
            from PySide6.QtCore import QCoreApplication

            msg = (
                QCoreApplication.translate(
                    "ControlPanel",
                    "No tienes permisos para acceder al archivo:\n%1\n\nVerifica los permisos del archivo o ejecuta la aplicación con permisos de administrador.",
                )
                % self.file_path
            )
            self.loading_failed.emit(self.file_path, msg)
        except Exception as e:
            from PySide6.QtCore import QCoreApplication

            msg = QCoreApplication.translate(
                "ControlPanel",
                "Error inesperado al cargar el archivo:\n%1\n\nArchivo: %2\n\nAsegúrate de que el archivo no esté corrupto y que sea un formato de audio o video válido.",
            ) % (str(e), self.file_path)
            self.loading_failed.emit(self.file_path, msg)

    def _get_file_duration_fast(self, file_path: str) -> Optional[float]:
        """Get file duration with aggressive timeout and fast fallback."""
        if self._cancelled:
            return None

        try:
            from src.utils.media_utils import get_duration_fast

            duration = get_duration_fast(file_path)
            if duration and duration > 0:
                return duration
        except Exception:
            pass

        if self._cancelled:
            return None

        # Quick fallback to pydub for audio files
        return self._get_audio_duration_pydub(file_path)

    def _get_file_duration(self, file_path: str) -> Optional[float]:
        """Get file duration in seconds using FFprobe."""
        try:
            from src.utils.media_utils import get_duration

            duration = get_duration(file_path)
            if duration > 0:
                return duration
        except Exception as e:
            logger.warning(f"Error getting duration with FFprobe: {e}")

        # Fallback to pydub for audio files if FFprobe fails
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


# MoviePy imports removed - now using media_utils with FFprobe

try:
    from pydub import AudioSegment  # type: ignore

    PYDUB_AVAILABLE = True
except ImportError:
    AudioSegment = None  # type: ignore
    PYDUB_AVAILABLE = False


class ControlPanel(QWidget):
    """Control panel for loading media files."""

    # Signal emitted when a file is loaded
    file_loaded = Signal(str)  # Emits file path
    # Signal emitted when a file is loaded with duration info
    file_loaded_with_duration = Signal(str, float)  # Emits file path and duration

    # Signal emitted when manual synchronization is requested
    manual_sync_requested = Signal()

    # Signal emitted when export video is requested
    export_video_requested = Signal()

    # Signal emitted when preview generation is requested
    preview_generation_requested = Signal()

    # Signal emitted when playback speed changes
    playback_speed_changed = Signal(float)  # Emits speed multiplier

    def __init__(self, parent=None, project_manager=None):
        """Initialize the control panel widget."""
        super().__init__(parent)
        self.project_manager = project_manager
        self.current_file_path: Optional[str] = None
        self._has_audio = False
        self._has_blocks = False
        self._file_loader_thread: Optional[FileLoaderThread] = None
        self._project_file_path: Optional[str] = None
        self._setup_ui()

    def _setup_ui(self):
        """Set up the UI."""
        layout = QVBoxLayout()
        self.setLayout(layout)

        # Load file button
        self.load_button = QPushButton(self.tr("Load File"))
        self.load_button.clicked.connect(self._load_file)
        self.load_button.setToolTip(
            self.tr(
                "Load an audio file (MP3, WAV, M4A) or video file (MP4, AVI, MKV)\n"
                "to start creating your karaoke"
            )
        )
        layout.addWidget(self.load_button)

        # Generate preview button (initially hidden)
        self.generate_preview_button = QPushButton(self.tr("🎬 Generate Preview"))
        self.generate_preview_button.clicked.connect(self._on_generate_preview_clicked)
        self.generate_preview_button.setVisible(False)
        self.generate_preview_button.setToolTip(
            self.tr("Generate a preview video with lyrics overlay")
        )
        self.generate_preview_button.setStyleSheet(
            """
            QPushButton {
                background-color: #2196F3;
                color: white;
                padding: 8px 16px;
                border-radius: 4px;
                font-weight: bold;
            }
            QPushButton:hover {
                background-color: #1976D2;
            }
            QPushButton:pressed {
                background-color: #0D47A1;
            }
            """
        )
        layout.addWidget(self.generate_preview_button)

        # File information label
        self.info_label = QLabel(self.tr("No file loaded"))
        self.info_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.info_label.setWordWrap(True)
        self.info_label.setStyleSheet("color: gray; padding: 10px;")
        layout.addWidget(self.info_label)

        # Progress bar for file loading (initially hidden)
        self.progress_bar = QProgressBar()
        self.progress_bar.setRange(0, 0)  # Indeterminate progress
        self.progress_bar.setVisible(False)
        layout.addWidget(self.progress_bar)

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

        # Playback speed control
        speed_layout = QHBoxLayout()
        speed_label = QLabel(self.tr("Speed:"))
        speed_label.setStyleSheet("color: black; font-weight: bold;")
        speed_layout.addWidget(speed_label)

        self.speed_combo = QComboBox()
        self.speed_combo.addItem("0.5x", 0.5)
        self.speed_combo.addItem("0.75x", 0.75)
        self.speed_combo.addItem(self.tr("1x (Normal)"), 1.0)
        self.speed_combo.addItem("1.25x", 1.25)
        self.speed_combo.addItem("1.5x", 1.5)
        self.speed_combo.addItem("2x", 2.0)
        self.speed_combo.setCurrentIndex(2)  # Default to 1x
        self.speed_combo.currentIndexChanged.connect(self._on_speed_changed)
        self.speed_combo.setToolTip(
            self.tr("Change playback speed to adjust timings with more precision")
        )
        speed_layout.addWidget(self.speed_combo)
        layout.addLayout(speed_layout)

        # Add stretch to push content to top
        layout.addStretch()

    def _load_file(self):
        """Load file - either from project or via file dialog."""
        # If we have a project file available, load it directly
        if hasattr(self, "_project_file_path") and self._project_file_path:
            file_path = self._project_file_path
            self._project_file_path = None  # Clear after use

            # Reset button text
            self.load_button.setText(self.tr("🎵 Load Audio/Video"))

            # Load the project file
            self._load_file_async(file_path)
            return

        # Otherwise, open file dialog to select audio/video file
        # File filters for audio and video formats
        filters = (
            "Media Files (*.mp3 *.wav *.m4a *.mp4 *.avi *.mkv);;"
            "Audio Files (*.mp3 *.wav *.m4a);;"
            "Video Files (*.mp4 *.avi *.mkv);;"
            "All Files (*.*)"
        )

        file_path, _ = QFileDialog.getOpenFileName(
            self, "Seleccionar Archivo de Audio/Video", "", filters
        )

        if not file_path:
            return  # User cancelled

        # Load the selected file
        self._load_file_async(file_path)

    def _load_file_async(self, file_path: str):
        """Load a file asynchronously."""
        # Validate file before processing
        validation_error = self._validate_file(file_path)
        if validation_error:
            QMessageBox.warning(
                self,
                "Error de Validación",
                f"No se puede cargar el archivo:\n\n{validation_error}",
            )
            return

        # Cancel any ongoing file loading
        if self._file_loader_thread and self._file_loader_thread.isRunning():
            self._file_loader_thread.cancel()
            self._file_loader_thread.wait(1000)  # Wait up to 1 second

        # Show progress bar
        self.progress_bar.setVisible(True)
        self.progress_bar.setRange(0, 0)  # Indeterminate
        self.info_label.setText(self.tr("Loading file..."))
        self.info_label.setStyleSheet("color: blue; padding: 10px;")
        self.load_button.setEnabled(False)

        # Create and start file loader thread
        self._file_loader_thread = FileLoaderThread(file_path)
        self._file_loader_thread.file_processed.connect(self._on_file_loaded)
        self._file_loader_thread.loading_failed.connect(self._on_file_load_failed)
        self._file_loader_thread.progress_updated.connect(self._on_loading_progress)
        self._file_loader_thread.finished.connect(self._on_loader_finished)
        self._file_loader_thread.start()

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
            return f"El archivo no existe:\n{file_path}"

        # Check if it's a file (not a directory)
        if not file_path_obj.is_file():
            return f"La ruta especificada no es un archivo:\n{file_path}"

        # Check file size (max 2GB)
        try:
            file_size = file_path_obj.stat().st_size
            max_size = 2 * 1024 * 1024 * 1024  # 2GB
            if file_size > max_size:
                size_mb = file_size / (1024 * 1024)
                return (
                    f"El archivo es demasiado grande ({size_mb:.1f} MB).\n"
                    f"El tamaño máximo permitido es 2 GB."
                )
            if file_size == 0:
                return "El archivo está vacío (0 bytes)."
        except OSError as e:
            return f"No se puede acceder al archivo:\n{str(e)}"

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
                f"Formato de archivo no soportado: {file_ext}\n\n"
                f"Formatos soportados:\n"
                f"Audio: MP3, WAV, M4A, AAC, OGG, FLAC\n"
                f"Video: MP4, AVI, MKV, MOV, WMV, FLV, WEBM"
            )

        # Check if file is readable
        try:
            with open(file_path, "rb") as f:
                f.read(1)  # Try to read first byte
        except PermissionError:
            return f"No tienes permisos para leer el archivo:\n{file_path}"
        except Exception as e:
            return f"Error al leer el archivo:\n{str(e)}"

        return None  # File is valid

    def _on_file_loaded(
        self, file_path: str, file_name: str, duration: float, size_str: str
    ):
        """Handle successful file loading from thread."""
        self.current_file_path = file_path

        # Format duration
        duration_str = self._format_duration(duration) if duration else "N/A"

        # Update info label
        info_text = (
            f"<b>Archivo:</b> {file_name}<br>"
            f"<b>Duración:</b> {duration_str}<br>"
            f"<b>Tamaño:</b> {size_str}"
        )
        self.info_label.setText(info_text)
        self.info_label.setStyleSheet("color: black; padding: 10px;")

        # Update project data if project manager is available
        if self.project_manager and self.project_manager.is_project_open:
            # Save relative path to project
            project_path = self.project_manager.get_project_path()
            if project_path:
                try:
                    relative_path = Path(file_path).relative_to(project_path)
                except ValueError:
                    # File is outside project directory, use absolute path
                    relative_path = Path(file_path)
            else:
                relative_path = Path(file_path)

            self.project_manager.update_project_data({"media_file": str(relative_path)})

        # Mark that we have audio loaded
        self._has_audio = True
        self._update_manual_sync_button_visibility()

        # Reset button text
        self.load_button.setText(self.tr("🎵 Load Audio/Video"))

        # Emit signals for other components
        self.file_loaded.emit(file_path)
        self.file_loaded_with_duration.emit(file_path, duration)

    def _on_file_load_failed(self, file_path: str, error_message: str):
        """Handle file loading failure from thread."""
        self._show_file_error(error_message)

    def _on_loading_progress(self, status_message: str):
        """Handle progress updates during file loading."""
        self.info_label.setText(f"{self.tr('Cargando archivo...')}\n{status_message}")
        self.info_label.setStyleSheet("color: blue; padding: 10px;")

    def _on_loader_finished(self):
        """Handle file loader thread completion."""
        # Hide progress bar
        self.progress_bar.setVisible(False)
        self.load_button.setEnabled(True)

        # Reset button text if it was changed for project files
        if self.load_button.text() != self.tr("🎵 Load Audio/Video"):
            self.load_button.setText(self.tr("🎵 Load Audio/Video"))

    def _show_file_error(self, error_message: str):
        """Show file error message in UI and optionally in message box."""
        self.info_label.setText(
            f"<b style='color: red;'>{self.tr('Error')}:</b><br>{error_message}"
        )
        self.info_label.setStyleSheet("color: red; padding: 10px;")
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

        if not has_project:
            self.load_button.setText(self.tr("🎵 Load Audio/Video"))
            self.load_button.setEnabled(has_project)
            self.info_label.setText(self.tr("Open a project to begin"))
            self.info_label.setStyleSheet("color: gray; padding: 10px;")
            self.progress_bar.setVisible(False)
            self.current_file_path = None
            self._has_audio = False
            self._has_blocks = False
            self._project_file_path = None
            self._update_manual_sync_button_visibility()
        else:
            self.load_button.setEnabled(True)
            # Show project media info without automatically loading it
            self._show_project_media_info()

    def _show_project_media_info(self):
        """Show project media file info without loading it."""
        if not self.project_manager or not self.project_manager.is_project_open:
            return

        project_data = self.project_manager.get_project_data()
        if not project_data:
            return

        media_file = project_data.get("media_file")
        if not media_file:
            self.info_label.setText(self.tr("No media file in project"))
            self.info_label.setStyleSheet("color: gray; padding: 10px;")
            return

        # Check if file exists
        project_path = self.project_manager.get_project_path()
        file_path = None

        if project_path:
            # Try relative path first
            relative_path = project_path / media_file
            if relative_path.exists():
                file_path = str(relative_path)

        # Try absolute path if relative didn't work
        if not file_path:
            absolute_path = Path(media_file)
            if absolute_path.exists():
                file_path = str(absolute_path)

        if file_path:
            # Show file info without loading
            file_name = Path(file_path).name
            self.info_label.setText(f"📁 {self.tr('Project file')}: {file_name}")
            self.info_label.setStyleSheet("color: green; padding: 10px;")

            # Change button text to indicate we can load the project file
            self.load_button.setText(self.tr("🎵 Load Project File"))
            self.load_button.setEnabled(True)

            # Store the project file path for loading
            self._project_file_path = file_path
        else:
            self.info_label.setText(
                f"❌ {self.tr('Project file not found')}: {media_file}"
            )
            self.info_label.setStyleSheet("color: red; padding: 10px;")
            self._project_file_path = None

    def _load_file_from_project(self):
        """Load media file from project data if it exists."""
        if not self.project_manager or not self.project_manager.is_project_open:
            return

        project_data = self.project_manager.get_project_data()
        if not project_data:
            return

        media_file = project_data.get("media_file")
        if not media_file:
            return  # No media file in project

        # Resolve file path (could be relative or absolute)
        project_path = self.project_manager.get_project_path()
        file_path = None

        if project_path:
            # Try relative path first
            relative_path = project_path / media_file
            if relative_path.exists():
                file_path = str(relative_path)

        # Try absolute path if relative didn't work
        if not file_path:
            absolute_path = Path(media_file)
            if absolute_path.exists():
                file_path = str(absolute_path)

        # Load file if found
        if file_path:
            # Cancel any ongoing file loading
            if self._file_loader_thread and self._file_loader_thread.isRunning():
                self._file_loader_thread.cancel()
                self._file_loader_thread.wait(1000)

            # Show progress bar
            self.progress_bar.setVisible(True)
            self.progress_bar.setRange(0, 0)  # Indeterminate
            self.info_label.setText(self.tr("Loading project file..."))
            self.info_label.setStyleSheet("color: blue; padding: 10px;")
            self.load_button.setEnabled(False)

            # Create and start file loader thread
            self._file_loader_thread = FileLoaderThread(file_path)
            self._file_loader_thread.file_processed.connect(self._on_file_loaded)
            self._file_loader_thread.loading_failed.connect(self._on_file_load_failed)
            self._file_loader_thread.progress_updated.connect(self._on_loading_progress)
            self._file_loader_thread.finished.connect(self._on_loader_finished)
            self._file_loader_thread.start()

    def get_current_file_path(self) -> Optional[str]:
        """Get the path of the currently loaded file."""
        return self.current_file_path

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

        # Export video button has same requirements
        self.export_video_button.setVisible(should_show)

        # Generate preview button has same requirements
        self.generate_preview_button.setVisible(should_show)

    def changeEvent(self, event: QEvent):
        """Handle language change events."""
        if event.type() == QEvent.Type.LanguageChange:
            self._retranslate_ui()
        super().changeEvent(event)

    def _retranslate_ui(self):
        """Retranslate UI elements when language changes."""
        # Update buttons
        self.load_button.setText(self.tr("Load File"))
        self.load_button.setToolTip(
            self.tr(
                "Load an audio file (MP3, WAV, M4A) or video file (MP4, AVI, MKV)\n"
                "to start creating your karaoke"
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
        for widget in self.findChildren(QLabel):
            text = widget.text()
            if text in ["Velocidad:", "Speed:"]:
                widget.setText(self.tr("Speed:"))
                break
        # Update speed combo items (keep numeric values, update "Normal")
        if hasattr(self, "speed_combo"):
            normal_index = 2
            if self.speed_combo.count() > normal_index:
                self.speed_combo.setItemText(normal_index, self.tr("1x (Normal)"))
            self.speed_combo.setToolTip(
                self.tr("Change playback speed to adjust timings with more precision")
            )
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

    def _on_export_video_clicked(self):
        """Handle export video button click."""
        # Emit signal to request video export
        self.export_video_requested.emit()

    def _on_generate_preview_clicked(self):
        """Handle generate preview button click."""
        # Emit signal to request preview generation
        self.preview_generation_requested.emit()

    def _on_speed_changed(self, index: int):
        """Handle playback speed change."""
        if index < 0:
            return
        speed = self.speed_combo.itemData(index)
        if speed is not None:
            self.playback_speed_changed.emit(float(speed))
