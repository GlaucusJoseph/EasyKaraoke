"""Lyrics editor component for the EasyKaraoke application."""

from typing import Optional

from PyQt6.QtCore import pyqtSignal
from PyQt6.QtWidgets import QLabel, QTextEdit, QVBoxLayout, QWidget

from src.core.project_manager import ProjectManager


class LyricsEditor(QWidget):
    """Text editor for lyrics with auto-save functionality."""

    # Signal emitted when text changes (for updating TimelineWidget)
    text_changed = pyqtSignal(str)  # Emits the new text content

    def __init__(self, parent=None, project_manager: Optional[ProjectManager] = None):
        """Initialize the lyrics editor widget."""
        super().__init__(parent)
        self.project_manager = project_manager
        self._is_loading = False  # Flag to prevent feedback loop during loading
        self._setup_ui()
        self._connect_signals()

    def _setup_ui(self):
        """Set up the UI."""
        layout = QVBoxLayout()
        layout.setContentsMargins(5, 5, 5, 5)
        self.setLayout(layout)

        # Title label
        title_label = QLabel("Editor de Letras")
        title_label.setStyleSheet("font-weight: bold; font-size: 12px; padding: 5px;")
        layout.addWidget(title_label)

        # Text editor
        self.text_edit = QTextEdit()
        self.text_edit.setPlaceholderText(
            "Escribe las letras aquí...\n\n"
            "Las letras se guardan automáticamente cuando cambias el texto."
        )
        self.text_edit.setReadOnly(True)  # Disabled until project is open
        layout.addWidget(self.text_edit)

    def _connect_signals(self):
        """Connect signals for auto-save and text change notifications."""
        # Connect textChanged to auto-save and emit signal
        self.text_edit.textChanged.connect(self._on_text_changed)

    def _on_text_changed(self):
        """Handle text changes - save to project and emit signal."""
        if self._is_loading:
            return  # Don't save or emit during loading

        text = self.text_edit.toPlainText()

        # Save to project manager if available
        if self.project_manager and self.project_manager.is_project_open:
            self.project_manager.update_project_data({"lyrics_text": text})

        # Emit signal for other components (e.g., TimelineWidget)
        self.text_changed.emit(text)

    def set_project_state(self, has_project: bool):
        """Update widget state based on project status."""
        if has_project:
            self.text_edit.setReadOnly(False)
            # Load lyrics from project if available
            self._load_lyrics_from_project()
        else:
            self.text_edit.setReadOnly(True)
            self.text_edit.clear()
            self.text_edit.setPlaceholderText("Abre un proyecto para comenzar")

    def _load_lyrics_from_project(self):
        """Load lyrics text from project data."""
        if not self.project_manager or not self.project_manager.is_project_open:
            return

        project_data = self.project_manager.get_project_data()
        if not project_data:
            return

        lyrics_text = project_data.get("lyrics_text", "")

        # Set loading flag to prevent auto-save during load
        self._is_loading = True
        self.text_edit.setPlainText(lyrics_text)
        self._is_loading = False

        # Emit signal with loaded text
        self.text_changed.emit(lyrics_text)

    def get_text(self) -> str:
        """Get the current lyrics text."""
        return self.text_edit.toPlainText()

    def set_text(self, text: str):
        """Set the lyrics text (programmatically)."""
        self._is_loading = True
        self.text_edit.setPlainText(text)
        self._is_loading = False
        # Emit signal and save
        self._on_text_changed()
