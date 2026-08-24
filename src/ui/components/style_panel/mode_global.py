"""Global-mode UI builder for StylePanel."""

from __future__ import annotations

from dataclasses import dataclass

from PyQt6.QtWidgets import (
    QComboBox,
    QFormLayout,
    QGroupBox,
    QLabel,
    QPushButton,
    QSpinBox,
    QWidget,
)

from src.ui.components.style_panel.style_fields import (
    TranslateFn,
    add_basic_style_fields,
)


@dataclass
class GlobalModeWidgets:
    """Widgets for the global styles editor."""

    group: QGroupBox
    color_button: QPushButton
    color_label: QLabel
    stroke_color_button: QPushButton
    stroke_color_label: QLabel
    stroke_width_spinbox: QSpinBox
    stroke_width_label: QLabel
    font_label: QLabel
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


def build_global_mode(tr: TranslateFn) -> GlobalModeWidgets:
    """Build the Global Styles (Project) group box and its controls."""
    group = QGroupBox(tr("Global Styles (Project)"))
    group.setToolTip(tr("Styles that apply to all blocks by default"))
    form = QFormLayout()
    group.setLayout(form)

    fields = add_basic_style_fields(form, tr)
    return GlobalModeWidgets(
        group=group,
        color_button=fields.color_button,
        color_label=fields.color_label,
        stroke_color_button=fields.stroke_color_button,
        stroke_color_label=fields.stroke_color_label,
        stroke_width_spinbox=fields.stroke_width_spinbox,
        stroke_width_label=fields.stroke_width_label,
        font_label=fields.font_name_label,
        font_button=fields.font_button,
        font_row_label=fields.font_row_label,
        font_size_spinbox=fields.font_size_spinbox,
        size_label=fields.size_label,
        position_combo=fields.position_combo,
        position_label=fields.position_label,
        position_horizontal_label=fields.position_horizontal_label,
        position_horizontal_spinbox=fields.position_horizontal_spinbox,
        position_vertical_label=fields.position_vertical_label,
        position_vertical_spinbox=fields.position_vertical_spinbox,
        custom_position_widget=fields.custom_position_widget,
    )
