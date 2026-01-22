"""Style panel component for the EasyKaraoke application."""

from typing import Any, Dict, Optional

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
    QLineEdit,
    QPushButton,
    QScrollArea,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from src.models import LyricBlock, LyricsModel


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

    def _setup_ui(self):
        """Set up the UI."""
        main_layout = QVBoxLayout()
        main_layout.setContentsMargins(10, 10, 10, 10)
        self.setLayout(main_layout)

        # Title label
        title_label = QLabel("Panel de Estilos")
        title_label.setProperty("heading", True)
        title_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        title_label.setToolTip(
            "Configura los estilos visuales de los subtítulos\n"
            "- Estilos Globales: aplican a todo el proyecto\n"
            "- Estilos de Grupo: aplican a bloques agrupados\n"
            "- Estilos Individuales: aplican a un bloque específico"
        )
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

        # Global styles editor
        self.global_styles_group = QGroupBox("Estilos Globales (Proyecto)")
        self.global_styles_group.setToolTip(
            "Estilos que se aplican a todos los bloques por defecto"
        )
        global_styles_layout = QFormLayout()
        self.global_styles_group.setLayout(global_styles_layout)

        global_color_layout = QHBoxLayout()
        self.global_color_button = QPushButton()
        self.global_color_button.setFixedSize(60, 30)
        self.global_color_button.setStyleSheet(
            "background-color: white; border: 1px solid gray;"
        )
        self.global_color_button.setToolTip("Selecciona el color del texto")
        self.global_color_button.clicked.connect(self._on_global_color_clicked)
        global_color_layout.addWidget(self.global_color_button)
        global_color_layout.addStretch()
        global_styles_layout.addRow("Color:", global_color_layout)

        global_font_layout = QHBoxLayout()
        self.global_font_label = QLabel("Sin definir")
        self.global_font_button = QPushButton("Seleccionar fuente")
        self.global_font_button.setToolTip("Selecciona la fuente del texto")
        self.global_font_button.clicked.connect(self._on_global_font_clicked)
        global_font_layout.addWidget(self.global_font_label)
        global_font_layout.addWidget(self.global_font_button)
        global_styles_layout.addRow("Fuente:", global_font_layout)

        self.global_font_size_spinbox = QSpinBox()
        self.global_font_size_spinbox.setMinimum(8)
        self.global_font_size_spinbox.setMaximum(200)
        self.global_font_size_spinbox.setValue(48)
        self.global_font_size_spinbox.setSuffix(" pt")
        self.global_font_size_spinbox.setToolTip("Tamaño de la fuente en puntos")
        self.global_font_size_spinbox.valueChanged.connect(
            self._on_global_font_size_changed
        )
        global_styles_layout.addRow("Tamaño:", self.global_font_size_spinbox)

        self.global_position_combo = QComboBox()
        self.global_position_combo.addItems(["Centro", "Arriba", "Abajo"])
        self.global_position_combo.setToolTip("Posición de los subtítulos en el video")
        self.global_position_combo.currentTextChanged.connect(
            self._on_global_position_changed
        )
        global_styles_layout.addRow("Posición:", self.global_position_combo)

        content_layout.addWidget(self.global_styles_group)

        # Group styles editor (shown when groups exist)
        self.group_styles_group = QGroupBox("Estilos de Grupo")
        self.group_styles_group.setToolTip(
            "Estilos que se aplican a todos los bloques de un grupo específico\n"
            "Los estilos de grupo sobrescriben los estilos globales"
        )
        group_styles_layout = QFormLayout()
        self.group_styles_group.setLayout(group_styles_layout)

        self.group_styles_combo = QComboBox()
        self.group_styles_combo.setToolTip(
            "Selecciona el grupo para editar sus estilos"
        )
        self.group_styles_combo.currentTextChanged.connect(
            self._on_group_styles_selected
        )
        self.group_blocks_count_label = QLabel("0 bloques")
        group_header_layout = QHBoxLayout()
        group_header_layout.addWidget(self.group_styles_combo)
        group_header_layout.addWidget(self.group_blocks_count_label)
        group_header_layout.addStretch()
        group_styles_layout.addRow("Grupo:", group_header_layout)

        # Group style controls (subset mirrors block controls)
        group_color_layout = QHBoxLayout()
        self.group_color_button = QPushButton()
        self.group_color_button.setFixedSize(60, 30)
        self.group_color_button.setStyleSheet(
            "background-color: white; border: 1px solid gray;"
        )
        self.group_color_button.clicked.connect(self._on_group_color_clicked)
        group_color_layout.addWidget(self.group_color_button)
        group_color_layout.addStretch()
        group_styles_layout.addRow("Color:", group_color_layout)

        group_font_layout = QHBoxLayout()
        self.group_font_label = QLabel("Sin definir")
        self.group_font_button = QPushButton("Seleccionar fuente")
        self.group_font_button.clicked.connect(self._on_group_font_clicked)
        group_font_layout.addWidget(self.group_font_label)
        group_font_layout.addWidget(self.group_font_button)
        group_styles_layout.addRow("Fuente:", group_font_layout)

        self.group_font_size_spinbox = QSpinBox()
        self.group_font_size_spinbox.setMinimum(8)
        self.group_font_size_spinbox.setMaximum(200)
        self.group_font_size_spinbox.setValue(48)
        self.group_font_size_spinbox.setSuffix(" pt")
        self.group_font_size_spinbox.valueChanged.connect(
            self._on_group_font_size_changed
        )
        group_styles_layout.addRow("Tamaño:", self.group_font_size_spinbox)

        self.group_position_combo = QComboBox()
        self.group_position_combo.addItems(["Centro", "Arriba", "Abajo"])
        self.group_position_combo.currentTextChanged.connect(
            self._on_group_position_changed
        )
        group_styles_layout.addRow("Posición:", self.group_position_combo)

        content_layout.addWidget(self.group_styles_group)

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

        # Style mode selector (global/group/individual)
        self.style_mode_combo = QComboBox()
        self.style_mode_combo.addItems(["Global", "Grupo", "Individual"])
        self.style_mode_combo.currentTextChanged.connect(self._on_style_mode_changed)
        block_info_layout.addRow("Fuente de estilo:", self.style_mode_combo)

        # Style preview group
        self.style_preview_group = QGroupBox("Vista Previa de Estilos")
        preview_layout = QVBoxLayout()
        self.style_preview_group.setLayout(preview_layout)

        # Preview label with styled text
        self.preview_label = QLabel("Texto de ejemplo")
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
        preview_info = QLabel(
            "Los estilos se aplican en tiempo real al bloque seleccionado"
        )
        preview_info.setStyleSheet("color: gray; font-size: 10pt; font-style: italic;")
        preview_info.setAlignment(Qt.AlignmentFlag.AlignCenter)
        preview_info.setWordWrap(True)
        preview_layout.addWidget(preview_info)

        content_layout.addWidget(self.style_preview_group)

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

        # Group assignment
        self.group_assignment_group = QGroupBox("Asignación a Grupos")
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
        self.new_group_input.setPlaceholderText("Nombre del nuevo grupo")
        self.new_group_input.setVisible(False)
        self.create_group_button = QPushButton("Crear Grupo")
        self.create_group_button.setVisible(False)
        self.create_group_button.clicked.connect(self._on_create_group_clicked)
        self.new_group_layout.addWidget(self.new_group_input)
        self.new_group_layout.addWidget(self.create_group_button)
        group_selector_layout.addLayout(self.new_group_layout)

        group_assignment_layout.addRow("Grupo:", group_selector_layout)

        # Apply/Remove buttons
        buttons_layout = QHBoxLayout()
        self.apply_group_button = QPushButton("Aplicar Grupo")
        self.apply_group_button.clicked.connect(self._on_apply_group_clicked)
        self.remove_group_button = QPushButton("Quitar Grupo")
        self.remove_group_button.clicked.connect(self._on_remove_group_clicked)
        buttons_layout.addWidget(self.apply_group_button)
        buttons_layout.addWidget(self.remove_group_button)
        buttons_layout.addStretch()
        group_assignment_layout.addRow("", buttons_layout)

        # Style synchronization actions
        sync_buttons_layout = QHBoxLayout()
        self.apply_group_style_button = QPushButton("Aplicar estilo grupal")
        self.apply_group_style_button.clicked.connect(
            self._on_apply_group_style_clicked
        )
        self.sync_with_group_button = QPushButton("Sincronizar con grupo")
        self.sync_with_group_button.clicked.connect(self._on_sync_with_group_clicked)
        sync_buttons_layout.addWidget(self.apply_group_style_button)
        sync_buttons_layout.addWidget(self.sync_with_group_button)
        sync_buttons_layout.addStretch()
        group_assignment_layout.addRow("", sync_buttons_layout)

        content_layout.addWidget(self.group_assignment_group)

        # Add stretch at the end
        content_layout.addStretch()

        # Initially hide block info (no block selected)
        self._update_visibility()

    def _update_visibility(self):
        """Update visibility of widgets based on current state."""
        has_block = self._current_block is not None

        self.no_selection_label.setVisible(not has_block and self._has_project)
        if not self._has_project:
            self.global_styles_group.setVisible(False)
            self.group_styles_group.setVisible(False)
        self.block_info_group.setVisible(has_block)
        self.style_preview_group.setVisible(has_block)
        self.style_controls_group.setVisible(has_block)
        self.effects_group.setVisible(has_block)
        self.group_assignment_group.setVisible(has_block)

        # Show different message if no project
        if not self._has_project:
            self.no_selection_label.setText("Abre un proyecto para comenzar")
            self.no_selection_label.setVisible(True)

    def set_project_state(self, has_project: bool):
        """Update widget state based on project status."""
        self._has_project = has_project
        if not has_project:
            self._current_block = None
            self._blocks_model = None
            self._current_group = None
            self.group_styles_combo.clear()
            self.group_blocks_count_label.setText("0 bloques")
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
            f"background-color: {highlight_color}; border: 1px solid gray;"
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
        position = styles.get("position", "Centro")

        # Scale font size for preview (divide by 2 for better fit)
        preview_font_size = max(12, int(font_size / 3))

        # Set preview text
        preview_text = (
            self._current_block.text if self._current_block.text else "Texto de ejemplo"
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

        # Apply alignment based on position
        if position == "Arriba":
            alignment = Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignHCenter
        elif position == "Abajo":
            alignment = Qt.AlignmentFlag.AlignBottom | Qt.AlignmentFlag.AlignHCenter
        else:  # Centro
            alignment = Qt.AlignmentFlag.AlignCenter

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
        text = "Global"
        if mode == "group":
            text = "Grupo"
        elif mode == "individual":
            text = "Individual"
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
        if text == "Grupo":
            desired = "group"
        elif text == "Individual":
            desired = "individual"

        # If user selects "Grupo" but the block has no group, fallback to global
        if desired == "group" and not self._current_block.group:
            desired = "global"
            self.style_mode_combo.blockSignals(True)
            self.style_mode_combo.setCurrentText("Global")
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
        self.font_button.setEnabled(editable)
        self.font_size_spinbox.setEnabled(editable)
        self.position_combo.setEnabled(editable)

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
        color = QColorDialog.getColor(current_color, self, "Seleccionar Color de Texto")

        if color.isValid():
            # Update button color
            self.color_button.setStyleSheet(
                f"background-color: {color.name()}; border: 1px solid gray;"
            )
            # Save to block
            self._current_block.styles["text_color"] = color.name()
            # Update preview
            self._update_style_preview()
            # Emit signal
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
        font, ok = QFontDialog.getFont(current_font, self, "Seleccionar Fuente")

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

        # Save to block
        self._current_block.styles["position"] = position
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
        self.group_combo.addItem("(Sin grupo)")

        # Add existing groups
        groups = self._blocks_model.get_groups()
        for group in groups:
            self.group_combo.addItem(group)

        # Add "Nuevo grupo" option
        self.group_combo.addItem("+ Nuevo grupo")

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
            self.group_styles_combo.addItem("(Sin grupos)")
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

        font_family = styles.get("font_family", "Arial")
        font_size = styles.get("font_size", 48)
        self.global_font_label.setText(font_family)

        self.global_font_size_spinbox.blockSignals(True)
        self.global_font_size_spinbox.setValue(font_size)
        self.global_font_size_spinbox.blockSignals(False)

        position = styles.get("position", "Abajo")
        self.global_position_combo.blockSignals(True)
        idx = self.global_position_combo.findText(position)
        if idx >= 0:
            self.global_position_combo.setCurrentIndex(idx)
        self.global_position_combo.blockSignals(False)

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
        color = QColorDialog.getColor(current_color, self, "Seleccionar Color Global")
        if color.isValid():
            styles["text_color"] = color.name()
            self.global_color_button.setStyleSheet(
                f"background-color: {color.name()}; border: 1px solid gray;"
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
            QFont(font_family, font_size), self, "Seleccionar Fuente Global"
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
        styles["position"] = position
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
                self.group_combo.setCurrentIndex(0)  # "(Sin grupo)"
        else:
            self.group_combo.setCurrentIndex(0)  # "(Sin grupo)"

        self.group_combo.blockSignals(False)

    def _on_group_combo_changed(self, text: str):
        """Handle group combo box selection change."""
        # Show/hide new group input based on selection
        is_new_group = text == "+ Nuevo grupo"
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

        # Don't allow applying "Nuevo grupo" option
        if selected_text == "+ Nuevo grupo":
            return

        # Apply group (or remove if "(Sin grupo)" is selected)
        if selected_text == "(Sin grupo)":
            self._current_block.group = None
            self.block_group_label.setText("Sin grupo")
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
        self.block_group_label.setText("Sin grupo")

        # Update combo selection
        self.group_combo.blockSignals(True)
        self.group_combo.setCurrentIndex(0)  # "(Sin grupo)"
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
        self.group_blocks_count_label.setText(f"{blocks_in_group} bloques")

        # Color
        color_str = styles.get("text_color", "#FFFFFF")
        self.group_color_button.setStyleSheet(
            f"background-color: {QColor(color_str).name()}; border: 1px solid gray;"
        )

        # Font
        font_family = styles.get("font_family", "Arial")
        font_size = styles.get("font_size", 48)
        self.group_font_label.setText(font_family)
        self.group_font_size_spinbox.blockSignals(True)
        self.group_font_size_spinbox.setValue(font_size)
        self.group_font_size_spinbox.blockSignals(False)

        # Position
        position = styles.get("position", "Centro")
        self.group_position_combo.blockSignals(True)
        idx = self.group_position_combo.findText(position)
        if idx >= 0:
            self.group_position_combo.setCurrentIndex(idx)
        self.group_position_combo.blockSignals(False)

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
        color = QColorDialog.getColor(current_color, self, "Seleccionar Color de Grupo")
        if color.isValid():
            styles["text_color"] = color.name()
            self.group_color_button.setStyleSheet(
                f"background-color: {color.name()}; border: 1px solid gray;"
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
            QFont(font_family, font_size), self, "Seleccionar Fuente de Grupo"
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
        styles["position"] = position
        self.style_changed.emit(-1)
        if self._current_block and self._current_block.group == self._current_group:
            self._load_block_styles()
            self._update_style_preview()
