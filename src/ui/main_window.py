"""Main window for the EasyKaraoke application."""

import logging
from typing import Optional

from PyQt6.QtCore import QEvent, QSettings, Qt, pyqtSignal
from PyQt6.QtGui import QKeyEvent, QKeySequence, QShortcut, QUndoStack
from PyQt6.QtWidgets import (
    QApplication,
    QCheckBox,
    QMainWindow,
    QMessageBox,
    QProgressDialog,
    QSplitter,
    QVBoxLayout,
    QWidget,
)

from src.core.layout import assign_slots
from src.core.project_manager import ProjectManager
from src.core.timing_ops import clear_timing
from src.services.subtitles import (
    ensure_project_ass,
    subtitle_settings_from_project,
)
from src.ui.ass_live_messages import (
    ass_live_unavailable_body,
    ass_live_unavailable_title,
)
from src.ui.ass_refresh_coordinator import AssRefreshCoordinator
from src.ui.components import (
    ControlPanel,
    LyricsEditor,
    MenuBar,
    StylePanel,
    TimelineWidget,
    VideoPreview,
    WordTimingsPanel,
)
from src.ui.dialogs.export_video_dialog import ExportVideoDialog
from src.ui.dialogs.project_loading_dialog import (
    STEP_MEDIA,
    STEP_WAVEFORM,
    ProjectLoadingDialog,
)
from src.ui.main_window_auto_sync import AutoSyncMixin
from src.ui.main_window_layout import CollapsiblePanel, InspectorTabs, MainToolbar, panel
from src.ui.playback_coordinator import PlaybackCoordinator
from src.ui.project_error_messages import format_project_error
from src.ui.undo_commands import (
    SetBlockTimingCommand,
    SetWordTimingsCommand,
)
from src.utils.layout import SLOT_LOWER, SLOT_UPPER
from src.utils.translator import TranslationManager
from src.workers import AutoSyncWorker

logger = logging.getLogger(__name__)


class MainWindow(AutoSyncMixin, QMainWindow):
    """Main application window."""

    # A just-opened project finished loading its media (or had none to load).
    project_ready = pyqtSignal()

    def __init__(self, translation_manager: TranslationManager = None):
        """Initialize the main window."""
        super().__init__()
        self.project_manager = ProjectManager()
        self.translation_manager = translation_manager
        self._auto_sync_worker: Optional[AutoSyncWorker] = None
        self._auto_sync_progress_dialog: Optional[QProgressDialog] = None
        self._block_resync_worker = None
        self._block_resync_dialog: Optional[QProgressDialog] = None
        self._ass_live_degrade_notified = False
        self._bound_ass_path = None
        self._pending_edit_before = None
        self._pending_edit_block_id = None
        self._project_loading_dialog: Optional[ProjectLoadingDialog] = None
        self._pending_sync_tip_model = None
        self.undo_stack = QUndoStack(self)
        self.undo_stack.setUndoLimit(100)
        # Model the undo commands were recorded against (see _reset_undo_for_model).
        self._undo_model = None
        self._setup_ui()
        self.playback = PlaybackCoordinator(self.preview, parent=self)
        self._ass_refresh = AssRefreshCoordinator(
            refresh_callable=lambda: self._refresh_ass_live(force=True),
            debounce_ms=120,
            parent=self,
        )
        self._setup_word_timings_dock()
        self._connect_signals()
        self.refresh_project_state()

    def _connect_signals(self):
        """Connect project manager signals."""
        # Connect MenuBar export_video_requested signal
        self.menu_bar.export_video_requested.connect(self._on_export_video_requested)

        # File > Media files... and the toolbar button open the same dialog
        self.menu_bar.manage_files_requested.connect(self.control_panel.open_manage_files)
        self.control_panel.info_changed.connect(self.main_toolbar.set_files_summary)
        # Connect ControlPanel file_loaded signal to waveform and preview loading.
        self.control_panel.file_loaded.connect(
            self.timeline_widget.load_waveform_for_file
        )
        self.control_panel.file_loaded.connect(self._on_media_loaded_for_preview)
        # Project-open progress: close the loading dialog once everything is in.
        self.control_panel.media_load_status_changed.connect(self._update_project_loading)
        self.control_panel.media_loading_finished.connect(self._update_project_loading)
        self.timeline_widget.waveform_loading_finished.connect(self._update_project_loading)
        self.project_ready.connect(self._show_pending_sync_tip)
        # Connect LyricsEditor blocks_parsed signal to TimelineWidget, ControlPanel, StylePanel, Preview
        self.lyrics_editor.blocks_parsed.connect(self._reset_undo_for_model)
        self.lyrics_editor.blocks_parsed.connect(self.timeline_widget.update_blocks)
        self.lyrics_editor.blocks_parsed.connect(self.style_panel.set_blocks_model)
        self.lyrics_editor.blocks_parsed.connect(
            lambda model: self.control_panel.set_has_blocks(model.count() > 0)
        )
        self.lyrics_editor.blocks_parsed.connect(self._on_blocks_updated_for_preview)
        self.lyrics_editor.blocks_parsed.connect(self._show_sync_flow_tip_once)
        # Single transport: preview owns the player; timeline is a view.
        self.playback.position_changed.connect(
            self.timeline_widget.set_playhead_position
        )
        self.playback.duration_changed.connect(self.timeline_widget.set_duration)
        self.playback.position_changed.connect(self._sync_lyrics_highlight)
        self.timeline_widget.seek_requested.connect(self.playback.seek)
        self.timeline_widget.transport_play_requested.connect(self.playback.play)
        self.timeline_widget.transport_pause_requested.connect(self.playback.pause)
        self.timeline_widget.transport_stop_requested.connect(self.playback.stop)
        self.timeline_widget.transport_rate_requested.connect(self.playback.set_rate)
        self.timeline_widget.block_timing_preview.connect(
            self._on_block_timing_preview
        )
        self.timeline_widget.block_edit_started.connect(self._on_block_edit_started)
        self.timeline_widget.block_timing_committed.connect(
            self._on_block_timing_committed
        )
        self.timeline_widget.block_edit_cancelled.connect(
            self._on_block_edit_cancelled
        )
        self.timeline_widget.place_requested.connect(
            self._on_timeline_place_requested
        )
        self.timeline_widget.clear_timing_requested.connect(
            self._on_timeline_clear_timing_requested
        )
        self.timeline_widget.anchor_toggle_requested.connect(
            self._on_timeline_anchor_toggle_requested
        )
        self.timeline_widget.word_detail_requested.connect(
            self._on_timeline_word_detail_requested
        )
        self.timeline_widget.resync_requested.connect(self._on_block_resync_requested)
        self.word_timings_panel.word_timings_committed.connect(
            self._on_word_timings_committed
        )
        self.word_timings_panel.word_syllables_resync_requested.connect(
            self._on_word_syllables_resync_requested
        )
        self.word_timings_panel.next_dubious_requested.connect(self._jump_to_next_dubious)
        QShortcut(QKeySequence("F8"), self, activated=self._jump_to_next_dubious)
        self.timeline_widget.select_next_unpositioned_requested.connect(
            self._on_timeline_select_next_unpositioned
        )
        # Blocks mode (lyrics tab): bulk group / position edits
        blocks_view = self.lyrics_editor.blocks_view
        blocks_view.blocks_changed.connect(self._on_blocks_view_changed)
        blocks_view.place_requested.connect(self._on_timeline_place_requested)
        blocks_view.block_activated.connect(
            lambda block_id: self.timeline_widget.select_block(block_id)
        )
        self.timeline_widget.block_selected.connect(blocks_view.select_block)
        # Connect TimelineWidget block_selected signal to StylePanel
        self.timeline_widget.block_selected.connect(self.style_panel.set_selected_block)
        # Connect StylePanel style_changed signal to save styles
        self.style_panel.style_changed.connect(self._on_style_changed)
        self.style_panel.subtitle_settings_changed.connect(
            self._on_subtitle_settings_changed
        )
        self.style_panel.auto_assign_requested.connect(
            self._on_calibrate_positions_requested
        )
        self.style_panel.song_language_changed.connect(self._on_song_language_changed)

    def _setup_ui(self):
        """Set up the user interface."""
        self.setWindowTitle(self.tr("EasyKaraoke"))
        self.setMinimumSize(1200, 800)

        # Add menu bar
        self.menu_bar = MenuBar(
            self,
            project_manager=self.project_manager,
            translation_manager=self.translation_manager,
            undo_stack=self.undo_stack,
        )
        self.menu_bar.project_state_changed.connect(self.refresh_project_state)
        self.menu_bar.project_saved.connect(self.on_project_saved)
        self.setMenuBar(self.menu_bar)

        self.preview = VideoPreview()
        # Media files controller: opened from the toolbar / File menu, never shown.
        self.control_panel = ControlPanel(parent=self, project_manager=self.project_manager)
        self.control_panel.hide()
        self.lyrics_editor = LyricsEditor(project_manager=self.project_manager)
        self.timeline_widget = TimelineWidget(
            project_manager=self.project_manager,
        )
        self._hide_timeline_transport_controls()
        self.style_panel = StylePanel()

        self.main_toolbar = MainToolbar(self)
        self.addToolBar(Qt.ToolBarArea.TopToolBarArea, self.main_toolbar)
        self.main_toolbar.files_clicked.connect(self.control_panel.open_manage_files)
        self.main_toolbar.auto_sync_clicked.connect(self._on_auto_sync_requested)
        self.main_toolbar.export_clicked.connect(self._on_export_video_requested)
        self.main_toolbar.undo_clicked.connect(self.undo_stack.undo)
        self.main_toolbar.redo_clicked.connect(self.undo_stack.redo)
        self.undo_stack.canUndoChanged.connect(self._sync_undo_buttons)
        self.undo_stack.canRedoChanged.connect(self._sync_undo_buttons)
        self.control_panel.actions_available_changed.connect(
            self.main_toolbar.set_actions_enabled
        )
        self._sync_undo_buttons()

        # Video (left) | inspector tabs (right); timeline + word detail below.
        self.inspector_tabs = InspectorTabs(self.lyrics_editor, self.style_panel)
        self.top_splitter = QSplitter(Qt.Orientation.Horizontal)
        self.top_splitter.addWidget(panel(self.preview, margins=0))
        self.top_splitter.addWidget(panel(self.inspector_tabs, margins=0))
        self.top_splitter.setStretchFactor(0, 3)
        self.top_splitter.setStretchFactor(1, 2)
        self.top_splitter.setSizes([960, 560])

        self.bottom_splitter = QSplitter(Qt.Orientation.Vertical)
        self.bottom_splitter.addWidget(panel(self.timeline_widget, margins=4))

        self.main_splitter = QSplitter(Qt.Orientation.Vertical)
        self.main_splitter.addWidget(self.top_splitter)
        self.main_splitter.addWidget(self.bottom_splitter)
        self.main_splitter.setStretchFactor(0, 3)
        self.main_splitter.setStretchFactor(1, 2)
        self.main_splitter.setSizes([640, 260])

        central_widget = QWidget()
        central_layout = QVBoxLayout(central_widget)
        central_layout.setContentsMargins(8, 8, 8, 8)
        central_layout.addWidget(self.main_splitter)
        self.setCentralWidget(central_widget)

    def _sync_lyrics_highlight(self, position: float) -> None:
        """Tint the lyric paragraph of the phrase under the playhead."""
        model = self.timeline_widget.get_blocks_model()
        index = None
        if model is not None:
            for i, block in enumerate(model.get_blocks()):
                if block.is_positioned() and block.start_time <= position < block.end_time:
                    index = i
                    break
        if index != self.__dict__.get("_lyrics_highlight_index", -1):
            self._lyrics_highlight_index = index
            self.lyrics_editor.highlight_paragraph(index)

    def _sync_undo_buttons(self, *_args) -> None:
        self.main_toolbar.set_undo_state(
            self.undo_stack.canUndo(), self.undo_stack.canRedo()
        )

    def _setup_word_timings_dock(self) -> None:
        """Create the hidden bottom dock for non-modal word editing."""
        self.word_timings_panel = WordTimingsPanel(playback=self.playback, parent=self)
        # In-place panel under the timeline (kept under the historical name).
        self.word_timings_dock = CollapsiblePanel(
            self.tr("Word detail"), self.word_timings_panel
        )
        self.word_timings_dock.setObjectName("wordTimingsDock")
        self.bottom_splitter.addWidget(self.word_timings_dock)
        self.word_timings_dock.visibilityChanged.connect(
            self._on_word_timings_dock_visibility_changed
        )
        self.word_timings_panel.closed.connect(self.word_timings_dock.hide)
        self.word_timings_dock.hide()

    def _hide_timeline_transport_controls(self) -> None:
        """Keep one visible transport control set: the preview controls."""
        controls = getattr(self.timeline_widget, "controls_widget", None)
        if controls is not None:
            controls.hide()

    def refresh_project_state(self):
        """Public API: refresh UI based on current project open/dirty state."""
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
                self._update_save_status(self.tr("Unsaved changes"))
            else:
                self._update_save_status(self.tr("Saved"))
        else:
            self._update_save_status("")

        # Update menu bar state - this is critical for menu actions to work
        if hasattr(self, "menu_bar") and hasattr(self.menu_bar, "_update_menu_state"):
            self.menu_bar._update_menu_state()

        # Update components (this will also load media file if it exists in project)
        # Set project directory for preview loading
        if has_project:
            project_path = self.project_manager.get_project_path()
            if project_path:
                self.preview.set_project_dir(project_path)
        else:
            self.preview.set_project_dir(None)

        self.preview.set_project_state(has_project)
        self.control_panel.set_project_state(has_project)
        self.lyrics_editor.set_project_state(has_project)
        self.timeline_widget.set_project_state(has_project)
        self.style_panel.set_project_state(has_project)
        self.main_toolbar.set_files_enabled(bool(has_project))
        if has_project:
            project_data = self.project_manager.get_project_data() or {}
            self.style_panel.set_subtitle_settings(project_data.get("subtitle_settings"))
            self.style_panel.set_song_language(project_data.get("song_language"))

        if has_project:
            newer_version = self.project_manager.take_newer_version_notice()
            if newer_version:
                # After the loading dialog, like the other open notices.
                self.project_ready.connect(
                    lambda v=newer_version: self._warn_newer_project_version(v),
                    Qt.ConnectionType.SingleShotConnection,
                )
            self._start_project_loading()
        else:
            self._close_project_loading()

    def _warn_newer_project_version(self, version: str) -> None:
        """The project was saved by a newer EasyKaraoke: opening is fine, but
        saving here rewrites it in this version's format."""
        QMessageBox.warning(
            self,
            self.tr("Project from a newer version"),
            self.tr(
                "This project was saved with a newer version of EasyKaraoke "
                "(project format %1; this version uses %2).\n\n"
                "You can work with it, but settings this version does not know "
                "may be lost when you save. Update EasyKaraoke to keep them."
            )
            .replace("%1", version)
            .replace("%2", self.project_manager.CURRENT_VERSION),
        )

    def _project_media_loading(self) -> bool:
        return self.control_panel.is_loading_media() or self.timeline_widget.is_waveform_loading()

    def _start_project_loading(self) -> None:
        """Block the window with a progress dialog until the project's media is in.

        The media probe and the waveform run in background threads; until they
        finish the timeline and preview are empty, so acting on the project
        would be confusing. Emits ``project_ready`` when done (at once if there
        is nothing to load).
        """
        self._close_project_loading()
        if not self._project_media_loading():
            self.project_ready.emit()
            return
        dialog = ProjectLoadingDialog(self)
        dialog.finished.connect(lambda _result, d=dialog: self._on_project_loading_closed(d))
        self._project_loading_dialog = dialog
        dialog.show()
        self._update_project_loading()

    def _update_project_loading(self, *_args) -> None:
        dialog = self._project_loading_dialog
        if dialog is None:
            return
        if self.control_panel.is_loading_media():
            dialog.set_step(self.control_panel.media_load_status() or STEP_MEDIA)
        elif self.timeline_widget.is_waveform_loading():
            dialog.set_step(STEP_WAVEFORM)
        else:
            dialog.finish()

    def _close_project_loading(self) -> None:
        """Drop a loading dialog without announcing the project as ready."""
        dialog = self._project_loading_dialog
        self._project_loading_dialog = None
        if dialog is not None:
            dialog.finish()

    def _on_project_loading_closed(self, dialog: ProjectLoadingDialog) -> None:
        if dialog is not self._project_loading_dialog:
            return  # superseded or dropped by _close_project_loading
        self._project_loading_dialog = None
        self.project_ready.emit()

    def on_project_saved(self):
        """Handle project saved without reloading media/preview unnecessarily.

        This is called by MenuBar when the user saves the project (Ctrl+S).
        It updates the window title and menu state but avoids reloading
        audio files, waveform data, or the preview video.
        """
        has_project = self.project_manager.is_project_open

        # Update save status in title
        if has_project:
            if self.project_manager.has_unsaved_changes():
                self._update_save_status(self.tr("Unsaved changes"))
            else:
                self._update_save_status(self.tr("Saved"))
        else:
            self._update_save_status("")

        # Update menu bar state (enable/disable save/export)
        if hasattr(self, "menu_bar") and hasattr(self.menu_bar, "_update_menu_state"):
            self.menu_bar._update_menu_state()

    def _update_save_status(self, status: str):
        """Update save status in the top bar and the window title."""
        has_project = self.project_manager.is_project_open
        toolbar = self.__dict__.get("main_toolbar")
        if toolbar is not None:
            toolbar.set_project(
                self.project_manager.get_project_name() if has_project else None,
                status if has_project else "",
                unsaved=has_project and status == self.tr("Unsaved changes"),
            )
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

    def _on_style_changed(self, block_id: int):
        """Handle style change in a block."""
        # Get the blocks model from timeline widget
        blocks_model = self.timeline_widget.get_blocks_model()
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
        # Save global color if present
        if hasattr(blocks_model, "get_global_color"):
            update["global_color"] = blocks_model.get_global_color()
        if hasattr(blocks_model, "layout"):
            update["layout"] = dict(blocks_model.layout)

        self.project_manager.update_project_data(update)

        # Regenerates subtitles.ass (once) and reloads the live preview.
        self._refresh_ass_live(force=True)
        self._sync_preview_overlay()
        # Group renames / colors show up in the timeline and the blocks table
        self.timeline_widget.update()
        self.lyrics_editor.blocks_view.refresh()

    def _on_blocks_view_changed(self) -> None:
        """Group / slot assignments from Lyrics → Blocks."""
        self._on_style_changed(-1)
        self.style_panel.refresh()

    def _on_media_loaded_for_preview(self, file_path: str) -> None:
        """Load original media into preview for live ASS soft-subs."""
        if not file_path:
            return
        self.preview.load_live_media(file_path)
        self._apply_overlay_settings_from_project()
        self._refresh_ass_live(force=True)
        self._sync_preview_overlay()

    def _reset_undo_for_model(self, blocks_model) -> None:
        """Drop undo history recorded against a lyrics model that was replaced.

        Commands keep a reference to the model they edited. After a lyrics
        re-parse or opening a project that model is gone from the views, so
        undoing would edit an invisible object while marking blocks of the new
        one as manual.
        """
        if blocks_model is self._undo_model:
            return
        self._undo_model = blocks_model
        self.undo_stack.clear()

    def _on_blocks_updated_for_preview(self, blocks_model) -> None:
        """Refresh live overlay when lyrics blocks change."""
        self.preview.update_blocks(blocks_model)
        self._apply_overlay_settings_from_project()
        self._refresh_ass_live(force=True)

    def _show_pending_sync_tip(self) -> None:
        model, self._pending_sync_tip_model = self._pending_sync_tip_model, None
        if model is not None:
            self._show_sync_flow_tip_once(model)

    def _show_sync_flow_tip_once(self, blocks_model) -> None:
        """Explain the unified sync flow once per user installation."""
        if not blocks_model or not blocks_model.count():
            return
        if self._project_loading_dialog is not None or self._project_media_loading():
            # Not on top of the loading dialog: show it once the project is ready.
            self._pending_sync_tip_model = blocks_model
            return
        settings = QSettings("EasyKaraoke", "EasyKaraoke")
        if settings.value("sync_flow_tip_seen", False, type=bool):
            return

        box = QMessageBox(self)
        box.setWindowTitle(self.tr("Sync workflow"))
        box.setIcon(QMessageBox.Icon.Information)
        box.setText(
            self.tr(
                "Set the first and last phrase as anchors → run Auto-sync → refine by dragging "
                "on the timeline → edit words with right-click."
            )
        )
        dismiss = QCheckBox(self.tr("Don't show again"))
        box.setCheckBox(dismiss)
        box.setStandardButtons(QMessageBox.StandardButton.Ok)
        box.exec()
        if dismiss.isChecked():
            settings.setValue("sync_flow_tip_seen", True)

    def _apply_overlay_settings_from_project(self) -> None:
        """Push subtitle settings (offset/uppercase) into the live overlay."""
        settings = self._get_subtitle_settings()
        self.preview.set_overlay_settings(
            timing_offset_seconds=settings.get("timing_offset_seconds", 0.0),
            uppercase_subtitles=settings.get("uppercase_subtitles", False),
            fill_lead_seconds=settings.get("fill_lead_seconds", 0.0),
        )

    def _sync_preview_overlay(self) -> None:
        """Re-bind current timeline model to the live preview overlay."""
        blocks_model = self.timeline_widget.get_blocks_model()
        self.preview.update_blocks(blocks_model)
        self._apply_overlay_settings_from_project()

    def _on_block_timing_preview(
        self, block_id: int, start_time: float, end_time: float
    ) -> None:
        """Refresh the preview during a gesture without persisting."""
        del block_id, start_time, end_time
        self._ass_refresh.request()
        self._sync_preview_overlay()

    def _on_block_edit_started(self, block_id: int) -> None:
        """Capture the timing state before a gesture changes the model."""
        self._pending_edit_block_id = block_id
        self._pending_edit_before = self.timeline_widget.get_block_timing(block_id)

    def _on_block_edit_cancelled(self, block_id: int) -> None:
        """Discard the snapshot for a cancelled gesture."""
        if self._pending_edit_block_id == block_id:
            self._pending_edit_block_id = None
            self._pending_edit_before = None

    def _on_timing_command_applied(
        self, block_id: Optional[int] = None, *, mark_manual: bool = True
    ) -> None:
        """Persist and refresh the model after an undoable timing change."""
        blocks_model = self.timeline_widget.get_blocks_model()
        if not blocks_model:
            return
        if block_id is not None and mark_manual:
            block = blocks_model.get_block(block_id)
            if block is not None:
                block.mark_timing_source("manual")
        self.project_manager.update_project_data(
            {"blocks": blocks_model.to_dict_list()}
        )
        self._update_save_status(self.tr("Unsaved changes"))
        self._ass_refresh.request()
        self._ass_refresh.flush()
        self.timeline_widget.update()
        selected_id = self.timeline_widget.get_selected_block_id()
        if selected_id is not None:
            selected_block = blocks_model.get_block(selected_id)
            self.style_panel.set_selected_block(selected_block)
        self._refresh_open_word_timings_panel(block_id)
        self._sync_preview_overlay()

    def _on_block_timing_committed(
        self, block_id: int, start_time: float, end_time: float
    ) -> None:
        """Turn one completed timing gesture into one undo command."""
        del start_time, end_time
        after = self.timeline_widget.get_block_timing(block_id)
        before = self._pending_edit_before
        pending_block_id = self._pending_edit_block_id
        self._pending_edit_before = None
        self._pending_edit_block_id = None
        if (
            before is None
            or after is None
            or pending_block_id != block_id
            or before == after
        ):
            return
        self.undo_stack.push(
            SetBlockTimingCommand(
                model=self.timeline_widget.get_blocks_model(),
                block_id=block_id,
                before=before,
                after=after,
                on_applied=lambda: self._on_timing_command_applied(block_id),
                text=self.tr("Move phrase"),
            )
        )

    def _refresh_ass_live(self, *, force: bool = False) -> None:
        """Regenerate project ASS and bind/reload soft-subs renderer (no FFmpeg burn)."""
        blocks_model = self.timeline_widget.get_blocks_model()
        project_dir = self.project_manager.get_project_path()
        if not blocks_model or not project_dir:
            self.preview.bind_ass_live(None)
            self._bound_ass_path = None
            return
        positioned = blocks_model.get_positioned_blocks()
        if not positioned:
            self.preview.bind_ass_live(None)
            self._bound_ass_path = None
            return
        try:
            ass_path = ensure_project_ass(
                blocks_model,
                project_dir,
                self.project_manager.get_project_data(),
                force=force,
            )
        except Exception as e:  # noqa: BLE001 - ASS regeneration is best-effort; keep the editor running
            logger.warning("ensure_project_ass failed: %s", e)
            self.preview.bind_ass_live(None)
            self._bound_ass_path = None
            return
        if ass_path is None:
            self.preview.bind_ass_live(None)
            self._bound_ass_path = None
            self._maybe_notify_ass_live_degraded()
            return
        if ass_path == self._bound_ass_path:
            self.preview.reload_ass_live()
        else:
            self.preview.bind_ass_live(ass_path)
            self._bound_ass_path = ass_path
        self._maybe_notify_ass_live_degraded()

    def _maybe_notify_ass_live_degraded(self) -> None:
        """One-shot i18n notice when native ASS is unavailable (plan 2.3)."""
        if self._ass_live_degrade_notified:
            return
        try:
            if self.preview.ass_live_active():
                return
            if not self.preview.ass_live_degraded():
                return
        except Exception as exc:  # noqa: BLE001
            logger.debug("ass live degrade probe: %s", exc)
            return
        self._ass_live_degrade_notified = True
        QMessageBox.information(
            self,
            ass_live_unavailable_title(),
            ass_live_unavailable_body(),
        )

    def _get_subtitle_settings(self) -> dict:
        """Get subtitle settings from project data with safe defaults."""
        return subtitle_settings_from_project(self.project_manager.get_project_data())

    def _on_song_language_changed(self, value: str) -> None:
        """Persist Style → Global → Song language (used by the next Auto-Sync)."""
        if self.project_manager.is_project_open:
            self.project_manager.update_project_data({"song_language": value})

    def _on_subtitle_settings_changed(self, settings: dict) -> None:
        """Persist Style → Global subtitle settings and refresh the preview."""
        project_data = self.project_manager.get_project_data() or {}
        stored = dict(project_data.get("subtitle_settings") or {})
        stored.update(settings)
        update = {"subtitle_settings": stored}
        self.project_manager.update_project_data(update)

        self._update_save_status(self.tr("Unsaved changes"))
        self._apply_overlay_settings_from_project()
        self._refresh_ass_live(force=True)
        self._sync_preview_overlay()

    def _on_calibrate_positions_requested(self):
        """Auto-assign upper/lower slots by on-screen overlap (styles untouched)."""
        blocks_model = self.timeline_widget.get_blocks_model()
        positioned = blocks_model.get_positioned_blocks() if blocks_model else []
        if not positioned:
            QMessageBox.warning(
                self,
                self.tr("No synced phrases"),
                self.tr("Sync the lyrics first: positions depend on phrase timings."),
            )
            return

        offset = self._get_subtitle_settings()["timing_offset_seconds"]
        result = assign_slots(positioned, offset)
        for block in positioned:
            block.slot = result.slots.get(block.id, block.slot)
            # Slots replace legacy per-block positions
            block.styles.pop("position", None)

        self._on_style_changed(-1)
        self._refresh_selected_block_views(blocks_model)

        message = (
            self.tr("Upper: %1 phrases · Lower: %2 phrases")
            .replace("%1", str(result.count(SLOT_UPPER)))
            .replace("%2", str(result.count(SLOT_LOWER)))
        )
        if result.conflicts:
            message += "\n\n" + self.tr(
                "%1 phrases come while both lines are busy: they will appear "
                "as soon as their line is free, with less anticipation."
            ).replace("%1", str(result.conflicts))
        QMessageBox.information(self, self.tr("Positions assigned"), message)

    def _refresh_selected_block_views(self, blocks_model) -> None:
        """Reload the style panel for the selected block after bulk edits."""
        selected_id = self.timeline_widget.get_selected_block_id()
        if selected_id is not None:
            self.style_panel.set_selected_block(blocks_model.get_block(selected_id))
        self.timeline_widget.update()
        self.lyrics_editor.blocks_view.refresh()

    def _on_export_video_requested(self):
        """Handle export video request from menu."""
        # Get project data
        project_data = self.project_manager.get_project_data()
        if not project_data:
            QMessageBox.warning(
                self,
                self.tr("Error"),
                self.tr("No project data available."),
            )
            return

        # Get media file path
        media_file = self.control_panel.get_current_file_path()
        if not media_file:
            QMessageBox.warning(
                self,
                self.tr("No media file"),
                self.tr(
                    "No audio or video file loaded.\n\nPlease load a media file before exporting."
                ),
            )
            return

        # Create blocks model from project data
        from src.core.lyrics_hydrate import lyrics_model_from_project_data

        blocks_model = lyrics_model_from_project_data(project_data)

        # Show export dialog
        dialog = ExportVideoDialog(
            parent=self,
            lyrics_model=blocks_model,
            project_manager=self.project_manager,
            media_file_path=media_file,
            music_file_path=self.control_panel.get_music_file_path(),
        )
        dialog.exec()
        # The export rewrote subtitles.ass with its own lyrics choice (romaji /
        # Japanese / both); restore the project's version for the preview.
        self._refresh_ass_live(force=True)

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

        # Undo/redo timing edits
        if ctrl_pressed and key == Qt.Key.Key_Z:
            if modifiers & Qt.KeyboardModifier.ShiftModifier:
                self.undo_stack.redo()
            else:
                self.undo_stack.undo()
            event.accept()
            return

        if ctrl_pressed and key == Qt.Key.Key_Y:
            self.undo_stack.redo()
            event.accept()
            return

        # Ctrl+S: Save project
        if ctrl_pressed and key == Qt.Key.Key_S:
            if self.project_manager.is_project_open:
                success, error = self.project_manager.save_project()
                if not success:
                    QMessageBox.warning(
                        self,
                        self.tr("Save Error"),
                        f"{self.tr("Could not save the project.")}\n\n"
                        f"{format_project_error(error)}",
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

        # M: Place/reposition the selected block at the playhead
        if not ctrl_pressed and key == Qt.Key.Key_M:
            self.timeline_widget.place_selected_block_at()
            event.accept()
            return

        # N: Select the next unpositioned block; seek only if it has timings.
        if not ctrl_pressed and key == Qt.Key.Key_N:
            block = self.timeline_widget.select_next_unpositioned_block()
            if block and block.is_positioned():
                self.playback.seek(block.start_time)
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
        self.playback.toggle()

    def _on_timeline_place_requested(self, block_id: int) -> None:
        """Place a context-menu target at the current playhead."""
        if self.timeline_widget.select_block(block_id) is not None:
            self.timeline_widget.place_selected_block_at()

    def _on_timeline_clear_timing_requested(self, block_id: int) -> None:
        """Clear timings through one undoable command, after confirmation."""
        blocks_model = self.timeline_widget.get_blocks_model()
        block = blocks_model.get_block(block_id) if blocks_model else None
        if block is None:
            return
        if block.word_timings:
            reply = QMessageBox.question(
                self,
                self.tr("Clear timings"),
                self.tr(
                    "This block has karaoke word timings. "
                    "Do you want to clear them?"
                ),
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No,
            )
            if reply != QMessageBox.StandardButton.Yes:
                return

        before = self.timeline_widget.get_block_timing(block_id)
        after = clear_timing()
        if before is None or before == after:
            return
        self.undo_stack.push(
            SetBlockTimingCommand(
                model=blocks_model,
                block_id=block_id,
                before=before,
                after=after,
                on_applied=lambda: self._on_timing_command_applied(
                    block_id, mark_manual=False
                ),
                text=self.tr("Clear timings"),
            )
        )

    def _on_timeline_anchor_toggle_requested(self, block_id: int) -> None:
        """Toggle an anchor flag and persist the project model."""
        blocks_model = self.timeline_widget.get_blocks_model()
        block = blocks_model.get_block(block_id) if blocks_model else None
        if block is None:
            return
        block.anchor = not getattr(block, "anchor", False)
        self.project_manager.update_project_data(
            {"blocks": blocks_model.to_dict_list()}
        )
        self._update_save_status(self.tr("Unsaved changes"))
        self.timeline_widget.update()

    def _on_word_timings_dock_visibility_changed(self, visible: bool) -> None:
        """Give the word panel room when it opens; drop its model when closed."""
        splitter = self.__dict__.get("main_splitter")
        if splitter is not None and self.isVisible():
            total = sum(splitter.sizes())
            bottom = int(total * 0.48) if visible else 260
            splitter.setSizes([max(200, total - bottom), bottom])
        if not visible:
            self.word_timings_panel.clear()

    def _on_timeline_word_detail_requested(self, block_id: int) -> None:
        """Open word detail for a positioned block in the bottom dock."""
        blocks_model = self.timeline_widget.get_blocks_model()
        block = blocks_model.get_block(block_id) if blocks_model else None
        if block is None:
            return
        if not block.is_positioned():
            QMessageBox.warning(
                self,
                self.tr("Word detail"),
                self.tr("The block must have timings before you edit its words."),
            )
            return

        self.word_timings_panel.open_for_block(
            block,
            media_duration=self.playback.duration(),
        )
        self.word_timings_dock.show()
        self.playback.seek(block.start_time)

    def _on_word_timings_committed(
        self, block_id: int, word_timings: tuple
    ) -> None:
        """Turn a panel intent into one undoable word-timing command."""
        blocks_model = self.timeline_widget.get_blocks_model()
        block = blocks_model.get_block(block_id) if blocks_model else None
        if block is None:
            return
        before = tuple(block.word_timings)
        after = tuple(word_timings)
        if before == after:
            return
        if before and not after:
            reply = QMessageBox.question(
                self,
                self.tr("Clear word timings"),
                self.tr(
                    "Clear the word timings? Karaoke will revert to per-phrase highlighting."
                ),
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No,
            )
            if reply != QMessageBox.StandardButton.Yes:
                return
        self.undo_stack.push(
            SetWordTimingsCommand(
                model=blocks_model,
                block_id=block_id,
                before=before,
                after=after,
                on_applied=lambda: self._on_word_timing_command_applied(block_id),
                text=self.tr("Edit word timings"),
            )
        )

    def _on_word_timing_command_applied(self, block_id: int) -> None:
        """Persist a word edit and refresh both subtitle views."""
        blocks_model = self.timeline_widget.get_blocks_model()
        if not blocks_model:
            return
        self.project_manager.update_project_data(
            {"blocks": blocks_model.to_dict_list()}
        )
        self._update_save_status(self.tr("Unsaved changes"))
        self._ass_refresh.request()
        self._ass_refresh.flush()
        self.timeline_widget.update()
        self._refresh_open_word_timings_panel(block_id)
        self._sync_preview_overlay()

    def _refresh_open_word_timings_panel(self, block_id: Optional[int]) -> None:
        """Refresh the open panel after its parent block changes."""
        dock = self.__dict__.get("word_timings_dock")
        panel = self.__dict__.get("word_timings_panel")
        if dock is None or panel is None or not dock.isVisible():
            return
        if block_id is not None and panel.current_block_id() != block_id:
            return
        blocks_model = self.timeline_widget.get_blocks_model()
        block = blocks_model.get_block(block_id) if blocks_model and block_id else None
        if block is not None and block.is_positioned():
            self.playback.pause()
            panel.open_for_block(
                block,
                media_duration=self.playback.duration(),
            )

    def _on_timeline_select_next_unpositioned(self) -> None:
        """Select the next unpositioned block from the context menu."""
        block = self.timeline_widget.select_next_unpositioned_block()
        if block and block.is_positioned():
            self.playback.seek(block.start_time)

    def _navigate_to_previous_block(self):
        """Navigate to the previous block in the timeline."""
        block = self.timeline_widget.select_adjacent_positioned_block(-1)
        if block:
            self.playback.seek(block.start_time)

    def _navigate_to_next_block(self):
        """Navigate to the next block in the timeline."""
        block = self.timeline_widget.select_adjacent_positioned_block(1)
        if block:
            self.playback.seek(block.start_time)

    def _adjust_selected_block_time(self, delta: float):
        """
        Adjust the timing of the currently selected block.

        Args:
            delta: Time adjustment in seconds (positive = later, negative = earlier)
        """
        block = self.timeline_widget.shift_selected_block_time(delta)
        if not block:
            return

    def closeEvent(self, event: QEvent):
        """
        Handle window close event.

        If there are unsaved changes, ask the user if they want to save,
        discard changes, or cancel the close operation.
        Refuses while a sync worker runs so its QThread is not destroyed
        mid-run.
        """
        # Full sync or phrase re-sync: never destroy a QThread while it runs.
        if self._sync_running():
            QMessageBox.information(
                self,
                self.tr("Auto-sync in progress"),
                self.tr(
                    "Automatic sync is still in progress. Please wait for it to finish before "
                    "closing."
                ),
            )
            event.ignore()
            return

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
                success, error = self.project_manager.save_project()
                if not success:
                    QMessageBox.warning(
                        self,
                        self.tr("Error"),
                        f"{self.tr('Failed to save project. Cannot exit.')}\n\n"
                        f"{format_project_error(error)}",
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
                self._update_save_status(self.tr("Unsaved changes"))
            else:
                self._update_save_status(self.tr("Saved"))
        if hasattr(self, "word_timings_dock"):
            self.word_timings_dock.setWindowTitle(self.tr("Word detail"))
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
            except Exception:  # noqa: BLE001 - retranslation must never break a language switch
                logger.debug("Retranslation failed", exc_info=True)
        # Update MenuBar
        if hasattr(self, "menu_bar") and hasattr(self.menu_bar, "_retranslate_ui"):
            try:
                self.menu_bar._retranslate_ui()
            except Exception:  # noqa: BLE001 - retranslation must never break a language switch
                logger.debug("Retranslation failed", exc_info=True)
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
                    except Exception:  # noqa: BLE001 - retranslation must never break a language switch
                        logger.debug("Retranslation failed", exc_info=True)
