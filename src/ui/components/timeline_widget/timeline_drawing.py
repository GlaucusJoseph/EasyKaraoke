"""Timeline drawing surface and paint helpers.

``TimelineDrawingWidget`` forwards paint/mouse to ``TimelineWidget``.
``TimelinePaintMixin`` owns waveform / markers / blocks rendering.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from PyQt6.QtCore import QPointF, Qt
from PyQt6.QtGui import QBrush, QColor, QFont, QPainter, QPen, QPolygonF
from PyQt6.QtWidgets import QWidget

from src.ui.components.timeline_widget.timeline_rail import (
    RAIL_HEIGHT,
    layout_rail_chips,
)

if TYPE_CHECKING:
    from src.models import LyricBlock


def calculate_block_rows(
    blocks: list[LyricBlock],
) -> dict[int, list[LyricBlock]]:
    """Assign blocks to rows so positioned blocks do not overlap in time.

    Returns a dict mapping row index → blocks in that row.
    """
    if not blocks:
        return {}

    rows: dict[int, list[LyricBlock]] = {}

    for block in blocks:
        assigned = False
        row_index = 0

        while not assigned:
            if row_index not in rows:
                rows[row_index] = []

            overlaps = False
            for existing_block in rows[row_index]:
                if block.is_positioned() and existing_block.is_positioned():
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


def overlapping_block_ids(blocks: list[LyricBlock]) -> set[int]:
    """Return ids of positioned blocks whose spans overlap."""
    positioned = [block for block in blocks if block.is_positioned()]
    overlapping: set[int] = set()
    for index, block in enumerate(positioned):
        for other in positioned[index + 1 :]:
            if (
                block.start_time < other.end_time
                and other.start_time < block.end_time
            ):
                overlapping.update((block.id, other.id))
    return overlapping


class TimelineDrawingWidget(QWidget):
    """Internal widget that paints the timeline (waveform, blocks, etc.)."""

    def __init__(self, timeline_widget, parent=None):
        """Initialize the timeline drawing widget.

        Args:
            timeline_widget: Parent ``TimelineWidget`` that owns paint/interaction logic
            parent: Parent widget
        """
        super().__init__(parent)
        self.timeline_widget = timeline_widget
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setStyleSheet("background-color: #2b2b2b;")
        self.setMouseTracking(True)

    def paintEvent(self, event):
        """Paint the timeline drawing area."""
        self.timeline_widget._paint_timeline_area(self, event)

    def mousePressEvent(self, event):
        """Forward mouse press events to timeline widget."""
        self.setFocus()
        self.timeline_widget._handle_drawing_widget_mouse_press(event)

    def mouseMoveEvent(self, event):
        """Forward mouse move events to timeline widget."""
        rail_chip = self.timeline_widget.find_rail_chip_at(
            event.position().x(), event.position().y()
        )
        block_info = self.timeline_widget.find_block_at_position(
            event.position().x(), event.position().y()
        )
        model = self.timeline_widget.get_blocks_model()
        overlap_ids = (
            overlapping_block_ids(model.get_blocks()) if model is not None else set()
        )
        if rail_chip is not None:
            self.setToolTip(self.tr("Sin colocar: ") + rail_chip.label)
        elif block_info and getattr(block_info[0], "anchor", False):
            if block_info[0].id in overlap_ids:
                self.setToolTip(
                    self.tr("Ancla A+\nSolapa con la frase anterior/siguiente")
                )
            else:
                self.setToolTip(self.tr("Ancla A+"))
        elif block_info and block_info[0].id in overlap_ids:
            self.setToolTip(self.tr("Solapa con la frase anterior/siguiente"))
        else:
            self.setToolTip("")
        self.timeline_widget._handle_drawing_widget_mouse_move(event)

    def mouseReleaseEvent(self, event):
        """Forward mouse release events to timeline widget."""
        self.timeline_widget._handle_drawing_widget_mouse_release(event)

    def mouseDoubleClickEvent(self, event):
        """Forward double-click events for direct chip placement."""
        self.timeline_widget._handle_drawing_widget_mouse_double_click(event)

    def contextMenuEvent(self, event):
        """Forward context-menu events to the timeline owner."""
        self.timeline_widget._handle_drawing_widget_context_menu(event)

    def keyPressEvent(self, event):
        """Forward keyboard events to timeline widget."""
        self.timeline_widget.keyPressEvent(event)

    def wheelEvent(self, event):
        """Forward wheel events to timeline widget."""
        self.timeline_widget._handle_drawing_widget_wheel(event)


class TimelinePaintMixin:
    """Paint/draw helpers mixed into ``TimelineWidget``.

    Expects the host to provide geometry helpers (``_get_timeline_area``,
    ``_get_view_params``, ``_time_to_x``, ``_format_time``, …) and state attrs.
    """

    def _paint_timeline_area(self, drawing_widget, event):
        """Paint the timeline drawing area (called from TimelineDrawingWidget)."""
        painter = QPainter(drawing_widget)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)

        width = drawing_widget.width()
        height = drawing_widget.height()

        timeline_y = self._top_margin
        timeline_height = self._timeline_height
        timeline_x, timeline_width = self._get_timeline_area()

        bg_color = self.palette().color(self.palette().ColorRole.Window)
        painter.fillRect(0, 0, width, height, bg_color)

        if self._duration <= 0:
            painter.setPen(QPen(Qt.GlobalColor.gray, 1))
            painter.drawText(
                timeline_x,
                timeline_y + timeline_height // 2,
                "Carga un archivo de audio/video para ver el timeline",
            )
            return

        if self._waveform_data and self._duration > 0:
            self._draw_waveform(painter, timeline_x, timeline_width, height)

        if self._duration > 0 and timeline_width > 0:
            elapsed_x = self._time_to_x(
                self._current_position, timeline_x, timeline_width
            )
            elapsed_x = max(timeline_x, min(elapsed_x, timeline_x + timeline_width))
            past_rect_color = QColor(0, 0, 0, 100)
            painter.fillRect(
                timeline_x, 0, elapsed_x - timeline_x, height, past_rect_color
            )

        painter.setPen(QPen(Qt.GlobalColor.white, 2))
        axis_y = height // 2
        painter.drawLine(timeline_x, axis_y, timeline_x + timeline_width, axis_y)

        self._draw_time_markers(
            painter, timeline_x, timeline_y, timeline_width, timeline_height, height
        )

        if self._duration > 0:
            self._draw_position_indicator(
                painter, timeline_x, 0, timeline_width, height
            )

        if self._blocks_model is not None:
            blocks_start_y = self._blocks_start_y(timeline_y, timeline_height)
            self._draw_unpositioned_rail(
                painter,
                timeline_x,
                self._rail_y(timeline_y, timeline_height),
                timeline_width,
            )
            self._draw_blocks(painter, timeline_x, blocks_start_y, timeline_width)
            self._draw_rail_drag_indicator(
                painter, timeline_x, timeline_width, drawing_widget.height()
            )

        self._update_scrollbar()

    def _rail_y(self, timeline_y: int, timeline_height: int) -> int:
        """Return the top of the unpositioned-block rail."""
        return timeline_y + timeline_height + self._block_spacing

    def _blocks_start_y(self, timeline_y: int, timeline_height: int) -> int:
        """Return the top of positioned block rows below the optional rail."""
        start_y = self._rail_y(timeline_y, timeline_height)
        if self._blocks_model and any(
            not block.is_positioned() for block in self._blocks_model.get_blocks()
        ):
            start_y += RAIL_HEIGHT + self._block_spacing
        return start_y

    def _draw_unpositioned_rail(
        self, painter: QPainter, x: int, y: int, width: int
    ) -> None:
        """Draw the chip rail without changing any lyric text."""
        if not self._blocks_model:
            return
        blocks = self._blocks_model.get_blocks()
        unpositioned_count = sum(not block.is_positioned() for block in blocks)
        if unpositioned_count == 0:
            return

        label_width = min(115, max(70, width // 3))
        chips, overflow = layout_rail_chips(
            blocks,
            rail_x=x + label_width,
            rail_width=max(0, width - label_width),
        )

        painter.save()
        painter.setClipRect(x, y, width, RAIL_HEIGHT)
        painter.setPen(QPen(QColor(190, 190, 190), 1))
        painter.setBrush(QBrush(QColor(45, 45, 45, 220)))
        painter.drawRoundedRect(x, y, width, RAIL_HEIGHT, 4, 4)
        painter.setPen(QPen(Qt.GlobalColor.lightGray, 1))
        painter.drawText(x + 5, y + 17, f"Sin colocar ({unpositioned_count})")

        for chip in chips:
            painter.setPen(QPen(QColor(150, 180, 220), 1))
            painter.setBrush(QBrush(QColor(65, 85, 115)))
            painter.drawRoundedRect(chip.x, y + 3, chip.width, 20, 3, 3)
            painter.setPen(QPen(Qt.GlobalColor.white, 1))
            painter.drawText(
                chip.x + 5,
                y + 17,
                painter.fontMetrics().elidedText(
                    chip.label,
                    Qt.TextElideMode.ElideRight,
                    max(1, chip.width - 10),
                ),
            )

        if overflow:
            overflow_x = (
                chips[-1].x + chips[-1].width + 5
                if chips
                else x + label_width
            )
            painter.setPen(QPen(Qt.GlobalColor.lightGray, 1))
            painter.drawText(overflow_x, y + 17, f"+{overflow}")
        painter.restore()

    def _draw_rail_drag_indicator(
        self, painter: QPainter, x: int, width: int, height: int
    ) -> None:
        """Show the prospective drop time while dragging a rail chip."""
        if not getattr(self, "_rail_dragging", False):
            return
        drop_time = getattr(self, "_rail_drop_time", None)
        if drop_time is None:
            return
        drop_x = self._time_to_x(drop_time, x, width)
        painter.save()
        painter.setPen(QPen(QColor(255, 210, 80), 2, Qt.PenStyle.DashLine))
        painter.drawLine(drop_x, 0, drop_x, height)
        painter.setPen(QPen(QColor(255, 235, 140), 1))
        painter.drawText(
            min(drop_x + 5, x + width - 110),
            self._top_margin + 15,
            f"Soltar en {self._format_time(drop_time)}",
        )
        painter.restore()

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

        view_start, visible_duration, pixels_per_second = self._get_view_params(
            width
        )
        seconds_per_marker = self._time_marker_spacing / pixels_per_second

        if seconds_per_marker <= 30:
            interval = 30
        elif seconds_per_marker <= 60:
            interval = 60
        elif seconds_per_marker <= 120:
            interval = 120
        elif seconds_per_marker <= 300:
            interval = 300
        else:
            interval = 600

        painter.setPen(QPen(Qt.GlobalColor.lightGray, 1))
        font = QFont()
        font.setPointSize(8)
        painter.setFont(font)

        axis_y = widget_height // 2

        start_time = max(0.0, view_start)
        end_time = min(self._duration, view_start + visible_duration)

        last_drawn_time = None
        time = start_time
        while time <= end_time:
            x_pos = self._time_to_x(time, x, width)

            marker_height = 10 if int(time) % 60 == 0 else 5
            painter.drawLine(
                x_pos, axis_y - marker_height // 2, x_pos, axis_y + marker_height // 2
            )

            if int(time) % 60 == 0 or interval < 60:
                time_str = self._format_time(time)
                text_rect = painter.fontMetrics().boundingRect(time_str)
                text_y = axis_y + marker_height // 2 + text_rect.height() + 5
                text_y = min(text_y, widget_height - 5)
                text_x = x_pos - text_rect.width() // 2
                if text_x < x:
                    text_x = x
                elif text_x + text_rect.width() > x + width:
                    text_x = x + width - text_rect.width()
                painter.drawText(text_x, text_y, time_str)

            last_drawn_time = time
            time += interval

        final_time = self._duration
        if view_start <= final_time <= view_start + visible_duration:
            end_x = self._time_to_x(final_time, x, width)
            if end_x > x + width:
                end_x = x + width

            if last_drawn_time is None or abs(final_time - last_drawn_time) > 1e-3:
                marker_height = 10 if int(final_time) % 60 == 0 else 5
                painter.drawLine(
                    end_x,
                    axis_y - marker_height // 2,
                    end_x,
                    axis_y + marker_height // 2,
                )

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

        view_start, visible_duration, _ = self._get_view_params(width)
        axis_y = height // 2

        num_samples = len(self._waveform_data)

        if width > 0 and self._zoom_factor > 0:
            step = max(1, int(num_samples / (width * self._zoom_factor)))
        else:
            step = 1

        waveform_color = QColor(100, 150, 200, 120)
        painter.setPen(QPen(waveform_color, 1))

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

        start_sample = int((view_start / self._duration) * num_samples)
        end_sample = int(
            ((view_start + visible_duration) / self._duration) * num_samples
        )
        start_sample = max(0, min(start_sample, num_samples))
        end_sample = max(0, min(end_sample, num_samples))

        aligned_start = (start_sample // step) * step

        for i in range(aligned_start, end_sample, step):
            time_pos = (i / num_samples) * self._duration
            x_pos = self._time_to_x(time_pos, x, width)

            if x_pos < x or x_pos > x + width:
                continue

            amplitude = abs(self._waveform_data[i]) / max_amplitude
            wave_height = int(amplitude * (height // 2 - 10))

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

        line_width = 3 if self._dragging_position else 2
        white_color = QColor(255, 255, 255, 178)
        painter.setPen(QPen(white_color, line_width))
        painter.drawLine(x_pos, 0, x_pos, self.height())

    def _draw_blocks(self, painter: QPainter, x: int, start_y: int, width: int):
        """Draw lyric blocks positioned on timeline based on their timing."""
        if not self._blocks_model or self._duration <= 0:
            return

        blocks = [
            block
            for block in self._blocks_model.get_blocks()
            if block.is_positioned()
        ]
        if not blocks:
            return

        painter.save()
        painter.setClipRect(x, 0, width, self.height())

        view_start, visible_duration, _ = self._get_view_params(width)

        block_rows = self._calculate_block_rows(blocks)
        overlap_ids = overlapping_block_ids(blocks)

        for row_index, row_blocks in block_rows.items():
            row_y = start_y + row_index * (self._block_row_height + self._block_spacing)

            for block in row_blocks:
                if not self._is_word_sync_mode:
                    is_word_block = (
                        len(block.text.split()) == 1
                        and "\n" not in block.text
                        and block.is_positioned()
                        and (block.end_time - block.start_time) < 2.0
                    )
                    if is_word_block and not self._show_word_blocks:
                        continue
                if block.is_positioned():
                    if (
                        block.end_time < view_start
                        or block.start_time > view_start + visible_duration
                    ):
                        continue

                    block_start_x = self._time_to_x(block.start_time, x, width)
                    block_end_x = self._time_to_x(block.end_time, x, width)

                    block_start_x = max(x, block_start_x)
                    block_end_x = min(x + width, block_end_x)

                    block_width = max(20, block_end_x - block_start_x)
                color_hex = self._blocks_model.get_block_color(block)
                color = QColor(color_hex)

                is_selected = block.id == self._selected_block_id
                is_dragging = block.id == self._dragging_block_id
                is_active = block.id == self._active_block_id

                if is_dragging:
                    block_color = color.lighter(130)
                    border_color = QColor(255, 255, 0)
                    border_width = 2
                elif is_active:
                    block_color = QColor(0, 255, 0, 180)
                    border_color = QColor(0, 255, 0)
                    border_width = 3
                elif is_selected:
                    block_color = color.lighter(130)
                    border_color = QColor(255, 255, 0)
                    border_width = 2
                else:
                    block_color = color.darker(120)
                    border_color = color
                    border_width = 1

                if block.id in overlap_ids:
                    border_color = QColor(255, 180, 60)
                    border_width = max(2, border_width)

                painter.setBrush(QBrush(block_color))
                border_style = (
                    Qt.PenStyle.DashLine
                    if getattr(block, "timing_source", "none") == "auto"
                    else Qt.PenStyle.SolidLine
                )
                painter.setPen(QPen(border_color, border_width, border_style))
                painter.drawRoundedRect(
                    block_start_x, row_y, block_width, self._block_row_height, 5, 5
                )

                if getattr(block, "anchor", False):
                    marker_x = block_start_x + 5
                    marker_y = row_y + self._block_row_height - 5
                    painter.setBrush(QBrush(QColor(255, 180, 0)))
                    painter.setPen(QPen(QColor(255, 235, 140), 1))
                    painter.drawPolygon(
                        QPolygonF(
                            [
                                QPointF(marker_x, marker_y - 8),
                                QPointF(marker_x + 8, marker_y - 8),
                                QPointF(marker_x + 4, marker_y),
                            ]
                        )
                    )

                painter.setPen(QPen(Qt.GlobalColor.white, 1))
                font = QFont()
                font.setPointSize(9)
                font.setBold(is_selected or is_dragging or is_active)
                painter.setFont(font)

                text = block.text
                if "\n" in text:
                    text = text.split("\n")[0] + "..."

                text_y = row_y + self._block_row_height // 2 + 5
                text_x = block_start_x + 10

                text_rect_width = block_width - 20
                metrics = painter.fontMetrics()
                elided_text = metrics.elidedText(
                    text, Qt.TextElideMode.ElideRight, text_rect_width
                )
                painter.drawText(text_x, text_y, elided_text)

                if block.is_positioned():
                    time_font = QFont()
                    time_font.setPointSize(7)
                    painter.setFont(time_font)
                    painter.setPen(QPen(QColor(255, 255, 200), 1))

                    start_time_str = self._format_time(block.start_time)
                    painter.drawText(block_start_x + 5, row_y + 12, start_time_str)

                    end_time_str = self._format_time(block.end_time)
                    end_time_width = metrics.boundingRect(end_time_str).width()
                    painter.drawText(
                        block_start_x + block_width - end_time_width - 5,
                        row_y + 12,
                        end_time_str,
                    )

                id_font = QFont()
                id_font.setPointSize(7)
                painter.setFont(id_font)
                painter.setPen(QPen(QColor(200, 255, 255), 1))
                id_text = f"#{block.id}"
                id_rect = metrics.boundingRect(id_text)
                painter.drawText(
                    block_start_x + block_width - id_rect.width() - 5,
                    row_y + id_rect.height() + 5,
                    id_text,
                )

                if is_dragging:
                    painter.setPen(QPen(Qt.GlobalColor.yellow, 2, Qt.PenStyle.DashLine))
                    painter.drawRect(
                        block_start_x, row_y, block_width, self._block_row_height
                    )

                if is_active:
                    painter.setPen(QPen(QColor(0, 255, 0), 3, Qt.PenStyle.SolidLine))
                    painter.drawRect(
                        block_start_x, row_y, block_width, self._block_row_height
                    )

        painter.restore()

    def _calculate_block_rows(
        self, blocks: list[LyricBlock]
    ) -> dict[int, list[LyricBlock]]:
        """Calculate which row each block should be in to avoid overlaps."""
        return calculate_block_rows(blocks)
