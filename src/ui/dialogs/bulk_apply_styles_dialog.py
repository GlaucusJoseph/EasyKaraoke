"""Dialog to apply style options to all individual blocks."""

from __future__ import annotations

from typing import Optional

from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtGui import QColor, QFont
from PyQt6.QtWidgets import (
    QColorDialog,
    QComboBox,
    QDialog,
    QDoubleSpinBox,
    QFontDialog,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QMessageBox,
    QPushButton,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from src.models import LyricsModel
from src.utils.theme import get_color


class BulkApplyStylesDialog(QDialog):
    """
    Bulk apply style properties to ALL blocks that are currently in mode "individual".

    Each style property has its own 'Apply' button, as requested.
    """

    styles_applied = pyqtSignal()

    def __init__(self, parent=None, lyrics_model: Optional[LyricsModel] = None):
        super().__init__(parent)
        self._lyrics_model = lyrics_model
        self._font_family = "Arial"

        self.setWindowTitle(self.tr("Apply Styles (Individual)"))
        self.setModal(True)
        self._setup_ui()

    def _setup_ui(self):
        layout = QVBoxLayout()
        self.setLayout(layout)

        info = QLabel(
            self.tr(
                "These changes apply to all blocks in Individual mode. Each option has its Apply button."
            )
        )
        info.setWordWrap(True)
        info.setStyleSheet(f"color: {get_color('text_secondary')};")
        layout.addWidget(info)

        form = QFormLayout()
        layout.addLayout(form)

        # --- Text color ---
        self.text_color_button = QPushButton()
        self.text_color_button.setFixedSize(60, 30)
        self._set_color_button(self.text_color_button, "#FFFFFF")
        self.text_color_button.clicked.connect(
            lambda: self._pick_color(self.text_color_button, self.tr("Text color"))
        )
        apply_text_color = QPushButton(self.tr("Apply"))
        apply_text_color.clicked.connect(self._apply_text_color)
        form.addRow(
            self.tr("Text color:"), self._row(self.text_color_button, apply_text_color)
        )

        # --- Border color ---
        self.stroke_color_button = QPushButton()
        self.stroke_color_button.setFixedSize(60, 30)
        self._set_color_button(self.stroke_color_button, "#000000")
        self.stroke_color_button.clicked.connect(
            lambda: self._pick_color(self.stroke_color_button, self.tr("Border color:"))
        )
        apply_stroke_color = QPushButton(self.tr("Apply"))
        apply_stroke_color.clicked.connect(self._apply_stroke_color)
        form.addRow(
            self.tr("Border color:"),
            self._row(self.stroke_color_button, apply_stroke_color),
        )

        # --- Border size ---
        self.stroke_width_spin = QSpinBox()
        self.stroke_width_spin.setRange(0, 20)
        self.stroke_width_spin.setValue(2)
        self.stroke_width_spin.setSuffix(" px")
        apply_stroke_width = QPushButton(self.tr("Apply"))
        apply_stroke_width.clicked.connect(self._apply_stroke_width)
        form.addRow(
            self.tr("Border size:"),
            self._row(self.stroke_width_spin, apply_stroke_width),
        )

        # --- Font family ---
        font_layout = QHBoxLayout()
        self.font_label = QLabel(self._font_family)
        pick_font = QPushButton(self.tr("Select"))
        pick_font.clicked.connect(self._pick_font)
        font_layout.addWidget(self.font_label)
        font_layout.addWidget(pick_font)
        font_layout.addStretch()
        font_widget = QWidget()
        font_widget.setLayout(font_layout)
        apply_font = QPushButton(self.tr("Apply"))
        apply_font.clicked.connect(self._apply_font_family)
        form.addRow(self.tr("Font:"), self._row(font_widget, apply_font))

        # --- Font size ---
        self.font_size_spin = QSpinBox()
        self.font_size_spin.setRange(8, 200)
        self.font_size_spin.setValue(48)
        self.font_size_spin.setSuffix(" pt")
        apply_font_size = QPushButton(self.tr("Apply"))
        apply_font_size.clicked.connect(self._apply_font_size)
        form.addRow(
            self.tr("Font size:"), self._row(self.font_size_spin, apply_font_size)
        )

        # --- Position ---
        self.position_combo = QComboBox()
        self.position_combo.addItems(
            [self.tr("Top"), self.tr("Center"), self.tr("Bottom"), self.tr("Custom")]
        )
        self.position_combo.currentTextChanged.connect(self._on_position_changed)

        self.pos_x_spin = QSpinBox()
        self.pos_x_spin.setRange(0, 100)
        self.pos_x_spin.setValue(50)
        self.pos_x_spin.setSuffix("%")
        self.pos_y_spin = QSpinBox()
        self.pos_y_spin.setRange(0, 100)
        self.pos_y_spin.setValue(85)
        self.pos_y_spin.setSuffix("%")

        pos_custom_layout = QHBoxLayout()
        pos_custom_layout.addWidget(QLabel(self.tr("X:")))
        pos_custom_layout.addWidget(self.pos_x_spin)
        pos_custom_layout.addWidget(QLabel(self.tr("Y:")))
        pos_custom_layout.addWidget(self.pos_y_spin)
        pos_custom_layout.addStretch()
        self.pos_custom_widget = QWidget()
        self.pos_custom_widget.setLayout(pos_custom_layout)
        self.pos_custom_widget.setVisible(False)

        pos_layout = QVBoxLayout()
        pos_layout.addWidget(self.position_combo)
        pos_layout.addWidget(self.pos_custom_widget)
        pos_widget = QWidget()
        pos_widget.setLayout(pos_layout)

        apply_position = QPushButton(self.tr("Apply"))
        apply_position.clicked.connect(self._apply_position)
        form.addRow(self.tr("Position:"), self._row(pos_widget, apply_position))

        # --- Effects: Fade in ---
        self.fade_in_enabled = QComboBox()
        self.fade_in_enabled.addItems([self.tr("Disabled"), self.tr("Enabled")])
        self.fade_in_duration = QDoubleSpinBox()
        self.fade_in_duration.setRange(0.1, 5.0)
        self.fade_in_duration.setSingleStep(0.1)
        self.fade_in_duration.setValue(0.5)
        self.fade_in_duration.setSuffix(" s")
        apply_fade_in = QPushButton(self.tr("Apply"))
        apply_fade_in.clicked.connect(self._apply_fade_in)
        form.addRow(
            self.tr("Fade in:"),
            self._row(
                self._row(self.fade_in_enabled, self.fade_in_duration), apply_fade_in
            ),
        )

        # --- Effects: Fade out ---
        self.fade_out_enabled = QComboBox()
        self.fade_out_enabled.addItems([self.tr("Disabled"), self.tr("Enabled")])
        self.fade_out_duration = QDoubleSpinBox()
        self.fade_out_duration.setRange(0.1, 5.0)
        self.fade_out_duration.setSingleStep(0.1)
        self.fade_out_duration.setValue(0.5)
        self.fade_out_duration.setSuffix(" s")
        apply_fade_out = QPushButton(self.tr("Apply"))
        apply_fade_out.clicked.connect(self._apply_fade_out)
        form.addRow(
            self.tr("Fade out:"),
            self._row(
                self._row(self.fade_out_enabled, self.fade_out_duration), apply_fade_out
            ),
        )

        # --- Effects: Slide ---
        self.slide_enabled = QComboBox()
        self.slide_enabled.addItems([self.tr("Disabled"), self.tr("Enabled")])
        self.slide_direction = QComboBox()
        self.slide_direction.addItems(
            [self.tr("Left"), self.tr("Right"), self.tr("Top"), self.tr("Bottom")]
        )
        self.slide_duration = QDoubleSpinBox()
        self.slide_duration.setRange(0.1, 5.0)
        self.slide_duration.setSingleStep(0.1)
        self.slide_duration.setValue(0.5)
        self.slide_duration.setSuffix(" s")
        apply_slide = QPushButton(self.tr("Apply"))
        apply_slide.clicked.connect(self._apply_slide)
        slide_controls = self._row(
            self.slide_enabled, self.slide_direction, self.slide_duration
        )
        form.addRow(self.tr("Slide:"), self._row(slide_controls, apply_slide))

        # --- Effects: Highlight ---
        self.highlight_enabled = QComboBox()
        self.highlight_enabled.addItems([self.tr("Disabled"), self.tr("Enabled")])
        self.highlight_color_button = QPushButton()
        self.highlight_color_button.setFixedSize(60, 30)
        self._set_color_button(self.highlight_color_button, "#FFFF00")
        self.highlight_color_button.clicked.connect(
            lambda: self._pick_color(
                self.highlight_color_button, self.tr("Highlight color")
            )
        )
        apply_highlight = QPushButton(self.tr("Apply"))
        apply_highlight.clicked.connect(self._apply_highlight)
        form.addRow(
            self.tr("Highlight:"),
            self._row(
                self._row(self.highlight_enabled, self.highlight_color_button),
                apply_highlight,
            ),
        )

        # Close button
        close_btn = QPushButton(self.tr("Close"))
        close_btn.clicked.connect(self.close)
        close_btn.setProperty("secondary", True)
        layout.addWidget(close_btn, alignment=Qt.AlignmentFlag.AlignRight)

    def _row(self, *widgets) -> QWidget:
        row = QHBoxLayout()
        row.setContentsMargins(0, 0, 0, 0)
        for w in widgets:
            row.addWidget(w)
        row.addStretch()
        wrapper = QWidget()
        wrapper.setLayout(row)
        return wrapper

    def _set_color_button(self, button: QPushButton, color_hex: str):
        button.setStyleSheet(
            f"background-color: {QColor(color_hex).name()}; border: 1px solid {get_color('border')};"
        )

    def _get_button_color(self, button: QPushButton) -> str:
        style = button.styleSheet()
        if "background-color:" not in style:
            return "#000000"
        return style.split("background-color:")[1].split(";")[0].strip()

    def _pick_color(self, button: QPushButton, title: str):
        current = QColor(self._get_button_color(button))
        color = QColorDialog.getColor(current, self, title)
        if color.isValid():
            self._set_color_button(button, color.name())

    def _pick_font(self):
        font, ok = QFontDialog.getFont(
            QFont(self._font_family, 48), self, self.tr("Font")
        )
        if ok:
            self._font_family = font.family()
            self.font_label.setText(self._font_family)

    def _on_position_changed(self, text: str):
        self.pos_custom_widget.setVisible(text == self.tr("Custom"))
        if text != self.tr("Custom"):
            pos = self._preset_to_percentage(text)
            self.pos_x_spin.setValue(pos["x"])
            self.pos_y_spin.setValue(pos["y"])

    def _preset_to_percentage(self, position: str) -> dict:
        p = position.lower()
        # Default center horizontally
        x = 50
        if p in ("top", "arriba"):
            y = 15
        elif p in ("center", "centro"):
            y = 50
        elif p in ("bottom", "abajo"):
            y = 85
        else:
            y = 50
        return {"x": x, "y": y}

    def _apply_to_individuals(self, update_fn, label: str):
        if not self._lyrics_model:
            QMessageBox.warning(
                self, self.tr("Error"), self.tr("No hay modelo de letras.")
            )
            return
        changed = 0
        for block in self._lyrics_model.get_blocks():
            if (block.style_mode or "global").lower() != "individual":
                continue
            if block.styles is None:
                block.styles = {}
            before = dict(block.styles)
            update_fn(block)
            if before != block.styles:
                changed += 1
        QMessageBox.information(
            self,
            self.tr("Aplicado"),
            self.tr("%1: aplicado a %2 bloques individuales.")
            .replace("%1", label)
            .replace("%2", str(changed)),
        )
        self.styles_applied.emit()

    # --- Apply handlers ---
    def _apply_text_color(self):
        color = self._get_button_color(self.text_color_button)

        def upd(block):
            block.styles["text_color"] = color

        self._apply_to_individuals(upd, self.tr("Color texto"))

    def _apply_stroke_color(self):
        color = self._get_button_color(self.stroke_color_button)

        def upd(block):
            block.styles["stroke_color"] = color

        self._apply_to_individuals(upd, self.tr("Color borde"))

    def _apply_stroke_width(self):
        width = max(0, int(self.stroke_width_spin.value()))

        def upd(block):
            block.styles["stroke_width"] = width

        self._apply_to_individuals(upd, self.tr("Tamaño borde"))

    def _apply_font_family(self):
        family = self._font_family

        def upd(block):
            block.styles["font_family"] = family

        self._apply_to_individuals(upd, self.tr("Fuente"))

    def _apply_font_size(self):
        size = int(self.font_size_spin.value())

        def upd(block):
            block.styles["font_size"] = size

        self._apply_to_individuals(upd, self.tr("Tamaño fuente"))

    def _apply_position(self):
        if self.position_combo.currentText() == self.tr("Custom"):
            pos = {"x": int(self.pos_x_spin.value()), "y": int(self.pos_y_spin.value())}
        else:
            pos = self._preset_to_percentage(self.position_combo.currentText())

        def upd(block):
            block.styles["position"] = pos

        self._apply_to_individuals(upd, self.tr("Posición"))

    def _apply_fade_in(self):
        enabled = self.fade_in_enabled.currentText() == self.tr("Activado")
        duration = float(self.fade_in_duration.value())

        def upd(block):
            eff = block.styles.setdefault("effects", {})
            fade = eff.setdefault("fade_in", {})
            fade["enabled"] = enabled
            fade["duration"] = duration

        self._apply_to_individuals(upd, self.tr("Fade in"))

    def _apply_fade_out(self):
        enabled = self.fade_out_enabled.currentText() == self.tr("Activado")
        duration = float(self.fade_out_duration.value())

        def upd(block):
            eff = block.styles.setdefault("effects", {})
            fade = eff.setdefault("fade_out", {})
            fade["enabled"] = enabled
            fade["duration"] = duration

        self._apply_to_individuals(upd, self.tr("Fade out"))

    def _apply_slide(self):
        enabled = self.slide_enabled.currentText() == self.tr("Activado")
        direction = self.slide_direction.currentText()
        duration = float(self.slide_duration.value())

        def upd(block):
            eff = block.styles.setdefault("effects", {})
            slide = eff.setdefault("slide", {})
            slide["enabled"] = enabled
            slide["direction"] = direction
            slide["duration"] = duration

        self._apply_to_individuals(upd, self.tr("Slide"))

    def _apply_highlight(self):
        enabled = self.highlight_enabled.currentText() == self.tr("Activado")
        color = self._get_button_color(self.highlight_color_button)

        def upd(block):
            eff = block.styles.setdefault("effects", {})
            hi = eff.setdefault("highlight", {})
            hi["enabled"] = enabled
            hi["color"] = color

        self._apply_to_individuals(upd, self.tr("Highlight"))
