"""Style panel component for the EasyKaraoke application."""

import logging
from typing import Any, Dict, Optional

from PyQt6.QtCore import QEvent, Qt, pyqtSignal
from PyQt6.QtGui import QColor, QFont
from PyQt6.QtWidgets import (
    QCheckBox,
    QColorDialog,
    QComboBox,
    QDoubleSpinBox,
    QFontDialog,
    QFormLayout,
    QFrame,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QScrollArea,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from src.models import LyricBlock, LyricsModel
from src.utils.theme import get_color

logger = logging.getLogger(__name__)


class StylePanel(QWidget):
    """Widget for editing styles of selected lyric blocks."""

    # Signal emitted when a block's style is changed
    style_changed = pyqtSignal(int)  # Emits block_id

    def __init__(self, parent=None):
        """Initialize the style panel widget."""
        super().__init__(parent)
        self._current_block: Optional[LyricBlock] = None
        self._has_project = False
        self._blocks_model: Optional[LyricsModel] = None
        self._current_group: Optional[str] = None
        self._setup_ui()

    def changeEvent(self, event):
        """Handle change events, particularly language changes."""
        if event.type() == QEvent.Type.LanguageChange:
            self._retranslate_ui()
        super().changeEvent(event)

    def _retranslate_ui(self):
        """Update UI texts when language changes."""
        # Title
        self.title_label.setText(self.tr("Style Panel"))
        self.title_label.setToolTip(
            self.tr(
                "Configure visual styles for subtitles\n"
                "- Global Styles: apply to entire project\n"
                "- Group Styles: apply to grouped blocks\n"
                "- Individual Styles: apply to specific block"
            )
        )

        # Mode buttons
        self.global_mode_button.setText(self.tr("Global"))
        self.group_mode_button.setText(self.tr("Group mode"))
        self.individual_mode_button.setText(self.tr("Individual"))

        # Global styles group
        self.global_styles_group.setTitle(self.tr("Global Styles (Project)"))
        self.global_styles_group.setToolTip(
            self.tr("Styles that apply to all blocks by default")
        )
        self.global_color_label.setText(self.tr("Color:"))
        self.global_font_row_label.setText(self.tr("Font:"))
        self.global_size_label.setText(self.tr("Size:"))
        self.global_position_label.setText(self.tr("Position:"))
        self.global_stroke_color_label.setText(self.tr("Border color:"))
        self.global_stroke_width_label.setText(self.tr("Border size:"))
        self.global_font_button.setText(self.tr("Select Font"))

        # Group styles group
        self.group_styles_group.setTitle(self.tr("Group Styles"))
        self.group_styles_group.setToolTip(
            self.tr(
                "Styles that apply to all blocks in a specific group\n"
                "Group styles override global styles"
            )
        )
        self.group_row_label.setText(self.tr("Group:"))
        self.group_color_row_label.setText(self.tr("Color:"))
        self.group_font_row_label.setText(self.tr("Font:"))
        self.group_size_row_label.setText(self.tr("Size:"))
        self.group_position_row_label.setText(self.tr("Position:"))
        self.group_stroke_color_row_label.setText(self.tr("Border color:"))
        self.group_stroke_width_row_label.setText(self.tr("Border size:"))
        self.group_font_button.setText(self.tr("Select Font"))

        # Block info group
        self.block_info_group.setTitle(self.tr("Block Information"))
        self.block_id_row_label.setText(self.tr("ID:"))
        self.block_text_row_label.setText(self.tr("Text:"))
        self.block_start_row_label.setText(self.tr("Start:"))
        self.block_end_row_label.setText(self.tr("End:"))
        self.block_duration_row_label.setText(self.tr("Duration:"))
        self.block_group_row_label.setText(self.tr("Group:"))
        self.style_source_row_label.setText(self.tr("Style source:"))

        # Style preview group
        self.style_preview_group.setTitle(self.tr("Style Preview"))
        self.preview_info.setText(
            self.tr("Styles are applied in real-time to the selected block")
        )

        # Style controls group
        self.style_controls_group.setTitle(self.tr("Styles"))
        self.color_row_label.setText(self.tr("Color:"))
        self.font_row_label.setText(self.tr("Font:"))
        self.size_row_label.setText(self.tr("Size:"))
        self.position_row_label.setText(self.tr("Position:"))
        self.stroke_color_row_label.setText(self.tr("Border color:"))
        self.stroke_width_row_label.setText(self.tr("Border size:"))
        self.font_button.setText(self.tr("Select Font"))

        # Effects group
        self.effects_group.setTitle(self.tr("Effects"))
        self.fade_in_row_label.setText(self.tr("Fade In:"))
        self.fade_in_duration_label.setText(self.tr("Duration:"))
        self.fade_out_row_label.setText(self.tr("Fade Out:"))
        self.fade_out_duration_label.setText(self.tr("Duration:"))
        self.slide_row_label.setText(self.tr("Slide:"))
        self.slide_direction_label.setText(self.tr("Direction:"))
        self.slide_duration_label.setText(self.tr("Duration:"))
        self.highlight_row_label.setText(self.tr("Highlight:"))
        self.highlight_color_label.setText(self.tr("Color:"))

        # Group assignment group
        self.group_assignment_group.setTitle(self.tr("Group Assignment"))
        self.group_assignment_label.setText(self.tr("Group:"))
        self.new_group_input.setPlaceholderText(self.tr("New group name"))
        self.create_group_button.setText(self.tr("Create Group"))
        self.apply_group_button.setText(self.tr("Apply Group"))
        self.remove_group_button.setText(self.tr("Remove Group"))
        self.apply_group_style_button.setText(self.tr("Apply group style"))
        self.sync_with_group_button.setText(self.tr("Sync with group"))

        # Update combo boxes
        self._update_position_combos()
        self._update_slide_direction_combo()
        self._update_style_mode_combo()
        self._update_checkboxes()

    def _update_position_combos(self):
        """Update position combo box items."""
        # Position options
        position_options = [
            self.tr("Top"),
            self.tr("Center"),
            self.tr("Bottom"),
            self.tr("Custom"),
        ]

        # Update items
        self.global_position_combo.blockSignals(True)
        self.global_position_combo.clear()
        self.global_position_combo.addItems(position_options)
        self.global_position_combo.blockSignals(False)

        self.group_position_combo.blockSignals(True)
        self.group_position_combo.clear()
        self.group_position_combo.addItems(position_options)
        self.group_position_combo.blockSignals(False)

        self.position_combo.blockSignals(True)
        self.position_combo.clear()
        self.position_combo.addItems(position_options)
        self.position_combo.blockSignals(False)

    def _update_slide_direction_combo(self):
        """Update slide direction combo box items."""
        self.slide_direction.blockSignals(True)
        self.slide_direction.clear()
        self.slide_direction.addItems(
            [self.tr("Left"), self.tr("Right"), self.tr("Top"), self.tr("Bottom")]
        )
        self.slide_direction.blockSignals(False)

    def _update_style_mode_combo(self):
        """Update style mode combo box items."""
        self.style_mode_combo.blockSignals(True)
        self.style_mode_combo.clear()
        self.style_mode_combo.addItems(
            [self.tr("Global"), self.tr("Group"), self.tr("Individual")]
        )
        if self._current_block:
            self._update_style_mode_selection()
        self.style_mode_combo.blockSignals(False)

    def _update_checkboxes(self):
        """Update checkbox labels."""
        self.fade_in_checkbox.setText(self.tr("Enable"))
        self.fade_out_checkbox.setText(self.tr("Enable"))
        self.slide_checkbox.setText(self.tr("Enable"))
        self.highlight_checkbox.setText(self.tr("Enable"))

    def _setup_ui(self):
        """Set up the UI."""
        main_layout = QVBoxLayout()
        main_layout.setContentsMargins(10, 10, 10, 10)
        self.setLayout(main_layout)

        # Title label
        self.title_label = QLabel(self.tr("Style Panel"))
        self.title_label.setProperty("heading", True)
        self.title_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.title_label.setToolTip(
            self.tr(
                "Configure visual styles for subtitles\n"
                "- Global Styles: apply to entire project\n"
                "- Group Styles: apply to grouped blocks\n"
                "- Individual Styles: apply to specific block"
            )
        )
        main_layout.addWidget(self.title_label)

        # Mode selection buttons (Global, Grupal, Individual)
        mode_buttons_layout = QHBoxLayout()
        mode_buttons_layout.setSpacing(5)

        # Global button
        self.global_mode_button = QPushButton(self.tr("Global"))
        self.global_mode_button.setCheckable(True)
        self.global_mode_button.setChecked(True)  # Default selected
        self.global_mode_button.clicked.connect(
            lambda: self._on_mode_button_clicked("global")
        )
        mode_buttons_layout.addWidget(self.global_mode_button)

        # Group button
        self.group_mode_button = QPushButton(self.tr("Group mode"))
        self.group_mode_button.setCheckable(True)
        self.group_mode_button.clicked.connect(
            lambda: self._on_mode_button_clicked("group")
        )
        mode_buttons_layout.addWidget(self.group_mode_button)

        # Individual button
        self.individual_mode_button = QPushButton(self.tr("Individual"))
        self.individual_mode_button.setCheckable(True)
        self.individual_mode_button.setEnabled(
            False
        )  # Disabled until block is selected
        self.individual_mode_button.clicked.connect(
            lambda: self._on_mode_button_clicked("individual")
        )
        mode_buttons_layout.addWidget(self.individual_mode_button)

        mode_buttons_layout.addStretch()
        main_layout.addLayout(mode_buttons_layout)

        # Current mode (default: global)
        self._current_mode = "global"

        # Add separator
        separator = QFrame()
        separator.setFrameShape(QFrame.Shape.HLine)
        separator.setFrameShadow(QFrame.Shadow.Sunken)
        main_layout.addWidget(separator)

        # Create scroll area for the content
        scroll_area = QScrollArea()
        scroll_area.setWidgetResizable(True)
        scroll_area.setFrameShape(QFrame.Shape.NoFrame)
        main_layout.addWidget(scroll_area)

        # Content widget inside scroll area
        content_widget = QWidget()
        content_layout = QVBoxLayout()
        content_layout.setContentsMargins(5, 5, 5, 5)
        content_widget.setLayout(content_layout)
        scroll_area.setWidget(content_widget)

        # Global styles editor
        self.global_styles_group = QGroupBox(self.tr("Global Styles (Project)"))
        self.global_styles_group.setToolTip(
            self.tr("Styles that apply to all blocks by default")
        )
        global_styles_layout = QFormLayout()
        self.global_styles_group.setLayout(global_styles_layout)

        global_color_layout = QHBoxLayout()
        self.global_color_button = QPushButton()
        self.global_color_button.setFixedSize(60, 30)
        from src.utils.theme import get_color

        self.global_color_button.setStyleSheet(
            f"background-color: white; border: 1px solid {get_color('border')};"
        )
        self.global_color_button.setToolTip(self.tr("Select text color"))
        self.global_color_button.clicked.connect(self._on_global_color_clicked)
        global_color_layout.addWidget(self.global_color_button)
        global_color_layout.addStretch()
        self.global_color_label = QLabel(self.tr("Color:"))
        global_styles_layout.addRow(self.global_color_label, global_color_layout)

        # Global stroke/border color
        global_stroke_color_layout = QHBoxLayout()
        self.global_stroke_color_button = QPushButton()
        self.global_stroke_color_button.setFixedSize(60, 30)
        self.global_stroke_color_button.setStyleSheet(
            f"background-color: black; border: 1px solid {get_color('border')};"
        )
        self.global_stroke_color_button.setToolTip(self.tr("Select border color"))
        self.global_stroke_color_button.clicked.connect(
            self._on_global_stroke_color_clicked
        )
        global_stroke_color_layout.addWidget(self.global_stroke_color_button)
        global_stroke_color_layout.addStretch()
        self.global_stroke_color_label = QLabel(self.tr("Border color:"))
        global_styles_layout.addRow(
            self.global_stroke_color_label, global_stroke_color_layout
        )

        # Global stroke/border width
        self.global_stroke_width_spinbox = QSpinBox()
        self.global_stroke_width_spinbox.setMinimum(0)
        self.global_stroke_width_spinbox.setMaximum(20)
        self.global_stroke_width_spinbox.setValue(2)
        self.global_stroke_width_spinbox.setSuffix(" px")
        self.global_stroke_width_spinbox.setToolTip(self.tr("Border size in pixels"))
        self.global_stroke_width_spinbox.valueChanged.connect(
            self._on_global_stroke_width_changed
        )
        self.global_stroke_width_label = QLabel(self.tr("Border size:"))
        global_styles_layout.addRow(
            self.global_stroke_width_label, self.global_stroke_width_spinbox
        )

        global_font_layout = QHBoxLayout()
        self.global_font_label = QLabel(self.tr("Undefined"))
        self.global_font_button = QPushButton(self.tr("Select Font"))
        self.global_font_button.setToolTip(self.tr("Select text font"))
        self.global_font_button.clicked.connect(self._on_global_font_clicked)
        global_font_layout.addWidget(self.global_font_label)
        global_font_layout.addWidget(self.global_font_button)
        self.global_font_row_label = QLabel(self.tr("Font:"))
        global_styles_layout.addRow(self.global_font_row_label, global_font_layout)

        self.global_font_size_spinbox = QSpinBox()
        self.global_font_size_spinbox.setMinimum(8)
        self.global_font_size_spinbox.setMaximum(200)
        self.global_font_size_spinbox.setValue(48)
        self.global_font_size_spinbox.setSuffix(" pt")
        self.global_font_size_spinbox.setToolTip(self.tr("Font size in points"))
        self.global_font_size_spinbox.valueChanged.connect(
            self._on_global_font_size_changed
        )
        self.global_size_label = QLabel(self.tr("Size:"))
        global_styles_layout.addRow(
            self.global_size_label, self.global_font_size_spinbox
        )

        # Global position control
        global_position_container = QVBoxLayout()

        self.global_position_combo = QComboBox()
        self.global_position_combo.addItems(
            [self.tr("Top"), self.tr("Center"), self.tr("Bottom"), self.tr("Custom")]
        )
        self.global_position_combo.setToolTip(self.tr("Subtitle position in video"))
        self.global_position_combo.currentTextChanged.connect(
            self._on_global_position_changed
        )
        global_position_container.addWidget(self.global_position_combo)

        # Custom position percentage control (initially hidden)
        global_custom_position_layout = QHBoxLayout()

        # Horizontal position
        self.global_position_horizontal_label = QLabel(self.tr("Horizontal:"))
        self.global_position_horizontal_spinbox = QSpinBox()
        self.global_position_horizontal_spinbox.setMinimum(0)
        self.global_position_horizontal_spinbox.setMaximum(100)
        self.global_position_horizontal_spinbox.setValue(50)
        self.global_position_horizontal_spinbox.setSuffix("%")
        self.global_position_horizontal_spinbox.setToolTip(
            self.tr("0% = left, 50% = center, 100% = right")
        )
        self.global_position_horizontal_spinbox.valueChanged.connect(
            self._on_global_position_percentage_changed
        )
        global_custom_position_layout.addWidget(self.global_position_horizontal_label)
        global_custom_position_layout.addWidget(self.global_position_horizontal_spinbox)

        # Vertical position
        self.global_position_vertical_label = QLabel(self.tr("Vertical:"))
        self.global_position_vertical_spinbox = QSpinBox()
        self.global_position_vertical_spinbox.setMinimum(0)
        self.global_position_vertical_spinbox.setMaximum(100)
        self.global_position_vertical_spinbox.setValue(50)
        self.global_position_vertical_spinbox.setSuffix("%")
        self.global_position_vertical_spinbox.setToolTip(
            self.tr("0% = top, 50% = center, 100% = bottom")
        )
        self.global_position_vertical_spinbox.valueChanged.connect(
            self._on_global_position_percentage_changed
        )
        global_custom_position_layout.addWidget(self.global_position_vertical_label)
        global_custom_position_layout.addWidget(self.global_position_vertical_spinbox)
        global_custom_position_layout.addStretch()

        self.global_custom_position_widget = QWidget()
        self.global_custom_position_widget.setLayout(global_custom_position_layout)
        self.global_custom_position_widget.setVisible(False)  # Hidden by default
        global_position_container.addWidget(self.global_custom_position_widget)

        logger.debug("✅ [StylePanel] Global custom_position_widget created")

        self.global_position_label = QLabel(self.tr("Position:"))
        global_styles_layout.addRow(
            self.global_position_label, global_position_container
        )

        content_layout.addWidget(self.global_styles_group)

        # Group styles editor (shown when groups exist)
        self.group_styles_group = QGroupBox(self.tr("Group Styles"))
        self.group_styles_group.setToolTip(
            self.tr(
                "Styles that apply to all blocks in a specific group\n"
                "Group styles override global styles"
            )
        )
        group_styles_layout = QFormLayout()
        self.group_styles_group.setLayout(group_styles_layout)

        self.group_styles_combo = QComboBox()
        self.group_styles_combo.setToolTip(self.tr("Select group to edit its styles"))
        self.group_styles_combo.currentTextChanged.connect(
            self._on_group_styles_selected
        )
        self.group_blocks_count_label = QLabel(self.tr("0 blocks"))
        group_header_layout = QHBoxLayout()
        group_header_layout.addWidget(self.group_styles_combo)
        group_header_layout.addWidget(self.group_blocks_count_label)
        group_header_layout.addStretch()
        self.group_row_label = QLabel(self.tr("Group:"))
        group_styles_layout.addRow(self.group_row_label, group_header_layout)

        # Group style controls (subset mirrors block controls)
        group_color_layout = QHBoxLayout()
        self.group_color_button = QPushButton()
        self.group_color_button.setFixedSize(60, 30)
        self.group_color_button.setStyleSheet(
            f"background-color: white; border: 1px solid {get_color('border')};"
        )
        self.group_color_button.clicked.connect(self._on_group_color_clicked)
        group_color_layout.addWidget(self.group_color_button)
        group_color_layout.addStretch()
        self.group_color_row_label = QLabel(self.tr("Color:"))
        group_styles_layout.addRow(self.group_color_row_label, group_color_layout)

        # Group stroke/border color
        group_stroke_color_layout = QHBoxLayout()
        self.group_stroke_color_button = QPushButton()
        self.group_stroke_color_button.setFixedSize(60, 30)
        self.group_stroke_color_button.setStyleSheet(
            f"background-color: black; border: 1px solid {get_color('border')};"
        )
        self.group_stroke_color_button.setToolTip(self.tr("Select border color"))
        self.group_stroke_color_button.clicked.connect(
            self._on_group_stroke_color_clicked
        )
        group_stroke_color_layout.addWidget(self.group_stroke_color_button)
        group_stroke_color_layout.addStretch()
        self.group_stroke_color_row_label = QLabel(self.tr("Border color:"))
        group_styles_layout.addRow(
            self.group_stroke_color_row_label, group_stroke_color_layout
        )

        # Group stroke/border width
        self.group_stroke_width_spinbox = QSpinBox()
        self.group_stroke_width_spinbox.setMinimum(0)
        self.group_stroke_width_spinbox.setMaximum(20)
        self.group_stroke_width_spinbox.setValue(2)
        self.group_stroke_width_spinbox.setSuffix(" px")
        self.group_stroke_width_spinbox.setToolTip(self.tr("Border size in pixels"))
        self.group_stroke_width_spinbox.valueChanged.connect(
            self._on_group_stroke_width_changed
        )
        self.group_stroke_width_row_label = QLabel(self.tr("Border size:"))
        group_styles_layout.addRow(
            self.group_stroke_width_row_label, self.group_stroke_width_spinbox
        )

        group_font_layout = QHBoxLayout()
        self.group_font_label = QLabel(self.tr("Undefined"))
        self.group_font_button = QPushButton(self.tr("Select Font"))
        self.group_font_button.clicked.connect(self._on_group_font_clicked)
        group_font_layout.addWidget(self.group_font_label)
        group_font_layout.addWidget(self.group_font_button)
        self.group_font_row_label = QLabel(self.tr("Font:"))
        group_styles_layout.addRow(self.group_font_row_label, group_font_layout)

        self.group_font_size_spinbox = QSpinBox()
        self.group_font_size_spinbox.setMinimum(8)
        self.group_font_size_spinbox.setMaximum(200)
        self.group_font_size_spinbox.setValue(48)
        self.group_font_size_spinbox.setSuffix(" pt")
        self.group_font_size_spinbox.valueChanged.connect(
            self._on_group_font_size_changed
        )
        self.group_size_row_label = QLabel(self.tr("Size:"))
        group_styles_layout.addRow(
            self.group_size_row_label, self.group_font_size_spinbox
        )

        # Group position control
        group_position_container = QVBoxLayout()

        self.group_position_combo = QComboBox()
        self.group_position_combo.addItems(
            [self.tr("Top"), self.tr("Center"), self.tr("Bottom"), self.tr("Custom")]
        )
        self.group_position_combo.currentTextChanged.connect(
            self._on_group_position_changed
        )
        group_position_container.addWidget(self.group_position_combo)

        # Custom position percentage control (initially hidden)
        group_custom_position_layout = QHBoxLayout()

        # Horizontal position
        self.group_position_horizontal_label = QLabel(self.tr("Horizontal:"))
        self.group_position_horizontal_spinbox = QSpinBox()
        self.group_position_horizontal_spinbox.setMinimum(0)
        self.group_position_horizontal_spinbox.setMaximum(100)
        self.group_position_horizontal_spinbox.setValue(50)
        self.group_position_horizontal_spinbox.setSuffix("%")
        self.group_position_horizontal_spinbox.setToolTip(
            self.tr("0% = left, 50% = center, 100% = right")
        )
        self.group_position_horizontal_spinbox.valueChanged.connect(
            self._on_group_position_percentage_changed
        )
        group_custom_position_layout.addWidget(self.group_position_horizontal_label)
        group_custom_position_layout.addWidget(self.group_position_horizontal_spinbox)

        # Vertical position
        self.group_position_vertical_label = QLabel(self.tr("Vertical:"))
        self.group_position_vertical_spinbox = QSpinBox()
        self.group_position_vertical_spinbox.setMinimum(0)
        self.group_position_vertical_spinbox.setMaximum(100)
        self.group_position_vertical_spinbox.setValue(50)
        self.group_position_vertical_spinbox.setSuffix("%")
        self.group_position_vertical_spinbox.setToolTip(
            self.tr("0% = top, 50% = center, 100% = bottom")
        )
        self.group_position_vertical_spinbox.valueChanged.connect(
            self._on_group_position_percentage_changed
        )
        group_custom_position_layout.addWidget(self.group_position_vertical_label)
        group_custom_position_layout.addWidget(self.group_position_vertical_spinbox)
        group_custom_position_layout.addStretch()

        self.group_custom_position_widget = QWidget()
        self.group_custom_position_widget.setLayout(group_custom_position_layout)
        self.group_custom_position_widget.setVisible(False)  # Hidden by default
        group_position_container.addWidget(self.group_custom_position_widget)

        logger.debug("✅ [StylePanel] Group custom_position_widget created")

        self.group_position_row_label = QLabel(self.tr("Position:"))
        group_styles_layout.addRow(
            self.group_position_row_label, group_position_container
        )

        content_layout.addWidget(self.group_styles_group)

        # No selection message (shown when no block is selected)
        self.no_selection_label = QLabel(
            self.tr("Select a block on the timeline\nto edit its styles")
        )
        self.no_selection_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        from src.utils.theme import get_color

        self.no_selection_label.setStyleSheet(
            f"color: {get_color('text_tertiary')}; padding: 20px;"
        )
        content_layout.addWidget(self.no_selection_label)

        # Block info group (shown when a block is selected)
        self.block_info_group = QGroupBox(self.tr("Block Information"))
        block_info_layout = QFormLayout()
        self.block_info_group.setLayout(block_info_layout)
        content_layout.addWidget(self.block_info_group)

        # Block info labels
        self.block_id_label = QLabel("-")
        self.block_text_label = QLabel("-")
        self.block_text_label.setWordWrap(True)
        self.block_start_label = QLabel("-")
        self.block_end_label = QLabel("-")
        self.block_duration_label = QLabel("-")
        self.block_group_label = QLabel("-")

        self.block_id_row_label = QLabel(self.tr("ID:"))
        self.block_text_row_label = QLabel(self.tr("Text:"))
        self.block_start_row_label = QLabel(self.tr("Start:"))
        self.block_end_row_label = QLabel(self.tr("End:"))
        self.block_duration_row_label = QLabel(self.tr("Duration:"))
        self.block_group_row_label = QLabel(self.tr("Group:"))

        block_info_layout.addRow(self.block_id_row_label, self.block_id_label)
        block_info_layout.addRow(self.block_text_row_label, self.block_text_label)
        block_info_layout.addRow(self.block_start_row_label, self.block_start_label)
        block_info_layout.addRow(self.block_end_row_label, self.block_end_label)
        block_info_layout.addRow(
            self.block_duration_row_label, self.block_duration_label
        )
        block_info_layout.addRow(self.block_group_row_label, self.block_group_label)

        # Style mode selector (global/group/individual)
        self.style_mode_combo = QComboBox()
        self.style_mode_combo.addItems(
            [self.tr("Global"), self.tr("Group"), self.tr("Individual")]
        )
        self.style_mode_combo.currentTextChanged.connect(self._on_style_mode_changed)
        self.style_source_row_label = QLabel(self.tr("Style source:"))
        block_info_layout.addRow(self.style_source_row_label, self.style_mode_combo)

        # Style preview group
        self.style_preview_group = QGroupBox(self.tr("Style Preview"))
        preview_layout = QVBoxLayout()
        self.style_preview_group.setLayout(preview_layout)

        # Preview label with styled text
        self.preview_label = QLabel(self.tr("Sample text"))
        self.preview_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.preview_label.setMinimumHeight(60)
        self.preview_label.setWordWrap(True)
        self.preview_label.setStyleSheet(
            "QLabel { "
            "background-color: #000000; "
            "padding: 10px; "
            "border: 1px solid #555555; "
            "border-radius: 5px; "
            "}"
        )
        preview_layout.addWidget(self.preview_label)

        # Info text
        self.preview_info = QLabel(
            self.tr("Styles are applied in real-time to the selected block")
        )
        from src.utils.theme import get_color

        self.preview_info.setStyleSheet(
            f"color: {get_color('text_tertiary')}; font-size: 10pt; font-style: italic;"
        )
        self.preview_info.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.preview_info.setWordWrap(True)
        preview_layout.addWidget(self.preview_info)

        content_layout.addWidget(self.style_preview_group)

        # Style controls group
        self.style_controls_group = QGroupBox(self.tr("Styles"))
        style_controls_layout = QFormLayout()
        self.style_controls_group.setLayout(style_controls_layout)

        # Text color control
        color_layout = QHBoxLayout()
        self.color_button = QPushButton()
        self.color_button.setFixedSize(60, 30)
        from src.utils.theme import get_color

        self.color_button.setStyleSheet(
            f"background-color: white; border: 1px solid {get_color('border')};"
        )
        self.color_button.clicked.connect(self._on_color_button_clicked)
        color_layout.addWidget(self.color_button)
        color_layout.addStretch()
        self.color_row_label = QLabel(self.tr("Color:"))
        style_controls_layout.addRow(self.color_row_label, color_layout)

        # Stroke/border color control
        stroke_color_layout = QHBoxLayout()
        self.stroke_color_button = QPushButton()
        self.stroke_color_button.setFixedSize(60, 30)
        self.stroke_color_button.setStyleSheet(
            f"background-color: black; border: 1px solid {get_color('border')};"
        )
        self.stroke_color_button.clicked.connect(self._on_stroke_color_button_clicked)
        stroke_color_layout.addWidget(self.stroke_color_button)
        stroke_color_layout.addStretch()
        self.stroke_color_row_label = QLabel(self.tr("Border color:"))
        style_controls_layout.addRow(self.stroke_color_row_label, stroke_color_layout)

        # Stroke/border width control
        self.stroke_width_spinbox = QSpinBox()
        self.stroke_width_spinbox.setMinimum(0)
        self.stroke_width_spinbox.setMaximum(20)
        self.stroke_width_spinbox.setValue(2)
        self.stroke_width_spinbox.setSuffix(" px")
        self.stroke_width_spinbox.valueChanged.connect(self._on_stroke_width_changed)
        self.stroke_width_row_label = QLabel(self.tr("Border size:"))
        style_controls_layout.addRow(self.stroke_width_row_label, self.stroke_width_spinbox)

        # Font control
        font_layout = QHBoxLayout()
        self.font_label = QLabel(self.tr("Undefined"))
        self.font_button = QPushButton(self.tr("Select Font"))
        self.font_button.clicked.connect(self._on_font_button_clicked)
        font_layout.addWidget(self.font_label)
        font_layout.addWidget(self.font_button)
        self.font_row_label = QLabel(self.tr("Font:"))
        style_controls_layout.addRow(self.font_row_label, font_layout)

        # Font size control
        self.font_size_spinbox = QSpinBox()
        self.font_size_spinbox.setMinimum(8)
        self.font_size_spinbox.setMaximum(200)
        self.font_size_spinbox.setValue(48)
        self.font_size_spinbox.setSuffix(" pt")
        self.font_size_spinbox.valueChanged.connect(self._on_font_size_changed)
        self.size_row_label = QLabel(self.tr("Size:"))
        style_controls_layout.addRow(self.size_row_label, self.font_size_spinbox)

        # Position control
        position_container = QVBoxLayout()

        self.position_combo = QComboBox()
        self.position_combo.addItems(
            [self.tr("Top"), self.tr("Center"), self.tr("Bottom"), self.tr("Custom")]
        )
        self.position_combo.currentTextChanged.connect(self._on_position_changed)
        position_container.addWidget(self.position_combo)

        # Custom position percentage control (initially hidden)
        custom_position_layout = QHBoxLayout()

        # Horizontal position
        self.position_horizontal_label = QLabel(self.tr("Horizontal:"))
        self.position_horizontal_spinbox = QSpinBox()
        self.position_horizontal_spinbox.setMinimum(0)
        self.position_horizontal_spinbox.setMaximum(100)
        self.position_horizontal_spinbox.setValue(50)
        self.position_horizontal_spinbox.setSuffix("%")
        self.position_horizontal_spinbox.setToolTip(
            self.tr("0% = left, 50% = center, 100% = right")
        )
        self.position_horizontal_spinbox.valueChanged.connect(
            self._on_position_percentage_changed
        )
        custom_position_layout.addWidget(self.position_horizontal_label)
        custom_position_layout.addWidget(self.position_horizontal_spinbox)

        # Vertical position
        self.position_vertical_label = QLabel(self.tr("Vertical:"))
        self.position_vertical_spinbox = QSpinBox()
        self.position_vertical_spinbox.setMinimum(0)
        self.position_vertical_spinbox.setMaximum(100)
        self.position_vertical_spinbox.setValue(50)
        self.position_vertical_spinbox.setSuffix("%")
        self.position_vertical_spinbox.setToolTip(
            self.tr("0% = top, 50% = center, 100% = bottom")
        )
        self.position_vertical_spinbox.valueChanged.connect(
            self._on_position_percentage_changed
        )
        custom_position_layout.addWidget(self.position_vertical_label)
        custom_position_layout.addWidget(self.position_vertical_spinbox)
        custom_position_layout.addStretch()

        self.custom_position_widget = QWidget()
        self.custom_position_widget.setLayout(custom_position_layout)
        self.custom_position_widget.setVisible(False)  # Hidden by default
        position_container.addWidget(self.custom_position_widget)

        logger.debug("✅ [StylePanel] Individual custom_position_widget created")

        self.position_row_label = QLabel(self.tr("Position:"))
        style_controls_layout.addRow(self.position_row_label, position_container)

        content_layout.addWidget(self.style_controls_group)

        # Effects group
        self.effects_group = QGroupBox(self.tr("Effects"))
        effects_layout = QFormLayout()
        self.effects_group.setLayout(effects_layout)

        # Fade in effect
        fade_in_layout = QHBoxLayout()
        self.fade_in_checkbox = QCheckBox(self.tr("Enable"))
        self.fade_in_checkbox.stateChanged.connect(self._on_fade_in_changed)
        self.fade_in_duration = QDoubleSpinBox()
        self.fade_in_duration.setMinimum(0.1)
        self.fade_in_duration.setMaximum(5.0)
        self.fade_in_duration.setValue(0.5)
        self.fade_in_duration.setSingleStep(0.1)
        self.fade_in_duration.setSuffix(" s")
        self.fade_in_duration.setEnabled(False)
        self.fade_in_duration.valueChanged.connect(self._on_fade_in_duration_changed)
        fade_in_layout.addWidget(self.fade_in_checkbox)
        self.fade_in_duration_label = QLabel(self.tr("Duration:"))
        fade_in_layout.addWidget(self.fade_in_duration_label)
        fade_in_layout.addWidget(self.fade_in_duration)
        fade_in_layout.addStretch()
        self.fade_in_row_label = QLabel(self.tr("Fade In:"))
        effects_layout.addRow(self.fade_in_row_label, fade_in_layout)

        # Fade out effect
        fade_out_layout = QHBoxLayout()
        self.fade_out_checkbox = QCheckBox(self.tr("Enable"))
        self.fade_out_checkbox.stateChanged.connect(self._on_fade_out_changed)
        self.fade_out_duration = QDoubleSpinBox()
        self.fade_out_duration.setMinimum(0.1)
        self.fade_out_duration.setMaximum(5.0)
        self.fade_out_duration.setValue(0.5)
        self.fade_out_duration.setSingleStep(0.1)
        self.fade_out_duration.setSuffix(" s")
        self.fade_out_duration.setEnabled(False)
        self.fade_out_duration.valueChanged.connect(self._on_fade_out_duration_changed)
        fade_out_layout.addWidget(self.fade_out_checkbox)
        self.fade_out_duration_label = QLabel(self.tr("Duration:"))
        fade_out_layout.addWidget(self.fade_out_duration_label)
        fade_out_layout.addWidget(self.fade_out_duration)
        fade_out_layout.addStretch()
        self.fade_out_row_label = QLabel(self.tr("Fade Out:"))
        effects_layout.addRow(self.fade_out_row_label, fade_out_layout)

        # Slide effect
        slide_layout = QHBoxLayout()
        self.slide_checkbox = QCheckBox(self.tr("Enable"))
        self.slide_checkbox.stateChanged.connect(self._on_slide_changed)
        self.slide_direction = QComboBox()
        self.slide_direction.addItems(
            [self.tr("Left"), self.tr("Right"), self.tr("Top"), self.tr("Bottom")]
        )
        self.slide_direction.setEnabled(False)
        self.slide_direction.currentTextChanged.connect(
            self._on_slide_direction_changed
        )
        self.slide_duration = QDoubleSpinBox()
        self.slide_duration.setMinimum(0.1)
        self.slide_duration.setMaximum(5.0)
        self.slide_duration.setValue(0.5)
        self.slide_duration.setSingleStep(0.1)
        self.slide_duration.setSuffix(" s")
        self.slide_duration.setEnabled(False)
        self.slide_duration.valueChanged.connect(self._on_slide_duration_changed)
        slide_layout.addWidget(self.slide_checkbox)
        self.slide_direction_label = QLabel(self.tr("Direction:"))
        slide_layout.addWidget(self.slide_direction_label)
        slide_layout.addWidget(self.slide_direction)
        self.slide_duration_label = QLabel(self.tr("Duration:"))
        slide_layout.addWidget(self.slide_duration_label)
        slide_layout.addWidget(self.slide_duration)
        slide_layout.addStretch()
        self.slide_row_label = QLabel(self.tr("Slide:"))
        effects_layout.addRow(self.slide_row_label, slide_layout)

        # Highlight effect
        highlight_layout = QHBoxLayout()
        self.highlight_checkbox = QCheckBox(self.tr("Enable"))
        self.highlight_checkbox.stateChanged.connect(self._on_highlight_changed)
        self.highlight_color_button = QPushButton()
        self.highlight_color_button.setFixedSize(60, 30)
        from src.utils.theme import get_color

        self.highlight_color_button.setStyleSheet(
            f"background-color: #FFFF00; border: 1px solid {get_color('border')};"
        )
        self.highlight_color_button.setEnabled(False)
        self.highlight_color_button.clicked.connect(self._on_highlight_color_clicked)
        highlight_layout.addWidget(self.highlight_checkbox)
        self.highlight_color_label = QLabel(self.tr("Color:"))
        highlight_layout.addWidget(self.highlight_color_label)
        highlight_layout.addWidget(self.highlight_color_button)
        highlight_layout.addStretch()
        self.highlight_row_label = QLabel(self.tr("Highlight:"))
        effects_layout.addRow(self.highlight_row_label, highlight_layout)

        content_layout.addWidget(self.effects_group)

        # Group assignment
        self.group_assignment_group = QGroupBox(self.tr("Group Assignment"))
        group_assignment_layout = QFormLayout()
        self.group_assignment_group.setLayout(group_assignment_layout)

        # Group selector
        group_selector_layout = QVBoxLayout()

        # ComboBox for selecting group
        self.group_combo = QComboBox()
        self.group_combo.currentTextChanged.connect(self._on_group_combo_changed)
        group_selector_layout.addWidget(self.group_combo)

        # New group name input (hidden by default)
        self.new_group_layout = QHBoxLayout()
        self.new_group_input = QLineEdit()
        self.new_group_input.setPlaceholderText(self.tr("New group name"))
        self.new_group_input.setVisible(False)
        self.create_group_button = QPushButton(self.tr("Create Group"))
        self.create_group_button.setVisible(False)
        self.create_group_button.clicked.connect(self._on_create_group_clicked)
        self.new_group_layout.addWidget(self.new_group_input)
        self.new_group_layout.addWidget(self.create_group_button)
        group_selector_layout.addLayout(self.new_group_layout)

        self.group_assignment_label = QLabel(self.tr("Group:"))
        group_assignment_layout.addRow(
            self.group_assignment_label, group_selector_layout
        )

        # Apply/Remove buttons
        buttons_layout = QHBoxLayout()
        self.apply_group_button = QPushButton(self.tr("Apply Group"))
        self.apply_group_button.clicked.connect(self._on_apply_group_clicked)
        self.remove_group_button = QPushButton(self.tr("Remove Group"))
        self.remove_group_button.clicked.connect(self._on_remove_group_clicked)
        buttons_layout.addWidget(self.apply_group_button)
        buttons_layout.addWidget(self.remove_group_button)
        buttons_layout.addStretch()
        group_assignment_layout.addRow("", buttons_layout)

        # Style synchronization actions
        sync_buttons_layout = QHBoxLayout()
        self.apply_group_style_button = QPushButton(self.tr("Apply group style"))
        self.apply_group_style_button.clicked.connect(
            self._on_apply_group_style_clicked
        )
        self.sync_with_group_button = QPushButton(self.tr("Sync with group"))
        self.sync_with_group_button.clicked.connect(self._on_sync_with_group_clicked)
        sync_buttons_layout.addWidget(self.apply_group_style_button)
        sync_buttons_layout.addWidget(self.sync_with_group_button)
        sync_buttons_layout.addStretch()
        group_assignment_layout.addRow("", sync_buttons_layout)

        content_layout.addWidget(self.group_assignment_group)

        # Add stretch at the end
        content_layout.addStretch()

        # Initially hide block info (no block selected)
        self._update_mode_buttons_style()
        self._update_visibility()

    def _position_preset_to_percentage(self, position: str) -> dict:
        """Convert position preset name to percentage values for x and y.

        Args:
            position: Position preset name ("Top", "Center", "Bottom", etc.)

        Returns:
            Dictionary with 'x' and 'y' percentage values (0-100)
        """
        position_lower = position.lower()

        # All presets center horizontally by default
        x = 50

        if position_lower in ("top", "arriba"):
            y = 15  # 15% from top
        elif position_lower in ("center", "centro"):
            y = 50  # 50% centered
        elif position_lower in ("bottom", "abajo"):
            y = 85  # 85% from top (near bottom)
        else:
            # Default to center if unknown
            y = 50

        return {"x": x, "y": y}

    def _percentage_to_position_preset(self, x: int, y: int) -> str:
        """Convert percentage values to closest position preset name.

        Args:
            x: Horizontal percentage value (0-100)
            y: Vertical percentage value (0-100)

        Returns:
            Position preset name
        """
        # Check if horizontal is centered (40-60%)
        is_centered_horizontally = 40 <= x <= 60

        # Only map to presets if horizontally centered
        if is_centered_horizontally:
            if y <= 25:
                return self.tr("Top")
            elif y >= 75:
                return self.tr("Bottom")
            elif 40 <= y <= 60:
                return self.tr("Center")

        # If not matching any preset or not centered horizontally, it's custom
        return self.tr("Custom")

    def _normalize_position_value(self, position_value) -> dict:
        """Normalize position value to the new format (dict with x and y).

        Args:
            position_value: Can be:
                - dict with 'x' and 'y' keys (new format)
                - int/float (legacy format - vertical only, assumes horizontal centered)
                - str (preset name like "Top", "Center", "Bottom")

        Returns:
            Dictionary with 'x' and 'y' percentage values (0-100)
        """
        if isinstance(position_value, dict):
            # Already in new format
            return {
                "x": int(position_value.get("x", 50)),
                "y": int(position_value.get("y", 50)),
            }
        elif isinstance(position_value, (int, float)):
            # Legacy format - single percentage value for vertical, horizontal centered
            return {"x": 50, "y": int(position_value)}
        else:
            # Preset name - convert to percentages
            return self._position_preset_to_percentage(str(position_value))

    def _update_visibility(self):
        """Update visibility of widgets based on current state."""
        has_block = self._current_block is not None

        self.no_selection_label.setVisible(not has_block and self._has_project)
        if not self._has_project:
            self.global_styles_group.setVisible(False)
            self.group_styles_group.setVisible(False)
            self.block_info_group.setVisible(False)
            self.style_preview_group.setVisible(False)
            self.style_controls_group.setVisible(False)
            self.effects_group.setVisible(False)
            self.group_assignment_group.setVisible(False)
        else:
            # Show/hide sections based on current mode
            if self._current_mode == "global":
                self.global_styles_group.setVisible(True)
                self.group_styles_group.setVisible(False)
                self.block_info_group.setVisible(False)
                self.style_preview_group.setVisible(False)
                self.style_controls_group.setVisible(False)
                self.effects_group.setVisible(False)
                self.group_assignment_group.setVisible(False)
            elif self._current_mode == "group":
                self.global_styles_group.setVisible(False)
                self.group_styles_group.setVisible(True)
                self.block_info_group.setVisible(False)
                self.style_preview_group.setVisible(False)
                self.style_controls_group.setVisible(False)
                self.effects_group.setVisible(False)
                self.group_assignment_group.setVisible(False)
            elif self._current_mode == "individual":
                self.global_styles_group.setVisible(False)
                self.group_styles_group.setVisible(False)
                self.block_info_group.setVisible(has_block)
                self.style_preview_group.setVisible(has_block)
                self.style_controls_group.setVisible(has_block)
                self.effects_group.setVisible(has_block)
                self.group_assignment_group.setVisible(has_block)

        # Show different message if no project
        if not self._has_project:
            self.no_selection_label.setText(self.tr("Open a project to begin"))
            self.no_selection_label.setVisible(True)

    def set_project_state(self, has_project: bool):
        """Update widget state based on project status."""
        self._has_project = has_project
        if not has_project:
            self._current_block = None
            self._blocks_model = None
            self._current_group = None
            self.group_styles_combo.clear()
            self.group_blocks_count_label.setText(self.tr("0 blocks"))
            # Reset to global mode when project is closed
            if self._current_mode != "global":
                self._on_mode_button_clicked("global")
        self._update_visibility()

    def set_blocks_model(self, blocks_model: Optional[LyricsModel]):
        """Set the blocks model for accessing group information."""
        self._blocks_model = blocks_model
        self._load_global_styles()
        self._update_group_list()
        self._update_group_styles_list()

    def set_selected_block(self, block: Optional[LyricBlock]):
        """Update the panel with information from the selected block."""
        self._current_block = block

        # Enable/disable individual button based on block selection
        self.individual_mode_button.setEnabled(block is not None)

        # If individual mode is selected but no block, switch to global
        if self._current_mode == "individual" and block is None:
            self._on_mode_button_clicked("global")

        self._update_visibility()

        if block is None:
            return

        # Update block information
        self.block_id_label.setText(str(block.id))
        self.block_text_label.setText(block.text)

        # Format timing information
        if block.is_positioned():
            self.block_start_label.setText(f"{block.start_time:.3f}s")
            self.block_end_label.setText(f"{block.end_time:.3f}s")
            self.block_duration_label.setText(f"{block.duration():.3f}s")
        else:
            self.block_start_label.setText(self.tr("Not positioned"))
            self.block_end_label.setText(self.tr("Not positioned"))
            self.block_duration_label.setText("-")

        # Show group information
        if block.group:
            self.block_group_label.setText(block.group)
        else:
            self.block_group_label.setText(self.tr("No group"))

        # Load styles from block
        self._load_block_styles()

        # Update group list and selection
        self._update_group_list()
        self._update_group_selection()
        self._update_style_mode_selection()
        self._update_sync_buttons_state()

    def _load_block_styles(self):
        """Load style values from the current block."""
        if not self._current_block:
            return

        styles = self._get_effective_block_styles(self._current_block)

        # Load text color
        color_str = styles.get("text_color", "#FFFFFF")
        color = QColor(color_str)
        from src.utils.theme import get_color

        self.color_button.setStyleSheet(
            f"background-color: {color.name()}; border: 1px solid {get_color('border')};"
        )

        # Load stroke/border
        stroke_color_str = styles.get("stroke_color", "#000000")
        stroke_color = QColor(stroke_color_str)
        self.stroke_color_button.setStyleSheet(
            f"background-color: {stroke_color.name()}; border: 1px solid {get_color('border')};"
        )
        stroke_width = styles.get("stroke_width", 2)
        try:
            stroke_width_int = max(0, int(stroke_width))
        except (ValueError, TypeError):
            stroke_width_int = 2
        self.stroke_width_spinbox.blockSignals(True)
        self.stroke_width_spinbox.setValue(stroke_width_int)
        self.stroke_width_spinbox.blockSignals(False)

        # Load font
        font_family = styles.get("font_family", "Arial")
        font_size = styles.get("font_size", 48)
        self.font_label.setText(font_family)

        # Block signals temporarily to avoid triggering changes
        self.font_size_spinbox.blockSignals(True)
        self.font_size_spinbox.setValue(font_size)
        self.font_size_spinbox.blockSignals(False)

        # Load position (can be dict with x/y, percentage, or preset name)
        position_value = styles.get("position", {"x": 50, "y": 50})

        logger.debug(
            f"📥 [_load_block_styles] Loading position: {position_value} (type: {type(position_value).__name__})"
        )

        # Normalize to dict format
        position = self._normalize_position_value(position_value)
        x_percent = position["x"]
        y_percent = position["y"]

        self.position_combo.blockSignals(True)
        self.position_horizontal_spinbox.blockSignals(True)
        self.position_vertical_spinbox.blockSignals(True)

        # Set spinbox values
        self.position_horizontal_spinbox.setValue(x_percent)
        self.position_vertical_spinbox.setValue(y_percent)

        # Try to match to a preset, otherwise use "Custom"
        preset = self._percentage_to_position_preset(x_percent, y_percent)
        logger.debug(f"   Position ({x_percent}%, {y_percent}%) maps to preset: '{preset}'")
        index = self.position_combo.findText(preset)
        if index >= 0:
            self.position_combo.setCurrentIndex(index)

        # Show custom widget if it's "Custom"
        is_custom = preset == self.tr("Custom")
        self.custom_position_widget.setVisible(is_custom)
        logger.debug(f"   Setting custom_position_widget visible: {is_custom}")

        self.position_combo.blockSignals(False)
        self.position_horizontal_spinbox.blockSignals(False)
        self.position_vertical_spinbox.blockSignals(False)

        # Update preview
        self._update_style_preview()

        # Load effects
        effects = styles.get("effects", {})

        # Load fade in
        fade_in = effects.get("fade_in", {})
        fade_in_enabled = fade_in.get("enabled", False)
        fade_in_duration = fade_in.get("duration", 0.5)
        self.fade_in_checkbox.blockSignals(True)
        self.fade_in_checkbox.setChecked(fade_in_enabled)
        self.fade_in_checkbox.blockSignals(False)
        self.fade_in_duration.blockSignals(True)
        self.fade_in_duration.setValue(fade_in_duration)
        self.fade_in_duration.setEnabled(fade_in_enabled)
        self.fade_in_duration.blockSignals(False)

        # Load fade out
        fade_out = effects.get("fade_out", {})
        fade_out_enabled = fade_out.get("enabled", False)
        fade_out_duration = fade_out.get("duration", 0.5)
        self.fade_out_checkbox.blockSignals(True)
        self.fade_out_checkbox.setChecked(fade_out_enabled)
        self.fade_out_checkbox.blockSignals(False)
        self.fade_out_duration.blockSignals(True)
        self.fade_out_duration.setValue(fade_out_duration)
        self.fade_out_duration.setEnabled(fade_out_enabled)
        self.fade_out_duration.blockSignals(False)

        # Load slide
        slide = effects.get("slide", {})
        slide_enabled = slide.get("enabled", False)
        slide_direction = slide.get("direction", "Izquierda")
        slide_duration = slide.get("duration", 0.5)
        self.slide_checkbox.blockSignals(True)
        self.slide_checkbox.setChecked(slide_enabled)
        self.slide_checkbox.blockSignals(False)
        self.slide_direction.blockSignals(True)
        index = self.slide_direction.findText(slide_direction)
        if index >= 0:
            self.slide_direction.setCurrentIndex(index)
        self.slide_direction.setEnabled(slide_enabled)
        self.slide_direction.blockSignals(False)
        self.slide_duration.blockSignals(True)
        self.slide_duration.setValue(slide_duration)
        self.slide_duration.setEnabled(slide_enabled)
        self.slide_duration.blockSignals(False)

        # Load highlight
        highlight = effects.get("highlight", {})
        highlight_enabled = highlight.get("enabled", False)
        highlight_color = highlight.get("color", "#FFFF00")
        self.highlight_checkbox.blockSignals(True)
        self.highlight_checkbox.setChecked(highlight_enabled)
        self.highlight_checkbox.blockSignals(False)
        self.highlight_color_button.setStyleSheet(
            f"background-color: {highlight_color}; border: 1px solid {get_color('border')};"
        )
        self.highlight_color_button.setEnabled(highlight_enabled)
        self._update_editability()

    def _update_style_preview(self):
        """Update the style preview with current block's styles."""
        if not self._current_block:
            return

        styles = self._get_effective_block_styles(self._current_block)

        # Get style values
        text_color = styles.get("text_color", "#FFFFFF")
        font_family = styles.get("font_family", "Arial")
        font_size = styles.get("font_size", 48)
        position_value = styles.get("position", {"x": 50, "y": 50})

        # Normalize position to get percentages
        position = self._normalize_position_value(position_value)
        x_percent = position["x"]
        y_percent = position["y"]

        # Scale font size for preview (divide by 3 for better fit)
        preview_font_size = max(12, int(font_size / 3))

        # Set preview text
        preview_text = (
            self._current_block.text
            if self._current_block.text
            else self.tr("Sample text")
        )

        # Build style string
        style_parts = [
            f"color: {text_color}",
            f"font-family: '{font_family}'",  # Add quotes around font family
            f"font-size: {preview_font_size}pt",
            "background-color: #000000",
            "padding: 10px",
            "border: 1px solid #555555",
            "border-radius: 5px",
        ]

        # Apply alignment based on position percentages
        # Horizontal alignment
        if x_percent <= 30:
            h_align = Qt.AlignmentFlag.AlignLeft
        elif x_percent >= 70:
            h_align = Qt.AlignmentFlag.AlignRight
        else:
            h_align = Qt.AlignmentFlag.AlignHCenter

        # Vertical alignment
        if y_percent <= 30:
            v_align = Qt.AlignmentFlag.AlignTop
        elif y_percent >= 70:
            v_align = Qt.AlignmentFlag.AlignBottom
        else:
            v_align = Qt.AlignmentFlag.AlignVCenter

        alignment = h_align | v_align

        # Build final stylesheet
        final_stylesheet = "QLabel { " + "; ".join(style_parts) + "; }"

        # Update preview label
        self.preview_label.setText(preview_text)
        self.preview_label.setAlignment(alignment)
        self.preview_label.setStyleSheet(final_stylesheet)

        # Force update
        self.preview_label.update()

    def _get_effective_block_styles(self, block: LyricBlock) -> Dict[str, Any]:
        """Get the effective styles for a block, using the model hierarchy if available."""
        if self._blocks_model and hasattr(self._blocks_model, "resolve_block_styles"):
            return self._blocks_model.resolve_block_styles(block)
        return block.styles or {}

    def _update_style_mode_selection(self):
        """Sync the style mode ComboBox from the current block."""
        if not self._current_block:
            return
        mode = (self._current_block.style_mode or "global").lower()
        text = self.tr("Global")
        if mode == "group":
            text = self.tr("Group")
        elif mode == "individual":
            text = self.tr("Individual")
        self.style_mode_combo.blockSignals(True)
        idx = self.style_mode_combo.findText(text)
        if idx >= 0:
            self.style_mode_combo.setCurrentIndex(idx)
        self.style_mode_combo.blockSignals(False)

    def _on_style_mode_changed(self, text: str):
        """Handle user changing the style source for the selected block."""
        if not self._current_block:
            return

        desired = "global"
        if text == self.tr("Group"):
            desired = "group"
        elif text == self.tr("Individual"):
            desired = "individual"

        # If user selects "Group" but the block has no group, fallback to global
        if desired == "group" and not self._current_block.group:
            desired = "global"
            self.style_mode_combo.blockSignals(True)
            self.style_mode_combo.setCurrentText(self.tr("Global"))
            self.style_mode_combo.blockSignals(False)

        self._current_block.style_mode = desired
        self._load_block_styles()
        self._update_style_preview()
        self._update_sync_buttons_state()
        self.style_changed.emit(self._current_block.id)

    def _update_editability(self):
        """Enable editing controls only when block mode is Individual."""
        if not self._current_block:
            return
        editable = (self._current_block.style_mode or "global").lower() == "individual"

        # Base style controls
        self.color_button.setEnabled(editable)
        self.stroke_color_button.setEnabled(editable)
        self.font_button.setEnabled(editable)
        self.font_size_spinbox.setEnabled(editable)
        self.position_combo.setEnabled(editable)
        self.stroke_width_spinbox.setEnabled(editable)

        # Effects controls
        self.fade_in_checkbox.setEnabled(editable)
        self.fade_in_duration.setEnabled(editable and self.fade_in_checkbox.isChecked())
        self.fade_out_checkbox.setEnabled(editable)
        self.fade_out_duration.setEnabled(
            editable and self.fade_out_checkbox.isChecked()
        )
        self.slide_checkbox.setEnabled(editable)
        self.slide_direction.setEnabled(editable and self.slide_checkbox.isChecked())
        self.slide_duration.setEnabled(editable and self.slide_checkbox.isChecked())
        self.highlight_checkbox.setEnabled(editable)
        self.highlight_color_button.setEnabled(
            editable and self.highlight_checkbox.isChecked()
        )

    def _on_color_button_clicked(self):
        """Handle color button click."""
        if not self._current_block:
            return
        if (self._current_block.style_mode or "global").lower() != "individual":
            return

        # Get current color
        current_color_str = self._current_block.styles.get("text_color", "#FFFFFF")
        current_color = QColor(current_color_str)

        # Open color dialog
        color = QColorDialog.getColor(current_color, self, self.tr("Select Text Color"))

        if color.isValid():
            # Update button color
            from src.utils.theme import get_color

            self.color_button.setStyleSheet(
                f"background-color: {color.name()}; border: 1px solid {get_color('border')};"
            )
            # Save to block
            self._current_block.styles["text_color"] = color.name()
            # Update preview
            self._update_style_preview()
            # Emit signal
            self.style_changed.emit(self._current_block.id)

    def _on_stroke_color_button_clicked(self):
        """Handle border (stroke) color button click."""
        if not self._current_block:
            return
        if (self._current_block.style_mode or "global").lower() != "individual":
            return

        current_color_str = self._current_block.styles.get("stroke_color", "#000000")
        current_color = QColor(current_color_str)
        color = QColorDialog.getColor(
            current_color, self, self.tr("Select Border Color")
        )
        if color.isValid():
            self.stroke_color_button.setStyleSheet(
                f"background-color: {color.name()}; border: 1px solid {get_color('border')};"
            )
            self._current_block.styles["stroke_color"] = color.name()
            self._update_style_preview()
            self.style_changed.emit(self._current_block.id)

    def _on_stroke_width_changed(self, value: int):
        """Handle border (stroke) width change."""
        if not self._current_block:
            return
        if (self._current_block.style_mode or "global").lower() != "individual":
            return
        self._current_block.styles["stroke_width"] = max(0, int(value))
        self.style_changed.emit(self._current_block.id)

    def _on_font_button_clicked(self):
        """Handle font button click."""
        if not self._current_block:
            return
        if (self._current_block.style_mode or "global").lower() != "individual":
            return

        # Get current font
        font_family = self._current_block.styles.get("font_family", "Arial")
        font_size = self._current_block.styles.get("font_size", 48)
        current_font = QFont(font_family, font_size)

        # Open font dialog (PyQt6 returns (font, ok))
        font, ok = QFontDialog.getFont(current_font, self, self.tr("Select Font"))

        if ok:
            # Update font label
            self.font_label.setText(font.family())
            # Update font size spinbox
            self.font_size_spinbox.blockSignals(True)
            self.font_size_spinbox.setValue(font.pointSize())
            self.font_size_spinbox.blockSignals(False)
            # Save to block
            self._current_block.styles["font_family"] = font.family()
            self._current_block.styles["font_size"] = font.pointSize()
            # Update preview
            self._update_style_preview()
            # Emit signal
            self.style_changed.emit(self._current_block.id)

    def _on_font_size_changed(self, value: int):
        """Handle font size change."""
        if not self._current_block:
            return
        if (self._current_block.style_mode or "global").lower() != "individual":
            return

        # Save to block
        self._current_block.styles["font_size"] = value
        # Update preview
        self._update_style_preview()
        # Emit signal
        self.style_changed.emit(self._current_block.id)

    def _on_position_changed(self, position: str):
        """Handle position change."""
        if not self._current_block:
            return
        if (self._current_block.style_mode or "global").lower() != "individual":
            return

        # Show/hide custom percentage widget
        is_custom = position == self.tr("Custom")
        logger.debug(
            f"🔧 [StylePanel] Position changed to: '{position}', is_custom={is_custom}"
        )
        self.custom_position_widget.setVisible(is_custom)
        logger.debug(
            f"   custom_position_widget visible: {self.custom_position_widget.isVisible()}"
        )

        # Convert preset to percentages or use custom
        if not is_custom:
            pos_dict = self._position_preset_to_percentage(position)
            logger.debug(
                f"   Preset '{position}' converted to x={pos_dict['x']}%, y={pos_dict['y']}%"
            )
            self.position_horizontal_spinbox.blockSignals(True)
            self.position_vertical_spinbox.blockSignals(True)
            self.position_horizontal_spinbox.setValue(pos_dict["x"])
            self.position_vertical_spinbox.setValue(pos_dict["y"])
            self.position_horizontal_spinbox.blockSignals(False)
            self.position_vertical_spinbox.blockSignals(False)
            # Save as dict
            self._current_block.styles["position"] = pos_dict
        else:
            # Use current spinbox values
            x = self.position_horizontal_spinbox.value()
            y = self.position_vertical_spinbox.value()
            logger.debug(f"   Using custom percentages: x={x}%, y={y}%")
            self._current_block.styles["position"] = {"x": x, "y": y}

        # Update preview
        self._update_style_preview()
        # Emit signal
        self.style_changed.emit(self._current_block.id)

    def _on_position_percentage_changed(self, value: int):
        """Handle custom position percentage change (horizontal or vertical)."""
        if not self._current_block:
            return
        if (self._current_block.style_mode or "global").lower() != "individual":
            return
        if self.position_combo.currentText() != self.tr("Custom"):
            return

        # Save both percentages as dict
        x = self.position_horizontal_spinbox.value()
        y = self.position_vertical_spinbox.value()
        self._current_block.styles["position"] = {"x": x, "y": y}
        # Update preview
        self._update_style_preview()
        # Emit signal
        self.style_changed.emit(self._current_block.id)

    def _on_fade_in_changed(self, state: int):
        """Handle fade in checkbox change."""
        if not self._current_block:
            return
        if (self._current_block.style_mode or "global").lower() != "individual":
            return

        enabled = state == Qt.CheckState.Checked.value
        self.fade_in_duration.setEnabled(enabled)

        # Initialize effects dict if needed
        if "effects" not in self._current_block.styles:
            self._current_block.styles["effects"] = {}
        if "fade_in" not in self._current_block.styles["effects"]:
            self._current_block.styles["effects"]["fade_in"] = {}

        # Save to block
        self._current_block.styles["effects"]["fade_in"]["enabled"] = enabled
        self._current_block.styles["effects"]["fade_in"]["duration"] = (
            self.fade_in_duration.value()
        )
        # Emit signal
        self.style_changed.emit(self._current_block.id)

    def _on_fade_in_duration_changed(self, value: float):
        """Handle fade in duration change."""
        if not self._current_block:
            return
        if (self._current_block.style_mode or "global").lower() != "individual":
            return

        # Initialize effects dict if needed
        if "effects" not in self._current_block.styles:
            self._current_block.styles["effects"] = {}
        if "fade_in" not in self._current_block.styles["effects"]:
            self._current_block.styles["effects"]["fade_in"] = {}

        # Save to block
        self._current_block.styles["effects"]["fade_in"]["duration"] = value
        # Emit signal
        self.style_changed.emit(self._current_block.id)

    def _on_fade_out_changed(self, state: int):
        """Handle fade out checkbox change."""
        if not self._current_block:
            return
        if (self._current_block.style_mode or "global").lower() != "individual":
            return

        enabled = state == Qt.CheckState.Checked.value
        self.fade_out_duration.setEnabled(enabled)

        # Initialize effects dict if needed
        if "effects" not in self._current_block.styles:
            self._current_block.styles["effects"] = {}
        if "fade_out" not in self._current_block.styles["effects"]:
            self._current_block.styles["effects"]["fade_out"] = {}

        # Save to block
        self._current_block.styles["effects"]["fade_out"]["enabled"] = enabled
        self._current_block.styles["effects"]["fade_out"]["duration"] = (
            self.fade_out_duration.value()
        )
        # Emit signal
        self.style_changed.emit(self._current_block.id)

    def _on_fade_out_duration_changed(self, value: float):
        """Handle fade out duration change."""
        if not self._current_block:
            return
        if (self._current_block.style_mode or "global").lower() != "individual":
            return

        # Initialize effects dict if needed
        if "effects" not in self._current_block.styles:
            self._current_block.styles["effects"] = {}
        if "fade_out" not in self._current_block.styles["effects"]:
            self._current_block.styles["effects"]["fade_out"] = {}

        # Save to block
        self._current_block.styles["effects"]["fade_out"]["duration"] = value
        # Emit signal
        self.style_changed.emit(self._current_block.id)

    def _on_slide_changed(self, state: int):
        """Handle slide checkbox change."""
        if not self._current_block:
            return
        if (self._current_block.style_mode or "global").lower() != "individual":
            return

        enabled = state == Qt.CheckState.Checked.value
        self.slide_direction.setEnabled(enabled)
        self.slide_duration.setEnabled(enabled)

        # Initialize effects dict if needed
        if "effects" not in self._current_block.styles:
            self._current_block.styles["effects"] = {}
        if "slide" not in self._current_block.styles["effects"]:
            self._current_block.styles["effects"]["slide"] = {}

        # Save to block
        self._current_block.styles["effects"]["slide"]["enabled"] = enabled
        self._current_block.styles["effects"]["slide"]["direction"] = (
            self.slide_direction.currentText()
        )
        self._current_block.styles["effects"]["slide"]["duration"] = (
            self.slide_duration.value()
        )
        # Emit signal
        self.style_changed.emit(self._current_block.id)

    def _on_slide_direction_changed(self, direction: str):
        """Handle slide direction change."""
        if not self._current_block:
            return
        if (self._current_block.style_mode or "global").lower() != "individual":
            return

        # Initialize effects dict if needed
        if "effects" not in self._current_block.styles:
            self._current_block.styles["effects"] = {}
        if "slide" not in self._current_block.styles["effects"]:
            self._current_block.styles["effects"]["slide"] = {}

        # Save to block
        self._current_block.styles["effects"]["slide"]["direction"] = direction
        # Emit signal
        self.style_changed.emit(self._current_block.id)

    def _on_slide_duration_changed(self, value: float):
        """Handle slide duration change."""
        if not self._current_block:
            return
        if (self._current_block.style_mode or "global").lower() != "individual":
            return

        # Initialize effects dict if needed
        if "effects" not in self._current_block.styles:
            self._current_block.styles["effects"] = {}
        if "slide" not in self._current_block.styles["effects"]:
            self._current_block.styles["effects"]["slide"] = {}

        # Save to block
        self._current_block.styles["effects"]["slide"]["duration"] = value
        # Emit signal
        self.style_changed.emit(self._current_block.id)

    def _on_highlight_changed(self, state: int):
        """Handle highlight checkbox change."""
        if not self._current_block:
            return
        if (self._current_block.style_mode or "global").lower() != "individual":
            return

        enabled = state == Qt.CheckState.Checked.value
        self.highlight_color_button.setEnabled(enabled)

        # Initialize effects dict if needed
        if "effects" not in self._current_block.styles:
            self._current_block.styles["effects"] = {}
        if "highlight" not in self._current_block.styles["effects"]:
            self._current_block.styles["effects"]["highlight"] = {}

        # Save to block
        self._current_block.styles["effects"]["highlight"]["enabled"] = enabled
        # Get color from button stylesheet
        style = self.highlight_color_button.styleSheet()
        color = "#FFFF00"  # Default
        if "background-color:" in style:
            color = style.split("background-color:")[1].split(";")[0].strip()
        self._current_block.styles["effects"]["highlight"]["color"] = color
        # Emit signal
        self.style_changed.emit(self._current_block.id)

    def _on_highlight_color_clicked(self):
        """Handle highlight color button click."""
        if not self._current_block:
            return
        if (self._current_block.style_mode or "global").lower() != "individual":
            return

        # Get current color
        current_color_str = "#FFFF00"  # Default
        if "effects" in self._current_block.styles:
            if "highlight" in self._current_block.styles["effects"]:
                current_color_str = self._current_block.styles["effects"][
                    "highlight"
                ].get("color", "#FFFF00")
        current_color = QColor(current_color_str)

        # Open color dialog
        color = QColorDialog.getColor(
            current_color, self, self.tr("Select Highlight Color")
        )

        if color.isValid():
            # Update button color
            self.highlight_color_button.setStyleSheet(
                f"background-color: {color.name()}; border: 1px solid {get_color('border')};"
            )

            # Initialize effects dict if needed
            if "effects" not in self._current_block.styles:
                self._current_block.styles["effects"] = {}
            if "highlight" not in self._current_block.styles["effects"]:
                self._current_block.styles["effects"]["highlight"] = {}

            # Save to block
            self._current_block.styles["effects"]["highlight"]["color"] = color.name()
            # Emit signal
            self.style_changed.emit(self._current_block.id)

    def _update_group_list(self):
        """Update the list of available groups in the ComboBox."""
        if not self._blocks_model:
            return

        # Block signals to avoid triggering events
        self.group_combo.blockSignals(True)

        # Save current selection
        current_text = self.group_combo.currentText()

        # Clear and repopulate
        self.group_combo.clear()
        self.group_combo.addItem(self.tr("(No group)"))

        # Add existing groups
        groups = self._blocks_model.get_groups()
        for group in groups:
            self.group_combo.addItem(group)

        # Add "New group" option
        self.group_combo.addItem(self.tr("+ New group"))

        # Restore selection if it still exists
        index = self.group_combo.findText(current_text)
        if index >= 0:
            self.group_combo.setCurrentIndex(index)

        self.group_combo.blockSignals(False)

    def _update_group_styles_list(self):
        """Update group styles selector based on available groups."""
        if not self._blocks_model:
            self.group_styles_combo.clear()
            self._current_group = None
            self.group_styles_group.setVisible(False)
            return

        groups = self._blocks_model.get_groups()
        self.group_styles_combo.blockSignals(True)
        current = self.group_styles_combo.currentText()
        self.group_styles_combo.clear()
        if not groups:
            self.group_styles_combo.addItem(self.tr("(No groups)"))
            self._current_group = None
            self.group_styles_group.setVisible(False)
        else:
            for g in groups:
                self.group_styles_combo.addItem(g)
            # Restore selection
            idx = self.group_styles_combo.findText(current)
            if idx >= 0:
                self.group_styles_combo.setCurrentIndex(idx)
            self.group_styles_group.setVisible(True)
        self.group_styles_combo.blockSignals(False)

        # Load selected group styles
        self._on_group_styles_selected(self.group_styles_combo.currentText())

    def _load_global_styles(self):
        """Load global styles from the model into the global editor controls."""
        if not self._blocks_model:
            self.global_styles_group.setVisible(False)
            return
        self.global_styles_group.setVisible(True)

        styles = getattr(self._blocks_model, "global_styles", {}) or {}

        color_str = styles.get("text_color", "#FFFFFF")
        self.global_color_button.setStyleSheet(
            f"background-color: {QColor(color_str).name()}; border: 1px solid gray;"
        )

        stroke_color_str = styles.get("stroke_color", "#000000")
        self.global_stroke_color_button.setStyleSheet(
            f"background-color: {QColor(stroke_color_str).name()}; border: 1px solid gray;"
        )
        stroke_width = styles.get("stroke_width", 2)
        try:
            stroke_width_int = max(0, int(stroke_width))
        except (ValueError, TypeError):
            stroke_width_int = 2
        self.global_stroke_width_spinbox.blockSignals(True)
        self.global_stroke_width_spinbox.setValue(stroke_width_int)
        self.global_stroke_width_spinbox.blockSignals(False)

        font_family = styles.get("font_family", "Arial")
        font_size = styles.get("font_size", 48)
        self.global_font_label.setText(font_family)

        self.global_font_size_spinbox.blockSignals(True)
        self.global_font_size_spinbox.setValue(font_size)
        self.global_font_size_spinbox.blockSignals(False)

        # Load position (can be dict with x/y, percentage, or preset name)
        position_value = styles.get(
            "position", {"x": 50, "y": 85}
        )  # Default bottom center

        logger.debug(
            f"📥 [_load_global_styles] Loading position: {position_value} (type: {type(position_value).__name__})"
        )

        # Normalize to dict format
        position = self._normalize_position_value(position_value)
        x_percent = position["x"]
        y_percent = position["y"]

        self.global_position_combo.blockSignals(True)
        self.global_position_horizontal_spinbox.blockSignals(True)
        self.global_position_vertical_spinbox.blockSignals(True)

        # Set spinbox values
        self.global_position_horizontal_spinbox.setValue(x_percent)
        self.global_position_vertical_spinbox.setValue(y_percent)

        # Try to match to a preset, otherwise use "Custom"
        preset = self._percentage_to_position_preset(x_percent, y_percent)
        logger.debug(f"   Position ({x_percent}%, {y_percent}%) maps to preset: '{preset}'")
        index = self.global_position_combo.findText(preset)
        if index >= 0:
            self.global_position_combo.setCurrentIndex(index)

        # Show custom widget if it's "Custom"
        is_custom = preset == self.tr("Custom")
        self.global_custom_position_widget.setVisible(is_custom)
        logger.debug(f"   Setting global_custom_position_widget visible: {is_custom}")

        self.global_position_combo.blockSignals(False)
        self.global_position_horizontal_spinbox.blockSignals(False)
        self.global_position_vertical_spinbox.blockSignals(False)

    def _on_global_stroke_color_clicked(self):
        styles = self._get_global_styles_dict()
        if styles is None:
            return
        current_color_str = styles.get("stroke_color", "#000000")
        current_color = QColor(current_color_str)
        color = QColorDialog.getColor(
            current_color, self, self.tr("Select Global Border Color")
        )
        if color.isValid():
            styles["stroke_color"] = color.name()
            self.global_stroke_color_button.setStyleSheet(
                f"background-color: {color.name()}; border: 1px solid {get_color('border')};"
            )
            self.style_changed.emit(-1)
            if self._current_block:
                self._load_block_styles()
                self._update_style_preview()

    def _on_global_stroke_width_changed(self, value: int):
        styles = self._get_global_styles_dict()
        if styles is None:
            return
        styles["stroke_width"] = max(0, int(value))
        self.style_changed.emit(-1)
        if self._current_block:
            self._load_block_styles()
            self._update_style_preview()

    def _get_global_styles_dict(self) -> Optional[Dict[str, Any]]:
        if not self._blocks_model:
            return None
        if not hasattr(self._blocks_model, "global_styles") or not isinstance(
            self._blocks_model.global_styles, dict
        ):
            self._blocks_model.global_styles = {}
        return self._blocks_model.global_styles

    def _on_global_color_clicked(self):
        styles = self._get_global_styles_dict()
        if styles is None:
            return
        current_color_str = styles.get("text_color", "#FFFFFF")
        current_color = QColor(current_color_str)
        color = QColorDialog.getColor(
            current_color, self, self.tr("Select Global Color")
        )
        if color.isValid():
            styles["text_color"] = color.name()
            self.global_color_button.setStyleSheet(
                f"background-color: {color.name()}; border: 1px solid {get_color('border')};"
            )
            self.style_changed.emit(-1)
            if self._current_block:
                self._load_block_styles()
                self._update_style_preview()

    def _on_global_font_clicked(self):
        styles = self._get_global_styles_dict()
        if styles is None:
            return
        font_family = styles.get("font_family", "Arial")
        font_size = styles.get("font_size", 48)
        font, ok = QFontDialog.getFont(
            QFont(font_family, font_size), self, self.tr("Select Global Font")
        )
        if ok:
            styles["font_family"] = font.family()
            styles["font_size"] = font.pointSize()
            self.global_font_label.setText(font.family())
            self.global_font_size_spinbox.blockSignals(True)
            self.global_font_size_spinbox.setValue(font.pointSize())
            self.global_font_size_spinbox.blockSignals(False)
            self.style_changed.emit(-1)
            if self._current_block:
                self._load_block_styles()
                self._update_style_preview()

    def _on_global_font_size_changed(self, value: int):
        styles = self._get_global_styles_dict()
        if styles is None:
            return
        styles["font_size"] = value
        self.style_changed.emit(-1)
        if self._current_block:
            self._load_block_styles()
            self._update_style_preview()

    def _on_global_position_changed(self, position: str):
        styles = self._get_global_styles_dict()
        if styles is None:
            return

        # Show/hide custom percentage widget
        is_custom = position == self.tr("Custom")
        logger.debug(
            f"🌍 [StylePanel-Global] Position changed to: '{position}', is_custom={is_custom}"
        )
        self.global_custom_position_widget.setVisible(is_custom)
        logger.debug(
            f"   global_custom_position_widget visible: {self.global_custom_position_widget.isVisible()}"
        )

        # Convert preset to percentages or use custom
        if not is_custom:
            pos_dict = self._position_preset_to_percentage(position)
            logger.debug(
                f"   Preset '{position}' converted to x={pos_dict['x']}%, y={pos_dict['y']}%"
            )
            self.global_position_horizontal_spinbox.blockSignals(True)
            self.global_position_vertical_spinbox.blockSignals(True)
            self.global_position_horizontal_spinbox.setValue(pos_dict["x"])
            self.global_position_vertical_spinbox.setValue(pos_dict["y"])
            self.global_position_horizontal_spinbox.blockSignals(False)
            self.global_position_vertical_spinbox.blockSignals(False)
            # Save as dict
            styles["position"] = pos_dict
        else:
            # Use current spinbox values
            x = self.global_position_horizontal_spinbox.value()
            y = self.global_position_vertical_spinbox.value()
            logger.debug(f"   Using custom percentages: x={x}%, y={y}%")
            styles["position"] = {"x": x, "y": y}

        self.style_changed.emit(-1)
        if self._current_block:
            self._load_block_styles()
            self._update_style_preview()

    def _on_global_position_percentage_changed(self, value: int):
        """Handle global custom position percentage change (horizontal or vertical)."""
        if self.global_position_combo.currentText() != self.tr("Custom"):
            return

        styles = self._get_global_styles_dict()
        if styles is None:
            return

        # Save both percentages as dict
        x = self.global_position_horizontal_spinbox.value()
        y = self.global_position_vertical_spinbox.value()
        styles["position"] = {"x": x, "y": y}
        self.style_changed.emit(-1)
        if self._current_block:
            self._load_block_styles()
            self._update_style_preview()

    def _update_group_selection(self):
        """Update the selected group in the ComboBox based on current block."""
        if not self._current_block:
            return

        self.group_combo.blockSignals(True)

        if self._current_block.group:
            # Find and select the block's group
            index = self.group_combo.findText(self._current_block.group)
            if index >= 0:
                self.group_combo.setCurrentIndex(index)
            else:
                self.group_combo.setCurrentIndex(0)  # "(No group)"
        else:
            self.group_combo.setCurrentIndex(0)  # "(No group)"

        self.group_combo.blockSignals(False)

    def _on_group_combo_changed(self, text: str):
        """Handle group combo box selection change."""
        # Show/hide new group input based on selection
        is_new_group = text == self.tr("+ New group")
        self.new_group_input.setVisible(is_new_group)
        self.create_group_button.setVisible(is_new_group)

        # Clear input when showing
        if is_new_group:
            self.new_group_input.clear()
            self.new_group_input.setFocus()

    def _on_create_group_clicked(self):
        """Handle create group button click."""
        group_name = self.new_group_input.text().strip()

        if not group_name:
            return

        # Add the new group to the combo (before "+ Nuevo grupo")
        count = self.group_combo.count()
        self.group_combo.insertItem(count - 1, group_name)

        # Select the new group
        self.group_combo.setCurrentText(group_name)

        # Hide the input fields
        self.new_group_input.setVisible(False)
        self.create_group_button.setVisible(False)

        # Ensure group config exists for styles
        if self._blocks_model:
            self._blocks_model.ensure_group(group_name)
            self._update_group_styles_list()

    def _on_apply_group_clicked(self):
        """Handle apply group button click."""
        if not self._current_block:
            return

        selected_text = self.group_combo.currentText()

        # Don't allow applying "+ New group" option
        if selected_text == self.tr("+ New group"):
            return

        # Apply group (or remove if "(No group)" is selected)
        if selected_text == self.tr("(No group)"):
            self._current_block.group = None
            self.block_group_label.setText(self.tr("No group"))
        else:
            self._current_block.group = selected_text
            self.block_group_label.setText(selected_text)
            if self._blocks_model:
                self._blocks_model.ensure_group(selected_text)
                self._update_group_styles_list()

        # Emit signal to save changes
        self.style_changed.emit(self._current_block.id)

    def _on_remove_group_clicked(self):
        """Handle remove group button click."""
        if not self._current_block:
            return

        # Remove group from block
        self._current_block.group = None
        self.block_group_label.setText(self.tr("No group"))

        # Update combo selection
        self.group_combo.blockSignals(True)
        self.group_combo.setCurrentIndex(0)  # "(No group)"
        self.group_combo.blockSignals(False)

        # Emit signal to save changes
        self.style_changed.emit(self._current_block.id)

    def _update_sync_buttons_state(self):
        """Enable/disable sync buttons based on current block and group."""
        if not self._current_block:
            self.apply_group_style_button.setEnabled(False)
            self.sync_with_group_button.setEnabled(False)
            return
        has_group = bool(self._current_block.group)
        self.apply_group_style_button.setEnabled(has_group)
        self.sync_with_group_button.setEnabled(has_group)

    def _on_apply_group_style_clicked(self):
        """Reset individual styles and switch block to Group mode."""
        if not self._current_block or not self._current_block.group:
            return
        # Clear individual overrides
        self._current_block.styles = {}
        self._current_block.style_mode = "group"
        self._update_style_mode_selection()
        self._load_block_styles()
        self._update_style_preview()
        self._update_sync_buttons_state()
        self.style_changed.emit(self._current_block.id)

    def _on_sync_with_group_clicked(self):
        """Switch block to Group mode without deleting saved individual overrides."""
        if not self._current_block or not self._current_block.group:
            return
        self._current_block.style_mode = "group"
        self._update_style_mode_selection()
        self._load_block_styles()
        self._update_style_preview()
        self._update_sync_buttons_state()
        self.style_changed.emit(self._current_block.id)

    def _on_group_styles_selected(self, group_name: str):
        """Handle selecting a group in the group styles editor."""
        if not self._blocks_model:
            return
        if not group_name or group_name == "(Sin grupos)":
            self._current_group = None
            return
        self._current_group = group_name
        self._blocks_model.ensure_group(group_name)
        self._load_group_styles()

    def _load_group_styles(self):
        """Load current group's style values into the group editor controls."""
        if not self._blocks_model or not self._current_group:
            return
        styles = self._blocks_model.get_group_styles(self._current_group)

        # Update count label
        blocks_in_group = (
            len(self._blocks_model.get_blocks_by_group(self._current_group))
            if self._blocks_model
            else 0
        )
        self.group_blocks_count_label.setText(
            self.tr("%1 blocks").replace("%1", str(blocks_in_group))
        )

        # Color
        color_str = styles.get("text_color", "#FFFFFF")
        self.group_color_button.setStyleSheet(
            f"background-color: {QColor(color_str).name()}; border: 1px solid gray;"
        )

        stroke_color_str = styles.get("stroke_color", "#000000")
        self.group_stroke_color_button.setStyleSheet(
            f"background-color: {QColor(stroke_color_str).name()}; border: 1px solid gray;"
        )
        stroke_width = styles.get("stroke_width", 2)
        try:
            stroke_width_int = max(0, int(stroke_width))
        except (ValueError, TypeError):
            stroke_width_int = 2
        self.group_stroke_width_spinbox.blockSignals(True)
        self.group_stroke_width_spinbox.setValue(stroke_width_int)
        self.group_stroke_width_spinbox.blockSignals(False)

        # Font
        font_family = styles.get("font_family", "Arial")
        font_size = styles.get("font_size", 48)
        self.group_font_label.setText(font_family)
        self.group_font_size_spinbox.blockSignals(True)
        self.group_font_size_spinbox.setValue(font_size)
        self.group_font_size_spinbox.blockSignals(False)

        # Load position (can be dict with x/y, percentage, or preset name)
        position_value = styles.get("position", {"x": 50, "y": 50})  # Default center

        logger.debug(
            f"📥 [_load_group_styles] Loading position: {position_value} (type: {type(position_value).__name__})"
        )

        # Normalize to dict format
        position = self._normalize_position_value(position_value)
        x_percent = position["x"]
        y_percent = position["y"]

        self.group_position_combo.blockSignals(True)
        self.group_position_horizontal_spinbox.blockSignals(True)
        self.group_position_vertical_spinbox.blockSignals(True)

        # Set spinbox values
        self.group_position_horizontal_spinbox.setValue(x_percent)
        self.group_position_vertical_spinbox.setValue(y_percent)

        # Try to match to a preset, otherwise use "Custom"
        preset = self._percentage_to_position_preset(x_percent, y_percent)
        logger.debug(f"   Position ({x_percent}%, {y_percent}%) maps to preset: '{preset}'")
        index = self.group_position_combo.findText(preset)
        if index >= 0:
            self.group_position_combo.setCurrentIndex(index)

        # Show custom widget if it's "Custom"
        is_custom = preset == self.tr("Custom")
        self.group_custom_position_widget.setVisible(is_custom)
        logger.debug(f"   Setting group_custom_position_widget visible: {is_custom}")

        self.group_position_combo.blockSignals(False)
        self.group_position_horizontal_spinbox.blockSignals(False)
        self.group_position_vertical_spinbox.blockSignals(False)

    def _on_group_stroke_color_clicked(self):
        styles = self._get_current_group_styles_dict()
        if styles is None:
            return
        current_color_str = styles.get("stroke_color", "#000000")
        current_color = QColor(current_color_str)
        color = QColorDialog.getColor(
            current_color, self, self.tr("Select Group Border Color")
        )
        if color.isValid():
            styles["stroke_color"] = color.name()
            self.group_stroke_color_button.setStyleSheet(
                f"background-color: {color.name()}; border: 1px solid {get_color('border')};"
            )
            self.style_changed.emit(-1)
            if self._current_block and self._current_block.group == self._current_group:
                self._load_block_styles()
                self._update_style_preview()

    def _on_group_stroke_width_changed(self, value: int):
        styles = self._get_current_group_styles_dict()
        if styles is None:
            return
        styles["stroke_width"] = max(0, int(value))
        self.style_changed.emit(-1)
        if self._current_block and self._current_block.group == self._current_group:
            self._load_block_styles()
            self._update_style_preview()

    def _get_current_group_styles_dict(self) -> Optional[Dict[str, Any]]:
        if not self._blocks_model or not self._current_group:
            return None
        self._blocks_model.ensure_group(self._current_group)
        return self._blocks_model.get_group_styles(self._current_group)

    def _on_group_color_clicked(self):
        styles = self._get_current_group_styles_dict()
        if styles is None:
            return
        current_color_str = styles.get("text_color", "#FFFFFF")
        current_color = QColor(current_color_str)
        color = QColorDialog.getColor(
            current_color, self, self.tr("Select Group Color")
        )
        if color.isValid():
            styles["text_color"] = color.name()
            self.group_color_button.setStyleSheet(
                f"background-color: {color.name()}; border: 1px solid {get_color('border')};"
            )
            self.style_changed.emit(-1)
            # Refresh block preview if it depends on this group
            if self._current_block and self._current_block.group == self._current_group:
                self._load_block_styles()
                self._update_style_preview()

    def _on_group_font_clicked(self):
        styles = self._get_current_group_styles_dict()
        if styles is None:
            return
        font_family = styles.get("font_family", "Arial")
        font_size = styles.get("font_size", 48)
        # Open font dialog (PyQt6 returns (font, ok))
        font, ok = QFontDialog.getFont(
            QFont(font_family, font_size), self, self.tr("Select Group Font")
        )
        if ok:
            styles["font_family"] = font.family()
            styles["font_size"] = font.pointSize()
            self.group_font_label.setText(font.family())
            self.group_font_size_spinbox.blockSignals(True)
            self.group_font_size_spinbox.setValue(font.pointSize())
            self.group_font_size_spinbox.blockSignals(False)
            self.style_changed.emit(-1)
            if self._current_block and self._current_block.group == self._current_group:
                self._load_block_styles()
                self._update_style_preview()

    def _on_group_font_size_changed(self, value: int):
        styles = self._get_current_group_styles_dict()
        if styles is None:
            return
        styles["font_size"] = value
        self.style_changed.emit(-1)
        if self._current_block and self._current_block.group == self._current_group:
            self._load_block_styles()
            self._update_style_preview()

    def _on_group_position_changed(self, position: str):
        styles = self._get_current_group_styles_dict()
        if styles is None:
            return

        # Show/hide custom percentage widget
        is_custom = position == self.tr("Custom")
        logger.debug(
            f"👥 [StylePanel-Group] Position changed to: '{position}', is_custom={is_custom}"
        )
        self.group_custom_position_widget.setVisible(is_custom)
        logger.debug(
            f"   group_custom_position_widget visible: {self.group_custom_position_widget.isVisible()}"
        )

        # Convert preset to percentages or use custom
        if not is_custom:
            pos_dict = self._position_preset_to_percentage(position)
            logger.debug(
                f"   Preset '{position}' converted to x={pos_dict['x']}%, y={pos_dict['y']}%"
            )
            self.group_position_horizontal_spinbox.blockSignals(True)
            self.group_position_vertical_spinbox.blockSignals(True)
            self.group_position_horizontal_spinbox.setValue(pos_dict["x"])
            self.group_position_vertical_spinbox.setValue(pos_dict["y"])
            self.group_position_horizontal_spinbox.blockSignals(False)
            self.group_position_vertical_spinbox.blockSignals(False)
            # Save as dict
            styles["position"] = pos_dict
        else:
            # Use current spinbox values
            x = self.group_position_horizontal_spinbox.value()
            y = self.group_position_vertical_spinbox.value()
            logger.debug(f"   Using custom percentages: x={x}%, y={y}%")
            styles["position"] = {"x": x, "y": y}

        self.style_changed.emit(-1)
        if self._current_block and self._current_block.group == self._current_group:
            self._load_block_styles()
            self._update_style_preview()

    def _on_group_position_percentage_changed(self, value: int):
        """Handle group custom position percentage change (horizontal or vertical)."""
        if self.group_position_combo.currentText() != self.tr("Custom"):
            return

        styles = self._get_current_group_styles_dict()
        if styles is None:
            return

        # Save both percentages as dict
        x = self.group_position_horizontal_spinbox.value()
        y = self.group_position_vertical_spinbox.value()
        styles["position"] = {"x": x, "y": y}
        self.style_changed.emit(-1)
        if self._current_block and self._current_block.group == self._current_group:
            self._load_block_styles()
            self._update_style_preview()

    def _on_mode_button_clicked(self, mode: str):
        """Handle mode button click (global, group, or individual)."""
        # Prevent switching to individual if no block is selected
        if mode == "individual" and not self._current_block:
            # Revert to previous mode
            if self._current_mode == "global":
                self.global_mode_button.setChecked(True)
            elif self._current_mode == "group":
                self.group_mode_button.setChecked(True)
            return

        # Update current mode
        self._current_mode = mode

        # Update button states (only one can be checked at a time)
        self.global_mode_button.setChecked(mode == "global")
        self.group_mode_button.setChecked(mode == "group")
        self.individual_mode_button.setChecked(mode == "individual")

        # Update button styles (selected buttons have different color)
        self._update_mode_buttons_style()

        # Update visibility
        self._update_visibility()

    def _update_mode_buttons_style(self):
        """Update the style of mode buttons to show which one is selected."""
        # Selected button style
        selected_style = """
            QPushButton {
                background-color: #4CAF50;
                color: white;
                font-weight: bold;
                border: 2px solid #45a049;
                padding: 5px 15px;
            }
            QPushButton:hover {
                background-color: #45a049;
            }
        """

        # Unselected button style
        unselected_style = f"""
            QPushButton {{
                background-color: {get_color("button_background")};
                color: {get_color("button_text")};
                border: 2px solid {get_color("border")};
                padding: 5px 15px;
            }}
            QPushButton:hover {{
                background-color: {get_color("button_background_hover")};
            }}
            QPushButton:disabled {{
                background-color: {get_color("button_background_disabled")};
                color: {get_color("button_text_disabled")};
                border: 2px solid {get_color("border_secondary")};
            }}
        """

        # Apply styles
        self.global_mode_button.setStyleSheet(
            selected_style if self._current_mode == "global" else unselected_style
        )
        self.group_mode_button.setStyleSheet(
            selected_style if self._current_mode == "group" else unselected_style
        )
        self.individual_mode_button.setStyleSheet(
            selected_style if self._current_mode == "individual" else unselected_style
        )
