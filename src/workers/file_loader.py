"""Background media file probe (duration/size) without blocking the UI.

The thread emits status / error *codes*, never display text: the UI turns them
into words when it renders, so they follow the current language even when it
changes while a file is loading.
"""

from __future__ import annotations

from pathlib import Path

from PyQt6.QtCore import QThread, pyqtSignal

from src.core.user_errors import to_payload


class FileLoadStatus:
    """``progress_updated`` codes."""

    READING_INFO = "reading_info"
    ANALYZING_DURATION = "analyzing_duration"


class FileLoadError:
    """``loading_failed`` codes."""

    NOT_FOUND = "not_found"
    PERMISSION = "permission"
    UNEXPECTED = "unexpected"


class FileLoaderThread(QThread):
    """Worker thread for loading and processing media files without blocking UI."""

    # Signals
    file_processed = pyqtSignal(
        str, str, float, str
    )  # file_path, file_name, duration, size_str
    loading_failed = pyqtSignal(str, str, str)  # file_path, FileLoadError code, detail
    progress_updated = pyqtSignal(str)  # FileLoadStatus code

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

            self.progress_updated.emit(FileLoadStatus.READING_INFO)
            try:
                file_size = file_path_obj.stat().st_size
                size_str = self._format_file_size(file_size)
            except OSError:
                size_str = "N/A"

            if self._cancelled:
                return

            # Get duration (MoviePy → AudioFileClip → pydub)
            from src.core.media import get_media_duration

            self.progress_updated.emit(FileLoadStatus.ANALYZING_DURATION)
            duration = get_media_duration(self.file_path)

            if self._cancelled:
                return

            self.file_processed.emit(
                self.file_path, file_name, duration or 0.0, size_str
            )

        except FileNotFoundError:
            self.loading_failed.emit(self.file_path, FileLoadError.NOT_FOUND, "")
        except PermissionError:
            self.loading_failed.emit(self.file_path, FileLoadError.PERMISSION, "")
        except Exception as e:  # noqa: BLE001 - worker boundary: report through the failure signal
            self.loading_failed.emit(self.file_path, FileLoadError.UNEXPECTED, to_payload(e))

    def _format_file_size(self, size_bytes: int) -> str:
        """Format file size in bytes to human-readable format."""
        for unit in ["B", "KB", "MB", "GB"]:
            if size_bytes < 1024.0:
                return f"{size_bytes:.1f} {unit}"
            size_bytes /= 1024.0
        return f"{size_bytes:.1f} TB"
