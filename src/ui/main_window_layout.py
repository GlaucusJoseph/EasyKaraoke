"""Main window chrome (PLAN_UI_REDISENO U2): top bar, inspector, bottom panel.

``MainWindow`` keeps the component wiring; this module only builds the
containers so the layout can change without touching behaviour.
"""

from __future__ import annotations

from PyQt6.QtCore import QEvent, QSize, Qt, pyqtSignal
from PyQt6.QtWidgets import (
    QHBoxLayout,
    QLabel,
    QSizePolicy,
    QTabWidget,
    QToolBar,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from src.ui.icons import icon
from src.utils.theme import get_color


def _icon_button(icon_name: str, tooltip: str) -> QToolButton:
    button = QToolButton()
    button.setProperty("iconButton", True)
    button.setIcon(icon(icon_name))
    button.setIconSize(QSize(18, 18))
    button.setToolTip(tooltip)
    return button


def _action_button(icon_name: str, *, primary: bool = False) -> QToolButton:
    button = QToolButton()
    button.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
    button.setIcon(icon(icon_name, "#ffffff" if primary else None))
    button.setIconSize(QSize(16, 16))
    if primary:
        button.setProperty("primary", True)
    return button


class MainToolbar(QToolBar):
    """Project title + save state on the left, project actions on the right.

    Actions follow the workflow: media files → auto-sync → export.
    """

    files_clicked = pyqtSignal()
    auto_sync_clicked = pyqtSignal()
    export_clicked = pyqtSignal()
    undo_clicked = pyqtSignal()
    redo_clicked = pyqtSignal()

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.setObjectName("mainToolbar")
        self.setMovable(False)
        self.setFloatable(False)
        self.setContentsMargins(8, 2, 8, 2)
        self.toggleViewAction().setVisible(False)

        self.project_title = QLabel()
        self.project_title.setObjectName("projectTitle")
        self.save_status = QLabel()
        self.save_status.setObjectName("saveStatus")
        self.undo_button = _icon_button("undo", "")
        self.redo_button = _icon_button("redo", "")
        self.undo_button.clicked.connect(self.undo_clicked.emit)
        self.redo_button.clicked.connect(self.redo_clicked.emit)

        spacer = QWidget()
        spacer.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
        spacer.setStyleSheet("background: transparent;")

        self.files_button = _action_button("folder")
        self.auto_sync_button = _action_button("sparkles", primary=True)
        self.export_button = _action_button("export")
        self.files_button.clicked.connect(self.files_clicked.emit)
        self.auto_sync_button.clicked.connect(self.auto_sync_clicked.emit)
        self.export_button.clicked.connect(self.export_clicked.emit)
        self._files_summary = ""

        lead = QWidget()
        lead.setFixedWidth(6)
        lead.setStyleSheet("background: transparent;")
        self.addWidget(lead)
        for widget in (self.project_title, self.save_status):
            self.addWidget(widget)
        self.addSeparator()
        self.addWidget(self.undo_button)
        self.addWidget(self.redo_button)
        self.addWidget(spacer)
        for widget in (self.files_button, self.auto_sync_button, self.export_button):
            self.addWidget(widget)
        self.set_files_enabled(False)
        self.set_actions_enabled(False)
        self.retranslate()

    def changeEvent(self, event) -> None:  # noqa: N802 - Qt API
        if event.type() == QEvent.Type.LanguageChange:
            self.retranslate()
        super().changeEvent(event)

    def retranslate(self) -> None:
        self.undo_button.setToolTip(self.tr("Undo (Ctrl+Z)"))
        self.redo_button.setToolTip(self.tr("Redo (Ctrl+Y)"))
        self.auto_sync_button.setText(self.tr("Auto-sync"))
        self.auto_sync_button.setToolTip(
            self.tr("Align your lyrics to the audio automatically (no anchors needed).")
        )
        self.files_button.setText(self.tr("Media files"))
        self._render_files_tooltip()
        self.export_button.setText(self.tr("Export video"))
        self.export_button.setToolTip(self.tr("Render the final karaoke video."))
        self._render_project_title()

    def _render_project_title(self) -> None:
        self.project_title.setText(getattr(self, "_project_name", None) or self.tr("No project"))

    def set_project(self, name: str | None, status: str = "", *, unsaved: bool = False) -> None:
        self._project_name = name
        self._render_project_title()
        self.save_status.setText(status)
        color = get_color("alert_warning") if unsaved else get_color("text_tertiary")
        self.save_status.setStyleSheet(f"color: {color};")

    def set_files_summary(self, summary: str) -> None:
        """Loaded files (rich text from the media controller) for the tooltip."""
        self._files_summary = summary or ""
        self._render_files_tooltip()

    def _render_files_tooltip(self) -> None:
        hint = self.tr("Main audio/video, vocals and music of the project.")
        if self._files_summary:
            hint = f"{hint}<br><br>{self._files_summary}"
        self.files_button.setToolTip(hint)

    def set_files_enabled(self, enabled: bool) -> None:
        self.files_button.setEnabled(enabled)

    def set_actions_enabled(self, enabled: bool) -> None:
        for button in (self.auto_sync_button, self.export_button):
            button.setEnabled(enabled)

    def set_undo_state(self, can_undo: bool, can_redo: bool) -> None:
        self.undo_button.setEnabled(can_undo)
        self.redo_button.setEnabled(can_redo)


class CollapsiblePanel(QWidget):
    """Titled panel that can be shown/hidden in place (replaces a dock)."""

    visibilityChanged = pyqtSignal(bool)

    def __init__(self, title: str, content: QWidget, parent=None) -> None:
        super().__init__(parent)
        self.setProperty("panel", True)
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(10, 6, 6, 8)
        layout.setSpacing(4)
        header = QHBoxLayout()
        self.title_label = QLabel(title)
        self.title_label.setProperty("subheading", True)
        self.close_button = _icon_button("close", "")
        self.close_button.setIconSize(QSize(14, 14))
        self.close_button.clicked.connect(self.hide)
        header.addWidget(self.title_label)
        header.addStretch()
        header.addWidget(self.close_button)
        layout.addLayout(header)
        layout.addWidget(content, 1)
        self.content = content

    def setWindowTitle(self, title: str) -> None:  # noqa: N802 - Qt API
        super().setWindowTitle(title)
        self.title_label.setText(title)

    def showEvent(self, event) -> None:  # noqa: N802 - Qt API
        super().showEvent(event)
        self.visibilityChanged.emit(True)

    def hideEvent(self, event) -> None:  # noqa: N802 - Qt API
        super().hideEvent(event)
        self.visibilityChanged.emit(False)


def panel(widget: QWidget, margins: int = 8) -> QWidget:
    """Wrap ``widget`` in a rounded surface card."""
    container = QWidget()
    container.setProperty("panel", True)
    container.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
    layout = QVBoxLayout(container)
    layout.setContentsMargins(margins, margins, margins, margins)
    layout.addWidget(widget)
    return container


class InspectorTabs(QTabWidget):
    """Right-hand inspector: what is sung (lyrics) and how it looks (style)."""

    def __init__(self, lyrics: QWidget, style: QWidget, parent=None):
        super().__init__(parent)
        self.setDocumentMode(True)
        self.setIconSize(QSize(16, 16))
        self.addTab(lyrics, icon("text", get_color("text_secondary")), "")
        self.addTab(style, icon("palette", get_color("text_secondary")), "")
        self.retranslate()

    def changeEvent(self, event) -> None:  # noqa: N802 - Qt API
        if event.type() == QEvent.Type.LanguageChange:
            self.retranslate()
        super().changeEvent(event)

    def retranslate(self) -> None:
        for index, label in enumerate((self.tr("Lyrics"), self.tr("Style"))):
            self.setTabText(index, label)
