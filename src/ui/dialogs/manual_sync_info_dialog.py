"""Information dialog for manual synchronization process."""

from PySide6.QtCore import QEvent, Qt
from PySide6.QtWidgets import (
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

        # Explanation text
        explanation_text = self.tr("""
        <p>You are about to start the manual synchronization process of lyrics with audio.</p>

        <p><b>How does it work?</b></p>
        <ul>
            <li>You will listen to the audio while viewing each lyrics text block.</li>
            <li>You must mark the <b>start</b> and <b>end</b> of each block by pressing the <b>SPACE</b> key.</li>
            <li>The first SPACE marks the start of the block.</li>
            <li>The second SPACE marks the end of the block and advances to the next one.</li>
        </ul>

        <p><b>Available controls:</b></p>
        <ul>
            <li><b>SPACE:</b> Mark start/end of block</li>
            <li><b>Back:</b> Undo last action</li>
            <li><b>Restart:</b> Restart current block</li>
            <li><b>Speed:</b> Adjust playback speed</li>
        </ul>

        <p><b>Tip:</b> You can pause the audio at any time to take your time.</p>
        """)

        info_label = QLabel(explanation_text)
        info_label.setWordWrap(True)
        info_label.setTextFormat(Qt.TextFormat.RichText)
        info_label.setAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop)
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
        # Update title label
        title_label = self.findChild(QLabel)
        if title_label:
            title_label.setText(f"<h2>{self.tr('Manual Lyrics Synchronization')}</h2>")
        # Update explanation text
        info_label = self.findChildren(QLabel)
        if len(info_label) > 1:
            explanation_text = self.tr("""
        <p>You are about to start the manual synchronization process of lyrics with audio.</p>

        <p><b>How does it work?</b></p>
        <ul>
            <li>You will listen to the audio while viewing each lyrics text block.</li>
            <li>You must mark the <b>start</b> and <b>end</b> of each block by pressing the <b>SPACE</b> key.</li>
            <li>The first SPACE marks the start of the block.</li>
            <li>The second SPACE marks the end of the block and advances to the next one.</li>
        </ul>

        <p><b>Available controls:</b></p>
        <ul>
            <li><b>SPACE:</b> Mark start/end of block</li>
            <li><b>Back:</b> Undo last action</li>
            <li><b>Restart:</b> Restart current block</li>
            <li><b>Speed:</b> Adjust playback speed</li>
        </ul>

        <p><b>Tip:</b> You can pause the audio at any time to take your time.</p>
        """)
            info_label[1].setText(explanation_text)
        # Update buttons
        button_box = self.findChild(QDialogButtonBox)
        if button_box:
            ok_button = button_box.button(QDialogButtonBox.StandardButton.Ok)
            cancel_button = button_box.button(QDialogButtonBox.StandardButton.Cancel)
            if ok_button:
                ok_button.setText(self.tr("Start"))
            if cancel_button:
                cancel_button.setText(self.tr("Cancel"))
