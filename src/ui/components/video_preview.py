"""Video preview component for the EasyKaraoke application."""

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import QLabel, QVBoxLayout, QWidget


class VideoPreview(QWidget):
    """Widget placeholder for video preview."""

    def __init__(self, parent=None):
        """Initialize the video preview widget."""
        super().__init__(parent)
        self._setup_ui()

    def _setup_ui(self):
        """Set up the UI."""
        layout = QVBoxLayout()
        self.setLayout(layout)

        label = QLabel("Video Preview")
        label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(label)
