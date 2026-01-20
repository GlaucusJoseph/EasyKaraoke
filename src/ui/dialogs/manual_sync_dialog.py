"""Manual synchronization dialog for EasyKaraoke."""

from typing import Optional

from PyQt6.QtCore import Qt, QThread, QTimer, QUrl, pyqtSignal
from PyQt6.QtGui import QColor, QKeyEvent, QPainter, QPen
from PyQt6.QtMultimedia import QAudioOutput, QMediaPlayer
from PyQt6.QtWidgets import (
    QDialog,
    QHBoxLayout,
    QLabel,
    QMessageBox,
    QPushButton,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from src.models import LyricsModel

# Try to import librosa for waveform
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
    waveform_loaded = pyqtSignal(list, float)  # waveform_data, duration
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
            # Load audio file
            y, sr = librosa.load(self.file_path, sr=22050, mono=True)

            # Downsample for visualization
            downsample_factor = len(y) // 2000
            if downsample_factor > 1:
                waveform = y[::downsample_factor].tolist()
            else:
                waveform = y.tolist()

            duration = len(y) / sr

            # Emit the loaded data
            self.waveform_loaded.emit(waveform, duration)
        except Exception as e:
            self.loading_failed.emit(str(e))


class WaveformWidget(QWidget):
    """Widget for displaying audio waveform with markers."""

    seek_requested = pyqtSignal(float)  # Emits position in seconds
    drag_started = pyqtSignal()  # Emits when dragging starts
    drag_ended = pyqtSignal()  # Emits when dragging ends

    def __init__(self, parent=None):
        """Initialize the waveform widget."""
        super().__init__(parent)
        self.waveform_data: Optional[list[float]] = None
        self.duration: float = 0.0
        self.current_position: float = 0.0
        self.start_marker: Optional[float] = None
        self.end_marker: Optional[float] = None
        self.completed_blocks: list[tuple[float, float]] = []
        self.current_block: Optional[tuple[float, float]] = (
            None  # (start, end) for current block being edited
        )
        self._is_dragging: bool = False
        self._was_playing_before_drag: bool = False

        self.setMinimumHeight(150)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.setStyleSheet("background-color: #1e1e1e;")
        self.setMouseTracking(True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)

    def set_waveform_data(self, data: list[float], duration: float):
        """Set waveform data."""
        self.waveform_data = data
        self.duration = duration
        self.update()

    def set_position(self, position: float):
        """Set current playback position."""
        self.current_position = position
        self.update()

    def set_markers(self, start: Optional[float], end: Optional[float]):
        """Set start and end markers."""
        self.start_marker = start
        self.end_marker = end
        self.update()

    def add_completed_block(self, start: float, end: float):
        """Add a completed block to display."""
        self.completed_blocks.append((start, end))
        self.update()

    def clear_completed_blocks(self):
        """Clear all completed blocks."""
        self.completed_blocks.clear()
        self.update()

    def set_current_block(self, start: Optional[float], end: Optional[float]):
        """Set the current block being edited (for highlighting)."""
        if start is not None and end is not None:
            self.current_block = (start, end)
        else:
            self.current_block = None
        self.update()

    def paintEvent(self, event):
        """Paint the waveform."""
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)

        width = self.width()
        height = self.height()

        # Draw background
        painter.fillRect(0, 0, width, height, QColor(30, 30, 30))

        if not self.waveform_data or self.duration <= 0:
            # No waveform data
            painter.setPen(QPen(Qt.GlobalColor.gray, 1))
            painter.drawText(width // 2 - 100, height // 2, "Cargando waveform...")
            return

        # Draw waveform
        self._draw_waveform(painter, width, height)

        # Draw completed blocks
        for start, end in self.completed_blocks:
            start_x = int((start / self.duration) * width)
            end_x = int((end / self.duration) * width)

            # Fill with semi-transparent green
            painter.fillRect(
                start_x, 0, end_x - start_x, height, QColor(100, 200, 100, 100)
            )

            # Draw border
            painter.setPen(QPen(QColor(100, 255, 100, 180), 2))
            painter.drawRect(start_x, 0, end_x - start_x, height - 1)

        # Draw current block highlight (if it has timing)
        if self.current_block is not None:
            start, end = self.current_block
            start_x = int((start / self.duration) * width)
            end_x = int((end / self.duration) * width)

            # Fill with semi-transparent yellow/orange to highlight
            painter.fillRect(
                start_x, 0, end_x - start_x, height, QColor(255, 200, 0, 80)
            )

            # Draw bright border to make it stand out
            painter.setPen(QPen(QColor(255, 220, 0, 255), 3))
            painter.drawRect(start_x, 0, end_x - start_x, height - 1)

            # Draw additional outer glow
            painter.setPen(QPen(QColor(255, 220, 0, 120), 5))
            painter.drawRect(start_x - 2, -2, end_x - start_x + 4, height + 3)

        # Draw shaded area between markers
        if self.start_marker is not None and self.end_marker is not None:
            start_x = int((self.start_marker / self.duration) * width)
            end_x = int((self.end_marker / self.duration) * width)

            # Fill area with semi-transparent blue
            painter.fillRect(
                start_x, 0, end_x - start_x, height, QColor(100, 200, 255, 60)
            )

            # Draw border around the area
            painter.setPen(QPen(QColor(100, 200, 255, 150), 2, Qt.PenStyle.DashLine))
            painter.drawRect(start_x, 0, end_x - start_x, height - 1)

        # Draw start marker (green line)
        if self.start_marker is not None:
            x = int((self.start_marker / self.duration) * width)

            # Draw thick green line
            painter.setPen(QPen(QColor(0, 255, 0), 4))
            painter.drawLine(x, 0, x, height)

            # Draw semi-transparent glow effect
            painter.setPen(QPen(QColor(0, 255, 0, 100), 8))
            painter.drawLine(x, 0, x, height)

            # Draw label with background
            label_text = "INICIO"
            painter.setFont(painter.font())
            painter.setPen(QPen(QColor(0, 0, 0), 1))
            painter.drawText(x + 6, 21, label_text)
            painter.setPen(QPen(QColor(0, 255, 0), 1))
            painter.drawText(x + 5, 20, label_text)

            # Draw time below
            time_str = self._format_marker_time(self.start_marker)
            painter.setPen(QPen(QColor(0, 0, 0), 1))
            painter.drawText(x + 6, 36, time_str)
            painter.setPen(QPen(QColor(200, 255, 200), 1))
            painter.drawText(x + 5, 35, time_str)

        # Draw end marker (red line)
        if self.end_marker is not None:
            x = int((self.end_marker / self.duration) * width)

            # Draw thick red line
            painter.setPen(QPen(QColor(255, 0, 0), 4))
            painter.drawLine(x, 0, x, height)

            # Draw semi-transparent glow effect
            painter.setPen(QPen(QColor(255, 0, 0, 100), 8))
            painter.drawLine(x, 0, x, height)

            # Draw label with background
            label_text = "FIN"
            painter.setFont(painter.font())
            painter.setPen(QPen(QColor(0, 0, 0), 1))
            painter.drawText(x + 6, 21, label_text)
            painter.setPen(QPen(QColor(255, 0, 0), 1))
            painter.drawText(x + 5, 20, label_text)

            # Draw time below
            time_str = self._format_marker_time(self.end_marker)
            painter.setPen(QPen(QColor(0, 0, 0), 1))
            painter.drawText(x + 6, 36, time_str)
            painter.setPen(QPen(QColor(255, 200, 200), 1))
            painter.drawText(x + 5, 35, time_str)

        # Draw darkened area for already played region
        if self.duration > 0:
            x = int((self.current_position / self.duration) * width)
            # Darken the area from start to current position
            painter.fillRect(0, 0, x, height, QColor(0, 0, 0, 100))

        # Draw current position indicator (white line only, no arrow)
        if self.duration > 0:
            x = int((self.current_position / self.duration) * width)

            # Draw thick white line with glow
            painter.setPen(QPen(QColor(255, 255, 255, 100), 6))
            painter.drawLine(x, 0, x, height)
            painter.setPen(QPen(Qt.GlobalColor.white, 2))
            painter.drawLine(x, 0, x, height)

    def _draw_waveform(self, painter: QPainter, width: int, height: int):
        """Draw the waveform visualization."""
        if not self.waveform_data:
            return

        center_y = height // 2
        max_amplitude = max(abs(min(self.waveform_data)), abs(max(self.waveform_data)))
        if max_amplitude == 0:
            max_amplitude = 1

        # Draw waveform
        painter.setPen(QPen(QColor(70, 130, 180), 1))

        num_samples = len(self.waveform_data)
        samples_per_pixel = max(1, num_samples // width)

        for x in range(width):
            start_idx = x * samples_per_pixel
            end_idx = min(start_idx + samples_per_pixel, num_samples)

            if start_idx >= num_samples:
                break

            # Get min/max for this pixel
            segment = self.waveform_data[start_idx:end_idx]
            if segment:
                min_val = min(segment)
                max_val = max(segment)

                # Scale to widget height
                y1 = center_y - int((max_val / max_amplitude) * (height // 2 - 10))
                y2 = center_y - int((min_val / max_amplitude) * (height // 2 - 10))

                painter.drawLine(x, y1, x, y2)

    def _format_marker_time(self, seconds: float) -> str:
        """Format time for marker labels."""
        minutes = int(seconds // 60)
        secs = int(seconds % 60)
        milliseconds = int((seconds % 1) * 1000)
        return f"{minutes}:{secs:02d}.{milliseconds:03d}"

    def mousePressEvent(self, event):
        """Handle mouse click to seek (works whether playing or paused)."""
        if event.button() == Qt.MouseButton.LeftButton and self.duration > 0:
            self._is_dragging = True
            self.setCursor(Qt.CursorShape.ClosedHandCursor)

            # Emit signal to pause playback if playing
            self.drag_started.emit()

            x = event.position().x()
            position = (x / self.width()) * self.duration
            self.seek_requested.emit(position)

    def mouseMoveEvent(self, event):
        """Handle mouse drag to seek (works whether playing or paused)."""
        if self._is_dragging and self.duration > 0:
            x = max(0, min(event.position().x(), self.width()))
            position = (x / self.width()) * self.duration
            self.seek_requested.emit(position)

            # Show tooltip with current time
            time_str = self._format_marker_time(position)
            self.setToolTip(f"Posición: {time_str}")
        elif self.duration > 0:
            # Show tooltip on hover even when not dragging
            x = event.position().x()
            position = (x / self.width()) * self.duration
            time_str = self._format_marker_time(position)
            self.setToolTip(f"Click para ir a: {time_str}")

    def mouseReleaseEvent(self, event):
        """Handle mouse release to stop dragging."""
        if event.button() == Qt.MouseButton.LeftButton:
            self._is_dragging = False
            self.setCursor(Qt.CursorShape.PointingHandCursor)

            # Emit signal that dragging ended
            self.drag_ended.emit()


class ManualSyncDialog(QDialog):
    """Dialog for manual synchronization of lyrics with audio."""

    # Signal emitted when synchronization is complete
    sync_completed = pyqtSignal(LyricsModel)

    def __init__(
        self,
        parent=None,
        blocks_model: Optional[LyricsModel] = None,
        audio_file: Optional[str] = None,
    ):
        """Initialize the manual sync dialog."""
        super().__init__(parent)
        self.setWindowTitle("Sincronización Manual")
        self.setModal(True)
        self.setMinimumSize(1000, 700)

        self.blocks_model = blocks_model
        self.audio_file = audio_file
        self.blocks = blocks_model.get_blocks() if blocks_model else []

        # Find the first block without timing, or start at the beginning
        self.current_block_index = self._find_first_unsynced_block()

        # Timing state
        self.current_start_time: Optional[float] = None
        self.current_end_time: Optional[float] = None

        # Media player
        self.media_player = QMediaPlayer()
        self.audio_output = QAudioOutput()
        self.media_player.setAudioOutput(self.audio_output)
        self.playback_rate = 1.0

        # Timer for position updates
        self.position_timer = QTimer()
        self.position_timer.timeout.connect(self._update_position)
        self.position_timer.setInterval(50)  # Update every 50ms

        # Waveform loader thread
        self.waveform_loader: Optional[WaveformLoaderThread] = None

        self._setup_ui()
        self._connect_signals()

        # Load audio file
        if audio_file:
            self._load_audio(audio_file)

        # Load previously synced blocks into waveform
        self._load_existing_timings()

        # Show current block (might not be the first one)
        self._show_current_block()

    def _setup_ui(self):
        """Set up the user interface."""
        layout = QVBoxLayout()
        self.setLayout(layout)

        # Progress indicator
        self.progress_label = QLabel()
        self.progress_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.progress_label.setStyleSheet(
            "font-size: 14px; font-weight: bold; padding: 10px;"
        )
        layout.addWidget(self.progress_label)

        # Current block text (large and centered)
        self.block_text_label = QLabel()
        self.block_text_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.block_text_label.setWordWrap(True)
        self.block_text_label.setStyleSheet(
            "font-size: 24px; font-weight: bold; padding: 20px; "
            "background-color: #2b2b2b; border-radius: 10px; min-height: 100px;"
        )
        layout.addWidget(self.block_text_label)

        # Waveform widget
        self.waveform_widget = WaveformWidget()
        layout.addWidget(self.waveform_widget)

        # Time display
        self.time_label = QLabel("0:00.000 / 0:00.000")
        self.time_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.time_label.setStyleSheet(
            "font-size: 16px; font-family: monospace; padding: 10px;"
        )
        layout.addWidget(self.time_label)

        # Playback controls
        controls_layout = QHBoxLayout()

        # Play/Pause button
        self.play_button = QPushButton("▶ Reproducir")
        self.play_button.setMinimumHeight(40)
        self.play_button.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.play_button.clicked.connect(self._toggle_playback)
        controls_layout.addWidget(self.play_button)

        # Speed controls
        speed_layout = QVBoxLayout()
        speed_label = QLabel("Velocidad")
        speed_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        speed_layout.addWidget(speed_label)

        speed_buttons = QHBoxLayout()
        self.slower_button = QPushButton("◀ Lento")
        self.slower_button.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.slower_button.clicked.connect(self._decrease_speed)
        speed_buttons.addWidget(self.slower_button)

        self.speed_label = QLabel("1.0x")
        self.speed_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.speed_label.setStyleSheet("font-weight: bold; min-width: 60px;")
        speed_buttons.addWidget(self.speed_label)

        self.faster_button = QPushButton("Rápido ▶")
        self.faster_button.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.faster_button.clicked.connect(self._increase_speed)
        speed_buttons.addWidget(self.faster_button)

        speed_layout.addLayout(speed_buttons)
        controls_layout.addLayout(speed_layout)

        layout.addLayout(controls_layout)

        # Marker controls
        marker_layout = QHBoxLayout()

        self.mark_start_button = QPushButton("⬤ Marcar Inicio (ESPACIO)")
        self.mark_start_button.setMinimumHeight(50)
        self.mark_start_button.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.mark_start_button.setStyleSheet(
            "background-color: #2d5f2d; font-size: 14px; font-weight: bold;"
        )
        self.mark_start_button.clicked.connect(self._mark_start)
        marker_layout.addWidget(self.mark_start_button)

        self.mark_end_button = QPushButton("⬤ Marcar Fin (ESPACIO)")
        self.mark_end_button.setMinimumHeight(50)
        self.mark_end_button.setEnabled(False)
        self.mark_end_button.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.mark_end_button.setStyleSheet(
            "background-color: #5f2d2d; font-size: 14px; font-weight: bold;"
        )
        self.mark_end_button.clicked.connect(self._mark_end)
        marker_layout.addWidget(self.mark_end_button)

        layout.addLayout(marker_layout)

        # Action controls
        action_layout = QHBoxLayout()

        self.back_button = QPushButton("← Regresar")
        self.back_button.setMinimumHeight(40)
        self.back_button.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.back_button.clicked.connect(self._go_back)
        action_layout.addWidget(self.back_button)

        self.restart_button = QPushButton("⟲ Reiniciar Bloque")
        self.restart_button.setMinimumHeight(40)
        self.restart_button.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.restart_button.clicked.connect(self._restart_block)
        action_layout.addWidget(self.restart_button)

        self.skip_button = QPushButton("⤭ Saltar Bloque")
        self.skip_button.setMinimumHeight(40)
        self.skip_button.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.skip_button.clicked.connect(self._skip_block)
        action_layout.addWidget(self.skip_button)

        self.next_button = QPushButton("Guardar y Avanzar (ENTER) →")
        self.next_button.setMinimumHeight(40)
        self.next_button.setEnabled(False)
        self.next_button.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.next_button.setStyleSheet("font-size: 14px; font-weight: bold;")
        self.next_button.clicked.connect(self._save_and_next)
        action_layout.addWidget(self.next_button)

        layout.addLayout(action_layout)

        # Status message
        self.status_label = QLabel()
        self.status_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.status_label.setStyleSheet("font-size: 12px; padding: 10px; color: #888;")
        layout.addWidget(self.status_label)

        # Keyboard shortcuts help
        shortcuts_label = QLabel(
            "<b>Atajos de teclado:</b> "
            "ESPACIO: Marcar | ENTER: Avanzar | P/K: Play/Pausa | "
            "Backspace/Z: Regresar | R: Reiniciar | ←/→: Retroceder/Avanzar 5s | "
            "[/-: Más lento | ]/+: Más rápido"
        )
        shortcuts_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        shortcuts_label.setWordWrap(True)
        shortcuts_label.setStyleSheet(
            "font-size: 10px; padding: 5px; color: #666; background-color: #1e1e1e; border-radius: 5px;"
        )
        layout.addWidget(shortcuts_label)

        # Close buttons
        close_layout = QHBoxLayout()

        self.cancel_button = QPushButton("✖ Cancelar")
        self.cancel_button.setMinimumWidth(100)
        self.cancel_button.setMinimumHeight(35)
        self.cancel_button.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.cancel_button.setStyleSheet("background-color: #5f2d2d;")
        self.cancel_button.clicked.connect(self._cancel_sync)
        close_layout.addWidget(self.cancel_button)

        close_layout.addStretch()

        self.close_button = QPushButton("💾 Guardar y Cerrar")
        self.close_button.setMinimumWidth(150)
        self.close_button.setMinimumHeight(35)
        self.close_button.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.close_button.clicked.connect(self._close_dialog)
        close_layout.addWidget(self.close_button)

        layout.addLayout(close_layout)

    def _connect_signals(self):
        """Connect signals."""
        self.media_player.durationChanged.connect(self._on_duration_changed)
        self.waveform_widget.seek_requested.connect(self._seek_to)
        self.waveform_widget.drag_started.connect(self._on_drag_started)
        self.waveform_widget.drag_ended.connect(self._on_drag_ended)

    def _load_audio(self, file_path: str):
        """Load audio file."""
        # Load audio for playback (fast operation)
        self.media_player.setSource(QUrl.fromLocalFile(file_path))

        # Load waveform data in background thread (slow operation)
        if LIBROSA_AVAILABLE:
            # Show loading message
            self.status_label.setText("⏳ Cargando waveform...")
            self.status_label.setStyleSheet(
                "font-size: 12px; padding: 10px; color: #5af; font-weight: bold;"
            )

            # Create and start the loader thread
            self.waveform_loader = WaveformLoaderThread(file_path)
            self.waveform_loader.waveform_loaded.connect(self._on_waveform_loaded)
            self.waveform_loader.loading_failed.connect(self._on_waveform_failed)
            self.waveform_loader.start()
        else:
            # librosa not available
            self.status_label.setText(
                "⚠ Librosa no disponible - Waveform no se mostrará"
            )
            self.status_label.setStyleSheet(
                "font-size: 12px; padding: 10px; color: #fa0;"
            )

    def _on_duration_changed(self, duration_ms: int):
        """Handle duration change."""
        pass  # Duration is already set from waveform

    def _on_waveform_loaded(self, waveform_data: list[float], duration: float):
        """Handle waveform data loaded successfully."""
        # Set waveform data to widget
        self.waveform_widget.set_waveform_data(waveform_data, duration)

        # Update status message
        self.status_label.setText("✓ Waveform cargado correctamente")
        self.status_label.setStyleSheet(
            "font-size: 12px; padding: 10px; color: #5f5; font-weight: bold;"
        )

        # Clear the status after 2 seconds
        QTimer.singleShot(2000, self._update_initial_status)

        # Clean up thread
        if self.waveform_loader:
            self.waveform_loader.deleteLater()
            self.waveform_loader = None

    def _on_waveform_failed(self, error_message: str):
        """Handle waveform loading failure."""
        print(f"Error loading waveform: {error_message}")

        # Show error message
        self.status_label.setText(f"⚠ Error al cargar waveform: {error_message}")
        self.status_label.setStyleSheet(
            "font-size: 12px; padding: 10px; color: #f55; font-weight: bold;"
        )

        # Clear the status after 3 seconds
        QTimer.singleShot(3000, self._update_initial_status)

        # Clean up thread
        if self.waveform_loader:
            self.waveform_loader.deleteLater()
            self.waveform_loader = None

    def _update_initial_status(self):
        """Update status to initial message based on current block state."""
        if not self.blocks or self.current_block_index >= len(self.blocks):
            return

        block = self.blocks[self.current_block_index]

        # Check if block has timing
        if block.is_positioned():
            duration = block.end_time - block.start_time
            self.status_label.setText(
                f"ℹ️ Este bloque ya tiene timing ({self._format_time(block.start_time)} - "
                f"{self._format_time(block.end_time)}, {duration:.2f}s) - "
                "Presiona 'Reiniciar' para re-sincronizar o 'Guardar y Avanzar' para continuar"
            )
            self.status_label.setStyleSheet(
                "font-size: 12px; padding: 10px; color: #fa0; font-weight: bold;"
            )
        else:
            # Check if we're continuing from a previous session
            synced_count = sum(1 for b in self.blocks if b.is_positioned())
            if self.current_block_index > 0 and synced_count > 0:
                self.status_label.setText(
                    f"ℹ️ Continuando desde bloque {self.current_block_index + 1} - "
                    f"{synced_count} bloques ya sincronizados"
                )
                self.status_label.setStyleSheet(
                    "font-size: 12px; padding: 10px; color: #5af; font-weight: bold;"
                )
            else:
                self.status_label.setText(
                    "Presiona ESPACIO para marcar el inicio cuando escuches la voz"
                )
                self.status_label.setStyleSheet(
                    "font-size: 12px; padding: 10px; color: #888;"
                )

    def _update_position(self):
        """Update current position."""
        position_ms = self.media_player.position()
        position_sec = position_ms / 1000.0

        self.waveform_widget.set_position(position_sec)

        # Update time label
        duration_ms = self.media_player.duration()
        duration_sec = duration_ms / 1000.0

        self.time_label.setText(
            f"{self._format_time(position_sec)} / {self._format_time(duration_sec)}"
        )

    def _format_time(self, seconds: float) -> str:
        """Format time as M:SS.mmm."""
        minutes = int(seconds // 60)
        secs = int(seconds % 60)
        milliseconds = int((seconds % 1) * 1000)
        return f"{minutes}:{secs:02d}.{milliseconds:03d}"

    def _find_first_unsynced_block(self) -> int:
        """Find the index of the first block without timing.

        Returns:
            Index of first unsynced block, or 0 if all are synced or no blocks exist.
        """
        if not self.blocks:
            return 0

        for index, block in enumerate(self.blocks):
            if not block.is_positioned():
                return index

        # All blocks are synced, start from beginning
        return 0

    def _load_existing_timings(self):
        """Load previously synced blocks into the waveform visualization."""
        if not self.blocks:
            return

        # Add all positioned blocks to the waveform as completed
        for block in self.blocks:
            if block.is_positioned():
                self.waveform_widget.add_completed_block(
                    block.start_time, block.end_time
                )

        # Note: Status messages are now handled by _update_initial_status
        # which is called after waveform loading completes

    def _flash_block_text(self):
        """Flash the block text to give visual feedback."""
        # Store original style
        original_style = self.block_text_label.styleSheet()

        # Flash to bright color
        self.block_text_label.setStyleSheet(
            "font-size: 24px; font-weight: bold; padding: 20px; "
            "background-color: #4d6d6d; border-radius: 10px; min-height: 100px; "
            "border: 3px solid #0f0;"
        )

        # Reset after 200ms
        QTimer.singleShot(
            200, lambda: self.block_text_label.setStyleSheet(original_style)
        )

    def _show_current_block(self):
        """Show the current block."""
        if not self.blocks or self.current_block_index >= len(self.blocks):
            return

        block = self.blocks[self.current_block_index]

        # Update progress label
        synced_count = sum(1 for b in self.blocks if b.is_positioned())
        total_blocks = len(self.blocks)

        if synced_count == total_blocks:
            # All blocks are synced
            self.progress_label.setText(
                f"Bloque {self.current_block_index + 1} de {total_blocks} "
                f"(✓ Todos sincronizados)"
            )
        else:
            # Some blocks are not synced
            self.progress_label.setText(
                f"Bloque {self.current_block_index + 1} de {total_blocks} "
                f"({synced_count} sincronizados)"
            )

        # Update block text
        self.block_text_label.setText(block.text)

        # Check if this block already has timing
        if block.is_positioned():
            # Show existing timing
            self.current_start_time = block.start_time
            self.current_end_time = block.end_time
            self.waveform_widget.set_markers(block.start_time, block.end_time)
            # Highlight current block in waveform
            self.waveform_widget.set_current_block(block.start_time, block.end_time)

            # Show message about existing timing (only if not loading waveform)
            if not (self.waveform_loader and self.waveform_loader.isRunning()):
                duration = block.end_time - block.start_time
                self.status_label.setText(
                    f"ℹ️ Este bloque ya tiene timing ({self._format_time(block.start_time)} - "
                    f"{self._format_time(block.end_time)}, {duration:.2f}s) - "
                    "Presiona 'Reiniciar' para re-sincronizar o 'Guardar y Avanzar' para continuar"
                )
                self.status_label.setStyleSheet(
                    "font-size: 12px; padding: 10px; color: #fa0; font-weight: bold;"
                )
        else:
            # Reset timing state for new block
            self.current_start_time = None
            self.current_end_time = None
            self.waveform_widget.set_markers(None, None)
            # Clear current block highlight
            self.waveform_widget.set_current_block(None, None)

            # Update status (only if not loading waveform)
            if not (self.waveform_loader and self.waveform_loader.isRunning()):
                if not (self.current_block_index > 0 and synced_count > 0):
                    self.status_label.setText(
                        "Presiona ESPACIO para marcar el inicio cuando escuches la voz"
                    )
                    self.status_label.setStyleSheet(
                        "font-size: 12px; padding: 10px; color: #888;"
                    )

        # Update button states
        self._update_button_states()

    def _update_button_states(self):
        """Update button enabled/disabled states."""
        has_start = self.current_start_time is not None
        has_end = self.current_end_time is not None

        self.mark_start_button.setEnabled(not has_start)
        self.mark_end_button.setEnabled(has_start and not has_end)
        self.next_button.setEnabled(has_start and has_end)

        # Update button styles based on state
        if has_start:
            self.mark_start_button.setStyleSheet(
                "background-color: #1e5f1e; font-size: 14px; font-weight: bold; color: #888;"
            )
        else:
            self.mark_start_button.setStyleSheet(
                "background-color: #2d5f2d; font-size: 14px; font-weight: bold;"
            )

        if has_end:
            self.mark_end_button.setStyleSheet(
                "background-color: #5f1e1e; font-size: 14px; font-weight: bold; color: #888;"
            )
        else:
            self.mark_end_button.setStyleSheet(
                "background-color: #5f2d2d; font-size: 14px; font-weight: bold;"
            )

        if has_start and has_end:
            self.next_button.setStyleSheet(
                "font-size: 14px; font-weight: bold; background-color: #2d5f2d;"
            )
        else:
            self.next_button.setStyleSheet("font-size: 14px; font-weight: bold;")

        # Update status based on state
        if has_start and has_end:
            self.status_label.setText("✓ Bloque listo - Presiona ENTER para continuar")
            self.status_label.setStyleSheet(
                "font-size: 12px; padding: 10px; color: #5f5; font-weight: bold;"
            )
        elif has_start:
            self.status_label.setText(
                "Presiona ESPACIO para marcar el fin cuando termine la voz"
            )
            self.status_label.setStyleSheet(
                "font-size: 12px; padding: 10px; color: #888;"
            )

    def _toggle_playback(self):
        """Toggle play/pause."""
        if self.media_player.playbackState() == QMediaPlayer.PlaybackState.PlayingState:
            self.media_player.pause()
            self.position_timer.stop()
            self.play_button.setText("▶ Reproducir")
            self.play_button.setStyleSheet("")
        else:
            self.media_player.play()
            self.position_timer.start()
            self.play_button.setText("⏸ Pausa")
            self.play_button.setStyleSheet("background-color: #2d5f2d;")

    def _seek_to(self, position: float):
        """Seek to position in seconds."""
        self.media_player.setPosition(int(position * 1000))

        # Update waveform position immediately (even if paused)
        self.waveform_widget.set_position(position)

        # Update time label immediately
        duration_ms = self.media_player.duration()
        duration_sec = duration_ms / 1000.0
        self.time_label.setText(
            f"{self._format_time(position)} / {self._format_time(duration_sec)}"
        )

    def _on_drag_started(self):
        """Handle when user starts dragging the waveform."""
        # Check if currently playing
        if self.media_player.playbackState() == QMediaPlayer.PlaybackState.PlayingState:
            # Pause playback
            self.media_player.pause()
            self.position_timer.stop()
            self.play_button.setText("▶ Reproducir")
            self.play_button.setStyleSheet("")
            # Remember that we were playing
            self.waveform_widget._was_playing_before_drag = True
        else:
            self.waveform_widget._was_playing_before_drag = False

    def _on_drag_ended(self):
        """Handle when user stops dragging the waveform."""
        # Don't auto-resume - let user decide when to play again
        # This gives them time to listen to the exact position they selected
        pass

    def _mark_start(self):
        """Mark start time."""
        position_ms = self.media_player.position()
        self.current_start_time = position_ms / 1000.0

        self.waveform_widget.set_markers(self.current_start_time, None)
        self._update_button_states()

        # Show feedback in status with green color
        time_str = self._format_time(self.current_start_time)
        self.status_label.setText(f"✓ Inicio marcado en {time_str}")
        self.status_label.setStyleSheet(
            "font-size: 12px; padding: 10px; color: #0f0; font-weight: bold;"
        )

        # Flash the block text to indicate marking
        self._flash_block_text()

        print(f"Start marked at {time_str}")

    def _mark_end(self):
        """Mark end time."""
        position_ms = self.media_player.position()
        self.current_end_time = position_ms / 1000.0

        # Validate: end must be after start
        if self.current_end_time <= self.current_start_time:
            QMessageBox.warning(
                self, "Error", "El tiempo final debe ser mayor que el tiempo inicial."
            )
            self.current_end_time = None
            self.status_label.setText(
                "⚠ Error: El tiempo final debe ser después del inicial"
            )
            self.status_label.setStyleSheet(
                "font-size: 12px; padding: 10px; color: #f55; font-weight: bold;"
            )
            return

        # Validate: minimum duration
        if self.current_end_time - self.current_start_time < 0.1:
            QMessageBox.warning(
                self, "Error", "El bloque debe tener al menos 0.1 segundos de duración."
            )
            self.current_end_time = None
            self.status_label.setText(
                "⚠ Error: El bloque debe durar al menos 0.1 segundos"
            )
            self.status_label.setStyleSheet(
                "font-size: 12px; padding: 10px; color: #f55; font-weight: bold;"
            )
            return

        self.waveform_widget.set_markers(self.current_start_time, self.current_end_time)
        # Highlight current block when both markers are set
        if self.current_start_time is not None and self.current_end_time is not None:
            self.waveform_widget.set_current_block(
                self.current_start_time, self.current_end_time
            )
        self._update_button_states()

        # Pause playback and rewind 3 seconds for convenience
        was_playing = (
            self.media_player.playbackState() == QMediaPlayer.PlaybackState.PlayingState
        )
        if was_playing:
            self.media_player.pause()
            self.position_timer.stop()
            self.play_button.setText("▶ Reproducir")
            self.play_button.setStyleSheet("")

        # Rewind 3 seconds
        rewind_time = max(0.0, self.current_end_time - 3.0)
        self._seek_to(rewind_time)

        # Show feedback with duration in red color
        duration = self.current_end_time - self.current_start_time
        time_str = self._format_time(self.current_end_time)
        if was_playing:
            self.status_label.setText(
                f"✓ Fin marcado en {time_str} (duración: {duration:.2f}s) - Pausado y retrocedido 3s"
            )
        else:
            self.status_label.setText(
                f"✓ Fin marcado en {time_str} (duración: {duration:.2f}s) - Retrocedido 3s"
            )
        self.status_label.setStyleSheet(
            "font-size: 12px; padding: 10px; color: #f55; font-weight: bold;"
        )

        # Flash the block text to indicate marking
        self._flash_block_text()

        # After 2 seconds, show the "ready to continue" message
        QTimer.singleShot(2000, lambda: self._update_button_states())

        print(f"End marked at {time_str}, rewound to {self._format_time(rewind_time)}")

    def _save_and_next(self):
        """Save current block and advance to next."""
        if self.current_start_time is None or self.current_end_time is None:
            return

        # Save timing to current block
        block = self.blocks[self.current_block_index]
        was_already_synced = block.is_positioned()

        # If the block already had timing, remove it from completed blocks first
        if was_already_synced:
            # Clear and reload all completed blocks
            self.waveform_widget.clear_completed_blocks()
            for idx, b in enumerate(self.blocks):
                if idx != self.current_block_index and b.is_positioned():
                    self.waveform_widget.add_completed_block(b.start_time, b.end_time)

        block.start_time = self.current_start_time
        block.end_time = self.current_end_time

        # Add to completed blocks visualization
        self.waveform_widget.add_completed_block(
            self.current_start_time, self.current_end_time
        )

        # Show save confirmation
        saved_index = self.current_block_index + 1
        total = len(self.blocks)
        action = "actualizado" if was_already_synced else "guardado"

        # Move to next block
        self.current_block_index += 1

        if self.current_block_index >= len(self.blocks):
            # All blocks completed
            self._finish_sync()
        else:
            # Reset marker state before showing next block
            self.current_start_time = None
            self.current_end_time = None
            # Clear current block highlight (will be set by _show_current_block if needed)
            self.waveform_widget.set_current_block(None, None)

            # Show next block
            self._show_current_block()

            # Show progress message after a brief delay to allow _show_current_block to set initial state
            new_synced_count = sum(1 for b in self.blocks if b.is_positioned())

            # Custom message based on sync state
            if new_synced_count == total:
                status_msg = f"✓ Bloque {saved_index}/{total} {action} - Todos los bloques sincronizados"
            else:
                status_msg = f"✓ Bloque {saved_index}/{total} {action} - Ahora: Bloque {saved_index + 1}/{total}"

            # Show confirmation message temporarily, then update to appropriate message for next block
            self.status_label.setText(status_msg)
            self.status_label.setStyleSheet(
                "font-size: 12px; padding: 10px; color: #5f5; font-weight: bold;"
            )

            # After 2 seconds, update to the appropriate message for the next block
            QTimer.singleShot(2000, self._update_status_after_save)

    def _update_status_after_save(self):
        """Update status message after saving a block."""
        if not self.blocks or self.current_block_index >= len(self.blocks):
            return

        block = self.blocks[self.current_block_index]

        # If block already has timing, show that message
        if block.is_positioned():
            duration = block.end_time - block.start_time
            self.status_label.setText(
                f"ℹ️ Este bloque ya tiene timing ({self._format_time(block.start_time)} - "
                f"{self._format_time(block.end_time)}, {duration:.2f}s) - "
                "Presiona 'Reiniciar' para re-sincronizar o 'Guardar y Avanzar' para continuar"
            )
            self.status_label.setStyleSheet(
                "font-size: 12px; padding: 10px; color: #fa0; font-weight: bold;"
            )
        else:
            # Block doesn't have timing, show initial message
            self.status_label.setText(
                "Presiona ESPACIO para marcar el inicio cuando escuches la voz"
            )
            self.status_label.setStyleSheet(
                "font-size: 12px; padding: 10px; color: #888;"
            )

    def _go_back(self):
        """Go back to previous action."""
        if self.current_end_time is not None:
            # Remove end marker
            self.current_end_time = None
            self.waveform_widget.set_markers(self.current_start_time, None)
            # Clear current block highlight (no longer has both markers)
            self.waveform_widget.set_current_block(None, None)
            self._update_button_states()
            self.status_label.setText(
                "⚠ Marca de fin eliminada - Presiona ESPACIO para marcar nuevamente"
            )
            self.status_label.setStyleSheet(
                "font-size: 12px; padding: 10px; color: #fa0;"
            )
        elif self.current_start_time is not None:
            # Remove start marker
            self.current_start_time = None
            self.waveform_widget.set_markers(None, None)
            # Clear current block highlight
            self.waveform_widget.set_current_block(None, None)
            self._update_button_states()
            self.status_label.setText(
                "⚠ Marca de inicio eliminada - Presiona ESPACIO para marcar nuevamente"
            )
            self.status_label.setStyleSheet(
                "font-size: 12px; padding: 10px; color: #fa0;"
            )
        elif self.current_block_index > 0:
            # Go to previous block
            self.current_block_index -= 1

            # Remove current block from completed if it was positioned
            current_block = self.blocks[self.current_block_index]
            if current_block.is_positioned():
                # Rebuild completed blocks without current one
                self.waveform_widget.clear_completed_blocks()
                for idx, b in enumerate(self.blocks):
                    if idx != self.current_block_index and b.is_positioned():
                        self.waveform_widget.add_completed_block(
                            b.start_time, b.end_time
                        )

            self._show_current_block()

            # If the previous block doesn't have timing message from _show_current_block
            # show a navigation message
            if not current_block.is_positioned():
                self.status_label.setText("⬅ Regresaste al bloque anterior")
                self.status_label.setStyleSheet(
                    "font-size: 12px; padding: 10px; color: #5af;"
                )
        else:
            # Already at first block
            self.status_label.setText("⚠ Ya estás en el primer bloque")
            self.status_label.setStyleSheet(
                "font-size: 12px; padding: 10px; color: #f55;"
            )

    def _restart_block(self):
        """Restart current block."""
        # Check if block had timing before
        current_block = self.blocks[self.current_block_index]
        had_timing = current_block.is_positioned()

        # Clear timing
        self.current_start_time = None
        self.current_end_time = None
        self.waveform_widget.set_markers(None, None)
        # Clear current block highlight
        self.waveform_widget.set_current_block(None, None)

        # If block had timing, remove it from completed blocks visualization
        if had_timing:
            self.waveform_widget.clear_completed_blocks()
            for idx, b in enumerate(self.blocks):
                if idx != self.current_block_index and b.is_positioned():
                    self.waveform_widget.add_completed_block(b.start_time, b.end_time)

        self._update_button_states()

        # Move playhead to the start of current block
        if self.current_block_index == 0:
            # First block: go to beginning of song
            self._seek_to(0.0)
        else:
            # Other blocks: go to end of previous block
            previous_block = self.blocks[self.current_block_index - 1]
            if previous_block.is_positioned():
                self._seek_to(previous_block.end_time)
            else:
                # Previous block has no timing, go to beginning
                self._seek_to(0.0)

        # Update progress label to reflect current state
        synced_count = sum(1 for b in self.blocks if b.is_positioned())
        total_blocks = len(self.blocks)

        if synced_count == total_blocks - 1 and had_timing:
            # Was all synced, now one less
            self.progress_label.setText(
                f"Bloque {self.current_block_index + 1} de {total_blocks} "
                f"({synced_count} sincronizados)"
            )

        self.status_label.setText(
            "Bloque reiniciado - Presiona ESPACIO para marcar el inicio"
        )
        self.status_label.setStyleSheet("font-size: 12px; padding: 10px; color: #fa0;")

    def _skip_block(self):
        """Skip current block without timing."""
        reply = QMessageBox.question(
            self,
            "Saltar Bloque",
            "¿Estás seguro de que quieres saltar este bloque sin asignarle timing?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
        )

        if reply == QMessageBox.StandardButton.Yes:
            # Move to next block without saving
            self.current_block_index += 1

            if self.current_block_index >= len(self.blocks):
                self._finish_sync()
            else:
                self._show_current_block()

    def _increase_speed(self):
        """Increase playback speed."""
        speeds = [0.25, 0.5, 0.75, 1.0, 1.25, 1.5, 2.0]
        current_idx = (
            speeds.index(self.playback_rate) if self.playback_rate in speeds else 3
        )

        if current_idx < len(speeds) - 1:
            self.playback_rate = speeds[current_idx + 1]
            self.media_player.setPlaybackRate(self.playback_rate)
            self.speed_label.setText(f"{self.playback_rate}x")
            # Disable button if at max speed
            self.faster_button.setEnabled(current_idx + 1 < len(speeds) - 1)
            self.slower_button.setEnabled(True)
        else:
            self.status_label.setText("⚠ Ya estás a la velocidad máxima (2.0x)")
            self.status_label.setStyleSheet(
                "font-size: 12px; padding: 10px; color: #fa0;"
            )

    def _decrease_speed(self):
        """Decrease playback speed."""
        speeds = [0.25, 0.5, 0.75, 1.0, 1.25, 1.5, 2.0]
        current_idx = (
            speeds.index(self.playback_rate) if self.playback_rate in speeds else 3
        )

        if current_idx > 0:
            self.playback_rate = speeds[current_idx - 1]
            self.media_player.setPlaybackRate(self.playback_rate)
            self.speed_label.setText(f"{self.playback_rate}x")
            # Disable button if at min speed
            self.slower_button.setEnabled(current_idx - 1 > 0)
            self.faster_button.setEnabled(True)
        else:
            self.status_label.setText("⚠ Ya estás a la velocidad mínima (0.25x)")
            self.status_label.setStyleSheet(
                "font-size: 12px; padding: 10px; color: #fa0;"
            )

    def _finish_sync(self):
        """Finish synchronization process."""
        self.media_player.stop()
        self.position_timer.stop()

        # Count synchronized blocks
        synced_count = sum(1 for block in self.blocks if block.is_positioned())

        QMessageBox.information(
            self,
            "Sincronización Completada",
            f"Has sincronizado {synced_count} de {len(self.blocks)} bloques.\n\n"
            "Los timings se han guardado en el proyecto.",
        )

        # Emit signal with updated model
        self.sync_completed.emit(self.blocks_model)

        self.accept()

    def _cancel_sync(self):
        """Cancel synchronization without saving."""
        self.media_player.stop()
        self.position_timer.stop()

        # Don't emit signal - just close
        self.reject()

    def _close_dialog(self):
        """Close the dialog with confirmation."""
        if self.current_block_index < len(self.blocks):
            # Count actually synced blocks (not just current index)
            synced_count = sum(1 for block in self.blocks if block.is_positioned())
            reply = QMessageBox.question(
                self,
                "Cerrar Sincronización",
                "¿Estás seguro de que quieres cerrar?\n\n"
                f"Has sincronizado {synced_count} de {len(self.blocks)} bloques.\n"
                "El progreso se guardará.",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            )

            if reply == QMessageBox.StandardButton.No:
                return

        self.media_player.stop()
        self.position_timer.stop()

        # Stop waveform loader thread if still running
        if self.waveform_loader and self.waveform_loader.isRunning():
            self.waveform_loader.quit()
            self.waveform_loader.wait()

        # Emit signal with current state to save progress
        self.sync_completed.emit(self.blocks_model)

        self.reject()

    def keyPressEvent(self, event: QKeyEvent):
        """Handle key press events."""
        if event.key() == Qt.Key.Key_Space:
            # Space key - mark start or end
            if self.current_start_time is None:
                self._mark_start()
            elif self.current_end_time is None:
                self._mark_end()
        elif event.key() == Qt.Key.Key_Return or event.key() == Qt.Key.Key_Enter:
            # Enter key - save and next
            if self.next_button.isEnabled():
                self._save_and_next()
        elif event.key() == Qt.Key.Key_Escape:
            # Escape key - close
            self._close_dialog()
        elif event.key() == Qt.Key.Key_P or event.key() == Qt.Key.Key_K:
            # P or K key - toggle playback
            self._toggle_playback()
        elif event.key() == Qt.Key.Key_Backspace or event.key() == Qt.Key.Key_Z:
            # Backspace or Z key - go back
            self._go_back()
        elif event.key() == Qt.Key.Key_R:
            # R key - restart block
            self._restart_block()
        elif event.key() == Qt.Key.Key_S:
            # S key - skip block
            self._skip_block()
        elif event.key() == Qt.Key.Key_BracketLeft or event.key() == Qt.Key.Key_Minus:
            # [ or - key - decrease speed
            self._decrease_speed()
        elif event.key() == Qt.Key.Key_BracketRight or event.key() == Qt.Key.Key_Plus:
            # ] or + key - increase speed
            self._increase_speed()
        elif event.key() == Qt.Key.Key_Left:
            # Left arrow - seek backward 5 seconds
            current_pos = self.media_player.position() / 1000.0
            self._seek_to(max(0, current_pos - 5.0))
        elif event.key() == Qt.Key.Key_Right:
            # Right arrow - seek forward 5 seconds
            current_pos = self.media_player.position() / 1000.0
            duration = self.media_player.duration() / 1000.0
            self._seek_to(min(duration, current_pos + 5.0))
        else:
            super().keyPressEvent(event)

    def closeEvent(self, event):
        """Handle dialog close event."""
        # Check if there's unsaved progress
        has_unsaved_progress = False
        if self.current_start_time is not None or self.current_end_time is not None:
            # User has marked start or end but hasn't saved
            has_unsaved_progress = True
        elif self.current_block_index < len(self.blocks):
            # Not all blocks are synced
            synced_count = sum(1 for block in self.blocks if block.is_positioned())
            if synced_count > 0:
                has_unsaved_progress = True

        if has_unsaved_progress:
            # Ask user if they want to save progress
            reply = QMessageBox.question(
                self,
                "Cerrar Sincronización",
                "¿Deseas guardar el progreso antes de cerrar?\n\n"
                f"Has sincronizado {sum(1 for b in self.blocks if b.is_positioned())} de {len(self.blocks)} bloques.",
                QMessageBox.StandardButton.Yes
                | QMessageBox.StandardButton.No
                | QMessageBox.StandardButton.Cancel,
                QMessageBox.StandardButton.Yes,
            )

            if reply == QMessageBox.StandardButton.Cancel:
                # User cancelled, don't close
                event.ignore()
                return
            elif reply == QMessageBox.StandardButton.Yes:
                # Save progress before closing
                self.media_player.stop()
                self.position_timer.stop()

                # Stop waveform loader thread if still running
                if self.waveform_loader and self.waveform_loader.isRunning():
                    self.waveform_loader.quit()
                    self.waveform_loader.wait()

                # Emit signal to save progress
                self.sync_completed.emit(self.blocks_model)

        # Clean up resources
        self.media_player.stop()
        self.position_timer.stop()

        # Stop waveform loader thread if still running
        if self.waveform_loader and self.waveform_loader.isRunning():
            self.waveform_loader.quit()
            self.waveform_loader.wait()

        super().closeEvent(event)
