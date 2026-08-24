"""Individual-mode UI builders for StylePanel.

Block info, preview, basic styles, effects, and group assignment.
"""

from __future__ import annotations

from dataclasses import dataclass

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDoubleSpinBox,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from src.ui.components.style_panel.style_fields import (
    TranslateFn,
    add_basic_style_fields,
)
from src.utils.theme import get_color


@dataclass
class IndividualModeWidgets:
    """Widgets for individual (per-block) style editing."""

    no_selection_label: QLabel

    block_info_group: QGroupBox
    block_id_label: QLabel
    block_text_label: QLabel
    block_start_label: QLabel
    block_end_label: QLabel
    block_duration_label: QLabel
    block_group_label: QLabel
    block_id_row_label: QLabel
    block_text_row_label: QLabel
    block_start_row_label: QLabel
    block_end_row_label: QLabel
    block_duration_row_label: QLabel
    block_group_row_label: QLabel
    style_mode_combo: QComboBox
    style_source_row_label: QLabel

    style_preview_group: QGroupBox
    preview_label: QLabel
    preview_info: QLabel

    style_controls_group: QGroupBox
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

    effects_group: QGroupBox
    fade_in_checkbox: QCheckBox
    fade_in_duration: QDoubleSpinBox
    fade_in_duration_label: QLabel
    fade_in_row_label: QLabel
    fade_out_checkbox: QCheckBox
    fade_out_duration: QDoubleSpinBox
    fade_out_duration_label: QLabel
    fade_out_row_label: QLabel
    slide_checkbox: QCheckBox
    slide_direction: QComboBox
    slide_duration: QDoubleSpinBox
    slide_direction_label: QLabel
    slide_duration_label: QLabel
    slide_row_label: QLabel
    highlight_checkbox: QCheckBox
    highlight_color_button: QPushButton
    highlight_color_label: QLabel
    highlight_row_label: QLabel

    group_assignment_group: QGroupBox
    group_combo: QComboBox
    new_group_input: QLineEdit
    create_group_button: QPushButton
    group_assignment_label: QLabel
    apply_group_button: QPushButton
    remove_group_button: QPushButton
    apply_group_style_button: QPushButton
    sync_with_group_button: QPushButton


def build_individual_mode(tr: TranslateFn) -> IndividualModeWidgets:
    """Build individual-mode sections (block info through group assignment)."""
    no_selection_label = QLabel(
        tr("Select a block on the timeline\nto edit its styles")
    )
    no_selection_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
    no_selection_label.setStyleSheet(
        f"color: {get_color('text_tertiary')}; padding: 20px;"
    )

    block_info_group = QGroupBox(tr("Block Information"))
    block_info_layout = QFormLayout()
    block_info_group.setLayout(block_info_layout)

    block_id_label = QLabel("-")
    block_text_label = QLabel("-")
    block_text_label.setWordWrap(True)
    block_start_label = QLabel("-")
    block_end_label = QLabel("-")
    block_duration_label = QLabel("-")
    block_group_label = QLabel("-")

    block_id_row_label = QLabel(tr("ID:"))
    block_text_row_label = QLabel(tr("Text:"))
    block_start_row_label = QLabel(tr("Start:"))
    block_end_row_label = QLabel(tr("End:"))
    block_duration_row_label = QLabel(tr("Duration:"))
    block_group_row_label = QLabel(tr("Group:"))

    block_info_layout.addRow(block_id_row_label, block_id_label)
    block_info_layout.addRow(block_text_row_label, block_text_label)
    block_info_layout.addRow(block_start_row_label, block_start_label)
    block_info_layout.addRow(block_end_row_label, block_end_label)
    block_info_layout.addRow(block_duration_row_label, block_duration_label)
    block_info_layout.addRow(block_group_row_label, block_group_label)

    style_mode_combo = QComboBox()
    style_mode_combo.addItems([tr("Global"), tr("Group"), tr("Individual")])
    style_source_row_label = QLabel(tr("Style source:"))
    block_info_layout.addRow(style_source_row_label, style_mode_combo)

    style_preview_group = QGroupBox(tr("Style Preview"))
    preview_layout = QVBoxLayout()
    style_preview_group.setLayout(preview_layout)

    preview_label = QLabel(tr("Sample text"))
    preview_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
    preview_label.setMinimumHeight(60)
    preview_label.setWordWrap(True)
    preview_label.setStyleSheet(
        "QLabel { "
        "background-color: #000000; "
        "padding: 10px; "
        "border: 1px solid #555555; "
        "border-radius: 5px; "
        "}"
    )
    preview_layout.addWidget(preview_label)

    preview_info = QLabel(
        tr("Styles are applied in real-time to the selected block")
    )
    preview_info.setStyleSheet(
        f"color: {get_color('text_tertiary')}; font-size: 10pt; font-style: italic;"
    )
    preview_info.setAlignment(Qt.AlignmentFlag.AlignCenter)
    preview_info.setWordWrap(True)
    preview_layout.addWidget(preview_info)

    style_controls_group = QGroupBox(tr("Styles"))
    style_controls_layout = QFormLayout()
    style_controls_group.setLayout(style_controls_layout)

    fields = add_basic_style_fields(
        style_controls_layout, tr, include_tooltips=False
    )

    effects_group = QGroupBox(tr("Effects"))
    effects_layout = QFormLayout()
    effects_group.setLayout(effects_layout)

    fade_in_layout = QHBoxLayout()
    fade_in_checkbox = QCheckBox(tr("Enable"))
    fade_in_duration = QDoubleSpinBox()
    fade_in_duration.setMinimum(0.1)
    fade_in_duration.setMaximum(5.0)
    fade_in_duration.setValue(0.5)
    fade_in_duration.setSingleStep(0.1)
    fade_in_duration.setSuffix(" s")
    fade_in_duration.setEnabled(False)
    fade_in_layout.addWidget(fade_in_checkbox)
    fade_in_duration_label = QLabel(tr("Duration:"))
    fade_in_layout.addWidget(fade_in_duration_label)
    fade_in_layout.addWidget(fade_in_duration)
    fade_in_layout.addStretch()
    fade_in_row_label = QLabel(tr("Fade In:"))
    effects_layout.addRow(fade_in_row_label, fade_in_layout)

    fade_out_layout = QHBoxLayout()
    fade_out_checkbox = QCheckBox(tr("Enable"))
    fade_out_duration = QDoubleSpinBox()
    fade_out_duration.setMinimum(0.1)
    fade_out_duration.setMaximum(5.0)
    fade_out_duration.setValue(0.5)
    fade_out_duration.setSingleStep(0.1)
    fade_out_duration.setSuffix(" s")
    fade_out_duration.setEnabled(False)
    fade_out_layout.addWidget(fade_out_checkbox)
    fade_out_duration_label = QLabel(tr("Duration:"))
    fade_out_layout.addWidget(fade_out_duration_label)
    fade_out_layout.addWidget(fade_out_duration)
    fade_out_layout.addStretch()
    fade_out_row_label = QLabel(tr("Fade Out:"))
    effects_layout.addRow(fade_out_row_label, fade_out_layout)

    slide_layout = QHBoxLayout()
    slide_checkbox = QCheckBox(tr("Enable"))
    slide_direction = QComboBox()
    slide_direction.addItems(
        [tr("Left"), tr("Right"), tr("Top"), tr("Bottom")]
    )
    slide_direction.setEnabled(False)
    slide_duration = QDoubleSpinBox()
    slide_duration.setMinimum(0.1)
    slide_duration.setMaximum(5.0)
    slide_duration.setValue(0.5)
    slide_duration.setSingleStep(0.1)
    slide_duration.setSuffix(" s")
    slide_duration.setEnabled(False)
    slide_layout.addWidget(slide_checkbox)
    slide_direction_label = QLabel(tr("Direction:"))
    slide_layout.addWidget(slide_direction_label)
    slide_layout.addWidget(slide_direction)
    slide_duration_label = QLabel(tr("Duration:"))
    slide_layout.addWidget(slide_duration_label)
    slide_layout.addWidget(slide_duration)
    slide_layout.addStretch()
    slide_row_label = QLabel(tr("Slide:"))
    effects_layout.addRow(slide_row_label, slide_layout)

    highlight_layout = QHBoxLayout()
    highlight_checkbox = QCheckBox(tr("Enable"))
    highlight_color_button = QPushButton()
    highlight_color_button.setFixedSize(60, 30)
    highlight_color_button.setStyleSheet(
        f"background-color: #FFFF00; border: 1px solid {get_color('border')};"
    )
    highlight_color_button.setEnabled(False)
    highlight_layout.addWidget(highlight_checkbox)
    highlight_color_label = QLabel(tr("Color:"))
    highlight_layout.addWidget(highlight_color_label)
    highlight_layout.addWidget(highlight_color_button)
    highlight_layout.addStretch()
    highlight_row_label = QLabel(tr("Highlight:"))
    effects_layout.addRow(highlight_row_label, highlight_layout)

    group_assignment_group = QGroupBox(tr("Group Assignment"))
    group_assignment_layout = QFormLayout()
    group_assignment_group.setLayout(group_assignment_layout)

    group_selector_layout = QVBoxLayout()
    group_combo = QComboBox()
    group_selector_layout.addWidget(group_combo)

    new_group_layout = QHBoxLayout()
    new_group_input = QLineEdit()
    new_group_input.setPlaceholderText(tr("New group name"))
    new_group_input.setVisible(False)
    create_group_button = QPushButton(tr("Create Group"))
    create_group_button.setVisible(False)
    new_group_layout.addWidget(new_group_input)
    new_group_layout.addWidget(create_group_button)
    group_selector_layout.addLayout(new_group_layout)

    group_assignment_label = QLabel(tr("Group:"))
    group_assignment_layout.addRow(group_assignment_label, group_selector_layout)

    buttons_layout = QHBoxLayout()
    apply_group_button = QPushButton(tr("Apply Group"))
    remove_group_button = QPushButton(tr("Remove Group"))
    buttons_layout.addWidget(apply_group_button)
    buttons_layout.addWidget(remove_group_button)
    buttons_layout.addStretch()
    group_assignment_layout.addRow("", buttons_layout)

    sync_buttons_layout = QHBoxLayout()
    apply_group_style_button = QPushButton(tr("Apply group style"))
    sync_with_group_button = QPushButton(tr("Sync with group"))
    sync_buttons_layout.addWidget(apply_group_style_button)
    sync_buttons_layout.addWidget(sync_with_group_button)
    sync_buttons_layout.addStretch()
    group_assignment_layout.addRow("", sync_buttons_layout)

    return IndividualModeWidgets(
        no_selection_label=no_selection_label,
        block_info_group=block_info_group,
        block_id_label=block_id_label,
        block_text_label=block_text_label,
        block_start_label=block_start_label,
        block_end_label=block_end_label,
        block_duration_label=block_duration_label,
        block_group_label=block_group_label,
        block_id_row_label=block_id_row_label,
        block_text_row_label=block_text_row_label,
        block_start_row_label=block_start_row_label,
        block_end_row_label=block_end_row_label,
        block_duration_row_label=block_duration_row_label,
        block_group_row_label=block_group_row_label,
        style_mode_combo=style_mode_combo,
        style_source_row_label=style_source_row_label,
        style_preview_group=style_preview_group,
        preview_label=preview_label,
        preview_info=preview_info,
        style_controls_group=style_controls_group,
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
        effects_group=effects_group,
        fade_in_checkbox=fade_in_checkbox,
        fade_in_duration=fade_in_duration,
        fade_in_duration_label=fade_in_duration_label,
        fade_in_row_label=fade_in_row_label,
        fade_out_checkbox=fade_out_checkbox,
        fade_out_duration=fade_out_duration,
        fade_out_duration_label=fade_out_duration_label,
        fade_out_row_label=fade_out_row_label,
        slide_checkbox=slide_checkbox,
        slide_direction=slide_direction,
        slide_duration=slide_duration,
        slide_direction_label=slide_direction_label,
        slide_duration_label=slide_duration_label,
        slide_row_label=slide_row_label,
        highlight_checkbox=highlight_checkbox,
        highlight_color_button=highlight_color_button,
        highlight_color_label=highlight_color_label,
        highlight_row_label=highlight_row_label,
        group_assignment_group=group_assignment_group,
        group_combo=group_combo,
        new_group_input=new_group_input,
        create_group_button=create_group_button,
        group_assignment_label=group_assignment_label,
        apply_group_button=apply_group_button,
        remove_group_button=remove_group_button,
        apply_group_style_button=apply_group_style_button,
        sync_with_group_button=sync_with_group_button,
    )
