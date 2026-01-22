"""Menu bar component for the EasyKaraoke application."""

from pathlib import Path

from PyQt6.QtCore import pyqtSignal
from PyQt6.QtWidgets import QApplication, QFileDialog, QMenuBar, QMessageBox

from src.core.project_manager import ProjectManager
from src.ui.components.menu_bar.preferences_dialog import PreferencesDialog


class MenuBar(QMenuBar):
    """Menu bar with placeholder menus."""

    project_state_changed = pyqtSignal()
    export_video_requested = pyqtSignal()  # Signal for export video action

    def __init__(self, parent=None, project_manager: ProjectManager = None):
        """Initialize the menu bar."""
        super().__init__(parent)
        self.project_manager = project_manager or ProjectManager()
        self._setup_menus()
        self._update_menu_state()

    def _setup_menus(self):
        """Set up placeholder menus."""
        # File menu
        file_menu = self.addMenu("File")

        new_action = file_menu.addAction("New Project")
        new_action.setShortcut("Ctrl+N")
        new_action.setToolTip("Crear un nuevo proyecto de karaoke (Ctrl+N)")
        new_action.triggered.connect(self._new_project)

        open_action = file_menu.addAction("Open Project")
        open_action.setShortcut("Ctrl+O")
        open_action.setToolTip("Abrir un proyecto existente (Ctrl+O)")
        open_action.triggered.connect(self._open_project)

        file_menu.addSeparator()

        save_action = file_menu.addAction("Save Project")
        save_action.setShortcut("Ctrl+S")
        save_action.setToolTip("Guardar el proyecto actual (Ctrl+S)")
        save_action.triggered.connect(self._save_project)

        save_as_action = file_menu.addAction("Save Project As...")
        save_as_action.setShortcut("Ctrl+Shift+S")
        save_as_action.setToolTip(
            "Guardar el proyecto en una nueva ubicación (Ctrl+Shift+S)"
        )
        save_as_action.triggered.connect(self._save_project_as)

        file_menu.addSeparator()

        export_video_action = file_menu.addAction("Export Video...")
        export_video_action.setShortcut("Ctrl+E")
        export_video_action.setToolTip("Exportar el video karaoke final (Ctrl+E)")
        export_video_action.triggered.connect(self._export_video)

        file_menu.addSeparator()
        exit_action = file_menu.addAction("Exit")
        exit_action.setShortcut("Ctrl+Q")
        exit_action.setToolTip("Salir de la aplicación (Ctrl+Q)")
        exit_action.triggered.connect(self._exit_application)

        # Edit menu
        edit_menu = self.addMenu("Edit")
        self.undo_action = edit_menu.addAction("Undo")
        self.undo_action.setShortcut("Ctrl+Z")
        self.undo_action.setToolTip("Deshacer la última acción (Ctrl+Z)")

        self.redo_action = edit_menu.addAction("Redo")
        self.redo_action.setShortcut("Ctrl+Y")
        self.redo_action.setToolTip("Rehacer la última acción deshecha (Ctrl+Y)")

        edit_menu.addSeparator()

        preferences_action = edit_menu.addAction("Preferences...")
        preferences_action.setToolTip("Configurar las preferencias de la aplicación")
        preferences_action.triggered.connect(self._show_preferences)

        # View menu
        view_menu = self.addMenu("View")
        self.zoom_in_action = view_menu.addAction("Zoom In")
        self.zoom_in_action.setShortcut("Ctrl++")
        self.zoom_in_action.setToolTip("Acercar la vista del timeline (Ctrl++)")

        self.zoom_out_action = view_menu.addAction("Zoom Out")
        self.zoom_out_action.setShortcut("Ctrl+-")
        self.zoom_out_action.setToolTip("Alejar la vista del timeline (Ctrl+-)")

        # Help menu
        help_menu = self.addMenu("Help")
        help_menu.addAction("About")

        # Store actions that need to be enabled/disabled
        self.save_action = save_action
        self.save_as_action = save_as_action
        self.export_video_action = export_video_action

    def _new_project(self):
        """Create a new project."""
        # Check for unsaved changes
        if self.project_manager.has_unsaved_changes():
            reply = QMessageBox.question(
                self,
                "Unsaved Changes",
                "You have unsaved changes. Do you want to save before creating a new project?",
                QMessageBox.StandardButton.Save
                | QMessageBox.StandardButton.Discard
                | QMessageBox.StandardButton.Cancel,
                QMessageBox.StandardButton.Save,
            )

            if reply == QMessageBox.StandardButton.Cancel:
                return
            elif reply == QMessageBox.StandardButton.Save:
                success, error_message = self.project_manager.save_project()
                if not success:
                    QMessageBox.warning(
                        self,
                        "Error",
                        f"Failed to save project. Cannot create new project.\n\n{error_message or 'Unknown error'}",
                    )
                    return

        project_dir = QFileDialog.getExistingDirectory(
            self, "Select Directory for New Project"
        )

        if not project_dir:
            return

        project_path = Path(project_dir)

        if self.project_manager.create_new_project(project_path):
            QMessageBox.information(
                self,
                "Project Created",
                f"Project created successfully at:\n{project_path}",
            )
            self._update_menu_state()
            self.project_state_changed.emit()
        else:
            QMessageBox.warning(
                self,
                "Cannot Create Project",
                f"Failed to create project in:\n{project_path}\n\n"
                "The directory may already contain a project file (project.json).\n"
                "Please choose a different directory or remove the existing project file.",
            )

    def _open_project(self):
        """Open an existing project."""
        # Check for unsaved changes
        if self.project_manager.has_unsaved_changes():
            reply = QMessageBox.question(
                self,
                "Unsaved Changes",
                "You have unsaved changes. Do you want to save before opening another project?",
                QMessageBox.StandardButton.Save
                | QMessageBox.StandardButton.Discard
                | QMessageBox.StandardButton.Cancel,
                QMessageBox.StandardButton.Save,
            )

            if reply == QMessageBox.StandardButton.Cancel:
                return
            elif reply == QMessageBox.StandardButton.Save:
                success, error_message = self.project_manager.save_project()
                if not success:
                    QMessageBox.warning(
                        self,
                        "Error",
                        f"Failed to save project. Cannot open another project.\n\n{error_message or 'Unknown error'}",
                    )
                    return

        project_dir = QFileDialog.getExistingDirectory(self, "Select Project Directory")

        if not project_dir:
            return

        project_path = Path(project_dir)

        success, error_message = self.project_manager.open_project(project_path)
        if success:
            QMessageBox.information(
                self,
                "Project Opened",
                f"Project opened successfully:\n{project_path}",
            )
            self._update_menu_state()
            self.project_state_changed.emit()
        else:
            QMessageBox.critical(
                self,
                "Cannot Open Project",
                f"Failed to open project from:\n{project_path}\n\n{error_message or 'Unknown error'}",
            )

    def _save_project(self):
        """Save the current project."""
        if not self.project_manager.is_project_open:
            QMessageBox.warning(
                self,
                "No Project Open",
                "No project is currently open.\n\nPlease create a new project or open an existing one.",
            )
            return

        success, error_message = self.project_manager.save_project()
        if success:
            QMessageBox.information(
                self, "Project Saved", "The project has been saved successfully."
            )
        else:
            QMessageBox.critical(
                self,
                "Save Error",
                f"Failed to save the project.\n\n{error_message or 'Unknown error'}",
            )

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

    def _update_menu_state(self):
        """Update menu actions state based on project status."""
        has_project = self.project_manager.is_project_open

        # Enable/disable actions that require a project
        self.save_action.setEnabled(has_project)
        self.save_as_action.setEnabled(has_project)
        self.export_video_action.setEnabled(has_project)
        self.undo_action.setEnabled(has_project)
        self.redo_action.setEnabled(has_project)
        self.zoom_in_action.setEnabled(has_project)
        self.zoom_out_action.setEnabled(has_project)

    def _show_preferences(self):
        """Show preferences dialog."""
        dialog = PreferencesDialog(self, project_manager=self.project_manager)
        dialog.exec()

    def _export_video(self):
        """Export karaoke video."""
        if not self.project_manager.is_project_open:
            QMessageBox.warning(
                self,
                "No Project Open",
                "No project is currently open.\n\nPlease create a new project or open an existing one.",
            )
            return

        # Emit signal for main window to handle
        # (main window has access to lyrics_model and media_file_path)
        self.export_video_requested.emit()

    def _exit_application(self):
        """Close the application."""
        # Check for unsaved changes
        if self.project_manager.has_unsaved_changes():
            reply = QMessageBox.question(
                self,
                "Unsaved Changes",
                "You have unsaved changes. Do you want to save before exiting?",
                QMessageBox.StandardButton.Save
                | QMessageBox.StandardButton.Discard
                | QMessageBox.StandardButton.Cancel,
                QMessageBox.StandardButton.Save,
            )

            if reply == QMessageBox.StandardButton.Cancel:
                return
            elif reply == QMessageBox.StandardButton.Save:
                success, error_message = self.project_manager.save_project()
                if not success:
                    QMessageBox.warning(
                        self,
                        "Error",
                        f"Failed to save project. Cannot exit.\n\n{error_message or 'Unknown error'}",
                    )
                    return

        QApplication.instance().quit()
