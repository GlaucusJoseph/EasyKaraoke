"""Groups section: create / rename / delete groups and set their colors."""

from __future__ import annotations

from typing import Any, Dict, Optional

from PyQt6.QtCore import QEvent, Qt, pyqtSignal
from PyQt6.QtGui import QColor, QIcon, QPixmap
from PyQt6.QtWidgets import (
    QGroupBox,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QMessageBox,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from src.models import LyricsModel
from src.ui.components.style_panel.style_form import COLOR_FIELDS, StyleForm
from src.utils.style_utils import DEFAULT_GLOBAL_STYLES, deep_merge


def _swatch_icon(color: str) -> QIcon:
    pixmap = QPixmap(12, 12)
    pixmap.fill(QColor(color))
    return QIcon(pixmap)


class GroupsSection(QWidget):
    """Edits group configuration in the model. Colors inherit from Global."""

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

        self.group_list = QListWidget()
        self.group_list.setMaximumHeight(150)
        self.group_list.currentItemChanged.connect(lambda *_: self._load_selected())
        layout.addWidget(self.group_list)

        buttons = QHBoxLayout()
        self.new_button = QPushButton()
        self.new_button.clicked.connect(self._on_new)
        self.rename_button = QPushButton()
        self.rename_button.clicked.connect(self._on_rename)
        self.delete_button = QPushButton()
        self.delete_button.setProperty("danger", True)
        self.delete_button.clicked.connect(self._on_delete)
        for button in (self.new_button, self.rename_button, self.delete_button):
            buttons.addWidget(button)
        buttons.addStretch()
        layout.addLayout(buttons)

        self.colors_box = QGroupBox()
        box_layout = QVBoxLayout(self.colors_box)
        self.count_label = QLabel()
        self.count_label.setProperty("muted", True)
        box_layout.addWidget(self.count_label)
        self.form = StyleForm(COLOR_FIELDS, inheritable=True)
        self.form.field_changed.connect(self._on_field_changed)
        self.form.field_reset.connect(self._on_field_reset)
        box_layout.addWidget(self.form)
        layout.addWidget(self.colors_box)
        layout.addStretch()

        self._retranslate_ui()

    def changeEvent(self, event: QEvent) -> None:
        if event.type() == QEvent.Type.LanguageChange:
            self._retranslate_ui()
        super().changeEvent(event)

    def _retranslate_ui(self) -> None:
        self.hint_label.setText(
            self.tr(
                "Give a set of phrases its own colors (e.g. each singer). "
                "Assign phrases to groups in Lyrics → Blocks."
            )
        )
        self.new_button.setText(self.tr("New"))
        self.rename_button.setText(self.tr("Rename"))
        self.delete_button.setText(self.tr("Delete"))
        self.colors_box.setTitle(self.tr("Group colors"))
        self.form.retranslate()
        self._load_selected()

    # ---------------------------------------------------------------- data

    def current_group(self) -> Optional[str]:
        item = self.group_list.currentItem()
        return item.data(Qt.ItemDataRole.UserRole) if item else None

    def load(self, model: Optional[LyricsModel], select: Optional[str] = None) -> None:
        self._model = model
        self.setEnabled(model is not None)
        self.form.set_japanese_available(bool(model and model.has_alt_text()))
        select = select or self.current_group()
        self.group_list.blockSignals(True)
        self.group_list.clear()
        for name in model.get_groups() if model else []:
            count = len(model.get_blocks_by_group(name))
            item = QListWidgetItem(_swatch_icon(model.get_group_color(name)), name)
            item.setData(Qt.ItemDataRole.UserRole, name)
            item.setToolTip(self.tr("%1 phrases").replace("%1", str(count)))
            self.group_list.addItem(item)
            if name == select:
                self.group_list.setCurrentItem(item)
        if self.group_list.currentItem() is None and self.group_list.count():
            self.group_list.setCurrentRow(0)
        self.group_list.blockSignals(False)
        self._load_selected()

    def resolved_styles(self) -> Dict[str, Any]:
        """Global styles with the selected group's overrides (for the swatch)."""
        if not self._model:
            return dict(DEFAULT_GLOBAL_STYLES)
        group = self.current_group()
        return deep_merge(
            DEFAULT_GLOBAL_STYLES,
            self._model.global_styles,
            self._model.get_group_styles(group) if group else {},
        )

    def _load_selected(self) -> None:
        group = self.current_group()
        has_group = bool(self._model and group)
        self.rename_button.setEnabled(has_group)
        self.delete_button.setEnabled(has_group)
        self.colors_box.setVisible(has_group)
        if not has_group:
            return
        count = len(self._model.get_blocks_by_group(group))
        self.count_label.setText(
            self.tr("%1: %2 phrases").replace("%1", group).replace("%2", str(count))
        )
        self.form.set_values(
            self.resolved_styles(),
            set(self._model.get_group_styles(group)),
            self.tr("Global"),
        )

    # ------------------------------------------------------------- actions

    def _ask_name(self, title: str, text: str = "") -> Optional[str]:
        name, ok = QInputDialog.getText(self, title, self.tr("Group name:"), text=text)
        name = name.strip()
        if not ok or not name:
            return None
        if self._model and name in self._model.get_groups() and name != text:
            QMessageBox.warning(
                self, title, self.tr("A group with that name already exists.")
            )
            return None
        return name

    def _on_new(self) -> None:
        if not self._model:
            return
        name = self._ask_name(self.tr("New group"))
        if name:
            self._model.ensure_group(name)
            self.load(self._model, select=name)
            self.changed.emit()

    def _on_rename(self) -> None:
        group = self.current_group()
        if not self._model or not group:
            return
        name = self._ask_name(self.tr("Rename group"), group)
        if name and name != group and self._model.rename_group(group, name):
            self.load(self._model, select=name)
            self.changed.emit()

    def _on_delete(self) -> None:
        group = self.current_group()
        if not self._model or not group:
            return
        count = len(self._model.get_blocks_by_group(group))
        reply = QMessageBox.question(
            self,
            self.tr("Delete group"),
            self.tr("Delete “%1”? Its %2 phrases will use the global style.")
            .replace("%1", group)
            .replace("%2", str(count)),
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if reply == QMessageBox.StandardButton.Yes:
            self._model.delete_group(group)
            self.load(self._model)
            self.changed.emit()

    def _on_field_changed(self, key: str, value: Any) -> None:
        group = self.current_group()
        if not self._model or not group:
            return
        styles = dict(self._model.get_group_styles(group))
        styles[key] = value
        self._model.set_group_styles(group, styles)
        self._load_selected()
        self.changed.emit()

    def _on_field_reset(self, key: str) -> None:
        group = self.current_group()
        if not self._model or not group:
            return
        styles = dict(self._model.get_group_styles(group))
        styles.pop(key, None)
        self._model.set_group_styles(group, styles)
        self._load_selected()
        self.changed.emit()
