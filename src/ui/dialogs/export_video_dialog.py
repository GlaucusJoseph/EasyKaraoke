"""Export video dialog placeholder."""

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QDialog, QLabel, QVBoxLayout


class ExportVideoDialog(QDialog):
    """Placeholder dialog for video export."""

    def __init__(self, parent=None, project_manager=None, lyrics_model=None):
        super().__init__(parent)
        self.setWindowTitle("Exportar Video")
        layout = QVBoxLayout()
        label = QLabel("Export Video\n\n(Placeholder - No implementado)")
        label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        label.setStyleSheet("color: gray; font-size: 16px; padding: 40px;")
        layout.addWidget(label)
        self.setLayout(layout)
