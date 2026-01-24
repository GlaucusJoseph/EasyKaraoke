"""Video preview component (full implementation).

Uses generated preview strategy:
- User clicks "Generar Preview" to create a lightweight preview video
- Preview video is played using QMediaPlayer
- This is simpler and more reliable than real-time rendering
"""

from __future__ import annotations

import logging
import tempfile
from typing import TYPE_CHECKING, Optional

from PySide6.QtCore import Qt, QThread, Signal, Slot
from PySide6.QtWidgets import (
    QHBoxLayout,
    QLabel,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from src.core.canvas_renderer import CanvasRenderer
from src.core.ffmpeg_video_generator import (
    FFmpegVideoGenerator,
    FFmpegVideoGeneratorError,
)
from src.utils.media_utils import is_video_file

logger = logging.getLogger(__name__)

# Try to import QtMultimedia components separately for better error handling
try:
    from PySide6.QtCore import QUrl

    QURL_AVAILABLE = True
except ImportError:
    QUrl = None  # type: ignore
    QURL_AVAILABLE = False

try:
    from PySide6.QtMultimedia import QAudioOutput, QMediaPlayer

    QMEDIAPLAYER_AVAILABLE = True
except ImportError:
    QAudioOutput = None  # type: ignore
    QMediaPlayer = None  # type: ignore
    QMEDIAPLAYER_AVAILABLE = False

try:
    from PySide6.QtMultimediaWidgets import QVideoWidget

    QVIDEOWIDGET_AVAILABLE = True
except ImportError:
    # QVideoWidget might be in different module in some PySide6 versions
    try:
        from PySide6.QtMultimedia import QVideoWidget

        QVIDEOWIDGET_AVAILABLE = True
    except ImportError:
        QVideoWidget = None  # type: ignore
        QVIDEOWIDGET_AVAILABLE = False

QT_MULTIMEDIA_AVAILABLE = QMEDIAPLAYER_AVAILABLE and QURL_AVAILABLE

if TYPE_CHECKING:
    from src.models import LyricsModel


class _PreviewGeneratorThread(QThread):
    """Thread for generating preview video (non-blocking UI)."""

    progress = Signal(float)  # 0.0-1.0
    finished = Signal(bool, str, str)  # success, error_message, video_path

    def __init__(
        self,
        generator: FFmpegVideoGenerator,
        output_path: str,
        fps: float,
        parent=None,
    ):
        super().__init__(parent)
        self.generator = generator
        self.output_path = output_path
        self.fps = float(fps)

    def run(self) -> None:
        try:

            def progress_cb(p: float) -> None:
                self.progress.emit(float(p))

            success = self.generator.generate_video(
                self.output_path, fps=self.fps, progress_callback=progress_cb
            )
            if success:
                self.finished.emit(True, "", self.output_path)
            else:
                self.finished.emit(False, "Preview generation cancelled", "")
        except FFmpegVideoGeneratorError as e:
            self.finished.emit(False, str(e), "")
        except Exception as e:
            logger.exception("Unexpected error during preview generation")
            self.finished.emit(False, f"Unexpected error: {e}", "")

    def cancel(self) -> None:
        if self.generator:
            self.generator.cancel()


class VideoPreview(QWidget):
    """Preview widget that keeps compatibility with the existing UI."""

    # Señales (DEBEN mantenerse)
    position_changed = Signal(float)  # seconds
    duration_changed = Signal(float)  # seconds

    def __init__(self, parent=None):
        super().__init__(parent)

        self._current_file_path: Optional[str] = None
        self._playback_speed: float = 1.0
        self._preview_video_path: Optional[str] = (
            None  # Path to generated preview video
        )

        # Canvas renderer used for preview generation (low-res for speed)
        # Use same logic as ExportVideoDialog but with lower resolution
        self.canvas_renderer = CanvasRenderer(
            640, 360
        )  # 16:9 aspect ratio, good balance

        # Video generator (same as ExportVideoDialog)
        self.video_generator: Optional[FFmpegVideoGenerator] = None

        # QMediaPlayer for video playback
        self._media_player: Optional["QMediaPlayer"] = None
        self._audio_output: Optional["QAudioOutput"] = None
        self._video_widget: Optional["QVideoWidget"] = None

        # Preview generation thread
        self._preview_thread: Optional[_PreviewGeneratorThread] = None

        layout = QVBoxLayout()
        layout.setContentsMargins(0, 0, 0, 0)

        if not QT_MULTIMEDIA_AVAILABLE:
            # Keep UI usable even if multimedia backend isn't present.
            label = QLabel(
                "QtMultimedia no está disponible.\n"
                "El preview requiere QtMultimedia para funcionar."
            )
            label.setAlignment(Qt.AlignmentFlag.AlignCenter)
            label.setStyleSheet("color: orange; padding: 10px;")
            layout.addWidget(label)
            self._video_widget = None
            self._media_player = None
            self._audio_output = None
        else:
            # Video widget for displaying generated preview (if available)
            if QVIDEOWIDGET_AVAILABLE and QVideoWidget is not None:
                self._video_widget = QVideoWidget(self)
                layout.addWidget(self._video_widget)
            else:
                # Fallback: just show a label if QVideoWidget is not available
                label = QLabel(
                    "QVideoWidget no está disponible.\n"
                    "El preview de video no se puede mostrar, pero el audio funcionará."
                )
                label.setAlignment(Qt.AlignmentFlag.AlignCenter)
                label.setStyleSheet("color: orange; padding: 10px;")
                layout.addWidget(label)
                self._video_widget = None

            self._audio_output = QAudioOutput(self)
            self._media_player = QMediaPlayer(self)
            self._media_player.setAudioOutput(self._audio_output)
            if self._video_widget is not None:
                self._media_player.setVideoOutput(self._video_widget)

            self._media_player.positionChanged.connect(self._on_position_changed)
            self._media_player.durationChanged.connect(self._on_duration_changed)
            self._media_player.playbackStateChanged.connect(
                self._on_playback_state_changed
            )

        # Progress bar for preview generation
        self._progress_bar = QProgressBar()
        self._progress_bar.setRange(0, 100)
        self._progress_bar.setValue(0)
        self._progress_bar.setVisible(False)
        layout.addWidget(self._progress_bar)

        # Control buttons
        self._setup_control_buttons(layout)

        self.setLayout(layout)

    # -------- Public interface (must stay compatible) --------

    @property
    def current_file_path(self) -> Optional[str]:
        return self._current_file_path

    @property
    def media_player(self) -> Optional["QMediaPlayer"]:
        return self._media_player

    def get_current_file_path(self) -> Optional[str]:
        """Backward-compatible accessor (some code still uses this name)."""

        return self._current_file_path

    def load_file(self, file_path: str) -> None:
        """Mantener esta interfaz exactamente."""

        self.stop()
        self._current_file_path = file_path

        # Use same logic as ExportVideoDialog for configuring CanvasRenderer
        self._configure_canvas_renderer(file_path)

        # Clear any existing preview video
        self._preview_video_path = None
        if self._media_player is not None and QUrl is not None:
            self._media_player.setSource(QUrl())

        # Update control buttons
        self._update_control_buttons_state()

    def update_blocks(self, blocks_model: "LyricsModel") -> None:
        """Mantener esta interfaz exactamente."""

        # Use same style loading logic as ExportVideoDialog
        self._load_project_styles_into_model(blocks_model)
        self.canvas_renderer.set_lyrics_model(blocks_model)

        # Invalidate preview video - user needs to regenerate
        self._preview_video_path = None
        if self._media_player is not None:
            self._media_player.setSource(QUrl())
        self._update_control_buttons_state()

    def set_playback_speed(self, speed: float) -> None:
        """Mantener esta interfaz exactamente."""

        try:
            self._playback_speed = float(speed)
        except Exception:
            self._playback_speed = 1.0

        if self._media_player is not None:
            self._media_player.setPlaybackRate(self._playback_speed)

    def set_position(self, position: float) -> None:
        """Mantener esta interfaz exactamente.

        Args:
            position: seconds
        """

        t = float(position)

        # Seek in video player
        if self._media_player is not None:
            self._media_player.setPosition(int(round(t * 1000.0)))

    def play(self) -> None:
        """Mantener esta interfaz exactamente."""

        if self._media_player is None or not self._current_file_path:
            return
        self._media_player.play()

    def pause(self) -> None:
        """Mantener esta interfaz exactamente."""

        if self._media_player is None:
            return
        self._media_player.pause()

    def stop(self) -> None:
        """Mantener esta interfaz exactamente."""

        if self._media_player is not None:
            self._media_player.stop()
            self._media_player.setPosition(0)

    def set_project_state(self, has_project: bool) -> None:
        """Mantener esta interfaz exactamente."""

        if not has_project:
            self.stop()
            self._current_file_path = None
            self.canvas_renderer.set_lyrics_model(None)
            self.video_generator = None  # Clean up video generator
            self._preview_video_path = None
            if self._media_player is not None:
                self._media_player.setSource(QUrl())
            self._update_control_buttons_state()

    # -------- Internals --------

    def _configure_canvas_renderer(self, file_path: str) -> None:
        """Configure canvas renderer using same logic as ExportVideoDialog."""
        try:
            if is_video_file(file_path):
                self.canvas_renderer.set_video_component(file_path)
            else:
                self.canvas_renderer.set_audio_component(file_path)
        except Exception as e:
            logger.error("Failed to configure canvas renderer: %s", e)
            # Don't show dialog in preview, just log error

    def _load_project_styles_into_model(self, blocks_model: "LyricsModel") -> None:
        """Load project styles into model using same logic as ExportVideoDialog."""
        if not blocks_model:
            return

        # Try to get project data from parent MainWindow
        project_manager = None
        if hasattr(self.parent(), "project_manager"):
            project_manager = self.parent().project_manager
        elif hasattr(self.parent(), "parent") and hasattr(
            self.parent().parent(), "project_manager"
        ):
            project_manager = self.parent().parent().project_manager

        if project_manager and project_manager.is_project_open:
            project_data = project_manager.get_project_data() or {}
            blocks_model.global_styles = project_data.get("global_styles", {}) or {}
            blocks_model.set_groups(project_data.get("groups", {}) or {})
            logger.info(
                "Loaded project styles for preview: global_styles keys=%s, groups=%s",
                list(blocks_model.global_styles.keys()),
                list(blocks_model.get_groups_config().keys()),
            )

    def _setup_control_buttons(self, parent_layout: QVBoxLayout) -> None:
        """Set up playback control buttons."""
        controls_layout = QHBoxLayout()
        controls_layout.setContentsMargins(5, 5, 5, 5)

        # Generate Preview button
        self.generate_preview_btn = QPushButton(self.tr("🎬 Generar Preview"))
        self.generate_preview_btn.clicked.connect(self._on_generate_preview_clicked)
        controls_layout.addWidget(self.generate_preview_btn)

        # Play/Pause button (toggles)
        self.play_pause_btn = QPushButton(self.tr("▶ Play"))
        self.play_pause_btn.setEnabled(False)  # Disabled until preview is generated
        self.play_pause_btn.clicked.connect(self._on_play_pause_clicked)
        controls_layout.addWidget(self.play_pause_btn)

        # Stop button
        self.stop_btn = QPushButton(self.tr("⏹ Stop"))
        self.stop_btn.setEnabled(False)  # Disabled until preview is generated
        self.stop_btn.clicked.connect(self.stop)
        controls_layout.addWidget(self.stop_btn)

        controls_layout.addStretch()

        parent_layout.addLayout(controls_layout)

    def _on_play_pause_clicked(self) -> None:
        """Toggle play/pause."""
        if self._media_player is None:
            return

        state = self._media_player.playbackState()
        if state == self._media_player.PlaybackState.PlayingState:
            self.pause()
        else:
            self.play()

    def _update_control_buttons_state(self) -> None:
        """Update control buttons based on media player state."""
        has_preview = bool(self._preview_video_path)
        self.play_pause_btn.setEnabled(has_preview)
        self.stop_btn.setEnabled(has_preview)

        if self._media_player is None:
            self.play_pause_btn.setText(self.tr("▶ Play"))
            return

        state = self._media_player.playbackState()
        if state == self._media_player.PlaybackState.PlayingState:
            self.play_pause_btn.setText(self.tr("⏸ Pausa"))
        else:
            self.play_pause_btn.setText(self.tr("▶ Play"))

    @Slot()
    def _on_playback_state_changed(self) -> None:
        """Update UI when playback state changes."""
        self._update_control_buttons_state()

    def _get_current_time_seconds(self) -> float:
        if self._media_player is None:
            return 0.0
        return float(self._media_player.position()) / 1000.0

    def _on_generate_preview_clicked(self) -> None:
        """Generate preview video using same logic as ExportVideoDialog."""
        # Validate current file
        if not self._current_file_path:
            QMessageBox.warning(
                self,
                self.tr("Sin Archivo"),
                self.tr("Por favor carga un archivo de audio o video primero."),
            )
            return

        # Reconfigure canvas renderer (same as export dialog)
        self._configure_canvas_renderer(self._current_file_path)

        # Validate canvas renderer is configured (same as export dialog)
        duration = self.canvas_renderer.get_duration()
        if duration <= 0:
            QMessageBox.warning(
                self,
                self.tr("Error"),
                self.tr(
                    "No hay archivo de media configurado o la duración es inválida.\n\n"
                    "Asegúrate de haber cargado un archivo de audio o video."
                ),
            )
            return

        # Ensure project styles are loaded into lyrics model (same as export dialog)
        if self.canvas_renderer.lyrics_model:
            self._load_project_styles_into_model(self.canvas_renderer.lyrics_model)

        # Create temporary file for preview
        with tempfile.NamedTemporaryFile(
            suffix=".mp4", delete=False, dir=tempfile.gettempdir()
        ) as tmp:
            preview_path = tmp.name

        # Create video generator (same pattern as export dialog, just lower quality)
        try:
            # Use lower quality settings for preview: 15 FPS, 640x360
            self.video_generator = FFmpegVideoGenerator(self.canvas_renderer)
        except FFmpegVideoGeneratorError as e:
            QMessageBox.critical(
                self,
                self.tr("Error"),
                self.tr("No se pudo inicializar el generador: %s") % str(e),
            )
            return

        # Start preview generation in background thread (same pattern as export dialog)
        preview_fps = 15.0  # Good balance between quality and speed
        self._preview_thread = _PreviewGeneratorThread(
            self.video_generator, preview_path, preview_fps, self
        )
        self._preview_thread.progress.connect(self._on_preview_progress)
        self._preview_thread.finished.connect(self._on_preview_finished)
        self._preview_thread.start()

        # Update UI (same as export dialog)
        self.generate_preview_btn.setEnabled(False)
        self._progress_bar.setVisible(True)
        self._progress_bar.setValue(0)

    @Slot(float)
    def _on_preview_progress(self, progress: float) -> None:
        """Update progress bar during preview generation."""
        self._progress_bar.setValue(int(round(progress * 100)))

    @Slot(bool, str, str)
    def _on_preview_finished(
        self, success: bool, error_message: str, video_path: str
    ) -> None:
        """Handle preview generation completion."""
        # Clean up (same pattern as ExportVideoDialog)
        self.generate_preview_btn.setEnabled(True)
        self._progress_bar.setVisible(False)
        self.video_generator = None  # Clean up generator

        if success:
            self._preview_video_path = video_path
            # Load preview video in media player
            if self._media_player is not None and QUrl is not None:
                self._media_player.setSource(QUrl.fromLocalFile(video_path))
                self._media_player.setPlaybackRate(self._playback_speed)
            self._update_control_buttons_state()
            # Don't show message box - just enable controls
        else:
            QMessageBox.critical(
                self,
                self.tr("Error"),
                self.tr("Error al generar preview: %s") % error_message,
            )

    @Slot(int)
    def _on_position_changed(self, pos_ms: int) -> None:
        t = float(pos_ms) / 1000.0
        self.position_changed.emit(t)

    @Slot(int)
    def _on_duration_changed(self, dur_ms: int) -> None:
        self.duration_changed.emit(float(dur_ms) / 1000.0)
