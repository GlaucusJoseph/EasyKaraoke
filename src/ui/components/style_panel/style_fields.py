"""Shared basic style field widgets for StylePanel (global / group / individual).

Builds the repeated form rows: text color, stroke, font, size, position (+ custom %).
Effects (fade/slide/highlight) stay in StylePanel — only on individual mode.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Callable

from PyQt6.QtWidgets import (
    QComboBox,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from src.utils.theme import get_color
from src.utils.style_utils import (
    POSITION_CUSTOM_KEY,
    POSITION_PRESET_KEYS,
    POSITION_TR_SOURCES,
)

TranslateFn = Callable[[str], str]


@dataclass
class StyleFieldWidgets:
    """Widget bundle returned by :func:`add_basic_style_fields`."""

    color_button: QPushButton
    color_label: QLabel
    stroke_color_button: QPushButton
    stroke_color_label: QLabel
    stroke_width_spinbox: QSpinBox
    stroke_width_label: QLabel
    font_name_label: QLabel
    font_button: QPushButton
    font_row_label: QLabel
    font_size_spinbox: QSpinBox
    size_label: QLabel
    position_combo: QComboBox
    position_label: QLabel
    position_horizontal_label: QLabel
    position_horizontal_spinbox: QSpinBox
    position_vertical_label: QLabel
    position_vertical_spinbox: QSpinBox
    custom_position_widget: QWidget


def add_basic_style_fields(
    form_layout: QFormLayout,
    tr: TranslateFn,
    *,
    default_text_color: str = "white",
    default_stroke_color: str = "black",
    include_tooltips: bool = True,
) -> StyleFieldWidgets:
    """Append basic style rows to ``form_layout`` and return the widgets."""
    border = get_color("border")

    color_layout = QHBoxLayout()
    color_button = QPushButton()
    color_button.setFixedSize(60, 30)
    color_button.setStyleSheet(
        f"background-color: {default_text_color}; border: 1px solid {border};"
    )
    if include_tooltips:
        color_button.setToolTip(tr("Select text color"))
    color_layout.addWidget(color_button)
    color_layout.addStretch()
    color_label = QLabel(tr("Color:"))
    form_layout.addRow(color_label, color_layout)

    stroke_color_layout = QHBoxLayout()
    stroke_color_button = QPushButton()
    stroke_color_button.setFixedSize(60, 30)
    stroke_color_button.setStyleSheet(
        f"background-color: {default_stroke_color}; border: 1px solid {border};"
    )
    if include_tooltips:
        stroke_color_button.setToolTip(tr("Select border color"))
    stroke_color_layout.addWidget(stroke_color_button)
    stroke_color_layout.addStretch()
    stroke_color_label = QLabel(tr("Border color:"))
    form_layout.addRow(stroke_color_label, stroke_color_layout)

    stroke_width_spinbox = QSpinBox()
    stroke_width_spinbox.setMinimum(0)
    stroke_width_spinbox.setMaximum(20)
    stroke_width_spinbox.setValue(2)
    stroke_width_spinbox.setSuffix(" px")
    if include_tooltips:
        stroke_width_spinbox.setToolTip(tr("Border size in pixels"))
    stroke_width_label = QLabel(tr("Border size:"))
    form_layout.addRow(stroke_width_label, stroke_width_spinbox)

    font_layout = QHBoxLayout()
    font_name_label = QLabel(tr("Undefined"))
    font_button = QPushButton(tr("Select Font"))
    if include_tooltips:
        font_button.setToolTip(tr("Select text font"))
    font_layout.addWidget(font_name_label)
    font_layout.addWidget(font_button)
    font_row_label = QLabel(tr("Font:"))
    form_layout.addRow(font_row_label, font_layout)

    font_size_spinbox = QSpinBox()
    font_size_spinbox.setMinimum(8)
    font_size_spinbox.setMaximum(200)
    font_size_spinbox.setValue(48)
    font_size_spinbox.setSuffix(" pt")
    if include_tooltips:
        font_size_spinbox.setToolTip(tr("Font size in points"))
    size_label = QLabel(tr("Size:"))
    form_layout.addRow(size_label, font_size_spinbox)

    position_container = QVBoxLayout()
    position_combo = QComboBox()
    for key in (*POSITION_PRESET_KEYS, POSITION_CUSTOM_KEY):
        position_combo.addItem(tr(POSITION_TR_SOURCES[key]), key)
    if include_tooltips:
        position_combo.setToolTip(tr("Subtitle position in video"))
    position_container.addWidget(position_combo)

    custom_position_layout = QHBoxLayout()
    position_horizontal_label = QLabel(tr("Horizontal:"))
    position_horizontal_spinbox = QSpinBox()
    position_horizontal_spinbox.setMinimum(0)
    position_horizontal_spinbox.setMaximum(100)
    position_horizontal_spinbox.setValue(50)
    position_horizontal_spinbox.setSuffix("%")
    position_horizontal_spinbox.setToolTip(
        tr("0% = left, 50% = center, 100% = right")
    )
    custom_position_layout.addWidget(position_horizontal_label)
    custom_position_layout.addWidget(position_horizontal_spinbox)

    position_vertical_label = QLabel(tr("Vertical:"))
    position_vertical_spinbox = QSpinBox()
    position_vertical_spinbox.setMinimum(0)
    position_vertical_spinbox.setMaximum(100)
    position_vertical_spinbox.setValue(50)
    position_vertical_spinbox.setSuffix("%")
    position_vertical_spinbox.setToolTip(
        tr("0% = top, 50% = center, 100% = bottom")
    )
    custom_position_layout.addWidget(position_vertical_label)
    custom_position_layout.addWidget(position_vertical_spinbox)
    custom_position_layout.addStretch()

    custom_position_widget = QWidget()
    custom_position_widget.setLayout(custom_position_layout)
    custom_position_widget.setVisible(False)
    position_container.addWidget(custom_position_widget)

    position_label = QLabel(tr("Position:"))
    form_layout.addRow(position_label, position_container)

    return StyleFieldWidgets(
        color_button=color_button,
        color_label=color_label,
        stroke_color_button=stroke_color_button,
        stroke_color_label=stroke_color_label,
        stroke_width_spinbox=stroke_width_spinbox,
        stroke_width_label=stroke_width_label,
        font_name_label=font_name_label,
        font_button=font_button,
        font_row_label=font_row_label,
        font_size_spinbox=font_size_spinbox,
        size_label=size_label,
        position_combo=position_combo,
        position_label=position_label,
        position_horizontal_label=position_horizontal_label,
        position_horizontal_spinbox=position_horizontal_spinbox,
        position_vertical_label=position_vertical_label,
        position_vertical_spinbox=position_vertical_spinbox,
        custom_position_widget=custom_position_widget,
    )
