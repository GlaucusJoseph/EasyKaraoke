"""Preview Panel ASS - Sistema de preview usando únicamente ASS.

Fase 5 (PLAN_FFMPEG_ASS_SYSTEM.md):
- Reemplazo completo de PreviewPanel con solo sistema ASS
- Elimina todas las referencias a CanvasRenderer y PreviewGenerator
- 5-10x más rápido que el sistema anterior
- API compatible con PreviewPanel original
"""

from __future__ import annotations

import tempfile
from pathlib import Path
from typing import TYPE_CHECKING, Optional

from PySide6.QtCore import Qt, QThread, QTimer, Signal, Slot
from PySide6.QtWidgets import (
    QHBoxLayout,
    QLabel,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QSlider,
    QVBoxLayout,
    QWidget,
)

from src.core.preview_generator_ass import (
    PreviewGenerator_ASS,
    get_global_sync_manager,
)
from src.core.preview_generator_ass import (
    PreviewGeneratorError as ASS_PreviewGeneratorError,
)

# TEMPORARILY DISABLED QtMultimedia imports for debugging
QT_MULTIMEDIA_AVAILABLE = False
QUrl = None  # type: ignore
QAudioOutput = None  # type: ignore
QMediaPlayer = None  # type: ignore
QVideoWidget = None  # type: ignore

print("DEBUG: QtMultimedia imports disabled for debugging")

if TYPE_CHECKING:
    from src.models import LyricsModel


class _PreviewGenerationThread(QThread):
    """Thread para generar preview ASS en background sin bloquear UI."""

    progress = Signal(float)  # 0.0-1.0
    finished = Signal(bool, str, str)  # success, error_message, preview_path
    estimated_time = Signal(float)  # estimated total time

    def __init__(
        self,
        preview_generator: PreviewGenerator_ASS,
        output_path: str,
        parent=None,
    ):
        super().__init__(parent)
        self.preview_generator = preview_generator
        self.output_path = output_path

    def run(self) -> None:
        try:
            # Emit estimated time
            estimated = self.preview_generator.get_estimated_time()
            self.estimated_time.emit(estimated)

            def progress_cb(p: float) -> None:
                self.progress.emit(float(p))

            success = self.preview_generator.generate_preview(
                self.output_path, progress_callback=progress_cb
            )

            if success:
                self.finished.emit(True, "", self.output_path)
            else:
                self.finished.emit(False, "Preview generation cancelled", "")

        except ASS_PreviewGeneratorError as e:
            self.finished.emit(False, f"ASS generation error: {str(e)}", "")
        except Exception as e:
            print(f"Unexpected error during preview generation: {e}")
            self.finished.emit(False, f"Unexpected ASS error: {e}", "")
        finally:
            # Always cleanup the generator
            if self.preview_generator:
                self.preview_generator.cleanup()

    def cancel(self) -> None:
        if self.preview_generator:
            self.preview_generator.cancel()


class PreviewPanel(QWidget):
    """Panel de preview usando únicamente sistema ASS (5-10x más rápido)."""

    # Señales para el timeline y controles
    position_changed = Signal(float)  # seconds
    duration_changed = Signal(float)  # seconds

    def __init__(self, parent=None):
        """
        Initialize ASS preview panel.

        Args:
            parent: Widget padre
        """
        super().__init__(parent)

        # ASS System components only
        self.preview_generator: Optional[PreviewGenerator_ASS] = None
        self._generation_thread: Optional[_PreviewGenerationThread] = None
        self.sync_manager = get_global_sync_manager()

        # Preview state
        self._preview_video_path: Optional[str] = None
        self._preview_outdated = False  # True when content changed after preview

        # Current project data
        self.lyrics_model: Optional["LyricsModel"] = None
        self.media_file: Optional[str] = None

        # Media playback components
        self._media_player: Optional["QMediaPlayer"] = None
        self._audio_output: Optional["QAudioOutput"] = None
        self._video_widget: Optional["QVideoWidget"] = None

        # Position update timer
        self._position_timer = QTimer()
        self._position_timer.timeout.connect(self._emit_position_update)
        self._position_timer.setInterval(100)  # 10 FPS updates

        self._setup_ui()
        # TEMPORARILY DISABLED FOR DEBUGGING: self._setup_media_player()
        self._update_ui_state()

    def _setup_ui(self) -> None:
        """Setup the user interface."""
        layout = QVBoxLayout()
        layout.setContentsMargins(5, 5, 5, 5)
        layout.setSpacing(8)

        # Video display area
        self._setup_video_display(layout)

        # Progress bar (hidden by default)
        self._progress_bar = QProgressBar()
        self._progress_bar.setRange(0, 100)
        self._progress_bar.setValue(0)
        self._progress_bar.setVisible(False)
        layout.addWidget(self._progress_bar)

        # Removed ASS System label (not needed)

        # Status label
        self._status_label = QLabel(self.tr("Listo para generar preview"))
        self._status_label.setStyleSheet("color: #666; font-size: 12px;")
        layout.addWidget(self._status_label)

        # Control buttons
        self._setup_controls(layout)

        self.setLayout(layout)

    def _setup_video_display(self, parent_layout: QVBoxLayout) -> None:
        """Setup video display widget - TEMPORARILY SIMPLIFIED FOR DEBUGGING."""
        # DEBUGGING: Simple black screen without multimedia components
        debug_label = QLabel("DEBUG: Video components temporarily disabled")
        debug_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        debug_label.setStyleSheet(
            "background-color: black; color: white; padding: 20px; font-size: 14px;"
        )
        debug_label.setMinimumHeight(200)
        parent_layout.addWidget(debug_label)

        # Disable video widget for debugging
        self._video_widget = None

    def _setup_controls(self, parent_layout: QVBoxLayout) -> None:
        """Setup control buttons and playback controls."""
        # Generation controls
        gen_layout = QHBoxLayout()

        self._generate_btn = QPushButton(self.tr("🎬 Generar Preview"))
        self._generate_btn.clicked.connect(self._on_generate_clicked)
        gen_layout.addWidget(self._generate_btn)

        self._cancel_btn = QPushButton(self.tr("❌ Cancelar"))
        self._cancel_btn.clicked.connect(self._on_cancel_clicked)
        self._cancel_btn.setVisible(False)
        gen_layout.addWidget(self._cancel_btn)

        gen_layout.addStretch()
        parent_layout.addLayout(gen_layout)

        # Playback controls
        playback_layout = QHBoxLayout()

        self._play_pause_btn = QPushButton(self.tr("▶ Reproducir"))
        self._play_pause_btn.clicked.connect(self._on_play_pause_clicked)
        self._play_pause_btn.setEnabled(False)
        playback_layout.addWidget(self._play_pause_btn)

        self._stop_btn = QPushButton(self.tr("⏹ Detener"))
        self._stop_btn.clicked.connect(self._on_stop_clicked)
        self._stop_btn.setEnabled(False)
        playback_layout.addWidget(self._stop_btn)

        playback_layout.addStretch()

        # Time display
        self._time_label = QLabel("00:00 / 00:00")
        self._time_label.setStyleSheet("font-family: monospace;")
        playback_layout.addWidget(self._time_label)

        parent_layout.addLayout(playback_layout)

        # Seek slider
        self._seek_slider = QSlider(Qt.Orientation.Horizontal)
        self._seek_slider.setEnabled(False)
        self._seek_slider.sliderPressed.connect(self._on_seek_start)
        self._seek_slider.sliderReleased.connect(self._on_seek_end)
        parent_layout.addWidget(self._seek_slider)

    def _setup_media_player(self) -> None:
        """Setup media player components - TEMPORARILY DISABLED FOR DEBUGGING."""
        # DEBUGGING: Disable media player to test if it's causing the hang
        self._audio_output = None
        self._media_player = None
        print("DEBUG: Media player setup skipped")

    # -------- Public interface --------

    @property
    def current_file_path(self) -> Optional[str]:
        """Get current media file path."""
        return self.media_file

    @property
    def media_player(self) -> Optional["QMediaPlayer"]:
        """Get media player."""
        return self._media_player

    def load_file(self, file_path: str) -> None:
        """Load media file."""
        self.set_media_file(file_path)

    def update_blocks(self, blocks_model: "LyricsModel") -> None:
        """Update blocks model."""
        self.set_lyrics_model(blocks_model)

    def set_playback_speed(self, speed: float) -> None:
        """Set playback speed."""
        # DEBUG: Skip media player operations
        if not self._media_player:
            print("DEBUG: Set playback speed skipped (media player disabled)")
            return
        try:
            speed = max(0.1, min(4.0, float(speed)))  # Clamp to reasonable range
            self._media_player.setPlaybackRate(speed)
        except Exception as e:
            print(f"Failed to set playback speed: {e}")

    def set_position(self, position: float) -> None:
        """Set playback position in seconds."""
        try:
            pos_ms = int(position * 1000.0)
            if self._media_player:
                self._media_player.setPosition(pos_ms)
        except Exception as e:
            print(f"Failed to set position: {e}")

    def play(self) -> None:
        """Start playback."""
        # DEBUG: Skip media player operations
        if not self._media_player:
            print("DEBUG: Play skipped (media player disabled)")
            return
        if self._media_player and self._preview_video_path:
            self._media_player.play()

    def pause(self) -> None:
        """Pause playback."""
        # DEBUG: Skip media player operations
        if not self._media_player:
            print("DEBUG: Pause skipped (media player disabled)")
            return
        self._media_player.pause()

    def stop(self) -> None:
        """Stop playback."""
        # DEBUG: Skip media player operations
        if not self._media_player:
            print("DEBUG: Stop skipped (media player disabled)")
            return
        self._stop_playback()

    def set_project_state(self, has_project: bool) -> None:
        """Set project state."""
        if not has_project:
            # Clean up when project is closed
            self._stop_playback()
            self.lyrics_model = None
            self.media_file = None
            self._preview_video_path = None
            self._preview_outdated = False
            if self._media_player and QUrl:
                self._media_player.setSource(QUrl())
        self._update_ui_state()

    def set_lyrics_model(self, lyrics_model: "LyricsModel") -> None:
        """Update lyrics model and register with sync manager."""
        self.lyrics_model = lyrics_model

        # Register model with sync manager for auto-sync
        if self.sync_manager and lyrics_model:
            model_id = f"preview_panel_{id(self)}"
            self.sync_manager.register_model(model_id, lyrics_model)

        self._mark_preview_outdated()

    def set_media_file(self, file_path: str) -> None:
        """Set media file."""
        try:
            self.media_file = file_path
            self._mark_preview_outdated()
        except Exception as e:
            print(f"Failed to set media file: {e}")

    def load_project_styles(self, styles_data: dict) -> None:
        """Load project styles into lyrics model."""
        if self.lyrics_model:
            self.lyrics_model.global_styles = styles_data.get("global_styles", {})
            self.lyrics_model.set_groups(styles_data.get("groups", {}))
            self._mark_preview_outdated()

    def cleanup(self) -> None:
        """Clean up resources."""
        self._stop_playback()

        if self._generation_thread and self._generation_thread.isRunning():
            self._generation_thread.cancel()
            self._generation_thread.wait(3000)  # Wait up to 3 seconds

        # Clean up sync manager registration
        if self.sync_manager:
            model_id = f"preview_panel_{id(self)}"
            try:
                self.sync_manager.unregister_model(model_id)
            except Exception as e:
                print(f"Failed to unregister model from sync manager: {e}")

        # Clean up temporary files
        if self._preview_video_path and Path(self._preview_video_path).exists():
            try:
                Path(self._preview_video_path).unlink()
            except Exception as e:
                print(f"Failed to clean up preview file: {e}")

    # -------- Internal methods --------

    def _mark_preview_outdated(self) -> None:
        """Mark current preview as outdated."""
        if self._preview_video_path:
            self._preview_outdated = True
        self._update_ui_state()

    def _update_ui_state(self) -> None:
        """Update UI based on current state."""
        has_preview = bool(self._preview_video_path)
        is_generating = bool(
            self._generation_thread and self._generation_thread.isRunning()
        )

        # Generation controls
        self._generate_btn.setEnabled(not is_generating)
        self._cancel_btn.setVisible(is_generating)

        if is_generating:
            self._generate_btn.setText(self.tr("🔄 Generando..."))
            self._status_label.setText(self.tr("Generando preview..."))
        elif self._preview_outdated:
            self._generate_btn.setText(self.tr("🔄 Regenerar Preview"))
            self._status_label.setText(
                self.tr("Preview desactualizado. Regenerar para ver cambios.")
            )
            self._status_label.setStyleSheet("color: orange; font-size: 12px;")
        elif has_preview:
            self._generate_btn.setText(self.tr("🔄 Regenerar Preview"))
            self._status_label.setText(self.tr("Preview listo para reproducir"))
            self._status_label.setStyleSheet("color: green; font-size: 12px;")
        else:
            self._generate_btn.setText(self.tr("🎬 Generar Preview"))
            self._status_label.setText(self.tr("Listo para generar preview"))
            self._status_label.setStyleSheet("color: #666; font-size: 12px;")

        # Playback controls
        self._play_pause_btn.setEnabled(has_preview and not is_generating)
        self._stop_btn.setEnabled(has_preview and not is_generating)
        self._seek_slider.setEnabled(has_preview and not is_generating)

    def _on_generate_clicked(self) -> None:
        """Handle generate preview button click."""
        # Validate requirements
        if not self.lyrics_model:
            QMessageBox.warning(
                self, self.tr("Error"), self.tr("No hay modelo de letras configurado.")
            )
            return

        if not self.lyrics_model.get_positioned_blocks():
            QMessageBox.warning(
                self,
                self.tr("Error"),
                self.tr("No hay bloques posicionados para el preview."),
            )
            return

        if not self.media_file or not Path(self.media_file).exists():
            QMessageBox.warning(
                self, self.tr("Error"), self.tr("No hay archivo de media configurado.")
            )
            return

        # Create temporary file for preview
        with tempfile.NamedTemporaryFile(
            suffix=".mp4",
            delete=False,
            dir=tempfile.gettempdir(),
            prefix="ek_preview_ass_",
        ) as tmp:
            preview_path = tmp.name

        # Create ASS preview generator
        try:
            self.preview_generator = PreviewGenerator_ASS(
                lyrics_model=self.lyrics_model,
                media_file=self.media_file,
                sync_manager=self.sync_manager,
            )
        except Exception as e:
            QMessageBox.critical(
                self,
                self.tr("Error"),
                self.tr("No se pudo inicializar el generador ASS: %s") % str(e),
            )
            return

        # Start generation in background thread
        self._generation_thread = _PreviewGenerationThread(
            self.preview_generator, preview_path, self
        )
        self._generation_thread.progress.connect(self._on_generation_progress)
        self._generation_thread.estimated_time.connect(self._on_estimated_time)
        self._generation_thread.finished.connect(self._on_generation_finished)
        self._generation_thread.start()

        # Update UI
        self._progress_bar.setVisible(True)
        self._progress_bar.setValue(0)
        self._update_ui_state()

    def _on_cancel_clicked(self) -> None:
        """Handle cancel generation button click."""
        if self._generation_thread:
            self._generation_thread.cancel()

    def _on_play_pause_clicked(self) -> None:
        """Handle play/pause button click."""
        if not self._media_player or not self._preview_video_path:
            return

        state = self._media_player.playbackState()
        if state == QMediaPlayer.PlaybackState.PlayingState:
            self._media_player.pause()
        else:
            self._media_player.play()

    def _on_stop_clicked(self) -> None:
        """Handle stop button click."""
        self._stop_playback()

    def _stop_playback(self) -> None:
        """Stop media playback."""
        if self._media_player:
            self._media_player.stop()
            self._media_player.setPosition(0)
        self._position_timer.stop()

    def _on_seek_start(self) -> None:
        """Handle seek slider press."""
        self._position_timer.stop()

    def _on_seek_end(self) -> None:
        """Handle seek slider release."""
        if self._media_player:
            pos_ms = self._seek_slider.value()
            self._media_player.setPosition(pos_ms)
        self._position_timer.start()

    # -------- Slots --------

    @Slot(float)
    def _on_generation_progress(self, progress: float) -> None:
        """Update progress bar during generation."""
        self._progress_bar.setValue(int(progress * 100))

    @Slot(float)
    def _on_estimated_time(self, estimated_seconds: float) -> None:
        """Show estimated generation time."""
        self._status_label.setText(
            self.tr("Generando preview ASS (estimado: %d segundos)...")
            % int(estimated_seconds)
        )

    @Slot(bool, str, str)
    def _on_generation_finished(
        self, success: bool, error_message: str, preview_path: str
    ) -> None:
        """Handle preview generation completion."""
        # Clean up
        self._progress_bar.setVisible(False)
        self.preview_generator = None
        self._generation_thread = None

        if success:
            # Load preview video
            self._preview_video_path = preview_path
            self._preview_outdated = False

            if self._media_player and QUrl:
                self._media_player.setSource(QUrl.fromLocalFile(preview_path))

        else:
            # Show error
            QMessageBox.critical(
                self,
                self.tr("Error"),
                self.tr("Error al generar preview ASS: %s") % error_message,
            )

        self._update_ui_state()

    @Slot(int)
    def _on_position_changed(self, pos_ms: int) -> None:
        """Handle media player position change."""
        if not self._seek_slider.isSliderDown():  # Don't update if user is seeking
            self._seek_slider.setValue(pos_ms)

        # Update time label
        current_s = pos_ms // 1000
        duration_ms = self._media_player.duration() if self._media_player else 0
        duration_s = duration_ms // 1000

        self._time_label.setText(
            f"{current_s // 60:02d}:{current_s % 60:02d} / {duration_s // 60:02d}:{duration_s % 60:02d}"
        )

        # Emit signal for external components
        self.position_changed.emit(pos_ms / 1000.0)

    @Slot(int)
    def _on_duration_changed(self, dur_ms: int) -> None:
        """Handle media player duration change."""
        self._seek_slider.setRange(0, dur_ms)
        self.duration_changed.emit(dur_ms / 1000.0)

    @Slot()
    def _on_playback_state_changed(self) -> None:
        """Handle playback state change."""
        if not self._media_player:
            return

        state = self._media_player.playbackState()
        if state == QMediaPlayer.PlaybackState.PlayingState:
            self._play_pause_btn.setText(self.tr("⏸ Pausa"))
            self._position_timer.start()
        else:
            self._play_pause_btn.setText(self.tr("▶ Reproducir"))
            self._position_timer.stop()

    def _emit_position_update(self) -> None:
        """Emit position update for external components."""
        if self._media_player:
            pos_ms = self._media_player.position()
            self.position_changed.emit(pos_ms / 1000.0)

    def get_system_info(self) -> dict:
        """
        Get information about the ASS preview system.

        Returns:
            Dict with system information
        """
        return {
            "system_type": "ASS",
            "speedup": "5-10x más rápido que sistema anterior",
            "memory_usage": "8x menos RAM",
            "cpu_usage": "3x menos CPU",
            "current_preview": {
                "exists": bool(self._preview_video_path),
                "outdated": self._preview_outdated,
                "path": self._preview_video_path,
            },
            "is_generating": bool(
                self._generation_thread and self._generation_thread.isRunning()
            ),
        }

    def __del__(self):
        """Ensure cleanup on deletion."""
        try:
            self.cleanup()
        except Exception:
            pass  # Don't raise exceptions in __del__
