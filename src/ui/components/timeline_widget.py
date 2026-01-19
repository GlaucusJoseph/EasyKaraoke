"""Timeline widget component for the EasyKaraoke application."""

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import QLabel, QVBoxLayout, QWidget


class TimelineWidget(QWidget):
    """Widget placeholder for timeline."""

    def __init__(self, parent=None):
        """Initialize the timeline widget."""
        super().__init__(parent)
        self._setup_ui()

    def _setup_ui(self):
        """Set up the UI."""
        layout = QVBoxLayout()
        self.setLayout(layout)

        label = QLabel("Timeline Widget")
        label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(label)
