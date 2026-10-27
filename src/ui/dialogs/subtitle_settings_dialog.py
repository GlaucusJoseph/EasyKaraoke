"""Dialog for subtitle configuration settings.

These settings affect both preview generation and final export because they
modify how the ASS file is generated (not the stored block timings).
"""

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import (
    QCheckBox,
    QDialog,
    QDialogButtonBox,
    QDoubleSpinBox,
    QFormLayout,
    QLabel,
    QVBoxLayout,
)

from src.services.subtitles import (
    DEFAULT_FILL_LEAD_SECONDS,
    MAX_FILL_LEAD_SECONDS,
    normalize_fill_lead,
)


class SubtitleSettingsDialog(QDialog):
    """Dialog to configure subtitle-generation options."""

    def __init__(
        self,
        parent=None,
        advance_subtitles: bool = False,
        uppercase_subtitles: bool = False,
        fill_lead_seconds: float = DEFAULT_FILL_LEAD_SECONDS,
    ):
        super().__init__(parent)
        self.setWindowTitle(self.tr("Subtitle Settings"))
        self.setModal(True)
        self.setMinimumWidth(460)

        self._advance_default = bool(advance_subtitles)
        self._uppercase_default = bool(uppercase_subtitles)
        self._fill_lead_default = normalize_fill_lead(fill_lead_seconds)

        self._setup_ui()

    def _setup_ui(self):
        layout = QVBoxLayout()
        self.setLayout(layout)

        title = QLabel("<b>" + self.tr("Subtitle settings") + "</b>")
        title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(title)

        desc = QLabel(
            self.tr("These options affect both Preview and final Export. They do not change saved timings; only how the .ass file is generated.")
        )
        desc.setWordWrap(True)
        desc.setTextFormat(Qt.TextFormat.RichText)
        layout.addWidget(desc)

        self.advance_checkbox = QCheckBox(self.tr("Advance subtitle appearance by 1.5s"))
        self.advance_checkbox.setChecked(self._advance_default)
        self.advance_checkbox.setToolTip(
            self.tr("Makes subtitles appear 1.5s earlier (in .ass).")
        )
        layout.addWidget(self.advance_checkbox)

        self.uppercase_checkbox = QCheckBox(self.tr("Convert lyrics to UPPERCASE"))
        self.uppercase_checkbox.setChecked(self._uppercase_default)
        self.uppercase_checkbox.setToolTip(
            self.tr("Converts the text in .ass to uppercase.")
        )
        layout.addWidget(self.uppercase_checkbox)

        fill_form = QFormLayout()
        self.fill_lead_spin = QDoubleSpinBox()
        self.fill_lead_spin.setRange(0.0, MAX_FILL_LEAD_SECONDS)
        self.fill_lead_spin.setSingleStep(0.05)
        self.fill_lead_spin.setDecimals(2)
        self.fill_lead_spin.setSuffix(" s")
        self.fill_lead_spin.setValue(self._fill_lead_default)
        self.fill_lead_spin.setToolTip(
            self.tr(
                "Paints each syllable slightly before it is heard, so the color "
                "cues the singer instead of following the voice. It does not "
                "change when phrases appear. 0 = exactly on the voice."
            )
        )
        fill_form.addRow(self.tr("Fill lead:"), self.fill_lead_spin)
        layout.addLayout(fill_form)

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        ok_btn = buttons.button(QDialogButtonBox.StandardButton.Ok)
        cancel_btn = buttons.button(QDialogButtonBox.StandardButton.Cancel)
        if ok_btn:
            ok_btn.setText(self.tr("Save"))
        if cancel_btn:
            cancel_btn.setText(self.tr("Cancel"))
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def get_settings(self) -> dict:
        """Return the selected settings as a serializable dict."""
        return {
            "advance_subtitles": bool(self.advance_checkbox.isChecked()),
            "uppercase_subtitles": bool(self.uppercase_checkbox.isChecked()),
            "fill_lead_seconds": normalize_fill_lead(self.fill_lead_spin.value()),
        }

