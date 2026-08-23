"""Background media file probe (duration/size) without blocking the UI."""

from __future__ import annotations

from pathlib import Path

from PyQt6.QtCore import QCoreApplication, QThread, pyqtSignal


class FileLoaderThread(QThread):
    """Worker thread for loading and processing media files without blocking UI."""

    # Signals
    file_processed = pyqtSignal(
        str, str, float, str
    )  # file_path, file_name, duration, size_str
    loading_failed = pyqtSignal(str, str)  # file_path, error_message
    progress_updated = pyqtSignal(str)  # status message

    def __init__(self, file_path: str, parent=None):
        """Initialize file loader thread.

        Args:
            file_path: Path to the file to load
        """
        super().__init__(parent)
        self.file_path = file_path
        self._cancelled = False

    def cancel(self):
        """Request cancellation of the loading process."""
        self._cancelled = True

    def run(self):
        """Load and process file in background thread."""
        try:
            if self._cancelled:
                return

            file_path_obj = Path(self.file_path)
            file_name = file_path_obj.name

            # Get file size
            from PyQt6.QtCore import QCoreApplication

            self.progress_updated.emit(
                QCoreApplication.translate(
                    "ControlPanel", "Obteniendo información del archivo..."
                )
            )
            try:
                file_size = file_path_obj.stat().st_size
                size_str = self._format_file_size(file_size)
            except OSError:
                size_str = "N/A"

            if self._cancelled:
                return

            # Get duration (MoviePy → AudioFileClip → pydub)
            from PyQt6.QtCore import QCoreApplication

            from src.core.media import get_media_duration

            self.progress_updated.emit(
                QCoreApplication.translate(
                    "ControlPanel", "Analizando duración del archivo..."
                )
            )
            duration = get_media_duration(self.file_path)

            if self._cancelled:
                return

            # Emit success signal
            self.file_processed.emit(
                self.file_path, file_name, duration or 0.0, size_str
            )

        except FileNotFoundError:
            from PyQt6.QtCore import QCoreApplication

            msg = (
                QCoreApplication.translate(
                    "ControlPanel",
                    "El archivo no se encontró:\n%1\n\nEl archivo puede haber sido movido o eliminado.",
                )
                % self.file_path
            )
            self.loading_failed.emit(self.file_path, msg)
        except PermissionError:
            from PyQt6.QtCore import QCoreApplication

            msg = (
                QCoreApplication.translate(
                    "ControlPanel",
                    "No tienes permisos para acceder al archivo:\n%1\n\nVerifica los permisos del archivo o ejecuta la aplicación con permisos de administrador.",
                )
                % self.file_path
            )
            self.loading_failed.emit(self.file_path, msg)
        except Exception as e:
            from PyQt6.QtCore import QCoreApplication

            msg = QCoreApplication.translate(
                "ControlPanel",
                "Error inesperado al cargar el archivo:\n%1\n\nArchivo: %2\n\nAsegúrate de que el archivo no esté corrupto y que sea un formato de audio o video válido.",
            ) % (str(e), self.file_path)
            self.loading_failed.emit(self.file_path, msg)

    def _format_file_size(self, size_bytes: int) -> str:
        """Format file size in bytes to human-readable format."""
        for unit in ["B", "KB", "MB", "GB"]:
            if size_bytes < 1024.0:
                return f"{size_bytes:.1f} {unit}"
            size_bytes /= 1024.0
        return f"{size_bytes:.1f} TB"


