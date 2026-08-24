"""Group-mode UI builder for StylePanel."""

from __future__ import annotations

from dataclasses import dataclass

from PyQt6.QtWidgets import (
    QComboBox,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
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
class GroupModeWidgets:
    """Widgets for the group styles editor."""

    group: QGroupBox
    styles_combo: QComboBox
    blocks_count_label: QLabel
    row_label: QLabel
    color_button: QPushButton
    color_row_label: QLabel
    stroke_color_button: QPushButton
    stroke_color_row_label: QLabel
    stroke_width_spinbox: QSpinBox
    stroke_width_row_label: QLabel
    font_label: QLabel
    font_button: QPushButton
    font_row_label: QLabel
    font_size_spinbox: QSpinBox
    size_row_label: QLabel
    position_combo: QComboBox
    position_row_label: QLabel
    position_horizontal_label: QLabel
    position_horizontal_spinbox: QSpinBox
    position_vertical_label: QLabel
    position_vertical_spinbox: QSpinBox
    custom_position_widget: QWidget


def build_group_mode(tr: TranslateFn) -> GroupModeWidgets:
    """Build the Group Styles group box and its controls."""
    group = QGroupBox(tr("Group Styles"))
    group.setToolTip(
        tr(
            "Styles that apply to all blocks in a specific group\n"
            "Group styles override global styles"
        )
    )
    form = QFormLayout()
    group.setLayout(form)

    styles_combo = QComboBox()
    styles_combo.setToolTip(tr("Select group to edit its styles"))
    blocks_count_label = QLabel(tr("0 blocks"))
    header = QHBoxLayout()
    header.addWidget(styles_combo)
    header.addWidget(blocks_count_label)
    header.addStretch()
    row_label = QLabel(tr("Group:"))
    form.addRow(row_label, header)

    fields = add_basic_style_fields(form, tr, include_tooltips=True)
    return GroupModeWidgets(
        group=group,
        styles_combo=styles_combo,
        blocks_count_label=blocks_count_label,
        row_label=row_label,
        color_button=fields.color_button,
        color_row_label=fields.color_label,
        stroke_color_button=fields.stroke_color_button,
        stroke_color_row_label=fields.stroke_color_label,
        stroke_width_spinbox=fields.stroke_width_spinbox,
        stroke_width_row_label=fields.stroke_width_label,
        font_label=fields.font_name_label,
        font_button=fields.font_button,
        font_row_label=fields.font_row_label,
        font_size_spinbox=fields.font_size_spinbox,
        size_row_label=fields.size_label,
        position_combo=fields.position_combo,
        position_row_label=fields.position_label,
        position_horizontal_label=fields.position_horizontal_label,
        position_horizontal_spinbox=fields.position_horizontal_spinbox,
        position_vertical_label=fields.position_vertical_label,
        position_vertical_spinbox=fields.position_vertical_spinbox,
        custom_position_widget=fields.custom_position_widget,
    )
