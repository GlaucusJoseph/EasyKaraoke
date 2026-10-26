"""Menu bar component for the EasyKaraoke application."""

import logging
from pathlib import Path

from PyQt6.QtCore import QEvent, pyqtSignal
from PyQt6.QtGui import QUndoStack
from PyQt6.QtWidgets import QApplication, QFileDialog, QMenu, QMenuBar, QMessageBox

from src.core.project_manager import ProjectManager
from src.ui.components.menu_bar.preferences_dialog import PreferencesDialog
from src.ui.project_error_messages import format_project_error
from src.utils.translator import TranslationManager

logger = logging.getLogger(__name__)


class MenuBar(QMenuBar):
    """Menu bar with placeholder menus."""

    project_state_changed = pyqtSignal()
    export_video_requested = pyqtSignal()  # Signal for export video action
    project_saved = pyqtSignal()  # Emitted after a successful Save (no full reload)

    def __init__(
        self,
        parent=None,
        project_manager: ProjectManager = None,
        translation_manager: TranslationManager = None,
        undo_stack: QUndoStack = None,
    ):
        """Initialize the menu bar."""
        super().__init__(parent)
        self.project_manager = project_manager or ProjectManager()
        self.translation_manager = translation_manager
        self.undo_stack = undo_stack
        self._setup_menus()
        self._update_menu_state()

    def _setup_menus(self):
        """Set up placeholder menus."""
        # File menu
        file_menu = self.addMenu(self.tr("File"))

        new_action = file_menu.addAction(self.tr("New Project"))
        new_action.setShortcut("Ctrl+N")
        new_action.setToolTip(self.tr("Crear un nuevo proyecto de karaoke (Ctrl+N)"))
        new_action.triggered.connect(self._new_project)

        open_action = file_menu.addAction(self.tr("Open Project"))
        open_action.setShortcut("Ctrl+O")
        open_action.setToolTip(self.tr("Abrir un proyecto existente (Ctrl+O)"))
        open_action.triggered.connect(self._open_project)

        file_menu.addSeparator()

        save_action = file_menu.addAction(self.tr("Save Project"))
        save_action.setShortcut("Ctrl+S")
        save_action.setToolTip(self.tr("Guardar el proyecto actual (Ctrl+S)"))
        save_action.triggered.connect(self._save_project)

        file_menu.addSeparator()

        export_video_action = file_menu.addAction(self.tr("Export Video..."))
        export_video_action.setShortcut("Ctrl+E")
        export_video_action.setToolTip(
            self.tr("Exportar el video karaoke final (Ctrl+E)")
        )
        export_video_action.triggered.connect(self._export_video)
        # Enable by default - will be disabled if no project is open
        export_video_action.setEnabled(True)

        file_menu.addSeparator()
        exit_action = file_menu.addAction(self.tr("Exit"))
        exit_action.setShortcut("Ctrl+Q")
        exit_action.setToolTip(self.tr("Salir de la aplicación (Ctrl+Q)"))
        exit_action.triggered.connect(self._exit_application)

        # Edit menu
        edit_menu = self.addMenu(self.tr("Edit"))

        if self.undo_stack is not None:
            self.undo_action = self.undo_stack.createUndoAction(
                self, self.tr("Deshacer")
            )
            self.undo_action.setShortcut("Ctrl+Z")
            edit_menu.addAction(self.undo_action)

            self.redo_action = self.undo_stack.createRedoAction(
                self, self.tr("Rehacer")
            )
            self.redo_action.setShortcut("Ctrl+Y")
            edit_menu.addAction(self.redo_action)
            edit_menu.addSeparator()

        preferences_action = edit_menu.addAction(self.tr("Preferences..."))
        preferences_action.setToolTip(
            self.tr("Configurar las preferencias de la aplicación")
        )
        preferences_action.triggered.connect(self._show_preferences)

        # Help menu
        help_menu = self.addMenu(self.tr("Help"))
        help_menu.addAction(self.tr("About"))

        # Store actions that need to be enabled/disabled
        self.save_action = save_action
        self.export_video_action = export_video_action

    def _new_project(self):
        """Create a new project."""
        # Check for unsaved changes
        if self.project_manager.has_unsaved_changes():
            reply = QMessageBox.question(
                self,
                self.tr("Unsaved Changes"),
                self.tr("You have unsaved changes. Do you want to save before creating a new project?"),
                QMessageBox.StandardButton.Save
                | QMessageBox.StandardButton.Discard
                | QMessageBox.StandardButton.Cancel,
                QMessageBox.StandardButton.Save,
            )

            if reply == QMessageBox.StandardButton.Cancel:
                return
            elif reply == QMessageBox.StandardButton.Save:
                success, error = self.project_manager.save_project()
                if not success:
                    QMessageBox.warning(
                        self,
                        self.tr("Error"),
                        self.tr("Failed to save project. Cannot create new project.")
                        + "\n\n"
                        + format_project_error(self.tr, error),
                    )
                    return

        project_dir = QFileDialog.getExistingDirectory(
            self, "Select Directory for New Project"
        )

        if not project_dir:
            return

        project_path = Path(project_dir)

        if self.project_manager.create_new_project(project_path):
            self._update_menu_state()
            self.project_state_changed.emit()
        else:
            QMessageBox.warning(
                self,
                self.tr("Cannot Create Project"),
                self.tr(
                    "Failed to create project in:\n%1\n\n"
                    "The directory may already contain a project file (project.json).\n"
                    "Please choose a different directory or remove the existing project file."
                ).replace("%1", str(project_path)),
            )

    def _open_project(self):
        """Open an existing project."""
        # Check for unsaved changes
        if self.project_manager.has_unsaved_changes():
            reply = QMessageBox.question(
                self,
                self.tr("Unsaved Changes"),
                self.tr("You have unsaved changes. Do you want to save before opening another project?"),
                QMessageBox.StandardButton.Save
                | QMessageBox.StandardButton.Discard
                | QMessageBox.StandardButton.Cancel,
                QMessageBox.StandardButton.Save,
            )

            if reply == QMessageBox.StandardButton.Cancel:
                return
            elif reply == QMessageBox.StandardButton.Save:
                success, error = self.project_manager.save_project()
                if not success:
                    QMessageBox.warning(
                        self,
                        self.tr("Error"),
                        self.tr("Failed to save project. Cannot open another project.")
                        + "\n\n"
                        + format_project_error(self.tr, error),
                    )
                    return

        project_dir = QFileDialog.getExistingDirectory(
            self, self.tr("Select Project Directory")
        )

        if not project_dir:
            return

        project_path = Path(project_dir)

        success, error = self.project_manager.open_project(project_path)
        if success:
            self._update_menu_state()
            self.project_state_changed.emit()
        else:
            QMessageBox.critical(
                self,
                self.tr("Cannot Open Project"),
                self.tr("Failed to open project from:\n%1").replace("%1", str(project_path))
                + "\n\n"
                + format_project_error(self.tr, error),
            )

    def _save_project(self):
        """Save the current project."""
        if not self.project_manager.is_project_open:
            QMessageBox.warning(
                self,
                self.tr("No Project Open"),
                self.tr(
                    "No project is currently open.\n\nPlease create a new project or open an existing one."
                ),
            )
            return

        success, error = self.project_manager.save_project()
        if success:
            # Update menu state after successful save
            self._update_menu_state()
            self.project_saved.emit()
        else:
            QMessageBox.critical(
                self,
                self.tr("Save Error"),
                f"{self.tr('Failed to save the project.')}\n\n"
                f"{format_project_error(self.tr, error)}",
            )

    def _update_menu_state(self):
        """Update menu actions state based on project status."""
        has_project = self.project_manager.is_project_open

        # Enable/disable actions that require a project
        if hasattr(self, "save_action"):
            self.save_action.setEnabled(has_project)
        if hasattr(self, "export_video_action"):
            self.export_video_action.setEnabled(has_project)

    def _show_preferences(self):
        """Show preferences dialog."""
        dialog = PreferencesDialog(
            self,
            project_manager=self.project_manager,
            translation_manager=self.translation_manager,
        )
        dialog.exec()

    def _export_video(self):
        """Export karaoke video."""
        logger.debug("_export_video called from menu")

        if not self.project_manager.is_project_open:
            QMessageBox.warning(
                self,
                self.tr("No Project Open"),
                self.tr(
                    "No project is currently open.\n\nPlease create a new project or open an existing one."
                ),
            )
            return

        # Always emit signal - main window is connected to handle it
        # This is the most reliable way to ensure it works
        logger.debug("Emitting export_video_requested signal")
        self.export_video_requested.emit()

    def _exit_application(self):
        """Close the application."""
        # Check for unsaved changes
        if self.project_manager.has_unsaved_changes():
            reply = QMessageBox.question(
                self,
                self.tr("Unsaved Changes"),
                self.tr("You have unsaved changes. Do you want to save before exiting?"),
                QMessageBox.StandardButton.Save
                | QMessageBox.StandardButton.Discard
                | QMessageBox.StandardButton.Cancel,
                QMessageBox.StandardButton.Save,
            )

            if reply == QMessageBox.StandardButton.Cancel:
                return
            elif reply == QMessageBox.StandardButton.Save:
                success, error = self.project_manager.save_project()
                if not success:
                    QMessageBox.warning(
                        self,
                        self.tr("Error"),
                        self.tr("Failed to save project. Cannot exit.")
                        + "\n\n"
                        + format_project_error(self.tr, error),
                    )
                    return

        QApplication.instance().quit()

    def changeEvent(self, event: QEvent):
        """Handle language change events."""
        if event.type() == QEvent.Type.LanguageChange:
            self._retranslate_ui()
        super().changeEvent(event)

    def _retranslate_ui(self):
        """Retranslate UI elements when language changes."""
        # Retranslate menus
        for menu in self.findChildren(QMenu):
            menu_title = menu.title()
            if menu_title in ["File", "Archivo"]:
                menu.setTitle(self.tr("File"))
            elif menu_title in ["Edit", "Editar"]:
                menu.setTitle(self.tr("Edit"))
            elif menu_title in ["Help", "Ayuda"]:
                menu.setTitle(self.tr("Help"))

            # Retranslate menu actions
            for action in menu.actions():
                if action.isSeparator():
                    continue
                text = action.text().replace("&", "")  # Remove accelerator
                if "New Project" in text or "Nuevo Proyecto" in text:
                    action.setText(self.tr("New Project"))
                elif "Open Project" in text or "Abrir Proyecto" in text:
                    action.setText(self.tr("Open Project"))
                elif text in ["Save Project", "Guardar Proyecto"]:
                    action.setText(self.tr("Save Project"))
                elif "Export Video" in text or "Exportar Video" in text:
                    action.setText(self.tr("Export Video..."))
                elif text in ["Exit", "Salir"]:
                    action.setText(self.tr("Exit"))
                elif "Preferences" in text or "Preferencias" in text:
                    action.setText(self.tr("Preferences..."))
                elif text in ["About", "Acerca de"]:
                    action.setText(self.tr("About"))
