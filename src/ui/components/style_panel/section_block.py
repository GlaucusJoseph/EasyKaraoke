"""Phrase section: per-phrase overrides and entry effects."""

from __future__ import annotations

from typing import Any, Dict, Optional

from PyQt6.QtCore import QEvent, pyqtSignal
from PyQt6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDoubleSpinBox,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QVBoxLayout,
    QWidget,
)

from src.models import LyricBlock, LyricsModel
from src.ui.components.style_panel.style_form import StyleForm
from src.utils.layout import SLOT_LOWER, SLOT_UPPER

SLIDE_DIRECTIONS = ("left", "right", "top", "bottom")

# Legacy projects stored the translated direction label.
_SLIDE_ALIASES = {
    "izquierda": "left",
    "derecha": "right",
    "arriba": "top",
    "abajo": "bottom",
}


def normalize_slide_direction(value: Any) -> str:
    text = str(value or "").strip().lower()
    for alias, key in _SLIDE_ALIASES.items():
        if alias in text:
            return key
    for key in SLIDE_DIRECTIONS:
        if key in text:
            return key
    return "left"


class _EffectRow:
    """Checkbox + duration (+ optional direction) for one effect."""

    def __init__(self, with_direction: bool = False):
        self.enabled = QCheckBox()
        self.duration = QDoubleSpinBox()
        self.duration.setRange(0.1, 5.0)
        self.duration.setSingleStep(0.1)
        self.duration.setSuffix(" s")
        self.direction: Optional[QComboBox] = QComboBox() if with_direction else None
        self.widget = QWidget()
        layout = QHBoxLayout(self.widget)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self.enabled)
        if self.direction is not None:
            layout.addWidget(self.direction)
        layout.addWidget(self.duration)
        layout.addStretch()

    def load(self, config: Dict[str, Any]) -> None:
        widgets = [self.enabled, self.duration] + ([self.direction] if self.direction else [])
        for w in widgets:
            w.blockSignals(True)
        self.enabled.setChecked(bool(config.get("enabled")))
        self.duration.setValue(float(config.get("duration", 0.5) or 0.5))
        if self.direction is not None:
            key = normalize_slide_direction(config.get("direction"))
            self.direction.setCurrentIndex(max(0, self.direction.findData(key)))
        for w in widgets:
            w.blockSignals(False)
        self.duration.setEnabled(self.enabled.isChecked())
        if self.direction is not None:
            self.direction.setEnabled(self.enabled.isChecked())

    def value(self) -> Dict[str, Any]:
        config: Dict[str, Any] = {
            "enabled": self.enabled.isChecked(),
            "duration": round(self.duration.value(), 2),
        }
        if self.direction is not None:
            config["direction"] = self.direction.currentData()
        return config


class BlockSection(QWidget):
    """Edits ``block.styles`` of the selected phrase (sparse overrides)."""

    changed = pyqtSignal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self._model: Optional[LyricsModel] = None
        self._block: Optional[LyricBlock] = None
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)

        self.placeholder = QLabel()
        self.placeholder.setProperty("muted", True)
        self.placeholder.setWordWrap(True)
        layout.addWidget(self.placeholder)

        self.content = QWidget()
        content = QVBoxLayout(self.content)
        content.setContentsMargins(0, 0, 0, 0)

        self.info_box = QGroupBox()
        info = QFormLayout(self.info_box)
        self.text_value = QLabel()
        self.text_value.setWordWrap(True)
        self.time_value = QLabel()
        self.group_value = QLabel()
        self.slot_value = QLabel()
        self.info_labels = [QLabel() for _ in range(4)]
        for label, value in zip(
            self.info_labels,
            (self.text_value, self.time_value, self.group_value, self.slot_value),
        ):
            info.addRow(label, value)
        content.addWidget(self.info_box)

        self.style_box = QGroupBox()
        style_layout = QVBoxLayout(self.style_box)
        self.override_hint = QLabel()
        self.override_hint.setProperty("muted", True)
        self.override_hint.setWordWrap(True)
        style_layout.addWidget(self.override_hint)
        self.form = StyleForm(inheritable=True)
        self.form.field_changed.connect(self._on_field_changed)
        self.form.field_reset.connect(self._on_field_reset)
        style_layout.addWidget(self.form)
        content.addWidget(self.style_box)

        self.effects_box = QGroupBox()
        effects = QFormLayout(self.effects_box)
        self.fade_in = _EffectRow()
        self.fade_out = _EffectRow()
        self.slide = _EffectRow(with_direction=True)
        self.effect_labels = [QLabel() for _ in range(3)]
        for label, row in zip(self.effect_labels, (self.fade_in, self.fade_out, self.slide)):
            effects.addRow(label, row.widget)
            row.enabled.toggled.connect(self._on_effects_changed)
            row.duration.valueChanged.connect(self._on_effects_changed)
            if row.direction is not None:
                row.direction.activated.connect(self._on_effects_changed)
        content.addWidget(self.effects_box)

        layout.addWidget(self.content)
        layout.addStretch()
        self._retranslate_ui()
        self.load(None, None)

    def changeEvent(self, event: QEvent) -> None:
        if event.type() == QEvent.Type.LanguageChange:
            self._retranslate_ui()
        super().changeEvent(event)

    def _retranslate_ui(self) -> None:
        self.placeholder.setText(
            self.tr("Select a phrase in the timeline or in Lyrics → Blocks.")
        )
        self.info_box.setTitle(self.tr("Phrase"))
        for label, text in zip(
            self.info_labels,
            (self.tr("Text:"), self.tr("Time:"), self.tr("Group:"), self.tr("Position:")),
        ):
            label.setText(text)
        self.style_box.setTitle(self.tr("Appearance of this phrase"))
        self.override_hint.setText(
            self.tr("Changing a value overrides it for this phrase only; ↺ inherits it again.")
        )
        self.effects_box.setTitle(self.tr("Effects"))
        for label, text in zip(
            self.effect_labels, (self.tr("Fade in:"), self.tr("Fade out:"), self.tr("Slide in:"))
        ):
            label.setText(text)
        direction = self.slide.direction
        current = direction.currentData()
        direction.clear()
        for key, text in zip(
            SLIDE_DIRECTIONS,
            (self.tr("From left"), self.tr("From right"), self.tr("From top"), self.tr("From bottom")),
        ):
            direction.addItem(text, key)
        direction.setCurrentIndex(max(0, direction.findData(current)))
        self.form.retranslate()
        self._fill_info()

    # ---------------------------------------------------------------- data

    def load(self, model: Optional[LyricsModel], block: Optional[LyricBlock]) -> None:
        self._model = model
        self._block = block if model is not None else None
        has_block = self._block is not None
        self.placeholder.setVisible(not has_block)
        self.content.setVisible(has_block)
        if not has_block:
            return
        self._fill_info()
        resolved = self.resolved_styles()
        group_styles = model.get_group_styles(block.group) if block.group else {}
        origins = {
            key: (self.tr("Group") if key in group_styles else self.tr("Global"))
            for key in self.form.rows
        }
        self.form.set_values(resolved, set(block.styles), origins)
        effects = resolved.get("effects") or {}
        self.fade_in.load(effects.get("fade_in") or {})
        self.fade_out.load(effects.get("fade_out") or {})
        self.slide.load(effects.get("slide") or {})

    def resolved_styles(self) -> Dict[str, Any]:
        if not self._model or not self._block:
            return {}
        return self._model.resolve_block_styles(self._block)

    def _fill_info(self) -> None:
        block = self._block
        if block is None:
            return
        self.text_value.setText(block.text)
        if block.is_positioned():
            self.time_value.setText(f"{block.start_time:.2f}s – {block.end_time:.2f}s")
        else:
            self.time_value.setText(self.tr("Not synced"))
        self.group_value.setText(block.group or self.tr("(No group)"))
        slot_text = {SLOT_UPPER: self.tr("Upper"), SLOT_LOWER: self.tr("Lower")}
        self.slot_value.setText(slot_text.get(block.slot, self.tr("Default")))

    # ------------------------------------------------------------- actions

    def _on_field_changed(self, key: str, value: Any) -> None:
        if not self._block:
            return
        self._block.styles[key] = value
        self.load(self._model, self._block)
        self.changed.emit()

    def _on_field_reset(self, key: str) -> None:
        if not self._block:
            return
        self._block.styles.pop(key, None)
        self.load(self._model, self._block)
        self.changed.emit()

    def _on_effects_changed(self, *_args) -> None:
        if not self._block:
            return
        for row in (self.fade_in, self.fade_out, self.slide):
            row.duration.setEnabled(row.enabled.isChecked())
            if row.direction is not None:
                row.direction.setEnabled(row.enabled.isChecked())
        self._block.styles["effects"] = {
            "fade_in": self.fade_in.value(),
            "fade_out": self.fade_out.value(),
            "slide": self.slide.value(),
        }
        self.changed.emit()
