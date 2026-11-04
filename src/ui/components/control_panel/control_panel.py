"""Project media files: loading, state and the "Media files" dialog.

Not shown as a panel any more: the main toolbar and the File menu open the
dialog (``open_manage_files``) and the files summary is published through
``info_changed`` (shown as the toolbar button tooltip).
"""

from pathlib import Path
from typing import Optional

from PyQt6.QtCore import QEvent, Qt, pyqtSignal
from PyQt6.QtWidgets import (
    QLabel,
    QMessageBox,
    QVBoxLayout,
    QWidget,
)

from src.ui.components.control_panel.manage_files_dialog import ManageFilesDialog
from src.ui.components.control_panel.media_import import import_into_project
from src.ui.core_error_messages import core_error_text
from src.utils.theme import get_color
from src.utils.time_format import format_time
from src.workers.file_loader import FileLoadError, FileLoaderThread, FileLoadStatus


def _info_style(text_color: str) -> str:
    return (
        f"color: {get_color(text_color)}; padding: 10px;"
        f"background: {get_color('surface_raised')}; border-radius: 8px;"
    )


INFO_NO_FILE = "no_file"
INFO_NO_PROJECT = "no_project"
INFO_LOADING = "loading"
INFO_FILES = "files"
INFO_ERROR = "error"


class ControlPanel(QWidget):
    """Media files of the open project (main, vocals, music)."""

    # Signal emitted when a file is loaded
    file_loaded = pyqtSignal(str)  # Emits file path
    # Files summary (rich text) changed, in the current language.
    info_changed = pyqtSignal(str)
    # Project + audio + blocks ready: the main toolbar enables its actions.
    actions_available_changed = pyqtSignal(bool)
    # Main media probe in the background: FileLoadStatus code, then finished
    # (success, failure or cancel alike).
    media_load_status_changed = pyqtSignal(str)
    media_loading_finished = pyqtSignal()

    def __init__(self, parent=None, project_manager=None):
        """Initialize the control panel widget."""
        super().__init__(parent)
        self.project_manager = project_manager
        self.current_file_path: Optional[str] = None
        self.vocals_file_path: Optional[str] = None
        self.music_file_path: Optional[str] = None
        # The info label is rendered from this state (never from its own text),
        # so it can be rebuilt in the current language at any moment.
        self._info_state: str = INFO_NO_FILE
        self._loading_status: Optional[str] = None  # FileLoadStatus code
        self._file_error: Optional[tuple[str, str, str]] = None  # path, code, detail
        # (file name, duration, size) of the main file, once loaded
        self._main_file_meta: Optional[tuple[str, str, str]] = None
        self._has_audio = False
        self._has_blocks = False
        self._file_loader_thread: Optional[FileLoaderThread] = None
        self._media_loading = False
        self._setup_ui()

    def _setup_ui(self):
        """Only the files summary label (rendered, never shown in a layout)."""
        layout = QVBoxLayout()
        self.setLayout(layout)
        self.info_label = QLabel()
        self.info_label.setWordWrap(True)
        layout.addWidget(self.info_label)
        self._render_info_label()

    def files_summary(self) -> str:
        """Rich-text summary of the loaded files (tooltip of the Files button)."""
        return self.info_label.text()

    def open_manage_files(self):
        """Open the Media files dialog (no-op without a project or while loading)."""
        if not (self.project_manager and self.project_manager.is_project_open):
            return
        if self._media_loading:
            return
        self._open_manage_files()

    def _open_manage_files(self):
        """Open the Manage Files dialog and handle any changes."""
        dialog = ManageFilesDialog(
            self,
            main_file=self.current_file_path,
            vocals_file=self.vocals_file_path,
            music_file=self.music_file_path,
        )
        if dialog.exec() != ManageFilesDialog.DialogCode.Accepted:
            return

        new_main = dialog.get_main_file()
        new_vocals = dialog.get_vocals_file()
        new_music = dialog.get_music_file()

        if new_main and new_main != self.current_file_path:
            validation_error = self._validate_file(new_main)
            if validation_error:
                QMessageBox.warning(
                    self,
                    self.tr("Validation Error"),
                    self.tr("Cannot load file:") + "\n\n" + validation_error,
                )
                return

        # Copy the added files into <project>/media/ so the project owns them.
        project_path = self.project_manager.get_project_path()
        if project_path:
            added = {
                role: path
                for role, path, old in (
                    ("mix", new_main, self.current_file_path),
                    ("vocals", new_vocals, self.vocals_file_path),
                    ("music", new_music, self.music_file_path),
                )
                if path and path != old
            }
            copied = import_into_project(self, Path(project_path), added)
            if copied is None:
                return  # cancelled or failed: keep the previous files
            new_main = copied.get("mix", new_main)
            new_vocals = copied.get("vocals", new_vocals)
            new_music = copied.get("music", new_music)

        # Handle vocals / music changes (simple path storage, no heavy load needed)
        extra_changed = False
        if new_vocals != self.vocals_file_path:
            self.vocals_file_path = new_vocals
            extra_changed = True
        if new_music != self.music_file_path:
            self.music_file_path = new_music
            extra_changed = True
        if extra_changed:
            self._save_extra_files_to_project()
            self._refresh_info_label()

        # Handle main file change (needs FileLoaderThread for duration/size)
        main_changed = new_main != self.current_file_path
        if main_changed and new_main:
            self._start_loading_file(new_main)

    def _start_loading_file(self, file_path: str):
        """Cancel any running loader and start FileLoaderThread for file_path."""
        if self._file_loader_thread and self._file_loader_thread.isRunning():
            self._file_loader_thread.cancel()
            self._file_loader_thread.wait(1000)

        self._loading_status = None
        self._set_info_state(INFO_LOADING)

        thread = FileLoaderThread(file_path)
        self._file_loader_thread = thread
        self._media_loading = True
        thread.file_processed.connect(self._on_file_loaded)
        thread.loading_failed.connect(self._on_file_load_failed)
        thread.progress_updated.connect(self._on_loading_progress)
        thread.finished.connect(lambda: self._on_loader_finished(thread))
        thread.start()

    def _save_extra_files_to_project(self):
        """Persist vocals_file and music_file paths in project data."""
        if not self.project_manager or not self.project_manager.is_project_open:
            return
        project_path = self.project_manager.get_project_path()
        update = {}
        for key, path in [
            ("vocals_file", self.vocals_file_path),
            ("music_file", self.music_file_path),
        ]:
            if path:
                if project_path:
                    try:
                        update[key] = str(Path(path).relative_to(project_path))
                    except ValueError:
                        update[key] = path
                else:
                    update[key] = path
            else:
                update[key] = None
        self.project_manager.update_project_data(update)

    def _refresh_info_label(self):
        """Show the loaded files (main file info + vocals / music), if any."""
        if self._main_file_meta or self.vocals_file_path or self.music_file_path:
            self._set_info_state(INFO_FILES)

    def _set_info_state(self, state: str) -> None:
        self._info_state = state
        self._render_info_label()

    def _render_info_label(self) -> None:
        """Write the info label in the current language and publish it."""
        self._render_info_text()
        self.info_changed.emit(self.info_label.text())

    def _render_info_text(self) -> None:
        state = self._info_state
        if state == INFO_FILES:
            lines = []
            if self._main_file_meta:
                file_name, duration_str, size_str = self._main_file_meta
                lines.append(
                    f"<b>{self.tr('File:')}</b> {file_name}<br>"
                    f"<b>{self.tr('Duration:')}</b> {duration_str}<br>"
                    f"<b>{self.tr('Size:')}</b> {size_str}"
                )
            if self.vocals_file_path:
                name = Path(self.vocals_file_path).name
                lines.append(f"<b>{self.tr("Vocals:")}</b> {name}")
            if self.music_file_path:
                name = Path(self.music_file_path).name
                lines.append(f"<b>{self.tr("Music:")}</b> {name}")
            if lines:
                self.info_label.setText("<br>".join(lines))
                self.info_label.setStyleSheet(_info_style("text_primary"))
                return
            state = INFO_NO_FILE
        if state == INFO_LOADING:
            text = self.tr("Loading file...")
            status = self._loading_status_text()
            if status:
                text += "\n" + status
            self.info_label.setText(text)
            self.info_label.setStyleSheet(f"color: {get_color('alert_info')}; padding: 10px;")
        elif state == INFO_ERROR:
            self.info_label.setText(
                f"<b style='color: red;'>{self.tr('Error')}:</b><br>"
                + self._file_error_text().replace("\n", "<br>")
            )
            self.info_label.setStyleSheet(f"color: {get_color('alert_error')}; padding: 10px;")
        elif state == INFO_NO_PROJECT:
            self.info_label.setText(self.tr("Open a project to begin"))
            self.info_label.setStyleSheet(_info_style("text_tertiary"))
        else:
            self.info_label.setText(self.tr("No file loaded"))
            self.info_label.setStyleSheet(_info_style("text_tertiary"))

    def _loading_status_text(self) -> str:
        if self._loading_status == FileLoadStatus.READING_INFO:
            return self.tr("Getting file information...")
        if self._loading_status == FileLoadStatus.ANALYZING_DURATION:
            return self.tr("Analyzing file duration...")
        return ""

    def _file_error_text(self) -> str:
        if not self._file_error:
            return ""
        path, code, detail = self._file_error
        if code == FileLoadError.NOT_FOUND:
            return self.tr(
                "File not found:\n%1\n\nThe file may have been moved or deleted."
            ).replace("%1", path)
        if code == FileLoadError.PERMISSION:
            return self.tr(
                "You don't have permission to access the file:\n"
                "%1\n"
                "\n"
                "Check the file permissions or run the application as administrator."
            ).replace("%1", path)
        return (
            self.tr(
                "Unexpected error loading the file:\n"
                "%1\n"
                "\n"
                "File: %2\n"
                "\n"
                "Make sure the file is not corrupted and is a valid audio or video format."
            )
            .replace("%1", core_error_text(detail))
            .replace("%2", path)
        )

    def _validate_file(self, file_path: str) -> Optional[str]:
        """
        Validate a file before loading.

        Args:
            file_path: Path to the file to validate

        Returns:
            Error message if validation fails, None if valid
        """
        file_path_obj = Path(file_path)

        # Check if file exists
        if not file_path_obj.exists():
            return self.tr("File not found:") + "\n" + file_path

        # Check if it's a file (not a directory)
        if not file_path_obj.is_file():
            return self.tr("The path is not a file:") + "\n" + file_path

        # Check file size (max 2GB)
        try:
            file_size = file_path_obj.stat().st_size
            max_size = 2 * 1024 * 1024 * 1024  # 2GB
            if file_size > max_size:
                size_mb = file_size / (1024 * 1024)
                return self.tr("File too large (%1 MB). Maximum size is 2 GB.").replace(
                    "%1", f"{size_mb:.1f}"
                )
            if file_size == 0:
                return self.tr("File is empty (0 bytes).")
        except OSError as e:
            return self.tr("Cannot access file:") + "\n" + str(e)

        # Check file extension
        valid_extensions = {
            ".mp3",
            ".wav",
            ".m4a",
            ".aac",
            ".ogg",
            ".flac",  # Audio
            ".mp4",
            ".avi",
            ".mkv",
            ".mov",
            ".wmv",
            ".flv",
            ".webm",  # Video
        }
        file_ext = file_path_obj.suffix.lower()
        if file_ext not in valid_extensions:
            return (
                self.tr("Unsupported format: %1").replace("%1", file_ext)
                + "\n\n"
                + self.tr(
                    "Supported: Audio: MP3, WAV, M4A, AAC, OGG, FLAC. Video: MP4, AVI, MKV, MOV, WMV, FLV, WEBM"
                )
            )

        # Check if file is readable
        try:
            with open(file_path, "rb") as f:
                f.read(1)  # Try to read first byte
        except PermissionError:
            return self.tr("No permission to read file:") + "\n" + file_path
        except Exception as e:
            return self.tr("Error reading file:") + "\n" + str(e)

        return None  # File is valid

    def _on_file_loaded(
        self, file_path: str, file_name: str, duration: float, size_str: str
    ):
        """Handle successful file loading from thread."""
        self.current_file_path = file_path

        # Format duration
        duration_str = self._format_duration(duration) if duration else "N/A"

        # Store main file info and rebuild label (includes vocals/music)
        self._main_file_meta = (file_name, duration_str, size_str)
        self._refresh_info_label()

        # Update project data if project manager is available
        # Only update if the media_file path has actually changed
        if self.project_manager and self.project_manager.is_project_open:
            # Get current media_file from project
            project_data = self.project_manager.get_project_data()
            current_media_file = (
                project_data.get("media_file") if project_data else None
            )

            # Save relative path to project
            project_path = self.project_manager.get_project_path()
            if project_path:
                try:
                    relative_path = Path(file_path).relative_to(project_path)
                    new_media_file = str(relative_path)
                except ValueError:
                    # File is outside project directory, use absolute path
                    relative_path = Path(file_path)
                    new_media_file = str(relative_path)
            else:
                relative_path = Path(file_path)
                new_media_file = str(relative_path)

            # Check if the path has actually changed
            # Compare both the stored path and resolve it to the actual file path
            path_changed = True
            if current_media_file:
                # Try to resolve current path to see if it points to the same file
                try:
                    if project_path:
                        # Try relative path first
                        current_resolved = project_path / current_media_file
                        if not current_resolved.exists():
                            # Try absolute path
                            current_resolved = Path(current_media_file)
                    else:
                        current_resolved = Path(current_media_file)

                    # Compare resolved paths
                    if current_resolved.exists() and Path(file_path).exists():
                        # Use resolve() to normalize paths for comparison
                        if current_resolved.resolve() == Path(file_path).resolve():
                            path_changed = False
                except (ValueError, OSError):
                    # If we can't resolve, compare strings
                    if current_media_file == new_media_file:
                        path_changed = False
            else:
                # No current media file, so it's a change
                path_changed = True

            # Only update if the path has changed
            if path_changed:
                self.project_manager.update_project_data({"media_file": new_media_file})

        # Mark that we have audio loaded
        self._has_audio = True
        self._update_sync_action_visibility()

        # Emit signal for other components
        self.file_loaded.emit(file_path)

    def _on_file_load_failed(self, file_path: str, error_code: str, detail: str):
        """Handle file loading failure from thread."""
        self._file_error = (file_path, error_code, detail)
        self._show_file_error(self._file_error_text())

    def _on_loading_progress(self, status_code: str):
        """Handle progress updates (FileLoadStatus codes) during file loading."""
        self._loading_status = status_code
        self._set_info_state(INFO_LOADING)
        self.media_load_status_changed.emit(status_code)

    def is_loading_media(self) -> bool:
        """True until the current media probe has finished and been handled."""
        return self._media_loading

    def media_load_status(self) -> Optional[str]:
        """FileLoadStatus code of the current probe (None before the first one)."""
        return self._loading_status

    def _on_loader_finished(self, thread: Optional[FileLoaderThread] = None):
        """Handle file loader thread completion (ignores superseded threads)."""
        if thread is not None and thread is not self._file_loader_thread:
            return
        self._media_loading = False
        self.media_loading_finished.emit()

    def _show_file_error(self, error_message: str):
        """Show file error message in UI and optionally in message box."""
        self._set_info_state(INFO_ERROR)
        self._has_audio = False
        self._update_sync_action_visibility()
        QMessageBox.critical(self, self.tr("Error Loading File"), error_message)

    def _format_duration(self, seconds: float) -> str:
        """Format duration in seconds to MM:SS format."""
        return format_time(seconds)

    def _format_file_size(self, size_bytes: int) -> str:
        """Format file size in bytes to human-readable format."""
        for unit in ["B", "KB", "MB", "GB"]:
            if size_bytes < 1024.0:
                return f"{size_bytes:.1f} {unit}"
            size_bytes /= 1024.0
        return f"{size_bytes:.1f} TB"

    def set_project_state(self, has_project: bool):
        """Update widget state based on project status."""
        # Cancel any ongoing file loading
        if self._file_loader_thread and self._file_loader_thread.isRunning():
            self._file_loader_thread.cancel()
            self._file_loader_thread.wait(1000)

        if not has_project:
            self.current_file_path = None
            self.vocals_file_path = None
            self.music_file_path = None
            self._main_file_meta = None
            self._file_error = None
            self._set_info_state(INFO_NO_PROJECT)
            self._has_audio = False
            self._has_blocks = False
            self._update_sync_action_visibility()
        else:
            # Try to load media file from project if it exists
            self._load_file_from_project()

    def _load_file_from_project(self):
        """Load media file (and extra files) from project data if they exist."""
        if not self.project_manager or not self.project_manager.is_project_open:
            return

        project_data = self.project_manager.get_project_data()
        if not project_data:
            return

        project_path = self.project_manager.get_project_path()

        # Restore extra file paths (vocals, music) — no heavy load needed
        for attr, key in [("vocals_file_path", "vocals_file"), ("music_file_path", "music_file")]:
            stored = project_data.get(key)
            resolved = None
            if stored:
                if project_path:
                    candidate = project_path / stored
                    if candidate.exists():
                        resolved = str(candidate)
                if not resolved and Path(stored).exists():
                    resolved = stored
            setattr(self, attr, resolved)

        # Load main file
        media_file = project_data.get("media_file")
        if not media_file:
            return

        file_path = None
        if project_path:
            candidate = project_path / media_file
            if candidate.exists():
                file_path = str(candidate)
        if not file_path and Path(media_file).exists():
            file_path = media_file

        if file_path:
            self._start_loading_file(file_path)

    def get_current_file_path(self) -> Optional[str]:
        """Get the path of the main (video/audio) file."""
        return self.current_file_path

    def get_vocals_file_path(self) -> Optional[str]:
        """Get the path of the vocals-only file, if set."""
        return self.vocals_file_path

    def get_music_file_path(self) -> Optional[str]:
        """Get the path of the music-only file, if set."""
        return self.music_file_path

    def get_stem_set(self):
        """Get the current StemSet for the project."""
        from src.core.stems import StemSet

        return StemSet(
            mix=self.current_file_path,
            vocals=self.vocals_file_path,
            music=self.music_file_path,
        )

    def set_has_blocks(self, has_blocks: bool):
        """Update whether blocks have been parsed.

        Args:
            has_blocks: True if lyrics have been parsed into blocks
        """
        self._has_blocks = has_blocks
        self._update_sync_action_visibility()

    def _update_sync_action_visibility(self):
        """Toolbar actions need an open project, audio and parsed blocks."""
        has_project = self.project_manager and self.project_manager.is_project_open
        self.actions_available_changed.emit(
            bool(has_project and self._has_audio and self._has_blocks)
        )

    def changeEvent(self, event: QEvent):
        """Handle language change events."""
        if event.type() == QEvent.Type.LanguageChange:
            self._retranslate_ui()
        super().changeEvent(event)

    def _retranslate_ui(self):
        """Rebuild the files summary in the current language."""
        self._render_info_label()
