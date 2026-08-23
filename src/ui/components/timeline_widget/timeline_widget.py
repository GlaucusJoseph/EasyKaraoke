"""Timeline widget component for the EasyKaraoke application."""

import logging
from pathlib import Path
from typing import Optional

from PyQt6.QtCore import QEvent, Qt, QThread, QTimer, QUrl, pyqtSignal
from PyQt6.QtGui import QBrush, QColor, QFont, QPainter, QPen
from PyQt6.QtMultimedia import QAudioOutput, QMediaPlayer
from PyQt6.QtWidgets import (
    QHBoxLayout,
    QLabel,
    QPushButton,
    QScrollBar,
    QVBoxLayout,
    QWidget,
)

from src.core.project_manager import ProjectManager
from src.models import LyricBlock, LyricsModel

logger = logging.getLogger(__name__)

# Try to import librosa for waveform loading
try:
    import librosa
    import numpy as np

    LIBROSA_AVAILABLE = True
except ImportError:
    LIBROSA_AVAILABLE = False
    np = None


class TimelineWaveformLoaderThread(QThread):
    """Thread for loading waveform data without blocking the UI."""

    # Signals
    waveform_loaded = pyqtSignal(list)  # waveform_data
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
            # Convert to list for easier handling
            waveform = y.tolist()

            # Emit the loaded data
            self.waveform_loaded.emit(waveform)
        except Exception as e:
            self.loading_failed.emit(str(e))


class TimelineDrawingWidget(QWidget):
    """Widget interno para dibujar el timeline (waveform, bloques, etc.)."""

    def __init__(self, timeline_widget, parent=None):
        """Initialize the timeline drawing widget.

        Args:
            timeline_widget: Referencia al TimelineWidget padre que contiene la lógica
            parent: Parent widget
        """
        super().__init__(parent)
        self.timeline_widget = timeline_widget
        self.setStyleSheet("background-color: #2b2b2b;")
        # Mouse tracking disabled (no tooltip to save resources)
        self.setMouseTracking(False)

    def paintEvent(self, event):
        """Paint the timeline drawing area."""
        # Delegar el dibujo al TimelineWidget padre
        self.timeline_widget._paint_timeline_area(self, event)

    def mousePressEvent(self, event):
        """Forward mouse press events to timeline widget."""
        self.timeline_widget._handle_drawing_widget_mouse_press(event)

    def mouseMoveEvent(self, event):
        """Forward mouse move events to timeline widget."""
        self.timeline_widget._handle_drawing_widget_mouse_move(event)

    def mouseReleaseEvent(self, event):
        """Forward mouse release events to timeline widget."""
        self.timeline_widget._handle_drawing_widget_mouse_release(event)

    def wheelEvent(self, event):
        """Forward wheel events to timeline widget."""
        self.timeline_widget._handle_drawing_widget_wheel(event)


class TimelineWidget(QWidget):
    """Widget for displaying timeline with lyric blocks."""

    # Signal emitted when user clicks on timeline to seek
    seek_requested = pyqtSignal(float)  # Emits position in seconds
    # Signal emitted when user clicks on timeline (to pause playback)
    timeline_clicked = pyqtSignal(float)  # Emits position in seconds
    # Signal emitted when a block's timing is updated
    block_timing_changed = pyqtSignal(
        int, float, float
    )  # Emits block_id, start_time, end_time
    # Signal emitted when a block is selected
    block_selected = pyqtSignal(object)  # Emits LyricBlock or None

    def __init__(
        self,
        parent=None,
        project_manager: Optional[ProjectManager] = None,
        restricted_time_range: Optional[tuple[float, float]] = None,
        show_word_blocks: bool = True,
        word_blocks_selectable: bool = True,
    ):
        """Initialize the timeline widget.

        Args:
            parent: Parent widget
            project_manager: Project manager instance
            restricted_time_range: Optional tuple (min_time, max_time) to restrict visible/reproducible range
            show_word_blocks: Whether to show word blocks (default: True)
            word_blocks_selectable: Whether word blocks can be selected/dragged (default: True)
        """
        super().__init__(parent)
        self.project_manager = project_manager
        self._blocks_model: Optional[LyricsModel] = None
        self._duration: float = 0.0  # Duration in seconds
        self._current_position: float = 0.0  # Current playback position in seconds
        self._waveform_data: Optional[list[float]] = (
            None  # Waveform data for visualization
        )
        self._current_file_path: Optional[str] = None  # Current audio/video file path

        # Configuration parameters
        self._restricted_time_range: Optional[tuple[float, float]] = (
            restricted_time_range
        )
        self._show_word_blocks: bool = show_word_blocks
        self._word_blocks_selectable: bool = word_blocks_selectable
        self._is_word_sync_mode: bool = False  # Track if we're in word sync mode

        # Timeline drawing parameters
        self._timeline_height = 60  # Height of the timeline area
        self._time_marker_spacing = 30  # Minimum pixels between time markers
        self._left_margin = 50  # Left margin for time labels
        self._right_margin = 20  # Right margin
        self._top_margin = 10  # Top margin
        self._bottom_margin = 10  # Bottom margin

        # Block drawing parameters
        self._block_row_height = 40  # Height of each block row
        self._block_spacing = 5  # Spacing between blocks
        self._selected_block_id: Optional[int] = None  # Currently selected block ID
        self._active_block_id: Optional[int] = None  # Currently playing block ID

        # Drag & drop / resize state
        self._dragging_block_id: Optional[int] = None  # Block being dragged/resized
        self._drag_start_x: float = 0.0  # X position where drag/resize started
        self._drag_start_time: float = 0.0  # Time position where drag started
        self._resize_edge: Optional[str] = None  # "left", "right" or None
        self._snap_to_markers = True  # Enable snap to time markers
        self._snap_interval = (
            0.01  # Snap interval in seconds (10ms for millisecond precision)
        )

        # Position indicator drag state
        self._dragging_position: bool = False  # Whether dragging the position indicator
        self._position_indicator_width = 3  # Width of position indicator in pixels

        # Mouse tracking disabled (no tooltip to save resources)
        self.setMouseTracking(False)

        # Zoom and scroll state
        self._zoom_factor: float = 1.0  # 1.0 = entire duration visible
        self._min_zoom: float = 1.0
        self._max_zoom: float = 10.0  # Up to 10x zoom
        self._view_start: float = 0.0  # Start time (in seconds) of visible window
        self._updating_scrollbar: bool = False  # Flag to prevent feedback loops

        # Waveform loader thread
        self._waveform_loader: Optional[TimelineWaveformLoaderThread] = None

        # Media player para reproducción de audio independiente
        self.media_player: Optional[QMediaPlayer] = None
        self.audio_output: Optional[QAudioOutput] = None

        # Timer para actualizar posición durante reproducción
        # Usamos 50ms igual que ManualSyncDialog para consistencia
        self.position_timer = QTimer()
        self.position_timer.timeout.connect(self._update_position)
        self.position_timer.setInterval(50)  # 50ms para actualización suave

        # Control de velocidad de reproducción
        # Mismas velocidades que ManualSyncDialog para consistencia
        self._playback_speed = 1.0
        self._available_speeds = [0.5, 0.75, 1.0, 1.25, 1.5, 2.0]

        # Estado de reproducción para control interno
        self._is_playing = False

        # Flag para evitar loops infinitos entre media player y timeline
        self._updating_from_player = False  # Flag para evitar loops

        self._setup_ui()

    def _setup_ui(self):
        """Set up the UI."""
        layout = QVBoxLayout()
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)  # Sin espacio entre controles y timeline

        # Crear y agregar barra de controles arriba del timeline
        self.controls_widget = self._create_playback_controls()
        layout.addWidget(self.controls_widget)

        # Crear widget separado para el área de dibujo del timeline
        # Este widget ocupará el espacio restante en el layout
        self.timeline_drawing_widget = TimelineDrawingWidget(self)
        layout.addWidget(
            self.timeline_drawing_widget, 1
        )  # Stretch factor = 1 para que ocupe espacio restante

        self.setLayout(layout)

        # Create horizontal scrollbar (will be drawn manually, not in layout)
        # El scrollbar es hijo del TimelineWidget principal para poder posicionarlo sobre el drawing widget
        self._scrollbar = QScrollBar(Qt.Orientation.Horizontal, self)
        self._scrollbar.setMinimum(0)
        self._scrollbar.setMaximum(1000)  # Will be updated based on zoom
        self._scrollbar.setValue(0)
        self._scrollbar.setPageStep(100)  # 10% of range per page
        self._scrollbar.valueChanged.connect(self._on_scrollbar_changed)
        # Scrollbar will be positioned and shown in _update_scrollbar()

        # Inicializar media player para reproducción de audio
        self.audio_output = QAudioOutput()
        self.media_player = QMediaPlayer()
        self.media_player.setAudioOutput(self.audio_output)

        # Conectar señales del media player
        # durationChanged: se emite cuando se carga la duración del archivo
        self.media_player.durationChanged.connect(self._on_duration_changed)
        # positionChanged: se emite cuando cambia la posición (pero usaremos el timer)
        # errorOccurred: se emite si hay un error al cargar/reproducir
        self.media_player.errorOccurred.connect(self._on_media_error)

        # Set minimum height for timeline (will adjust based on blocks)
        self._update_minimum_height()

        # Set background color
        self.setStyleSheet("background-color: #2b2b2b;")

    def _update_timeline_display(self):
        """Update the timeline drawing widget display."""
        if hasattr(self, "timeline_drawing_widget"):
            self.timeline_drawing_widget.update()

    def _create_playback_controls(self):
        """Crear barra de controles de reproducción compacta."""
        controls_widget = QWidget()
        controls_layout = QHBoxLayout()
        controls_layout.setContentsMargins(5, 5, 5, 5)
        controls_layout.setSpacing(5)
        controls_widget.setLayout(controls_layout)
        controls_widget.setMinimumHeight(45)
        controls_widget.setMaximumHeight(50)

        # Play/Pause button (toggle)
        self.play_button = QPushButton("▶ " + self.tr("Play"))
        self.play_button.setMinimumHeight(35)
        self.play_button.setToolTip(self.tr("Play/Pause (Space)"))
        controls_layout.addWidget(self.play_button)

        # Stop button
        self.stop_button = QPushButton("⏹ " + self.tr("Stop"))
        self.stop_button.setMinimumHeight(35)
        self.stop_button.setToolTip(self.tr("Stop playback"))
        controls_layout.addWidget(self.stop_button)

        # Speed decrease button
        self.speed_decrease_button = QPushButton("◀")
        self.speed_decrease_button.setMinimumWidth(30)
        self.speed_decrease_button.setMinimumHeight(35)
        self.speed_decrease_button.setToolTip(self.tr("Decrease playback speed"))
        controls_layout.addWidget(self.speed_decrease_button)

        # Speed label
        self.speed_label = QLabel("1.0x")
        self.speed_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.speed_label.setMinimumWidth(50)
        self.speed_label.setStyleSheet(
            "background-color: rgba(0, 0, 0, 0.3); "
            "color: white; padding: 5px; font-weight: bold;"
        )
        self.speed_label.setToolTip(self.tr("Current playback speed"))
        controls_layout.addWidget(self.speed_label)

        # Speed increase button
        self.speed_increase_button = QPushButton("▶")
        self.speed_increase_button.setMinimumWidth(30)
        self.speed_increase_button.setMinimumHeight(35)
        self.speed_increase_button.setToolTip(self.tr("Increase playback speed"))
        controls_layout.addWidget(self.speed_increase_button)

        # Spacer para empujar el time label a la derecha
        controls_layout.addStretch()

        # Time label
        self.time_label = QLabel("00:00 / 00:00")
        self.time_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.time_label.setStyleSheet(
            "background-color: rgba(0, 0, 0, 0.7); "
            "color: white; padding: 5px; font-weight: bold; font-family: monospace;"
        )
        self.time_label.setToolTip(self.tr("Current time / Total duration"))
        controls_layout.addWidget(self.time_label)

        # Inicialmente deshabilitar controles (se habilitarán cuando se cargue audio)
        self._enable_playback_controls(False)

        # Conectar señales de los controles
        self.play_button.clicked.connect(self._toggle_playback)
        self.stop_button.clicked.connect(self.stop)
        self.speed_decrease_button.clicked.connect(self._decrease_speed)
        self.speed_increase_button.clicked.connect(self._increase_speed)

        return controls_widget

    def _enable_playback_controls(self, enabled: bool):
        """Habilitar o deshabilitar controles de reproducción."""
        if hasattr(self, "play_button"):
            self.play_button.setEnabled(enabled)
        if hasattr(self, "stop_button"):
            self.stop_button.setEnabled(enabled)
        if hasattr(self, "speed_decrease_button"):
            self.speed_decrease_button.setEnabled(enabled)
        if hasattr(self, "speed_increase_button"):
            self.speed_increase_button.setEnabled(enabled)

    def changeEvent(self, event: QEvent):
        """Handle language change events."""
        if event.type() == QEvent.Type.LanguageChange:
            self._retranslate_ui()
        super().changeEvent(event)

    def _retranslate_ui(self):
        """Retranslate UI elements when language changes."""
        if hasattr(self, "play_button") and self.play_button:
            is_playing = (
                hasattr(self, "media_player")
                and self.media_player
                and self.media_player.playbackState()
                == QMediaPlayer.PlaybackState.PlayingState
            )
            self.play_button.setText(
                "⏸ " + self.tr("Pause") if is_playing else "▶ " + self.tr("Play")
            )
        if hasattr(self, "stop_button") and self.stop_button:
            self.stop_button.setText("⏹ " + self.tr("Stop"))
        if hasattr(self, "speed_decrease_button") and self.speed_decrease_button:
            self.speed_decrease_button.setToolTip(self.tr("Decrease playback speed"))
        if hasattr(self, "speed_increase_button") and self.speed_increase_button:
            self.speed_increase_button.setToolTip(self.tr("Increase playback speed"))
        if hasattr(self, "speed_label") and self.speed_label:
            self.speed_label.setToolTip(self.tr("Current playback speed"))
        if hasattr(self, "time_label") and self.time_label:
            self.time_label.setToolTip(self.tr("Current time / Total duration"))

    def _on_duration_changed(self, duration_ms: int):
        """Handle duration change from media player."""
        duration_sec = duration_ms / 1000.0
        if duration_sec > 0:
            self._duration = duration_sec
            self.set_duration(duration_sec)  # Actualizar visualización
            # Habilitar controles cuando se carga un archivo válido
            self._enable_playback_controls(True)
            # Actualizar label de tiempo
            self._update_time_label()

    def _on_media_error(self, error, error_string):
        """Handle media player errors."""
        logger.error("Error en media player del timeline: %s", error_string)
        # Deshabilitar controles si hay error
        self._enable_playback_controls(False)
        # Detener reproducción si está reproduciendo
        if self._is_playing:
            self.pause()

    def _get_timeline_area(self) -> tuple[int, int]:
        """
        Calculate timeline drawing area (x position and width).

        Returns:
            Tuple of (timeline_x, timeline_width) using 90% of widget width
            with equal margins on both sides.
        """
        # Usar el ancho del widget de dibujo si existe, sino el del widget principal
        if hasattr(self, "timeline_drawing_widget") and self.timeline_drawing_widget:
            width = self.timeline_drawing_widget.width()
        else:
            width = self.width()
        timeline_width = int(width * 0.9)  # 90% of total width
        margin = (width - timeline_width) // 2  # Equal margins on both sides
        timeline_x = margin
        return timeline_x, timeline_width

    def _get_view_params(self, timeline_width: int) -> tuple[float, float, float]:
        """
        Calculate visible window and current scale factor.

        Returns:
            Tuple of (view_start, visible_duration, pixels_per_second)
        """
        if self._duration <= 0 or timeline_width <= 0:
            return 0.0, 1.0, 1.0

        # Get effective duration (restricted range if set)
        effective_duration = self._duration
        effective_start = 0.0
        if self._restricted_time_range:
            min_time, max_time = self._restricted_time_range
            effective_start = min_time
            effective_duration = max_time - min_time

        # Visible duration based on zoom
        visible_duration = max(effective_duration / self._zoom_factor, 0.001)
        visible_duration = min(visible_duration, effective_duration)

        # Ensure view_start is within valid bounds (considering restricted range)
        max_view_start = max(0.0, effective_duration - visible_duration)
        self._view_start = max(0.0, min(self._view_start, max_view_start))

        # Adjust view_start to be relative to effective_start
        actual_view_start = effective_start + self._view_start

        pixels_per_second = timeline_width / visible_duration
        return actual_view_start, visible_duration, pixels_per_second

    def _update_scrollbar(self):
        """Update scrollbar position, size, and range based on current zoom and view."""
        # Position scrollbar at the bottom of the drawing widget, aligned with timeline area
        if not hasattr(self, "timeline_drawing_widget"):
            return

        scrollbar_height = 20  # Height of scrollbar
        drawing_widget = self.timeline_drawing_widget
        # Obtener posición del drawing widget relativa al TimelineWidget
        drawing_widget_y = drawing_widget.y()
        scrollbar_y = drawing_widget_y + drawing_widget.height() - scrollbar_height
        timeline_x, timeline_width = self._get_timeline_area()

        # Set scrollbar geometry to match timeline area (90% width with margins)
        # El scrollbar es hijo del TimelineWidget principal
        self._scrollbar.setGeometry(
            timeline_x, scrollbar_y, timeline_width, scrollbar_height
        )
        self._scrollbar.show()  # Always visible

        if self._duration <= 0:
            self._scrollbar.setEnabled(False)
            return

        # Calculate visible duration
        _, visible_duration, _ = self._get_view_params(timeline_width)

        # Enable scrollbar only if zoomed in (visible duration < total duration)
        if self._zoom_factor <= 1.0 or visible_duration >= self._duration:
            self._scrollbar.setEnabled(False)
            return

        self._scrollbar.setEnabled(True)

        # Set scrollbar range: use a fixed range (0-10000) for smooth scrolling
        # Map view_start to scrollbar value
        max_view_start = max(0.0, self._duration - visible_duration)
        scrollbar_max = 10000

        if max_view_start > 0:
            # Map view_start (0 to max_view_start) to scrollbar (0 to scrollbar_max)
            scrollbar_value = int((self._view_start / max_view_start) * scrollbar_max)
            scrollbar_value = max(0, min(scrollbar_value, scrollbar_max))
        else:
            scrollbar_value = 0

        # Update scrollbar without triggering valueChanged signal
        self._updating_scrollbar = True
        self._scrollbar.setMaximum(scrollbar_max)
        self._scrollbar.setValue(scrollbar_value)
        # Set page step proportional to visible duration
        page_step = int((visible_duration / self._duration) * scrollbar_max)
        self._scrollbar.setPageStep(max(1, page_step))
        self._updating_scrollbar = False

    def _on_scrollbar_changed(self, value: int):
        """Handle scrollbar value change to update view_start."""
        if self._updating_scrollbar or self._duration <= 0:
            return

        timeline_x, timeline_width = self._get_timeline_area()
        _, visible_duration, _ = self._get_view_params(timeline_width)

        max_view_start = max(0.0, self._duration - visible_duration)
        if max_view_start <= 0:
            self._view_start = 0.0
        else:
            # Map scrollbar value (0 to max) to view_start (0 to max_view_start)
            scrollbar_max = self._scrollbar.maximum()
            if scrollbar_max > 0:
                self._view_start = (value / scrollbar_max) * max_view_start
            else:
                self._view_start = 0.0

        self.update()

    def _time_to_x(self, time_sec: float, timeline_x: int, timeline_width: int) -> int:
        """
        Convert time in seconds to X pixel position considering zoom and scroll.

        Args:
            time_sec: Time in seconds
            timeline_x: X position of timeline start
            timeline_width: Width of timeline area

        Returns:
            X pixel position
        """
        view_start, visible_duration, pixels_per_second = self._get_view_params(
            timeline_width
        )

        # Clamp time to effective range
        if self._restricted_time_range:
            min_time, max_time = self._restricted_time_range
            clamped_time = max(min_time, min(time_sec, max_time))
        else:
            clamped_time = max(0.0, min(time_sec, self._duration))

        return int(timeline_x + (clamped_time - view_start) * pixels_per_second)

    def _x_to_time(self, x_pos: float, timeline_x: int, timeline_width: int) -> float:
        """
        Convert X pixel position to time in seconds considering zoom and scroll.

        Args:
            x_pos: X pixel position
            timeline_x: X position of timeline start
            timeline_width: Width of timeline area

        Returns:
            Time in seconds (clamped to restricted range if set)
        """
        view_start, visible_duration, pixels_per_second = self._get_view_params(
            timeline_width
        )
        relative_x = max(0.0, min(x_pos - timeline_x, timeline_width))
        time_sec = view_start + relative_x / pixels_per_second

        # Clamp to restricted range if set
        if self._restricted_time_range:
            min_time, max_time = self._restricted_time_range
            time_sec = max(min_time, min(time_sec, max_time))
        else:
            time_sec = max(0.0, min(time_sec, self._duration))

        return time_sec

    def _paint_timeline_area(self, drawing_widget, event):
        """Paint the timeline drawing area (llamado desde TimelineDrawingWidget)."""
        painter = QPainter(drawing_widget)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)

        width = drawing_widget.width()
        height = drawing_widget.height()

        # Calculate timeline drawing area - use 90% of width with equal margins
        timeline_y = self._top_margin
        timeline_height = self._timeline_height
        timeline_x, timeline_width = self._get_timeline_area()

        # Draw background - clear entire widget first to remove any leftover drawings
        bg_color = self.palette().color(self.palette().ColorRole.Window)
        painter.fillRect(0, 0, width, height, bg_color)

        if self._duration <= 0:
            # No duration available, show placeholder
            painter.setPen(QPen(Qt.GlobalColor.gray, 1))
            painter.drawText(
                timeline_x,
                timeline_y + timeline_height // 2,
                "Carga un archivo de audio/video para ver el timeline",
            )
            return

        # Draw waveform in background (if available)
        if self._waveform_data and self._duration > 0:
            self._draw_waveform(painter, timeline_x, timeline_width, height)

        # Darken background for elapsed time region (behind the current time line)
        # Only darken within the timeline area, not the margins
        if self._duration > 0 and timeline_width > 0:
            elapsed_x = self._time_to_x(
                self._current_position, timeline_x, timeline_width
            )
            elapsed_x = max(timeline_x, min(elapsed_x, timeline_x + timeline_width))
            past_rect_color = QColor(0, 0, 0, 100)  # Semi-transparent dark overlay
            # Only darken the timeline area, not the margins
            painter.fillRect(
                timeline_x, 0, elapsed_x - timeline_x, height, past_rect_color
            )

        # Draw timeline axis (horizontal line) - centered in entire widget
        painter.setPen(QPen(Qt.GlobalColor.white, 2))
        axis_y = height // 2
        painter.drawLine(timeline_x, axis_y, timeline_x + timeline_width, axis_y)

        # Draw time markers (using full widget height for centering)
        self._draw_time_markers(
            painter, timeline_x, timeline_y, timeline_width, timeline_height, height
        )

        # Draw current position indicator (always show, even at 0:00)
        if self._duration > 0:
            self._draw_position_indicator(
                painter, timeline_x, 0, timeline_width, height
            )

        # Draw blocks below the timeline
        # Only draw if we have a valid blocks model (prevents drawing stale blocks)
        if self._blocks_model is not None:
            blocks_start_y = timeline_y + timeline_height + self._block_spacing
            self._draw_blocks(painter, timeline_x, blocks_start_y, timeline_width)

        # Update scrollbar after painting
        self._update_scrollbar()

    def resizeEvent(self, event):
        """Handle widget resize to update scrollbar position."""
        super().resizeEvent(event)
        self._update_scrollbar()

    def _draw_time_markers(
        self,
        painter: QPainter,
        x: int,
        y: int,
        width: int,
        height: int,
        widget_height: int,
    ):
        """Draw time markers on the timeline."""
        if self._duration <= 0:
            return

        # Get view parameters for zoom/scroll
        view_start, visible_duration, pixels_per_second = self._get_view_params(width)
        seconds_per_marker = self._time_marker_spacing / pixels_per_second

        # Round to nice intervals (30s, 1min, 2min, 5min, etc.)
        if seconds_per_marker <= 30:
            interval = 30  # 30 seconds
        elif seconds_per_marker <= 60:
            interval = 60  # 1 minute
        elif seconds_per_marker <= 120:
            interval = 120  # 2 minutes
        elif seconds_per_marker <= 300:
            interval = 300  # 5 minutes
        else:
            interval = 600  # 10 minutes

        # Draw markers
        painter.setPen(QPen(Qt.GlobalColor.lightGray, 1))
        font = QFont()
        font.setPointSize(8)
        painter.setFont(font)

        # Use widget center for axis alignment
        axis_y = widget_height // 2

        # Draw markers only for visible time range
        start_time = max(0.0, view_start)
        end_time = min(self._duration, view_start + visible_duration)

        last_drawn_time = None
        time = start_time
        while time <= end_time:
            x_pos = self._time_to_x(time, x, width)

            # Draw vertical line
            marker_height = (
                10 if int(time) % 60 == 0 else 5
            )  # Longer marker for minutes
            painter.drawLine(
                x_pos, axis_y - marker_height // 2, x_pos, axis_y + marker_height // 2
            )

            # Draw time label (only for minute markers or if there's space)
            # Position text below the marker, aligned to bottom
            if int(time) % 60 == 0 or interval < 60:
                time_str = self._format_time(time)
                text_rect = painter.fontMetrics().boundingRect(time_str)
                # Position text below the marker, with some spacing
                text_y = axis_y + marker_height // 2 + text_rect.height() + 5
                # Ensure text doesn't go outside widget bounds
                text_y = min(text_y, widget_height - 5)
                # Center text horizontally on marker
                text_x = x_pos - text_rect.width() // 2
                # Ensure text doesn't go outside timeline bounds
                if text_x < x:
                    text_x = x
                elif text_x + text_rect.width() > x + width:
                    text_x = x + width - text_rect.width()
                painter.drawText(text_x, text_y, time_str)

            last_drawn_time = time
            time += interval

        # Ensure final time marker and label at the end of the timeline (if visible)
        final_time = self._duration
        if view_start <= final_time <= view_start + visible_duration:
            end_x = self._time_to_x(final_time, x, width)
            if end_x > x + width:
                end_x = x + width

            # Only draw if the last loop marker was not already at the exact end time
            if last_drawn_time is None or abs(final_time - last_drawn_time) > 1e-3:
                marker_height = 10 if int(final_time) % 60 == 0 else 5
                painter.drawLine(
                    end_x,
                    axis_y - marker_height // 2,
                    end_x,
                    axis_y + marker_height // 2,
                )

                # Draw label for final time (always useful)
                time_str = self._format_time(final_time)
            text_rect = painter.fontMetrics().boundingRect(time_str)
            text_y = axis_y + marker_height // 2 + text_rect.height() + 5
            text_y = min(text_y, widget_height - 5)
            text_x = end_x - text_rect.width() // 2
            if text_x < x:
                text_x = x
            elif text_x + text_rect.width() > x + width:
                text_x = x + width - text_rect.width()
            painter.drawText(text_x, text_y, time_str)

    def _draw_waveform(self, painter: QPainter, x: int, width: int, height: int):
        """Draw audio waveform in the background of the timeline."""
        if not self._waveform_data or self._duration <= 0:
            return

        view_start, visible_duration, pixels_per_second = self._get_view_params(width)
        axis_y = height // 2

        # Calculate how many samples to show (downsample if needed)
        num_samples = len(self._waveform_data)

        # Calculate step based ONLY on zoom factor and width, NOT on scroll position
        # This ensures consistent waveform appearance regardless of scroll position
        # The step should be the same for a given zoom level
        # Formula: step = num_samples / (width * zoom_factor)
        # This ensures that for a given zoom level, we always show the same
        # level of detail regardless of where we're scrolled to
        if width > 0 and self._zoom_factor > 0:
            step = max(1, int(num_samples / (width * self._zoom_factor)))
        else:
            step = 1

        # Draw waveform as vertical bars (waveform visualization)
        waveform_color = QColor(100, 150, 200, 120)  # Semi-transparent blue
        painter.setPen(QPen(waveform_color, 1))

        # Calculate max amplitude for normalization (use entire waveform, not just visible)
        # This ensures consistent scaling regardless of zoom/scroll
        # Cache this if it doesn't change (it shouldn't unless waveform data changes)
        if (
            not hasattr(self, "_waveform_max_amplitude")
            or self._waveform_max_amplitude is None
        ):
            self._waveform_max_amplitude = (
                max(abs(sample) for sample in self._waveform_data)
                if self._waveform_data
                else 1.0
            )
            if self._waveform_max_amplitude == 0:
                self._waveform_max_amplitude = 1.0

        max_amplitude = self._waveform_max_amplitude

        # Draw waveform bars only for visible time range
        start_sample = int((view_start / self._duration) * num_samples)
        end_sample = int(
            ((view_start + visible_duration) / self._duration) * num_samples
        )
        start_sample = max(0, min(start_sample, num_samples))
        end_sample = max(0, min(end_sample, num_samples))

        # Draw waveform with consistent positioning
        # Use a fixed step that only depends on zoom, not scroll position
        # IMPORTANT: Align start_sample to step boundary to ensure we always
        # sample the same positions regardless of scroll position
        # This prevents the waveform from "shifting" when scrolling
        aligned_start = (start_sample // step) * step

        for i in range(aligned_start, end_sample, step):
            time_pos = (i / num_samples) * self._duration
            x_pos = self._time_to_x(time_pos, x, width)

            # Skip if outside visible area
            if x_pos < x or x_pos > x + width:
                continue

            # Normalize amplitude to fit in timeline area
            # Use the same max_amplitude for all samples to maintain consistency
            amplitude = abs(self._waveform_data[i]) / max_amplitude
            # Scale to fit in available space (leave some margin)
            # Use a fixed scale factor that doesn't depend on visible duration
            wave_height = int(amplitude * (height // 2 - 10))

            # Draw vertical line representing amplitude at this point
            if wave_height > 0:
                painter.drawLine(
                    x_pos, axis_y - wave_height, x_pos, axis_y + wave_height
                )

    def _draw_position_indicator(
        self, painter: QPainter, x: int, y: int, width: int, height: int
    ):
        """Draw current playback position indicator."""
        if self._duration <= 0:
            return

        x_pos = self._time_to_x(self._current_position, x, width)

        # Draw vertical line for current position - white with 70% opacity
        # Make it slightly wider when dragging for better visibility
        line_width = 3 if self._dragging_position else 2
        white_color = QColor(255, 255, 255, 178)  # 70% opacity (255 * 0.7 ≈ 178)
        painter.setPen(QPen(white_color, line_width))
        # Draw line across entire widget height
        painter.drawLine(x_pos, 0, x_pos, self.height())

    def _draw_blocks(self, painter: QPainter, x: int, start_y: int, width: int):
        """Draw lyric blocks positioned on timeline based on their timing."""
        if not self._blocks_model or self._duration <= 0:
            return

        blocks = self._blocks_model.get_blocks()
        if not blocks:
            return

        # Set clipping region to prevent drawing outside timeline area
        painter.save()  # Save current painter state
        painter.setClipRect(x, 0, width, self.height())  # Clip to timeline width

        # Get view parameters for zoom/scroll
        view_start, visible_duration, pixels_per_second = self._get_view_params(width)

        # Group blocks by row (Y position) - blocks that overlap go to different rows
        block_rows = self._calculate_block_rows(blocks)

        for row_index, row_blocks in block_rows.items():
            row_y = start_y + row_index * (self._block_row_height + self._block_spacing)

            for block in row_blocks:
                # In word sync mode, the model should only contain word blocks
                # So we show all blocks in the model when in word sync mode
                # In normal mode, we can optionally filter word blocks if needed
                if not self._is_word_sync_mode:
                    # In normal mode, check if this is a word block and filter if needed
                    is_word_block = (
                        len(block.text.split()) == 1
                        and "\n" not in block.text
                        and block.is_positioned()
                        and (block.end_time - block.start_time)
                        < 2.0  # Word blocks are typically < 2 seconds
                    )
                    if is_word_block and not self._show_word_blocks:
                        continue  # Skip word blocks if they shouldn't be shown in normal mode
                # Only draw blocks that are visible in current view
                if block.is_positioned():
                    # Check if block overlaps with visible time range
                    if (
                        block.end_time < view_start
                        or block.start_time > view_start + visible_duration
                    ):
                        continue  # Skip blocks outside visible range

                    # Block has timing - position it on timeline
                    block_start_x = self._time_to_x(block.start_time, x, width)
                    block_end_x = self._time_to_x(block.end_time, x, width)

                    # Clip block to timeline boundaries (respect margins)
                    block_start_x = max(x, block_start_x)
                    block_end_x = min(x + width, block_end_x)

                    block_width = max(20, block_end_x - block_start_x)  # Min 20px width
                else:
                    # Block has no timing - show at start with default width
                    block_start_x = x
                    block_width = max(
                        20, int(2.0 * pixels_per_second)
                    )  # Default 2 seconds width

                # Get color for this block from the model (based on style mode and group)
                color_hex = self._blocks_model.get_block_color(block)
                color = QColor(color_hex)

                # Check if this block is selected, active, or being dragged
                is_selected = block.id == self._selected_block_id
                is_dragging = block.id == self._dragging_block_id
                is_active = block.id == self._active_block_id

                # Use different colors for different states
                if is_dragging:
                    # Dragging: bright yellow
                    block_color = color.lighter(130)
                    border_color = QColor(255, 255, 0)  # Yellow border
                    border_width = 2
                elif is_active:
                    # Active (playing): bright green with pulsing effect
                    block_color = QColor(
                        0, 255, 0, 180
                    )  # Bright green with transparency
                    border_color = QColor(0, 255, 0)  # Green border
                    border_width = 3
                elif is_selected:
                    # Selected: bright yellow
                    block_color = color.lighter(130)
                    border_color = QColor(255, 255, 0)  # Yellow border
                    border_width = 2
                else:
                    # Normal: darker
                    block_color = color.darker(120)
                    border_color = color
                    border_width = 1

                # Draw block rectangle
                painter.setBrush(QBrush(block_color))
                painter.setPen(QPen(border_color, border_width))
                painter.drawRoundedRect(
                    block_start_x, row_y, block_width, self._block_row_height, 5, 5
                )

                # Draw block text
                painter.setPen(QPen(Qt.GlobalColor.white, 1))
                font = QFont()
                font.setPointSize(9)
                font.setBold(is_selected or is_dragging or is_active)
                painter.setFont(font)

                # Truncate text if too long
                text = block.text
                if "\n" in text:
                    text = text.split("\n")[0] + "..."  # Show first line only

                # Calculate text position (centered vertically in block)
                text_y = row_y + self._block_row_height // 2 + 5
                text_x = block_start_x + 10  # Left padding

                # Draw text with ellipsis if needed
                text_rect_width = block_width - 20  # Leave padding on both sides
                metrics = painter.fontMetrics()
                elided_text = metrics.elidedText(
                    text, Qt.TextElideMode.ElideRight, text_rect_width
                )
                painter.drawText(text_x, text_y, elided_text)

                # Draw time labels if block is positioned
                if block.is_positioned():
                    time_font = QFont()
                    time_font.setPointSize(7)
                    painter.setFont(time_font)
                    # Use bright yellow/white for better visibility
                    painter.setPen(QPen(QColor(255, 255, 200), 1))

                    # Draw start time on left
                    start_time_str = self._format_time(block.start_time)
                    painter.drawText(block_start_x + 5, row_y + 12, start_time_str)

                    # Draw end time on right
                    end_time_str = self._format_time(block.end_time)
                    end_time_width = metrics.boundingRect(end_time_str).width()
                    painter.drawText(
                        block_start_x + block_width - end_time_width - 5,
                        row_y + 12,
                        end_time_str,
                    )

                # Draw block ID in top-right corner
                id_font = QFont()
                id_font.setPointSize(7)
                painter.setFont(id_font)
                # Use bright cyan/white for block ID
                painter.setPen(QPen(QColor(200, 255, 255), 1))
                id_text = f"#{block.id}"
                id_rect = metrics.boundingRect(id_text)
                painter.drawText(
                    block_start_x + block_width - id_rect.width() - 5,
                    row_y + id_rect.height() + 5,
                    id_text,
                )

                # Draw drag indicator if dragging
                if is_dragging:
                    painter.setPen(QPen(Qt.GlobalColor.yellow, 2, Qt.PenStyle.DashLine))
                    painter.drawRect(
                        block_start_x, row_y, block_width, self._block_row_height
                    )

                # Draw active indicator if this is the currently playing block
                if is_active:
                    # Draw animated pulse effect indicator
                    painter.setPen(QPen(QColor(0, 255, 0), 3, Qt.PenStyle.SolidLine))
                    painter.drawRect(
                        block_start_x, row_y, block_width, self._block_row_height
                    )

        # Restore painter state (remove clipping)
        painter.restore()

    def _calculate_block_rows(
        self, blocks: list[LyricBlock]
    ) -> dict[int, list[LyricBlock]]:
        """
        Calculate which row each block should be in to avoid overlaps.

        Returns a dictionary mapping row index to list of blocks in that row.
        """
        if not blocks:
            return {}

        # Simple algorithm: assign blocks to rows, checking for overlaps
        rows: dict[int, list[LyricBlock]] = {}

        for block in blocks:
            assigned = False
            row_index = 0

            while not assigned:
                if row_index not in rows:
                    rows[row_index] = []

                # Check if block overlaps with any block in this row
                overlaps = False
                for existing_block in rows[row_index]:
                    if block.is_positioned() and existing_block.is_positioned():
                        # Check for overlap
                        if not (
                            block.end_time <= existing_block.start_time
                            or block.start_time >= existing_block.end_time
                        ):
                            overlaps = True
                            break

                if not overlaps:
                    rows[row_index].append(block)
                    assigned = True
                else:
                    row_index += 1

        return rows

    def _update_minimum_height(self):
        """Update minimum height based on number of block rows."""
        base_height = self._timeline_height + self._top_margin + self._bottom_margin

        if self._blocks_model:
            blocks = self._blocks_model.get_blocks()
            if blocks:
                block_rows = self._calculate_block_rows(blocks)
                num_rows = len(block_rows)
                if num_rows > 0:
                    blocks_height = (
                        num_rows * self._block_row_height
                        + (num_rows - 1) * self._block_spacing
                        + self._block_spacing  # Space between timeline and blocks
                    )
                    base_height += blocks_height

        self.setMinimumHeight(base_height)

    def _format_time(self, seconds: float) -> str:
        """Format time in seconds to MM:SS:MS format."""
        total_minutes = int(seconds // 60)
        secs = int(seconds % 60)
        milliseconds = int((seconds % 1) * 1000)
        return f"{total_minutes:02d}:{secs:02d}:{milliseconds:03d}"

    def set_duration(self, duration: float):
        """
        Set the total duration of the media.

        Args:
            duration: Duration in seconds
        """
        old_duration = self._duration
        self._duration = max(0.0, duration)

        # Reset zoom and scroll when duration changes significantly
        if abs(old_duration - self._duration) > 0.1:
            self._zoom_factor = 1.0
            self._view_start = 0.0

        self._update_scrollbar()
        self._update_timeline_display()  # Trigger repaint

    def set_restricted_time_range(
        self, min_time: Optional[float] = None, max_time: Optional[float] = None
    ):
        """
        Set or clear the restricted time range for the timeline.

        Args:
            min_time: Minimum time in seconds (None to clear restriction)
            max_time: Maximum time in seconds (None to clear restriction)
        """
        if min_time is None or max_time is None:
            self._restricted_time_range = None
        else:
            self._restricted_time_range = (min_time, max_time)
            # Reset view to start of restricted range
            self._view_start = 0.0
            # Auto-zoom to show the restricted range
            if self._duration > 0:
                timeline_x, timeline_width = self._get_timeline_area()
                if timeline_width > 0:
                    restricted_duration = max_time - min_time
                    self._zoom_factor = max(
                        1.0, min(self._max_zoom, self._duration / restricted_duration)
                    )
        self._update_scrollbar()
        self.update()

    def set_word_sync_mode(
        self,
        enabled: bool,
        show_word_blocks: bool = False,
        word_blocks_selectable: bool = False,
    ):
        """
        Configure word sync mode settings.

        Args:
            enabled: Whether we're in word sync mode
            show_word_blocks: Whether to show word blocks (default: False)
            word_blocks_selectable: Whether word blocks can be selected (default: False)
        """
        self._is_word_sync_mode = enabled
        self._show_word_blocks = show_word_blocks
        self._word_blocks_selectable = word_blocks_selectable
        self.update()

    def set_position(self, position: float):
        """
        Set the current playback position.

        Args:
            position: Position in seconds
        """
        # Clamp position to restricted range if set
        if self._restricted_time_range:
            min_time, max_time = self._restricted_time_range
            self._current_position = max(min_time, min(position, max_time))
        else:
            self._current_position = max(0.0, min(position, self._duration))

        # Update active block based on current position
        self._update_active_block(self._current_position)

        # Actualizar posición del media player SOLO si no viene del player
        # Esto evita loops infinitos
        if (
            self.media_player
            and self.media_player.source().isValid()
            and not self._updating_from_player
        ):
            position_ms = int(self._current_position * 1000)
            current_ms = self.media_player.position()
            # Solo actualizar si hay diferencia significativa (más de 50ms)
            if abs(current_ms - position_ms) > 50:
                self.media_player.setPosition(position_ms)

        # Actualizar label de tiempo
        self._update_time_label()

        self.update()  # Trigger repaint

    def zoom_to_time_range(
        self, start_time: float, end_time: float, padding: float = 0.5
    ):
        """
        Zoom the timeline to show a specific time range with optional padding.

        Args:
            start_time: Start time in seconds
            end_time: End time in seconds
            padding: Additional time (in seconds) to show before and after the range
        """
        if self._duration <= 0:
            return

        # Get effective bounds (restricted range if set)
        effective_start = 0.0
        effective_end = self._duration
        if self._restricted_time_range:
            effective_start, effective_end = self._restricted_time_range

        # Add padding on both sides, but respect restricted range
        padded_start = max(effective_start, start_time - padding)
        padded_end = min(effective_end, end_time + padding)
        padded_duration = padded_end - padded_start

        # Calculate zoom factor needed to show this range
        # We want the visible duration to be approximately the padded duration
        timeline_x, timeline_width = self._get_timeline_area()
        if timeline_width <= 0:
            return

        # Calculate zoom factor: we want visible_duration = padded_duration
        # visible_duration = effective_duration / zoom_factor
        # So: zoom_factor = effective_duration / padded_duration
        effective_duration = effective_end - effective_start
        self._zoom_factor = max(
            1.0, min(self._max_zoom, effective_duration / padded_duration)
        )

        # Set view_start to show the padded range (relative to effective_start)
        self._view_start = padded_start - effective_start

        # Ensure view_start is within valid bounds
        _, visible_duration, _ = self._get_view_params(timeline_width)
        max_view_start = max(0.0, effective_duration - visible_duration)
        self._view_start = max(0.0, min(self._view_start, max_view_start))

        self._update_scrollbar()
        self.update()

    def reset_zoom(self):
        """Reset zoom to show entire duration."""
        self._zoom_factor = 1.0
        self._view_start = 0.0
        self._update_scrollbar()
        self.update()

    def _update_active_block(self, position: float):
        """
        Update the active block ID based on current playback position.

        Args:
            position: Current playback position in seconds
        """
        if not self._blocks_model:
            self._active_block_id = None
            return

        # Find which block contains the current position
        blocks = self._blocks_model.get_blocks()
        for block in blocks:
            if block.is_positioned():
                if block.start_time <= position <= block.end_time:
                    self._active_block_id = block.id
                    return

        # No block contains current position
        self._active_block_id = None

    def load_waveform(self, file_path: str):
        """
        Load waveform data from audio/video file.

        Args:
            file_path: Path to the audio/video file
        """
        # Cancel any existing loader thread
        if self._waveform_loader and self._waveform_loader.isRunning():
            self._waveform_loader.quit()
            self._waveform_loader.wait()
            self._waveform_loader = None

        if not file_path or not Path(file_path).exists():
            self._waveform_data = None
            self._current_file_path = None
            self._waveform_max_amplitude = None  # Invalidate cache
            self.update()
            return

        self._current_file_path = file_path

        if not LIBROSA_AVAILABLE:
            self._waveform_data = None
            self._waveform_max_amplitude = None  # Invalidate cache
            self.update()
            return

        # Load waveform in background thread (slow operation)
        logger.debug("Loading waveform for timeline in background...")
        self._waveform_loader = TimelineWaveformLoaderThread(file_path)
        self._waveform_loader.waveform_loaded.connect(self._on_waveform_loaded)
        self._waveform_loader.loading_failed.connect(self._on_waveform_failed)
        self._waveform_loader.start()

    def load_audio_file(self, file_path: str):
        """
        Cargar archivo de audio para reproducción y visualización.

        Este método carga el archivo tanto en el media player (para reproducción)
        como en el waveform loader (para visualización). Mantiene compatibilidad
        con el método load_waveform() existente.

        IMPORTANTE: Este método es completamente independiente del VideoPreview.
        - No depende de señales del preview (duration_changed, position_changed)
        - Carga el archivo original directamente (no preview.mp4)
        - Funciona incluso si el preview no está cargado o no existe
        - El timeline tiene su propio media_player independiente

        Args:
            file_path: Ruta al archivo de audio/video original (no preview.mp4)
        """
        # Validar que el media player esté inicializado
        if not self.media_player:
            logger.error("Media player no está inicializado")
            return

        # Primero cargar el waveform para visualización (mantiene funcionalidad existente)
        # Esto asegura compatibilidad con código que espera que load_waveform() se llame
        # VERIFICADO: load_waveform() no tiene dependencias del preview
        self.load_waveform(file_path)

        # Luego cargar el archivo en el media player para reproducción
        if file_path and Path(file_path).exists():
            try:
                url = QUrl.fromLocalFile(file_path)
                self.media_player.setSource(url)
                # La duración se establecerá automáticamente cuando durationChanged se emita
                # Los controles se habilitarán en _on_duration_changed() cuando se cargue la duración
            except Exception as e:
                logger.error("Error al cargar archivo en media player: %s", e)
                # Si hay error, limpiar el estado
                self.media_player.setSource(QUrl())
                self._duration = 0.0
                self._current_position = 0.0
                self._enable_playback_controls(False)
                self._update_time_label()
        else:
            # Si el archivo no existe o es inválido, limpiar el media player
            self.media_player.setSource(QUrl())
            self._duration = 0.0
            self._current_position = 0.0
            # Detener cualquier reproducción en curso
            if self._is_playing:
                self.pause()
            # Deshabilitar controles si no hay archivo
            self._enable_playback_controls(False)
            # Actualizar label de tiempo
            self._update_time_label()
            # Actualizar visualización
            self.update()

    def play(self):
        """Iniciar reproducción de audio."""
        if self.media_player and self._duration > 0:
            self.media_player.play()
            self.position_timer.start()  # Iniciar actualización de posición
            self._is_playing = True
            if hasattr(self, "play_button"):
                self.play_button.setText("⏸ " + self.tr("Pause"))

    def pause(self):
        """Pausar reproducción de audio."""
        if self.media_player:
            self.media_player.pause()
            self.position_timer.stop()  # Detener actualización de posición
            self._is_playing = False
            if hasattr(self, "play_button"):
                self.play_button.setText("▶ " + self.tr("Play"))

    def stop(self):
        """Detener reproducción y resetear posición."""
        if self.media_player:
            self.media_player.stop()
            self.position_timer.stop()
            self._is_playing = False
            # Actualizar botón de play/pause
            if hasattr(self, "play_button"):
                self.play_button.setText("▶ " + self.tr("Play"))
            # Resetear posición a 0
            self.set_position(0.0)

    def _update_position(self):
        """Actualizar posición visual durante reproducción."""
        if not self.media_player or not self._is_playing:
            return

        # Marcar que estamos actualizando desde el player
        self._updating_from_player = True

        try:
            position_ms = self.media_player.position()
            position_sec = position_ms / 1000.0

            # Actualizar posición visual (esto NO actualizará el player por el flag)
            self.set_position(position_sec)

            # Actualizar label de tiempo
            self._update_time_label()

            # Verificar si llegamos al final
            duration_ms = self.media_player.duration()
            if duration_ms > 0 and position_ms >= duration_ms - 100:
                self.pause()
        finally:
            # Siempre resetear el flag
            self._updating_from_player = False

    def _toggle_playback(self):
        """Alternar entre reproducir y pausar."""
        if self._is_playing:
            self.pause()
            if hasattr(self, "play_button"):
                self.play_button.setText("▶ " + self.tr("Play"))
        else:
            self.play()
            if hasattr(self, "play_button"):
                self.play_button.setText("⏸ " + self.tr("Pause"))

    def _decrease_speed(self):
        """Disminuir velocidad de reproducción."""
        try:
            current_idx = self._available_speeds.index(self._playback_speed)
            if current_idx > 0:
                new_speed = self._available_speeds[current_idx - 1]
                self.set_playback_speed(new_speed)
        except ValueError:
            # Si la velocidad actual no está en la lista, usar la más cercana
            self.set_playback_speed(self._available_speeds[0])

    def _increase_speed(self):
        """Aumentar velocidad de reproducción."""
        try:
            current_idx = self._available_speeds.index(self._playback_speed)
            if current_idx < len(self._available_speeds) - 1:
                new_speed = self._available_speeds[current_idx + 1]
                self.set_playback_speed(new_speed)
        except ValueError:
            # Si la velocidad actual no está en la lista, usar la más cercana
            self.set_playback_speed(self._available_speeds[-1])

    def set_playback_speed(self, speed: float):
        """Establecer velocidad de reproducción."""
        self._playback_speed = speed
        if self.media_player:
            self.media_player.setPlaybackRate(speed)

        # Actualizar label de velocidad
        if hasattr(self, "speed_label"):
            if speed == int(speed):
                self.speed_label.setText(f"{int(speed)}x")
            elif speed * 10 == int(speed * 10):
                self.speed_label.setText(f"{speed:.1f}x")
            else:
                self.speed_label.setText(f"{speed:.2f}x")

        # Actualizar estado de botones de velocidad
        if hasattr(self, "speed_decrease_button") and hasattr(
            self, "speed_increase_button"
        ):
            try:
                current_idx = self._available_speeds.index(speed)
                self.speed_decrease_button.setEnabled(current_idx > 0)
                self.speed_increase_button.setEnabled(
                    current_idx < len(self._available_speeds) - 1
                )
            except ValueError:
                self.speed_decrease_button.setEnabled(True)
                self.speed_increase_button.setEnabled(True)

    def _update_time_label(self):
        """Actualizar label de tiempo actual / duración."""
        if not hasattr(self, "time_label"):
            return

        current_pos = self._current_position
        duration = self._duration

        # Formatear tiempo (HH:MM:SS para mejor precisión visual)
        current_str = self._format_time_display(current_pos)
        duration_str = self._format_time_display(duration)

        self.time_label.setText(f"{current_str} / {duration_str}")

    def _format_time_display(self, seconds: float) -> str:
        """Formatear tiempo para display (HH:MM:SS)."""
        if seconds < 0:
            seconds = 0
        # Reutilizamos el mismo formato que en los marcadores del timeline
        return self._format_time(seconds)

    def _on_waveform_loaded(self, waveform_data: list):
        """Handle waveform data loaded successfully."""
        self._waveform_data = waveform_data
        self._waveform_max_amplitude = None  # Invalidate cache to recalculate
        logger.debug(
            "Waveform loaded for timeline (%d samples)", len(waveform_data)
        )
        self.update()

        # Clean up thread
        if self._waveform_loader:
            self._waveform_loader.deleteLater()
            self._waveform_loader = None

    def _on_waveform_failed(self, error_message: str):
        """Handle waveform loading failure."""
        logger.error("Error loading waveform for timeline: %s", error_message)
        self._waveform_data = None
        self._waveform_max_amplitude = None  # Invalidate cache
        self.update()

        # Clean up thread
        if self._waveform_loader:
            self._waveform_loader.deleteLater()
            self._waveform_loader = None

    def set_project_state(self, has_project: bool):
        """Update widget state based on project status."""
        if not has_project:
            # Detener reproducción si está reproduciendo
            if self._is_playing:
                self.stop()

            # Limpiar media player
            if self.media_player:
                self.media_player.stop()
                self.media_player.setSource(QUrl())

            # Detener timer
            if self.position_timer.isActive():
                self.position_timer.stop()

            # Resetear estado de reproducción
            self._is_playing = False
            self._playback_speed = 1.0

            # Deshabilitar controles
            self._enable_playback_controls(False)

            # Limpieza existente del waveform y bloques
            if self._waveform_loader and self._waveform_loader.isRunning():
                self._waveform_loader.quit()
                self._waveform_loader.wait()
                self._waveform_loader = None

            self._duration = 0.0
            self._current_position = 0.0
            self._blocks_model = None
            self._waveform_data = None
            self._current_file_path = None
            self._waveform_max_amplitude = None  # Invalidate cache
            self._active_block_id = None  # Reset active block

            # Actualizar label de tiempo
            self._update_time_label()

            self.update()

    def clear_blocks(self):
        """Clear all blocks from the timeline."""
        self._blocks_model = None
        self._selected_block_id = None
        self._active_block_id = None
        self._dragging_block_id = None
        self._update_minimum_height()
        # Force immediate repaint to clear display - use repaint() for synchronous update
        self.repaint()  # Synchronous repaint to ensure blocks are cleared immediately

    # --- Public API (Phase 3): no external access to _blocks_model / _selected_* ---

    def get_blocks_model(self) -> Optional[LyricsModel]:
        """Return the lyrics model shown on the timeline, if any."""
        return self._blocks_model

    def get_selected_block_id(self) -> Optional[int]:
        """Return the currently selected block id, if any."""
        return self._selected_block_id

    def select_block(
        self,
        block_id: Optional[int],
        *,
        emit_signal: bool = True,
        set_active: Optional[bool] = None,
    ) -> Optional[LyricBlock]:
        """Select a block by id (or clear selection if ``block_id`` is None).

        Args:
            block_id: Block to select, or None to clear.
            emit_signal: If True, emit ``block_selected``.
            set_active: If True, mark as active; if False, clear active;
                if None, leave ``_active_block_id`` unchanged unless clearing.
        """
        if block_id is None:
            self._selected_block_id = None
            if set_active is not False:
                self._active_block_id = None
            if emit_signal:
                self.block_selected.emit(None)
            self.update()
            return None

        model = self._blocks_model
        if not model:
            return None
        block = model.get_block(block_id)
        if not block:
            return None

        self._selected_block_id = block.id
        if set_active is True:
            self._active_block_id = block.id if block.is_positioned() else None
        elif set_active is False:
            self._active_block_id = None
        if emit_signal:
            self.block_selected.emit(block)
        self.update()
        return block

    def clear_drag_state(self) -> None:
        """Clear in-progress drag/resize interaction state."""
        self._dragging_block_id = None
        self._resize_edge = None

    def find_block_at_position(
        self, x: float, y: float
    ) -> Optional[tuple[LyricBlock, int, float, float]]:
        """Public wrapper: block under timeline coordinates, if any."""
        return self._find_block_at_position(x, y)

    def stop_waveform_loader(self, wait_ms: int = 1000) -> None:
        """Stop and dispose the background waveform loader thread, if any."""
        loader = self._waveform_loader
        if not loader:
            return
        try:
            loader.waveform_loaded.disconnect()
            loader.loading_failed.disconnect()
        except (TypeError, RuntimeError):
            pass
        if loader.isRunning():
            loader.quit()
            if not loader.wait(wait_ms):
                loader.terminate()
                loader.wait(500)
        loader.deleteLater()
        self._waveform_loader = None

    def select_adjacent_positioned_block(
        self, direction: int
    ) -> Optional[LyricBlock]:
        """Select previous (direction < 0) or next (direction > 0) positioned block.

        Returns the newly selected block, or None if navigation was a no-op.
        """
        if not self._blocks_model:
            return None
        blocks = self._blocks_model.get_positioned_blocks()
        if not blocks:
            return None
        sorted_blocks = sorted(blocks, key=lambda b: b.start_time)
        current_id = self._selected_block_id

        if current_id is None:
            block = sorted_blocks[0]
            return self.select_block(block.id)

        current_index = next(
            (i for i, b in enumerate(sorted_blocks) if b.id == current_id), None
        )
        if current_index is None:
            return None

        if direction < 0 and current_index > 0:
            return self.select_block(sorted_blocks[current_index - 1].id)
        if direction > 0 and current_index < len(sorted_blocks) - 1:
            return self.select_block(sorted_blocks[current_index + 1].id)
        return None

    def shift_selected_block_time(self, delta: float) -> Optional[LyricBlock]:
        """Shift selected positioned block by ``delta`` seconds. Returns the block."""
        if not self._blocks_model or self._selected_block_id is None:
            return None
        block = self._blocks_model.get_block(self._selected_block_id)
        if not block or not block.is_positioned():
            return None
        new_start = max(0.0, block.start_time + delta)
        new_end = max(new_start + 0.1, block.end_time + delta)
        self._blocks_model.update_block(
            self._selected_block_id, start_time=new_start, end_time=new_end
        )
        self.update()
        return self._blocks_model.get_block(self._selected_block_id)

    def update_blocks(self, blocks_model: LyricsModel):
        """
        Update timeline with parsed blocks from LyricsEditor.

        This method is called automatically when lyrics are parsed.

        Args:
            blocks_model: LyricsModel containing all parsed blocks
        """
        # Completely replace the blocks model (no mixing of old and new)
        # Clear the old model first to ensure no leftover blocks
        # Use repaint() to ensure old blocks are cleared synchronously before setting new model
        self._blocks_model = None
        self._selected_block_id = None
        self._active_block_id = None
        self._dragging_block_id = None
        self.repaint()  # Synchronous repaint to ensure old blocks are cleared

        # Now set the new model
        self._blocks_model = blocks_model
        self._update_minimum_height()
        self.update()  # Trigger repaint with new blocks

    def _is_word_block(self, block) -> bool:
        """Check if a block is a word block (single word, short duration)."""
        return (
            self._is_word_sync_mode
            and len(block.text.split()) == 1
            and "\n" not in block.text
            and block.is_positioned()
            and (block.end_time - block.start_time)
            < 2.0  # Word blocks are typically < 2 seconds
        )

    def _find_block_at_position(
        self, x: float, y: float
    ) -> Optional[tuple[LyricBlock, int, float, float]]:
        """
        Find the block at the given mouse position.

        Returns tuple of (block, row_index, block_start_x, block_width)
        or None if no block found.
        """
        if not self._blocks_model or self._duration <= 0:
            return None

        blocks = self._blocks_model.get_blocks()
        if not blocks:
            return None

        timeline_x, timeline_width = self._get_timeline_area()
        timeline_y = self._top_margin
        timeline_height = self._timeline_height
        blocks_start_y = timeline_y + timeline_height + self._block_spacing

        if x < timeline_x or x > timeline_x + timeline_width:
            return None

        view_start, visible_duration, pixels_per_second = self._get_view_params(
            timeline_width
        )
        block_rows = self._calculate_block_rows(blocks)

        for row_index, row_blocks in block_rows.items():
            row_y = blocks_start_y + row_index * (
                self._block_row_height + self._block_spacing
            )

            # Check if Y is within this row
            if row_y <= y <= row_y + self._block_row_height:
                for block in row_blocks:
                    # Skip word blocks if they're not selectable
                    if self._is_word_block(block) and not self._word_blocks_selectable:
                        continue

                    if block.is_positioned():
                        block_start_x = self._time_to_x(
                            block.start_time, timeline_x, timeline_width
                        )
                        block_end_x = self._time_to_x(
                            block.end_time, timeline_x, timeline_width
                        )
                        block_width = max(20, block_end_x - block_start_x)
                    else:
                        block_start_x = timeline_x
                        block_width = max(20, int(2.0 * pixels_per_second))

                    # Check if X is within this block
                    if block_start_x <= x <= block_start_x + block_width:
                        return (block, row_index, block_start_x, block_width)

        return None

    def _snap_to_marker(self, time: float) -> float:
        """Snap time to nearest marker if snap is enabled."""
        if not self._snap_to_markers:
            return time

        snapped = round(time / self._snap_interval) * self._snap_interval
        return max(0.0, min(snapped, self._duration))

    def _handle_drawing_widget_mouse_press(self, event):
        """Handle mouse press events from the drawing widget."""
        # Este método solo se llama desde TimelineDrawingWidget, así que es seguro procesar
        # Llamar directamente a la lógica sin verificar controles (ya sabemos que viene del drawing widget)
        if event.button() == Qt.MouseButton.LeftButton and self._duration > 0:
            x = event.position().x()
            y = event.position().y()
            timeline_x, timeline_width = self._get_timeline_area()
            timeline_y = self._top_margin
            timeline_height = self._timeline_height

            # Check if click is on a block (for drag or resize)
            block_info = self._find_block_at_position(x, y)
            if block_info:
                block, _row_index, block_start_x, block_width = block_info

                # Decide if this is a resize (near edges) or a drag (inside body)
                edge_margin = 6  # pixels
                right_edge_x = block_start_x + block_width

                self._dragging_block_id = block.id
                self._drag_start_x = x
                self._drag_start_time = block.start_time
                self._selected_block_id = block.id
                # Emit signal with selected block
                self.block_selected.emit(block)

                if abs(x - block_start_x) <= edge_margin:
                    # Resize from left edge
                    self._resize_edge = "left"
                    if hasattr(self, "timeline_drawing_widget"):
                        self.timeline_drawing_widget.setCursor(
                            Qt.CursorShape.SizeHorCursor
                        )
                    self.setCursor(Qt.CursorShape.SizeHorCursor)
                elif abs(x - right_edge_x) <= edge_margin:
                    # Resize from right edge
                    self._resize_edge = "right"
                    if hasattr(self, "timeline_drawing_widget"):
                        self.timeline_drawing_widget.setCursor(
                            Qt.CursorShape.SizeHorCursor
                        )
                    self.setCursor(Qt.CursorShape.SizeHorCursor)
                else:
                    # Drag whole block
                    self._resize_edge = None
                    if hasattr(self, "timeline_drawing_widget"):
                        self.timeline_drawing_widget.setCursor(
                            Qt.CursorShape.ClosedHandCursor
                        )
                    self.setCursor(Qt.CursorShape.ClosedHandCursor)

                self._update_timeline_display()
                return

            # Check if click is within timeline area
            is_in_timeline_area = (
                timeline_x <= x <= timeline_x + timeline_width
                and timeline_y <= y <= timeline_y + timeline_height
            )

            # If click is in timeline area, do seek and pause playback
            if is_in_timeline_area and timeline_width > 0:
                position = self._x_to_time(x, timeline_x, timeline_width)
                position = self._snap_to_marker(position)

                # Check if clicking on position indicator (within 5 pixels)
                position_x = self._time_to_x(
                    self._current_position, timeline_x, timeline_width
                )
                if abs(x - position_x) <= 5:
                    # Clicking on position indicator - start dragging
                    self._dragging_position = True
                    if hasattr(self, "timeline_drawing_widget"):
                        self.timeline_drawing_widget.setCursor(
                            Qt.CursorShape.SizeHorCursor
                        )
                    self.setCursor(Qt.CursorShape.SizeHorCursor)
                else:
                    # Clicking elsewhere - seek and pause playback if playing
                    # Pausar reproducción si está reproduciendo (según FASE 5, Tarea 3)
                    if self._is_playing:
                        self.pause()
                    self.set_position(position)
                    self.seek_requested.emit(position)
                    self.timeline_clicked.emit(position)  # Signal to pause playback

    def _handle_drawing_widget_mouse_move(self, event):
        """Handle mouse move events from the drawing widget."""
        # Este método solo se llama desde TimelineDrawingWidget, así que es seguro procesar
        x = event.position().x()
        timeline_x, timeline_width = self._get_timeline_area()

        # Handle position indicator dragging
        if self._dragging_position and self._duration > 0:
            position = self._x_to_time(x, timeline_x, timeline_width)
            position = self._snap_to_marker(position)
            self.set_position(position)
            self.seek_requested.emit(position)
            self._update_timeline_display()
            return

        # Handle block dragging
        if self._dragging_block_id is None or self._duration <= 0:
            return

        if not self._blocks_model:
            return

        block = self._blocks_model.get_block(self._dragging_block_id)
        if not block:
            return

        x = event.position().x()
        timeline_x, timeline_width = self._get_timeline_area()

        # Minimum duration for a block to avoid zero-length
        min_duration = 0.1

        if self._resize_edge:
            # RESIZE MODE (adjust left or right edge)
            # Map cursor position to time
            cursor_time = self._x_to_time(x, timeline_x, timeline_width)
            cursor_time = self._snap_to_marker(cursor_time)

            if self._resize_edge == "left":
                # Adjust start_time, keep end_time
                new_start_time = min(cursor_time, block.end_time - min_duration)
                new_start_time = max(0.0, new_start_time)
                new_end_time = block.end_time
            else:
                # Adjust end_time, keep start_time
                new_end_time = max(cursor_time, block.start_time + min_duration)
                new_end_time = min(self._duration, new_end_time)
                new_start_time = block.start_time
        else:
            # DRAG MODE (move whole block keeping its duration)
            # Get current time at cursor position
            cursor_time = self._x_to_time(x, timeline_x, timeline_width)
            # Get time at drag start position
            start_time_at_drag = self._x_to_time(
                self._drag_start_x, timeline_x, timeline_width
            )
            # Calculate delta in time
            delta_time = cursor_time - start_time_at_drag

            # Calculate new start time
            new_start_time = self._drag_start_time + delta_time
            new_start_time = max(0.0, min(new_start_time, self._duration))

            # Apply snap if enabled
            new_start_time = self._snap_to_marker(new_start_time)

            # Calculate new end time (maintain duration)
            block_duration = block.end_time - block.start_time
            new_end_time = new_start_time + block_duration
            new_end_time = max(new_start_time, min(new_end_time, self._duration))

        # Update block timing
        self._blocks_model.update_block(
            self._dragging_block_id,
            start_time=new_start_time,
            end_time=new_end_time,
        )

        # Emit signal
        self.block_timing_changed.emit(
            self._dragging_block_id, new_start_time, new_end_time
        )

        # Save blocks to project when timing changes
        self._save_blocks_to_project()

        # Update display
        self._update_timeline_display()

    def _handle_drawing_widget_mouse_release(self, event):
        """Handle mouse release events from the drawing widget."""
        # Este método solo se llama desde TimelineDrawingWidget, así que es seguro procesar
        if self._dragging_position:
            self._dragging_position = False
            if hasattr(self, "timeline_drawing_widget"):
                self.timeline_drawing_widget.setCursor(Qt.CursorShape.ArrowCursor)
            self.setCursor(Qt.CursorShape.ArrowCursor)
            self._update_timeline_display()
            return

        if self._dragging_block_id is not None:
            self._dragging_block_id = None
            self._resize_edge = None
            if hasattr(self, "timeline_drawing_widget"):
                self.timeline_drawing_widget.setCursor(Qt.CursorShape.ArrowCursor)
            self.setCursor(Qt.CursorShape.ArrowCursor)
            self._update_timeline_display()

    def _handle_drawing_widget_wheel(self, event):
        """Handle wheel events from the drawing widget."""
        # Este método solo se llama desde TimelineDrawingWidget, así que es seguro procesar
        if self._duration <= 0:
            return

        # Ctrl + wheel => zoom in/out
        if event.modifiers() & Qt.KeyboardModifier.ControlModifier:
            delta = event.angleDelta().y()
            if delta == 0:
                return

            factor = 1.1 if delta > 0 else 1.0 / 1.1
            new_zoom = max(
                self._min_zoom, min(self._zoom_factor * factor, self._max_zoom)
            )

            # Keep the point under cursor as "anchor" during zoom
            timeline_x, timeline_width = self._get_timeline_area()
            cursor_x = event.position().x()

            if timeline_x <= cursor_x <= timeline_x + timeline_width:
                anchor_time = self._x_to_time(cursor_x, timeline_x, timeline_width)
            else:
                # If cursor is outside timeline, use center as anchor
                anchor_time = (
                    self._view_start + (self._duration / self._zoom_factor) / 2.0
                )

            self._zoom_factor = new_zoom
            new_visible = self._duration / self._zoom_factor

            # Recalculate view_start so anchor_time stays at same relative position
            if timeline_x <= cursor_x <= timeline_x + timeline_width:
                relative_pos = (cursor_x - timeline_x) / timeline_width
                self._view_start = anchor_time - relative_pos * new_visible
            else:
                self._view_start = anchor_time - new_visible / 2.0

            # Clamp view_start to valid bounds
            max_view_start = max(0.0, self._duration - new_visible)
            self._view_start = max(0.0, min(self._view_start, max_view_start))

            self._update_scrollbar()
            self._update_timeline_display()
            return

        # Wheel without Ctrl => horizontal scroll
        delta_y = event.angleDelta().y()
        if delta_y != 0 and self._zoom_factor > 1.0:
            timeline_x, timeline_width = self._get_timeline_area()
            _, visible_duration, _ = self._get_view_params(timeline_width)
            scroll_seconds = visible_duration * 0.1  # 10% of visible window per "tick"

            if delta_y > 0:
                # Scroll left (earlier in time)
                self._view_start = max(0.0, self._view_start - scroll_seconds)
            else:
                # Scroll right (later in time)
                max_view_start = max(0.0, self._duration - visible_duration)
                self._view_start = min(
                    self._view_start + scroll_seconds, max_view_start
                )

            self._update_scrollbar()
            self._update_timeline_display()

    def mousePressEvent(self, event):
        """Handle mouse click on timeline or blocks for seeking or dragging."""
        # Ignorar eventos que vengan del widget principal (solo procesar los del drawing widget)
        # Los eventos del drawing widget se manejan a través de _handle_drawing_widget_mouse_press
        # Si el evento viene directamente al TimelineWidget, probablemente es de la barra de controles
        # Verificar si el click está en el área de controles
        if hasattr(self, "controls_widget") and self.controls_widget:
            controls_rect = self.controls_widget.geometry()
            click_pos = event.position().toPoint()
            if controls_rect.contains(click_pos):
                # El click está en la barra de controles, ignorar
                event.ignore()
                return

        # Si llegamos aquí, el evento no está en la barra de controles
        # Pero solo procesar si viene del drawing widget (a través de _handle_drawing_widget_mouse_press)
        # Por seguridad, verificar que el click esté en el área del timeline
        if event.button() == Qt.MouseButton.LeftButton and self._duration > 0:
            x = event.position().x()
            y = event.position().y()

            # Verificar que el click esté en el área del drawing widget, no en controles
            if (
                hasattr(self, "timeline_drawing_widget")
                and self.timeline_drawing_widget
            ):
                drawing_rect = self.timeline_drawing_widget.geometry()
                click_pos = event.position().toPoint()
                if not drawing_rect.contains(click_pos):
                    # El click no está en el área de dibujo, ignorar
                    event.ignore()
                    return

                # Convertir coordenadas al drawing widget
                local_pos = self.timeline_drawing_widget.mapFromParent(click_pos)
                x = local_pos.x()
                y = local_pos.y()

            timeline_x, timeline_width = self._get_timeline_area()
            timeline_y = self._top_margin
            timeline_height = self._timeline_height

            # Check if click is on a block (for drag or resize)
            block_info = self._find_block_at_position(x, y)
            if block_info:
                block, _row_index, block_start_x, block_width = block_info

                # Decide if this is a resize (near edges) or a drag (inside body)
                edge_margin = 6  # pixels
                right_edge_x = block_start_x + block_width

                self._dragging_block_id = block.id
                self._drag_start_x = x
                self._drag_start_time = block.start_time
                self._selected_block_id = block.id
                # Emit signal with selected block
                self.block_selected.emit(block)

                if abs(x - block_start_x) <= edge_margin:
                    # Resize from left edge
                    self._resize_edge = "left"
                    if hasattr(self, "timeline_drawing_widget"):
                        self.timeline_drawing_widget.setCursor(
                            Qt.CursorShape.SizeHorCursor
                        )
                    self.setCursor(Qt.CursorShape.SizeHorCursor)
                elif abs(x - right_edge_x) <= edge_margin:
                    # Resize from right edge
                    self._resize_edge = "right"
                    if hasattr(self, "timeline_drawing_widget"):
                        self.timeline_drawing_widget.setCursor(
                            Qt.CursorShape.SizeHorCursor
                        )
                    self.setCursor(Qt.CursorShape.SizeHorCursor)
                else:
                    # Drag whole block
                    self._resize_edge = None
                    if hasattr(self, "timeline_drawing_widget"):
                        self.timeline_drawing_widget.setCursor(
                            Qt.CursorShape.ClosedHandCursor
                        )
                    self.setCursor(Qt.CursorShape.ClosedHandCursor)

                self._update_timeline_display()
                return

            # Check if click is within timeline area
            is_in_timeline_area = (
                timeline_x <= x <= timeline_x + timeline_width
                and timeline_y <= y <= timeline_y + timeline_height
            )

            # If click is in timeline area, do seek and pause playback
            if is_in_timeline_area and timeline_width > 0:
                position = self._x_to_time(x, timeline_x, timeline_width)
                position = self._snap_to_marker(position)

                # Check if clicking on position indicator (within 5 pixels)
                position_x = self._time_to_x(
                    self._current_position, timeline_x, timeline_width
                )
                if abs(x - position_x) <= 5:
                    # Clicking on position indicator - start dragging
                    self._dragging_position = True
                    if hasattr(self, "timeline_drawing_widget"):
                        self.timeline_drawing_widget.setCursor(
                            Qt.CursorShape.SizeHorCursor
                        )
                    self.setCursor(Qt.CursorShape.SizeHorCursor)
                else:
                    # Clicking elsewhere - seek and pause playback if playing
                    # Pausar reproducción si está reproduciendo (según FASE 5, Tarea 3)
                    if self._is_playing:
                        self.pause()
                    self.set_position(position)
                    self.seek_requested.emit(position)
                    self.timeline_clicked.emit(position)  # Signal to pause playback

    def mouseMoveEvent(self, event):
        """Handle mouse movement for dragging blocks or position indicator, and show tooltip."""
        # Ignorar eventos que vengan del área de controles
        if hasattr(self, "controls_widget") and self.controls_widget:
            controls_rect = self.controls_widget.geometry()
            click_pos = event.position().toPoint()
            if controls_rect.contains(click_pos):
                # El mouse está sobre la barra de controles, ignorar
                event.ignore()
                return

        # Verificar que el mouse esté en el área del drawing widget
        if hasattr(self, "timeline_drawing_widget") and self.timeline_drawing_widget:
            drawing_rect = self.timeline_drawing_widget.geometry()
            click_pos = event.position().toPoint()
            if not drawing_rect.contains(click_pos):
                # El mouse no está en el área de dibujo, ignorar
                event.ignore()
                return

            # Convertir coordenadas al drawing widget
            local_pos = self.timeline_drawing_widget.mapFromParent(click_pos)
            x = local_pos.x()
        else:
            x = event.position().x()

        timeline_x, timeline_width = self._get_timeline_area()

        # Handle position indicator dragging
        if self._dragging_position and self._duration > 0:
            position = self._x_to_time(x, timeline_x, timeline_width)
            position = self._snap_to_marker(position)
            self.set_position(position)
            self.seek_requested.emit(position)
            self._update_timeline_display()
            return

        # Handle block dragging
        if self._dragging_block_id is None or self._duration <= 0:
            return

        if not self._blocks_model:
            return

        block = self._blocks_model.get_block(self._dragging_block_id)
        if not block:
            return

        x = event.position().x()
        timeline_x, timeline_width = self._get_timeline_area()

        # Minimum duration for a block to avoid zero-length
        min_duration = 0.1

        if self._resize_edge:
            # RESIZE MODE (adjust left or right edge)
            # Map cursor position to time
            cursor_time = self._x_to_time(x, timeline_x, timeline_width)
            cursor_time = self._snap_to_marker(cursor_time)

            if self._resize_edge == "left":
                # Adjust start_time, keep end_time
                new_start_time = min(cursor_time, block.end_time - min_duration)
                new_start_time = max(0.0, new_start_time)
                new_end_time = block.end_time
            else:
                # Adjust end_time, keep start_time
                new_end_time = max(cursor_time, block.start_time + min_duration)
                new_end_time = min(self._duration, new_end_time)
                new_start_time = block.start_time
        else:
            # DRAG MODE (move whole block keeping its duration)
            # Get current time at cursor position
            cursor_time = self._x_to_time(x, timeline_x, timeline_width)
            # Get time at drag start position
            start_time_at_drag = self._x_to_time(
                self._drag_start_x, timeline_x, timeline_width
            )
            # Calculate delta in time
            delta_time = cursor_time - start_time_at_drag

            # Calculate new start time
            new_start_time = self._drag_start_time + delta_time
            new_start_time = max(0.0, min(new_start_time, self._duration))

            # Apply snap if enabled
            new_start_time = self._snap_to_marker(new_start_time)

            # Calculate new end time (maintain duration)
            block_duration = block.end_time - block.start_time
            new_end_time = new_start_time + block_duration
            new_end_time = max(new_start_time, min(new_end_time, self._duration))

        # Update block timing
        self._blocks_model.update_block(
            self._dragging_block_id,
            start_time=new_start_time,
            end_time=new_end_time,
        )

        # Emit signal
        self.block_timing_changed.emit(
            self._dragging_block_id, new_start_time, new_end_time
        )

        # Save blocks to project when timing changes
        self._save_blocks_to_project()

        # Update display
        self._update_timeline_display()

    def mouseReleaseEvent(self, event):
        """Handle mouse release to end dragging."""
        # Ignorar eventos que vengan del área de controles
        if hasattr(self, "controls_widget") and self.controls_widget:
            controls_rect = self.controls_widget.geometry()
            click_pos = event.position().toPoint()
            if controls_rect.contains(click_pos):
                # El release está en la barra de controles, ignorar
                event.ignore()
                return

        if self._dragging_position:
            self._dragging_position = False
            if hasattr(self, "timeline_drawing_widget"):
                self.timeline_drawing_widget.setCursor(Qt.CursorShape.ArrowCursor)
            self.setCursor(Qt.CursorShape.ArrowCursor)
            self._update_timeline_display()
            return

        if self._dragging_block_id is not None:
            self._dragging_block_id = None
            self._resize_edge = None
            if hasattr(self, "timeline_drawing_widget"):
                self.timeline_drawing_widget.setCursor(Qt.CursorShape.ArrowCursor)
            self.setCursor(Qt.CursorShape.ArrowCursor)
            self._update_timeline_display()

    def wheelEvent(self, event):
        """Handle mouse wheel for zoom and scroll."""
        # Ignorar eventos que vengan del área de controles
        if hasattr(self, "controls_widget") and self.controls_widget:
            controls_rect = self.controls_widget.geometry()
            # Obtener posición global del mouse y convertir a coordenadas locales
            global_pos = event.globalPosition().toPoint()
            local_pos = self.mapFromGlobal(global_pos)
            if controls_rect.contains(local_pos):
                # El wheel está sobre la barra de controles, ignorar
                event.ignore()
                return

        if self._duration <= 0:
            return

        # Ctrl + wheel => zoom in/out
        if event.modifiers() & Qt.KeyboardModifier.ControlModifier:
            delta = event.angleDelta().y()
            if delta == 0:
                return

            factor = 1.1 if delta > 0 else 1.0 / 1.1
            new_zoom = max(
                self._min_zoom, min(self._zoom_factor * factor, self._max_zoom)
            )

            # Keep the point under cursor as "anchor" during zoom
            timeline_x, timeline_width = self._get_timeline_area()
            cursor_x = event.position().x()

            if timeline_x <= cursor_x <= timeline_x + timeline_width:
                anchor_time = self._x_to_time(cursor_x, timeline_x, timeline_width)
            else:
                # If cursor is outside timeline, use center as anchor
                anchor_time = (
                    self._view_start + (self._duration / self._zoom_factor) / 2.0
                )

            self._zoom_factor = new_zoom
            new_visible = self._duration / self._zoom_factor

            # Recalculate view_start so anchor_time stays at same relative position
            if timeline_x <= cursor_x <= timeline_x + timeline_width:
                relative_pos = (cursor_x - timeline_x) / timeline_width
                self._view_start = anchor_time - relative_pos * new_visible
            else:
                self._view_start = anchor_time - new_visible / 2.0

            # Clamp view_start to valid bounds
            max_view_start = max(0.0, self._duration - new_visible)
            self._view_start = max(0.0, min(self._view_start, max_view_start))

            self._update_scrollbar()
            self.update()
            return

        # Wheel without Ctrl => horizontal scroll
        delta_y = event.angleDelta().y()
        if delta_y != 0 and self._zoom_factor > 1.0:
            timeline_x, timeline_width = self._get_timeline_area()
            _, visible_duration, _ = self._get_view_params(timeline_width)
            scroll_seconds = visible_duration * 0.1  # 10% of visible window per "tick"

            if delta_y > 0:
                # Scroll left (earlier in time)
                self._view_start = max(0.0, self._view_start - scroll_seconds)
            else:
                # Scroll right (later in time)
                max_view_start = max(0.0, self._duration - visible_duration)
                self._view_start = min(
                    self._view_start + scroll_seconds, max_view_start
                )

            self._update_scrollbar()
            self.update()

    def _save_blocks_to_project(self):
        """Save current blocks (with timings) to project data."""
        if not self.project_manager or not self.project_manager.is_project_open:
            return

        if not self._blocks_model:
            return

        # Convert blocks to dictionary list for serialization
        blocks_data = self._blocks_model.to_dict_list()

        # Update project data with blocks
        self.project_manager.update_project_data({"blocks": blocks_data})
