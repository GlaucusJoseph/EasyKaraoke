"""Style panel component for the EasyKaraoke application."""

from typing import Optional

from PyQt6.QtCore import Qt, pyqtSignal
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
    QPushButton,
    QScrollArea,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from src.models import LyricBlock


class StylePanel(QWidget):
    """Widget for editing styles of selected lyric blocks."""

    # Signal emitted when a block's style is changed
    style_changed = pyqtSignal(int)  # Emits block_id

    def __init__(self, parent=None):
        """Initialize the style panel widget."""
        super().__init__(parent)
        self._current_block: Optional[LyricBlock] = None
        self._has_project = False
        self._setup_ui()

    def _setup_ui(self):
        """Set up the UI."""
        main_layout = QVBoxLayout()
        main_layout.setContentsMargins(10, 10, 10, 10)
        self.setLayout(main_layout)

        # Title label
        title_label = QLabel("Panel de Estilos")
        title_label.setStyleSheet("font-size: 14pt; font-weight: bold;")
        title_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        main_layout.addWidget(title_label)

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

        # No selection message (shown when no block is selected)
        self.no_selection_label = QLabel(
            "Selecciona un bloque en la línea de tiempo\npara editar sus estilos"
        )
        self.no_selection_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.no_selection_label.setStyleSheet("color: gray; padding: 20px;")
        content_layout.addWidget(self.no_selection_label)

        # Block info group (shown when a block is selected)
        self.block_info_group = QGroupBox("Información del Bloque")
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

        block_info_layout.addRow("ID:", self.block_id_label)
        block_info_layout.addRow("Texto:", self.block_text_label)
        block_info_layout.addRow("Inicio:", self.block_start_label)
        block_info_layout.addRow("Fin:", self.block_end_label)
        block_info_layout.addRow("Duración:", self.block_duration_label)
        block_info_layout.addRow("Grupo:", self.block_group_label)

        # Style controls group
        self.style_controls_group = QGroupBox("Estilos")
        style_controls_layout = QFormLayout()
        self.style_controls_group.setLayout(style_controls_layout)

        # Text color control
        color_layout = QHBoxLayout()
        self.color_button = QPushButton()
        self.color_button.setFixedSize(60, 30)
        self.color_button.setStyleSheet(
            "background-color: white; border: 1px solid gray;"
        )
        self.color_button.clicked.connect(self._on_color_button_clicked)
        color_layout.addWidget(self.color_button)
        color_layout.addStretch()
        style_controls_layout.addRow("Color:", color_layout)

        # Font control
        font_layout = QHBoxLayout()
        self.font_label = QLabel("Sin definir")
        self.font_button = QPushButton("Seleccionar fuente")
        self.font_button.clicked.connect(self._on_font_button_clicked)
        font_layout.addWidget(self.font_label)
        font_layout.addWidget(self.font_button)
        style_controls_layout.addRow("Fuente:", font_layout)

        # Font size control
        self.font_size_spinbox = QSpinBox()
        self.font_size_spinbox.setMinimum(8)
        self.font_size_spinbox.setMaximum(200)
        self.font_size_spinbox.setValue(48)
        self.font_size_spinbox.setSuffix(" pt")
        self.font_size_spinbox.valueChanged.connect(self._on_font_size_changed)
        style_controls_layout.addRow("Tamaño:", self.font_size_spinbox)

        # Position control
        self.position_combo = QComboBox()
        self.position_combo.addItems(["Centro", "Arriba", "Abajo"])
        self.position_combo.currentTextChanged.connect(self._on_position_changed)
        style_controls_layout.addRow("Posición:", self.position_combo)

        content_layout.addWidget(self.style_controls_group)

        # Effects group
        self.effects_group = QGroupBox("Efectos")
        effects_layout = QFormLayout()
        self.effects_group.setLayout(effects_layout)

        # Fade in effect
        fade_in_layout = QHBoxLayout()
        self.fade_in_checkbox = QCheckBox("Activar")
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
        fade_in_layout.addWidget(QLabel("Duración:"))
        fade_in_layout.addWidget(self.fade_in_duration)
        fade_in_layout.addStretch()
        effects_layout.addRow("Fade In:", fade_in_layout)

        # Fade out effect
        fade_out_layout = QHBoxLayout()
        self.fade_out_checkbox = QCheckBox("Activar")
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
        fade_out_layout.addWidget(QLabel("Duración:"))
        fade_out_layout.addWidget(self.fade_out_duration)
        fade_out_layout.addStretch()
        effects_layout.addRow("Fade Out:", fade_out_layout)

        # Slide effect
        slide_layout = QHBoxLayout()
        self.slide_checkbox = QCheckBox("Activar")
        self.slide_checkbox.stateChanged.connect(self._on_slide_changed)
        self.slide_direction = QComboBox()
        self.slide_direction.addItems(["Izquierda", "Derecha", "Arriba", "Abajo"])
        self.slide_direction.setEnabled(False)
        self.slide_direction.currentTextChanged.connect(self._on_slide_direction_changed)
        self.slide_duration = QDoubleSpinBox()
        self.slide_duration.setMinimum(0.1)
        self.slide_duration.setMaximum(5.0)
        self.slide_duration.setValue(0.5)
        self.slide_duration.setSingleStep(0.1)
        self.slide_duration.setSuffix(" s")
        self.slide_duration.setEnabled(False)
        self.slide_duration.valueChanged.connect(self._on_slide_duration_changed)
        slide_layout.addWidget(self.slide_checkbox)
        slide_layout.addWidget(QLabel("Dirección:"))
        slide_layout.addWidget(self.slide_direction)
        slide_layout.addWidget(QLabel("Duración:"))
        slide_layout.addWidget(self.slide_duration)
        slide_layout.addStretch()
        effects_layout.addRow("Slide:", slide_layout)

        # Highlight effect
        highlight_layout = QHBoxLayout()
        self.highlight_checkbox = QCheckBox("Activar")
        self.highlight_checkbox.stateChanged.connect(self._on_highlight_changed)
        self.highlight_color_button = QPushButton()
        self.highlight_color_button.setFixedSize(60, 30)
        self.highlight_color_button.setStyleSheet(
            "background-color: #FFFF00; border: 1px solid gray;"
        )
        self.highlight_color_button.setEnabled(False)
        self.highlight_color_button.clicked.connect(self._on_highlight_color_clicked)
        highlight_layout.addWidget(self.highlight_checkbox)
        highlight_layout.addWidget(QLabel("Color:"))
        highlight_layout.addWidget(self.highlight_color_button)
        highlight_layout.addStretch()
        effects_layout.addRow("Highlight:", highlight_layout)

        content_layout.addWidget(self.effects_group)

        # Add stretch at the end
        content_layout.addStretch()

        # Initially hide block info (no block selected)
        self._update_visibility()

    def _update_visibility(self):
        """Update visibility of widgets based on current state."""
        has_block = self._current_block is not None

        self.no_selection_label.setVisible(not has_block and self._has_project)
        self.block_info_group.setVisible(has_block)
        self.style_controls_group.setVisible(has_block)
        self.effects_group.setVisible(has_block)

        # Show different message if no project
        if not self._has_project:
            self.no_selection_label.setText("Abre un proyecto para comenzar")
            self.no_selection_label.setVisible(True)

    def set_project_state(self, has_project: bool):
        """Update widget state based on project status."""
        self._has_project = has_project
        if not has_project:
            self._current_block = None
        self._update_visibility()

    def set_selected_block(self, block: Optional[LyricBlock]):
        """Update the panel with information from the selected block."""
        self._current_block = block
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
            self.block_start_label.setText("No posicionado")
            self.block_end_label.setText("No posicionado")
            self.block_duration_label.setText("-")

        # Show group information
        if block.group:
            self.block_group_label.setText(block.group)
        else:
            self.block_group_label.setText("Sin grupo")

        # Load styles from block
        self._load_block_styles()

    def _load_block_styles(self):
        """Load style values from the current block."""
        if not self._current_block:
            return

        styles = self._current_block.styles

        # Load text color
        color_str = styles.get("text_color", "#FFFFFF")
        color = QColor(color_str)
        self.color_button.setStyleSheet(
            f"background-color: {color.name()}; border: 1px solid gray;"
        )

        # Load font
        font_family = styles.get("font_family", "Arial")
        font_size = styles.get("font_size", 48)
        self.font_label.setText(font_family)

        # Block signals temporarily to avoid triggering changes
        self.font_size_spinbox.blockSignals(True)
        self.font_size_spinbox.setValue(font_size)
        self.font_size_spinbox.blockSignals(False)

        # Load position
        position = styles.get("position", "Centro")
        self.position_combo.blockSignals(True)
        index = self.position_combo.findText(position)
        if index >= 0:
            self.position_combo.setCurrentIndex(index)
        self.position_combo.blockSignals(False)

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
            f"background-color: {highlight_color}; border: 1px solid gray;"
        )
        self.highlight_color_button.setEnabled(highlight_enabled)

    def _on_color_button_clicked(self):
        """Handle color button click."""
        if not self._current_block:
            return

        # Get current color
        current_color_str = self._current_block.styles.get("text_color", "#FFFFFF")
        current_color = QColor(current_color_str)

        # Open color dialog
        color = QColorDialog.getColor(current_color, self, "Seleccionar Color de Texto")

        if color.isValid():
            # Update button color
            self.color_button.setStyleSheet(
                f"background-color: {color.name()}; border: 1px solid gray;"
            )
            # Save to block
            self._current_block.styles["text_color"] = color.name()
            # Emit signal
            self.style_changed.emit(self._current_block.id)

    def _on_font_button_clicked(self):
        """Handle font button click."""
        if not self._current_block:
            return

        # Get current font
        font_family = self._current_block.styles.get("font_family", "Arial")
        font_size = self._current_block.styles.get("font_size", 48)
        current_font = QFont(font_family, font_size)

        # Open font dialog
        ok, font = QFontDialog.getFont(current_font, self, "Seleccionar Fuente")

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
            # Emit signal
            self.style_changed.emit(self._current_block.id)

    def _on_font_size_changed(self, value: int):
        """Handle font size change."""
        if not self._current_block:
            return

        # Save to block
        self._current_block.styles["font_size"] = value
        # Emit signal
        self.style_changed.emit(self._current_block.id)

    def _on_position_changed(self, position: str):
        """Handle position change."""
        if not self._current_block:
            return

        # Save to block
        self._current_block.styles["position"] = position
        # Emit signal
        self.style_changed.emit(self._current_block.id)

    def _on_fade_in_changed(self, state: int):
        """Handle fade in checkbox change."""
        if not self._current_block:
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

        # Get current color
        current_color_str = "#FFFF00"  # Default
        if "effects" in self._current_block.styles:
            if "highlight" in self._current_block.styles["effects"]:
                current_color_str = self._current_block.styles["effects"]["highlight"].get(
                    "color", "#FFFF00"
                )
        current_color = QColor(current_color_str)

        # Open color dialog
        color = QColorDialog.getColor(
            current_color, self, "Seleccionar Color de Highlight"
        )

        if color.isValid():
            # Update button color
            self.highlight_color_button.setStyleSheet(
                f"background-color: {color.name()}; border: 1px solid gray;"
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
