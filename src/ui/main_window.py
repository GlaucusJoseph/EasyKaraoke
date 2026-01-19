"""Main window for the EasyKaraoke application."""

from PyQt6.QtWidgets import QGridLayout, QMainWindow, QWidget

from src.core.project_manager import ProjectManager
from src.ui.components import (
    ControlPanel,
    LyricsEditor,
    MenuBar,
    StylePanel,
    TimelineWidget,
    VideoPreview,
)


class MainWindow(QMainWindow):
    """Main application window."""

    def __init__(self):
        """Initialize the main window."""
        super().__init__()
        self.project_manager = ProjectManager()
        self._setup_ui()

    def _setup_ui(self):
        """Set up the user interface."""
        self.setWindowTitle("EasyKaraoke")
        self.setMinimumSize(1200, 800)

        # Add menu bar
        menu_bar = MenuBar(self, project_manager=self.project_manager)
        self.setMenuBar(menu_bar)

        # Central widget
        central_widget = QWidget()
        self.setCentralWidget(central_widget)

        # Grid layout
        layout = QGridLayout()
        central_widget.setLayout(layout)

        # Configurar proporciones fijas de las columnas
        # Columna 0: 50%, Columna 1: 20%, Columna 2: 30%
        layout.setColumnStretch(0, 5)  # Columna 0 (Preview) - 50%
        layout.setColumnStretch(1, 2)  # Columna 1 (ControlPanel) - 20%
        layout.setColumnStretch(2, 3)  # Columna 2 (LyricsEditor) - 30%

        # Configurar proporciones fijas de las filas
        # Fila 0: 60% (Preview, ControlPanel, LyricsEditor)
        # Fila 1: 40% (TimelineWidget, StylePanel)
        layout.setRowStretch(0, 3)  # Fila 0 - 60%
        layout.setRowStretch(1, 2)  # Fila 1 - 40%

        # Create and add components
        # Row 0: Preview (col 0), ControlPanel (col 1), LyricsEditor (col 2)
        preview = VideoPreview()
        control_panel = ControlPanel()
        lyrics_editor = LyricsEditor()

        layout.addWidget(preview, 0, 0)
        layout.addWidget(control_panel, 0, 1)
        layout.addWidget(lyrics_editor, 0, 2)

        # Row 1: TimelineWidget (col 0-1, span 2), StylePanel (col 2)
        timeline_widget = TimelineWidget()
        style_panel = StylePanel()

        layout.addWidget(timeline_widget, 1, 0, 1, 2)  # span 2 columns
        layout.addWidget(style_panel, 1, 2)

    # def _create_placeholder(self, name: str, color: str) -> QWidget:
    #    """Create a placeholder widget with border and color for visualization."""
    #    widget = QWidget()
    #    widget.setStyleSheet(
    #        f"background-color: {color}; border: 2px solid black; border-radius: 4px;"
    #    )
    #    widget.setMinimumSize(200, 150)
    #    return widget
