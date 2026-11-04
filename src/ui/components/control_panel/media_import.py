"""Copy added media into the project folder with a cancellable progress dialog."""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Optional

from PyQt6.QtCore import QCoreApplication, QEventLoop, Qt, QThread, pyqtSignal
from PyQt6.QtWidgets import QMessageBox, QProgressDialog, QWidget

from src.core.project_media import (
    MediaImportCancelled,
    import_media,
    is_inside_project,
)
from src.core.user_errors import to_payload
from src.ui.core_error_messages import core_error_text

logger = logging.getLogger(__name__)

_SCALE = 1000  # progress bar range (bytes do not fit a 32-bit int)


class _ImportThread(QThread):
    progress = pyqtSignal(int)  # 0.._SCALE
    failed = pyqtSignal(str)  # error payload

    def __init__(self, sources: dict[str, Optional[str]], project_dir: Path):
        super().__init__()
        self.sources = sources
        self.project_dir = project_dir
        self.result: Optional[dict[str, Optional[str]]] = None
        self.was_cancelled = False
        self._cancel = False

    def cancel(self) -> None:
        self._cancel = True

    def run(self) -> None:
        try:
            self.result = import_media(
                self.sources,
                self.project_dir,
                progress=lambda done, total: self.progress.emit(
                    int(done * _SCALE / total) if total else _SCALE
                ),
                cancelled=lambda: self._cancel,
            )
        except MediaImportCancelled:
            self.was_cancelled = True
        except Exception as exc:  # shown to the user
            logger.exception("Media import failed")
            self.failed.emit(to_payload(exc))


def import_into_project(
    parent: Optional[QWidget],
    project_dir: Path,
    sources: dict[str, Optional[str]],
) -> Optional[dict[str, Optional[str]]]:
    """Copy ``sources`` outside the project into ``<project>/media/``.

    Returns the paths to use (absolute) per role, or None when the user
    cancelled or the copy failed (an error box has been shown).
    """
    if all(not p or is_inside_project(p, project_dir) for p in sources.values()):
        return dict(sources)

    thread = _ImportThread(sources, project_dir)
    dialog = QProgressDialog(
        QCoreApplication.translate("MediaImport", "Copying media files into the project..."),
        QCoreApplication.translate("MediaImport", "Cancel"),
        0,
        _SCALE,
        parent,
    )
    dialog.setWindowTitle(QCoreApplication.translate("MediaImport", "Media files"))
    dialog.setWindowModality(Qt.WindowModality.WindowModal)
    dialog.setMinimumDuration(400)
    dialog.setAutoClose(False)
    dialog.setAutoReset(False)
    dialog.setValue(0)

    errors: list[str] = []
    loop = QEventLoop()
    thread.progress.connect(dialog.setValue)
    thread.failed.connect(errors.append)
    thread.finished.connect(loop.quit)
    dialog.canceled.connect(thread.cancel)
    thread.start()
    loop.exec()
    thread.wait()
    dialog.close()

    if errors:
        QMessageBox.critical(
            parent,
            QCoreApplication.translate("MediaImport", "Media files"),
            QCoreApplication.translate("MediaImport", "Could not copy the media files into the project.")
            + "\n\n"
            + core_error_text(errors[0]),
        )
        return None
    if thread.was_cancelled or thread.result is None:
        return None
    return thread.result

