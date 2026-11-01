"""Timeline drawing surface and paint helpers.

``TimelineDrawingWidget`` forwards paint/mouse to ``TimelineWidget``.
``TimelinePaintMixin`` owns waveform / markers / blocks rendering.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from PyQt6.QtCore import QCoreApplication, QPointF, Qt
from PyQt6.QtGui import QBrush, QColor, QFont, QPainter, QPen, QPolygonF
from PyQt6.QtWidgets import QWidget

from src.ui.components.timeline_widget.timeline_rail import (
    RAIL_HEIGHT,
    layout_rail_chips,
)
from src.utils.theme import get_color

translate = QCoreApplication.translate

_RULER_STEPS = (0.1, 0.25, 0.5, 1, 2, 5, 10, 15, 30, 60, 120, 300, 600)
_MIN_LABEL_SPACING_PX = 70
# Narrow blocks stay narrow (no forced 20 px) so dense songs do not overlap.
MIN_BLOCK_PX = 8
DUBIOUS_THRESHOLD = 0.5


def ruler_interval(pixels_per_second: float) -> float:
    """Smallest "nice" step whose labels are at least ~70 px apart."""
    for step in _RULER_STEPS:
        if step * pixels_per_second >= _MIN_LABEL_SPACING_PX:
            return float(step)
    return float(_RULER_STEPS[-1])


def format_ruler_time(seconds: float, interval: float) -> str:
    """``m:ss``, or ``m:ss.s`` below one-second steps."""
    minutes, secs = divmod(max(0.0, seconds), 60.0)
    if interval < 0.5:
        return f"{int(minutes)}:{secs:05.2f}"
    if interval < 1:
        return f"{int(minutes)}:{secs:04.1f}"
    return f"{int(minutes)}:{int(round(secs)) % 60:02d}"


def dubious_count(model, block) -> int:
    """Dubious words in ``block``; word-detail models carry ``_word_scores``."""
    scores = getattr(model, "_word_scores", None)
    if scores is not None:
        blocks = model.get_blocks()
        index = next((i for i, b in enumerate(blocks) if b.id == block.id), None)
        score = scores[index] if index is not None and index < len(scores) else None
        return int(score is not None and score < DUBIOUS_THRESHOLD)
    return sum(
        1
        for word in block.word_timings or []
        if word.score is not None and word.score < DUBIOUS_THRESHOLD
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
        self.setStyleSheet(f"background-color: {get_color('timeline_track')};")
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
            self.setToolTip(self.tr("Unplaced: ") + rail_chip.label)
        elif block_info and getattr(block_info[0], "anchor", False):
            if block_info[0].id in overlap_ids:
                self.setToolTip(
                    self.tr("Anchor A+\nOverlaps the previous/next phrase")
                )
            else:
                self.setToolTip(self.tr("Anchor A+"))
        elif block_info and block_info[0].id in overlap_ids:
            self.setToolTip(self.tr("Overlaps the previous/next phrase"))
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

        painter.fillRect(0, 0, width, height, QColor(get_color("timeline_track")))
        ruler_bottom = timeline_y + timeline_height
        painter.fillRect(0, 0, width, ruler_bottom, QColor(get_color("surface")))

        if self._duration <= 0:
            painter.setPen(QPen(QColor(get_color("text_tertiary")), 1))
            painter.drawText(
                timeline_x,
                ruler_bottom + 30,
                translate("TimelinePaintMixin", "Load an audio or video file to see the timeline"),
            )
            return

        if self._waveform_data:
            self._draw_waveform(
                painter, timeline_x, timeline_width, height, top=ruler_bottom
            )

        if timeline_width > 0:
            elapsed_x = self._time_to_x(
                self._current_position, timeline_x, timeline_width
            )
            elapsed_x = max(timeline_x, min(elapsed_x, timeline_x + timeline_width))
            painter.fillRect(
                timeline_x,
                ruler_bottom,
                elapsed_x - timeline_x,
                height - ruler_bottom,
                QColor(0, 0, 0, 70),
            )

        self._draw_time_markers(
            painter, timeline_x, timeline_y, timeline_width, timeline_height, height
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

        self._draw_position_indicator(painter, timeline_x, 0, timeline_width, height)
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
        painter.drawText(x + 5, y + 17, translate("TimelinePaintMixin", "Unplaced (%1)").replace("%1", str(unpositioned_count)))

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
            translate("TimelinePaintMixin", "Drop at %1").replace("%1", self._format_time(drop_time)),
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
        """Draw the time ruler (adaptive major ticks with labels, minor ticks)."""
        if self._duration <= 0 or width <= 0:
            return
        view_start, visible_duration, pixels_per_second = self._get_view_params(width)
        major = ruler_interval(pixels_per_second)
        minor = major / 5.0
        ruler_bottom = y + height

        painter.save()
        painter.setClipRect(x - 40, 0, width + 80, ruler_bottom)
        font = QFont()
        font.setPointSize(8)
        painter.setFont(font)
        tick_pen = QPen(QColor(get_color("border")), 1)
        label_pen = QPen(QColor(get_color("timeline_ruler")), 1)
        painter.setPen(tick_pen)
        painter.drawLine(x, ruler_bottom, x + width, ruler_bottom)

        end_time = min(self._duration, view_start + visible_duration)
        index = int(view_start / minor)
        while True:
            time = index * minor
            if time > end_time + 1e-9:
                break
            if time >= view_start - 1e-9:
                x_pos = self._time_to_x(time, x, width)
                is_major = index % 5 == 0
                painter.setPen(tick_pen)
                tick = 8 if is_major else 4
                painter.drawLine(x_pos, ruler_bottom - tick, x_pos, ruler_bottom)
                if is_major:
                    painter.setPen(label_pen)
                    painter.drawText(
                        x_pos + 3, ruler_bottom - 9, format_ruler_time(time, major)
                    )
            index += 1
        painter.restore()

    def _draw_waveform(
        self, painter: QPainter, x: int, width: int, height: int, *, top: int = 0
    ):
        """Draw the audio waveform behind the blocks, inside the track area."""
        if not self._waveform_data or self._duration <= 0:
            return

        view_start, visible_duration, _ = self._get_view_params(width)
        track_bottom = height - 14  # leave room for the scrollbar
        axis_y = (top + track_bottom) // 2
        half_height = max(4, (track_bottom - top) // 2 - 4)

        num_samples = len(self._waveform_data)

        if width > 0 and self._zoom_factor > 0:
            step = max(1, int(num_samples / (width * self._zoom_factor)))
        else:
            step = 1

        waveform_color = QColor(get_color("waveform"))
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
            wave_height = int(amplitude * half_height)

            if wave_height > 0:
                painter.drawLine(
                    x_pos, axis_y - wave_height, x_pos, axis_y + wave_height
                )

    def _draw_position_indicator(
        self, painter: QPainter, x: int, y: int, width: int, height: int
    ):
        """Playhead: line across the track with a handle in the ruler."""
        if self._duration <= 0:
            return
        x_pos = self._time_to_x(self._current_position, x, width)
        if x_pos < x - 1 or x_pos > x + width + 1:
            return
        color = QColor(get_color("playhead"))
        painter.save()
        painter.setPen(QPen(color, 3 if self._dragging_position else 2))
        painter.drawLine(x_pos, self._top_margin, x_pos, height)
        painter.setBrush(QBrush(color))
        painter.setPen(Qt.PenStyle.NoPen)
        top = self._top_margin
        painter.drawPolygon(
            QPolygonF(
                [
                    QPointF(x_pos - 6, top),
                    QPointF(x_pos + 6, top),
                    QPointF(x_pos + 6, top + 8),
                    QPointF(x_pos, top + 14),
                    QPointF(x_pos - 6, top + 8),
                ]
            )
        )
        painter.restore()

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

                    block_width = max(MIN_BLOCK_PX, block_end_x - block_start_x)
                self._draw_block(
                    painter, block, block_start_x, row_y, block_width, overlap_ids
                )

        painter.restore()

    def _draw_block(
        self,
        painter: QPainter,
        block,
        x: int,
        y: int,
        width: int,
        overlap_ids: set[int],
    ) -> None:
        """One lyric block: group color, text, state, anchor flag, dubious badge."""
        h = self._block_row_height
        base = QColor(self._blocks_model.get_block_color(block))
        is_selected = block.id == self._selected_block_id
        is_dragging = block.id == self._dragging_block_id
        is_active = block.id == self._active_block_id
        dubious = dubious_count(self._blocks_model, block)

        if is_active:
            fill = base.lighter(135)
        elif is_selected or is_dragging:
            fill = QColor(base)
        else:
            fill = base.darker(150)
        fill.setAlpha(235)
        border = QColor(base.lighter(120))
        border_width = 1
        if is_selected or is_dragging:
            border = QColor(get_color("accent_hover"))
            border_width = 2
        if block.id in overlap_ids or (dubious and not (is_selected or is_dragging)):
            border = QColor(get_color("alert_warning"))
            border_width = max(border_width, 2 if block.id in overlap_ids else 1)

        painter.setBrush(QBrush(fill))
        painter.setPen(QPen(border, border_width))
        painter.drawRoundedRect(x + 1, y, max(2, width - 2), h, 6, 6)

        left = x + 8
        if getattr(block, "anchor", False):
            painter.setPen(QPen(QColor(get_color("alert_warning")), 2))
            painter.drawLine(x + 7, y + 8, x + 7, y + h - 8)
            painter.setBrush(QBrush(QColor(get_color("alert_warning"))))
            painter.setPen(Qt.PenStyle.NoPen)
            painter.drawPolygon(
                QPolygonF(
                    [QPointF(x + 8, y + 8), QPointF(x + 16, y + 11), QPointF(x + 8, y + 14)]
                )
            )
            left = x + 20

        right = x + width - 6
        if dubious:
            font = QFont()
            font.setPointSize(8)
            font.setBold(True)
            painter.setFont(font)
            label = f"!{dubious}" if width > 70 else "!"
            badge_w = painter.fontMetrics().horizontalAdvance(label) + 10
            if width > badge_w + 10:
                bx = right - badge_w
                by = y + (h - 16) // 2
                painter.setBrush(QBrush(QColor(get_color("alert_warning"))))
                painter.setPen(Qt.PenStyle.NoPen)
                painter.drawRoundedRect(bx, by, badge_w, 16, 8, 8)
                painter.setPen(QPen(QColor("#1a1408"), 1))
                painter.drawText(bx, by, badge_w, 16, Qt.AlignmentFlag.AlignCenter, label)
                right = bx - 4

        text_width = right - left
        if text_width > 14:
            font = QFont()
            font.setPointSize(9)
            font.setBold(is_selected or is_active)
            painter.setFont(font)
            painter.setPen(QPen(QColor(get_color("text_primary")), 1))
            text = block.text.replace(chr(10), " / ")
            painter.drawText(
                left,
                y,
                text_width,
                h,
                Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft,
                painter.fontMetrics().elidedText(
                    text, Qt.TextElideMode.ElideRight, text_width
                ),
            )

    def _calculate_block_rows(
        self, blocks: list[LyricBlock]
    ) -> dict[int, list[LyricBlock]]:
        """Calculate which row each block should be in to avoid overlaps."""
        return calculate_block_rows(blocks)
