"""Segmented control: a row of mutually exclusive buttons keyed by stable ids."""

from __future__ import annotations

from typing import Dict, Optional, Sequence, Tuple

from PyQt6.QtCore import pyqtSignal
from PyQt6.QtWidgets import QHBoxLayout, QPushButton, QWidget


class SegmentedControl(QWidget):
    """Buttons styled by ``QPushButton[segment="true"]`` in main.qss.

    Segments are identified by stable keys; labels are only for display, so
    retranslating never changes the selection.
    """

    current_changed = pyqtSignal(str)

    def __init__(self, segments: Sequence[Tuple[str, str]], parent=None):
        super().__init__(parent)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(5)
        self._buttons: Dict[str, QPushButton] = {}
        self._current: Optional[str] = None
        for key, label in segments:
            button = QPushButton(label)
            button.setCheckable(True)
            button.setProperty("segment", True)
            button.clicked.connect(lambda _=False, k=key: self._on_clicked(k))
            layout.addWidget(button)
            self._buttons[key] = button
        layout.addStretch()
        if segments:
            self.set_current(segments[0][0])

    def button(self, key: str) -> QPushButton:
        return self._buttons[key]

    def current(self) -> Optional[str]:
        return self._current

    def set_label(self, key: str, label: str) -> None:
        self._buttons[key].setText(label)

    def set_current(self, key: str) -> None:
        """Select ``key`` without emitting ``current_changed``."""
        self._current = key
        for k, button in self._buttons.items():
            button.setChecked(k == key)
            button.setProperty("selected", k == key)
            button.style().unpolish(button)
            button.style().polish(button)

    def _on_clicked(self, key: str) -> None:
        if key == self._current:
            self.set_current(key)  # keep the button checked
            return
        self.set_current(key)
        self.current_changed.emit(key)
