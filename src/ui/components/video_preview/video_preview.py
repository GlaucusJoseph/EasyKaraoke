"""Video preview component placeholder."""

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QLabel, QVBoxLayout, QWidget


class VideoPreview(QWidget):
    """Placeholder widget for video preview."""

    position_changed = Signal(float)
    duration_changed = Signal(float)

    def __init__(self, parent=None):
        super().__init__(parent)
        layout = QVBoxLayout()
        label = QLabel("Video Preview\n\n(Placeholder)")
        label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        label.setStyleSheet("color: gray; font-size: 16px; padding: 40px;")
        layout.addWidget(label)
        self.setLayout(layout)

    def load_file(self, file_path: str):
        pass

    def set_project_state(self, has_project: bool):
        pass

    def play(self):
        pass

    def pause(self):
        pass

    def stop(self):
        pass

    def set_position(self, position: float):
        pass

    def get_current_file_path(self):
        return None

    def set_playback_speed(self, speed: float):
        pass

    def update_blocks(self, blocks_model):
        pass
