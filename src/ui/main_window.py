"""Main window for the EasyKaraoke application."""

import json
import logging
import os
from datetime import datetime
from pathlib import Path
from typing import Optional

from PyQt6.QtCore import QEvent, QSettings, Qt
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
from src.ui.components.progress_manager import ProgressManager
from src.ui.dialogs.export_video_dialog import ExportVideoDialog
from src.ui.dialogs.subtitle_settings_dialog import SubtitleSettingsDialog
from src.ui.main_window_layout import CollapsiblePanel, InspectorTabs, MainToolbar, panel
from src.ui.main_window_preview import PreviewGenerationMixin
from src.ui.playback_coordinator import PlaybackCoordinator
from src.ui.project_error_messages import format_project_error
from src.ui.undo_commands import SetBlockTimingCommand, SetWordTimingsCommand
from src.utils.config import (
    get_auto_sync_align_engine,
    get_auto_sync_quality_mode,
    get_whisper_audio_language,
    get_whisper_model,
)
from src.utils.layout import SLOT_LOWER, SLOT_UPPER
from src.utils.translator import TranslationManager
from src.workers import AutoSyncWorker, PreviewGenerationWorker
from src.workers.auto_sync_status import AutoSyncStatus

logger = logging.getLogger(__name__)


class MainWindow(PreviewGenerationMixin, QMainWindow):
    """Main application window."""

    def __init__(self, translation_manager: TranslationManager = None):
        """Initialize the main window."""
        super().__init__()
        self.project_manager = ProjectManager()
        self.translation_manager = translation_manager
        self._preview_worker: Optional[PreviewGenerationWorker] = None
        self._preview_progress_dialog: Optional[QProgressDialog] = None
        self._preview_progress_manager: Optional[ProgressManager] = None
        self._auto_sync_worker: Optional[AutoSyncWorker] = None
        self._auto_sync_progress_dialog: Optional[QProgressDialog] = None
        self._ass_live_degrade_notified = False
        self._bound_ass_path = None
        self._pending_edit_before = None
        self._pending_edit_block_id = None
        self.undo_stack = QUndoStack(self)
        self.undo_stack.setUndoLimit(100)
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

        # Connect ControlPanel export_video_requested signal
        self.control_panel.export_video_requested.connect(
            self._on_export_video_requested
        )
        # Connect ControlPanel generate_preview_requested signal
        self.control_panel.generate_preview_requested.connect(
            self._on_generate_preview_requested
        )
        # Connect ControlPanel auto_sync_requested signal
        self.control_panel.auto_sync_requested.connect(self._on_auto_sync_requested)
        # Connect ControlPanel subtitle_settings_requested signal
        self.control_panel.subtitle_settings_requested.connect(
            self._on_subtitle_settings_requested
        )
        # Connect ControlPanel placement request to the timeline action.
        self.control_panel.place_block_requested.connect(
            self._on_place_block_requested
        )
        # Connect ControlPanel file_loaded signal to waveform and preview loading.
        self.control_panel.file_loaded.connect(
            self.timeline_widget.load_waveform_for_file
        )
        self.control_panel.file_loaded.connect(self._on_media_loaded_for_preview)
        # Connect LyricsEditor blocks_parsed signal to TimelineWidget, ControlPanel, StylePanel, Preview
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
        self.word_timings_panel.word_timings_committed.connect(
            self._on_word_timings_committed
        )
        self.word_timings_panel.next_dubious_requested.connect(self._jump_to_next_dubious)
        QShortcut(QKeySequence("F8"), self, activated=self._jump_to_next_dubious)
        self.timeline_widget.select_next_unpositioned_requested.connect(
            self._on_timeline_select_next_unpositioned
        )
        # Blocks mode (lyrics tab): bulk group / position edits
        blocks_view = self.lyrics_editor.blocks_view
        blocks_view.blocks_changed.connect(self._on_blocks_view_changed)
        blocks_view.auto_assign_requested.connect(self._on_calibrate_positions_requested)
        blocks_view.block_activated.connect(
            lambda block_id: self.timeline_widget.select_block(block_id)
        )
        self.timeline_widget.block_selected.connect(blocks_view.select_block)
        # Connect TimelineWidget block_selected signal to StylePanel
        self.timeline_widget.block_selected.connect(self.style_panel.set_selected_block)
        self.timeline_widget.block_selected.connect(
            self.control_panel.set_selected_block
        )
        # Connect StylePanel style_changed signal to save styles
        self.style_panel.style_changed.connect(self._on_style_changed)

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
        self.control_panel = ControlPanel(project_manager=self.project_manager)
        self.lyrics_editor = LyricsEditor(project_manager=self.project_manager)
        self.timeline_widget = TimelineWidget(
            project_manager=self.project_manager,
        )
        self._hide_timeline_transport_controls()
        self.style_panel = StylePanel()

        self.main_toolbar = MainToolbar(self)
        self.addToolBar(Qt.ToolBarArea.TopToolBarArea, self.main_toolbar)
        self.main_toolbar.auto_sync_clicked.connect(self.control_panel._on_auto_sync_clicked)
        self.main_toolbar.preview_clicked.connect(
            self.control_panel._on_generate_preview_clicked
        )
        self.main_toolbar.export_clicked.connect(self.control_panel._on_export_video_clicked)
        self.main_toolbar.undo_clicked.connect(self.undo_stack.undo)
        self.main_toolbar.redo_clicked.connect(self.undo_stack.redo)
        self.undo_stack.canUndoChanged.connect(self._sync_undo_buttons)
        self.undo_stack.canRedoChanged.connect(self._sync_undo_buttons)
        self.control_panel.actions_available_changed.connect(
            self.main_toolbar.set_actions_enabled
        )
        self._sync_undo_buttons()

        # Video (left) | inspector tabs (right); timeline + word detail below.
        self.inspector_tabs = InspectorTabs(
            self.lyrics_editor, self.style_panel, self.control_panel
        )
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
                self._update_save_status(self.tr("Cambios sin guardar"))
            else:
                self._update_save_status(self.tr("Guardado"))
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
                self._update_save_status(self.tr("Cambios sin guardar"))
            else:
                self._update_save_status(self.tr("Guardado"))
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
                unsaved=has_project and status == self.tr("Cambios sin guardar"),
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

    def _on_auto_sync_requested(self):
        """Run Whisper auto-sync in a worker; show progress and refresh on done."""
        blocks_model = self.timeline_widget.get_blocks_model()
        if not blocks_model:
            QMessageBox.warning(
                self,
                self.tr("Auto-sync"),
                self.tr("No hay bloques de letra. Parsea la letra primero."),
            )
            return
        blocks = blocks_model.get_blocks()
        if not blocks:
            QMessageBox.warning(
                self,
                self.tr("Auto-sync"),
                self.tr("No hay bloques de letra. Parsea la letra primero."),
            )
            return
        if not any((b.text or "").strip() for b in blocks):
            QMessageBox.warning(
                self,
                self.tr("Auto-sync"),
                self.tr("Los bloques no tienen texto. Añade la letra a los bloques."),
            )
            return
        audio_file = self.control_panel.get_current_file_path()
        if not audio_file:
            QMessageBox.warning(
                self,
                self.tr("Auto-sync"),
                self.tr("No hay archivo de audio o video cargado."),
            )
            return

        if self._auto_sync_worker and self._auto_sync_worker.isRunning():
            QMessageBox.warning(
                self,
                self.tr("Auto-sync"),
                self.tr("Ya hay una sincronización en curso."),
            )
            return

        sync_label = self.tr("Preparando Auto-sync...")
        # Cancel = discard result when align finishes (lib has no mid-run abort).
        self._auto_sync_progress_dialog = QProgressDialog(
            sync_label,
            self.tr("Descartar al terminar"),
            0,
            0,
            self,
        )
        self._auto_sync_progress_dialog.setWindowModality(Qt.WindowModality.WindowModal)
        self._auto_sync_progress_dialog.setMinimumDuration(0)
        self._auto_sync_progress_dialog.setValue(0)
        self._auto_sync_progress_dialog.setRange(0, 0)  # Indeterminate
        self._auto_sync_progress_dialog.setAutoClose(False)
        self._auto_sync_progress_dialog.setAutoReset(False)
        # Prevent closing with X so the thread is not abandoned
        flags = self._auto_sync_progress_dialog.windowFlags()
        self._auto_sync_progress_dialog.setWindowFlags(
            flags & ~Qt.WindowType.WindowCloseButtonHint
        )

        from src.core.stems import (
            StemSet,
            VocalsRequiredError,
            resolve_stems_for_alignment,
        )

        stems = (
            self.control_panel.get_stem_set()
            if hasattr(self.control_panel, "get_stem_set")
            else StemSet(
                mix=audio_file,
                vocals=(
                    self.control_panel.get_vocals_file_path()
                    if hasattr(self.control_panel, "get_vocals_file_path")
                    else None
                ),
                music=(
                    self.control_panel.get_music_file_path()
                    if hasattr(self.control_panel, "get_music_file_path")
                    else None
                ),
            )
        )
        has_vocals = bool(stems.vocals and os.path.isfile(stems.vocals))
        align_engine = get_auto_sync_align_engine(has_vocals=has_vocals)
        try:
            choice = resolve_stems_for_alignment(stems, align_engine=align_engine)
        except VocalsRequiredError:
            reply = QMessageBox.question(
                self,
                self.tr("Stem de voz no encontrado"),
                self.tr(
                    "El motor fonético IPA requiere una pista de voz separada (vocals).\n\n"
                    "¿Deseas continuar la sincronización usando la mezcla con el motor grafémico de reserva?"
                ),
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.Yes,
            )
            if reply == QMessageBox.StandardButton.Yes:
                align_engine = "grapheme"
                choice = resolve_stems_for_alignment(stems, align_engine=align_engine)
            else:
                return
        except Exception as exc:  # noqa: BLE001
            QMessageBox.warning(
                self,
                self.tr("Auto-sync"),
                self.tr("No se pudo resolver el audio de sync: {err}").format(
                    err=exc
                ),
            )
            return

        whisper_lang = get_whisper_audio_language()
        if whisper_lang in (None, "auto", ""):
            whisper_lang = None
        audio_meta = choice.to_report()
        if align_engine == "karaoke":
            audio_meta.update(self._karaoke_audio_meta(stems, choice))
        self._auto_sync_worker = AutoSyncWorker(
            lyrics_model=blocks_model,
            audio_path=choice.path,
            language=whisper_lang,
            model_name=get_whisper_model() or "base",
            quality_mode=get_auto_sync_quality_mode(),
            audio_source=choice.audio_source,
            audio_meta=audio_meta,
            align_engine=align_engine,
        )
        self._auto_sync_worker.progress_updated.connect(self._on_auto_sync_progress)
        self._auto_sync_worker.sync_finished.connect(self._on_auto_sync_finished)
        self._auto_sync_progress_dialog.canceled.connect(
            self._on_auto_sync_cancel_requested
        )
        self._auto_sync_worker.start()
        self._auto_sync_progress_dialog.show()

    def _karaoke_audio_meta(self, stems, choice) -> dict:
        """Mix + validated vocals for the hybrid engine; cache dir for separation."""
        mix = stems.mix if stems.mix and os.path.isfile(stems.mix) else None
        vocals = stems.vocals if choice.stem_role_used == "vocals" else None
        project_dir = getattr(self.project_manager, "current_project_path", None)
        if isinstance(project_dir, (str, Path)):
            cache_dir = Path(project_dir) / "files-used" / "autosync_stems"
        else:
            cache_dir = Path.home() / ".easykaraoke" / "autosync_stems"
        return {
            "mix_path": mix,
            "vocals_path": vocals,
            "separation_cache_dir": str(cache_dir),
        }

    def _on_auto_sync_progress(self, status_code: str):
        """Translate AutoSyncWorker status codes into progress dialog text."""
        dialog = self._auto_sync_progress_dialog
        if dialog is None:
            return
        labels = {
            AutoSyncStatus.LOADING_MODEL: self.tr("Cargando modelos de alineación..."),
            AutoSyncStatus.SEPARATING: self.tr("Separando la voz de la mezcla..."),
            AutoSyncStatus.ESTIMATING_SPEECH: self.tr(
                "Estimando línea temporal de voz..."
            ),
            AutoSyncStatus.ALIGNING: self.tr("Alineando letra al audio..."),
            AutoSyncStatus.MAPPING: self.tr("Aplicando tiempos a los bloques..."),
            # Legacy aliases (same tokens as LOADING_MODEL / ALIGNING)
            AutoSyncStatus.LOADING_WHISPER: self.tr("Cargando modelos de alineación..."),
            AutoSyncStatus.TRANSCRIBING: self.tr("Alineando letra al audio..."),
        }
        dialog.setLabelText(labels.get(status_code, status_code))

    @staticmethod
    def _mark_auto_sync_provenance(blocks_model) -> None:
        """Mark positioned non-manual results as auto-synchronized."""
        for block in blocks_model.get_blocks():
            if block.is_positioned() and block.timing_source != "manual":
                block.mark_timing_source("auto")

    def _on_auto_sync_cancel_requested(self):
        """User asked to discard the sync result; align may still finish running."""
        if self._auto_sync_worker:
            self._auto_sync_worker.cancel()
        dialog = self._auto_sync_progress_dialog
        if dialog is not None:
            dialog.setLabelText(
                self.tr(
                    "Descartando resultado… el alineador no se puede interrumpir; "
                    "cuando termine, no se aplicarán cambios."
                )
            )
            dialog.setCancelButton(None)

    def _show_auto_sync_quality_summary(self, quality_report: object) -> None:
        """Show post-sync quality counts; optionally jump to first dubious block."""
        counts = {"exact": 0, "partial": 0, "failed": 0}
        dubious: list = []
        if isinstance(quality_report, dict):
            counts = quality_report.get("counts") or counts
            dubious = list(quality_report.get("dubious_block_ids") or [])

        msg = self.tr(
            "Alineación completada.\n\n"
            "Exactos: {exact}\n"
            "Parciales / dudosos: {partial}\n"
            "Fallidos: {failed}\n"
            "Palabras de baja confianza: {low_conf}\n"
            "Audio usado: {audio_source}\n\n"
            "{tip}\n"
            "Puedes refinar arrastrando las frases en el timeline."
        ).format(
            tip=(
                self.tr(
                    "Consejo: revisa las palabras dudosas. Si fijas una frase "
                    "como ancla y repites el Auto-sync, el resto se realinea "
                    "respetándola."
                )
                if isinstance(quality_report, dict)
                and quality_report.get("align_engine") == "karaoke"
                else self.tr(
                    "Consejo: una pista de vocales y marcar a mano la 1ª y última "
                    "frase suelen mejorar intro/outro."
                )
            ),
            exact=counts.get("exact", 0),
            partial=counts.get("partial", 0),
            failed=counts.get("failed", 0),
            low_conf=(
                quality_report.get("low_conf_word_count")
                if isinstance(quality_report, dict)
                else None
            )
            or 0,
            audio_source=(
                quality_report.get("audio_source")
                if isinstance(quality_report, dict)
                else None
            )
            or "main",
        )

        if isinstance(quality_report, dict) and quality_report.get("vocals_separated"):
            msg += "\n\n" + self.tr(
                "La voz se separó automáticamente de la mezcla (se guarda en "
                "files-used/autosync_stems para la próxima vez)."
            )
        if isinstance(quality_report, dict) and quality_report.get("windows_fallback"):
            msg += "\n\n" + self.tr(
                "Aviso: se usó equal-split de respaldo (sin intervalos de voz "
                "claros). Revisa los bloques dudosos."
            )
        if isinstance(quality_report, dict):
            step = quality_report.get("degradation_step")
            if step == "no_anchors":
                msg += "\n\n" + self.tr(
                    "Aviso: no había anclas de 1ª/última frase; se usó el "
                    "respaldo de ventanas y el resultado queda dudoso. "
                    "Marca esas frases para un orden garantizado."
                )
            elif step == "global_failed":
                msg += "\n\n" + self.tr(
                    "Aviso: un tramo de alineación global falló y se degradó "
                    "a ventanas. Revisa los bloques dudosos."
                )
            elif step == "phonetic_unavailable":
                msg += "\n\n" + self.tr(
                    "Aviso: el alineador fonético falló o no estuvo disponible; "
                    "se degradó al alineador grafémico habitual."
                )
        if (
            isinstance(quality_report, dict)
            and quality_report.get("vocals_reject_reason") == "duration_mismatch"
        ):
            msg += "\n\n" + self.tr(
                "Aviso: el stem de vocales se descartó porque su duración no "
                "coincide con la mezcla. Se alineó contra la mezcla."
            )
        if (
            isinstance(quality_report, dict)
            and quality_report.get("vocals_offset_applied")
        ):
            offset = quality_report.get("vocals_offset_estimated_s")
            msg += "\n\n" + self.tr(
                "Aviso: se corrigió automáticamente el desfase del stem de "
                "vocales ({offset:.3f} s) y los tiempos quedaron en el reloj "
                "de la mezcla."
            ).format(offset=float(offset or 0.0))
        if isinstance(quality_report, dict) and quality_report.get(
            "vocals_reject_reason"
        ) in {
            "duration_probe_failed",
            "offset_unreliable",
            "offset_out_of_range",
        }:
            msg += "\n\n" + self.tr(
                "Aviso: el stem de vocales se descartó porque su desfase no "
                "pudo validarse con seguridad. Se alineó contra la mezcla."
            )

        if dubious:
            box = QMessageBox(self)
            box.setWindowTitle(self.tr("Auto-sync"))
            box.setIcon(QMessageBox.Icon.Information)
            box.setText(msg)
            word_targets = (
                list(quality_report.get("dubious_word_targets") or [])
                if isinstance(quality_report, dict)
                else []
            )
            go_btn = box.addButton(
                self.tr("Ir a la primera palabra dudosa")
                if word_targets
                else self.tr("Ir al primer bloque dudoso"),
                QMessageBox.ButtonRole.AcceptRole,
            )
            box.addButton(QMessageBox.StandardButton.Ok)
            box.exec()
            if box.clickedButton() is go_btn:
                self._jump_to_dubious_review(
                    quality_report if isinstance(quality_report, dict) else {},
                    dubious,
                )
        else:
            QMessageBox.information(self, self.tr("Auto-sync"), msg)

    def _jump_to_dubious_review(
        self, quality_report: dict, dubious_block_ids: list
    ) -> None:
        """Select the first dubious word (or block) and seek the playhead there."""
        targets = list(quality_report.get("dubious_word_targets") or [])
        word_index = None
        if targets:
            block_id = int(targets[0]["block_id"])
            word_index = int(targets[0]["word_index"])
        elif dubious_block_ids:
            block_id = int(dubious_block_ids[0])
        else:
            return
        self._focus_word(block_id, word_index)

    def _jump_to_next_dubious(self) -> None:
        """F8 / panel button: next dubious word after the playhead (wraps)."""
        from src.core.review import next_dubious_target

        model = self.timeline_widget.get_blocks_model()
        if not model:
            return
        target = next_dubious_target(model.get_blocks(), self.playback.position())
        if target is None:
            self._update_save_status(self.tr("No quedan palabras dudosas"))
            return
        self._focus_word(target.block_id, target.word_index)

    def _focus_word(self, block_id: int, word_index: Optional[int]) -> None:
        """Select a block, open the word panel on ``word_index`` and seek there."""
        self.timeline_widget.select_block(block_id)
        model = self.timeline_widget.get_blocks_model()
        block = model.get_block(block_id) if model else None
        if block is None or not block.is_positioned():
            return
        seek_to = float(block.start_time)
        if (
            word_index is not None
            and block.word_timings
            and 0 <= word_index < len(block.word_timings)
        ):
            seek_to = float(block.word_timings[word_index].start_time)
            panel = self.__dict__.get("word_timings_panel")
            dock = self.__dict__.get("word_timings_dock")
            if panel is not None and dock is not None:
                panel.open_for_block(
                    block,
                    media_duration=self.playback.duration(),
                    focus_word_index=word_index,
                )
                dock.show()
        self.playback.seek(seek_to)

    def _on_auto_sync_finished(
        self, success: bool, message: str, blocks_data: object = None
    ):
        """Handle auto-sync worker completion; apply result on the GUI thread."""
        worker = self._auto_sync_worker
        discarded = bool(worker and worker.was_cancelled)
        quality_report = worker.quality_report if worker is not None else None

        dialog = self._auto_sync_progress_dialog
        if dialog is not None:
            try:
                dialog.close()
            except (AttributeError, RuntimeError):
                pass
            self._auto_sync_progress_dialog = None

        if self._auto_sync_worker:
            self._auto_sync_worker = None

        # Contrato 2.2: never apply if cancel was requested (even if data slipped through).
        if success and isinstance(blocks_data, list) and not discarded:
            blocks_model = self.timeline_widget.get_blocks_model()
            if blocks_model:
                # Apply synced timings only on the GUI thread (never from QThread).
                blocks_model.from_dict_list(blocks_data)
                self._mark_auto_sync_provenance(blocks_model)
                blocks_data_saved = blocks_model.to_dict_list()
                self.project_manager.update_project_data({"blocks": blocks_data_saved})
                from src.core.lyrics_hydrate import apply_project_styles_to_lyrics_model

                project_data = self.project_manager.get_project_data() or {}
                apply_project_styles_to_lyrics_model(blocks_model, project_data)
                self.timeline_widget.update_blocks(blocks_model)
                self.style_panel.set_blocks_model(blocks_model)
                self.lyrics_editor.blocks_view.set_model(blocks_model)
            self._show_auto_sync_quality_summary(quality_report)
            project_dir = getattr(self.project_manager, "current_project_path", None)
            self._write_sync_report(quality_report, project_dir)
        elif discarded or message == AutoSyncStatus.CANCELLED:
            QMessageBox.information(
                self,
                self.tr("Auto-sync"),
                self.tr(
                    "Sincronización cancelada. No se aplicaron cambios.\n\n"
                    "Nota: el alineador no permite cancelar a mitad del proceso; "
                    "solo se descarta el resultado al terminar."
                ),
            )
        else:
            failed_detail = AutoSyncStatus.parse_failed(message)
            detail = failed_detail if failed_detail is not None else message
            QMessageBox.warning(
                self,
                self.tr("Auto-sync"),
                self.tr("Error al sincronizar: ") + detail,
            )

    def _write_sync_report(self, report: object, project_dir: Optional[Path]) -> None:
        """Persiste el reporte de la corrida de auto-sync como sidecar JSON."""
        if not isinstance(report, dict):
            return
        if not isinstance(project_dir, (str, Path)):
            logger.warning(
                "Auto-sync report not persisted: project has no saved directory"
            )
            return
        try:
            reports_dir = Path(project_dir) / "sync_reports"
            reports_dir.mkdir(parents=True, exist_ok=True)
            ts = datetime.now().strftime("%Y%m%d_%H%M%S")
            engine = report.get("align_engine", "unknown")
            lang = report.get("align_language", "unknown")
            source = report.get("align_language_source", "unknown")
            fname = f"{ts}_{engine}_{lang}_{source}.json"
            (reports_dir / fname).write_text(
                json.dumps(report, indent=2, ensure_ascii=False),
                encoding="utf-8",
            )
        except OSError as exc:
            logger.warning("Failed to persist auto-sync report: %s", exc)
            reports_dir = Path(project_dir) / "sync_reports"
            reports_dir.mkdir(parents=True, exist_ok=True)
            ts = datetime.now().strftime("%Y%m%d_%H%M%S")
            engine = report.get("align_engine", "unknown")
            lang = report.get("align_language", "unknown")
            source = report.get("align_language_source", "unknown")
            fname = f"{ts}_{engine}_{lang}_{source}.json"
            (reports_dir / fname).write_text(
                json.dumps(report, indent=2, ensure_ascii=False),
                encoding="utf-8",
            )
        except OSError as exc:
            logger.warning("Failed to persist auto-sync report: %s", exc)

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

        # Generate ASS file automatically (but NOT preview video)
        # Preview video is only generated when user clicks "Generar Preview" button
        if (
            self.project_manager.is_project_open
            and self.control_panel.get_current_file_path()
        ):
            project_dir = self.project_manager.get_project_path()
            if project_dir:
                try:
                    ensure_project_ass(
                        blocks_model,
                        project_dir,
                        self.project_manager.get_project_data(),
                        force=True,
                    )
                    logger.info("ASS file updated after style change")
                except Exception as e:
                    logger.warning(f"Could not generate ASS file: {e}")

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

    def _on_blocks_updated_for_preview(self, blocks_model) -> None:
        """Refresh live overlay when lyrics blocks change."""
        self.preview.update_blocks(blocks_model)
        self._apply_overlay_settings_from_project()
        self._refresh_ass_live(force=True)

    def _show_sync_flow_tip_once(self, blocks_model) -> None:
        """Explain the unified sync flow once per user installation."""
        if not blocks_model or not blocks_model.count():
            return
        settings = QSettings("EasyKaraoke", "EasyKaraoke")
        if settings.value("sync_flow_tip_seen", False, type=bool):
            return

        box = QMessageBox(self)
        box.setWindowTitle(self.tr("Flujo de sincronización"))
        box.setIcon(QMessageBox.Icon.Information)
        box.setText(
            self.tr(
                "Coloca la primera y la última frase como anclas → "
                "ejecuta Auto-sync → refina arrastrando en el timeline → "
                "edita las palabras con click derecho."
            )
        )
        dismiss = QCheckBox(self.tr("No mostrar de nuevo"))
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
        self._update_save_status(self.tr("Cambios sin guardar"))
        self._ass_refresh.request()
        self._ass_refresh.flush()
        self.timeline_widget.update()
        selected_id = self.timeline_widget.get_selected_block_id()
        if selected_id is not None:
            selected_block = blocks_model.get_block(selected_id)
            self.style_panel.set_selected_block(selected_block)
            self.control_panel.set_selected_block(selected_block)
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
                text=self.tr("Mover frase"),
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
        except Exception as e:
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
            ass_live_unavailable_title(self.tr),
            ass_live_unavailable_body(self.tr),
        )

    def _get_subtitle_settings(self) -> dict:
        """Get subtitle settings from project data with safe defaults."""
        return subtitle_settings_from_project(self.project_manager.get_project_data())

    def _on_subtitle_settings_requested(self):
        """Open subtitle settings dialog and persist changes."""
        current = self._get_subtitle_settings()
        dialog = SubtitleSettingsDialog(
            parent=self,
            advance_subtitles=current["advance_subtitles"],
            uppercase_subtitles=current["uppercase_subtitles"],
            fill_lead_seconds=current["fill_lead_seconds"],
        )
        if dialog.exec() != dialog.DialogCode.Accepted:
            return

        new_cfg = dialog.get_settings()
        update = {
            "subtitle_settings": {
                "advance_subtitles": bool(new_cfg.get("advance_subtitles", False)),
                "uppercase_subtitles": bool(new_cfg.get("uppercase_subtitles", False)),
                "fill_lead_seconds": new_cfg["fill_lead_seconds"],
            }
        }
        self.project_manager.update_project_data(update)

        # Regenerate ASS if we have a model loaded (affects preview/export)
        blocks_model = self.timeline_widget.get_blocks_model()
        project_dir = self.project_manager.get_project_path()
        if blocks_model and project_dir:
            try:
                ensure_project_ass(
                    blocks_model,
                    project_dir,
                    self.project_manager.get_project_data(),
                    force=True,
                )
            except Exception as e:
                logger.warning(f"Could not regenerate ASS after settings change: {e}")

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
                        self.tr("Error al Guardar"),
                        f"{self.tr('No se pudo guardar el proyecto.')}\n\n"
                        f"{format_project_error(self.tr, error)}",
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

    def _on_place_block_requested(self):
        """Place the selected unpositioned block at the current playhead."""
        self.timeline_widget.place_selected_block_at()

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
        self._update_save_status(self.tr("Cambios sin guardar"))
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
                self.tr("Detalle de palabras"),
                self.tr("El bloque debe tener tiempos antes de editar sus palabras."),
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
                self.tr("Borrar timings de palabras"),
                self.tr(
                    "¿Borrar los timings de palabras? "
                    "El karaoke volverá al resaltado por frase."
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
                text=self.tr("Editar timings de palabras"),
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
        self._update_save_status(self.tr("Cambios sin guardar"))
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
        Cancels/waits for auto-sync and preview workers so QThreads are not
        destroyed while running.
        """
        # Wait for auto-sync worker so we don't destroy QThread while it's running
        if self._auto_sync_worker and self._auto_sync_worker.isRunning():
            QMessageBox.information(
                self,
                self.tr("Auto-sync en curso"),
                self.tr(
                    "La sincronización automática sigue en curso. "
                    "Por favor espere a que termine antes de cerrar."
                ),
            )
            event.ignore()
            return

        # Cancel + wait preview worker (ordered shutdown)
        if self._preview_worker and self._preview_worker.isRunning():
            if self._preview_progress_dialog is not None:
                try:
                    self._preview_progress_dialog.close()
                except (AttributeError, RuntimeError):
                    pass
                self._preview_progress_dialog = None
            if not self._shutdown_preview_worker(timeout_ms=8000):
                QMessageBox.warning(
                    self,
                    self.tr("Preview en curso"),
                    self.tr(
                        "La generación de preview no terminó a tiempo. "
                        "Espere un momento e intente cerrar de nuevo."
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
                        f"{format_project_error(self.tr, error)}",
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
