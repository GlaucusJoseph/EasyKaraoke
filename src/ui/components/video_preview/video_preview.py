"""Video preview component (full implementation).

Phase 5.1 (PLAN_CANVAS_BASE.md):
- Replace placeholder while keeping *exact* public interface used by the UI.
- Internally uses:
  - CanvasRenderer for composition (video + lyrics overlays)
  - OpenGLPreviewWidget for displaying composed frames
  - QMediaPlayer for audio playback and timing (position/duration signals)
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Optional

from PySide6.QtCore import Qt, Signal, Slot
from PySide6.QtWidgets import (
    QHBoxLayout,
    QLabel,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from src.core.canvas_renderer import CanvasRenderer
from src.ui.components.video_preview.opengl_preview import OpenGLPreviewWidget
from src.utils.media_utils import is_video_file

try:
    from PySide6.QtCore import QUrl
    from PySide6.QtMultimedia import QAudioOutput, QMediaPlayer

    QT_MULTIMEDIA_AVAILABLE = True
except Exception:  # pragma: no cover
    QUrl = None  # type: ignore
    QAudioOutput = None  # type: ignore
    QMediaPlayer = None  # type: ignore
    QT_MULTIMEDIA_AVAILABLE = False

if TYPE_CHECKING:
    from src.models import LyricsModel


class VideoPreview(QWidget):
    """Preview widget that keeps compatibility with the existing UI."""

    # Señales (DEBEN mantenerse)
    position_changed = Signal(float)  # seconds
    duration_changed = Signal(float)  # seconds

    def __init__(self, parent=None):
        super().__init__(parent)

        self._current_file_path: Optional[str] = None
        self._playback_speed: float = 1.0

        # Canvas renderer used by preview (low-res by default for speed)
        self.canvas_renderer = CanvasRenderer(960, 540)

        # OpenGL preview widget (async rendering via QThread internally)
        self.opengl_widget = OpenGLPreviewWidget(canvas_renderer=self.canvas_renderer)

        # QMediaPlayer for audio playback and timing
        self._media_player: Optional["QMediaPlayer"] = None
        self._audio_output: Optional["QAudioOutput"] = None

        layout = QVBoxLayout()
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self.opengl_widget)

        if not QT_MULTIMEDIA_AVAILABLE:
            # Keep UI usable even if multimedia backend isn't present.
            label = QLabel(
                "QtMultimedia no está disponible.\n"
                "El preview puede renderizar frames, pero no habrá reproducción de audio."
            )
            label.setAlignment(Qt.AlignmentFlag.AlignCenter)
            label.setStyleSheet("color: orange; padding: 10px;")
            layout.addWidget(label)
        else:
            self._audio_output = QAudioOutput(self)
            self._media_player = QMediaPlayer(self)
            self._media_player.setAudioOutput(self._audio_output)

            self._media_player.positionChanged.connect(self._on_position_changed)
            self._media_player.durationChanged.connect(self._on_duration_changed)
            self._media_player.playbackStateChanged.connect(
                self._on_playback_state_changed
            )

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

        # Configure CanvasRenderer based on media type
        if is_video_file(file_path):
            self._setup_video_preview(file_path)
        else:
            self._setup_audio_preview(file_path)

        # Configure media player (audio timing + playback)
        if self._media_player is not None and QUrl is not None:
            self._media_player.setPlaybackRate(self._playback_speed)
            self._media_player.setSource(QUrl.fromLocalFile(file_path))

        # Update control buttons
        self._update_control_buttons_state()

        # Force a render at t=0
        self.opengl_widget.update_time(0.0)

    def update_blocks(self, blocks_model: "LyricsModel") -> None:
        """Mantener esta interfaz exactamente."""

        self.canvas_renderer.set_lyrics_model(blocks_model)
        # Re-render at current playback time if possible
        t = self._get_current_time_seconds()
        self.opengl_widget.update_time(t)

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

        # Drive both audio clock and preview.
        if self._media_player is not None:
            self._media_player.setPosition(int(round(t * 1000.0)))
        self.opengl_widget.update_time(t)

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

        # Keep the preview consistent
        self.opengl_widget.update_time(0.0)

    def set_project_state(self, has_project: bool) -> None:
        """Mantener esta interfaz exactamente."""

        if not has_project:
            self.stop()
            self._current_file_path = None
            self.canvas_renderer.set_lyrics_model(None)
            self._update_control_buttons_state()

    # -------- Internals --------

    def _setup_control_buttons(self, parent_layout: QVBoxLayout) -> None:
        """Set up playback control buttons."""
        controls_layout = QHBoxLayout()
        controls_layout.setContentsMargins(5, 5, 5, 5)

        # Play/Pause button (toggles)
        self.play_pause_btn = QPushButton(self.tr("▶ Play"))
        self.play_pause_btn.setEnabled(False)  # Disabled until file is loaded
        self.play_pause_btn.clicked.connect(self._on_play_pause_clicked)
        controls_layout.addWidget(self.play_pause_btn)

        # Stop button
        self.stop_btn = QPushButton(self.tr("⏹ Stop"))
        self.stop_btn.setEnabled(False)  # Disabled until file is loaded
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
        has_file = bool(self._current_file_path)
        self.play_pause_btn.setEnabled(has_file)
        self.stop_btn.setEnabled(has_file)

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

    def _setup_video_preview(self, file_path: str) -> None:
        # Video component: frames are extracted via FFmpeg inside CanvasRenderer.
        self.canvas_renderer.set_video_component(file_path)

    def _setup_audio_preview(self, file_path: str) -> None:
        # Audio-only: canvas background + lyrics overlays.
        self.canvas_renderer.set_audio_component(file_path)

    def _get_current_time_seconds(self) -> float:
        if self._media_player is None:
            return 0.0
        return float(self._media_player.position()) / 1000.0

    @Slot(int)
    def _on_position_changed(self, pos_ms: int) -> None:
        t = float(pos_ms) / 1000.0
        self.position_changed.emit(t)
        self.opengl_widget.update_time(t)

    @Slot(int)
    def _on_duration_changed(self, dur_ms: int) -> None:
        self.duration_changed.emit(float(dur_ms) / 1000.0)
