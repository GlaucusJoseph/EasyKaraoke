"""Timeline widget component for the EasyKaraoke application."""

from pathlib import Path
from typing import Optional

from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtGui import QBrush, QColor, QFont, QPainter, QPen
from PyQt6.QtWidgets import QVBoxLayout, QWidget

from src.models import LyricBlock, LyricsModel

# Try to import librosa for waveform loading
try:
    import librosa
    import numpy as np

    LIBROSA_AVAILABLE = True
except ImportError:
    LIBROSA_AVAILABLE = False
    np = None


class TimelineWidget(QWidget):
    """Widget for displaying timeline with lyric blocks."""

    # Signal emitted when user clicks on timeline to seek
    seek_requested = pyqtSignal(float)  # Emits position in seconds
    # Signal emitted when a block's timing is updated
    block_timing_changed = pyqtSignal(
        int, float, float
    )  # Emits block_id, start_time, end_time

    def __init__(self, parent=None):
        """Initialize the timeline widget."""
        super().__init__(parent)
        self._blocks_model: Optional[LyricsModel] = None
        self._duration: float = 0.0  # Duration in seconds
        self._current_position: float = 0.0  # Current playback position in seconds
        self._waveform_data: Optional[list[float]] = (
            None  # Waveform data for visualization
        )
        self._current_file_path: Optional[str] = None  # Current audio/video file path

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

        # Drag & drop / resize state
        self._dragging_block_id: Optional[int] = None  # Block being dragged/resized
        self._drag_start_x: float = 0.0  # X position where drag/resize started
        self._drag_start_time: float = 0.0  # Time position where drag started
        self._resize_edge: Optional[str] = None  # "left", "right" or None
        self._snap_to_markers = True  # Enable snap to time markers
        self._snap_interval = 0.5  # Snap interval in seconds (0.5s or 1s)

        self._setup_ui()

    def _setup_ui(self):
        """Set up the UI."""
        layout = QVBoxLayout()
        layout.setContentsMargins(0, 0, 0, 0)
        self.setLayout(layout)

        # Set minimum height for timeline (will adjust based on blocks)
        self._update_minimum_height()

        # Set background color
        self.setStyleSheet("background-color: #2b2b2b;")

    def _get_timeline_area(self) -> tuple[int, int]:
        """
        Calculate timeline drawing area (x position and width).

        Returns:
            Tuple of (timeline_x, timeline_width) using 90% of widget width
            with equal margins on both sides.
        """
        width = self.width()
        timeline_width = int(width * 0.9)  # 90% of total width
        margin = (width - timeline_width) // 2  # Equal margins on both sides
        timeline_x = margin
        return timeline_x, timeline_width

    def paintEvent(self, event):
        """Paint the timeline widget."""
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)

        width = self.width()
        height = self.height()

        # Calculate timeline drawing area - use 90% of width with equal margins
        timeline_y = self._top_margin
        timeline_height = self._timeline_height
        timeline_x, timeline_width = self._get_timeline_area()

        # Draw background
        painter.fillRect(
            0, 0, width, height, self.palette().color(self.palette().ColorRole.Window)
        )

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
            pixels_per_second = timeline_width / self._duration
            elapsed_x = timeline_x + int(self._current_position * pixels_per_second)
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
        if self._blocks_model:
            blocks_start_y = timeline_y + timeline_height + self._block_spacing
            self._draw_blocks(painter, timeline_x, blocks_start_y, timeline_width)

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

        # Calculate how many markers we can fit
        pixels_per_second = width / self._duration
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

        time = 0.0
        while time <= self._duration:
            x_pos = x + int(time * pixels_per_second)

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

            time += interval

        # Ensure final time marker and label at the end of the timeline
        end_time = self._duration
        end_x = x + int(end_time * pixels_per_second)
        if end_x > x + width:
            end_x = x + width

        # Only draw if the last loop marker was not already at the exact end time
        last_time = max(0.0, time - interval)
        if abs(end_time - last_time) > 1e-3:
            marker_height = 10 if int(end_time) % 60 == 0 else 5
            painter.drawLine(
                end_x,
                axis_y - marker_height // 2,
                end_x,
                axis_y + marker_height // 2,
            )

            # Draw label for final time (always useful)
            time_str = self._format_time(end_time)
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

        pixels_per_second = width / self._duration
        axis_y = height // 2

        # Calculate how many samples to show (downsample if needed)
        num_samples = len(self._waveform_data)
        max_samples = int(width)  # One sample per pixel max
        step = max(1, num_samples // max_samples)

        # Draw waveform as vertical bars (waveform visualization)
        waveform_color = QColor(100, 150, 200, 120)  # Semi-transparent blue
        painter.setPen(QPen(waveform_color, 1))

        # Calculate max amplitude for normalization
        max_amplitude = (
            max(abs(sample) for sample in self._waveform_data)
            if self._waveform_data
            else 1.0
        )
        if max_amplitude == 0:
            max_amplitude = 1.0

        # Draw waveform bars
        for i in range(0, num_samples, step):
            time_pos = (i / num_samples) * self._duration
            x_pos = x + int(time_pos * pixels_per_second)
            if x_pos > x + width:
                break

            # Normalize amplitude to fit in timeline area
            amplitude = abs(self._waveform_data[i]) / max_amplitude
            # Scale to fit in available space (leave some margin)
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

        pixels_per_second = width / self._duration
        x_pos = x + int(self._current_position * pixels_per_second)

        # Draw vertical line for current position - white with 70% opacity
        white_color = QColor(255, 255, 255, 178)  # 70% opacity (255 * 0.7 ≈ 178)
        painter.setPen(QPen(white_color, 2))
        # Draw line across entire widget height
        painter.drawLine(x_pos, 0, x_pos, self.height())

    def _draw_blocks(self, painter: QPainter, x: int, start_y: int, width: int):
        """Draw lyric blocks positioned on timeline based on their timing."""
        if not self._blocks_model or self._duration <= 0:
            return

        blocks = self._blocks_model.get_blocks()
        if not blocks:
            return

        # Calculate pixels per second for positioning
        pixels_per_second = width / self._duration

        # Define colors for blocks (cycling through a palette)
        block_colors = [
            QColor(70, 130, 180),  # Steel blue
            QColor(60, 179, 113),  # Medium sea green
            QColor(255, 140, 0),  # Dark orange
            QColor(186, 85, 211),  # Medium orchid
            QColor(255, 99, 71),  # Tomato
            QColor(64, 224, 208),  # Turquoise
            QColor(255, 215, 0),  # Gold
            QColor(199, 21, 133),  # Medium violet red
        ]

        # Group blocks by row (Y position) - blocks that overlap go to different rows
        block_rows = self._calculate_block_rows(blocks)

        for row_index, row_blocks in block_rows.items():
            row_y = start_y + row_index * (self._block_row_height + self._block_spacing)

            for block in row_blocks:
                # Calculate block position and width based on timing
                if block.is_positioned():
                    # Block has timing - position it on timeline
                    block_start_x = x + int(block.start_time * pixels_per_second)
                    block_duration = block.end_time - block.start_time
                    block_width = max(
                        20, int(block_duration * pixels_per_second)
                    )  # Min 20px width
                else:
                    # Block has no timing - show at start with default width
                    block_start_x = x
                    block_width = max(
                        20, int(2.0 * pixels_per_second)
                    )  # Default 2 seconds width

                # Select color for this block
                block_index = blocks.index(block) if block in blocks else 0
                color = block_colors[block_index % len(block_colors)]

                # Check if this block is selected or being dragged
                is_selected = block.id == self._selected_block_id
                is_dragging = block.id == self._dragging_block_id

                # Use brighter color for selected/dragging block
                if is_selected or is_dragging:
                    block_color = color.lighter(130)  # 30% brighter
                    border_color = QColor(255, 255, 0)  # Yellow border
                    border_width = 2
                else:
                    block_color = color.darker(120)  # 20% darker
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
                font.setBold(is_selected or is_dragging)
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
                    painter.setPen(QPen(Qt.GlobalColor.lightGray, 1))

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
                painter.setPen(QPen(Qt.GlobalColor.lightGray, 1))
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
        """Format time in seconds to MM:SS format."""
        minutes = int(seconds // 60)
        secs = int(seconds % 60)
        return f"{minutes:01d}:{secs:02d}"

    def set_duration(self, duration: float):
        """
        Set the total duration of the media.

        Args:
            duration: Duration in seconds
        """
        self._duration = max(0.0, duration)
        self.update()  # Trigger repaint

    def set_position(self, position: float):
        """
        Set the current playback position.

        Args:
            position: Position in seconds
        """
        self._current_position = max(0.0, min(position, self._duration))
        self.update()  # Trigger repaint

    def load_waveform(self, file_path: str):
        """
        Load waveform data from audio/video file.

        Args:
            file_path: Path to the audio/video file
        """
        if not file_path or not Path(file_path).exists():
            self._waveform_data = None
            self._current_file_path = None
            self.update()
            return

        self._current_file_path = file_path

        if not LIBROSA_AVAILABLE:
            self._waveform_data = None
            self.update()
            return

        try:
            # Load audio file (downsample to reduce processing time)
            y, sr = librosa.load(file_path, sr=22050, mono=True)
            # Convert to list for easier handling
            self._waveform_data = y.tolist()
            self.update()
        except Exception as e:
            print(f"Error loading waveform for timeline: {e}")
            self._waveform_data = None
            self.update()

    def set_project_state(self, has_project: bool):
        """Update widget state based on project status."""
        if not has_project:
            self._duration = 0.0
            self._current_position = 0.0
            self._blocks_model = None
            self._waveform_data = None
            self._current_file_path = None
            self.update()

    def update_blocks(self, blocks_model: LyricsModel):
        """
        Update timeline with parsed blocks from LyricsEditor.

        This method is called automatically when lyrics are parsed.

        Args:
            blocks_model: LyricsModel containing all parsed blocks
        """
        self._blocks_model = blocks_model
        self._update_minimum_height()
        self.update()  # Trigger repaint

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

        pixels_per_second = timeline_width / self._duration
        block_rows = self._calculate_block_rows(blocks)

        for row_index, row_blocks in block_rows.items():
            row_y = blocks_start_y + row_index * (
                self._block_row_height + self._block_spacing
            )

            # Check if Y is within this row
            if row_y <= y <= row_y + self._block_row_height:
                for block in row_blocks:
                    if block.is_positioned():
                        block_start_x = timeline_x + int(
                            block.start_time * pixels_per_second
                        )
                        block_duration = block.end_time - block.start_time
                        block_width = max(20, int(block_duration * pixels_per_second))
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

    def mousePressEvent(self, event):
        """Handle mouse click on timeline or blocks for seeking or dragging."""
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

                if abs(x - block_start_x) <= edge_margin:
                    # Resize from left edge
                    self._resize_edge = "left"
                    self.setCursor(Qt.CursorShape.SizeHorCursor)
                elif abs(x - right_edge_x) <= edge_margin:
                    # Resize from right edge
                    self._resize_edge = "right"
                    self.setCursor(Qt.CursorShape.SizeHorCursor)
                else:
                    # Drag whole block
                    self._resize_edge = None
                    self.setCursor(Qt.CursorShape.ClosedHandCursor)

                self.update()
                return

            # Check if click is within timeline area
            is_in_timeline_area = (
                timeline_x <= x <= timeline_x + timeline_width
                and timeline_y <= y <= timeline_y + timeline_height
            )

            # If click is in timeline area, do seek
            if is_in_timeline_area and timeline_width > 0:
                relative_x = max(0, min(x - timeline_x, timeline_width))
                position = (relative_x / timeline_width) * self._duration
                position = self._snap_to_marker(position)
                self.set_position(position)
                self.seek_requested.emit(position)

    def mouseMoveEvent(self, event):
        """Handle mouse movement for dragging blocks."""
        if self._dragging_block_id is None or self._duration <= 0:
            return

        if not self._blocks_model:
            return

        block = self._blocks_model.get_block(self._dragging_block_id)
        if not block:
            return

        x = event.position().x()
        timeline_x, timeline_width = self._get_timeline_area()
        pixels_per_second = timeline_width / self._duration

        # Minimum duration for a block to avoid zero-length
        min_duration = 0.1

        if self._resize_edge:
            # RESIZE MODE (adjust left or right edge)
            # Map cursor position to time
            relative_x = max(0, min(x - timeline_x, timeline_width))
            cursor_time = relative_x / pixels_per_second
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
            delta_x = x - self._drag_start_x
            delta_time = delta_x / pixels_per_second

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

        # Update display
        self.update()

    def mouseReleaseEvent(self, event):
        """Handle mouse release to end dragging."""
        if self._dragging_block_id is not None:
            self._dragging_block_id = None
            self._resize_edge = None
            self.setCursor(Qt.CursorShape.ArrowCursor)
            self.update()
