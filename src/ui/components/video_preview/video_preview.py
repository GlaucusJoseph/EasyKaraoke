"""Video preview component for the EasyKaraoke application."""

from __future__ import annotations

from pathlib import Path
from typing import TYPE_CHECKING, Optional

from PyQt6.QtCore import QPointF, QRectF, Qt, QThread, QTimer, QUrl, pyqtSignal
from PyQt6.QtGui import QBrush, QColor, QFont, QPainter, QPen

if TYPE_CHECKING:
    from src.models import LyricsModel
from PyQt6.QtMultimedia import QAudioOutput, QMediaPlayer
from PyQt6.QtMultimediaWidgets import QGraphicsVideoItem
from PyQt6.QtWidgets import (
    QGraphicsProxyWidget,
    QGraphicsScene,
    QGraphicsTextItem,
    QGraphicsView,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QSizePolicy,
    QSlider,
    QVBoxLayout,
    QWidget,
)


class SubtitleGraphicsItem(QGraphicsTextItem):
    """Custom graphics item for rendering subtitles with background."""

    def __init__(self, parent=None):
        """Initialize subtitle graphics item."""
        super().__init__(parent)

        # Set font and color
        font = QFont("Arial", 32, QFont.Weight.Bold)
        self.setFont(font)
        self.setDefaultTextColor(QColor(255, 255, 255))  # White text

        # High z-value to ensure it's on top
        self.setZValue(1000)

        # Enable word wrap
        self.setTextWidth(-1)  # Auto width

    def paint(self, painter, option, widget):
        """Paint subtitle with background."""
        if not self.toPlainText():
            return

        painter.setRenderHint(QPainter.RenderHint.Antialiasing)

        # Get bounding rect
        rect = self.boundingRect()

        # Draw semi-transparent black background with padding
        padding = 15
        bg_rect = rect.adjusted(-padding, -10, padding, 10)
        painter.setBrush(QBrush(QColor(0, 0, 0, 200)))
        painter.setPen(QPen(QColor(0, 0, 0, 255), 3))
        painter.drawRoundedRect(bg_rect, 10, 10)

        # Draw text
        super().paint(painter, option, widget)


class VideoGraphicsView(QGraphicsView):
    """Graphics view for video with subtitle overlay."""

    def __init__(self, parent=None):
        """Initialize graphics view."""
        super().__init__(parent)

        # Create scene
        self.scene = QGraphicsScene(self)
        self.setScene(self.scene)

        # Configure view
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setFrameStyle(0)
        self.setStyleSheet("background: black;")

        # Video and subtitle items
        self.video_item: Optional[QGraphicsVideoItem] = None
        self.subtitle_item: Optional[SubtitleGraphicsItem] = None

    def set_video_item(self, video_item: QGraphicsVideoItem):
        """Set video item in scene."""
        if self.video_item:
            self.scene.removeItem(self.video_item)

        self.video_item = video_item
        self.scene.addItem(video_item)
        video_item.setZValue(0)  # Video in background

    def create_subtitle_item(self):
        """Create subtitle graphics item."""
        if self.subtitle_item:
            self.scene.removeItem(self.subtitle_item)

        self.subtitle_item = SubtitleGraphicsItem()
        self.scene.addItem(self.subtitle_item)
        self.subtitle_item.hide()

    def update_subtitle(self, text: str):
        """Update subtitle text and position."""
        if not self.subtitle_item:
            return

        if text:
            self.subtitle_item.setPlainText(text)
            self._position_subtitle()
            self.subtitle_item.show()
        else:
            self.subtitle_item.hide()

    def _position_subtitle(self):
        """Position subtitle at bottom center of view."""
        if not self.subtitle_item:
            return

        # Get subtitle dimensions
        subtitle_rect = self.subtitle_item.boundingRect()

        # Get scene dimensions
        scene_rect = self.sceneRect()
        if scene_rect.isEmpty():
            scene_rect = QRectF(0, 0, self.width(), self.height())

        # Calculate centered position at bottom
        x = (scene_rect.width() - subtitle_rect.width()) / 2
        y = scene_rect.height() - subtitle_rect.height() - 30  # 30px from bottom

        self.subtitle_item.setPos(QPointF(x, y))

    def resizeEvent(self, event):
        """Handle resize to update scene and video size."""
        super().resizeEvent(event)

        # Update scene rect to match view
        self.setSceneRect(0, 0, self.width(), self.height())

        # Resize video to fit
        if self.video_item:
            self.video_item.setSize(self.sceneRect().size())

        # Resize all proxy widgets (waveform, etc.)
        for item in self.scene.items():
            if isinstance(item, QGraphicsProxyWidget) and item.widget():
                item.widget().setGeometry(0, 0, self.width(), self.height())

        # Reposition subtitle
        if self.subtitle_item and self.subtitle_item.isVisible():
            self._position_subtitle()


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
    np = None


class WaveformLoaderThread(QThread):
    """Thread for loading waveform data without blocking the UI."""

    # Signals
    waveform_loaded = pyqtSignal(
        object, float, object
    )  # waveform_data, duration, time_axis
    loading_failed = pyqtSignal(str)  # error_message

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
        self.video_item: Optional[QGraphicsVideoItem] = None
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

        # Graphics view for video/subtitle stacking
        self.graphics_view: Optional[VideoGraphicsView] = None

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
        """Set up video preview with QGraphicsVideoItem."""
        # Clear existing widgets
        self._clear_widgets()

        layout = self.layout()

        # Create graphics view
        self.graphics_view = VideoGraphicsView()
        self.graphics_view.setSizePolicy(
            QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding
        )

        # Create video item for graphics scene
        self.video_item = QGraphicsVideoItem()
        self.video_item.setAspectRatioMode(Qt.AspectRatioMode.KeepAspectRatio)

        # Add video item to graphics view
        self.graphics_view.set_video_item(self.video_item)

        # Create subtitle item
        self.graphics_view.create_subtitle_item()
        print("[VideoPreview] Video preview setup: QGraphicsVideoItem created")

        # Create media player
        self.audio_output = QAudioOutput()
        self.media_player = QMediaPlayer()
        self.media_player.setAudioOutput(self.audio_output)
        self.media_player.setVideoOutput(self.video_item)

        # Connect signals
        self.media_player.positionChanged.connect(self._on_position_changed)
        self.media_player.durationChanged.connect(self._on_duration_changed)
        self.media_player.errorOccurred.connect(self._on_media_error)

        # Load media
        url = QUrl.fromLocalFile(file_path)
        self.media_player.setSource(url)

        # Add graphics view to main layout
        layout.addWidget(self.graphics_view)

        # Create playback controls
        self._create_playback_controls(layout)

        # Emit duration if available
        if self.duration > 0:
            self.duration_changed.emit(self.duration)

    def _setup_audio_preview(self, file_path: str):
        """Set up audio preview with waveform."""
        # Clear existing widgets
        self._clear_widgets()

        layout = self.layout()

        # Create graphics view
        self.graphics_view = VideoGraphicsView()
        self.graphics_view.setSizePolicy(
            QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding
        )

        # Create waveform widget
        if PYQTGRAPH_AVAILABLE:
            self.waveform_widget = pg.PlotWidget()
            self.waveform_widget.setLabel("left", "Amplitud")
            self.waveform_widget.setLabel("bottom", "Tiempo (s)")
            self.waveform_widget.setBackground("white")
            self.waveform_widget.showGrid(x=True, y=True, alpha=0.3)

            # Load and display waveform
            self._load_waveform(file_path)

            # Add waveform to scene as proxy widget
            waveform_proxy = self.graphics_view.scene.addWidget(self.waveform_widget)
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
        print("[VideoPreview] Audio preview setup: Graphics view created")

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
        print("Loading waveform for video preview in background...")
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

        print(f"Waveform loaded for video preview ({len(waveform_data)} samples)")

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

        # Debug: Log if position is stuck at 0
        if (
            current_pos == 0.0
            and hasattr(self, "_last_position")
            and self._last_position > 0
        ):
            print(
                f"[VideoPreview] WARNING: Position reset to 0.0 (was {self._last_position:.2f}s)"
            )
        self._last_position = current_pos

        current_str = self._format_time(current_pos)
        duration_str = self._format_time(duration)

        self.time_label.setText(f"{current_str} / {duration_str}")

        # Update slider position (if not seeking)
        if not self._is_seeking and self.position_slider and duration > 0:
            position_ratio = current_pos / duration
            slider_value = int(position_ratio * 1000)
            self.position_slider.setValue(slider_value)

        # Update subtitle display
        self._update_subtitle_display(current_pos)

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

        # Debug: Log position changes (only occasionally to avoid spam)
        if (
            not hasattr(self, "_last_position_log")
            or abs(position_seconds - self._last_position_log) >= 0.5
        ):
            print(
                f"[VideoPreview] Position changed: {position_seconds:.2f}s (raw: {position}ms)"
            )
            self._last_position_log = position_seconds

        # Update subtitle display on position change
        self._update_subtitle_display(position_seconds)

        # Update waveform cursor if audio
        if (
            not self.is_video
            and self.waveform_widget
            and self.waveform_data is not None
        ):
            duration = len(self.waveform_data) / 22050.0  # librosa default sr
            if duration > 0:
                # Could add visual cursor here
                pass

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

        # Remove video item
        if self.video_item:
            self.video_item = None

        # Remove waveform widget
        if self.waveform_widget:
            self.waveform_widget.setParent(None)
            self.waveform_widget = None

        # Remove graphics view
        if self.graphics_view:
            layout.removeWidget(self.graphics_view)
            self.graphics_view.setParent(None)
            self.graphics_view = None

        # Remove playback controls
        if self.play_button:
            layout.removeWidget(self.play_button.parent())
            self.play_button = None
            self.pause_button = None
            self.stop_button = None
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
            print(
                f"[VideoPreview] Play called - current position: {self.media_player.position() / 1000.0:.2f}s"
            )
            self.media_player.play()
            print(f"[VideoPreview] Playback state: {self.media_player.playbackState()}")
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
            # Hide subtitles when stopped
            if self.graphics_view:
                self.graphics_view.update_subtitle("")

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

    def update_blocks(self, blocks_model: LyricsModel):
        """Update the lyrics model for subtitle display."""
        print("\n[VideoPreview] ===== update_blocks called =====")
        print(
            f"[VideoPreview] Total blocks: {blocks_model.count() if blocks_model else 0}"
        )
        self.blocks_model = blocks_model
        # Cache sorted blocks for faster lookup (sorted by start_time)
        if blocks_model:
            positioned_blocks = blocks_model.get_positioned_blocks()
            self._sorted_blocks = sorted(positioned_blocks, key=lambda b: b.start_time)
            print(
                f"[VideoPreview] Cached {len(self._sorted_blocks)} positioned blocks:"
            )
            for i, block in enumerate(self._sorted_blocks, 1):
                print(
                    f"  Block {i} (ID: {block.id}): {block.start_time:.2f}s - {block.end_time:.2f}s"
                )
                print(f"    Text: {repr(block.text[:50])}...")
        else:
            self._sorted_blocks = []
            print("[VideoPreview] No blocks model provided")

        # Update subtitle display if media is playing
        if self.media_player:
            current_pos = self.media_player.position() / 1000.0
            print(f"[VideoPreview] Media player position: {current_pos:.2f}s")
            print(
                f"[VideoPreview] Media player state: {self.media_player.playbackState()}"
            )
            self._update_subtitle_display(current_pos)
        else:
            print("[VideoPreview] No media player available")
        print("[VideoPreview] ====================================\n")

    def _update_subtitle_display(self, current_time: float):
        """
        Update subtitle display based on current playback time.

        Shows the active block (the one whose time range contains current_time).
        Only one block is shown at a time - the first matching block if there are overlaps.
        """
        if not self.graphics_view:
            return

        # Find the active block using cached sorted blocks for faster lookup
        active_block = None

        # Only log every 0.5 seconds to avoid spam
        should_log = (
            not hasattr(self, "_last_log_time")
            or current_time - self._last_log_time >= 0.5
        )

        if should_log:
            print(
                f"[VideoPreview] Checking {len(self._sorted_blocks)} blocks at time {current_time:.2f}s"
            )
            if self._sorted_blocks:
                ranges = [
                    (f"{b.start_time:.2f}", f"{b.end_time:.2f}")
                    for b in self._sorted_blocks
                ]
                print(f"[VideoPreview] Block ranges: {ranges}")
            self._last_log_time = current_time

        # Use cached sorted blocks for better performance
        for block in self._sorted_blocks:
            # Check if current time is within the block's time range
            if block.start_time <= current_time <= block.end_time:
                active_block = block
                if (
                    not hasattr(self, "_last_active_block")
                    or self._last_active_block != block.id
                ):
                    print(
                        f"[VideoPreview] ✓ Found active block #{block.id}: {block.start_time:.2f}s - {block.end_time:.2f}s"
                    )
                    print(f"[VideoPreview] Block text: {repr(block.text[:60])}")
                    self._last_active_block = block.id
                break  # Show first matching block (handles overlaps by showing earliest)

        # Update subtitle in graphics view
        if active_block:
            self.graphics_view.update_subtitle(active_block.text)
        else:
            # Hide subtitle when no block is active
            if (
                not hasattr(self, "_last_active_block")
                or self._last_active_block is not None
            ):
                print(
                    f"[VideoPreview] Hiding subtitle (no block at {current_time:.2f}s)"
                )
                self._last_active_block = None
            self.graphics_view.update_subtitle("")
