"""Inheritable style form shared by the Project, Group and Phrase sections.

Each row edits one style key. In inheritable forms a row shows where its
value comes from ("Global", "Group") and a reset button that removes the
override, so the value is inherited again.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Dict, Iterable, Optional, Sequence, Set, Union

from PyQt6.QtCore import QT_TRANSLATE_NOOP, QCoreApplication, Qt, pyqtSignal
from PyQt6.QtGui import QColor, QFont
from PyQt6.QtWidgets import (
    QColorDialog,
    QComboBox,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QSpinBox,
    QToolButton,
    QWidget,
)

from src.utils.fonts import CURATED_FONTS
from src.utils.theme import get_color

TR_CONTEXT = "StyleForm"

KIND_COLOR = "color"
KIND_INT = "int"
KIND_FONT = "font"


@dataclass(frozen=True)
class FieldSpec:
    """One editable style key. ``label`` is a source string in ``TR_CONTEXT``."""

    key: str
    kind: str
    label: str
    minimum: int = 0
    maximum: int = 100
    suffix: str = ""


FONT_FIELD = FieldSpec("font_family", KIND_FONT, QT_TRANSLATE_NOOP("StyleForm", "Font:"))
SIZE_FIELD = FieldSpec(
    "font_size", KIND_INT, QT_TRANSLATE_NOOP("StyleForm", "Size:"), 20, 200, " px"
)
SUNG_FIELD = FieldSpec(
    "text_color", KIND_COLOR, QT_TRANSLATE_NOOP("StyleForm", "Sung color:")
)
UNSUNG_FIELD = FieldSpec(
    "karaoke_secondary_color", KIND_COLOR, QT_TRANSLATE_NOOP("StyleForm", "Unsung color:")
)
OUTLINE_COLOR_FIELD = FieldSpec(
    "stroke_color", KIND_COLOR, QT_TRANSLATE_NOOP("StyleForm", "Outline color:")
)
OUTLINE_WIDTH_FIELD = FieldSpec(
    "stroke_width", KIND_INT, QT_TRANSLATE_NOOP("StyleForm", "Outline:"), 0, 20, " px"
)
SHADOW_FIELD = FieldSpec(
    "shadow", KIND_INT, QT_TRANSLATE_NOOP("StyleForm", "Shadow:"), 0, 10, " px"
)

ALL_FIELDS: Sequence[FieldSpec] = (
    FONT_FIELD,
    SIZE_FIELD,
    SUNG_FIELD,
    UNSUNG_FIELD,
    OUTLINE_COLOR_FIELD,
    OUTLINE_WIDTH_FIELD,
    SHADOW_FIELD,
)
COLOR_FIELDS: Sequence[FieldSpec] = (SUNG_FIELD, UNSUNG_FIELD, OUTLINE_COLOR_FIELD)


class ColorButton(QPushButton):
    """Swatch button that opens a color dialog and emits the chosen hex."""

    color_picked = pyqtSignal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._color = "#FFFFFF"
        self.setFixedSize(56, 26)
        self.clicked.connect(self._pick)
        self.set_color(self._color)

    def color(self) -> str:
        return self._color

    def set_color(self, color: str) -> None:
        self._color = QColor(color).name().upper() if QColor(color).isValid() else "#FFFFFF"
        self.setStyleSheet(
            f"background-color: {self._color}; border: 1px solid {get_color('border')};"
            " border-radius: 4px;"
        )

    def _pick(self) -> None:
        chosen = QColorDialog.getColor(QColor(self._color), self)
        if chosen.isValid():
            self.set_color(chosen.name())
            self.color_picked.emit(self._color)


class _Row:
    """Widgets of one form row."""

    def __init__(self, spec: FieldSpec, form: "StyleForm"):
        self.spec = spec
        self.label = QLabel()
        self.origin = QLabel()
        self.origin.setProperty("muted", True)
        self.reset = QToolButton()
        self.reset.setText("↺")
        self.reset.setAutoRaise(True)
        self.reset.clicked.connect(lambda: form.field_reset.emit(spec.key))

        if spec.kind == KIND_COLOR:
            self.editor = ColorButton()
            self.editor.color_picked.connect(lambda v: form.field_changed.emit(spec.key, v))
        elif spec.kind == KIND_INT:
            self.editor = QSpinBox()
            self.editor.setRange(spec.minimum, spec.maximum)
            self.editor.setSuffix(spec.suffix)
            self.editor.valueChanged.connect(lambda v: form.field_changed.emit(spec.key, v))
        else:
            self.editor = QComboBox()
            self.editor.activated.connect(
                lambda _i: form.field_changed.emit(spec.key, self.editor.currentData())
            )

        self.container = QWidget()
        layout = QHBoxLayout(self.container)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self.editor)
        layout.addWidget(self.origin)
        layout.addStretch()
        layout.addWidget(self.reset)

    def set_value(self, value: Any) -> None:
        self.editor.blockSignals(True)
        try:
            if self.spec.kind == KIND_COLOR:
                self.editor.set_color(str(value))
            elif self.spec.kind == KIND_INT:
                try:
                    self.editor.setValue(int(value))
                except (TypeError, ValueError):
                    self.editor.setValue(self.spec.minimum)
            else:
                _fill_font_combo(self.editor, str(value))
        finally:
            self.editor.blockSignals(False)


def _fill_font_combo(combo: QComboBox, current: str) -> None:
    """Curated fonts; an unknown current font (old projects) is kept as an item."""
    families = list(CURATED_FONTS)
    if current and current not in families:
        families.append(current)
    combo.clear()
    for family in families:
        combo.addItem(family, family)
        combo.setItemData(combo.count() - 1, QFont(family), Qt.ItemDataRole.FontRole)
    combo.setCurrentIndex(max(0, combo.findData(current)))


class StyleForm(QWidget):
    """Form of style rows. Values are pushed in; edits come out as signals."""

    field_changed = pyqtSignal(str, object)  # key, new value
    field_reset = pyqtSignal(str)  # key whose override should be removed

    def __init__(
        self,
        fields: Iterable[FieldSpec] = ALL_FIELDS,
        *,
        inheritable: bool,
        parent=None,
    ):
        super().__init__(parent)
        self._inheritable = inheritable
        self.rows: Dict[str, _Row] = {}
        form = QFormLayout(self)
        form.setContentsMargins(0, 0, 0, 0)
        for spec in fields:
            row = _Row(spec, self)
            row.reset.setVisible(False)
            self.rows[spec.key] = row
            form.addRow(row.label, row.container)
        self.retranslate()

    def retranslate(self) -> None:
        for row in self.rows.values():
            row.label.setText(QCoreApplication.translate(TR_CONTEXT, row.spec.label))
            row.reset.setToolTip(self.tr("Use the inherited value"))

    def set_values(
        self,
        resolved: Dict[str, Any],
        overridden: Optional[Set[str]] = None,
        origins: Union[str, Dict[str, str]] = "",
    ) -> None:
        """Show ``resolved`` values; keys in ``overridden`` are own values.

        ``origins`` names where inherited values come from: one label for all
        keys, or a per-key mapping.
        """
        overridden = overridden or set()
        for key, row in self.rows.items():
            row.set_value(resolved.get(key))
            own = key in overridden
            origin = origins.get(key, "") if isinstance(origins, dict) else origins
            row.reset.setVisible(self._inheritable and own)
            row.origin.setText("" if (own or not self._inheritable) else origin)
