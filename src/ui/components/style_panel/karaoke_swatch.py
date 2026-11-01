"""Small karaoke preview: half-sung sample text with outline and shadow."""

from __future__ import annotations

from typing import Any, Dict

from PyQt6.QtCore import QPointF, QRectF, Qt
from PyQt6.QtGui import QColor, QFont, QFontMetricsF, QPainter, QPainterPath, QPen
from PyQt6.QtWidgets import QSizePolicy, QWidget

from src.utils.style_utils import DEFAULT_GLOBAL_STYLES, japanese_row_styles
from src.utils.theme import get_color

SAMPLE_TEXT = "KARAOKE"
JAPANESE_SAMPLE_TEXT = "カラオケ"
# Swatch text is drawn at this fraction of the configured (1080p) size.
SCALE = 0.45


class KaraokeSwatch(QWidget):
    """Paints ``SAMPLE_TEXT`` with the left half sung and the right half not."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self._styles: Dict[str, Any] = dict(DEFAULT_GLOBAL_STYLES)
        self._text = SAMPLE_TEXT
        self.setMinimumHeight(64)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)

    def set_styles(self, styles: Dict[str, Any], japanese: bool = False) -> None:
        """Show ``styles``; ``japanese`` previews the Japanese row instead."""
        merged = {**DEFAULT_GLOBAL_STYLES, **(styles or {})}
        self._styles = japanese_row_styles(merged) if japanese else merged
        self._text = JAPANESE_SAMPLE_TEXT if japanese else SAMPLE_TEXT
        self.update()

    def _number(self, key: str, fallback: float) -> float:
        try:
            return max(0.0, float(self._styles.get(key, fallback)))
        except (TypeError, ValueError):
            return fallback

    def paintEvent(self, event) -> None:  # noqa: ARG002
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.fillRect(self.rect(), QColor(get_color("background_tertiary")))

        font = QFont(str(self._styles.get("font_family")))
        font.setPixelSize(max(10, int(self._number("font_size", 72) * SCALE)))
        metrics = QFontMetricsF(font)
        width = metrics.horizontalAdvance(self._text)
        origin = QPointF(
            (self.width() - width) / 2,
            (self.height() + metrics.ascent() - metrics.descent()) / 2,
        )
        path = QPainterPath()
        path.addText(origin, font, self._text)

        shadow = self._number("shadow", 0) * SCALE
        if shadow:
            painter.fillPath(path.translated(shadow, shadow), QColor(0, 0, 0, 160))

        outline = self._number("stroke_width", 0) * SCALE * 2
        if outline:
            pen = QPen(QColor(self._styles.get("stroke_color", "#000000")), outline)
            pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
            painter.strokePath(path, pen)

        split = origin.x() + width / 2
        painter.save()
        painter.setClipRect(QRectF(0, 0, split, self.height()))
        painter.fillPath(path, QColor(self._styles.get("text_color", "#FFFFFF")))
        painter.restore()
        painter.save()
        painter.setClipRect(QRectF(split, 0, self.width() - split, self.height()))
        painter.fillPath(
            path, QColor(self._styles.get("karaoke_secondary_color", "#FFFFFF"))
        )
        painter.restore()
