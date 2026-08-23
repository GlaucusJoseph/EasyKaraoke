"""Main window for the EasyKaraoke application."""

import logging
from pathlib import Path
from typing import Optional

from PyQt6.QtCore import QEvent, Qt, QThread, pyqtSignal
from PyQt6.QtGui import QKeyEvent
from PyQt6.QtWidgets import (
    QApplication,
    QGridLayout,
    QMainWindow,
    QMessageBox,
    QProgressDialog,
    QWidget,
)

from src.core.project_manager import ProjectManager
from src.core.subtitle_generator import SubtitleGenerator
from src.core.video_generator import VideoGenerationError, VideoGenerator
from src.models import LyricsModel
from src.ui.components import (
    ControlPanel,
    LyricsEditor,
    MenuBar,
    StylePanel,
    TimelineWidget,
    VideoPreview,
)
from src.ui.components.progress_manager import ProgressManager
from src.ui.dialogs import ManualSyncDialog
from src.ui.dialogs.bulk_apply_styles_dialog import BulkApplyStylesDialog
from src.ui.dialogs.export_video_dialog import ExportVideoDialog
from src.ui.dialogs.subtitle_settings_dialog import SubtitleSettingsDialog
from src.utils.config import get_whisper_audio_language, get_whisper_model
from src.utils.translator import TranslationManager

logger = logging.getLogger(__name__)


class PreviewGenerationWorker(QThread):
    """Worker thread for generating preview video in background.

    Holds a cloned LyricsModel so the UI model is only read on the GUI thread.
    """

    # Signals
    progress_updated = pyqtSignal(float, str)  # progress (0.0-1.0), status message
    preview_finished = pyqtSignal(bool, str)  # success, message

    def __init__(
        self,
        lyrics_model: LyricsModel,
        media_file_path: str,
        project_dir: Path,
        ass_file_path: str,
    ):
        """Initialize preview generation worker.

        Args:
            lyrics_model: LyricsModel instance (cloned immediately; UI model unused after)
            media_file_path: Path to source media file
            project_dir: Project directory where preview will be saved
            ass_file_path: Path to ASS subtitle file
        """
        super().__init__()
        self._lyrics_model = lyrics_model.clone()
        self.media_file_path = media_file_path
        self.project_dir = project_dir
        self.ass_file_path = ass_file_path
        self._cancelled = False

    def cancel(self):
        """Request cancellation of the preview generation."""
        self._cancelled = True
        logger.info("Preview generation cancellation requested")

    @property
    def was_cancelled(self) -> bool:
        return self._cancelled

    def run(self):
        """Run preview generation in background thread."""
        try:
            if self._cancelled:
                self.preview_finished.emit(False, "Generación cancelada")
                return

            logger.info(f"Starting preview generation: {self.media_file_path}")

            # Create video generator on the snapshot only
            video_generator = VideoGenerator(self._lyrics_model)

            # Generate preview video with FFmpeg subtitles
            video_generator.generate_video(
                media_file_path=self.media_file_path,
                output_path="dummy.mp4",  # Will be overridden by is_preview=True
                is_preview=True,
                project_dir=self.project_dir,
                ass_file_path=self.ass_file_path,
                use_ffmpeg_subtitles=True,
                progress_callback=self._on_progress,
            )

            if self._cancelled:
                self.preview_finished.emit(False, "Generación cancelada")
                # Try to clean up partial file (with retry logic)
                preview_file = self.project_dir / "preview.mp4"
                if preview_file.exists():
                    import time

                    max_retries = 5
                    for retry in range(max_retries):
                        try:
                            preview_file.unlink()
                            logger.info("Partial preview file deleted")
                            break
                        except PermissionError:
                            if retry < max_retries - 1:
                                time.sleep(0.5)  # Wait 500ms before retry
                                logger.debug(
                                    f"Retrying to delete preview file (attempt {retry + 1}/{max_retries})"
                                )
                            else:
                                logger.warning(
                                    f"Could not delete partial preview file after {max_retries} attempts: file may be in use"
                                )
                        except Exception as e:
                            logger.warning(
                                f"Could not delete partial preview file: {e}"
                            )
                            break
            else:
                self.preview_finished.emit(True, "Preview generado exitosamente!")
                logger.info("Preview generation completed successfully")

        except VideoGenerationError as e:
            logger.error(f"Preview generation error: {e}")
            self.preview_finished.emit(False, f"Error al generar preview: {e}")
        except Exception as e:
            logger.exception("Unexpected error during preview generation")
            self.preview_finished.emit(False, f"Error inesperado: {e}")

    def _on_progress(self, progress: float, status: str):
        """Handle progress updates from video generator."""
        if not self._cancelled:
            self.progress_updated.emit(progress, status)


class AutoSyncWorker(QThread):
    """Worker thread for Whisper auto-sync (sync_lyrics_to_audio).

    Works on a cloned LyricsModel so the UI model is never mutated off-thread.
    On success, emits serialized blocks for the GUI to apply.
    """

    progress_updated = pyqtSignal(str)  # status message
    # success, message, blocks_data (list[dict] | None)
    sync_finished = pyqtSignal(bool, str, object)

    def __init__(
        self,
        lyrics_model: LyricsModel,
        audio_path: str,
        language: Optional[str] = None,
        model_name: str = "base",
    ):
        super().__init__()
        # Snapshot on the caller (GUI) thread before start(); never hold UI model.
        self._lyrics_model = lyrics_model.clone_for_sync()
        self.audio_path = audio_path
        self.language = language
        self.model_name = model_name
        self._cancelled = False

    def cancel(self):
        """Request discard of result when Whisper finishes (cannot abort mid-run)."""
        self._cancelled = True

    @property
    def was_cancelled(self) -> bool:
        """True if cancel/discard was requested (result must not be applied)."""
        return self._cancelled

    def run(self):
        try:
            if self._cancelled:
                self.sync_finished.emit(False, "Cancelado", None)
                return
            self.progress_updated.emit("Cargando modelo Whisper...")
            from src.core.auto_sync import sync_lyrics_to_audio

            if self._cancelled:
                self.sync_finished.emit(False, "Cancelado", None)
                return
            self.progress_updated.emit("Transcribiendo audio...")
            sync_lyrics_to_audio(
                self._lyrics_model,
                self.audio_path,
                language=self.language,
                model_name=self.model_name,
            )
            if self._cancelled:
                # Contrato 2.2: cancel tras Whisper → no entregar datos a la UI.
                self.sync_finished.emit(False, "Cancelado", None)
                return
            self.sync_finished.emit(True, "OK", self._lyrics_model.to_dict_list())
        except Exception as e:
            logger.exception("Auto-sync failed")
            self.sync_finished.emit(False, str(e), None)


class MainWindow(QMainWindow):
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
        self._setup_ui()
        self._connect_signals()
        self._update_project_state()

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
        # Connect ControlPanel calibrate_positions_requested signal
        self.control_panel.calibrate_positions_requested.connect(
            self._on_calibrate_positions_requested
        )
        # Connect ControlPanel subtitle_settings_requested signal
        self.control_panel.subtitle_settings_requested.connect(
            self._on_subtitle_settings_requested
        )
        # Connect ControlPanel bulk_apply_styles_requested signal
        self.control_panel.bulk_apply_styles_requested.connect(
            self._on_bulk_apply_styles_requested
        )
        # Connect ControlPanel file_loaded signal to TimelineWidget
        # Note: preview.load_file is NOT connected - we only load the generated preview video
        # The preview is loaded automatically when project_dir is set
        # Timeline now loads audio independently using load_audio_file()
        # VERIFICADO: Timeline carga el archivo original directamente, no depende del preview
        # - Funciona incluso si preview.mp4 no existe
        # - Funciona cuando el preview está en estado "sin preview"
        # - No hay conexiones de señales entre preview y timeline
        self.control_panel.file_loaded.connect(self.timeline_widget.load_audio_file)
        # Connect LyricsEditor blocks_parsed signal to TimelineWidget, ControlPanel, and StylePanel
        # Note: preview.update_blocks is no longer used - subtitles are in the preview video
        self.lyrics_editor.blocks_parsed.connect(self.timeline_widget.update_blocks)
        self.lyrics_editor.blocks_parsed.connect(self.style_panel.set_blocks_model)
        self.lyrics_editor.blocks_parsed.connect(
            lambda model: self.control_panel.set_has_blocks(model.count() > 0)
        )
        # Connect ControlPanel manual_sync_requested signal
        self.control_panel.manual_sync_requested.connect(self._on_manual_sync_requested)
        # NOTE: Timeline and Preview are now completely independent - no connections between them
        # Timeline loads audio directly via load_audio_file() when file is loaded
        # Preview only shows the generated preview video with subtitles
        # VERIFICADO: Las siguientes conexiones fueron ELIMINADAS para lograr independencia:
        # - self.preview.duration_changed.connect(self.timeline_widget.set_duration) [ELIMINADA]
        # - self.preview.position_changed.connect(self.timeline_widget.set_position) [ELIMINADA]
        # - self.timeline_widget.seek_requested.connect(self.preview.set_position) [ELIMINADA]
        # Connect TimelineWidget block_selected signal to StylePanel
        self.timeline_widget.block_selected.connect(self.style_panel.set_selected_block)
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
        )
        self.menu_bar.project_state_changed.connect(self._update_project_state)
        # Set main window reference for direct method calls
        self.menu_bar._main_window = self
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
        # Merge with defaults to ensure all required fields exist
        from src.utils.style_utils import DEFAULT_GLOBAL_STYLES, deep_merge

        loaded_global_styles = project_data.get("global_styles", {}) or {}
        blocks_model.global_styles = deep_merge(
            DEFAULT_GLOBAL_STYLES, loaded_global_styles
        )
        blocks_model.set_groups(project_data.get("groups", {}) or {})
        # Load global color if present
        if "global_color" in project_data:
            blocks_model.set_global_color(project_data["global_color"])

        # Open manual sync dialog
        # VERIFIED: ManualSyncDialog has its own independent QMediaPlayer
        # - No conflicts with main window's timeline widget media player
        # - Dialog and main timeline operate completely independently
        # - Each component manages its own audio playback
        dialog = ManualSyncDialog(self, blocks_model, audio_file)
        dialog.sync_completed.connect(self._on_sync_completed)
        dialog.exec()

    def _on_sync_completed(self, blocks_model):
        """Handle synchronization completion."""
        # Save blocks back to project (preserve existing style configuration)
        blocks_data = blocks_model.to_dict_list()
        self.project_manager.update_project_data({"blocks": blocks_data})

        # Ensure the returned model has the project's style configuration loaded
        # Merge with defaults to ensure all required fields exist
        from src.utils.style_utils import DEFAULT_GLOBAL_STYLES, deep_merge

        project_data = self.project_manager.get_project_data() or {}
        loaded_global_styles = project_data.get("global_styles", {}) or {}
        blocks_model.global_styles = deep_merge(
            DEFAULT_GLOBAL_STYLES, loaded_global_styles
        )
        blocks_model.set_groups(project_data.get("groups", {}) or {})
        # Load global color if present
        if "global_color" in project_data:
            blocks_model.set_global_color(project_data["global_color"])

        # Update timeline widget, video preview, and style panel
        self.timeline_widget.update_blocks(blocks_model)
        # preview.update_blocks is no longer used - subtitles are in the preview video
        self.style_panel.set_blocks_model(blocks_model)

        # Show success message
        synced_count = len(blocks_model.get_positioned_blocks())
        total_count = blocks_model.count()

        QMessageBox.information(
            self,
            self.tr("Sincronización Guardada"),
            self.tr(
                "Se han sincronizado {0} de {1} bloques.\n"
                "Los timings se han guardado en el proyecto."
            ).format(synced_count, total_count),
        )

    def _on_auto_sync_requested(self):
        """Run Whisper auto-sync in a worker; show progress and refresh on done."""
        blocks_model = self.timeline_widget._blocks_model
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

        using_vocals = bool(self.control_panel.get_vocals_file_path())
        sync_label = (
            self.tr("Sincronizando con Whisper (usando archivo de vocales)...")
            if using_vocals
            else self.tr("Sincronizando con Whisper (usando archivo principal)...")
        )
        # Cancel = discard result when Whisper finishes (lib has no mid-run abort).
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

        # Prefer vocals-only file for better Whisper accuracy; fall back to main file
        vocals_file = self.control_panel.get_vocals_file_path()
        sync_audio = vocals_file if vocals_file else audio_file

        whisper_lang = get_whisper_audio_language()
        if whisper_lang in (None, "auto", ""):
            whisper_lang = None
        self._auto_sync_worker = AutoSyncWorker(
            lyrics_model=blocks_model,
            audio_path=sync_audio,
            language=whisper_lang,
            model_name=get_whisper_model() or "base",
        )
        self._auto_sync_worker.progress_updated.connect(
            self._auto_sync_progress_dialog.setLabelText
        )
        self._auto_sync_worker.sync_finished.connect(self._on_auto_sync_finished)
        self._auto_sync_progress_dialog.canceled.connect(
            self._on_auto_sync_cancel_requested
        )
        self._auto_sync_worker.start()
        self._auto_sync_progress_dialog.show()

    def _on_auto_sync_cancel_requested(self):
        """User asked to discard the sync result; Whisper may still finish running."""
        if self._auto_sync_worker:
            self._auto_sync_worker.cancel()
        dialog = self._auto_sync_progress_dialog
        if dialog is not None:
            dialog.setLabelText(
                self.tr(
                    "Descartando resultado… Whisper no se puede interrumpir; "
                    "cuando termine, no se aplicarán cambios."
                )
            )
            dialog.setCancelButton(None)

    def _on_auto_sync_finished(
        self, success: bool, message: str, blocks_data: object = None
    ):
        """Handle auto-sync worker completion; apply result on the GUI thread."""
        worker = self._auto_sync_worker
        discarded = bool(worker and worker.was_cancelled)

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
            blocks_model = self.timeline_widget._blocks_model
            if blocks_model:
                # Apply synced timings only on the GUI thread (never from QThread).
                blocks_model.from_dict_list(blocks_data)
                blocks_data_saved = blocks_model.to_dict_list()
                self.project_manager.update_project_data({"blocks": blocks_data_saved})
                from src.utils.style_utils import DEFAULT_GLOBAL_STYLES, deep_merge

                project_data = self.project_manager.get_project_data() or {}
                blocks_model.global_styles = deep_merge(
                    DEFAULT_GLOBAL_STYLES,
                    project_data.get("global_styles", {}) or {},
                )
                blocks_model.set_groups(project_data.get("groups", {}) or {})
                if "global_color" in project_data:
                    blocks_model.set_global_color(project_data["global_color"])
                self.timeline_widget.update_blocks(blocks_model)
                self.style_panel.set_blocks_model(blocks_model)
            QMessageBox.information(
                self,
                self.tr("Auto-sync"),
                self.tr(
                    "Sincronización completada. Puedes refinar con sincronización manual."
                ),
            )
        elif discarded or message == "Cancelado":
            QMessageBox.information(
                self,
                self.tr("Auto-sync"),
                self.tr(
                    "Sincronización cancelada. No se aplicaron cambios.\n\n"
                    "Nota: Whisper no permite cancelar a mitad de la transcripción; "
                    "solo se descarta el resultado al terminar."
                ),
            )
        else:
            QMessageBox.warning(
                self,
                self.tr("Auto-sync"),
                self.tr("Error al sincronizar: ") + message,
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
        # Save global color if present
        if hasattr(blocks_model, "get_global_color"):
            update["global_color"] = blocks_model.get_global_color()

        self.project_manager.update_project_data(update)

        # Generate ASS file automatically (but NOT preview video)
        # Preview video is only generated when user clicks "Generar Preview" button
        if (
            self.project_manager.is_project_open
            and self.control_panel.get_current_file_path()
        ):
            # Generate ASS file only (no preview video)
            project_dir = self.project_manager.get_project_path()
            if project_dir:
                try:
                    settings = self._get_subtitle_settings()
                    subtitle_generator = SubtitleGenerator(
                        blocks_model,
                        project_dir,
                        timing_offset_seconds=settings["timing_offset_seconds"],
                        uppercase=settings["uppercase_subtitles"],
                    )
                    subtitle_generator.generate_ass_file()
                    logger.info("ASS file updated after style change")
                except Exception as e:
                    logger.warning(f"Could not generate ASS file: {e}")

    def _get_subtitle_settings(self) -> dict:
        """Get subtitle settings from project data with safe defaults."""
        data = self.project_manager.get_project_data() or {}
        cfg = data.get("subtitle_settings", {}) or {}
        advance = bool(cfg.get("advance_subtitles", False))
        uppercase = bool(cfg.get("uppercase_subtitles", False))
        offset = -1.5 if advance else 0.0
        return {
            "advance_subtitles": advance,
            "uppercase_subtitles": uppercase,
            "timing_offset_seconds": offset,
        }

    def _on_subtitle_settings_requested(self):
        """Open subtitle settings dialog and persist changes."""
        current = self._get_subtitle_settings()
        dialog = SubtitleSettingsDialog(
            parent=self,
            advance_subtitles=current["advance_subtitles"],
            uppercase_subtitles=current["uppercase_subtitles"],
        )
        if dialog.exec() != dialog.DialogCode.Accepted:
            return

        new_cfg = dialog.get_settings()
        update = {
            "subtitle_settings": {
                "advance_subtitles": bool(new_cfg.get("advance_subtitles", False)),
                "uppercase_subtitles": bool(new_cfg.get("uppercase_subtitles", False)),
            }
        }
        self.project_manager.update_project_data(update)

        # Regenerate ASS if we have a model loaded (affects preview/export)
        blocks_model = self.timeline_widget._blocks_model
        project_dir = self.project_manager.get_project_path()
        if blocks_model and project_dir:
            try:
                settings = self._get_subtitle_settings()
                subtitle_generator = SubtitleGenerator(
                    blocks_model,
                    project_dir,
                    timing_offset_seconds=settings["timing_offset_seconds"],
                    uppercase=settings["uppercase_subtitles"],
                )
                subtitle_generator.generate_ass_file(force=True)
            except Exception as e:
                logger.warning(f"Could not regenerate ASS after settings change: {e}")

    def _on_bulk_apply_styles_requested(self):
        """Open bulk apply styles dialog and persist changes."""
        blocks_model = self.timeline_widget._blocks_model
        if not blocks_model:
            QMessageBox.warning(
                self,
                self.tr("Error"),
                self.tr("No hay bloques disponibles."),
            )
            return

        dialog = BulkApplyStylesDialog(parent=self, lyrics_model=blocks_model)
        dialog.styles_applied.connect(lambda: self._on_style_changed(-1))
        dialog.exec()

    def _on_calibrate_positions_requested(self):
        """Calibrate subtitle positions for all blocks (Bottom/Center alternation)."""
        blocks_model = self.timeline_widget._blocks_model
        if not blocks_model:
            QMessageBox.warning(
                self,
                self.tr("Sin bloques"),
                self.tr("No hay bloques disponibles para calibrar."),
            )
            return

        blocks = blocks_model.get_blocks()
        if not blocks:
            QMessageBox.warning(
                self,
                self.tr("Sin bloques"),
                self.tr("No hay bloques disponibles para calibrar."),
            )
            return

        presets = [
            {"x": 50, "y": 85},  # Bottom
            {"x": 50, "y": 50},  # Center
        ]

        for idx, block in enumerate(blocks):
            block.style_mode = "individual"
            if not isinstance(getattr(block, "styles", None), dict):
                block.styles = {}
            block.styles["position"] = presets[idx % 2].copy()

        # Persist changes (blocks + group/global styles)
        self._on_style_changed(-1)

        # Refresh StylePanel if a block is selected
        try:
            selected_id = getattr(self.timeline_widget, "_selected_block_id", None)
            if selected_id and hasattr(blocks_model, "get_block"):
                self.style_panel.set_selected_block(blocks_model.get_block(selected_id))
        except Exception:
            pass

        QMessageBox.information(
            self,
            self.tr("Calibración completada"),
            self.tr(
                "Se calibraron las posiciones de todos los bloques:\n"
                "- Estilo: Individual\n"
                "- Posición alternada: Bottom / Center\n\n"
                "Solo se modificó la posición; los timings no cambiaron."
            ),
        )

    def _generate_preview(self, blocks_model: LyricsModel):
        """Generate preview video with subtitles.

        Args:
            blocks_model: LyricsModel instance with blocks and styles
        """
        if not self.project_manager.is_project_open:
            return

        project_dir = self.project_manager.get_project_path()
        if not project_dir:
            return

        media_file_path = self.control_panel.get_current_file_path()
        if not media_file_path:
            logger.warning("No media file loaded, cannot generate preview")
            return

        # Check if there are positioned blocks
        positioned_blocks = blocks_model.get_positioned_blocks()
        if not positioned_blocks:
            logger.info("No positioned blocks, skipping preview generation")
            return

        # Cancel any existing preview generation
        if self._preview_worker and self._preview_worker.isRunning():
            logger.info("Cancelling existing preview generation")
            if not self._shutdown_preview_worker(timeout_ms=5000):
                logger.warning("Preview worker did not finish within timeout")
            # Clean up dialog if still exists
            if self._preview_progress_dialog:
                try:
                    self._preview_progress_dialog.close()
                except Exception:
                    pass
                self._preview_progress_dialog = None
            # Clean up progress manager
            if self._preview_progress_manager:
                try:
                    self._preview_progress_manager.stop()
                except Exception:
                    pass
                self._preview_progress_manager = None

        try:
            # Generate ASS file first
            logger.info("Generating ASS subtitle file...")
            settings = self._get_subtitle_settings()
            subtitle_generator = SubtitleGenerator(
                blocks_model,
                project_dir,
                timing_offset_seconds=settings["timing_offset_seconds"],
                uppercase=settings["uppercase_subtitles"],
            )
            if not subtitle_generator.generate_ass_file():
                logger.error("Failed to generate ASS file")
                QMessageBox.warning(
                    self,
                    self.tr("Error"),
                    self.tr("No se pudo generar el archivo de subtítulos ASS."),
                )
                return

            ass_file_path = subtitle_generator.get_ass_file_path()

            # Create progress dialog
            self._preview_progress_dialog = QProgressDialog(
                self.tr("Generando preview..."), self.tr("Cancelar"), 0, 100, self
            )
            self._preview_progress_dialog.setWindowModality(
                Qt.WindowModality.WindowModal
            )
            self._preview_progress_dialog.setAutoClose(False)
            self._preview_progress_dialog.setAutoReset(False)

            # Add CSS for pulse effect
            self._preview_progress_dialog.setStyleSheet("""
                QProgressBar {
                    border: 2px solid grey;
                    border-radius: 5px;
                    text-align: center;
                }
                QProgressBar::chunk {
                    background-color: qlineargradient(x1:0, y1:0, x2:1, y2:0,
                        stop:0 #4CAF50, stop:0.5 #45a049, stop:1 #4CAF50);
                    border-radius: 3px;
                }
                QProgressBar[stalled="true"]::chunk {
                    background-color: qlineargradient(x1:0, y1:0, x2:1, y2:0,
                        stop:0 #2196F3, stop:0.5 #1976D2, stop:1 #2196F3);
                }
            """)

            # Estimate duration for progress manager
            estimated_duration = None
            if media_file_path:
                try:
                    import os

                    from moviepy.editor import AudioFileClip, VideoFileClip

                    if os.path.exists(media_file_path):
                        try:
                            clip = VideoFileClip(media_file_path)
                            duration = clip.duration
                            clip.close()
                        except Exception as e:
                            logger.debug(
                                "Video duration probe failed, trying audio: %s", e
                            )
                            try:
                                clip = AudioFileClip(media_file_path)
                                duration = clip.duration
                                clip.close()
                            except Exception as e2:
                                logger.debug(
                                    "Audio duration probe failed: %s", e2
                                )
                                duration = None
                        if duration:
                            # Estimate: ~20 seconds per minute for preview (faster than export)
                            estimated_duration = (
                                duration * 0.33
                            )  # ~20 seconds per minute
                except ImportError:
                    pass
                except Exception as e:
                    logger.debug(f"Could not estimate duration: {e}")

            # Create progress manager
            self._preview_progress_manager = ProgressManager(
                progress_callback=self._on_preview_progress,
                estimated_duration=estimated_duration,
            )
            self._preview_progress_manager.start()

            # Create and start worker thread
            self._preview_worker = PreviewGenerationWorker(
                lyrics_model=blocks_model,
                media_file_path=media_file_path,
                project_dir=project_dir,
                ass_file_path=str(ass_file_path),
            )

            # Connect signals - worker -> progress manager -> UI
            self._preview_worker.progress_updated.connect(
                self._preview_progress_manager.update_progress
            )
            self._preview_worker.preview_finished.connect(self._on_preview_finished)

            # Connect cancel button
            self._preview_progress_dialog.canceled.connect(self._preview_worker.cancel)

            # Start generation
            self._preview_worker.start()
            self._preview_progress_dialog.show()

        except Exception as e:
            logger.exception("Error starting preview generation")
            QMessageBox.critical(
                self,
                self.tr("Error"),
                self.tr(f"Error al iniciar la generación de preview: {e}"),
            )

    def _on_preview_progress(self, progress: float, status: str):
        """Handle preview generation progress updates."""
        # Guardar referencia local para evitar condición de carrera
        dialog = self._preview_progress_dialog
        if dialog is not None:
            try:
                progress_value = int(progress * 100)
                dialog.setValue(progress_value)
                dialog.setLabelText(status)
            except (AttributeError, RuntimeError):
                # El diálogo fue cerrado o destruido, ignorar
                pass

    def _on_preview_finished(self, success: bool, message: str):
        """Handle preview generation completion."""
        # Stop progress manager
        if self._preview_progress_manager:
            self._preview_progress_manager.finish(success, message)
            self._preview_progress_manager = None

        # Guardar referencia local para evitar condición de carrera
        dialog = self._preview_progress_dialog
        if dialog is not None:
            try:
                dialog.close()
            except (AttributeError, RuntimeError):
                # El diálogo ya fue cerrado o destruido, ignorar
                pass
            finally:
                self._preview_progress_dialog = None

        if success:
            logger.info("Preview generated successfully, reloading in VideoPreview")
            # Reload preview in VideoPreview
            self.preview.load_preview_from_project()
        else:
            QMessageBox.warning(self, self.tr("Error"), message)

        self._release_preview_worker()

    def _release_preview_worker(self) -> None:
        """Drop preview worker reference safely after it has finished."""
        worker = self._preview_worker
        if worker is None:
            return
        if worker.isRunning():
            # Should not happen on finished signal; wait briefly then deleteLater.
            worker.cancel()
            worker.wait(2000)
        worker.deleteLater()
        self._preview_worker = None

    def _shutdown_preview_worker(self, timeout_ms: int = 8000) -> bool:
        """Cancel + wait for preview worker. Returns False if still running."""
        worker = self._preview_worker
        if worker is None:
            return True
        if worker.isRunning():
            worker.cancel()
            if not worker.wait(timeout_ms):
                return False
        worker.deleteLater()
        self._preview_worker = None
        return True

    def _on_generate_preview_requested(self):
        """Handle generate preview request from control panel."""
        # Get blocks model from timeline widget
        blocks_model = self.timeline_widget._blocks_model
        if not blocks_model:
            QMessageBox.warning(
                self,
                self.tr("Error"),
                self.tr("No hay bloques de letra disponibles para generar preview."),
            )
            return

        self._generate_preview(blocks_model)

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

        # Load style configuration - merge with defaults to ensure all required fields exist
        from src.utils.style_utils import DEFAULT_GLOBAL_STYLES, deep_merge

        loaded_global_styles = project_data.get("global_styles", {}) or {}
        blocks_model.global_styles = deep_merge(
            DEFAULT_GLOBAL_STYLES, loaded_global_styles
        )
        blocks_model.set_groups(project_data.get("groups", {}) or {})
        # Load global color if present
        if "global_color" in project_data:
            blocks_model.set_global_color(project_data["global_color"])

        # Show export dialog
        dialog = ExportVideoDialog(
            parent=self,
            lyrics_model=blocks_model,
            project_manager=self.project_manager,
            media_file_path=media_file,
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
        # preview.update_blocks is no longer used - subtitles are in the preview video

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
