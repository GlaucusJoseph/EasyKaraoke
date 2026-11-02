"""Inheritable style form shared by the Project, Group and Phrase sections.

Compact layout: related keys share a row (font + size, sung + unsung colors,
outline color + width, shadow). A field's origin ("Global", "Group", "Same as
romaji") is shown in its tooltip; the ↺ button next to it appears only when
the value is set at this level and removes the override, so the value is
inherited again.

Bilingual lyrics add a Romaji | Japanese switch: the Japanese page edits the
``ja_*`` keys (font, colors, outline, shadow of the Japanese text). Unset
Japanese values follow the romaji ones.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Dict, Iterable, List, Optional, Sequence, Set, Tuple, Union

from PyQt6.QtCore import QT_TRANSLATE_NOOP, QCoreApplication, Qt, pyqtSignal
from PyQt6.QtGui import QColor
from PyQt6.QtWidgets import (
    QColorDialog,
    QComboBox,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QSizePolicy,
    QSpinBox,
    QStackedWidget,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from src.ui.components.segmented import SegmentedControl
from src.utils.fonts import (
    font_choices,
    font_display_name,
    japanese_font_choices,
    qfont_for,
)
from src.utils.style_utils import JAPANESE_STYLE_KEYS, japanese_row_styles
from src.utils.theme import get_color

TR_CONTEXT = "StyleForm"

KIND_COLOR = "color"
KIND_INT = "int"
KIND_FONT = "font"
KIND_JA_FONT = "ja_font"

SCRIPT_ROMAJI = "romaji"
SCRIPT_JAPANESE = "japanese"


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

# Japanese text of bilingual lyrics (unset = same as the romaji value).
JA_FONT_FIELD = FieldSpec(
    "ja_font_family", KIND_JA_FONT, QT_TRANSLATE_NOOP("StyleForm", "Font:")
)
JA_SIZE_FIELD = FieldSpec(
    "ja_font_size", KIND_INT, QT_TRANSLATE_NOOP("StyleForm", "Size:"), 20, 200, " px"
)
JA_SUNG_FIELD = FieldSpec(
    "ja_text_color", KIND_COLOR, QT_TRANSLATE_NOOP("StyleForm", "Sung color:")
)
JA_UNSUNG_FIELD = FieldSpec(
    "ja_karaoke_secondary_color", KIND_COLOR, QT_TRANSLATE_NOOP("StyleForm", "Unsung color:")
)
JA_OUTLINE_COLOR_FIELD = FieldSpec(
    "ja_stroke_color", KIND_COLOR, QT_TRANSLATE_NOOP("StyleForm", "Outline color:")
)
JA_OUTLINE_WIDTH_FIELD = FieldSpec(
    "ja_stroke_width", KIND_INT, QT_TRANSLATE_NOOP("StyleForm", "Outline:"), 0, 20, " px"
)
JA_SHADOW_FIELD = FieldSpec(
    "ja_shadow", KIND_INT, QT_TRANSLATE_NOOP("StyleForm", "Shadow:"), 0, 10, " px"
)

ROMAJI_FIELDS: Sequence[FieldSpec] = (
    FONT_FIELD,
    SIZE_FIELD,
    SUNG_FIELD,
    UNSUNG_FIELD,
    OUTLINE_COLOR_FIELD,
    OUTLINE_WIDTH_FIELD,
    SHADOW_FIELD,
)
JAPANESE_FIELDS: Sequence[FieldSpec] = (
    JA_FONT_FIELD,
    JA_SIZE_FIELD,
    JA_SUNG_FIELD,
    JA_UNSUNG_FIELD,
    JA_OUTLINE_COLOR_FIELD,
    JA_OUTLINE_WIDTH_FIELD,
    JA_SHADOW_FIELD,
)
ALL_FIELDS: Sequence[FieldSpec] = (*ROMAJI_FIELDS, *JAPANESE_FIELDS)
COLOR_FIELDS: Sequence[FieldSpec] = (
    SUNG_FIELD,
    UNSUNG_FIELD,
    OUTLINE_COLOR_FIELD,
    JA_SUNG_FIELD,
    JA_UNSUNG_FIELD,
    JA_OUTLINE_COLOR_FIELD,
)

# Compact rows: (row label, keys shown side by side).
_ROWS: Sequence[Tuple[str, Tuple[str, ...]]] = (
    (QT_TRANSLATE_NOOP("StyleForm", "Font:"), ("font_family", "font_size")),
    (QT_TRANSLATE_NOOP("StyleForm", "Colors:"), ("text_color", "karaoke_secondary_color")),
    (QT_TRANSLATE_NOOP("StyleForm", "Outline:"), ("stroke_color", "stroke_width")),
    (QT_TRANSLATE_NOOP("StyleForm", "Shadow:"), ("shadow",)),
)
_JAPANESE_ROWS: Sequence[Tuple[str, Tuple[str, ...]]] = (
    (QT_TRANSLATE_NOOP("StyleForm", "Font:"), ("ja_font_family", "ja_font_size")),
    (QT_TRANSLATE_NOOP("StyleForm", "Colors:"), ("ja_text_color", "ja_karaoke_secondary_color")),
    (QT_TRANSLATE_NOOP("StyleForm", "Outline:"), ("ja_stroke_color", "ja_stroke_width")),
    (QT_TRANSLATE_NOOP("StyleForm", "Shadow:"), ("ja_shadow",)),
)


class ColorButton(QPushButton):
    """Swatch button that opens a color dialog and emits the chosen hex."""

    color_picked = pyqtSignal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._color = "#FFFFFF"
        self.setFixedSize(40, 22)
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


class _Field:
    """Editor of one style key plus its ↺ reset button.

    ``origin`` holds where an inherited value comes from; it is shown in the
    editor tooltip (not as a label, to keep the panel quiet).
    """

    def __init__(self, spec: FieldSpec, form: "StyleForm"):
        self.spec = spec
        self.form = form
        self.origin = QLabel()
        self.reset = QToolButton()
        self.reset.setText("↺")
        self.reset.setAutoRaise(True)
        self.reset.setFixedSize(20, 20)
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
            # Font names are long: the combo takes the row's free width.
            self.editor.setSizeAdjustPolicy(
                QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon
            )
            self.editor.setMinimumContentsLength(8)
            self.editor.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
            self.editor.activated.connect(
                lambda _i: form.field_changed.emit(spec.key, self.editor.currentData())
            )

        self.expands = spec.kind in (KIND_FONT, KIND_JA_FONT)
        self.container = QWidget()
        self.container.setObjectName("styleFormField")
        layout = QHBoxLayout(self.container)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(2)
        layout.addWidget(self.editor, 1 if self.expands else 0)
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
            elif self.spec.kind == KIND_JA_FONT:
                _fill_font_combo(
                    self.editor,
                    str(value),
                    japanese_font_choices(),
                    self.form.font_descriptions(),
                )
            else:
                _fill_font_combo(
                    self.editor, str(value), font_choices(), self.form.font_descriptions()
                )
        finally:
            self.editor.blockSignals(False)

    def update_tooltip(self) -> None:
        label = QCoreApplication.translate(TR_CONTEXT, self.spec.label).rstrip(": ")
        origin = self.origin.text()
        self.editor.setToolTip(f"{label} · {origin}" if origin else label)


def _fill_font_combo(
    combo: QComboBox,
    current: str,
    groups: Sequence[Sequence[str]],
    tooltips: Optional[Dict[str, str]] = None,
) -> None:
    """Font groups (bundled first, then system) split by separators; an
    unknown current font (old projects) is kept as a last item."""
    groups = [list(group) for group in groups if group]
    if current and not any(current in group for group in groups):
        groups.append([current])
    combo.clear()
    for group in groups:
        if combo.count():
            combo.insertSeparator(combo.count())
        for family in group:
            combo.addItem(font_display_name(family), family)
            index = combo.count() - 1
            combo.setItemData(index, qfont_for(family), Qt.ItemDataRole.FontRole)
            if tooltips and family in tooltips:
                combo.setItemData(index, tooltips[family], Qt.ItemDataRole.ToolTipRole)
    combo.setCurrentIndex(max(0, combo.findData(current)))


class StyleForm(QWidget):
    """Form of style rows. Values are pushed in; edits come out as signals."""

    field_changed = pyqtSignal(str, object)  # key, new value
    field_reset = pyqtSignal(str)  # key whose override should be removed
    script_changed = pyqtSignal(str)  # user switched Romaji / Japanese

    def __init__(
        self,
        fields: Iterable[FieldSpec] = ALL_FIELDS,
        *,
        inheritable: bool,
        parent=None,
    ):
        super().__init__(parent)
        self._inheritable = inheritable
        self._japanese_available = False
        self.rows: Dict[str, _Field] = {}
        self._row_labels: List[Tuple[QLabel, str]] = []
        specs = {spec.key: spec for spec in fields}

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(6)
        self.script_switch = SegmentedControl([(SCRIPT_ROMAJI, ""), (SCRIPT_JAPANESE, "")])
        self.script_switch.current_changed.connect(self._on_script_clicked)
        self.script_switch.setVisible(False)
        layout.addWidget(self.script_switch)

        self.pages = QStackedWidget()
        self.pages.setObjectName("styleFormPages")
        # Pages sit inside the section's group box: no own background.
        self.pages.setStyleSheet(
            "#styleFormPages, #styleFormPages > QWidget, QWidget#styleFormRow,"
            " QWidget#styleFormField { background: transparent; }"
        )
        for rows in (_ROWS, _JAPANESE_ROWS):
            page = QWidget()
            form = QFormLayout(page)
            form.setContentsMargins(0, 0, 0, 0)
            form.setVerticalSpacing(4)
            for label_source, keys in rows:
                present = [key for key in keys if key in specs]
                if not present:
                    continue
                row_widget = QWidget()
                row_widget.setObjectName("styleFormRow")
                row_layout = QHBoxLayout(row_widget)
                row_layout.setContentsMargins(0, 0, 0, 0)
                row_layout.setSpacing(8)
                expands = False
                for key in present:
                    field = _Field(specs[key], self)
                    field.reset.setVisible(False)
                    self.rows[key] = field
                    row_layout.addWidget(field.container, 1 if field.expands else 0)
                    expands = expands or field.expands
                if not expands:
                    row_layout.addStretch()
                label = QLabel()
                self._row_labels.append((label, label_source))
                form.addRow(label, row_widget)
            self.pages.addWidget(page)
        self._has_japanese_fields = any(key in JAPANESE_STYLE_KEYS for key in self.rows)
        layout.addWidget(self.pages)
        self.script_switch.set_current(SCRIPT_ROMAJI)
        self.retranslate()

    # ---------------------------------------------------------------- texts

    def retranslate(self) -> None:
        for label, source in self._row_labels:
            label.setText(QCoreApplication.translate(TR_CONTEXT, source))
        self.script_switch.set_label(SCRIPT_ROMAJI, self.tr("Romaji"))
        self.script_switch.set_label(SCRIPT_JAPANESE, self.tr("Japanese"))
        for field in self.rows.values():
            field.reset.setToolTip(self.tr("Use the inherited value"))
            field.update_tooltip()

    def font_descriptions(self) -> Dict[str, str]:
        """Why each offered font (item tooltips)."""
        system = self.tr("Windows system font.")
        system_fonts = {
            "Yu Mincho Demibold": self.tr("Mincho (serif): the heaviest Yu Mincho weight."),
            "Yu Mincho": self.tr("Mincho (serif), regular weight; thin strokes."),
            "Yu Mincho Light": self.tr("Mincho (serif), light weight; needs a thick outline."),
            "BIZ UDPMincho Medium": self.tr(
                "Universal-design Mincho, proportional; very legible."
            ),
            "BIZ UDMincho Medium": self.tr("Universal-design Mincho, fixed width."),
            "MS PMincho": self.tr("Classic Windows Mincho, proportional."),
            "MS Mincho": self.tr("Classic Windows Mincho, fixed width."),
            "Arial Bold": self.tr("Classic neutral sans-serif."),
            "Verdana Bold": self.tr("Wide sans-serif, very legible on screen."),
            "Segoe UI Black": self.tr("The Windows sans-serif, very heavy."),
            "Impact": self.tr("Condensed and heavy, poster style."),
        }
        return {
            **{name: f"{text} {system}" for name, text in system_fonts.items()},
            "Noto Sans JP Black": self.tr("Neutral heavy gothic with the widest kanji coverage."),
            "Rounded Mplus 1c ExtraBold": self.tr("Rounded and friendly."),
            "Zen Maru Gothic Black": self.tr("Rounded, softer and wider."),
            "M PLUS 1p Black": self.tr("Geometric gothic; pairs well with Montserrat."),
            "BIZ UDPGothic Bold": self.tr(
                "Universal design: the easiest to read at a glance; thinner strokes."
            ),
            "Dela Gothic One": self.tr("Very heavy display face for maximum impact."),
        }

    # --------------------------------------------------------------- script

    def set_japanese_available(self, available: bool) -> None:
        """Show the Romaji | Japanese switch (only for bilingual lyrics)."""
        self._japanese_available = bool(available) and self._has_japanese_fields
        self.script_switch.setVisible(self._japanese_available)
        if not self._japanese_available:
            self.set_script(SCRIPT_ROMAJI)

    def current_script(self) -> str:
        return self.script_switch.current() or SCRIPT_ROMAJI

    def set_script(self, script: str) -> None:
        """Show a script page without emitting ``script_changed``."""
        if script == SCRIPT_JAPANESE and not self._japanese_available:
            script = SCRIPT_ROMAJI
        self.script_switch.blockSignals(True)
        self.script_switch.set_current(script)
        self.script_switch.blockSignals(False)
        self.pages.setCurrentIndex(1 if script == SCRIPT_JAPANESE else 0)

    def _on_script_clicked(self, script: str) -> None:
        self.pages.setCurrentIndex(1 if script == SCRIPT_JAPANESE else 0)
        self.script_changed.emit(script)

    # ---------------------------------------------------------------- values

    def set_values(
        self,
        resolved: Dict[str, Any],
        overridden: Optional[Set[str]] = None,
        origins: Union[str, Dict[str, str]] = "",
    ) -> None:
        """Show ``resolved`` values; keys in ``overridden`` are own values.

        ``origins`` names where inherited values come from: one label for all
        keys, or a per-key mapping. Unset Japanese keys show the romaji value
        they follow.
        """
        overridden = overridden or set()
        japanese = japanese_row_styles(resolved)
        for key, field in self.rows.items():
            value = resolved.get(key)
            is_japanese = key in JAPANESE_STYLE_KEYS
            follows_romaji = is_japanese and value in (None, "")
            if follows_romaji:
                value = japanese[JAPANESE_STYLE_KEYS[key]]
            field.set_value(value)
            own = key in overridden
            # Japanese values can always go back to "same as romaji".
            field.reset.setVisible((self._inheritable or is_japanese) and own)
            if own:
                origin = ""
            elif follows_romaji:
                origin = self.tr("Same as romaji")
            elif self._inheritable:
                origin = origins.get(key, "") if isinstance(origins, dict) else origins
            else:
                origin = ""
            field.origin.setText(origin)
            field.update_tooltip()
