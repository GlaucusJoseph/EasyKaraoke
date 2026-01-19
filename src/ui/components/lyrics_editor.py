"""Lyrics editor component for the EasyKaraoke application."""

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import QLabel, QVBoxLayout, QWidget


class LyricsEditor(QWidget):
    """Widget placeholder for lyrics editor."""

    def __init__(self, parent=None):
        """Initialize the lyrics editor widget."""
        super().__init__(parent)
        self._setup_ui()

    def _setup_ui(self):
        """Set up the UI."""
        layout = QVBoxLayout()
        self.setLayout(layout)

        self.label = QLabel("Lyrics Editor")
        self.label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(self.label)

    def set_project_state(self, has_project: bool):
        """Update widget state based on project status."""
        if has_project:
            self.label.setText("Lyrics Editor")
        else:
            self.label.setText("Abre un proyecto para comenzar")
