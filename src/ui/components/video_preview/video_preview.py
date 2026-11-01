"""Video preview component for the EasyKaraoke application."""

from __future__ import annotations

import logging
from pathlib import Path
from typing import TYPE_CHECKING, Callable, Optional

from PyQt6.QtCore import QEvent, QSize, Qt, QTimer, QUrl, pyqtSignal
from PyQt6.QtMultimedia import QAudioOutput, QMediaPlayer
from PyQt6.QtMultimediaWidgets import QGraphicsVideoItem
from PyQt6.QtWidgets import (
    QGraphicsProxyWidget,
    QGraphicsScene,
    QGraphicsView,
    QHBoxLayout,
    QLabel,
    QSizePolicy,
    QSlider,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from src.ui.components.video_preview.ass_live_controller import AssLiveLayerController
from src.ui.components.video_preview.subtitle_overlay import SubtitleOverlayItem

logger = logging.getLogger(__name__)



class VideoGraphicsView(QGraphicsView):
    """Graphics view for video (and optional waveform) playback."""

    def __init__(self, parent=None):
        """Initialize graphics view."""
        super().__init__(parent)

        self.scene = QGraphicsScene(self)
        self.setScene(self.scene)

        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setFrameStyle(0)
        self.setStyleSheet("background: black;")

        self.video_item: Optional[QGraphicsVideoItem] = None
        # Source aspect for letterbox (native media size when known)
        self._video_resolution = (1920, 1080)
        self.subtitle_item: Optional[SubtitleOverlayItem] = None
        self.ass_live = AssLiveLayerController()
        self._letterbox: tuple[float, float, float, float] = (0.0, 0.0, 0.0, 0.0)
        # Called after letterbox changes (e.g. resize while paused) so ASS re-anchors
        self.on_letterbox_changed: Optional[Callable[[], None]] = None
        self.ensure_subtitle_item()

    def ensure_subtitle_item(self) -> SubtitleOverlayItem:
        """Create the subtitle overlay item once and keep it on top."""
        if self.subtitle_item is None:
            self.subtitle_item = SubtitleOverlayItem()
            self.scene.addItem(self.subtitle_item)
            self.subtitle_item.setZValue(1000)
        return self.subtitle_item

    def set_video_item(self, video_item: QGraphicsVideoItem):
        """Set video item in scene."""
        if self.video_item:
            self.scene.removeItem(self.video_item)

        self.video_item = video_item
        self.scene.addItem(video_item)
        video_item.setZValue(0)

    def set_video_resolution(self, width: int, height: int):
        """Set the video resolution reference (width, height) and relayout."""
        if width > 0 and height > 0:
            self._video_resolution = (width, height)
            self._layout_video_and_ass(notify=False)

    def _viewport_size(self) -> tuple[float, float]:
        vp = self.viewport()
        return float(vp.width()), float(vp.height())

    def resizeEvent(self, event):
        """Handle resize: letterbox video+ASS (scale to fit, keep aspect)."""
        super().resizeEvent(event)

        cw, ch = self._viewport_size()
        self.setSceneRect(0, 0, cw, ch)
        self._layout_video_and_ass(notify=True)

        for item in self.scene.items():
            if isinstance(item, QGraphicsProxyWidget) and item.widget():
                item.widget().setGeometry(0, 0, int(cw), int(ch))

        if self.subtitle_item is not None and self.subtitle_item.isVisible():
            x, y, w, h = self.letterbox_rect()
            self.subtitle_item.set_view_size(int(w), int(h))
            self.subtitle_item.setPos(x, y)

    def _layout_video_and_ass(self, *, notify: bool = False) -> None:
        """Letterbox video item; ASS layer shares the same display rect.

        Display size scales with the viewport; source aspect never distorts.
        We own letterboxing here, so the video item ignores Qt's extra aspect
        padding (avoids double letterbox / ASS misalignment).
        """
        cw, ch = self._viewport_size()
        sw, sh = self._video_resolution
        x, y, w, h = fit_rect_keep_aspect(cw, ch, float(sw), float(sh))
        qx, qy, qw, qh = quantize_letterbox(x, y, w, h)
        self._letterbox = (float(qx), float(qy), float(qw), float(qh))
        if self.video_item and qw > 0 and qh > 0:
            from PyQt6.QtCore import QSizeF

            self.video_item.setAspectRatioMode(Qt.AspectRatioMode.IgnoreAspectRatio)
            self.video_item.setPos(qx, qy)
            self.video_item.setSize(QSizeF(qw, qh))
        if qw > 0 and qh > 0:
            self.ass_live.set_video_rect(qx, qy, qw, qh)
        if notify and callable(self.on_letterbox_changed):
            self.on_letterbox_changed()

    def letterbox_rect(self) -> tuple[float, float, float, float]:
        """Return last (x, y, w, h) from letterbox layout, or full viewport."""
        lb = getattr(self, "_letterbox", None)
        if lb and lb[2] > 0 and lb[3] > 0:
            return lb
        cw, ch = self._viewport_size()
        return (0.0, 0.0, cw, ch)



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
    import numpy as np
except ImportError:
    np = None  # type: ignore

from src.utils.aspect_fit import fit_rect_keep_aspect
from src.utils.ass_playres import quantize_letterbox
from src.utils.preview_overlay import (
    build_overlay_words,
    find_active_block,
    sorted_positioned_blocks,
)
from src.utils.time_format import format_time
from src.workers.waveform_loader import LIBROSA_AVAILABLE, WaveformLoaderThread

if TYPE_CHECKING:
    from src.models.lyrics import LyricsModel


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

        # Video resolution (width, height) - defaults to 1920x1080
        self.video_resolution: tuple[int, int] = (1920, 1080)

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
        self.play_button: Optional[QToolButton] = None
        self.pause_button: Optional[QToolButton] = None
        self.stop_button: Optional[QToolButton] = None
        self.position_slider: Optional[QSlider] = None
        self._is_seeking = False  # Flag to prevent feedback loop during seek

        # Speed control buttons
        self.speed_decrease_button: Optional[QToolButton] = None
        self.speed_label: Optional[QLabel] = None
        self.speed_increase_button: Optional[QToolButton] = None

        # Timer for updating time indicator
        self.time_timer = QTimer()
        self.time_timer.timeout.connect(self._update_time_indicator)
        self.time_timer.setInterval(100)  # Update every 100ms

        # Waveform loader thread
        self._waveform_loader: Optional[WaveformLoaderThread] = None

        # Graphics view for video / waveform
        self.graphics_view: Optional[VideoGraphicsView] = None

        # Playback speed control
        self._playback_speed = 1.0  # Default speed: 1x (normal)
        self._available_speeds = [0.5, 0.75, 1.0, 1.25, 1.5, 2.0]

        # Project directory for preview loading
        self._project_dir: Optional[Path] = None

        # Live overlay (model-driven fallback) + ASS live soft-subs (Plan A)
        self._blocks_model: Optional["LyricsModel"] = None
        self._sorted_blocks = []
        self._overlay_enabled = True
        self._live_media_path: Optional[str] = None
        self._timing_offset_seconds = 0.0
        self._fill_lead_seconds = 0.0
        self._uppercase_subtitles = False
        self._ass_path: Optional[Path] = None

        self._setup_ui()

    def _setup_ui(self):
        """Set up the UI."""
        layout = QVBoxLayout()
        layout.setContentsMargins(0, 0, 0, 0)
        self.setLayout(layout)

        # Placeholder label (shown when no file is loaded)
        self.placeholder_label = QLabel(
            self.tr("Video Preview") + "\n\n" + self.tr("Load a file to begin")
        )
        self.placeholder_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.placeholder_label.setStyleSheet(
            "color: gray; font-size: 14px; padding: 20px;"
        )
        layout.addWidget(self.placeholder_label)

    def set_project_dir(self, project_dir: Optional[Path]):
        """Set the project directory for preview loading.

        Args:
            project_dir: Path to the project directory
        """
        new_project_dir = Path(project_dir) if project_dir else None

        # If the project directory is changing, clear the current video first
        if self._project_dir != new_project_dir:
            # Clear current video and file path
            if self.media_player:
                self.media_player.stop()
                self.media_player.setSource(QUrl())
            self.current_file_path = None

            # Clear widgets to remove old video display
            self._clear_widgets()

        self._project_dir = new_project_dir

        # Live overlay: prefer original media; burned preview.mp4 is optional
        if not self._project_dir:
            self._live_media_path = None
            self._show_black_background()
        elif self._live_media_path and Path(self._live_media_path).exists():
            self.load_live_media(self._live_media_path)
        else:
            self._show_black_background()

    def _show_black_background(self):
        """Show black background when no preview is available."""
        # Clear current file path
        self.current_file_path = None

        # Clear existing widgets
        self._clear_widgets()

        layout = self.layout()

        # Create graphics view with black background
        self.graphics_view = VideoGraphicsView()
        self.graphics_view.setSizePolicy(
            QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding
        )
        self.graphics_view.setStyleSheet("background-color: black;")
        self.graphics_view.ensure_subtitle_item()
        layout.addWidget(self.graphics_view)

        # Create playback controls (disabled) for consistency
        self._create_playback_controls(layout)
        self._enable_playback_controls(False)

    def load_live_media(self, file_path: str) -> None:
        """Load original project media for live subtitle overlay preview."""
        self._live_media_path = file_path
        self._overlay_enabled = True
        self.load_file(file_path)
        if self.graphics_view is not None:
            self.graphics_view.ass_live.load_media(file_path)
            if self._ass_path is not None:
                self.graphics_view.ass_live.bind_ass(self._ass_path)
        self._refresh_subtitle_overlay()

    def bind_ass_live(self, ass_path: Optional[Path]) -> bool:
        """Attach project ASS for soft-subs live preview. Returns True if native live is on."""
        self._ass_path = Path(ass_path) if ass_path else None
        if self.graphics_view is None:
            return False
        ok = self.graphics_view.ass_live.bind_ass(self._ass_path)
        self._refresh_subtitle_overlay()
        return ok

    def reload_ass_live(self) -> bool:
        """Reload ASS after ensure_project_ass regenerated the file."""
        if self.graphics_view is None:
            return False
        if self._ass_path is not None and self.graphics_view.ass_live.ass_path != self._ass_path:
            ok = self.graphics_view.ass_live.bind_ass(self._ass_path)
        else:
            ok = self.graphics_view.ass_live.reload_ass()
        self._refresh_subtitle_overlay()
        return ok

    def ass_live_active(self) -> bool:
        """True when libass soft-subs are painting (QPainter overlay off)."""
        return bool(self.graphics_view and self.graphics_view.ass_live.active)

    def ass_live_degraded(self) -> bool:
        """True when preview falls back to QPainter (native ASS missing/failed)."""
        if self.graphics_view is None:
            return True
        return self.graphics_view.ass_live.degraded

    def ass_live_backend(self) -> str:
        if self.graphics_view is None:
            return "fake"
        return str(self.graphics_view.ass_live.backend)

    def set_overlay_settings(
        self,
        *,
        timing_offset_seconds: float = 0.0,
        uppercase_subtitles: bool = False,
        fill_lead_seconds: float = 0.0,
    ) -> None:
        """Apply subtitle settings that affect live overlay timing/text."""
        self._timing_offset_seconds = float(timing_offset_seconds or 0.0)
        self._fill_lead_seconds = float(fill_lead_seconds or 0.0)
        self._uppercase_subtitles = bool(uppercase_subtitles)
        self._refresh_subtitle_overlay()

    def update_blocks(self, blocks_model: Optional["LyricsModel"]) -> None:
        """Bind lyrics model for live overlay and refresh current frame."""
        self._blocks_model = blocks_model
        if blocks_model is not None:
            self._sorted_blocks = sorted_positioned_blocks(blocks_model.get_blocks())
        else:
            self._sorted_blocks = []
        self._refresh_subtitle_overlay()

    def _refresh_subtitle_overlay(self, current_time: Optional[float] = None) -> None:
        """Paint ASS live layer or fall back to QPainter overlay."""
        if not self.graphics_view:
            return

        if current_time is None:
            if self.media_player:
                current_time = self.media_player.position() / 1000.0
            else:
                current_time = 0.0

        # Prefer native ASS soft-subs when bound (QPainter overlay is degrade-only).
        if self.graphics_view.ass_live.active:
            self.graphics_view.ensure_subtitle_item().clear()
            x, y, w, h = self.graphics_view.letterbox_rect()
            if w <= 0 or h <= 0:
                self.graphics_view._layout_video_and_ass(notify=False)
                x, y, w, h = self.graphics_view.letterbox_rect()
            qx, qy, fw, fh = quantize_letterbox(x, y, w, h)
            fw, fh = max(1, fw), max(1, fh)
            self.graphics_view.ass_live.paint_at(
                float(current_time),
                frame_w=fw,
                frame_h=fh,
                origin_x=float(qx),
                origin_y=float(qy),
                scene=self.graphics_view.scene,
            )
            return

        self.graphics_view.ass_live.clear_pixmap()
        overlay = self.graphics_view.ensure_subtitle_item()

        if not self._overlay_enabled or not self._blocks_model:
            overlay.clear()
            return

        block = find_active_block(
            self._sorted_blocks,
            current_time,
            self._timing_offset_seconds,
        )
        if block is None:
            overlay.clear()
            return

        styles = self._blocks_model.resolve_block_styles(block)
        styles["position"] = self._blocks_model.resolve_block_position(block)
        words = build_overlay_words(
            block,
            current_time + self._fill_lead_seconds,  # fill paints ahead of voice
            styles,
            uppercase=self._uppercase_subtitles,
            timing_offset_seconds=self._timing_offset_seconds,
        )
        x, y, w, h = self.graphics_view.letterbox_rect()
        overlay.set_content(
            words,
            styles,
            float(w) if w > 0 else float(self.graphics_view.width()),
            float(h) if h > 0 else float(self.graphics_view.height()),
        )
        overlay.setPos(x, y)

    def load_file(self, file_path: str):
        """Load a media file for preview (typically the generated preview.mp4)."""
        if not file_path or not Path(file_path).exists():
            self._show_black_background()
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
                    # Capture video resolution
                    if has_video and clip.size:
                        self.video_resolution = clip.size  # (width, height)
                    clip.close()
                    self.is_video = has_video
                    return
                except Exception:
                    # If MoviePy fails, assume it's video based on extension
                    self.is_video = True
                    # Keep default resolution (1920x1080)
            else:
                self.is_video = True
                # Keep default resolution (1920x1080)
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
                    # Capture video resolution
                    if has_video and clip.size:
                        self.video_resolution = clip.size  # (width, height)
                    clip.close()
                    self.is_video = has_video
                except Exception:
                    self.is_video = False
                    self.duration = 0.0
                    # Keep default resolution for audio (1920x1080)
            else:
                self.is_video = False
                self.duration = 0.0
                # Keep default resolution for audio (1920x1080)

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

        # Set video resolution reference
        self.graphics_view.set_video_resolution(*self.video_resolution)

        # Create video item for graphics scene
        self.video_item = QGraphicsVideoItem()
        # Letterbox is owned by VideoGraphicsView; avoid Qt double-letterbox.
        self.video_item.setAspectRatioMode(Qt.AspectRatioMode.IgnoreAspectRatio)
        self.video_item.nativeSizeChanged.connect(self._on_video_native_size)

        # Add video item to graphics view
        self.graphics_view.set_video_item(self.video_item)
        self.graphics_view.ensure_subtitle_item()
        self.graphics_view.on_letterbox_changed = self._on_letterbox_changed
        self.graphics_view._layout_video_and_ass(notify=False)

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

        # Initialize playback speed
        self.set_playback_speed(self._playback_speed)

        # Emit duration if available
        if self.duration > 0:
            self.duration_changed.emit(self.duration)

    def _on_letterbox_changed(self) -> None:
        """Re-anchor ASS after resize (including while paused)."""
        self._refresh_subtitle_overlay()

    def _on_video_native_size(self, size) -> None:
        """Prefer decoder native size for letterbox aspect (authoritative)."""
        w = int(size.width())
        h = int(size.height())
        if w <= 0 or h <= 0:
            return
        self.video_resolution = (w, h)
        if self.graphics_view is not None:
            self.graphics_view.set_video_resolution(w, h)
            self._refresh_subtitle_overlay()

    def _setup_audio_preview(self, file_path: str):
        """Set up audio preview with waveform.

        Note: Audio preview is only used when loading audio files directly.
        For preview generation, we always use video preview.
        """
        # Clear existing widgets
        self._clear_widgets()

        layout = self.layout()

        # Create graphics view
        self.graphics_view = VideoGraphicsView()
        self.graphics_view.setSizePolicy(
            QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding
        )

        # Set video resolution reference (default 1920x1080 for audio-only)
        self.graphics_view.set_video_resolution(*self.video_resolution)
        self.graphics_view.ensure_subtitle_item()
        self.graphics_view.on_letterbox_changed = self._on_letterbox_changed

        # Create waveform widget
        if PYQTGRAPH_AVAILABLE:
            self.waveform_widget = pg.PlotWidget()
            self.waveform_widget.setLabel("left", self.tr("Amplitude"))
            self.waveform_widget.setLabel("bottom", self.tr("Time (s)"))
            self.waveform_widget.setBackground("white")
            self.waveform_widget.showGrid(x=True, y=True, alpha=0.3)

            # Load and display waveform
            self._load_waveform(file_path)

            # Add waveform to scene as proxy widget
            waveform_proxy = self.graphics_view.scene.addWidget(self.waveform_widget)
            waveform_proxy.setZValue(0)
        else:
            # Fallback: show placeholder if PyQtGraph is not available
            placeholder = QLabel(self.tr("Waveform unavailable (PyQtGraph not installed)"))
            placeholder.setAlignment(Qt.AlignmentFlag.AlignCenter)
            placeholder.setStyleSheet("color: gray; padding: 20px;")
            placeholder_proxy = self.graphics_view.scene.addWidget(placeholder)
            placeholder_proxy.setZValue(0)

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

        # Initialize playback speed
        self.set_playback_speed(self._playback_speed)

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
        loading_text = pg.TextItem(self.tr("Loading waveform..."), color=(100, 150, 200))
        self.waveform_widget.addItem(loading_text)

        # Load waveform in background thread
        self._waveform_loader = WaveformLoaderThread(file_path)
        self._waveform_loader.waveform_loaded.connect(self._on_waveform_loaded)
        self._waveform_loader.loading_failed.connect(self._on_waveform_failed)
        self._waveform_loader.start()

    def _on_waveform_loaded(self, samples, sample_rate: float):
        """Handle waveform data loaded successfully."""
        if not self.waveform_widget:
            return

        if np is None:
            self._on_waveform_failed("numpy no está disponible")
            return

        duration = len(samples) / sample_rate if sample_rate else 0.0
        time_axis = np.linspace(0, duration, len(samples))

        # Store waveform data
        self.waveform_data = samples

        # Plot waveform
        self.waveform_widget.clear()
        self.waveform_widget.plot(
            time_axis, samples, pen=pg.mkPen(color="b", width=1)
        )

        # Update duration
        self.duration = duration
        self.duration_changed.emit(duration)

        # Clean up thread - disconnect signals first to prevent segfaults
        if self._waveform_loader:
            try:
                self._waveform_loader.waveform_loaded.disconnect()
                self._waveform_loader.loading_failed.disconnect()
            except (TypeError, RuntimeError):
                # Signals may already be disconnected, ignore errors
                pass
            self._waveform_loader.deleteLater()
            self._waveform_loader = None

    def _on_waveform_failed(self, error_message: str):
        """Handle waveform loading failure."""
        logger.error("Error loading waveform: %s", error_message)

        if self.waveform_widget:
            # Show error message
            self.waveform_widget.clear()
            error_text = pg.TextItem(self.tr("Could not load the waveform"), color="r")
            self.waveform_widget.addItem(error_text)

        # Clean up thread - disconnect signals first to prevent segfaults
        if self._waveform_loader:
            try:
                self._waveform_loader.waveform_loaded.disconnect()
                self._waveform_loader.loading_failed.disconnect()
            except (TypeError, RuntimeError):
                # Signals may already be disconnected, ignore errors
                pass
            self._waveform_loader.deleteLater()
            self._waveform_loader = None

    def _create_playback_controls(self, parent_layout: QVBoxLayout):
        """Create the transport bar: seek slider over one compact row."""
        if self.play_button is not None:
            return
        from src.ui.icons import icon

        bar = QWidget()
        bar.setObjectName("transportBar")
        bar_layout = QVBoxLayout(bar)
        bar_layout.setContentsMargins(10, 6, 10, 8)
        bar_layout.setSpacing(4)

        self.position_slider = QSlider(Qt.Orientation.Horizontal)
        self.position_slider.setMinimum(0)
        self.position_slider.setMaximum(1000)
        self.position_slider.setValue(0)
        self.position_slider.setEnabled(False)
        self.position_slider.sliderPressed.connect(self._on_slider_pressed)
        self.position_slider.sliderReleased.connect(self._on_slider_released)
        self.position_slider.valueChanged.connect(self._on_slider_value_changed)
        bar_layout.addWidget(self.position_slider)

        row = QHBoxLayout()
        row.setSpacing(6)

        def tool(icon_name: str, tooltip: str, slot) -> QToolButton:
            button = QToolButton()
            button.setProperty("iconButton", True)
            button.setIcon(icon(icon_name))
            button.setIconSize(QSize(18, 18))
            button.setToolTip(tooltip)
            button.clicked.connect(slot)
            button.setEnabled(False)
            return button

        self.stop_button = tool("stop", self.tr("Stop"), self.stop)
        self.play_button = QToolButton()
        self.play_button.setProperty("playButton", True)
        self.play_button.setIconSize(QSize(18, 18))
        self.play_button.setFixedSize(36, 36)
        self.play_button.clicked.connect(self._on_play_pause_clicked)
        self.play_button.setEnabled(False)
        self._set_play_button_state(True)
        # Kept for backward compatibility; the toggle replaces it.
        self.pause_button = None

        self.speed_decrease_button = tool(
            "rewind", self.tr("Decrease playback speed"), self._decrease_speed
        )
        self.speed_label = QLabel("1x")
        self.speed_label.setObjectName("speedLabel")
        self.speed_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.speed_label.setMinimumWidth(44)
        self.speed_label.setToolTip(self.tr("Current playback speed"))
        self.speed_increase_button = tool(
            "fast_forward", self.tr("Increase playback speed"), self._increase_speed
        )

        self.time_label = QLabel("00:00 / 00:00")
        self.time_label.setObjectName("timeLabel")

        row.addWidget(self.play_button)
        row.addWidget(self.stop_button)
        row.addSpacing(10)
        row.addWidget(self.speed_decrease_button)
        row.addWidget(self.speed_label)
        row.addWidget(self.speed_increase_button)
        row.addStretch()
        row.addWidget(self.time_label)
        bar_layout.addLayout(row)
        parent_layout.addWidget(bar)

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

        # Check if video has reached the end
        if duration > 0 and current_pos >= duration - 0.1:  # Small tolerance for timing
            # Video has ended, reset to play state
            if (
                self.media_player.playbackState()
                == QMediaPlayer.PlaybackState.PlayingState
            ):
                self.media_player.pause()
            self._set_play_button_state(True)  # Show play button
            # Reset position to beginning
            self.media_player.setPosition(0)

        current_str = self._format_time(current_pos)
        duration_str = self._format_time(duration)

        self.time_label.setText(f"{current_str} / {duration_str}")

        # Update slider position (if not seeking)
        if not self._is_seeking and self.position_slider and duration > 0:
            position_ratio = current_pos / duration
            slider_value = int(position_ratio * 1000)
            self.position_slider.setValue(slider_value)

        # Subtitles are now embedded in the preview video, no need to update display

    def _format_time(self, seconds: float) -> str:
        """Format time in seconds to MM:SS format."""
        return format_time(seconds)

    def _on_position_changed(self, position: int):
        """Handle media player position changes."""
        position_seconds = position / 1000.0
        self.position_changed.emit(position_seconds)
        self._refresh_subtitle_overlay(position_seconds)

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
            # Subtitles are now embedded in the preview video, no need to update display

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
        logger.error("Media player error: %s", error_string)
        self._show_placeholder(self.tr("Error loading file:") + "\n" + error_string)

    def _clear_widgets(self):
        """Clear all preview widgets."""
        # Cancel any running waveform loader - disconnect signals first
        if self._waveform_loader:
            try:
                self._waveform_loader.waveform_loaded.disconnect()
                self._waveform_loader.loading_failed.disconnect()
            except (TypeError, RuntimeError):
                # Signals may already be disconnected, ignore errors
                pass

            if self._waveform_loader.isRunning():
                self._waveform_loader.quit()
                if not self._waveform_loader.wait(1000):  # Wait up to 1 second
                    # Thread didn't finish in time, terminate it
                    self._waveform_loader.terminate()
                    self._waveform_loader.wait(500)  # Wait a bit more after termination

            self._waveform_loader.deleteLater()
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
        # Find and remove the buttons layout container
        if self.play_button:
            # Get the parent widget (the container with the buttons layout)
            buttons_parent = self.play_button.parent()
            if buttons_parent and buttons_parent != self:
                # Remove the widget from layout
                layout.removeWidget(buttons_parent)
                buttons_parent.setParent(None)
                buttons_parent.deleteLater()

        # Remove position slider
        if self.position_slider:
            layout.removeWidget(self.position_slider)
            self.position_slider.setParent(None)
            self.position_slider.deleteLater()

        # Remove time label
        if self.time_label:
            layout.removeWidget(self.time_label)
            self.time_label.setParent(None)
            self.time_label.deleteLater()

        # Clear all references BEFORE creating new controls
        self.play_button = None
        self.pause_button = None
        self.stop_button = None
        self.position_slider = None
        self.time_label = None
        self.speed_decrease_button = None
        self.speed_label = None
        self.speed_increase_button = None

        # Remove placeholder
        if self.placeholder_label:
            layout.removeWidget(self.placeholder_label)
            self.placeholder_label.setParent(None)
            self.placeholder_label = None

        # Stop and cleanup media player - disconnect signals first to prevent segfaults
        if self.media_player:
            try:
                # Disconnect all signals before cleanup
                self.media_player.positionChanged.disconnect()
                self.media_player.durationChanged.disconnect()
                self.media_player.errorOccurred.disconnect()
            except (TypeError, RuntimeError):
                # Signals may already be disconnected, ignore errors
                pass

            # Stop playback and clear source
            try:
                self.media_player.stop()
                self.media_player.setSource(QUrl())
            except (RuntimeError, AttributeError):
                # Media player may already be destroyed, ignore errors
                pass

            self.media_player = None

        if self.audio_output:
            self.audio_output = None

        # Stop timer (no desconectamos la señal para que siga funcionando
        # cuando se creen de nuevo los controles de reproducción)
        if self.time_timer:
            self.time_timer.stop()

        # Clear waveform data
        self.waveform_data = None

    def _show_placeholder(self, message: str = None):
        """Show placeholder message."""
        self._clear_widgets()
        layout = self.layout()
        if message is None:
            message = self.tr("Video Preview")

        self.placeholder_label = QLabel(message)
        self.placeholder_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.placeholder_label.setStyleSheet(
            "color: gray; font-size: 14px; padding: 20px;"
        )
        layout.addWidget(self.placeholder_label)

    def set_project_state(self, has_project: bool):
        """Update widget state based on project status."""
        if not has_project:
            # Stop and clear media player
            if self.media_player:
                self.media_player.stop()
                self.media_player.setSource(QUrl())
            self.current_file_path = None
            self._show_black_background()
            self._enable_playback_controls(False)

    def _on_play_pause_clicked(self):
        """Handle play/pause button click (toggle)."""
        if not self.media_player:
            return

        # If video is at the end, restart from beginning
        duration = (
            self.media_player.duration() / 1000.0
            if self.media_player.duration() > 0
            else self.duration
        )
        current_pos = self.media_player.position() / 1000.0

        if duration > 0 and current_pos >= duration - 0.1:
            # Video has ended, restart from beginning
            self.media_player.setPosition(0)
            self.media_player.play()
            self._set_play_button_state(False)  # Show pause
        elif (
            self.media_player.playbackState() == QMediaPlayer.PlaybackState.PlayingState
        ):
            # Currently playing, pause it
            self.media_player.pause()
            self._set_play_button_state(True)  # Show play
        else:
            # Currently paused/stopped, play it
            self.media_player.play()
            self._set_play_button_state(False)  # Show pause

    def _set_play_button_state(self, show_play: bool):
        """Update play button to show play or pause state.

        Args:
            show_play: If True, show play button. If False, show pause button.
        """
        if not self.play_button:
            return
        from src.ui.icons import icon

        self.play_button.setIcon(icon("play" if show_play else "pause", "#ffffff"))
        self.play_button.setToolTip(
            self.tr("Play (Space)") if show_play else self.tr("Pause (Space)")
        )

    def changeEvent(self, event: QEvent):
        """Handle language change events."""
        if event.type() == QEvent.Type.LanguageChange:
            self._retranslate_ui()
        super().changeEvent(event)

    def _retranslate_ui(self):
        """Retranslate UI elements when language changes."""
        if self.play_button:
            is_playing = (
                self.media_player
                and self.media_player.playbackState()
                == QMediaPlayer.PlaybackState.PlayingState
            )
            self._set_play_button_state(not is_playing)
        if self.stop_button:
            self.stop_button.setToolTip(self.tr("Stop"))
        if self.speed_decrease_button:
            self.speed_decrease_button.setToolTip(self.tr("Decrease playback speed"))
        if self.speed_increase_button:
            self.speed_increase_button.setToolTip(self.tr("Increase playback speed"))
        if self.speed_label:
            self.speed_label.setToolTip(self.tr("Current playback speed"))

    def play(self):
        """Start playback."""
        if self.media_player:
            self.media_player.play()
            self._set_play_button_state(False)  # Show pause

    def pause(self):
        """Pause playback."""
        if self.media_player:
            self.media_player.pause()
            self._set_play_button_state(True)  # Show play

    def stop(self):
        """Stop playback."""
        if self.media_player:
            self.media_player.stop()
            self._set_play_button_state(True)  # Show play
            # Reset position
            if self.position_slider:
                self.position_slider.setValue(0)
            if self.time_label:
                self.time_label.setText("00:00 / " + self._format_time(self.duration))

    def _enable_playback_controls(self, enabled: bool):
        """Enable or disable playback controls."""
        if self.play_button:
            self.play_button.setEnabled(enabled and self.current_file_path is not None)
        if self.stop_button:
            self.stop_button.setEnabled(enabled and self.current_file_path is not None)
        if self.position_slider:
            self.position_slider.setEnabled(
                enabled and self.current_file_path is not None
            )
        if self.speed_decrease_button:
            self.speed_decrease_button.setEnabled(
                enabled and self.current_file_path is not None
            )
        if self.speed_increase_button:
            self.speed_increase_button.setEnabled(
                enabled and self.current_file_path is not None
            )

    def set_position(self, position: float):
        """Set playback position in seconds."""
        if self.media_player:
            self.media_player.setPosition(int(position * 1000))
            self._refresh_subtitle_overlay(position)

    def get_current_file_path(self) -> Optional[str]:
        """Get the path of the currently loaded file."""
        return self.current_file_path

    def set_playback_speed(self, speed: float):
        """
        Set playback speed.

        Args:
            speed: Playback speed multiplier (e.g., 0.5 for half speed, 2.0 for double speed)
        """
        self._playback_speed = speed
        if self.media_player:
            self.media_player.setPlaybackRate(speed)
        if self.speed_label:
            # Format speed: show 1 decimal for values like 1.0, 1.5, 2.0, or 2 decimals for others
            if speed == int(speed):
                self.speed_label.setText(f"{int(speed)}x")
            elif speed * 10 == int(speed * 10):
                self.speed_label.setText(f"{speed:.1f}x")
            else:
                self.speed_label.setText(f"{speed:.2f}x")
        # Update button states
        self._update_speed_buttons_state()

    def _increase_speed(self):
        """Increase playback speed."""
        current_idx = (
            self._available_speeds.index(self._playback_speed)
            if self._playback_speed in self._available_speeds
            else 2
        )
        if current_idx < len(self._available_speeds) - 1:
            new_speed = self._available_speeds[current_idx + 1]
            self.set_playback_speed(new_speed)

    def _decrease_speed(self):
        """Decrease playback speed."""
        current_idx = (
            self._available_speeds.index(self._playback_speed)
            if self._playback_speed in self._available_speeds
            else 2
        )
        if current_idx > 0:
            new_speed = self._available_speeds[current_idx - 1]
            self.set_playback_speed(new_speed)

    def _update_speed_buttons_state(self):
        """Update the enabled state of speed control buttons."""
        if not self.speed_decrease_button or not self.speed_increase_button:
            return

        current_idx = (
            self._available_speeds.index(self._playback_speed)
            if self._playback_speed in self._available_speeds
            else 2
        )

        # Disable decrease button if at minimum speed
        self.speed_decrease_button.setEnabled(current_idx > 0)
        # Disable increase button if at maximum speed
        self.speed_increase_button.setEnabled(
            current_idx < len(self._available_speeds) - 1
        )

    def closeEvent(self, event):
        """Handle widget close event - ensure proper cleanup to prevent segfaults."""
        # Clean up all resources before closing
        self._clear_widgets()

        # Process any pending events to ensure cleanup completes
        from PyQt6.QtWidgets import QApplication

        QApplication.processEvents()

        # Accept the close event
        event.accept()
