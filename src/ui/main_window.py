"""Main window for the EasyKaraoke application."""

from PyQt6.QtWidgets import QGridLayout, QMainWindow, QWidget
from src.ui.components import ControlPanel, LyricsEditor, TimelineWidget, StylePanel, VideoPreview


class MainWindow(QMainWindow):
    """Main application window."""

    def __init__(self):
        """Initialize the main window."""
        super().__init__()
        self._setup_ui()

    def _setup_ui(self):
        """Set up the user interface."""
        self.setWindowTitle("EasyKaraoke")
        self.setMinimumSize(1200, 800)

        # Central widget
        central_widget = QWidget()
        self.setCentralWidget(central_widget)

        # Grid layout
        layout = QGridLayout()
        central_widget.setLayout(layout)

        # Configurar proporciones de las columnas
        layout.setColumnStretch(0, 2)  # Columna 0 (Preview) - 3 partes
        layout.setColumnStretch(1, 1)  # Columna 1 (ControlPanel) - 1 parte
        layout.setColumnStretch(2, 1)  # Columna 2 (LyricsEditor) - 1 parte

        # Create placeholder widgets for each component
        # Row 0: Preview (col 0), ControlPanel (col 1), LyricsEditor (col 2)
        preview = self._create_placeholder("Preview", "lightblue")
        control_panel = self._create_placeholder("ControlPanel", "lightgreen")
        lyrics_editor = self._create_placeholder("LyricsEditor", "lightyellow")

        layout.addWidget(preview, 0, 0)
        layout.addWidget(control_panel, 0, 1)
        layout.addWidget(lyrics_editor, 0, 2)

        # Row 1: TimelineWidget (col 0-1, span 2), StylePanel (col 2)
        timeline_widget = self._create_placeholder("TimelineWidget", "lightcoral")
        style_panel = self._create_placeholder("StylePanel", "lightpink")

        layout.addWidget(timeline_widget, 1, 0, 1, 2)  # span 2 columns
        layout.addWidget(style_panel, 1, 2)

    def _create_placeholder(self, name: str, color: str) -> QWidget:
        """Create a placeholder widget with border and color for visualization."""
        widget = QWidget()
        widget.setStyleSheet(
            f"background-color: {color}; border: 2px solid black; border-radius: 4px;"
        )
        widget.setMinimumSize(200, 150)
        return widget
