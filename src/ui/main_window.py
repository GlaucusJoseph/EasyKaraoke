"""Main window for the EasyKaraoke application."""

from PySide6.QtCore import QEvent, Qt
from PySide6.QtGui import QKeyEvent
from PySide6.QtWidgets import (
    QApplication,
    QGridLayout,
    QMainWindow,
    QMessageBox,
    QWidget,
)

from src.core.project_manager import ProjectManager
from src.models import LyricsModel
from src.ui.components import (
    ControlPanel,
    LyricsEditor,
    MenuBar,
    PreviewPanel,
    StylePanel,
    TimelineWidget,
)
from src.ui.dialogs import ManualSyncDialog
from src.ui.dialogs.export_video_dialog import ExportVideoDialog
from src.utils.translator import TranslationManager


class MainWindow(QMainWindow):
    """Main application window."""

    def __init__(self, translation_manager: TranslationManager = None):
        """Initialize the main window."""
        super().__init__()
        self.project_manager = ProjectManager()
        self.translation_manager = translation_manager
        self._setup_ui()
        self._connect_signals()
        self._update_project_state()

    def _connect_signals(self):
        """Connect project manager signals."""
        self.project_manager.auto_save_status_changed.connect(self._update_save_status)
        # Connect MenuBar export_video_requested signal
        self.menu_bar.export_video_requested.connect(self._on_export_video_requested)

        # Connect ControlPanel export_video_requested signal
        self.control_panel.export_video_requested.connect(
            self._on_export_video_requested
        )
        # Connect ControlPanel playback_speed_changed signal to VideoPreview
        self.control_panel.playback_speed_changed.connect(
            self.preview.set_playback_speed
        )
        # Connect ControlPanel file_loaded signal to VideoPreview
        self.control_panel.file_loaded.connect(self.preview.load_file)
        # TEMPORARILY DISABLED FOR DEBUGGING: Timeline waveform loading
        # self.control_panel.file_loaded.connect(self.timeline_widget.load_waveform)
        # TEMPORARILY DISABLED FOR DEBUGGING: Timeline duration setup
        # self.control_panel.file_loaded_with_duration.connect(
        #     self._on_file_loaded_with_duration
        # )
        # TEMPORARILY DISABLED FOR DEBUGGING: Connect LyricsEditor blocks_parsed signal to TimelineWidget
        # self.lyrics_editor.blocks_parsed.connect(self.timeline_widget.update_blocks)
        # Preview blocks processing - TESTING (reactivated to identify problem)
        self.lyrics_editor.blocks_parsed.connect(self.preview.update_blocks)
        # StylePanel blocks processing - Using QueuedConnection to prevent blocking
        self.lyrics_editor.blocks_parsed.connect(
            self.style_panel.set_blocks_model, Qt.ConnectionType.QueuedConnection
        )
        # ControlPanel blocks connection - REACTIVATED
        self.lyrics_editor.blocks_parsed.connect(
            lambda model: self.control_panel.set_has_blocks(model.count() > 0)
        )
        # Connect ControlPanel manual_sync_requested signal
        self.control_panel.manual_sync_requested.connect(self._on_manual_sync_requested)
        # Connect ControlPanel preview_generation_requested signal
        self.control_panel.preview_generation_requested.connect(
            self._on_preview_generation_requested
        )
        # TEMPORARILY DISABLED FOR DEBUGGING: Preview-Timeline connections
        # self.preview.duration_changed.connect(self.timeline_widget.set_duration)
        # self.preview.position_changed.connect(self.timeline_widget.set_position)
        # self.timeline_widget.seek_requested.connect(self.preview.set_position)
        # TEMPORARILY DISABLED FOR DEBUGGING: Timeline-StylePanel connection
        # self.timeline_widget.block_selected.connect(self.style_panel.set_selected_block)
        # Connect StylePanel style_changed signal to save styles
        self.style_panel.style_changed.connect(self._on_style_changed)

    def _on_file_loaded_with_duration(self, file_path: str, duration: float):
        """Handle file loaded with duration info to set timeline duration immediately."""
        # Set duration in timeline widget immediately so it shows the timeline/waveform
        self.timeline_widget.set_duration(duration)
        # Also set initial position to 0
        self.timeline_widget.set_position(0.0)

    def _setup_ui(self):
        """Set up the user interface."""
        self.setWindowTitle(self.tr("EasyKaraoke"))
        self.setMinimumSize(1200, 800)

        # Add menu bar
        self.menu_bar = MenuBar(
            self,
            project_manager=self.project_manager,
            translation_manager=self.translation_manager,
        )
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
        self.preview = PreviewPanel()  # New preview system using generated preview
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
                self.setWindowTitle(f"{self.tr('EasyKaraoke')} - {project_name}")
            else:
                self.setWindowTitle(self.tr("EasyKaraoke"))
        else:
            self.setWindowTitle(self.tr("EasyKaraoke"))

        # Update save status
        if has_project:
            if self.project_manager.has_unsaved_changes():
                self._update_save_status(self.tr("Cambios sin guardar"))
            else:
                self._update_save_status(self.tr("Guardado"))
        else:
            self._update_save_status("")

        # Update components (this will also load media file if it exists in project)
        print("DEBUG: Updating preview...")
        self.preview.set_project_state(has_project)
        print("DEBUG: Preview updated ✅")

        print("DEBUG: Updating control panel...")
        self.control_panel.set_project_state(has_project)
        print("DEBUG: Control panel updated ✅")

        print("DEBUG: Updating lyrics editor...")
        self.lyrics_editor.set_project_state(has_project)
        print("DEBUG: Lyrics editor updated ✅")

        print("DEBUG: Updating timeline widget...")
        self.timeline_widget.set_project_state(has_project)
        print("DEBUG: Timeline widget updated ✅")

        print("DEBUG: Updating style panel...")
        self.style_panel.set_project_state(has_project)
        print("DEBUG: Style panel updated ✅")

        print("DEBUG: All components updated successfully! 🎉")

    def _update_save_status(self, status: str):
        """Update save status indicator in window title."""
        has_project = self.project_manager.is_project_open
        if not has_project:
            return

        project_name = self.project_manager.get_project_name()
        if project_name:
            if status:
                self.setWindowTitle(
                    f"{self.tr('EasyKaraoke')} - {project_name} [{status}]"
                )
            else:
                self.setWindowTitle(f"{self.tr('EasyKaraoke')} - {project_name}")
        else:
            if status:
                self.setWindowTitle(f"{self.tr('EasyKaraoke')} [{status}]")
            else:
                self.setWindowTitle(self.tr("EasyKaraoke"))

    def _on_manual_sync_requested(self):
        """Handle manual synchronization request from control panel."""
        # Get blocks model from lyrics editor
        project_data = self.project_manager.get_project_data()
        if not project_data:
            QMessageBox.warning(
                self,
                "Error",
                "No hay datos de proyecto disponibles.",
            )
            return

        # Get blocks from project
        blocks_data = project_data.get("blocks", [])
        if not blocks_data:
            QMessageBox.warning(
                self,
                self.tr("Error"),
                self.tr(
                    "No hay bloques de letra para sincronizar.\n"
                    "Primero escribe la letra en el editor."
                ),
            )
            return

        # Get audio file path
        audio_file = self.control_panel.get_current_file_path()
        if not audio_file:
            QMessageBox.warning(
                self,
                self.tr("Error"),
                self.tr("No hay archivo de audio cargado."),
            )
            return

        # Create blocks model from project data
        blocks_model = LyricsModel()
        blocks_model.from_dict_list(blocks_data)
        # Load style configuration so preview remains consistent during sync
        blocks_model.global_styles = project_data.get("global_styles", {}) or {}
        blocks_model.set_groups(project_data.get("groups", {}) or {})

        # Open manual sync dialog
        dialog = ManualSyncDialog(self, blocks_model, audio_file)
        dialog.sync_completed.connect(self._on_sync_completed)
        dialog.exec()

    def _on_sync_completed(self, blocks_model):
        """Handle synchronization completion."""
        # Save blocks back to project (preserve existing style configuration)
        blocks_data = blocks_model.to_dict_list()
        self.project_manager.update_project_data({"blocks": blocks_data})

        # Ensure the returned model has the project's style configuration loaded
        project_data = self.project_manager.get_project_data() or {}
        blocks_model.global_styles = project_data.get("global_styles", {}) or {}
        blocks_model.set_groups(project_data.get("groups", {}) or {})

        # Update timeline widget, video preview, and style panel
        self.timeline_widget.update_blocks(blocks_model)
        self.preview.update_blocks(blocks_model)
        self.style_panel.set_blocks_model(blocks_model)

        # Show success message
        synced_count = len(blocks_model.get_positioned_blocks())
        total_count = blocks_model.count()

        QMessageBox.information(
            self,
            self.tr("Sincronización Guardada"),
            self.tr(
                "Se han sincronizado %1 de %2 bloques.\n"
                "Los timings se han guardado en el proyecto."
            )
            % (synced_count, total_count),
        )

    def _on_style_changed(self, block_id: int):
        """Handle style change in a block."""
        # Get the blocks model from timeline widget
        blocks_model = self.timeline_widget._blocks_model
        if not blocks_model:
            return

        # Save blocks + style configuration back to project
        blocks_data = blocks_model.to_dict_list()
        update: dict = {"blocks": blocks_data}

        # Persist group styles + global styles if present on the model
        if hasattr(blocks_model, "get_groups_config"):
            update["groups"] = blocks_model.get_groups_config()
        if hasattr(blocks_model, "global_styles"):
            update["global_styles"] = blocks_model.global_styles or {}

        self.project_manager.update_project_data(update)

        # Refresh preview so group/global changes are visible immediately
        self.preview.update_blocks(blocks_model)

    def _on_export_video_requested(self):
        """Handle export video request from menu."""
        # Get project data
        project_data = self.project_manager.get_project_data()
        if not project_data:
            QMessageBox.warning(
                self,
                self.tr("Error"),
                self.tr("No hay datos de proyecto disponibles."),
            )
            return

        # Get media file path
        media_file = self.control_panel.get_current_file_path()
        if not media_file:
            QMessageBox.warning(
                self,
                self.tr("No hay archivo de media"),
                self.tr(
                    "No hay archivo de audio o video cargado.\n\n"
                    "Por favor carga un archivo de media antes de exportar."
                ),
            )
            return

        # Create blocks model from project data
        blocks_model = LyricsModel()
        blocks_data = project_data.get("blocks", [])
        blocks_model.from_dict_list(blocks_data)

        # Load style configuration
        blocks_model.global_styles = project_data.get("global_styles", {}) or {}
        blocks_model.set_groups(project_data.get("groups", {}) or {})

        # Show export dialog
        dialog = ExportVideoDialog(
            parent=self, project_manager=self.project_manager, lyrics_model=blocks_model
        )
        dialog.exec()

    def _on_preview_generation_requested(self):
        """Handle preview generation request from control panel."""
        # Get project data
        project_data = self.project_manager.get_project_data()
        if not project_data:
            QMessageBox.warning(
                self,
                self.tr("Error"),
                self.tr("No hay datos de proyecto disponibles."),
            )
            return

        # Get media file path
        media_file = self.control_panel.get_current_file_path()
        if not media_file:
            QMessageBox.warning(
                self,
                self.tr("No hay archivo de media"),
                self.tr(
                    "No hay archivo de audio o video cargado.\n\n"
                    "Por favor carga un archivo de media antes de generar el preview."
                ),
            )
            return

        # Create blocks model from project data
        blocks_model = LyricsModel()
        blocks_data = project_data.get("blocks", [])
        blocks_model.from_dict_list(blocks_data)

        # Load style configuration
        blocks_model.global_styles = project_data.get("global_styles", {}) or {}
        blocks_model.set_groups(project_data.get("groups", {}) or {})

        # Request preview generation from preview panel
        try:
            self.preview.set_media_file(media_file)
            self.preview.set_lyrics_model(blocks_model)
            self.preview.load_project_styles(project_data)

            # Trigger preview generation (this will be handled by the PreviewPanel)
            QMessageBox.information(
                self,
                self.tr("Preview Generation"),
                self.tr("Preview generation started. This may take a few moments..."),
            )
        except Exception as e:
            QMessageBox.critical(
                self,
                self.tr("Error"),
                self.tr(f"Failed to generate preview: {str(e)}"),
            )

    def keyPressEvent(self, event: QKeyEvent):
        """
        Handle keyboard shortcuts.

        Shortcuts:
        - Space: Play/Pause
        - Left/Right Arrow: Navigate between blocks in timeline
        - Up/Down Arrow: Adjust time of selected block (±0.1s)
        - Ctrl+S: Save project
        - Ctrl+O: Open project
        - Ctrl+E: Export video
        - Ctrl+N: New project
        """
        key = event.key()
        modifiers = event.modifiers()

        # Check if Ctrl is pressed
        ctrl_pressed = modifiers & Qt.KeyboardModifier.ControlModifier

        # Ctrl+S: Save project
        if ctrl_pressed and key == Qt.Key.Key_S:
            if self.project_manager.is_project_open:
                success, error_message = self.project_manager.save_project()
                if not success:
                    QMessageBox.warning(
                        self,
                        self.tr("Error al Guardar"),
                        f"{self.tr('No se pudo guardar el proyecto.')}\n\n{error_message or self.tr('Unknown error')}",
                    )
            event.accept()
            return

        # Ctrl+O: Open project
        if ctrl_pressed and key == Qt.Key.Key_O:
            self.menu_bar._open_project()
            event.accept()
            return

        # Ctrl+E: Export video
        if ctrl_pressed and key == Qt.Key.Key_E:
            if self.project_manager.is_project_open:
                self._on_export_video_requested()
            event.accept()
            return

        # Ctrl+N: New project
        if ctrl_pressed and key == Qt.Key.Key_N:
            self.menu_bar._new_project()
            event.accept()
            return

        # Space: Play/Pause toggle
        if key == Qt.Key.Key_Space:
            self._toggle_playback()
            event.accept()
            return

        # Left/Right Arrow: Navigate between blocks in timeline
        if key == Qt.Key.Key_Left:
            self._navigate_to_previous_block()
            event.accept()
            return

        if key == Qt.Key.Key_Right:
            self._navigate_to_next_block()
            event.accept()
            return

        # Up/Down Arrow: Adjust time of selected block
        if key == Qt.Key.Key_Up:
            self._adjust_selected_block_time(0.1)  # Increase by 100ms
            event.accept()
            return

        if key == Qt.Key.Key_Down:
            self._adjust_selected_block_time(-0.1)  # Decrease by 100ms
            event.accept()
            return

        # Let parent handle other keys
        super().keyPressEvent(event)

    def _toggle_playback(self):
        """Toggle between play and pause."""
        if not self.preview.current_file_path:
            return

        # Check if currently playing
        if self.preview.media_player:
            is_playing = (
                self.preview.media_player.playbackState()
                == self.preview.media_player.PlaybackState.PlayingState
            )

            if is_playing:
                self.preview.pause()
            else:
                self.preview.play()

    def _navigate_to_previous_block(self):
        """Navigate to the previous block in the timeline."""
        if not self.timeline_widget._blocks_model:
            return

        blocks = self.timeline_widget._blocks_model.get_positioned_blocks()
        if not blocks:
            return

        # Sort blocks by start time
        sorted_blocks = sorted(blocks, key=lambda b: b.start_time)

        current_block_id = self.timeline_widget._selected_block_id

        if current_block_id is None:
            # No block selected, select the first one
            if sorted_blocks:
                first_block = sorted_blocks[0]
                self.timeline_widget._selected_block_id = first_block.id
                self.timeline_widget.block_selected.emit(first_block)
                self.timeline_widget.update()
                # Seek to the block's start time
                self.preview.set_position(first_block.start_time)
        else:
            # Find current block index
            current_index = None
            for i, block in enumerate(sorted_blocks):
                if block.id == current_block_id:
                    current_index = i
                    break

            if current_index is not None and current_index > 0:
                # Select previous block
                prev_block = sorted_blocks[current_index - 1]
                self.timeline_widget._selected_block_id = prev_block.id
                self.timeline_widget.block_selected.emit(prev_block)
                self.timeline_widget.update()
                # Seek to the block's start time
                self.preview.set_position(prev_block.start_time)

    def _navigate_to_next_block(self):
        """Navigate to the next block in the timeline."""
        if not self.timeline_widget._blocks_model:
            return

        blocks = self.timeline_widget._blocks_model.get_positioned_blocks()
        if not blocks:
            return

        # Sort blocks by start time
        sorted_blocks = sorted(blocks, key=lambda b: b.start_time)

        current_block_id = self.timeline_widget._selected_block_id

        if current_block_id is None:
            # No block selected, select the first one
            if sorted_blocks:
                first_block = sorted_blocks[0]
                self.timeline_widget._selected_block_id = first_block.id
                self.timeline_widget.block_selected.emit(first_block)
                self.timeline_widget.update()
                # Seek to the block's start time
                self.preview.set_position(first_block.start_time)
        else:
            # Find current block index
            current_index = None
            for i, block in enumerate(sorted_blocks):
                if block.id == current_block_id:
                    current_index = i
                    break

            if current_index is not None and current_index < len(sorted_blocks) - 1:
                # Select next block
                next_block = sorted_blocks[current_index + 1]
                self.timeline_widget._selected_block_id = next_block.id
                self.timeline_widget.block_selected.emit(next_block)
                self.timeline_widget.update()
                # Seek to the block's start time
                self.preview.set_position(next_block.start_time)

    def _adjust_selected_block_time(self, delta: float):
        """
        Adjust the timing of the currently selected block.

        Args:
            delta: Time adjustment in seconds (positive = later, negative = earlier)
        """
        if not self.timeline_widget._blocks_model:
            return

        current_block_id = self.timeline_widget._selected_block_id
        if current_block_id is None:
            return

        block = self.timeline_widget._blocks_model.get_block(current_block_id)
        if not block or not block.is_positioned():
            return

        # Adjust both start and end time (shift the block)
        new_start_time = max(0.0, block.start_time + delta)
        new_end_time = max(
            new_start_time + 0.1, block.end_time + delta
        )  # Ensure minimum duration

        # Update the block
        self.timeline_widget._blocks_model.update_block(
            current_block_id, start_time=new_start_time, end_time=new_end_time
        )

        # Save to project
        blocks_data = self.timeline_widget._blocks_model.to_dict_list()
        self.project_manager.update_project_data({"blocks": blocks_data})

        # Update UI
        self.timeline_widget.update()
        self.preview.update_blocks(self.timeline_widget._blocks_model)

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
                self.tr("Unsaved Changes"),
                self.tr(
                    "You have unsaved changes. Do you want to save before exiting?"
                ),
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
                success, error_message = self.project_manager.save_project()
                if not success:
                    QMessageBox.warning(
                        self,
                        self.tr("Error"),
                        f"{self.tr('Failed to save project. Cannot exit.')}\n\n{error_message or self.tr('Unknown error')}",
                    )
                    event.ignore()
                    return

        # Allow closing
        event.accept()

    def changeEvent(self, event: QEvent):
        """Handle language change events."""
        if event.type() == QEvent.Type.LanguageChange:
            self._retranslate_ui()
        super().changeEvent(event)

    def _retranslate_ui(self):
        """Retranslate UI elements when language changes."""
        # Update window title
        if self.project_manager.is_project_open:
            project_name = self.project_manager.get_project_name()
            if project_name:
                self.setWindowTitle(f"{self.tr('EasyKaraoke')} - {project_name}")
            else:
                self.setWindowTitle(self.tr("EasyKaraoke"))
        else:
            self.setWindowTitle(self.tr("EasyKaraoke"))
        # Update save status
        if self.project_manager.is_project_open:
            if self.project_manager.has_unsaved_changes():
                self._update_save_status(self.tr("Cambios sin guardar"))
            else:
                self._update_save_status(self.tr("Guardado"))
        # Retranslate menu bar
        if hasattr(self, "menu_bar") and hasattr(self.menu_bar, "_retranslate_ui"):
            self.menu_bar._retranslate_ui()
        # Retranslate all child widgets recursively
        self._retranslate_child_widgets(self)

    def _retranslate_child_widgets(self, parent):
        """Recursively retranslate all child widgets."""
        # Update ControlPanel
        if hasattr(self, "control_panel") and hasattr(
            self.control_panel, "_retranslate_ui"
        ):
            try:
                self.control_panel._retranslate_ui()
            except Exception:
                pass  # Ignore errors in retranslation
        # Update MenuBar
        if hasattr(self, "menu_bar") and hasattr(self.menu_bar, "_retranslate_ui"):
            try:
                self.menu_bar._retranslate_ui()
            except Exception:
                pass  # Ignore errors in retranslation
        # Update all other child widgets
        app = QApplication.instance()
        if app:
            for widget in parent.findChildren(QWidget):
                if widget == self:  # Skip self
                    continue
                if hasattr(widget, "changeEvent"):
                    change_event = QEvent(QEvent.Type.LanguageChange)
                    QApplication.sendEvent(widget, change_event)
                # Also call _retranslate_ui if it exists
                if hasattr(widget, "_retranslate_ui"):
                    try:
                        widget._retranslate_ui()
                    except Exception:
                        pass  # Ignore errors in retranslation
