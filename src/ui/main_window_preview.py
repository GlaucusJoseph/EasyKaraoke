"""Preview generation UI orchestration for MainWindow."""

from __future__ import annotations

import logging

from PyQt6.QtCore import QCoreApplication, Qt
from PyQt6.QtWidgets import QMessageBox, QProgressDialog

from src.models import LyricsModel
from src.services.preview import build_preview_worker
from src.services.subtitles import estimate_preview_encode_seconds
from src.ui.components.progress_manager import ProgressManager
from src.ui.core_error_messages import core_error_text
from src.ui.job_status_messages import (
    translate_encode_status,
    translate_preview_finished,
)

logger = logging.getLogger(__name__)


translate = QCoreApplication.translate


class PreviewGenerationMixin:
    """Preview worker + progress dialog wiring for MainWindow."""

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
            logger.info("Preparing preview job via services.preview...")
            project_data = self.project_manager.get_project_data() or {}
            worker = build_preview_worker(
                blocks_model,
                media_file_path,
                project_dir,
                project_data,
            )
            if worker is None:
                logger.error("Failed to prepare preview job (ASS generation)")
                QMessageBox.warning(
                    self,
                    translate("PreviewGenerationMixin", "Error"),
                    translate("PreviewGenerationMixin", "Could not generate the ASS subtitle file."),
                )
                return

            # Create progress dialog
            self._preview_progress_dialog = QProgressDialog(
                translate("PreviewGenerationMixin", "Generating preview..."), translate("PreviewGenerationMixin", "Cancel"), 0, 100, self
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

            estimated_duration = estimate_preview_encode_seconds(media_file_path)

            # Create progress manager
            self._preview_progress_manager = ProgressManager(
                progress_callback=self._on_preview_progress,
                estimated_duration=estimated_duration,
            )
            self._preview_progress_manager.start()

            # Worker is prepared by the preview service; UI only wires signals.
            self._preview_worker = worker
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
                translate("PreviewGenerationMixin", "Error"),
                translate("PreviewGenerationMixin", "Could not start the preview generation: %1").replace(
                    "%1", core_error_text(e)
                ),
            )

    def _on_preview_progress(self, progress: float, status: str):
        """Handle preview generation progress updates."""
        # Guardar referencia local para evitar condición de carrera
        dialog = self._preview_progress_dialog
        if dialog is not None:
            try:
                progress_value = int(progress * 100)
                dialog.setValue(progress_value)
                dialog.setLabelText(translate_encode_status(status))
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
            logger.info(
                "Preview MP4 generated; keeping live ASS soft-subs on original media"
            )
            # Live ASS remains the interactive preview; burned MP4 is optional artifact
            media = self.control_panel.get_current_file_path()
            if media:
                self.preview.load_live_media(media)
            self._sync_preview_overlay()
            self._refresh_ass_live(force=True)
        else:
            QMessageBox.warning(
                self,
                translate("PreviewGenerationMixin", "Error"),
                translate_preview_finished(message),
            )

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
        blocks_model = self.timeline_widget.get_blocks_model()
        if not blocks_model:
            QMessageBox.warning(
                self,
                translate("PreviewGenerationMixin", "Error"),
                translate("PreviewGenerationMixin", "No lyrics blocks available to generate a "
                                                    "preview."),
            )
            return

        self._generate_preview(blocks_model)

