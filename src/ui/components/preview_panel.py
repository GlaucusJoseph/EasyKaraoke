"""Preview Panel - Modern preview system using generated preview strategy.

Fase 1 (PLAN_PREVIEW_SYSTEM.md):
- Panel de preview que reemplaza el sistema en tiempo real
- Usa PreviewGenerator para crear preview de baja calidad
- Reproducci?n simple del archivo generado
- UI clara con estados de generaci?n

Fase 2 (PLAN_FFMPEG_ASS_SYSTEM.md):
- Integraci?n con sistema ASS para preview 5-10x m?s r?pido
- PreviewGenerator_ASS como reemplazo de PreviewGenerator
- Compatibilidad con ambos sistemas (ASS por defecto)
- Indicadores visuales de sistema usado
"""

from __future__ import annotations

import logging
import tempfile
from pathlib import Path
from typing import TYPE_CHECKING, Optional

from PySide6.QtCore import Qt, QThread, QTimer, Signal, Slot
from PySide6.QtWidgets import (
    QHBoxLayout,
    QLabel,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QSlider,
    QVBoxLayout,
    QWidget,
)

from src.core.canvas_renderer import CanvasRenderer
from src.core.preview_generator import PreviewGenerator, PreviewGeneratorError
from src.utils.media_utils import is_video_file

# ASS System imports (Fase 2)
try:
    from src.core.preview_generator_ass import (
        PreviewGenerator_ASS,
        get_global_sync_manager,
    )
    from src.core.preview_generator_ass import (
        PreviewGeneratorError as ASS_PreviewGeneratorError,
    )

    ASS_SYSTEM_AVAILABLE = True
except ImportError as _:
    PreviewGenerator_ASS = None
    ASS_PreviewGeneratorError = PreviewGeneratorError
    get_global_sync_manager = None
    ASS_SYSTEM_AVAILABLE = False

logger = logging.getLogger(__name__)

# Try to import QtMultimedia components for video playback
try:
    from PySide6.QtCore import QUrl
    from PySide6.QtMultimedia import QAudioOutput, QMediaPlayer
    from PySide6.QtMultimediaWidgets import QVideoWidget

    QT_MULTIMEDIA_AVAILABLE = True
except ImportError:
    try:
        # Fallback: QVideoWidget might be in different module
        from PySide6.QtCore import QUrl
        from PySide6.QtMultimedia import QAudioOutput, QMediaPlayer, QVideoWidget

        QT_MULTIMEDIA_AVAILABLE = True
    except ImportError:
        QUrl = None  # type: ignore
        QAudioOutput = None  # type: ignore
        QMediaPlayer = None  # type: ignore
        QVideoWidget = None  # type: ignore
        QT_MULTIMEDIA_AVAILABLE = False

if TYPE_CHECKING:
    from src.models import LyricsModel

# Configuration for ASS system usage
USE_ASS_SYSTEM_BY_DEFAULT = True  # Fase 2: Usar ASS por defecto para mejor performance


class _PreviewGenerationThread(QThread):
    """Thread para generar preview en background sin bloquear UI."""

    progress = Signal(float)  # 0.0-1.0
    finished = Signal(bool, str, str)  # success, error_message, preview_path
    estimated_time = Signal(float)  # estimated total time
    system_info = Signal(str)  # informaci?n del sistema usado

    def __init__(
        self,
        preview_generator,  # PreviewGenerator o PreviewGenerator_ASS
        output_path: str,
        parent=None,
    ):
        super().__init__(parent)
        self.preview_generator = preview_generator
        self.output_path = output_path

        # Determinar tipo de generador
        self.is_ass_system = hasattr(preview_generator, "ffmpeg_generator")

        # Emitir informaci?n del sistema
        if self.is_ass_system:
            self.system_info.emit("ASS System (5-10x m?s r?pido)")
        else:
            self.system_info.emit("Classic System (CanvasRenderer)")

    def run(self) -> None:
        try:
            # Emit estimated time
            estimated = self.preview_generator.get_estimated_time()
            self.estimated_time.emit(estimated)

            def progress_cb(p: float) -> None:
                self.progress.emit(float(p))

            success = self.preview_generator.generate_preview(
                self.output_path, progress_callback=progress_cb
            )

            if success:
                self.finished.emit(True, "", self.output_path)
            else:
                self.finished.emit(False, "Preview generation cancelled", "")

        except (PreviewGeneratorError, ASS_PreviewGeneratorError) as e:
            system_type = "ASS" if self.is_ass_system else "Classic"
            self.finished.emit(False, f"{system_type} generation error: {str(e)}", "")
        except Exception as e:
            logger.exception("Unexpected error during preview generation")
            system_type = "ASS" if self.is_ass_system else "Classic"
            self.finished.emit(False, f"Unexpected {system_type} error: {e}", "")
        finally:
            # Always cleanup the generator
            if self.preview_generator:
                self.preview_generator.cleanup()

    def cancel(self) -> None:
        if self.preview_generator:
            self.preview_generator.cancel()


class PreviewPanel(QWidget):
    """Panel de preview que reemplaza el sistema en tiempo real.

    Estados del preview:
    - No generado: Bot?n "Generar Preview" habilitado
    - Generando: Progress bar + "Cancelar" disponible
    - Listo: Preview reproducible + "Regenerar" disponible
    - Obsoleto: Preview existe pero contenido cambi? (indicador visual)
    """

    # Se?ales para el timeline y controles
    position_changed = Signal(float)  # seconds
    duration_changed = Signal(float)  # seconds

    def __init__(
        self,
        canvas_renderer: Optional[CanvasRenderer] = None,
        use_ass_system: Optional[bool] = None,
        parent=None,
    ):
        """
        Inicializa preview panel con sistema configurable.

        Args:
            canvas_renderer: Canvas renderer opcional (para compatibilidad)
            use_ass_system: Si usar sistema ASS (None = auto-detectar)
            parent: Widget padre
        """
        super().__init__(parent)

        # Determinar sistema a usar
        if use_ass_system is None:
            self.use_ass_system = USE_ASS_SYSTEM_BY_DEFAULT and ASS_SYSTEM_AVAILABLE
        else:
            self.use_ass_system = use_ass_system and ASS_SYSTEM_AVAILABLE

        # Log del sistema seleccionado
        system_name = "ASS" if self.use_ass_system else "Classic"
        logger.info("PreviewPanel usando sistema: %s", system_name)

        # Core components - create default if none provided
        if canvas_renderer is None and not self.use_ass_system:
            # Solo crear CanvasRenderer si usamos sistema clásico
            canvas_renderer = CanvasRenderer(640, 360)
        self.canvas_renderer = canvas_renderer

        # Generadores (uno u otro según el sistema)
        self.preview_generator = None  # PreviewGenerator o PreviewGenerator_ASS
        self._generation_thread: Optional[_PreviewGenerationThread] = None

        # ASS System components
        self.sync_manager = get_global_sync_manager() if self.use_ass_system else None

        # Preview state
        self._preview_video_path: Optional[str] = None
        self._preview_outdated = False  # True when content changed after preview

        # Media playback components
        self._media_player: Optional["QMediaPlayer"] = None
        self._audio_output: Optional["QAudioOutput"] = None
        self._video_widget: Optional["QVideoWidget"] = None

        # Position update timer
        self._position_timer = QTimer()
        self._position_timer.timeout.connect(self._emit_position_update)
        self._position_timer.setInterval(100)  # 10 FPS updates

        self._setup_ui()
        self._setup_media_player()
        self._update_ui_state()

    def _setup_ui(self) -> None:
        """Setup the user interface."""
        layout = QVBoxLayout()
        layout.setContentsMargins(5, 5, 5, 5)
        layout.setSpacing(8)

        # Video display area
        self._setup_video_display(layout)

        # Progress bar (hidden by default)
        self._progress_bar = QProgressBar()
        self._progress_bar.setRange(0, 100)
        self._progress_bar.setValue(0)
        self._progress_bar.setVisible(False)
        layout.addWidget(self._progress_bar)

        # System info label
        system_name = (
            "ASS System (⚡ 5-10x más rápido)"
            if self.use_ass_system
            else "Classic System"
        )
        self._system_label = QLabel(f"🔧 {system_name}")
        self._system_label.setStyleSheet(
            "color: #0066CC; font-size: 10px; font-weight: bold;"
        )
        layout.addWidget(self._system_label)

        # Status label
        self._status_label = QLabel(self.tr("Listo para generar preview"))
        self._status_label.setStyleSheet("color: #666; font-size: 12px;")
        layout.addWidget(self._status_label)

        # Control buttons
        self._setup_controls(layout)

        self.setLayout(layout)

    def _setup_video_display(self, parent_layout: QVBoxLayout) -> None:
        """Setup video display widget."""
        if not QT_MULTIMEDIA_AVAILABLE:
            # Fallback when multimedia not available
            label = QLabel(
                self.tr(
                    "QtMultimedia no est? disponible.\n"
                    "El preview requiere QtMultimedia para funcionar."
                )
            )
            label.setAlignment(Qt.AlignmentFlag.AlignCenter)
            label.setStyleSheet(
                "color: orange; padding: 20px; border: 1px solid orange;"
            )
            label.setMinimumHeight(200)
            parent_layout.addWidget(label)
            self._video_widget = None
            return

        if QVideoWidget is not None:
            self._video_widget = QVideoWidget()
            self._video_widget.setMinimumHeight(200)
            self._video_widget.setStyleSheet("background-color: black;")
            parent_layout.addWidget(self._video_widget)
        else:
            # Fallback when QVideoWidget not available
            label = QLabel(
                self.tr(
                    "QVideoWidget no disponible.\n"
                    "El preview de video no se mostrar?, pero el audio funcionar?."
                )
            )
            label.setAlignment(Qt.AlignmentFlag.AlignCenter)
            label.setStyleSheet(
                "color: orange; padding: 20px; border: 1px solid orange;"
            )
            label.setMinimumHeight(200)
            parent_layout.addWidget(label)
            self._video_widget = None

    def _setup_controls(self, parent_layout: QVBoxLayout) -> None:
        """Setup control buttons and playback controls."""
        # Generation controls
        gen_layout = QHBoxLayout()

        self._generate_btn = QPushButton(self.tr("?? Generar Preview"))
        self._generate_btn.clicked.connect(self._on_generate_clicked)
        gen_layout.addWidget(self._generate_btn)

        self._cancel_btn = QPushButton(self.tr("? Cancelar"))
        self._cancel_btn.clicked.connect(self._on_cancel_clicked)
        self._cancel_btn.setVisible(False)
        gen_layout.addWidget(self._cancel_btn)

        gen_layout.addStretch()
        parent_layout.addLayout(gen_layout)

        # Playback controls
        playback_layout = QHBoxLayout()

        self._play_pause_btn = QPushButton(self.tr("? Reproducir"))
        self._play_pause_btn.clicked.connect(self._on_play_pause_clicked)
        self._play_pause_btn.setEnabled(False)
        playback_layout.addWidget(self._play_pause_btn)

        self._stop_btn = QPushButton(self.tr("? Detener"))
        self._stop_btn.clicked.connect(self._on_stop_clicked)
        self._stop_btn.setEnabled(False)
        playback_layout.addWidget(self._stop_btn)

        playback_layout.addStretch()

        # Time display
        self._time_label = QLabel("00:00 / 00:00")
        self._time_label.setStyleSheet("font-family: monospace;")
        playback_layout.addWidget(self._time_label)

        parent_layout.addLayout(playback_layout)

        # Seek slider
        self._seek_slider = QSlider(Qt.Orientation.Horizontal)
        self._seek_slider.setEnabled(False)
        self._seek_slider.sliderPressed.connect(self._on_seek_start)
        self._seek_slider.sliderReleased.connect(self._on_seek_end)
        parent_layout.addWidget(self._seek_slider)

    def _setup_media_player(self) -> None:
        """Setup media player components."""
        if not QT_MULTIMEDIA_AVAILABLE:
            return

        self._audio_output = QAudioOutput(self)
        self._media_player = QMediaPlayer(self)
        self._media_player.setAudioOutput(self._audio_output)

        if self._video_widget:
            self._media_player.setVideoOutput(self._video_widget)

        # Connect media player signals
        self._media_player.positionChanged.connect(self._on_position_changed)
        self._media_player.durationChanged.connect(self._on_duration_changed)
        self._media_player.playbackStateChanged.connect(self._on_playback_state_changed)

    # -------- Public interface --------

    @property
    def current_file_path(self) -> Optional[str]:
        """Get current media file path."""
        if self.canvas_renderer:
            if self.canvas_renderer.audio_component:
                return self.canvas_renderer.audio_component.audio_path
            elif self.canvas_renderer.video_component:
                return self.canvas_renderer.video_component.video_path
        return None

    @property
    def media_player(self) -> Optional["QMediaPlayer"]:
        """Get media player."""
        return self._media_player

    def load_file(self, file_path: str) -> None:
        """Load media file."""
        self.set_media_file(file_path)

    def update_blocks(self, blocks_model: "LyricsModel") -> None:
        """Update blocks model."""
        self.set_lyrics_model(blocks_model)

    def set_playback_speed(self, speed: float) -> None:
        """Set playback speed."""
        try:
            speed = max(0.1, min(4.0, float(speed)))  # Clamp to reasonable range
            if self._media_player:
                self._media_player.setPlaybackRate(speed)
        except Exception as e:
            logger.warning("Failed to set playback speed: %s", e)

    def set_position(self, position: float) -> None:
        """Set playback position in seconds."""
        try:
            pos_ms = int(position * 1000.0)
            if self._media_player:
                self._media_player.setPosition(pos_ms)
        except Exception as e:
            logger.warning("Failed to set position: %s", e)

    def play(self) -> None:
        """Start playback."""
        if self._media_player and self._preview_video_path:
            self._media_player.play()

    def pause(self) -> None:
        """Pause playback."""
        if self._media_player:
            self._media_player.pause()

    def stop(self) -> None:
        """Stop playback."""
        self._stop_playback()

    def set_project_state(self, has_project: bool) -> None:
        """Set project state."""
        if not has_project:
            # Clean up when project is closed
            self._stop_playback()
            if self.canvas_renderer:
                if self.canvas_renderer.audio_component:
                    self.canvas_renderer.audio_component = None
                if self.canvas_renderer.video_component:
                    self.canvas_renderer.video_component = None
                self.canvas_renderer.set_lyrics_model(None)
            self._preview_video_path = None
            self._preview_outdated = False
            if self._media_player and QUrl:
                self._media_player.setSource(QUrl())
        self._update_ui_state()

    def set_canvas_renderer(self, canvas_renderer: CanvasRenderer) -> None:
        """Set or update the canvas renderer."""
        self.canvas_renderer = canvas_renderer
        self._mark_preview_outdated()

    def set_lyrics_model(self, lyrics_model: "LyricsModel") -> None:
        """Update lyrics model in canvas renderer and load project styles."""
        if self.canvas_renderer:
            self.canvas_renderer.set_lyrics_model(lyrics_model)
            # Load project styles when setting lyrics model (same as ExportVideoDialog)
            if lyrics_model:
                self._load_project_styles_into_model(lyrics_model)

        # Si usamos sistema ASS, registrar modelo en sync manager
        if self.use_ass_system and self.sync_manager and lyrics_model:
            model_id = f"preview_panel_{id(self)}"
            self.sync_manager.register_model(model_id, lyrics_model)

        self._mark_preview_outdated()

    def set_media_file(self, file_path: str) -> None:
        """Set media file in canvas renderer."""
        if not self.canvas_renderer:
            return

        try:
            if is_video_file(file_path):
                self.canvas_renderer.set_video_component(file_path)
            else:
                self.canvas_renderer.set_audio_component(file_path)
            self._mark_preview_outdated()
        except Exception as e:
            logger.error("Failed to set media file: %s", e)

    def load_project_styles(self, styles_data: dict) -> None:
        """Load project styles into canvas renderer."""
        if self.canvas_renderer and self.canvas_renderer.lyrics_model:
            lyrics_model = self.canvas_renderer.lyrics_model
            lyrics_model.global_styles = styles_data.get("global_styles", {})
            lyrics_model.set_groups(styles_data.get("groups", {}))
            self._mark_preview_outdated()

    def switch_system(self, use_ass_system: bool) -> None:
        """
        Cambia entre sistema ASS y clásico dinámicamente.

        Args:
            use_ass_system: True para sistema ASS, False para clásico
        """
        if use_ass_system == self.use_ass_system:
            return  # No hay cambio

        if use_ass_system and not ASS_SYSTEM_AVAILABLE:
            logger.warning("Sistema ASS no disponible, manteniendo sistema actual")
            return

        # Cleanup del sistema actual
        if self._generation_thread and self._generation_thread.isRunning():
            self._generation_thread.cancel()
            self._generation_thread.wait(1000)

        # Cambiar sistema
        old_system = "ASS" if self.use_ass_system else "Classic"
        self.use_ass_system = use_ass_system
        new_system = "ASS" if self.use_ass_system else "Classic"

        # Inicializar componentes del nuevo sistema
        if self.use_ass_system:
            self.sync_manager = get_global_sync_manager()
            # Re-registrar modelo si existe
            if self.canvas_renderer and self.canvas_renderer.lyrics_model:
                model_id = f"preview_panel_{id(self)}"
                self.sync_manager.register_model(
                    model_id, self.canvas_renderer.lyrics_model
                )
        else:
            self.sync_manager = None

        # Actualizar UI
        system_name = (
            "ASS System (⚡ 5-10x más rápido)"
            if self.use_ass_system
            else "Classic System"
        )
        self._system_label.setText(f"🔧 {system_name}")

        # Marcar preview como obsoleto
        self._mark_preview_outdated()

        logger.info("Preview system switched: %s -> %s", old_system, new_system)

    def get_system_info(self) -> dict:
        """
        Obtiene información detallada del sistema de preview.

        Returns:
            Dict con información del sistema
        """
        info = {
            "system_type": "ASS" if self.use_ass_system else "Classic",
            "system_available": {
                "ASS": ASS_SYSTEM_AVAILABLE,
                "Classic": True,  # Siempre disponible
            },
            "current_preview": {
                "exists": bool(self._preview_video_path),
                "outdated": self._preview_outdated,
                "path": self._preview_video_path,
            },
            "is_generating": bool(
                self._generation_thread and self._generation_thread.isRunning()
            ),
        }

        if self.use_ass_system and self.sync_manager:
            info["sync_manager"] = self.sync_manager.get_cache_info()

        return info

    def _configure_canvas_for_preview(self) -> bool:
        """Configure canvas renderer with current media and project styles (same logic as ExportVideoDialog).

        Returns:
            True if configuration successful, False if error
        """
        # Get project manager from parent MainWindow
        project_manager = None
        control_panel = None
        current = self.parent()
        while current:
            if hasattr(current, "project_manager"):
                project_manager = current.project_manager
            if hasattr(current, "control_panel"):
                control_panel = current.control_panel
            if project_manager and control_panel:
                break
            current = current.parent() if hasattr(current, "parent") else None

        if not project_manager or not project_manager.is_project_open:
            QMessageBox.warning(
                self,
                self.tr("Error"),
                self.tr("No hay proyecto abierto."),
            )
            return False

        # Get media file from control panel (same as ExportVideoDialog)
        if not control_panel:
            QMessageBox.warning(
                self,
                self.tr("Error"),
                self.tr("No se pudo acceder al control panel."),
            )
            return False

        media_file = control_panel.get_current_file_path()
        if not media_file or not Path(media_file).exists():
            QMessageBox.warning(
                self,
                self.tr("Archivo de Media No Encontrado"),
                self.tr(
                    "No se encontr? el archivo de audio o video del proyecto.\n\n"
                    "Aseg?rate de haber cargado un archivo de media antes de generar preview."
                ),
            )
            return False

        # Configure canvas renderer with media (same as ExportVideoDialog)
        try:
            if is_video_file(media_file):
                self.canvas_renderer.set_video_component(media_file)
            else:
                self.canvas_renderer.set_audio_component(media_file)
        except Exception as e:
            logger.error("Failed to configure canvas renderer for preview: %s", e)
            QMessageBox.warning(
                self,
                self.tr("Error de Configuraci?n"),
                self.tr("No se pudo configurar el renderer: %s") % str(e),
            )
            return False

        # Load project styles into lyrics model (same as ExportVideoDialog)
        if self.canvas_renderer.lyrics_model:
            project_data = project_manager.get_project_data() or {}
            lyrics_model = self.canvas_renderer.lyrics_model
            lyrics_model.global_styles = project_data.get("global_styles", {}) or {}
            lyrics_model.set_groups(project_data.get("groups", {}) or {})
            logger.info(
                "Loaded project styles for preview: global_styles keys=%s, groups=%s",
                list(lyrics_model.global_styles.keys()),
                list(lyrics_model.get_groups_config().keys()),
            )

        logger.info(
            "Canvas renderer configured successfully for preview with media: %s",
            media_file,
        )
        return True

    def _load_project_styles_into_model(self, lyrics_model: "LyricsModel") -> None:
        """Load project styles into the given lyrics model (same logic as ExportVideoDialog)."""
        if not lyrics_model:
            return

        # Get project manager from parent MainWindow
        project_manager = None
        current = self.parent()
        while current:
            if hasattr(current, "project_manager"):
                project_manager = current.project_manager
                break
            current = current.parent() if hasattr(current, "parent") else None

        if project_manager and project_manager.is_project_open:
            project_data = project_manager.get_project_data() or {}
            lyrics_model.global_styles = project_data.get("global_styles", {}) or {}
            lyrics_model.set_groups(project_data.get("groups", {}) or {})
            logger.info(
                "Loaded project styles into lyrics model: global_styles keys=%s, groups=%s",
                list(lyrics_model.global_styles.keys()),
                list(lyrics_model.get_groups_config().keys()),
            )

    def _load_project_styles_from_parent(self) -> None:
        """Load project styles from parent MainWindow (deprecated - use _configure_canvas_for_preview)."""
        # This method is kept for compatibility but _configure_canvas_for_preview is preferred
        self._configure_canvas_for_preview()

    def cleanup(self) -> None:
        """Clean up resources."""
        self._stop_playback()

        if self._generation_thread and self._generation_thread.isRunning():
            self._generation_thread.cancel()
            self._generation_thread.wait(3000)  # Wait up to 3 seconds

        # Clean up sync manager registration
        if self.use_ass_system and self.sync_manager:
            model_id = f"preview_panel_{id(self)}"
            try:
                self.sync_manager.unregister_model(model_id)
            except Exception as e:
                logger.warning("Failed to unregister model from sync manager: %s", e)

        # Clean up temporary files
        if self._preview_video_path and Path(self._preview_video_path).exists():
            try:
                Path(self._preview_video_path).unlink()
            except Exception as e:
                logger.warning("Failed to clean up preview file: %s", e)

    # -------- Internal methods --------

    def _mark_preview_outdated(self) -> None:
        """Mark current preview as outdated."""
        if self._preview_video_path:
            self._preview_outdated = True
        self._update_ui_state()

    def _update_ui_state(self) -> None:
        """Update UI based on current state."""
        has_preview = bool(self._preview_video_path)
        is_generating = bool(
            self._generation_thread and self._generation_thread.isRunning()
        )

        # Generation controls
        self._generate_btn.setEnabled(not is_generating)
        self._cancel_btn.setVisible(is_generating)

        if is_generating:
            self._generate_btn.setText(self.tr("?? Generando..."))
            self._status_label.setText(self.tr("Generando preview..."))
        elif self._preview_outdated:
            self._generate_btn.setText(self.tr("?? Regenerar Preview"))
            self._status_label.setText(
                self.tr("Preview desactualizado. Regenerar para ver cambios.")
            )
            self._status_label.setStyleSheet("color: orange; font-size: 12px;")
        elif has_preview:
            self._generate_btn.setText(self.tr("?? Regenerar Preview"))
            self._status_label.setText(self.tr("Preview listo para reproducir"))
            self._status_label.setStyleSheet("color: green; font-size: 12px;")
        else:
            self._generate_btn.setText(self.tr("?? Generar Preview"))
            self._status_label.setText(self.tr("Listo para generar preview"))
            self._status_label.setStyleSheet("color: #666; font-size: 12px;")

        # Playback controls
        self._play_pause_btn.setEnabled(has_preview and not is_generating)
        self._stop_btn.setEnabled(has_preview and not is_generating)
        self._seek_slider.setEnabled(has_preview and not is_generating)

    def _on_generate_clicked(self) -> None:
        """Handle generate preview button click."""
        if not self.canvas_renderer:
            QMessageBox.warning(
                self, self.tr("Error"), self.tr("No hay canvas renderer configurado.")
            )
            return

        # Configure canvas renderer with current media and styles (same as ExportVideoDialog)
        if not self._configure_canvas_for_preview():
            return

        # Validate canvas renderer has media
        duration = self.canvas_renderer.get_duration()
        if duration <= 0:
            QMessageBox.warning(
                self,
                self.tr("Error"),
                self.tr(
                    "No hay archivo de media configurado o la duraci?n es inv?lida."
                ),
            )
            return

        # Create temporary file for preview
        with tempfile.NamedTemporaryFile(
            suffix=".mp4", delete=False, dir=tempfile.gettempdir(), prefix="ek_preview_"
        ) as tmp:
            preview_path = tmp.name

        # Create preview generator según el sistema
        try:
            self.preview_generator = self._create_preview_generator()
        except Exception as e:
            QMessageBox.critical(
                self,
                self.tr("Error"),
                self.tr("No se pudo inicializar el generador: %s") % str(e),
            )
            return

        # Start generation in background thread
        self._generation_thread = _PreviewGenerationThread(
            self.preview_generator, preview_path, self
        )
        self._generation_thread.progress.connect(self._on_generation_progress)
        self._generation_thread.estimated_time.connect(self._on_estimated_time)
        self._generation_thread.finished.connect(self._on_generation_finished)
        self._generation_thread.system_info.connect(self._on_system_info)
        self._generation_thread.start()

        # Update UI
        self._progress_bar.setVisible(True)
        self._progress_bar.setValue(0)
        self._update_ui_state()

    def _on_cancel_clicked(self) -> None:
        """Handle cancel generation button click."""
        if self._generation_thread:
            self._generation_thread.cancel()

    def _on_play_pause_clicked(self) -> None:
        """Handle play/pause button click."""
        if not self._media_player or not self._preview_video_path:
            return

        state = self._media_player.playbackState()
        if state == QMediaPlayer.PlaybackState.PlayingState:
            self._media_player.pause()
        else:
            self._media_player.play()

    def _on_stop_clicked(self) -> None:
        """Handle stop button click."""
        self._stop_playback()

    def _stop_playback(self) -> None:
        """Stop media playback."""
        if self._media_player:
            self._media_player.stop()
            self._media_player.setPosition(0)
        self._position_timer.stop()

    def _on_seek_start(self) -> None:
        """Handle seek slider press."""
        self._position_timer.stop()

    def _on_seek_end(self) -> None:
        """Handle seek slider release."""
        if self._media_player:
            pos_ms = self._seek_slider.value()
            self._media_player.setPosition(pos_ms)
        self._position_timer.start()

    def _create_preview_generator(self):
        """
        Crea el preview generator apropiado según el sistema configurado.

        Returns:
            PreviewGenerator o PreviewGenerator_ASS
        """
        if self.use_ass_system:
            # Sistema ASS (Fase 2)
            if not ASS_SYSTEM_AVAILABLE:
                raise Exception("Sistema ASS no disponible, usando sistema clásico")

            # Obtener datos del proyecto
            project_manager = self._get_project_manager()
            if not project_manager or not project_manager.is_project_open:
                raise Exception("No hay proyecto abierto")

            # Obtener modelo de letras y archivo de media
            lyrics_model = None
            media_file = None

            if self.canvas_renderer and self.canvas_renderer.lyrics_model:
                lyrics_model = self.canvas_renderer.lyrics_model

            # Obtener media file del control panel
            control_panel = self._get_control_panel()
            if control_panel:
                media_file = control_panel.get_current_file_path()

            if not lyrics_model:
                raise Exception("No hay modelo de letras configurado")
            if not media_file:
                raise Exception("No hay archivo de media configurado")

            return PreviewGenerator_ASS(
                canvas_renderer=self.canvas_renderer,
                lyrics_model=lyrics_model,
                media_file=media_file,
                sync_manager=self.sync_manager,
            )
        else:
            # Sistema clásico
            if not self.canvas_renderer:
                raise Exception("CanvasRenderer requerido para sistema clásico")

            return PreviewGenerator(self.canvas_renderer)

    def _get_project_manager(self):
        """Obtiene project manager desde el parent window."""
        current = self.parent()
        while current:
            if hasattr(current, "project_manager"):
                return current.project_manager
            current = current.parent() if hasattr(current, "parent") else None
        return None

    def _get_control_panel(self):
        """Obtiene control panel desde el parent window."""
        current = self.parent()
        while current:
            if hasattr(current, "control_panel"):
                return current.control_panel
            current = current.parent() if hasattr(current, "parent") else None
        return None

    # -------- Slots --------

    @Slot(float)
    def _on_generation_progress(self, progress: float) -> None:
        """Update progress bar during generation."""
        self._progress_bar.setValue(int(progress * 100))

    @Slot(float)
    def _on_estimated_time(self, estimated_seconds: float) -> None:
        """Show estimated generation time."""
        self._status_label.setText(
            self.tr("Generando preview (estimado: %d segundos)...")
            % int(estimated_seconds)
        )

    @Slot(str)
    def _on_system_info(self, system_info: str) -> None:
        """Update system info display."""
        self._system_label.setText(f"🔧 {system_info}")
        if "ASS" in system_info:
            self._system_label.setStyleSheet(
                "color: #00AA00; font-size: 10px; font-weight: bold;"
            )
        else:
            self._system_label.setStyleSheet(
                "color: #FF6600; font-size: 10px; font-weight: bold;"
            )

    @Slot(bool, str, str)
    def _on_generation_finished(
        self, success: bool, error_message: str, preview_path: str
    ) -> None:
        """Handle preview generation completion."""
        # Clean up
        self._progress_bar.setVisible(False)
        self.preview_generator = None
        self._generation_thread = None

        if success:
            # Load preview video
            self._preview_video_path = preview_path
            self._preview_outdated = False

            if self._media_player and QUrl:
                self._media_player.setSource(QUrl.fromLocalFile(preview_path))

        else:
            # Show error
            QMessageBox.critical(
                self,
                self.tr("Error"),
                self.tr("Error al generar preview: %s") % error_message,
            )

        self._update_ui_state()

    @Slot(int)
    def _on_position_changed(self, pos_ms: int) -> None:
        """Handle media player position change."""
        if not self._seek_slider.isSliderDown():  # Don't update if user is seeking
            self._seek_slider.setValue(pos_ms)

        # Update time label
        current_s = pos_ms // 1000
        duration_ms = self._media_player.duration() if self._media_player else 0
        duration_s = duration_ms // 1000

        self._time_label.setText(
            f"{current_s // 60:02d}:{current_s % 60:02d} / {duration_s // 60:02d}:{duration_s % 60:02d}"
        )

        # Emit signal for external components
        self.position_changed.emit(pos_ms / 1000.0)

    @Slot(int)
    def _on_duration_changed(self, dur_ms: int) -> None:
        """Handle media player duration change."""
        self._seek_slider.setRange(0, dur_ms)
        self.duration_changed.emit(dur_ms / 1000.0)

    @Slot()
    def _on_playback_state_changed(self) -> None:
        """Handle playback state change."""
        if not self._media_player:
            return

        state = self._media_player.playbackState()
        if state == QMediaPlayer.PlaybackState.PlayingState:
            self._play_pause_btn.setText(self.tr("? Pausa"))
            self._position_timer.start()
        else:
            self._play_pause_btn.setText(self.tr("? Reproducir"))
            self._position_timer.stop()

    def _emit_position_update(self) -> None:
        """Emit position update for external components."""
        if self._media_player:
            pos_ms = self._media_player.position()
            self.position_changed.emit(pos_ms / 1000.0)

    def __del__(self):
        """Ensure cleanup on deletion."""
        try:
            self.cleanup()
        except Exception:
            pass  # Don't raise exceptions in __del__
