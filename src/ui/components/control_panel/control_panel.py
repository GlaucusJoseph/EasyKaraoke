"""Control panel component for the EasyKaraoke application."""

from pathlib import Path
from typing import Optional

from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtWidgets import (
    QComboBox,
    QFileDialog,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from src.ui.dialogs.manual_sync_info_dialog import ManualSyncInfoDialog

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

    # Signal emitted when export video is requested
    export_video_requested = pyqtSignal()

    # Signal emitted when playback speed changes
    playback_speed_changed = pyqtSignal(float)  # Emits speed multiplier

    def __init__(self, parent=None, project_manager=None):
        """Initialize the control panel widget."""
        super().__init__(parent)
        self.project_manager = project_manager
        self.current_file_path: Optional[str] = None
        self._has_audio = False
        self._has_blocks = False
        self._setup_ui()

    def _setup_ui(self):
        """Set up the UI."""
        layout = QVBoxLayout()
        self.setLayout(layout)

        # Load file button
        self.load_button = QPushButton("Cargar Archivo")
        self.load_button.clicked.connect(self._load_file)
        layout.addWidget(self.load_button)

        # File information label
        self.info_label = QLabel("No hay archivo cargado")
        self.info_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.info_label.setWordWrap(True)
        self.info_label.setStyleSheet("color: gray; padding: 10px;")
        layout.addWidget(self.info_label)

        # Manual sync button (initially hidden)
        self.manual_sync_button = QPushButton("Configuración Manual")
        self.manual_sync_button.clicked.connect(self._on_manual_sync_clicked)
        self.manual_sync_button.setVisible(False)
        self.manual_sync_button.setToolTip("Sincronizar letra con audio manualmente")
        layout.addWidget(self.manual_sync_button)

        # Export video button (initially hidden)
        self.export_video_button = QPushButton("Exportar Video")
        self.export_video_button.clicked.connect(self._on_export_video_clicked)
        self.export_video_button.setVisible(False)
        self.export_video_button.setToolTip(
            "Generar video karaoke con subtítulos estilizados"
        )
        self.export_video_button.setStyleSheet(
            """
            QPushButton {
                background-color: #4CAF50;
                color: white;
                font-weight: bold;
                padding: 8px;
                border-radius: 4px;
            }
            QPushButton:hover {
                background-color: #45a049;
            }
            QPushButton:pressed {
                background-color: #3d8b40;
            }
            QPushButton:disabled {
                background-color: #cccccc;
                color: #666666;
            }
            """
        )
        layout.addWidget(self.export_video_button)

        # Playback speed control
        speed_layout = QHBoxLayout()
        speed_label = QLabel("Velocidad:")
        speed_label.setStyleSheet("color: black; font-weight: bold;")
        speed_layout.addWidget(speed_label)

        self.speed_combo = QComboBox()
        self.speed_combo.addItem("0.5x", 0.5)
        self.speed_combo.addItem("0.75x", 0.75)
        self.speed_combo.addItem("1x (Normal)", 1.0)
        self.speed_combo.addItem("1.25x", 1.25)
        self.speed_combo.addItem("1.5x", 1.5)
        self.speed_combo.addItem("2x", 2.0)
        self.speed_combo.setCurrentIndex(2)  # Default to 1x
        self.speed_combo.currentIndexChanged.connect(self._on_speed_changed)
        self.speed_combo.setToolTip(
            "Cambia la velocidad de reproducción para ajustar timings con más precisión"
        )
        speed_layout.addWidget(self.speed_combo)
        layout.addLayout(speed_layout)

        # Add stretch to push content to top
        layout.addStretch()

    def _load_file(self):
        """Open file dialog to select audio/video file."""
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

        # Load and process the file
        self._process_file(file_path)

    def _process_file(self, file_path: str):
        """Process the loaded file and update UI."""
        try:
            self.current_file_path = file_path
            file_path_obj = Path(file_path)

            # Get file information
            file_name = file_path_obj.name

            # Get duration using MoviePy
            duration = self._get_file_duration(file_path)
            duration_str = self._format_duration(duration) if duration else "N/A"

            # Update info label
            info_text = (
                f"<b>Archivo:</b> {file_name}<br><b>Duración:</b> {duration_str}<br>"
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

                self.project_manager.update_project_data(
                    {"media_file": str(relative_path)}
                )

            # Mark that we have audio loaded
            self._has_audio = True
            self._update_manual_sync_button_visibility()

            # Emit signal for other components
            self.file_loaded.emit(file_path)

        except Exception as e:
            self.info_label.setText(f"Error al cargar archivo:\n{str(e)}")
            self.info_label.setStyleSheet("color: red; padding: 10px;")
            self._has_audio = False
            self._update_manual_sync_button_visibility()

    def _get_file_duration(self, file_path: str) -> Optional[float]:
        """Get file duration in seconds using MoviePy."""
        if not MOVIEPY_AVAILABLE or VideoFileClip is None:
            print("Warning: MoviePy not available, trying pydub...")
            return self._get_audio_duration_pydub(file_path)

        try:
            clip = VideoFileClip(file_path)
            duration = clip.duration
            clip.close()  # Release resources
            return duration
        except Exception as e:
            # Log the error for debugging
            print(f"Error getting file duration with MoviePy: {e}")
            print(f"File path: {file_path}")
            # Try alternative method with pydub for audio files
            return self._get_audio_duration_pydub(file_path)

    def _format_duration(self, seconds: float) -> str:
        """Format duration in seconds to MM:SS format."""
        minutes = int(seconds // 60)
        secs = int(seconds % 60)
        return f"{minutes:02d}:{secs:02d}"

    def _get_audio_duration_pydub(self, file_path: str) -> Optional[float]:
        """Get audio file duration using pydub as fallback."""
        if not PYDUB_AVAILABLE or AudioSegment is None:
            print("Warning: pydub not available, cannot get file duration")
            return None

        try:
            audio = AudioSegment.from_file(file_path)
            duration_seconds = (
                len(audio) / 1000.0
            )  # pydub returns duration in milliseconds
            return duration_seconds
        except Exception as e:
            print(f"Error getting audio duration with pydub: {e}")
            print(f"File path: {file_path}")
            return None

    def _format_file_size(self, size_bytes: int) -> str:
        """Format file size in bytes to human-readable format."""
        for unit in ["B", "KB", "MB", "GB"]:
            if size_bytes < 1024.0:
                return f"{size_bytes:.1f} {unit}"
            size_bytes /= 1024.0
        return f"{size_bytes:.1f} TB"

    def set_project_state(self, has_project: bool):
        """Update widget state based on project status."""
        self.load_button.setEnabled(has_project)
        if not has_project:
            self.info_label.setText("Abre un proyecto para comenzar")
            self.info_label.setStyleSheet("color: gray; padding: 10px;")
            self.current_file_path = None
            self._has_audio = False
            self._has_blocks = False
            self._update_manual_sync_button_visibility()
        else:
            # Try to load media file from project if it exists
            self._load_file_from_project()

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
        if project_path:
            # Try relative path first
            relative_path = project_path / media_file
            if relative_path.exists():
                self._process_file(str(relative_path))
                return

        # Try absolute path
        absolute_path = Path(media_file)
        if absolute_path.exists():
            self._process_file(str(absolute_path))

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

    def _on_speed_changed(self, index: int):
        """Handle playback speed change."""
        if index < 0:
            return
        speed = self.speed_combo.itemData(index)
        if speed is not None:
            self.playback_speed_changed.emit(float(speed))
