"""Style panel: Global / Groups / Phrase sections with a live karaoke swatch.

Appearance always inherits Global → Group → Phrase overrides. The Global
section also holds what is shown (lyrics version, uppercase), the line
positions with their automatic assignment, and on-screen timing.
"""

from __future__ import annotations

from typing import Any, Dict, Optional

from PyQt6.QtCore import QEvent, QTimer, pyqtSignal
from PyQt6.QtWidgets import QFrame, QScrollArea, QStackedWidget, QVBoxLayout, QWidget

from src.models import LyricBlock, LyricsModel
from src.ui.components.segmented import SegmentedControl
from src.ui.components.style_panel.karaoke_swatch import KaraokeSwatch
from src.ui.components.style_panel.section_block import BlockSection
from src.ui.components.style_panel.section_groups import GroupsSection
from src.ui.components.style_panel.section_project import ProjectSection
from src.ui.components.style_panel.style_form import SCRIPT_JAPANESE

SECTION_PROJECT = "project"
SECTION_GROUPS = "groups"
SECTION_BLOCK = "block"
SECTIONS = (SECTION_PROJECT, SECTION_GROUPS, SECTION_BLOCK)

# Edits are applied to the model at once; persisting + regenerating the ASS
# waits until the user pauses (spin boxes emit on every step).
SAVE_DEBOUNCE_MS = 250


class StylePanel(QWidget):
    """Inspector tab for karaoke appearance."""

    # Styles changed (-1: not tied to one block). Debounced.
    style_changed = pyqtSignal(int)
    # Project subtitle settings edited in Global. Debounced.
    subtitle_settings_changed = pyqtSignal(dict)
    # Global → Positions → "Auto-assign positions" (already confirmed).
    auto_assign_requested = pyqtSignal()
    # Global → Song → language (auto / ja / multi).
    song_language_changed = pyqtSignal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._model: Optional[LyricsModel] = None
        self._block: Optional[LyricBlock] = None

        self._save_timer = QTimer(self)
        self._save_timer.setSingleShot(True)
        self._save_timer.setInterval(SAVE_DEBOUNCE_MS)
        self._save_timer.timeout.connect(lambda: self.style_changed.emit(-1))
        self._pending_settings: Optional[Dict[str, Any]] = None
        self._settings_timer = QTimer(self)
        self._settings_timer.setSingleShot(True)
        self._settings_timer.setInterval(SAVE_DEBOUNCE_MS)
        self._settings_timer.timeout.connect(self._emit_subtitle_settings)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(5, 5, 5, 5)

        self.section_switch = SegmentedControl(
            [(key, "") for key in SECTIONS]
        )
        self.section_switch.current_changed.connect(self._on_section_changed)
        layout.addWidget(self.section_switch)

        self.swatch = KaraokeSwatch()
        layout.addWidget(self.swatch)

        self.project_section = ProjectSection()
        self.groups_section = GroupsSection()
        self.block_section = BlockSection()
        self.pages = QStackedWidget()
        for section in (self.project_section, self.groups_section, self.block_section):
            section.changed.connect(self._on_section_edited)
            section.form.script_changed.connect(self._on_script_changed)
            scroll = QScrollArea()
            scroll.setWidgetResizable(True)
            scroll.setFrameShape(QFrame.Shape.NoFrame)
            scroll.setWidget(section)
            self.pages.addWidget(scroll)
        layout.addWidget(self.pages)
        self.project_section.subtitle_settings_changed.connect(self._on_settings_edited)
        self.project_section.auto_assign_requested.connect(self.auto_assign_requested)
        self.project_section.song_language_changed.connect(self.song_language_changed)

        self._retranslate_ui()
        self.set_project_state(False)

    def changeEvent(self, event: QEvent) -> None:
        if event.type() == QEvent.Type.LanguageChange:
            self._retranslate_ui()
        super().changeEvent(event)

    def _retranslate_ui(self) -> None:
        for key, label in zip(
            SECTIONS, (self.tr("Global"), self.tr("Groups"), self.tr("Phrase"))
        ):
            self.section_switch.set_label(key, label)

    # ------------------------------------------------------------ public API

    def current_section(self) -> str:
        return self.section_switch.current() or SECTION_PROJECT

    def set_project_state(self, has_project: bool) -> None:
        self.section_switch.setEnabled(has_project)
        if not has_project:
            self._model = None
            self._block = None
            self.section_switch.set_current(SECTION_PROJECT)
            self.pages.setCurrentIndex(0)
            self.refresh()

    def set_subtitle_settings(self, settings: Optional[Dict[str, Any]]) -> None:
        """Show the project's subtitle settings in Global (no signal)."""
        self._settings_timer.stop()
        self._pending_settings = None
        self.project_section.set_subtitle_settings(settings)

    def set_song_language(self, value: object) -> None:
        """Show the project's song language in Global (no signal)."""
        self.project_section.set_song_language(value)

    def set_blocks_model(self, model: Optional[LyricsModel]) -> None:
        self._model = model
        if self._block is not None and (model is None or model.get_block(self._block.id) is not self._block):
            self._block = None
        self.refresh()

    def set_selected_block(self, block: Optional[LyricBlock]) -> None:
        self._block = block
        self.block_section.load(self._model, block)
        self._update_swatch()

    def refresh(self) -> None:
        """Reload every section from the model (no signals emitted)."""
        self.project_section.load(self._model)
        self.groups_section.load(self._model)
        self.block_section.load(self._model, self._block)
        self._update_swatch()

    # -------------------------------------------------------------- internals

    def _on_section_changed(self, key: str) -> None:
        self.pages.setCurrentIndex(SECTIONS.index(key))
        if key == SECTION_GROUPS:
            self.groups_section.load(self._model)
        self._update_swatch()

    def _on_settings_edited(self, settings: Dict[str, Any]) -> None:
        self._pending_settings = settings
        self._settings_timer.start()

    def _emit_subtitle_settings(self) -> None:
        settings, self._pending_settings = self._pending_settings, None
        if settings is not None:
            self.subtitle_settings_changed.emit(settings)

    def _on_section_edited(self) -> None:
        self._update_swatch()
        self._save_timer.start()

    def _on_script_changed(self, script: str) -> None:
        """Romaji / Japanese is one choice for the whole panel."""
        for section in (self.project_section, self.groups_section, self.block_section):
            section.form.set_script(script)
        self._update_swatch()

    def _update_swatch(self) -> None:
        section = self.current_section()
        if section == SECTION_GROUPS:
            styles = self.groups_section.resolved_styles()
            form = self.groups_section.form
        elif section == SECTION_BLOCK and self._block is not None:
            styles = self.block_section.resolved_styles()
            form = self.block_section.form
        else:
            styles = self.project_section.resolved_styles()
            form = self.project_section.form
        self.swatch.set_styles(styles, japanese=form.current_script() == SCRIPT_JAPANESE)
