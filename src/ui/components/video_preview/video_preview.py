"""Video preview component for the EasyKaraoke application."""

from pathlib import Path
from typing import Optional

from PyQt6.QtCore import Qt, QTimer, QUrl, pyqtSignal
from PyQt6.QtMultimedia import QAudioOutput, QMediaPlayer
from PyQt6.QtMultimediaWidgets import QVideoWidget
from PyQt6.QtWidgets import (
    QLabel,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

try:
    import pyqtgraph as pg

    PYQTGRAPH_AVAILABLE = True
except ImportError:
    PYQTGRAPH_AVAILABLE = False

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
    import librosa
    import numpy as np

    LIBROSA_AVAILABLE = True
except ImportError:
    LIBROSA_AVAILABLE = False


class VideoPreview(QWidget):
    """Widget for video/audio preview with playback capabilities."""

    # Signal emitted when playback position changes
    position_changed = pyqtSignal(float)  # Emits position in seconds
    # Signal emitted when duration is available
    duration_changed = pyqtSignal(float)  # Emits duration in seconds

    def __init__(self, parent=None):
        """Initialize the video preview widget."""
        super().__init__(parent)
        self.current_file_path: Optional[str] = None
        self.is_video: bool = False
        self.duration: float = 0.0

        # Media player for video playback
        self.media_player: Optional[QMediaPlayer] = None
        self.video_widget: Optional[QVideoWidget] = None
        self.audio_output: Optional[QAudioOutput] = None

        # Audio waveform widget
        self.waveform_widget: Optional[pg.PlotWidget] = None
        self.waveform_data: Optional[np.ndarray] = None

        # Time indicator label
        self.time_label: Optional[QLabel] = None

        # Timer for updating time indicator
        self.time_timer = QTimer()
        self.time_timer.timeout.connect(self._update_time_indicator)
        self.time_timer.setInterval(100)  # Update every 100ms

        self._setup_ui()

    def _setup_ui(self):
        """Set up the UI."""
        layout = QVBoxLayout()
        layout.setContentsMargins(0, 0, 0, 0)
        self.setLayout(layout)

        # Placeholder label (shown when no file is loaded)
        self.placeholder_label = QLabel(
            "Video Preview\n\nCarga un archivo para comenzar"
        )
        self.placeholder_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.placeholder_label.setStyleSheet(
            "color: gray; font-size: 14px; padding: 20px;"
        )
        layout.addWidget(self.placeholder_label)

    def load_file(self, file_path: str):
        """Load a media file for preview."""
        if not file_path or not Path(file_path).exists():
            self._show_placeholder("Archivo no encontrado")
            return

        self.current_file_path = file_path
        self._detect_media_type(file_path)

        if self.is_video:
            self._setup_video_preview(file_path)
        else:
            self._setup_audio_preview(file_path)

    def _detect_media_type(self, file_path: str):
        """Detect if the file is video or audio-only."""
        file_ext = Path(file_path).suffix.lower()

        # Video extensions
        video_extensions = {".mp4", ".avi", ".mkv", ".mov", ".wmv", ".flv", ".webm"}
        # Audio extensions
        audio_extensions = {".mp3", ".wav", ".m4a", ".aac", ".ogg", ".flac"}

        if file_ext in video_extensions:
            # Check if it actually has video track using MoviePy
            if MOVIEPY_AVAILABLE and VideoFileClip:
                try:
                    clip = VideoFileClip(file_path)
                    has_video = clip.video is not None
                    self.duration = clip.duration
                    clip.close()
                    self.is_video = has_video
                    return
                except Exception:
                    # If MoviePy fails, assume it's video based on extension
                    self.is_video = True
            else:
                self.is_video = True
        elif file_ext in audio_extensions:
            self.is_video = False
            # Get duration for audio files
            if MOVIEPY_AVAILABLE and VideoFileClip:
                try:
                    clip = VideoFileClip(file_path)
                    self.duration = clip.duration
                    clip.close()
                except Exception:
                    self.duration = 0.0
        else:
            # Unknown extension, try to detect with MoviePy
            if MOVIEPY_AVAILABLE and VideoFileClip:
                try:
                    clip = VideoFileClip(file_path)
                    has_video = clip.video is not None
                    self.duration = clip.duration
                    clip.close()
                    self.is_video = has_video
                except Exception:
                    self.is_video = False
                    self.duration = 0.0
            else:
                self.is_video = False
                self.duration = 0.0

    def _setup_video_preview(self, file_path: str):
        """Set up video preview with QVideoWidget."""
        # Clear existing widgets
        self._clear_widgets()

        layout = self.layout()

        # Create video widget
        self.video_widget = QVideoWidget()
        self.video_widget.setSizePolicy(
            QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding
        )
        self.video_widget.setAspectRatioMode(Qt.AspectRatioMode.KeepAspectRatio)

        # Create media player
        self.audio_output = QAudioOutput()
        self.media_player = QMediaPlayer()
        self.media_player.setAudioOutput(self.audio_output)
        self.media_player.setVideoOutput(self.video_widget)

        # Connect signals
        self.media_player.positionChanged.connect(self._on_position_changed)
        self.media_player.durationChanged.connect(self._on_duration_changed)
        self.media_player.errorOccurred.connect(self._on_media_error)

        # Load media
        url = QUrl.fromLocalFile(file_path)
        self.media_player.setSource(url)

        # Add video widget to layout
        layout.addWidget(self.video_widget)

        # Create time indicator
        self._create_time_indicator()
        layout.addWidget(self.time_label)

        # Emit duration if available
        if self.duration > 0:
            self.duration_changed.emit(self.duration)

    def _setup_audio_preview(self, file_path: str):
        """Set up audio preview with waveform."""
        # Clear existing widgets
        self._clear_widgets()

        layout = self.layout()

        # Create waveform widget
        if PYQTGRAPH_AVAILABLE:
            self.waveform_widget = pg.PlotWidget()
            self.waveform_widget.setLabel("left", "Amplitud")
            self.waveform_widget.setLabel("bottom", "Tiempo (s)")
            self.waveform_widget.setBackground("white")
            self.waveform_widget.showGrid(x=True, y=True, alpha=0.3)

            # Load and display waveform
            self._load_waveform(file_path)

            layout.addWidget(self.waveform_widget)
        else:
            # Fallback: show placeholder if PyQtGraph is not available
            placeholder = QLabel("Waveform no disponible\n(PyQtGraph no instalado)")
            placeholder.setAlignment(Qt.AlignmentFlag.AlignCenter)
            placeholder.setStyleSheet("color: gray; padding: 20px;")
            layout.addWidget(placeholder)

        # Create media player for audio playback (without video output)
        self.audio_output = QAudioOutput()
        self.media_player = QMediaPlayer()
        self.media_player.setAudioOutput(self.audio_output)

        # Connect signals
        self.media_player.positionChanged.connect(self._on_position_changed)
        self.media_player.durationChanged.connect(self._on_duration_changed)
        self.media_player.errorOccurred.connect(self._on_media_error)

        # Load media
        url = QUrl.fromLocalFile(file_path)
        self.media_player.setSource(url)

        # Create time indicator
        self._create_time_indicator()
        layout.addWidget(self.time_label)

        # Emit duration if available
        if self.duration > 0:
            self.duration_changed.emit(self.duration)

    def _load_waveform(self, file_path: str):
        """Load audio waveform data using librosa."""
        if not LIBROSA_AVAILABLE or not self.waveform_widget:
            return

        try:
            # Load audio file (downsample to reduce processing time)
            y, sr = librosa.load(file_path, sr=22050, mono=True)

            # Store waveform data
            self.waveform_data = y

            # Calculate time axis
            duration = len(y) / sr
            time_axis = np.linspace(0, duration, len(y))

            # Plot waveform
            self.waveform_widget.clear()
            self.waveform_widget.plot(time_axis, y, pen=pg.mkPen(color="b", width=1))

            # Update duration
            self.duration = duration
            self.duration_changed.emit(duration)

        except Exception as e:
            print(f"Error loading waveform: {e}")
            # Show error message
            self.waveform_widget.clear()
            error_text = pg.TextItem("Error al cargar waveform", color="r")
            self.waveform_widget.addItem(error_text)

    def _create_time_indicator(self):
        """Create time indicator label."""
        self.time_label = QLabel("00:00 / 00:00")
        self.time_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.time_label.setStyleSheet(
            "background-color: rgba(0, 0, 0, 0.7); "
            "color: white; padding: 5px; font-weight: bold;"
        )
        self.time_timer.start()

    def _update_time_indicator(self):
        """Update time indicator during playback."""
        if not self.time_label or not self.media_player:
            return

        current_pos = self.media_player.position() / 1000.0  # Convert to seconds
        duration = (
            self.media_player.duration() / 1000.0
            if self.media_player.duration() > 0
            else self.duration
        )

        current_str = self._format_time(current_pos)
        duration_str = self._format_time(duration)

        self.time_label.setText(f"{current_str} / {duration_str}")

    def _format_time(self, seconds: float) -> str:
        """Format time in seconds to MM:SS format."""
        if seconds < 0:
            seconds = 0
        minutes = int(seconds // 60)
        secs = int(seconds % 60)
        return f"{minutes:02d}:{secs:02d}"

    def _on_position_changed(self, position: int):
        """Handle media player position changes."""
        position_seconds = position / 1000.0
        self.position_changed.emit(position_seconds)

        # Update waveform cursor if audio
        if (
            not self.is_video
            and self.waveform_widget
            and self.waveform_data is not None
        ):
            duration = len(self.waveform_data) / 22050.0  # librosa default sr
            if duration > 0:
                cursor_pos = (position_seconds / duration) * len(self.waveform_data)
                # Update cursor position (could add visual cursor here)

    def _on_duration_changed(self, duration: int):
        """Handle media player duration changes."""
        duration_seconds = duration / 1000.0
        if duration_seconds > 0:
            self.duration = duration_seconds
            self.duration_changed.emit(duration_seconds)

    def _on_media_error(self, error, error_string):
        """Handle media player errors."""
        print(f"Media player error: {error_string}")
        self._show_placeholder(f"Error al cargar archivo:\n{error_string}")

    def _clear_widgets(self):
        """Clear all preview widgets."""
        layout = self.layout()

        # Remove video widget
        if self.video_widget:
            layout.removeWidget(self.video_widget)
            self.video_widget.setParent(None)
            self.video_widget = None

        # Remove waveform widget
        if self.waveform_widget:
            layout.removeWidget(self.waveform_widget)
            self.waveform_widget.setParent(None)
            self.waveform_widget = None

        # Remove time label
        if self.time_label:
            layout.removeWidget(self.time_label)
            self.time_label.setParent(None)
            self.time_label = None

        # Remove placeholder
        if self.placeholder_label:
            layout.removeWidget(self.placeholder_label)
            self.placeholder_label.setParent(None)
            self.placeholder_label = None

        # Stop and cleanup media player
        if self.media_player:
            self.media_player.stop()
            self.media_player.setSource(QUrl())
            self.media_player = None

        if self.audio_output:
            self.audio_output = None

        # Stop timer
        self.time_timer.stop()

        # Clear waveform data
        self.waveform_data = None

    def _show_placeholder(self, message: str = "Video Preview"):
        """Show placeholder message."""
        self._clear_widgets()
        layout = self.layout()

        self.placeholder_label = QLabel(message)
        self.placeholder_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.placeholder_label.setStyleSheet(
            "color: gray; font-size: 14px; padding: 20px;"
        )
        layout.addWidget(self.placeholder_label)

    def set_project_state(self, has_project: bool):
        """Update widget state based on project status."""
        if not has_project:
            self._show_placeholder("Abre un proyecto para comenzar")
            self.current_file_path = None

    def play(self):
        """Start playback."""
        if self.media_player:
            self.media_player.play()

    def pause(self):
        """Pause playback."""
        if self.media_player:
            self.media_player.pause()

    def stop(self):
        """Stop playback."""
        if self.media_player:
            self.media_player.stop()

    def set_position(self, position: float):
        """Set playback position in seconds."""
        if self.media_player:
            self.media_player.setPosition(int(position * 1000))

    def get_current_file_path(self) -> Optional[str]:
        """Get the path of the currently loaded file."""
        return self.current_file_path
