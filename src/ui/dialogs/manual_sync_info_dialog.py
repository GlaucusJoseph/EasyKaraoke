"""Information dialog for manual synchronization process."""

from PyQt6.QtCore import QEvent, Qt
from PyQt6.QtWidgets import (
    QDialog,
    QDialogButtonBox,
    QLabel,
    QVBoxLayout,
)


class ManualSyncInfoDialog(QDialog):
    """Dialog that explains the manual synchronization process to the user."""

    def __init__(self, parent=None):
        """Initialize the manual sync info dialog."""
        super().__init__(parent)
        self.setWindowTitle(self.tr("Manual Synchronization"))
        self.setModal(True)
        self.setMinimumWidth(500)
        self._setup_ui()

    def _setup_ui(self):
        """Set up the user interface."""
        layout = QVBoxLayout()
        self.setLayout(layout)

        # Title
        title_label = QLabel(f"<h2>{self.tr('Manual Lyrics Synchronization')}</h2>")
        title_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(title_label)

        # Explanation text - source must match exactly the string in .ts for translation to work
        explanation_text = self.tr(
            "You are about to start the manual synchronization process of lyrics with audio.\n\n"
            "How does it work?\n\n"
            "You will listen to the audio while viewing each lyrics text block.\n"
            "You must mark the start and end of each block by pressing the SPACE key.\n"
            "The first SPACE marks the start of the block.\n"
            "The second SPACE marks the end of the block and advances to the next one.\n\n"
            "Available controls:\n\n"
            "SPACE: Mark start/end of block\n"
            "Back: Undo last action\n"
            "Restart: Restart current block\n"
            "Speed: Adjust playback speed\n\n"
            "Tip: You can pause the audio at any time to take your time."
        )
        info_label = QLabel(explanation_text)
        info_label.setWordWrap(True)
        info_label.setTextFormat(Qt.TextFormat.PlainText)
        info_label.setAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop)
        self._info_label = info_label
        layout.addWidget(info_label)

        # Button box with OK and Cancel
        button_box = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        button_box.accepted.connect(self.accept)
        button_box.rejected.connect(self.reject)
        layout.addWidget(button_box)

        # Change button text
        ok_button = button_box.button(QDialogButtonBox.StandardButton.Ok)
        cancel_button = button_box.button(QDialogButtonBox.StandardButton.Cancel)
        if ok_button:
            ok_button.setText(self.tr("Start"))
        if cancel_button:
            cancel_button.setText(self.tr("Cancel"))

    def changeEvent(self, event: QEvent):
        """Handle language change events."""
        if event.type() == QEvent.Type.LanguageChange:
            self._retranslate_ui()
        super().changeEvent(event)

    def _retranslate_ui(self):
        """Retranslate UI elements when language changes."""
        self.setWindowTitle(self.tr("Manual Synchronization"))
        # Update title label (first QLabel is the title)
        title_label = self.findChild(QLabel)
        if title_label:
            title_label.setText(f"<h2>{self.tr('Manual Lyrics Synchronization')}</h2>")
        # Update explanation text - same source as .ts
        if hasattr(self, "_info_label") and self._info_label:
            self._info_label.setText(
                self.tr(
                    "You are about to start the manual synchronization process of lyrics with audio.\n\n"
                    "How does it work?\n\n"
                    "You will listen to the audio while viewing each lyrics text block.\n"
                    "You must mark the start and end of each block by pressing the SPACE key.\n"
                    "The first SPACE marks the start of the block.\n"
                    "The second SPACE marks the end of the block and advances to the next one.\n\n"
                    "Available controls:\n\n"
                    "SPACE: Mark start/end of block\n"
                    "Back: Undo last action\n"
                    "Restart: Restart current block\n"
                    "Speed: Adjust playback speed\n\n"
                    "Tip: You can pause the audio at any time to take your time."
                )
            )
        # Update buttons
        button_box = self.findChild(QDialogButtonBox)
        if button_box:
            ok_button = button_box.button(QDialogButtonBox.StandardButton.Ok)
            cancel_button = button_box.button(QDialogButtonBox.StandardButton.Cancel)
            if ok_button:
                ok_button.setText(self.tr("Start"))
            if cancel_button:
                cancel_button.setText(self.tr("Cancel"))
