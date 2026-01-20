"""Main window for the EasyKaraoke application."""

from PyQt6.QtCore import QEvent
from PyQt6.QtWidgets import QGridLayout, QMainWindow, QMessageBox, QWidget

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
        self._connect_signals()
        self._update_project_state()

    def _connect_signals(self):
        """Connect project manager signals."""
        self.project_manager.auto_save_status_changed.connect(self._update_save_status)
        # Connect ControlPanel file_loaded signal to VideoPreview and TimelineWidget
        self.control_panel.file_loaded.connect(self.preview.load_file)
        self.control_panel.file_loaded.connect(self.timeline_widget.load_waveform)
        # Connect LyricsEditor blocks_parsed signal to TimelineWidget and ControlPanel
        self.lyrics_editor.blocks_parsed.connect(self.timeline_widget.update_blocks)
        self.lyrics_editor.blocks_parsed.connect(
            lambda model: self.control_panel.set_has_blocks(model.count() > 0)
        )
        # Connect ControlPanel manual_sync_requested signal
        self.control_panel.manual_sync_requested.connect(self._on_manual_sync_requested)
        # Connect VideoPreview signals to TimelineWidget
        self.preview.duration_changed.connect(self.timeline_widget.set_duration)
        self.preview.position_changed.connect(self.timeline_widget.set_position)
        # Connect TimelineWidget seek signal to VideoPreview
        self.timeline_widget.seek_requested.connect(self.preview.set_position)

    def _setup_ui(self):
        """Set up the user interface."""
        self.setWindowTitle("EasyKaraoke")
        self.setMinimumSize(1200, 800)

        # Add menu bar
        self.menu_bar = MenuBar(self, project_manager=self.project_manager)
        self.menu_bar.project_state_changed.connect(self._update_project_state)
        self.setMenuBar(self.menu_bar)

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
        self.preview = VideoPreview()
        self.control_panel = ControlPanel(project_manager=self.project_manager)
        self.lyrics_editor = LyricsEditor(project_manager=self.project_manager)

        layout.addWidget(self.preview, 0, 0)
        layout.addWidget(self.control_panel, 0, 1)
        layout.addWidget(self.lyrics_editor, 0, 2)

        # Row 1: TimelineWidget (col 0-1, span 2), StylePanel (col 2)
        self.timeline_widget = TimelineWidget(project_manager=self.project_manager)
        self.style_panel = StylePanel()

        layout.addWidget(self.timeline_widget, 1, 0, 1, 2)  # span 2 columns
        layout.addWidget(self.style_panel, 1, 2)

    def _update_project_state(self):
        """Update UI state based on project status."""
        has_project = self.project_manager.is_project_open

        # Update window title
        if has_project:
            project_name = self.project_manager.get_project_name()
            if project_name:
                self.setWindowTitle(f"EasyKaraoke - {project_name}")
            else:
                self.setWindowTitle("EasyKaraoke")
        else:
            self.setWindowTitle("EasyKaraoke")

        # Update save status
        if has_project:
            if self.project_manager.has_unsaved_changes():
                self._update_save_status("Cambios sin guardar")
            else:
                self._update_save_status("Guardado")
        else:
            self._update_save_status("")

        # Update components (this will also load media file if it exists in project)
        self.preview.set_project_state(has_project)
        self.control_panel.set_project_state(has_project)
        self.lyrics_editor.set_project_state(has_project)
        self.timeline_widget.set_project_state(has_project)
        self.style_panel.set_project_state(has_project)

    def _update_save_status(self, status: str):
        """Update save status indicator in window title."""
        has_project = self.project_manager.is_project_open
        if not has_project:
            return

        project_name = self.project_manager.get_project_name()
        if project_name:
            if status:
                self.setWindowTitle(f"EasyKaraoke - {project_name} [{status}]")
            else:
                self.setWindowTitle(f"EasyKaraoke - {project_name}")
        else:
            if status:
                self.setWindowTitle(f"EasyKaraoke [{status}]")
            else:
                self.setWindowTitle("EasyKaraoke")

    def _on_manual_sync_requested(self):
        """Handle manual synchronization request from control panel."""
        # TODO: Open manual sync dialog/window (Fase 6, step 2)
        # For now, just show a placeholder message
        QMessageBox.information(
            self,
            "Sincronización Manual",
            "La ventana de sincronización manual se implementará en el siguiente paso.",
        )

    def closeEvent(self, event: QEvent):
        """
        Handle window close event.

        If there are unsaved changes, ask the user if they want to save,
        discard changes, or cancel the close operation.
        """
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
                # Cancel closing
                event.ignore()
                return
            elif reply == QMessageBox.StandardButton.Save:
                # Save and close
                if not self.project_manager.save_project():
                    QMessageBox.warning(
                        self,
                        "Error",
                        "Failed to save project. Cannot exit.",
                    )
                    event.ignore()
                    return

        # Allow closing
        event.accept()
