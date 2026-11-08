"""Global section: the song's language and how the lyrics look on screen.

The project's song language (which Auto-Sync models are used), appearance (``model.global_styles``), which lyrics are shown, the two line
positions (``model.layout``) plus their automatic assignment, and when the
text appears (project ``subtitle_settings``).
"""

from __future__ import annotations

from typing import Any, Dict, Optional

from PyQt6.QtCore import QEvent, pyqtSignal
from PyQt6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDoubleSpinBox,
    QFormLayout,
    QGroupBox,
    QLabel,
    QMessageBox,
    QPushButton,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from src.core.subtitle_generator import (
    LYRICS_DISPLAY_ALT,
    LYRICS_DISPLAY_BOTH,
    LYRICS_DISPLAY_FURIGANA,
    LYRICS_DISPLAY_PRIMARY,
    normalize_lyrics_display,
)
from src.models import LyricsModel
from src.services.subtitles import (
    MAX_FILL_LEAD_SECONDS,
    normalize_fill_lead,
    subtitle_settings_from_project,
)
from src.ui.components.song_language import SongLanguageCombo
from src.ui.components.style_panel.style_form import StyleForm
from src.utils.layout import normalize_layout
from src.utils.style_utils import DEFAULT_GLOBAL_STYLES, JAPANESE_STYLE_KEYS, deep_merge

# Keys of project ``subtitle_settings`` edited here.
SUBTITLE_SETTING_KEYS = (
    "advance_subtitles",
    "uppercase_subtitles",
    "fill_lead_seconds",
    "lyrics_display",
    "alt_on_top",
)


class ProjectSection(QWidget):
    """Edits ``model.global_styles``, ``model.layout`` and subtitle settings."""

    changed = pyqtSignal()
    # Project subtitle settings (``SUBTITLE_SETTING_KEYS``) edited by the user.
    subtitle_settings_changed = pyqtSignal(dict)
    # Run overlap-based position assignment on all synced phrases.
    auto_assign_requested = pyqtSignal()
    # Project song language edited by the user (auto / ja / multi).
    song_language_changed = pyqtSignal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._model: Optional[LyricsModel] = None
        self._settings: Dict[str, Any] = subtitle_settings_from_project(None)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)

        self.hint_label = QLabel()
        self.hint_label.setProperty("muted", True)
        self.hint_label.setWordWrap(True)
        layout.addWidget(self._build_song_box())
        layout.addWidget(self.hint_label)

        layout.addWidget(self._build_lyrics_box())

        self.appearance_box = QGroupBox()
        box_layout = QVBoxLayout(self.appearance_box)
        self.form = StyleForm(inheritable=False)
        self.form.field_changed.connect(self._on_field_changed)
        self.form.field_reset.connect(self._on_field_reset)
        box_layout.addWidget(self.form)
        layout.addWidget(self.appearance_box)

        layout.addWidget(self._build_positions_box())
        layout.addWidget(self._build_timing_box())
        layout.addStretch()

        self._retranslate_ui()

    # ------------------------------------------------------------------ UI

    def _build_song_box(self) -> QGroupBox:
        self.song_box = QGroupBox()
        form = QFormLayout(self.song_box)
        self.song_language_combo = SongLanguageCombo()
        self.song_language_combo.currentIndexChanged.connect(
            lambda _index: self.song_language_changed.emit(self.song_language_combo.value())
        )
        self.song_language_label = QLabel()
        form.addRow(self.song_language_label, self.song_language_combo)
        return self.song_box

    def _build_lyrics_box(self) -> QGroupBox:
        self.lyrics_box = QGroupBox()
        form = QFormLayout(self.lyrics_box)
        self.lyrics_display_combo = QComboBox()
        for key in (
            LYRICS_DISPLAY_PRIMARY,
            LYRICS_DISPLAY_ALT,
            LYRICS_DISPLAY_BOTH,
            LYRICS_DISPLAY_FURIGANA,
        ):
            self.lyrics_display_combo.addItem("", key)
        self.lyrics_display_combo.currentIndexChanged.connect(self._on_settings_edited)
        self.lyrics_display_label = QLabel()
        form.addRow(self.lyrics_display_label, self.lyrics_display_combo)

        self.alt_on_top_checkbox = QCheckBox()
        self.alt_on_top_checkbox.toggled.connect(self._on_settings_edited)
        form.addRow("", self.alt_on_top_checkbox)

        self.uppercase_checkbox = QCheckBox()
        self.uppercase_checkbox.toggled.connect(self._on_settings_edited)
        form.addRow("", self.uppercase_checkbox)
        return self.lyrics_box

    def _build_positions_box(self) -> QGroupBox:
        self.positions_box = QGroupBox()
        positions = QFormLayout(self.positions_box)
        self.upper_spin = self._percent_spin("upper_y")
        self.lower_spin = self._percent_spin("lower_y")
        self.upper_label = QLabel()
        self.lower_label = QLabel()
        positions.addRow(self.upper_label, self.upper_spin)
        positions.addRow(self.lower_label, self.lower_spin)
        self.auto_assign_button = QPushButton()
        self.auto_assign_button.clicked.connect(self._on_auto_assign_clicked)
        positions.addRow(self.auto_assign_button)
        self.positions_hint = QLabel()
        self.positions_hint.setProperty("muted", True)
        self.positions_hint.setWordWrap(True)
        positions.addRow(self.positions_hint)
        return self.positions_box

    def _build_timing_box(self) -> QGroupBox:
        self.timing_box = QGroupBox()
        form = QFormLayout(self.timing_box)
        self.advance_checkbox = QCheckBox()
        self.advance_checkbox.toggled.connect(self._on_settings_edited)
        form.addRow(self.advance_checkbox)

        self.fill_lead_spin = QDoubleSpinBox()
        self.fill_lead_spin.setRange(0.0, MAX_FILL_LEAD_SECONDS)
        self.fill_lead_spin.setSingleStep(0.05)
        self.fill_lead_spin.setDecimals(2)
        self.fill_lead_spin.setSuffix(" s")
        self.fill_lead_spin.valueChanged.connect(self._on_settings_edited)
        self.fill_lead_label = QLabel()
        form.addRow(self.fill_lead_label, self.fill_lead_spin)
        return self.timing_box

    def _percent_spin(self, key: str) -> QSpinBox:
        spin = QSpinBox()
        spin.setRange(5, 95)
        spin.setSuffix(" %")
        spin.valueChanged.connect(lambda v: self._on_layout_changed(key, v))
        return spin

    def changeEvent(self, event: QEvent) -> None:
        if event.type() == QEvent.Type.LanguageChange:
            self._retranslate_ui()
        super().changeEvent(event)

    def _retranslate_ui(self) -> None:
        self.hint_label.setText(
            self.tr("Applies to every phrase. Groups and phrases can override it.")
        )
        self.song_box.setTitle(self.tr("Song"))
        self.song_language_label.setText(self.tr("Language:"))
        self.song_language_combo.retranslate()
        self.lyrics_box.setTitle(self.tr("Lyrics shown"))
        self.lyrics_display_label.setText(self.tr("Show:"))
        for index, text in enumerate(
            (
                self.tr("Romaji"),
                self.tr("Japanese"),
                self.tr("Both"),
                self.tr("Japanese with furigana"),
            )
        ):
            self.lyrics_display_combo.setItemText(index, text)
        self.alt_on_top_checkbox.setText(self.tr("Japanese above romaji"))
        self.alt_on_top_checkbox.setToolTip(
            self.tr("When both are shown, the top row is drawn smaller.")
        )
        self.uppercase_checkbox.setText(self.tr("Convert lyrics to UPPERCASE"))

        self.appearance_box.setTitle(self.tr("Appearance"))

        self.positions_box.setTitle(self.tr("Positions"))
        self.upper_label.setText(self.tr("Upper line:"))
        self.lower_label.setText(self.tr("Lower line:"))
        self.auto_assign_button.setText(self.tr("Auto-assign positions"))
        self.auto_assign_button.setToolTip(
            self.tr(
                "Alternate upper/lower for phrases that are on screen at the "
                "same time. Only positions change."
            )
        )
        self.positions_hint.setText(
            self.tr(
                "Height of each line, from the top of the video. Auto-sync "
                "assigns phrases without a position; change one by hand in "
                "Lyrics → Blocks."
            )
        )

        self.timing_box.setTitle(self.tr("Timing on screen"))
        self.advance_checkbox.setText(self.tr("Show each phrase 1.5 s before it is sung"))
        self.advance_checkbox.setToolTip(
            self.tr("A phrase waits until its line is free, so the lead can be shorter.")
        )
        self.fill_lead_label.setText(self.tr("Fill lead:"))
        self.fill_lead_spin.setToolTip(
            self.tr(
                "Paints each syllable slightly before it is heard, so the color "
                "cues the singer instead of following the voice. It does not "
                "change when phrases appear. 0 = exactly on the voice."
            )
        )
        self._update_lyrics_controls()
        self.form.retranslate()

    # ---------------------------------------------------------- public API

    def resolved_styles(self) -> Dict[str, Any]:
        if not self._model:
            return dict(DEFAULT_GLOBAL_STYLES)
        return deep_merge(DEFAULT_GLOBAL_STYLES, self._model.global_styles)

    def load(self, model: Optional[LyricsModel]) -> None:
        self._model = model
        self.setEnabled(model is not None)
        self.form.set_japanese_available(bool(model and model.has_alt_text()))
        self._show_values()
        layout = normalize_layout(model.layout if model else None)
        for spin, key in ((self.upper_spin, "upper_y"), (self.lower_spin, "lower_y")):
            spin.blockSignals(True)
            spin.setValue(layout[key])
            spin.blockSignals(False)
        self._update_lyrics_controls()
        self.auto_assign_button.setEnabled(bool(model and model.get_positioned_blocks()))

    def set_subtitle_settings(self, settings: Optional[Dict[str, Any]]) -> None:
        """Show the project's subtitle settings (no signal emitted)."""
        self._settings = subtitle_settings_from_project({"subtitle_settings": settings or {}})
        widgets = (
            self.lyrics_display_combo,
            self.alt_on_top_checkbox,
            self.uppercase_checkbox,
            self.advance_checkbox,
            self.fill_lead_spin,
        )
        for widget in widgets:
            widget.blockSignals(True)
        try:
            index = self.lyrics_display_combo.findData(self._settings["lyrics_display"])
            self.lyrics_display_combo.setCurrentIndex(max(0, index))
            self.alt_on_top_checkbox.setChecked(self._settings["alt_on_top"])
            self.uppercase_checkbox.setChecked(self._settings["uppercase_subtitles"])
            self.advance_checkbox.setChecked(self._settings["advance_subtitles"])
            self.fill_lead_spin.setValue(self._settings["fill_lead_seconds"])
        finally:
            for widget in widgets:
                widget.blockSignals(False)
        self._update_lyrics_controls()

    def set_song_language(self, value: object) -> None:
        """Show the project's song language (no signal emitted)."""
        self.song_language_combo.blockSignals(True)
        self.song_language_combo.set_value(value)
        self.song_language_combo.blockSignals(False)

    def subtitle_settings(self) -> Dict[str, Any]:
        """Current values of ``SUBTITLE_SETTING_KEYS``."""
        return {
            "advance_subtitles": self.advance_checkbox.isChecked(),
            "uppercase_subtitles": self.uppercase_checkbox.isChecked(),
            "fill_lead_seconds": normalize_fill_lead(self.fill_lead_spin.value()),
            "lyrics_display": normalize_lyrics_display(
                self.lyrics_display_combo.currentData()
            ),
            "alt_on_top": self.alt_on_top_checkbox.isChecked(),
        }

    # ------------------------------------------------------------ internals

    def _has_japanese(self) -> bool:
        return bool(self._model and self._model.has_alt_text())

    def _update_lyrics_controls(self) -> None:
        has_japanese = self._has_japanese()
        self.lyrics_display_combo.setEnabled(has_japanese)
        both = self.lyrics_display_combo.currentData() == LYRICS_DISPLAY_BOTH
        self.alt_on_top_checkbox.setEnabled(has_japanese and both)
        if has_japanese:
            self.lyrics_display_combo.setToolTip(
                self.tr(
                    "For lyrics written as Japanese/romaji line pairs: which version "
                    "to show. Timing always follows the romaji."
                )
            )
        else:
            self.lyrics_display_combo.setToolTip(
                self.tr(
                    "No Japanese lines in these lyrics: write each Japanese line "
                    "with its romaji line below it."
                )
            )

    def _on_settings_edited(self, *_args) -> None:
        self._update_lyrics_controls()
        self.subtitle_settings_changed.emit(self.subtitle_settings())

    def _on_auto_assign_clicked(self) -> None:
        if self._model and any(b.slot for b in self._model.get_blocks()):
            reply = QMessageBox.question(
                self,
                self.tr("Auto-assign positions"),
                self.tr("This replaces the positions of all synced phrases. Continue?"),
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.Yes,
            )
            if reply != QMessageBox.StandardButton.Yes:
                return
        self.auto_assign_requested.emit()

    def _show_values(self) -> None:
        # global_styles starts as a copy of the defaults: only a value that
        # differs from the default counts as set by the user.
        own = {
            key
            for key, value in (self._model.global_styles if self._model else {}).items()
            if key in JAPANESE_STYLE_KEYS
            and value not in (None, "")
            and value != DEFAULT_GLOBAL_STYLES.get(key)
        }
        self.form.set_values(self.resolved_styles(), own)

    def _on_field_changed(self, key: str, value: Any) -> None:
        if not self._model:
            return
        self._model.global_styles[key] = value
        if key in JAPANESE_STYLE_KEYS:
            self._show_values()
        self.changed.emit()

    def _on_field_reset(self, key: str) -> None:
        """Only Japanese keys reset here: back to "same as romaji"."""
        if not self._model:
            return
        self._model.global_styles.pop(key, None)
        self._show_values()
        self.changed.emit()

    def _on_layout_changed(self, key: str, value: int) -> None:
        if not self._model:
            return
        self._model.layout = {**normalize_layout(self._model.layout), key: value}
        self.changed.emit()
