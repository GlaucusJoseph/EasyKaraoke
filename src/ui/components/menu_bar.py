"""Menu bar component for the EasyKaraoke application."""

from PyQt6.QtWidgets import QApplication, QMenuBar


class MenuBar(QMenuBar):
    """Menu bar with placeholder menus."""

    def __init__(self, parent=None):
        """Initialize the menu bar."""
        super().__init__(parent)
        self._setup_menus()

    def _setup_menus(self):
        """Set up placeholder menus."""
        # File menu
        file_menu = self.addMenu("File")
        file_menu.addAction("New Project")
        file_menu.addAction("Open Project")
        file_menu.addAction("Save Project")
        file_menu.addSeparator()
        exit_action = file_menu.addAction("Exit")
        exit_action.triggered.connect(self._exit_application)

        # Edit menu
        edit_menu = self.addMenu("Edit")
        edit_menu.addAction("Undo")
        edit_menu.addAction("Redo")

        # View menu
        view_menu = self.addMenu("View")
        view_menu.addAction("Zoom In")
        view_menu.addAction("Zoom Out")

        # Help menu
        help_menu = self.addMenu("Help")
        help_menu.addAction("About")

    def _exit_application(self):
        """Close the application."""
        QApplication.instance().quit()
