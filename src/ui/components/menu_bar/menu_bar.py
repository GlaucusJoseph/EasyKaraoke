"""Menu bar component for the EasyKaraoke application."""

import logging
from pathlib import Path

from PyQt6.QtCore import QEvent, pyqtSignal
from PyQt6.QtGui import QUndoStack
from PyQt6.QtWidgets import (
    QApplication,
    QDialog,
    QFileDialog,
    QMenuBar,
    QMessageBox,
)

from src.core.project_manager import ProjectManager
from src.core.project_media import to_project_relative
from src.core.stems import StemSet
from src.ui.components.control_panel.media_import import import_into_project
from src.ui.components.menu_bar.preferences_dialog import PreferencesDialog
from src.ui.dialogs.new_project_wizard import NewProjectWizard
from src.ui.project_error_messages import format_project_error
from src.utils.config import (
    clear_recent_projects,
    get_recent_projects,
    remove_recent_project,
)
from src.utils.translator import TranslationManager

logger = logging.getLogger(__name__)


class MenuBar(QMenuBar):
    """Menu bar with placeholder menus."""

    project_state_changed = pyqtSignal()
    export_video_requested = pyqtSignal()  # Signal for export video action
    manage_files_requested = pyqtSignal()  # File > Media files...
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
        """Build the menus; texts are set (and reset on language change) in
        ``_retranslate_ui``."""
        # File menu
        self.file_menu = self.addMenu("")

        self.new_action = self.file_menu.addAction("")
        self.new_action.setShortcut("Ctrl+N")
        self.new_action.triggered.connect(self._new_project)

        self.open_action = self.file_menu.addAction("")
        self.open_action.setShortcut("Ctrl+O")
        self.open_action.triggered.connect(self._open_project)

        # Rebuilt every time it opens so it always reflects config.json.
        self.recent_menu = self.file_menu.addMenu("")
        self.recent_menu.setToolTipsVisible(True)
        self.recent_menu.aboutToShow.connect(self._populate_recent_menu)

        self.file_menu.addSeparator()

        self.save_action = self.file_menu.addAction("")
        self.save_action.setShortcut("Ctrl+S")
        self.save_action.triggered.connect(self._save_project)

        self.manage_files_action = self.file_menu.addAction("")
        self.manage_files_action.triggered.connect(self.manage_files_requested.emit)

        self.file_menu.addSeparator()

        self.export_video_action = self.file_menu.addAction("")
        self.export_video_action.setShortcut("Ctrl+E")
        self.export_video_action.triggered.connect(self._export_video)
        # Enable by default - will be disabled if no project is open
        self.export_video_action.setEnabled(True)

        self.file_menu.addSeparator()
        self.exit_action = self.file_menu.addAction("")
        self.exit_action.setShortcut("Ctrl+Q")
        self.exit_action.triggered.connect(self._exit_application)

        # Edit menu
        self.edit_menu = self.addMenu("")
        # Undo/redo actions are (re)created in _retranslate_ui: QUndoStack bakes
        # the "Undo"/"Redo" prefix into the action when it creates it.
        self.undo_action = None
        self.redo_action = None
        self._undo_separator = self.edit_menu.addSeparator()
        self.preferences_action = self.edit_menu.addAction("")
        self.preferences_action.triggered.connect(self._show_preferences)
        if self.undo_stack is None:
            self._undo_separator.setVisible(False)

        # Help menu
        self.help_menu = self.addMenu("")
        self.about_action = self.help_menu.addAction("")

        self._retranslate_ui()

    def _rebuild_undo_actions(self) -> None:
        if self.undo_stack is None:
            return
        for old in (self.undo_action, self.redo_action):
            if old is not None:
                self.edit_menu.removeAction(old)
                old.deleteLater()
        self.undo_action = self.undo_stack.createUndoAction(self, self.tr("Undo"))
        self.undo_action.setShortcut("Ctrl+Z")
        self.redo_action = self.undo_stack.createRedoAction(self, self.tr("Redo"))
        self.redo_action.setShortcut("Ctrl+Y")
        self.edit_menu.insertAction(self._undo_separator, self.undo_action)
        self.edit_menu.insertAction(self._undo_separator, self.redo_action)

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
                        + format_project_error(error),
                    )
                    return

        wizard = NewProjectWizard(self)
        if wizard.exec() != QDialog.DialogCode.Accepted:
            return

        project_path = wizard.project_dir()

        if self.project_manager.create_new_project(project_path):
            self.project_manager.set_stems(self._import_wizard_stems(wizard, project_path))
            self.project_manager.update_project_data(
                {"lyrics_text": wizard.lyrics_text(), "song_language": wizard.song_language()}
            )
            success, error = self.project_manager.save_project()
            if not success:
                QMessageBox.warning(
                    self,
                    self.tr("Save Error"),
                    f"{self.tr('Failed to save the project.')}\n\n"
                    f"{format_project_error(error)}",
                )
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

    def _import_wizard_stems(self, wizard: NewProjectWizard, project_path: Path) -> StemSet:
        """Copy the wizard's files into <project>/media/ (originals if cancelled)."""
        stems = wizard.stem_set()
        copied = import_into_project(self, Path(project_path), stems.to_dict())
        paths = copied if copied is not None else stems.to_dict()
        return StemSet.from_dict(
            {role: to_project_relative(path, project_path) for role, path in paths.items()}
        )

    def _resolve_unsaved_before_open(self) -> bool:
        """Offer to save pending changes; False means the user cancelled."""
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
                return False
            elif reply == QMessageBox.StandardButton.Save:
                success, error = self.project_manager.save_project()
                if not success:
                    QMessageBox.warning(
                        self,
                        self.tr("Error"),
                        self.tr("Failed to save project. Cannot open another project.")
                        + "\n\n"
                        + format_project_error(error),
                    )
                    return False
        return True

    def _open_project(self):
        """Open an existing project."""
        if not self._resolve_unsaved_before_open():
            return

        project_dir = QFileDialog.getExistingDirectory(
            self, self.tr("Select Project Directory")
        )

        if not project_dir:
            return

        self._open_project_path(Path(project_dir))

    def _populate_recent_menu(self):
        """Fill the Recent Projects submenu from the persisted list."""
        self.recent_menu.clear()
        paths = get_recent_projects()
        if not paths:
            empty = self.recent_menu.addAction(self.tr("No recent projects"))
            empty.setEnabled(False)
            return

        for index, path in enumerate(paths, start=1):
            name = Path(path).name or path
            # Accelerators 1-9 for keyboard use; "&&" keeps literal ampersands.
            prefix = f"&{index}  " if index < 10 else "    "
            action = self.recent_menu.addAction(prefix + name.replace("&", "&&"))
            action.setToolTip(path)
            action.triggered.connect(
                lambda _checked=False, p=path: self._open_recent_project(p)
            )

        self.recent_menu.addSeparator()
        clear_action = self.recent_menu.addAction(self.tr("Clear Recent Projects"))
        clear_action.triggered.connect(clear_recent_projects)

    def _open_recent_project(self, path: str):
        """Open a project picked from the Recent Projects submenu."""
        project_path = Path(path)
        if not (project_path / ProjectManager.PROJECT_FILE).is_file():
            reply = QMessageBox.question(
                self,
                self.tr("Project Not Found"),
                self.tr(
                    "The project no longer exists at:\n%1\n\n"
                    "Remove it from the recent projects list?"
                ).replace("%1", path),
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.Yes,
            )
            if reply == QMessageBox.StandardButton.Yes:
                remove_recent_project(path)
            return

        if not self._resolve_unsaved_before_open():
            return

        self._open_project_path(project_path)

    def _open_project_path(self, project_path: Path):
        """Open ``project_path`` and notify listeners, or report the failure."""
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
                + format_project_error(error),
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
                f"{format_project_error(error)}",
            )

    def _update_menu_state(self):
        """Update menu actions state based on project status."""
        has_project = self.project_manager.is_project_open

        # Enable/disable actions that require a project
        if hasattr(self, "save_action"):
            self.save_action.setEnabled(has_project)
        if hasattr(self, "export_video_action"):
            self.export_video_action.setEnabled(has_project)
        if hasattr(self, "manage_files_action"):
            self.manage_files_action.setEnabled(has_project)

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
                        + format_project_error(error),
                    )
                    return

        QApplication.instance().quit()

    def changeEvent(self, event: QEvent):
        """Handle language change events."""
        if event.type() == QEvent.Type.LanguageChange:
            self._retranslate_ui()
        super().changeEvent(event)

    def _retranslate_ui(self):
        """Set every menu text in the current language."""
        self.file_menu.setTitle(self.tr("File"))
        self.edit_menu.setTitle(self.tr("Edit"))
        self.help_menu.setTitle(self.tr("Help"))
        # Its entries are rebuilt (and translated) each time it opens.
        self.recent_menu.setTitle(self.tr("Recent Projects"))

        self.new_action.setText(self.tr("New Project"))
        self.new_action.setToolTip(self.tr("Create a new karaoke project (Ctrl+N)"))
        self.open_action.setText(self.tr("Open Project"))
        self.open_action.setToolTip(self.tr("Open an existing project (Ctrl+O)"))
        self.save_action.setText(self.tr("Save Project"))
        self.save_action.setToolTip(self.tr("Save the current project (Ctrl+S)"))
        self.manage_files_action.setText(self.tr("Media Files..."))
        self.manage_files_action.setToolTip(
            self.tr("Main audio/video, vocals and music of the project")
        )
        self.export_video_action.setText(self.tr("Export Video..."))
        self.export_video_action.setToolTip(
            self.tr("Export the final karaoke video (Ctrl+E)")
        )
        self.exit_action.setText(self.tr("Exit"))
        self.exit_action.setToolTip(self.tr("Exit the application (Ctrl+Q)"))
        self.preferences_action.setText(self.tr("Preferences..."))
        self.preferences_action.setToolTip(
            self.tr("Configure application preferences")
        )
        self.about_action.setText(self.tr("About"))
        self._rebuild_undo_actions()
