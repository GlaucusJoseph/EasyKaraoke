"""Menu bar component for the EasyKaraoke application."""

from pathlib import Path

from PyQt6.QtWidgets import QApplication, QFileDialog, QMenuBar, QMessageBox

from src.core.project_manager import ProjectManager


class MenuBar(QMenuBar):
    """Menu bar with placeholder menus."""

    def __init__(self, parent=None, project_manager: ProjectManager = None):
        """Initialize the menu bar."""
        super().__init__(parent)
        self.project_manager = project_manager or ProjectManager()
        self._setup_menus()

    def _setup_menus(self):
        """Set up placeholder menus."""
        # File menu
        file_menu = self.addMenu("File")

        new_action = file_menu.addAction("New Project")
        new_action.triggered.connect(self._new_project)

        open_action = file_menu.addAction("Open Project")
        open_action.triggered.connect(self._open_project)

        file_menu.addSeparator()

        save_action = file_menu.addAction("Save Project")
        save_action.triggered.connect(self._save_project)

        save_as_action = file_menu.addAction("Save Project As...")
        save_as_action.triggered.connect(self._save_project_as)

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

    def _new_project(self):
        """Create a new project."""
        project_dir = QFileDialog.getExistingDirectory(
            self, "Select Directory for New Project"
        )

        if not project_dir:
            return

        project_path = Path(project_dir)

        if self.project_manager.create_new_project(project_path):
            QMessageBox.information(
                self, "Success", f"Project created successfully at:\n{project_path}"
            )
        else:
            QMessageBox.warning(
                self,
                "Error",
                "Failed to create project. The directory may already contain a project.",
            )

    def _open_project(self):
        """Open an existing project."""
        project_dir = QFileDialog.getExistingDirectory(self, "Select Project Directory")

        if not project_dir:
            return

        project_path = Path(project_dir)

        if self.project_manager.open_project(project_path):
            QMessageBox.information(
                self, "Success", f"Project opened successfully:\n{project_path}"
            )
        else:
            QMessageBox.warning(
                self,
                "Error",
                "Failed to open project. Please ensure the directory contains a valid project.json file.",
            )

    def _save_project(self):
        """Save the current project."""
        if not self.project_manager.is_project_open:
            QMessageBox.warning(self, "No Project", "No project is currently open.")
            return

        if self.project_manager.save_project():
            QMessageBox.information(self, "Success", "Project saved successfully.")
        else:
            QMessageBox.warning(self, "Error", "Failed to save project.")

    def _save_project_as(self):
        """Save the current project to a new location."""
        if not self.project_manager.is_project_open:
            QMessageBox.warning(self, "No Project", "No project is currently open.")
            return

        project_dir = QFileDialog.getExistingDirectory(
            self, "Select Directory for Project"
        )

        if not project_dir:
            return

        project_path = Path(project_dir)

        if self.project_manager.save_project_as(project_path):
            QMessageBox.information(
                self, "Success", f"Project saved successfully at:\n{project_path}"
            )
        else:
            QMessageBox.warning(
                self, "Error", "Failed to save project to the new location."
            )

    def _exit_application(self):
        """Close the application."""
        QApplication.instance().quit()
