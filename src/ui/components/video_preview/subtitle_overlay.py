"""QGraphics overlay item for live karaoke preview (model-driven, not libass)."""

from __future__ import annotations

from typing import List, Tuple

from PyQt6.QtCore import QPointF, QRectF, Qt
from PyQt6.QtGui import (
    QColor,
    QFont,
    QFontMetricsF,
    QPainter,
    QPainterPath,
    QPen,
)
from PyQt6.QtWidgets import QGraphicsItem

from src.utils.fonts import qfont_for
from src.utils.preview_overlay import OverlayWord
from src.utils.style_utils import position_to_pixel_coords


class SubtitleOverlayItem(QGraphicsItem):
    """Paint styled karaoke text over the video scene."""

    # Match ASS PlayRes used by the generator
    REF_WIDTH = 1920
    REF_HEIGHT = 1080

    def __init__(self, parent=None):
        super().__init__(parent)
        self._words: List[OverlayWord] = []
        self._styles: dict = {}
        self._view_size: Tuple[float, float] = (1920.0, 1080.0)
        self._bounding = QRectF()
        self.setZValue(1000)
        self.setVisible(False)

    def set_view_size(self, width: float, height: float) -> None:
        if width > 0 and height > 0:
            self._view_size = (float(width), float(height))

    def clear(self) -> None:
        self._words = []
        self._bounding = QRectF()
        self.setVisible(False)
        self.update()

    def set_content(
        self,
        words: List[OverlayWord],
        styles: dict,
        view_width: float,
        view_height: float,
    ) -> None:
        """Update text/styles and reposition within the view."""
        self.prepareGeometryChange()
        self._words = list(words or [])
        self._styles = dict(styles or {})
        self.set_view_size(view_width, view_height)

        if not self._words:
            self.clear()
            return

        self._recompute_layout()
        self.setVisible(True)
        self.update()

    def _scale(self) -> float:
        vw, vh = self._view_size
        return min(vw / self.REF_WIDTH, vh / self.REF_HEIGHT)

    def _font(self) -> QFont:
        family = self._styles.get("font_family", "Arial")
        base_size = float(self._styles.get("font_size", 48) or 48)
        point_size = max(8.0, base_size * self._scale())
        font = qfont_for(family)
        font.setPointSizeF(point_size)
        return font

    def _colors(self) -> Tuple[QColor, QColor, QColor]:
        primary = QColor(self._styles.get("text_color", "#FFFFFF"))
        secondary = QColor(
            self._styles.get("karaoke_secondary_color", "#808080")
        )
        stroke = QColor(self._styles.get("stroke_color", "#000000"))
        if not primary.isValid():
            primary = QColor(255, 255, 255)
        if not secondary.isValid():
            secondary = QColor(128, 128, 128)
        if not stroke.isValid():
            stroke = QColor(0, 0, 0)
        return primary, secondary, stroke

    def _stroke_width(self) -> float:
        try:
            width = float(self._styles.get("stroke_width", 2) or 0)
        except (TypeError, ValueError):
            width = 2.0
        return max(0.0, width * self._scale())

    def _recompute_layout(self) -> None:
        font = self._font()
        metrics = QFontMetricsF(font)
        space = metrics.horizontalAdvance(" ")
        stroke = self._stroke_width()
        pad = stroke + 4.0

        widths = [metrics.horizontalAdvance(w.text) for w in self._words]
        total_w = sum(widths) + space * max(0, len(self._words) - 1)
        total_h = metrics.height()

        vw, vh = self._view_size
        # Map style position from PlayRes space into the current view
        px, py = position_to_pixel_coords(
            self._styles.get("position", "bottom"),
            width=self.REF_WIDTH,
            height=self.REF_HEIGHT,
        )
        scale_x = vw / self.REF_WIDTH
        scale_y = vh / self.REF_HEIGHT
        center_x = px * scale_x
        center_y = py * scale_y

        top_left_x = center_x - total_w / 2.0
        top_left_y = center_y - total_h / 2.0

        # Keep inside view with a small margin
        margin = 8.0
        top_left_x = max(margin, min(top_left_x, vw - total_w - margin))
        top_left_y = max(margin, min(top_left_y, vh - total_h - margin))

        self.setPos(QPointF(top_left_x, top_left_y))
        self._bounding = QRectF(
            -pad, -pad, total_w + 2 * pad, total_h + 2 * pad
        )

    def boundingRect(self) -> QRectF:
        return self._bounding

    def paint(self, painter: QPainter, option, widget=None) -> None:  # noqa: ARG002
        if not self._words:
            return

        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setRenderHint(QPainter.RenderHint.TextAntialiasing)

        font = self._font()
        metrics = QFontMetricsF(font)
        space = metrics.horizontalAdvance(" ")
        primary, secondary, stroke_color = self._colors()
        stroke_w = self._stroke_width()

        path = QPainterPath()
        x = 0.0
        baseline = metrics.ascent()
        word_ranges: List[Tuple[float, float, bool]] = []

        for i, word in enumerate(self._words):
            w = metrics.horizontalAdvance(word.text)
            path.addText(x, baseline, font, word.text)
            word_ranges.append((x, x + w, word.sung))
            x += w
            if i < len(self._words) - 1:
                x += space

        if stroke_w > 0:
            pen = QPen(
                stroke_color,
                stroke_w,
                Qt.PenStyle.SolidLine,
                Qt.PenCapStyle.RoundCap,
                Qt.PenJoinStyle.RoundJoin,
            )
            painter.strokePath(path, pen)

        # Fill per-word colors via clipping
        for x0, x1, sung in word_ranges:
            color = primary if sung else secondary
            painter.save()
            painter.setClipRect(QRectF(x0 - 0.5, -2, (x1 - x0) + 1.0, metrics.height() + 4))
            painter.fillPath(path, color)
            painter.restore()
