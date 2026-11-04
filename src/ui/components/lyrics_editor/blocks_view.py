"""Blocks mode of the lyrics tab: select phrases and assign group / position.

Automatic position assignment lives in Style → Global → Positions.
"""

from __future__ import annotations

from typing import List, Optional

from PyQt6.QtCore import QEvent, Qt, pyqtSignal
from PyQt6.QtGui import QColor, QKeySequence, QShortcut
from PyQt6.QtWidgets import (
    QAbstractItemView,
    QComboBox,
    QHBoxLayout,
    QHeaderView,
    QInputDialog,
    QLabel,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from src.models import LyricBlock, LyricsModel
from src.utils.layout import SLOT_LOWER, SLOT_UPPER

# Group combo userData for the non-group entries
NO_GROUP_KEY = ""
NEW_GROUP_KEY = "__new_group__"

COL_INDEX, COL_TEXT, COL_START, COL_GROUP, COL_SLOT = range(5)


def _format_time(seconds: float) -> str:
    minutes, secs = divmod(max(0.0, seconds), 60)
    return f"{int(minutes)}:{secs:05.2f}"


class BlocksView(QWidget):
    """Table of phrases with multi-selection and bulk group / slot actions."""

    # Group / slot assignments changed (persist + regenerate ASS)
    blocks_changed = pyqtSignal()
    # A single phrase was selected (sync the timeline)
    block_activated = pyqtSignal(int)
    # Place this unsynced phrase at the playhead
    place_requested = pyqtSignal(int)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._model: Optional[LyricsModel] = None
        self._syncing_selection = False
        self._setup_ui()

    # ------------------------------------------------------------------ UI

    def _setup_ui(self) -> None:
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)

        self.table = QTableWidget(0, 5)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.verticalHeader().setVisible(False)
        self.table.setWordWrap(False)
        header = self.table.horizontalHeader()
        header.setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(COL_TEXT, QHeaderView.ResizeMode.Stretch)
        self.table.itemSelectionChanged.connect(self._on_selection_changed)
        layout.addWidget(self.table)

        self.selection_label = QLabel()
        self.selection_label.setProperty("muted", True)
        layout.addWidget(self.selection_label)

        group_row = QHBoxLayout()
        self.group_label = QLabel()
        group_row.addWidget(self.group_label)
        self.group_combo = QComboBox()
        self.group_combo.setMinimumWidth(140)
        self.group_combo.activated.connect(self._on_group_combo_activated)
        group_row.addWidget(self.group_combo, 1)
        self.assign_group_button = QPushButton()
        self.assign_group_button.clicked.connect(self._on_assign_group_clicked)
        group_row.addWidget(self.assign_group_button)
        layout.addLayout(group_row)

        slot_row = QHBoxLayout()
        self.slot_label = QLabel()
        slot_row.addWidget(self.slot_label)
        self.upper_button = QPushButton()
        self.upper_button.clicked.connect(lambda: self._assign_slot(SLOT_UPPER))
        self.lower_button = QPushButton()
        self.lower_button.clicked.connect(lambda: self._assign_slot(SLOT_LOWER))
        self.default_slot_button = QPushButton()
        self.default_slot_button.clicked.connect(lambda: self._assign_slot(None))
        for button in (self.upper_button, self.lower_button, self.default_slot_button):
            slot_row.addWidget(button)
        slot_row.addStretch()
        layout.addLayout(slot_row)

        self.place_button = QPushButton()
        self.place_button.clicked.connect(self._on_place_clicked)
        layout.addWidget(self.place_button)

        # Keyboard shortcuts while the table has focus
        for key, slot in (("1", SLOT_UPPER), ("2", SLOT_LOWER), ("0", None)):
            QShortcut(
                QKeySequence(key),
                self.table,
                activated=lambda s=slot: self._assign_slot(s),
                context=Qt.ShortcutContext.WidgetShortcut,
            )

        self._retranslate_ui()
        self._update_actions()

    def changeEvent(self, event: QEvent) -> None:
        if event.type() == QEvent.Type.LanguageChange:
            self._retranslate_ui()
        super().changeEvent(event)

    def _retranslate_ui(self) -> None:
        self.table.setHorizontalHeaderLabels(
            ["#", self.tr("Phrase"), self.tr("Start"), self.tr("Group"), self.tr("Position")]
        )
        self.group_label.setText(self.tr("Group:"))
        self.assign_group_button.setText(self.tr("Assign"))
        self.assign_group_button.setToolTip(
            self.tr("Assign the chosen group to the selected phrases")
        )
        self.slot_label.setText(self.tr("Position:"))
        self.upper_button.setText(self.tr("Upper (1)"))
        self.lower_button.setText(self.tr("Lower (2)"))
        self.default_slot_button.setText(self.tr("Default (0)"))
        self.default_slot_button.setToolTip(
            self.tr("Use the default position (lower slot)")
        )
        self.place_button.setText(self.tr("Place Here (M)"))
        self.place_button.setToolTip(
            self.tr("Place the selected unsynced phrase at the playhead (M).")
        )
        self._update_selection_label()
        self.refresh()

    # --------------------------------------------------------------- model

    def set_model(self, model: Optional[LyricsModel]) -> None:
        self._model = model
        self.refresh()

    def refresh(self) -> None:
        """Rebuild rows from the model, keeping the current selection."""
        selected = set(self.selected_block_ids())
        self._syncing_selection = True
        try:
            blocks = self._model.get_blocks() if self._model else []
            self.table.setRowCount(len(blocks))
            for row, block in enumerate(blocks):
                self._fill_row(row, block)
            self.table.clearSelection()
            for row, block in enumerate(blocks):
                if block.id in selected:
                    self.table.selectRow(row)
        finally:
            self._syncing_selection = False
        self._refresh_group_combo()
        self._update_actions()
        self._update_selection_label()

    def _fill_row(self, row: int, block: LyricBlock) -> None:
        first_line = block.text.split("\n", 1)[0]
        if "\n" in block.text:
            first_line += " …"
        start = _format_time(block.start_time) if block.is_positioned() else "—"
        values = {
            COL_INDEX: str(row + 1),
            COL_TEXT: first_line,
            COL_START: start,
            COL_GROUP: block.group or "—",
            COL_SLOT: self._slot_label(block.slot),
        }
        for col, text in values.items():
            item = QTableWidgetItem(text)
            if col == COL_INDEX:
                item.setData(Qt.ItemDataRole.UserRole, block.id)
            if col == COL_TEXT:
                item.setToolTip(block.text)
            if col == COL_GROUP and block.group and self._model:
                item.setData(
                    Qt.ItemDataRole.DecorationRole,
                    QColor(self._model.get_group_color(block.group)),
                )
            self.table.setItem(row, col, item)

    def _slot_label(self, slot: Optional[str]) -> str:
        if slot == SLOT_UPPER:
            return self.tr("Upper")
        if slot == SLOT_LOWER:
            return self.tr("Lower")
        return self.tr("Default")

    def _refresh_group_combo(self) -> None:
        current = self.group_combo.currentData()
        self.group_combo.blockSignals(True)
        self.group_combo.clear()
        self.group_combo.addItem(self.tr("(No group)"), NO_GROUP_KEY)
        for name in self._model.get_groups() if self._model else []:
            self.group_combo.addItem(name, name)
            self.group_combo.setItemData(
                self.group_combo.count() - 1,
                QColor(self._model.get_group_color(name)),
                Qt.ItemDataRole.DecorationRole,
            )
        self.group_combo.addItem(self.tr("New group…"), NEW_GROUP_KEY)
        index = self.group_combo.findData(current)
        self.group_combo.setCurrentIndex(index if index >= 0 else 0)
        self.group_combo.blockSignals(False)

    # ----------------------------------------------------------- selection

    def selected_block_ids(self) -> List[int]:
        rows = sorted({index.row() for index in self.table.selectedIndexes()})
        ids = []
        for row in rows:
            item = self.table.item(row, COL_INDEX)
            if item is not None:
                ids.append(int(item.data(Qt.ItemDataRole.UserRole)))
        return ids

    def select_block(self, block: Optional[LyricBlock]) -> None:
        """Follow the timeline selection without emitting ``block_activated``."""
        if block is None or block.id in self.selected_block_ids():
            return
        self._syncing_selection = True
        try:
            self.table.clearSelection()
            for row in range(self.table.rowCount()):
                item = self.table.item(row, COL_INDEX)
                if item and item.data(Qt.ItemDataRole.UserRole) == block.id:
                    self.table.selectRow(row)
                    self.table.scrollToItem(item)
                    break
        finally:
            self._syncing_selection = False
        self._update_actions()
        self._update_selection_label()

    def _on_selection_changed(self) -> None:
        self._update_actions()
        self._update_selection_label()
        if self._syncing_selection:
            return
        ids = self.selected_block_ids()
        if len(ids) == 1:
            self.block_activated.emit(ids[0])

    def _update_selection_label(self) -> None:
        count = len(self.selected_block_ids())
        if count:
            text = self.tr("%1 selected · Shift/Ctrl+click to select several").replace(
                "%1", str(count)
            )
        else:
            text = self.tr("Select phrases (Shift/Ctrl+click for several)")
        self.selection_label.setText(text)

    def _update_actions(self) -> None:
        has_selection = bool(self.selected_block_ids())
        for button in (
            self.assign_group_button,
            self.upper_button,
            self.lower_button,
            self.default_slot_button,
        ):
            button.setEnabled(has_selection)
        self.place_button.setVisible(self._unsynced_selection() is not None)

    def _unsynced_selection(self) -> Optional[LyricBlock]:
        """The single selected phrase, when it has no timing yet."""
        blocks = self._selected_blocks()
        if len(blocks) == 1 and not blocks[0].is_positioned():
            return blocks[0]
        return None

    # ------------------------------------------------------------- actions

    def _selected_blocks(self) -> List[LyricBlock]:
        if not self._model:
            return []
        blocks = (self._model.get_block(i) for i in self.selected_block_ids())
        return [b for b in blocks if b is not None]

    def _on_group_combo_activated(self, _index: int) -> None:
        if self.group_combo.currentData() != NEW_GROUP_KEY:
            return
        name, ok = QInputDialog.getText(
            self, self.tr("New group"), self.tr("Group name:")
        )
        name = name.strip()
        if not ok or not name or not self._model:
            self.group_combo.setCurrentIndex(0)
            return
        self._model.ensure_group(name)
        self._refresh_group_combo()
        self.group_combo.setCurrentIndex(self.group_combo.findData(name))

    def _on_assign_group_clicked(self) -> None:
        group = self.group_combo.currentData()
        if group == NEW_GROUP_KEY:
            return
        blocks = self._selected_blocks()
        if not blocks:
            return
        for block in blocks:
            block.group = group or None
        self._after_change()

    def _assign_slot(self, slot: Optional[str]) -> None:
        blocks = self._selected_blocks()
        if not blocks:
            return
        for block in blocks:
            block.slot = slot
            # Slots replace legacy per-block positions
            block.styles.pop("position", None)
        self._after_change()

    def _on_place_clicked(self) -> None:
        block = self._unsynced_selection()
        if block is not None:
            self.place_requested.emit(block.id)

    def _after_change(self) -> None:
        self.refresh()
        self.blocks_changed.emit()
