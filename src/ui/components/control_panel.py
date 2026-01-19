"""Control panel component for the EasyKaraoke application."""

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import QLabel, QVBoxLayout, QWidget


class ControlPanel(QWidget):
    """Widget placeholder for control panel."""

    def __init__(self, parent=None):
        """Initialize the control panel widget."""
        super().__init__(parent)
        self._setup_ui()

    def _setup_ui(self):
        """Set up the UI."""
        layout = QVBoxLayout()
        self.setLayout(layout)

        label = QLabel("Control Panel")
        label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(label)
