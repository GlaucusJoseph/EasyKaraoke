"""Blocking "preparing the project" dialog shown while a project's media loads."""

from __future__ import annotations

from PyQt6.QtCore import QEvent, Qt, QTimer
from PyQt6.QtWidgets import QDialog, QLabel, QProgressBar, QPushButton, QVBoxLayout

from src.workers.file_loader import FileLoadStatus

STEP_MEDIA = "media"
STEP_READING_INFO = FileLoadStatus.READING_INFO
STEP_ANALYZING_DURATION = FileLoadStatus.ANALYZING_DURATION
STEP_WAVEFORM = "waveform"

# After this long the user may dismiss the dialog (a stuck load must not trap them).
ESCAPE_AFTER_MS = 15000


class ProjectLoadingDialog(QDialog):
    """Modal, non-closable progress dialog; ``finish()`` closes it."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setModal(True)
        self.setWindowModality(Qt.WindowModality.ApplicationModal)
        # Title bar without a close button.
        self.setWindowFlags(
            Qt.WindowType.Dialog
            | Qt.WindowType.CustomizeWindowHint
            | Qt.WindowType.WindowTitleHint
        )
        self.setMinimumWidth(380)
        self._step = STEP_MEDIA
        self._finished = False

        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 18, 20, 18)
        layout.setSpacing(10)
        self.title_label = QLabel()
        self.title_label.setProperty("subheading", True)
        self.step_label = QLabel()
        self.step_label.setProperty("muted", True)
        self.progress = QProgressBar()
        self.progress.setRange(0, 0)  # indeterminate
        self.progress.setTextVisible(False)
        self.continue_button = QPushButton()
        self.continue_button.setVisible(False)
        self.continue_button.clicked.connect(self.finish)
        layout.addWidget(self.title_label)
        layout.addWidget(self.step_label)
        layout.addWidget(self.progress)
        layout.addWidget(self.continue_button, 0, Qt.AlignmentFlag.AlignRight)

        QTimer.singleShot(ESCAPE_AFTER_MS, self._offer_escape)
        self._retranslate()

    def set_step(self, step: str) -> None:
        self._step = step
        self._retranslate()

    def step(self) -> str:
        return self._step

    def finish(self) -> None:
        """Close the dialog (loading done, or the user chose not to wait)."""
        self._finished = True
        self.accept()

    def _offer_escape(self) -> None:
        if not self._finished:
            self.continue_button.setVisible(True)

    def _retranslate(self) -> None:
        self.setWindowTitle(self.tr("Opening project"))
        self.title_label.setText(self.tr("Preparing the project…"))
        steps = {
            STEP_MEDIA: self.tr("Loading the main file…"),
            STEP_READING_INFO: self.tr("Reading the file information…"),
            STEP_ANALYZING_DURATION: self.tr("Analyzing the file duration…"),
            STEP_WAVEFORM: self.tr("Drawing the waveform…"),
        }
        self.step_label.setText(steps.get(self._step, steps[STEP_MEDIA]))
        self.continue_button.setText(self.tr("Continue without waiting"))

    def changeEvent(self, event) -> None:  # noqa: N802 - Qt API
        if event.type() == QEvent.Type.LanguageChange:
            self._retranslate()
        super().changeEvent(event)

    def reject(self) -> None:
        """Esc does nothing: the project is not ready yet."""
        if self._finished:
            super().reject()

    def closeEvent(self, event) -> None:  # noqa: N802 - Qt API
        if self._finished:
            super().closeEvent(event)
        else:
            event.ignore()
