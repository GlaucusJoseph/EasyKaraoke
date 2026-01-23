"""Video preview component for the EasyKaraoke application."""

from __future__ import annotations

import logging
from pathlib import Path
from typing import TYPE_CHECKING, Optional

from PySide6.QtCore import Qt, QThread, QTimer, QUrl, Signal
from PySide6.QtMultimedia import QAudioOutput, QMediaPlayer
from PySide6.QtMultimediaWidgets import QVideoWidget
from PySide6.QtWidgets import (
    QHBoxLayout,
    QLabel,
    QPushButton,
    QSizePolicy,
    QSlider,
    QVBoxLayout,
    QWidget,
)

if TYPE_CHECKING:
    from src.models import LyricsModel

from src.ui.components.video_preview.opengl_preview import OpenGLPreviewWidget
from src.utils.media_utils import (
    get_duration,
    get_video_resolution,
    is_video_file,
)

# Configure logging for this module
logger = logging.getLogger(__name__)


# NOTE: SubtitleGraphicsItem and VideoGraphicsView classes have been removed.
# They are replaced by OpenGLPreviewWidget which uses OpenGL for rendering.


try:
    import pyqtgraph as pg

    PYQTGRAPH_AVAILABLE = True
except ImportError:
    PYQTGRAPH_AVAILABLE = False

# MoviePy TextClip import (only for text size calculations, will be removed when OpenGL renderer is complete)
try:
    # MoviePy 2.x uses different import path
    from moviepy import TextClip  # type: ignore

    MOVIEPY_AVAILABLE = True
except ImportError:
    # Fallback for older versions
    try:
        from moviepy.editor import TextClip  # type: ignore

        MOVIEPY_AVAILABLE = True
    except ImportError:
        TextClip = None
        MOVIEPY_AVAILABLE = False

try:
    import librosa
    import numpy as np

    LIBROSA_AVAILABLE = True
except ImportError:
    LIBROSA_AVAILABLE = False
    np = None


class WaveformLoaderThread(QThread):
    """Thread for loading waveform data without blocking the UI."""

    # Signals
    waveform_loaded = Signal(
        object, float, object
    )  # waveform_data, duration, time_axis
    loading_failed = Signal(str)  # error_message

    def __init__(self, file_path: str, parent=None):
        """Initialize the waveform loader thread."""
        super().__init__(parent)
        self.file_path = file_path

    def run(self):
        """Load waveform data in background."""
        if not LIBROSA_AVAILABLE:
            self.loading_failed.emit("librosa no está disponible")
            return

        try:
            # Load audio file (downsample to reduce processing time)
            y, sr = librosa.load(self.file_path, sr=22050, mono=True)

            # Calculate duration and time axis
            duration = len(y) / sr
            time_axis = np.linspace(0, duration, len(y))

            # Emit the loaded data
            self.waveform_loaded.emit(y, duration, time_axis)
        except Exception as e:
            self.loading_failed.emit(str(e))


class VideoPreview(QWidget):
    """Widget for video/audio preview with playback capabilities."""

    # Signal emitted when playback position changes
    position_changed = Signal(float)  # Emits position in seconds
    # Signal emitted when duration is available
    duration_changed = Signal(float)  # Emits duration in seconds

    def __init__(self, parent=None):
        """Initialize the video preview widget."""
        super().__init__(parent)
        self.current_file_path: Optional[str] = None
        self.is_video: bool = False
        self.duration: float = 0.0

        # Video resolution (width, height) - defaults to 1920x1080
        self.video_resolution: tuple[int, int] = (1920, 1080)

        # Media player for video/audio playback
        self.media_player: Optional[QMediaPlayer] = None
        self.audio_output: Optional[QAudioOutput] = None

        # Audio waveform widget
        self.waveform_widget: Optional[pg.PlotWidget] = None
        self.waveform_data: Optional[np.ndarray] = None

        # Time indicator label
        self.time_label: Optional[QLabel] = None

        # Playback controls
        self.play_button: Optional[QPushButton] = None
        self.pause_button: Optional[QPushButton] = None
        self.stop_button: Optional[QPushButton] = None
        self.position_slider: Optional[QSlider] = None
        self._is_seeking = False  # Flag to prevent feedback loop during seek

        # Timer for updating time indicator
        self.time_timer = QTimer()
        self.time_timer.timeout.connect(self._update_time_indicator)
        self.time_timer.setInterval(100)  # Update every 100ms

        # Waveform loader thread
        self._waveform_loader: Optional[WaveformLoaderThread] = None

        # Lyrics model for subtitle display
        self.blocks_model = None
        # Cached sorted blocks for faster lookup
        self._sorted_blocks: list = []

        # OpenGL preview widget for subtitle rendering
        self.opengl_preview: Optional[OpenGLPreviewWidget] = None
        # Video widget for video playback (only for video files)
        self.video_widget: Optional[QVideoWidget] = None

        # Subtitle visibility toggle
        self._subtitles_visible = True  # Default: show subtitles

        # Track last active block to avoid redundant logging
        self._last_logged_block_id = None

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
        """Detect if the file is video or audio-only using FFprobe."""
        try:
            # Use media_utils to detect media type
            self.is_video = is_video_file(file_path)

            # Get duration
            self.duration = get_duration(file_path)

            # Get video resolution if it's a video file
            if self.is_video:
                resolution = get_video_resolution(file_path)
                if resolution:
                    self.video_resolution = resolution  # (width, height)
                else:
                    # Keep default resolution if not available
                    self.video_resolution = (1920, 1080)
            else:
                # Keep default resolution for audio (1920x1080)
                self.video_resolution = (1920, 1080)

        except Exception as e:
            logger.warning(f"Error detecting media type for {file_path}: {e}")
            # Fallback: assume audio if detection fails
            self.is_video = False
            self.duration = 0.0
            self.video_resolution = (1920, 1080)

    def _setup_video_preview(self, file_path: str):
        """Set up video preview with QVideoWidget and OpenGLPreviewWidget."""
        # Clear existing widgets
        self._clear_widgets()

        layout = self.layout()

        # Create container widget for video and OpenGL overlay
        container = QWidget()
        container_layout = QVBoxLayout()
        container_layout.setContentsMargins(0, 0, 0, 0)
        container.setLayout(container_layout)

        # Create video widget for video playback
        self.video_widget = QVideoWidget()
        self.video_widget.setSizePolicy(
            QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding
        )
        self.video_widget.setAspectRatioMode(Qt.AspectRatioMode.KeepAspectRatio)
        container_layout.addWidget(self.video_widget)

        # Create OpenGL preview widget for subtitle rendering (overlay)
        self.opengl_preview = OpenGLPreviewWidget()
        self.opengl_preview.setSizePolicy(
            QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding
        )
        # Make OpenGL widget transparent so video shows through
        self.opengl_preview.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        # Stack OpenGL widget on top of video widget
        container_layout.addWidget(self.opengl_preview)
        # Move OpenGL widget to front (subtitles on top)
        self.opengl_preview.raise_()

        # Set video resolution for subtitle scaling
        self.opengl_preview.set_video_size(*self.video_resolution)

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

        # Add container to main layout
        layout.addWidget(container)

        # Create playback controls
        self._create_playback_controls(layout)

        # Connect OpenGL preview to lyrics model if available
        if self.blocks_model:
            self.opengl_preview.set_lyrics_model(self.blocks_model)

        # Start playback updates for OpenGL preview
        self.opengl_preview.start_playback()

        # Emit duration if available
        if self.duration > 0:
            self.duration_changed.emit(self.duration)

    def _setup_audio_preview(self, file_path: str):
        """Set up audio preview with waveform and OpenGL preview."""
        # Clear existing widgets
        self._clear_widgets()

        layout = self.layout()

        # Create container widget for waveform and OpenGL overlay
        container = QWidget()
        container_layout = QVBoxLayout()
        container_layout.setContentsMargins(0, 0, 0, 0)
        container.setLayout(container_layout)

        # Create OpenGL preview widget for subtitle rendering
        self.opengl_preview = OpenGLPreviewWidget()
        self.opengl_preview.setSizePolicy(
            QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding
        )

        # Set video resolution for subtitle scaling (uses default 1920x1080 for audio)
        self.opengl_preview.set_video_size(*self.video_resolution)

        # Create waveform widget (if available)
        if PYQTGRAPH_AVAILABLE:
            self.waveform_widget = pg.PlotWidget()
            self.waveform_widget.setLabel("left", "Amplitud")
            self.waveform_widget.setLabel("bottom", "Tiempo (s)")
            self.waveform_widget.setBackground("white")
            self.waveform_widget.showGrid(x=True, y=True, alpha=0.3)

            # Load and display waveform
            self._load_waveform(file_path)

            # Add waveform to container
            container_layout.addWidget(self.waveform_widget)
        else:
            # Fallback: show placeholder if PyQtGraph is not available
            placeholder = QLabel("Waveform no disponible\n(PyQtGraph no instalado)")
            placeholder.setAlignment(Qt.AlignmentFlag.AlignCenter)
            placeholder.setStyleSheet("color: gray; padding: 20px;")
            container_layout.addWidget(placeholder)

        # Add OpenGL preview widget (for subtitles) to container
        container_layout.addWidget(self.opengl_preview)
        # Move OpenGL widget to front (subtitles on top)
        self.opengl_preview.raise_()

        # Add container to main layout
        layout.addWidget(container)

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

        # Create playback controls
        self._create_playback_controls(layout)

        # Connect OpenGL preview to lyrics model if available
        if self.blocks_model:
            self.opengl_preview.set_lyrics_model(self.blocks_model)

        # Start playback updates for OpenGL preview
        self.opengl_preview.start_playback()

        # Emit duration if available
        if self.duration > 0:
            self.duration_changed.emit(self.duration)
            waveform_proxy.setZValue(0)  # Behind subtitles
        else:
            # Fallback: show placeholder if PyQtGraph is not available
            placeholder = QLabel("Waveform no disponible\n(PyQtGraph no instalado)")
            placeholder.setAlignment(Qt.AlignmentFlag.AlignCenter)
            placeholder.setStyleSheet("color: gray; padding: 20px;")
            placeholder_proxy = self.graphics_view.scene.addWidget(placeholder)
            placeholder_proxy.setZValue(0)

        # Create subtitle item
        self.graphics_view.create_subtitle_item()

        # Add graphics view to main layout
        layout.addWidget(self.graphics_view)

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

        # Create playback controls
        self._create_playback_controls(layout)

        # Emit duration if available
        if self.duration > 0:
            self.duration_changed.emit(self.duration)

    def _load_waveform(self, file_path: str):
        """Load audio waveform data using librosa in background thread."""
        # Cancel any existing loader thread
        if self._waveform_loader and self._waveform_loader.isRunning():
            self._waveform_loader.quit()
            self._waveform_loader.wait()
            self._waveform_loader = None

        if not LIBROSA_AVAILABLE or not self.waveform_widget:
            return

        # Show loading message
        self.waveform_widget.clear()
        loading_text = pg.TextItem("Cargando waveform...", color=(100, 150, 200))
        self.waveform_widget.addItem(loading_text)

        # Load waveform in background thread
        self._waveform_loader = WaveformLoaderThread(file_path)
        self._waveform_loader.waveform_loaded.connect(self._on_waveform_loaded)
        self._waveform_loader.loading_failed.connect(self._on_waveform_failed)
        self._waveform_loader.start()

    def _on_waveform_loaded(self, waveform_data, duration: float, time_axis):
        """Handle waveform data loaded successfully."""
        if not self.waveform_widget:
            return

        # Store waveform data
        self.waveform_data = waveform_data

        # Plot waveform
        self.waveform_widget.clear()
        self.waveform_widget.plot(
            time_axis, waveform_data, pen=pg.mkPen(color="b", width=1)
        )

        # Update duration
        self.duration = duration
        self.duration_changed.emit(duration)

        # Clean up thread
        if self._waveform_loader:
            self._waveform_loader.deleteLater()
            self._waveform_loader = None

    def _on_waveform_failed(self, error_message: str):
        """Handle waveform loading failure."""
        print(f"Error loading waveform: {error_message}")

        if self.waveform_widget:
            # Show error message
            self.waveform_widget.clear()
            error_text = pg.TextItem("Error al cargar waveform", color="r")
            self.waveform_widget.addItem(error_text)

        # Clean up thread
        if self._waveform_loader:
            self._waveform_loader.deleteLater()
            self._waveform_loader = None

    def _create_playback_controls(self, parent_layout: QVBoxLayout):
        """Create playback control widgets."""
        # Playback buttons
        buttons_layout = QHBoxLayout()
        buttons_layout.setContentsMargins(5, 5, 5, 5)

        self.play_button = QPushButton("▶ Play")
        self.play_button.clicked.connect(self.play)
        self.play_button.setEnabled(False)
        buttons_layout.addWidget(self.play_button)

        self.pause_button = QPushButton("⏸ Pause")
        self.pause_button.clicked.connect(self.pause)
        self.pause_button.setEnabled(False)
        buttons_layout.addWidget(self.pause_button)

        self.stop_button = QPushButton("⏹ Stop")
        self.stop_button.clicked.connect(self.stop)
        self.stop_button.setEnabled(False)
        buttons_layout.addWidget(self.stop_button)

        # Subtitle visibility toggle button
        self.toggle_subtitles_button = QPushButton("👁️ Subtítulos")
        self.toggle_subtitles_button.setCheckable(True)
        self.toggle_subtitles_button.setChecked(True)  # Default: visible
        self.toggle_subtitles_button.setToolTip("Mostrar/Ocultar subtítulos")
        self.toggle_subtitles_button.clicked.connect(self._on_toggle_subtitles)
        buttons_layout.addWidget(self.toggle_subtitles_button)

        parent_layout.addLayout(buttons_layout)

        # Position slider (seek)
        self.position_slider = QSlider(Qt.Orientation.Horizontal)
        self.position_slider.setMinimum(0)
        self.position_slider.setMaximum(1000)  # Will be updated based on duration
        self.position_slider.setValue(0)
        self.position_slider.setEnabled(False)
        self.position_slider.sliderPressed.connect(self._on_slider_pressed)
        self.position_slider.sliderReleased.connect(self._on_slider_released)
        self.position_slider.valueChanged.connect(self._on_slider_value_changed)
        parent_layout.addWidget(self.position_slider)

        # Time label
        self.time_label = QLabel("00:00 / 00:00")
        self.time_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.time_label.setStyleSheet(
            "background-color: rgba(0, 0, 0, 0.7); "
            "color: white; padding: 5px; font-weight: bold;"
        )
        parent_layout.addWidget(self.time_label)

        # Enable controls if we have a file
        if self.current_file_path:
            self._enable_playback_controls(True)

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

        # Update slider position (if not seeking)
        if not self._is_seeking and self.position_slider and duration > 0:
            position_ratio = current_pos / duration
            slider_value = int(position_ratio * 1000)
            self.position_slider.setValue(slider_value)

        # Update subtitle display via OpenGL preview
        self._update_subtitle_display(current_pos)

        # Update OpenGL preview time directly for smoother updates
        if self.opengl_preview:
            self.opengl_preview.update_time(current_pos)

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

        # Update subtitle display on position change via OpenGL preview
        if self.opengl_preview:
            self.opengl_preview.update_time(position_seconds)

    def _on_slider_pressed(self):
        """Handle slider press (user starts seeking)."""
        self._is_seeking = True

    def _on_slider_released(self):
        """Handle slider release (user finishes seeking)."""
        if self._is_seeking and self.media_player:
            # Calculate position in seconds
            position_ratio = self.position_slider.value() / 1000.0
            position_seconds = position_ratio * self.duration
            # Seek to position
            self.set_position(position_seconds)
        self._is_seeking = False

    def _on_slider_value_changed(self, value: int):
        """Handle slider value change during drag."""
        if self._is_seeking and self.time_label:
            # Update time display while dragging
            position_ratio = value / 1000.0
            position_seconds = position_ratio * self.duration
            current_str = self._format_time(position_seconds)
            duration_str = self._format_time(self.duration)
            self.time_label.setText(f"{current_str} / {duration_str}")
            # Update subtitle display during seek
            self._update_subtitle_display(position_seconds)

    def _on_duration_changed(self, duration: int):
        """Handle media player duration changes."""
        duration_seconds = duration / 1000.0
        if duration_seconds > 0:
            self.duration = duration_seconds
            self.duration_changed.emit(duration_seconds)
            # Enable controls if we have a valid file
            if self.current_file_path:
                self._enable_playback_controls(True)

    def _on_media_error(self, error, error_string):
        """Handle media player errors."""
        print(f"Media player error: {error_string}")
        self._show_placeholder(f"Error al cargar archivo:\n{error_string}")

    def _clear_widgets(self):
        """Clear all preview widgets."""
        # Cancel any running waveform loader
        if self._waveform_loader and self._waveform_loader.isRunning():
            self._waveform_loader.quit()
            self._waveform_loader.wait()
            self._waveform_loader = None

        layout = self.layout()

        # Remove video widget
        if self.video_widget:
            layout.removeWidget(self.video_widget)
            self.video_widget.setParent(None)
            self.video_widget = None

        # Remove OpenGL preview widget
        if self.opengl_preview:
            self.opengl_preview.stop_playback()
            self.opengl_preview.cleanup()
            layout.removeWidget(self.opengl_preview)
            self.opengl_preview.setParent(None)
            self.opengl_preview = None

        # Remove waveform widget
        if self.waveform_widget:
            self.waveform_widget.setParent(None)
            self.waveform_widget = None

        # Remove playback controls
        if self.play_button:
            layout.removeWidget(self.play_button.parent())
            self.play_button = None
            self.pause_button = None
            self.stop_button = None
            self.toggle_subtitles_button = None
            self.position_slider = None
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
            self._enable_playback_controls(False)

    def play(self):
        """Start playback."""
        if self.media_player:
            self.media_player.play()
            if self.play_button and self.pause_button:
                self.play_button.setEnabled(False)
                self.pause_button.setEnabled(True)

    def pause(self):
        """Pause playback."""
        if self.media_player:
            self.media_player.pause()
            if self.play_button and self.pause_button:
                self.play_button.setEnabled(True)
                self.pause_button.setEnabled(False)

    def stop(self):
        """Stop playback."""
        if self.media_player:
            self.media_player.stop()
            if self.play_button and self.pause_button:
                self.play_button.setEnabled(True)
                self.pause_button.setEnabled(False)
            # Reset position
            if self.position_slider:
                self.position_slider.setValue(0)
            if self.time_label:
                self.time_label.setText("00:00 / " + self._format_time(self.duration))
            # Hide subtitles when stopped (OpenGL preview will handle this via update_time)
            if self.opengl_preview:
                self.opengl_preview.update_time(0.0)

    def _enable_playback_controls(self, enabled: bool):
        """Enable or disable playback controls."""
        if self.play_button:
            self.play_button.setEnabled(enabled and self.current_file_path is not None)
        if self.pause_button:
            self.pause_button.setEnabled(False)
        if self.stop_button:
            self.stop_button.setEnabled(enabled and self.current_file_path is not None)
        if self.position_slider:
            self.position_slider.setEnabled(
                enabled and self.current_file_path is not None
            )

    def set_position(self, position: float):
        """Set playback position in seconds."""
        if self.media_player:
            self.media_player.setPosition(int(position * 1000))
            # Update subtitle display immediately when seeking
            self._update_subtitle_display(position)

    def get_current_file_path(self) -> Optional[str]:
        """Get the path of the currently loaded file."""
        return self.current_file_path

    def set_playback_speed(self, speed: float):
        """
        Set playback speed.

        Args:
            speed: Playback speed multiplier (e.g., 0.5 for half speed, 2.0 for double speed)
        """
        if self.media_player:
            self.media_player.setPlaybackRate(speed)

    def _on_toggle_subtitles(self, checked: bool):
        """Handle subtitle visibility toggle."""
        self._subtitles_visible = checked
        # Update button text
        if self.toggle_subtitles_button:
            if checked:
                self.toggle_subtitles_button.setText("👁️ Subtítulos")
            else:
                self.toggle_subtitles_button.setText("🚫 Sin Subtítulos")

        # Immediately update subtitle display
        if self.media_player:
            current_pos = self.media_player.position() / 1000.0
            self._update_subtitle_display(current_pos)

    def update_blocks(self, blocks_model: LyricsModel):
        """Update the lyrics model for subtitle display."""
        self.blocks_model = blocks_model
        # Cache sorted blocks for faster lookup (sorted by start_time)
        if blocks_model:
            positioned_blocks = blocks_model.get_positioned_blocks()
            self._sorted_blocks = sorted(positioned_blocks, key=lambda b: b.start_time)
        else:
            self._sorted_blocks = []

        # Update OpenGL preview with lyrics model
        if self.opengl_preview:
            self.opengl_preview.set_lyrics_model(blocks_model)

        # Update subtitle display immediately if media player exists (even if paused)
        # This ensures style changes are reflected in real-time
        if self.media_player:
            current_pos = self.media_player.position() / 1000.0
            self._update_subtitle_display(current_pos)

    def _update_subtitle_display(self, current_time: float):
        """
        Update subtitle display based on current playback time.

        Updates the OpenGL preview widget with the current time, which will
        automatically render the active blocks.
        """
        if not self.opengl_preview:
            return

        # Update OpenGL preview with current time
        # The OpenGL preview widget will handle finding active blocks and rendering
        self.opengl_preview.update_time(current_time)
