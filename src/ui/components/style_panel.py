"""Style panel component for the EasyKaraoke application."""

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import QLabel, QVBoxLayout, QWidget


class StylePanel(QWidget):
    """Widget placeholder for style panel."""

    def __init__(self, parent=None):
        """Initialize the style panel widget."""
        super().__init__(parent)
        self._setup_ui()

    def _setup_ui(self):
        """Set up the UI."""
        layout = QVBoxLayout()
        self.setLayout(layout)

        label = QLabel("Style Panel")
        label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(label)
