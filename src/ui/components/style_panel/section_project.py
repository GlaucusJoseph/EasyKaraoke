"""Project section: global appearance and the two slot positions."""

from __future__ import annotations

from typing import Any, Dict, Optional

from PyQt6.QtCore import QEvent, pyqtSignal
from PyQt6.QtWidgets import QFormLayout, QGroupBox, QLabel, QSpinBox, QVBoxLayout, QWidget

from src.models import LyricsModel
from src.ui.components.style_panel.style_form import StyleForm
from src.utils.layout import normalize_layout
from src.utils.style_utils import DEFAULT_GLOBAL_STYLES, JAPANESE_STYLE_KEYS, deep_merge


class ProjectSection(QWidget):
    """Edits ``model.global_styles`` and ``model.layout``."""

    changed = pyqtSignal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self._model: Optional[LyricsModel] = None
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)

        self.hint_label = QLabel()
        self.hint_label.setProperty("muted", True)
        self.hint_label.setWordWrap(True)
        layout.addWidget(self.hint_label)

        self.appearance_box = QGroupBox()
        box_layout = QVBoxLayout(self.appearance_box)
        self.form = StyleForm(inheritable=False)
        self.form.field_changed.connect(self._on_field_changed)
        self.form.field_reset.connect(self._on_field_reset)
        box_layout.addWidget(self.form)
        layout.addWidget(self.appearance_box)

        self.positions_box = QGroupBox()
        positions = QFormLayout(self.positions_box)
        self.upper_spin = self._percent_spin("upper_y")
        self.lower_spin = self._percent_spin("lower_y")
        self.upper_label = QLabel()
        self.lower_label = QLabel()
        positions.addRow(self.upper_label, self.upper_spin)
        positions.addRow(self.lower_label, self.lower_spin)
        self.positions_hint = QLabel()
        self.positions_hint.setProperty("muted", True)
        self.positions_hint.setWordWrap(True)
        positions.addRow(self.positions_hint)
        layout.addWidget(self.positions_box)
        layout.addStretch()

        self._retranslate_ui()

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
        self.appearance_box.setTitle(self.tr("Appearance"))
        self.positions_box.setTitle(self.tr("Positions"))
        self.upper_label.setText(self.tr("Upper line:"))
        self.lower_label.setText(self.tr("Lower line:"))
        self.positions_hint.setText(
            self.tr(
                "Height of each line, from the top of the video. Assign them in "
                "Lyrics → Blocks."
            )
        )
        self.form.retranslate()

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
