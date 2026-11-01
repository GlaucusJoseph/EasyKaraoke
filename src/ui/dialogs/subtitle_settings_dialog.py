"""Dialog for subtitle configuration settings.

These settings affect both preview generation and final export because they
modify how the ASS file is generated (not the stored block timings).
"""

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QDoubleSpinBox,
    QFormLayout,
    QLabel,
    QVBoxLayout,
)

from src.core.subtitle_generator import (
    LYRICS_DISPLAY_ALT,
    LYRICS_DISPLAY_BOTH,
    LYRICS_DISPLAY_FURIGANA,
    LYRICS_DISPLAY_PRIMARY,
    normalize_lyrics_display,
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
        lyrics_display: str = LYRICS_DISPLAY_PRIMARY,
        alt_on_top: bool = True,
        has_japanese: bool = False,
    ):
        super().__init__(parent)
        self.setWindowTitle(self.tr("Subtitle Settings"))
        self.setModal(True)
        self.setMinimumWidth(460)

        self._advance_default = bool(advance_subtitles)
        self._uppercase_default = bool(uppercase_subtitles)
        self._fill_lead_default = normalize_fill_lead(fill_lead_seconds)
        self._lyrics_display_default = normalize_lyrics_display(lyrics_display)
        self._alt_on_top_default = bool(alt_on_top)
        self._has_japanese = bool(has_japanese)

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

        # Bilingual lyrics (Japanese line + romaji line pairs in the lyrics)
        self.lyrics_display_combo = QComboBox()
        self.lyrics_display_combo.addItem(self.tr("Romaji"), LYRICS_DISPLAY_PRIMARY)
        self.lyrics_display_combo.addItem(self.tr("Japanese"), LYRICS_DISPLAY_ALT)
        self.lyrics_display_combo.addItem(self.tr("Both"), LYRICS_DISPLAY_BOTH)
        self.lyrics_display_combo.addItem(
            self.tr("Japanese with furigana"), LYRICS_DISPLAY_FURIGANA
        )
        self.lyrics_display_combo.setCurrentIndex(
            max(0, self.lyrics_display_combo.findData(self._lyrics_display_default))
        )
        self.lyrics_display_combo.setToolTip(
            self.tr(
                "For lyrics written as Japanese/romaji line pairs: which version "
                "to show. Timing always follows the romaji."
            )
        )
        fill_form.addRow(self.tr("Lyrics to show:"), self.lyrics_display_combo)

        self.alt_on_top_checkbox = QCheckBox(self.tr("Japanese above romaji"))
        self.alt_on_top_checkbox.setChecked(self._alt_on_top_default)
        self.alt_on_top_checkbox.setToolTip(
            self.tr("When both are shown, the top row is drawn smaller.")
        )
        fill_form.addRow("", self.alt_on_top_checkbox)

        self.lyrics_display_combo.currentIndexChanged.connect(
            self._update_alt_on_top_enabled
        )
        self._update_alt_on_top_enabled()
        if not self._has_japanese:
            hint = self.tr(
                "No Japanese lines in these lyrics: write each Japanese line "
                "with its romaji line below it."
            )
            self.lyrics_display_combo.setEnabled(False)
            self.alt_on_top_checkbox.setEnabled(False)
            self.lyrics_display_combo.setToolTip(hint)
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

    def _update_alt_on_top_enabled(self) -> None:
        both = self.lyrics_display_combo.currentData() == LYRICS_DISPLAY_BOTH
        self.alt_on_top_checkbox.setEnabled(both and self._has_japanese)

    def get_settings(self) -> dict:
        """Return the selected settings as a serializable dict."""
        return {
            "advance_subtitles": bool(self.advance_checkbox.isChecked()),
            "uppercase_subtitles": bool(self.uppercase_checkbox.isChecked()),
            "fill_lead_seconds": normalize_fill_lead(self.fill_lead_spin.value()),
            "lyrics_display": normalize_lyrics_display(
                self.lyrics_display_combo.currentData()
            ),
            "alt_on_top": bool(self.alt_on_top_checkbox.isChecked()),
        }

