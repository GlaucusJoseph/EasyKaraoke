"""Style panel component for the EasyKaraoke application."""

from typing import Optional

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import (
    QFormLayout,
    QFrame,
    QGroupBox,
    QLabel,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from src.models import LyricBlock


class StylePanel(QWidget):
    """Widget for editing styles of selected lyric blocks."""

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

        # Style controls group (placeholder for future implementation)
        self.style_controls_group = QGroupBox("Estilos")
        style_controls_layout = QVBoxLayout()
        self.style_controls_group.setLayout(style_controls_layout)

        style_placeholder = QLabel(
            "Los controles de estilo se implementarán próximamente"
        )
        style_placeholder.setAlignment(Qt.AlignmentFlag.AlignCenter)
        style_placeholder.setStyleSheet("color: gray; padding: 10px;")
        style_controls_layout.addWidget(style_placeholder)

        content_layout.addWidget(self.style_controls_group)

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
