"""Export video dialog (full implementation).

Phase 6.2 (PLAN_CANVAS_BASE.md):
- Replace placeholder while keeping *exact* public interface.
- Internally uses:
  - CanvasRenderer for full canvas composition
  - FFmpegVideoGenerator for video encoding
"""

from __future__ import annotations

import logging
from pathlib import Path
from typing import TYPE_CHECKING, Optional

from PySide6.QtCore import QThread, Signal, Slot
from PySide6.QtWidgets import (
    QDialog,
    QDialogButtonBox,
    QFileDialog,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QSpinBox,
    QVBoxLayout,
)

from src.core.canvas_renderer import CanvasRenderer
from src.core.ffmpeg_video_generator import (
    FFmpegVideoGenerator,
    FFmpegVideoGeneratorError,
)
from src.utils.media_utils import is_video_file

if TYPE_CHECKING:
    from src.core.project_manager import ProjectManager
    from src.models import LyricsModel

logger = logging.getLogger(__name__)


class _ExportWorkerThread(QThread):
    """Worker thread for video export (non-blocking UI)."""

    progress = Signal(float)  # 0.0-1.0
    finished = Signal(bool, str)  # success, error_message

    def __init__(
        self,
        generator: FFmpegVideoGenerator,
        output_path: str,
        fps: float,
        parent=None,
    ):
        super().__init__(parent)
        self.generator = generator
        self.output_path = output_path
        self.fps = float(fps)

    def run(self) -> None:
        try:

            def progress_cb(p: float) -> None:
                self.progress.emit(float(p))

            success = self.generator.generate_video(
                self.output_path, fps=self.fps, progress_callback=progress_cb
            )
            if success:
                self.finished.emit(True, "")
            else:
                self.finished.emit(False, "Export cancelled")
        except FFmpegVideoGeneratorError as e:
            self.finished.emit(False, str(e))
        except Exception as e:
            logger.exception("Unexpected error during export")
            self.finished.emit(False, f"Unexpected error: {e}")

    def cancel(self) -> None:
        if self.generator:
            self.generator.cancel()


class ExportVideoDialog(QDialog):
    """Dialog for exporting video with full canvas composition."""

    def __init__(
        self,
        parent=None,
        project_manager: Optional["ProjectManager"] = None,
        lyrics_model: Optional["LyricsModel"] = None,
    ):
        """Constructor (interface must be maintained).

        Args:
            parent: Parent widget
            project_manager: Project manager (for getting media file path)
            lyrics_model: Lyrics model (blocks + styles)
        """
        super().__init__(parent)
        self.project_manager = project_manager
        self.lyrics_model = lyrics_model

        self.setWindowTitle(self.tr("Exportar Video"))
        self.setMinimumWidth(500)

        # Canvas renderer (full resolution for export)
        self.canvas_renderer = CanvasRenderer(1920, 1080)
        if lyrics_model:
            self.canvas_renderer.set_lyrics_model(lyrics_model)
            # Ensure project styles are loaded (same as preview)
            if project_manager and project_manager.is_project_open:
                project_data = project_manager.get_project_data() or {}
                lyrics_model.global_styles = project_data.get("global_styles", {}) or {}
                lyrics_model.set_groups(project_data.get("groups", {}) or {})
                logger.info(
                    "Loaded project styles for export: global_styles keys=%s, groups=%s",
                    list(lyrics_model.global_styles.keys()),
                    list(lyrics_model.get_groups_config().keys()),
                )

        # Video generator
        self.video_generator: Optional[FFmpegVideoGenerator] = None

        # Export thread
        self._export_thread: Optional[_ExportWorkerThread] = None

        self._setup_ui()
        self._load_project_settings()

    def _setup_ui(self) -> None:
        """Set up dialog UI."""
        layout = QVBoxLayout()
        self.setLayout(layout)

        # Output file selection
        output_group = QGroupBox(self.tr("Archivo de Salida"))
        output_layout = QFormLayout()
        output_group.setLayout(output_layout)

        output_hbox = QHBoxLayout()
        self.output_path_edit = QLineEdit()
        self.output_path_edit.setPlaceholderText(
            self.tr("Selecciona la ruta del archivo de salida...")
        )
        browse_btn = QPushButton(self.tr("Examinar..."))
        browse_btn.clicked.connect(self._browse_output_path)
        output_hbox.addWidget(self.output_path_edit)
        output_hbox.addWidget(browse_btn)
        output_layout.addRow(self.tr("Ruta:"), output_hbox)

        layout.addWidget(output_group)

        # Video settings
        settings_group = QGroupBox(self.tr("Configuración de Video"))
        settings_layout = QFormLayout()
        settings_group.setLayout(settings_layout)

        # Resolution
        res_hbox = QHBoxLayout()
        self.width_spin = QSpinBox()
        self.width_spin.setRange(320, 7680)
        self.width_spin.setValue(1920)
        self.width_spin.setSingleStep(160)
        self.height_spin = QSpinBox()
        self.height_spin.setRange(180, 4320)
        self.height_spin.setValue(1080)
        self.height_spin.setSingleStep(90)
        res_hbox.addWidget(QLabel("W:"))
        res_hbox.addWidget(self.width_spin)
        res_hbox.addWidget(QLabel("H:"))
        res_hbox.addWidget(self.height_spin)
        res_hbox.addStretch()
        settings_layout.addRow(self.tr("Resolución:"), res_hbox)

        # FPS
        self.fps_spin = QSpinBox()
        self.fps_spin.setRange(1, 60)
        self.fps_spin.setValue(30)
        settings_layout.addRow(self.tr("FPS:"), self.fps_spin)

        layout.addWidget(settings_group)

        # Progress
        progress_group = QGroupBox(self.tr("Progreso"))
        progress_layout = QVBoxLayout()
        progress_group.setLayout(progress_layout)

        self.progress_bar = QProgressBar()
        self.progress_bar.setRange(0, 100)
        self.progress_bar.setValue(0)
        self.progress_label = QLabel(self.tr("Listo para exportar"))
        progress_layout.addWidget(self.progress_label)
        progress_layout.addWidget(self.progress_bar)

        layout.addWidget(progress_group)

        # Buttons
        button_box = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        self.export_btn = button_box.button(QDialogButtonBox.StandardButton.Ok)
        self.export_btn.setText(self.tr("Exportar"))
        self.export_btn.clicked.connect(self._on_export_clicked)
        self.cancel_btn = button_box.button(QDialogButtonBox.StandardButton.Cancel)
        self.cancel_btn.clicked.connect(self._on_cancel_clicked)
        layout.addWidget(button_box)

    def _load_project_settings(self) -> None:
        """Load media file from project and configure canvas renderer."""
        if not self.project_manager or not self.project_manager.is_project_open:
            return

        project_data = self.project_manager.get_project_data()
        if not project_data:
            return

        # Try to get media file from control panel (via parent MainWindow if available)
        media_file: Optional[str] = None
        if hasattr(self.parent(), "control_panel"):
            media_file = self.parent().control_panel.get_current_file_path()

        if not media_file or not Path(media_file).exists():
            QMessageBox.warning(
                self,
                self.tr("Archivo de Media No Encontrado"),
                self.tr(
                    "No se encontró el archivo de audio o video del proyecto.\n\n"
                    "Asegúrate de haber cargado un archivo de media antes de exportar."
                ),
            )
            return

        # Configure canvas renderer based on media type
        try:
            if is_video_file(media_file):
                self.canvas_renderer.set_video_component(media_file)
            else:
                self.canvas_renderer.set_audio_component(media_file)
        except Exception as e:
            logger.error("Failed to configure canvas renderer: %s", e)
            QMessageBox.warning(
                self,
                self.tr("Error de Configuración"),
                self.tr("No se pudo configurar el renderer: %s") % str(e),
            )

    def _browse_output_path(self) -> None:
        """Browse for output file path."""
        default_path = self.output_path_edit.text() or str(Path.home() / "output.mp4")
        path, _ = QFileDialog.getSaveFileName(
            self,
            self.tr("Guardar Video Como"),
            default_path,
            self.tr("Video Files (*.mp4 *.avi *.mkv);;All Files (*)"),
        )
        if path:
            self.output_path_edit.setText(path)

    def _on_export_clicked(self) -> None:
        """Start export process."""
        output_path = self.output_path_edit.text().strip()
        if not output_path:
            QMessageBox.warning(
                self,
                self.tr("Error"),
                self.tr("Por favor selecciona una ruta de salida."),
            )
            return

        # Validate canvas renderer is configured
        duration = self.canvas_renderer.get_duration()
        if duration <= 0:
            QMessageBox.warning(
                self,
                self.tr("Error"),
                self.tr(
                    "No hay archivo de media configurado o la duración es inválida.\n\n"
                    "Asegúrate de haber cargado un archivo de audio o video."
                ),
            )
            return

        # Update canvas renderer resolution
        w = int(self.width_spin.value())
        h = int(self.height_spin.value())
        try:
            # Recreate with new resolution
            self.canvas_renderer = CanvasRenderer(w, h)
            if self.lyrics_model:
                self.canvas_renderer.set_lyrics_model(self.lyrics_model)
            # Reconfigure media
            self._load_project_settings()
        except Exception as e:
            QMessageBox.warning(
                self,
                self.tr("Error"),
                self.tr("Error al configurar resolución: %s") % str(e),
            )
            return

        # Create video generator
        try:
            self.video_generator = FFmpegVideoGenerator(self.canvas_renderer)
        except FFmpegVideoGeneratorError as e:
            QMessageBox.critical(
                self,
                self.tr("Error"),
                self.tr("No se pudo inicializar el generador: %s") % str(e),
            )
            return

        # Start export in background thread
        fps = float(self.fps_spin.value())
        self._export_thread = _ExportWorkerThread(
            self.video_generator, output_path, fps, self
        )
        self._export_thread.progress.connect(self._on_export_progress)
        self._export_thread.finished.connect(self._on_export_finished)
        self._export_thread.start()

        # Update UI
        self.export_btn.setEnabled(False)
        self.cancel_btn.setText(self.tr("Cancelar"))
        self.progress_label.setText(self.tr("Exportando..."))

    def _on_cancel_clicked(self) -> None:
        """Handle cancel button."""
        if self._export_thread and self._export_thread.isRunning():
            # Cancel export
            if self.video_generator:
                self.video_generator.cancel()
            self._export_thread.cancel()
            self.progress_label.setText(self.tr("Cancelando..."))
        else:
            # Close dialog
            self.reject()

    @Slot(float)
    def _on_export_progress(self, progress: float) -> None:
        """Update progress bar."""
        self.progress_bar.setValue(int(round(progress * 100)))
        self.progress_label.setText(
            self.tr("Exportando... %d%%") % int(round(progress * 100))
        )

    @Slot(bool, str)
    def _on_export_finished(self, success: bool, error_message: str) -> None:
        """Handle export completion."""
        self.export_btn.setEnabled(True)
        self.cancel_btn.setText(self.tr("Cerrar"))

        if success:
            self.progress_bar.setValue(100)
            self.progress_label.setText(self.tr("Exportación completada"))
            QMessageBox.information(
                self,
                self.tr("Éxito"),
                self.tr("El video se ha exportado correctamente."),
            )
            self.accept()
        else:
            self.progress_label.setText(self.tr("Error: %s") % error_message)
            QMessageBox.critical(
                self,
                self.tr("Error de Exportación"),
                self.tr("Error: %s") % error_message,
            )
