"""Step-by-step wizard for creating a project: name, media files, lyrics."""

from pathlib import Path
from typing import Optional

from PyQt6.QtCore import QStandardPaths
from PyQt6.QtWidgets import (
    QFileDialog,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPlainTextEdit,
    QPushButton,
    QVBoxLayout,
    QWidget,
    QWizard,
    QWizardPage,
)

from src.core.project_manager import ProjectManager
from src.core.stems import StemSet
from src.ui.components.song_language import SongLanguageCombo
from src.ui.components.control_panel.manage_files_dialog import (
    audio_file_filters,
    media_file_filters,
)
from src.utils.config import get_recent_projects
from src.utils.theme import get_color

_INVALID_NAME_CHARS = set('<>:"/\\|?*')


def default_projects_location() -> Path:
    """Parent folder of the latest recent project, else Documents/EasyKaraoke."""
    for path in get_recent_projects():
        parent = Path(path).parent
        if parent.is_dir():
            return parent
    documents = QStandardPaths.writableLocation(
        QStandardPaths.StandardLocation.DocumentsLocation
    )
    return Path(documents or Path.home()) / "EasyKaraoke"


def _hint(text: str) -> QLabel:
    label = QLabel(text)
    label.setWordWrap(True)
    label.setStyleSheet(f"color: {get_color('text_tertiary')}; font-size: 11px;")
    return label


class _NamePage(QWizardPage):
    """Step 1: project name and the folder it is created in."""

    def __init__(self, location: Path):
        super().__init__()
        self.setTitle(self.tr("Project name"))
        self.setSubTitle(self.tr("Give your karaoke project a name."))

        self.name_edit = QLineEdit()
        self.name_edit.setPlaceholderText(self.tr("e.g. My favorite song"))
        self.name_edit.textChanged.connect(self._refresh)

        self.location_edit = QLineEdit(str(location))
        self.location_edit.textChanged.connect(self._refresh)
        browse = QPushButton(self.tr("Browse..."))
        browse.clicked.connect(self._browse_location)
        location_row = QHBoxLayout()
        location_row.addWidget(self.location_edit, 1)
        location_row.addWidget(browse)

        self.target_label = QLabel()
        self.target_label.setWordWrap(True)

        self.song_language_combo = SongLanguageCombo()

        form = QFormLayout(self)
        form.addRow(self.tr("Name:"), self.name_edit)
        form.addRow(self.tr("Location:"), location_row)
        form.addRow("", self.target_label)
        form.addRow(self.tr("Song language:"), self.song_language_combo)
        form.addRow(
            "",
            _hint(
                self.tr(
                    "Chooses the Auto-Sync models. Automatic reads the lyrics and works "
                    "for any language. You can change it later in Style → Global."
                )
            ),
        )
        self._refresh()

    def project_name(self) -> str:
        return self.name_edit.text().strip()

    def project_dir(self) -> Path:
        return Path(self.location_edit.text().strip()) / self.project_name()

    def _name_error(self) -> Optional[str]:
        name = self.project_name()
        if not name:
            return ""
        if any(ch in _INVALID_NAME_CHARS for ch in name) or name.endswith("."):
            return self.tr('The name cannot contain \\ / : * ? " < > | or end with a dot.')
        if not self.location_edit.text().strip():
            return self.tr("Choose a location for the project.")
        if (self.project_dir() / ProjectManager.PROJECT_FILE).exists():
            return self.tr("A project already exists in that folder.")
        return None

    def _refresh(self):
        error = self._name_error()
        if error:
            self.target_label.setText(error)
            self.target_label.setStyleSheet(f"color: {get_color('alert_error')};")
        elif error is None:
            self.target_label.setText(
                self.tr("It will be created in: %1").replace("%1", str(self.project_dir()))
            )
            self.target_label.setStyleSheet(f"color: {get_color('text_secondary')};")
        else:
            self.target_label.setText("")
        self.completeChanged.emit()

    def _browse_location(self):
        folder = QFileDialog.getExistingDirectory(
            self, self.tr("Select Location"), self.location_edit.text()
        )
        if folder:
            self.location_edit.setText(folder)

    def isComplete(self) -> bool:
        return self._name_error() is None


class _FileRow(QWidget):
    """File name label with Browse / Remove buttons."""

    def __init__(self, page: QWizardPage, dialog_title: str, filters: str):
        super().__init__()
        self._page = page
        self._dialog_title = dialog_title
        self._filters = filters
        self.path: Optional[str] = None

        self.label = QLabel()
        self.label.setWordWrap(True)
        browse = QPushButton(self.tr("Browse..."))
        browse.clicked.connect(self._browse)
        self.clear_button = QPushButton(self.tr("Remove"))
        self.clear_button.clicked.connect(lambda: self._set(None))

        row = QHBoxLayout(self)
        row.setContentsMargins(0, 0, 0, 0)
        row.addWidget(self.label, 1)
        row.addWidget(browse)
        row.addWidget(self.clear_button)
        self._render()

    def _browse(self):
        path, _ = QFileDialog.getOpenFileName(self, self._dialog_title, "", self._filters)
        if path:
            self._set(path)

    def _set(self, path: Optional[str]):
        self.path = path
        self._render()
        self._page.completeChanged.emit()

    def _render(self):
        path = self.path
        if path:
            self.label.setText(Path(path).name)
            self.label.setToolTip(path)
            self.label.setStyleSheet(f"color: {get_color('text_primary')};")
        else:
            self.label.setText(self.tr("Not loaded"))
            self.label.setToolTip("")
            self.label.setStyleSheet(f"color: {get_color('text_tertiary')};")
        self.clear_button.setEnabled(bool(path))


class _FilesPage(QWizardPage):
    """Step 2: main mix (required) plus optional vocals / music stems."""

    def __init__(self):
        super().__init__()
        self.setTitle(self.tr("Media files"))
        self.setSubTitle(
            self.tr("Add the song's video or audio. The vocals and music tracks are optional.")
        )

        self.main_row = _FileRow(self, self.tr("Select main file"), media_file_filters())
        self.vocals_row = _FileRow(self, self.tr("Select vocals-only file"), audio_file_filters())
        self.music_row = _FileRow(self, self.tr("Select music-only file"), audio_file_filters())

        layout = QVBoxLayout(self)
        layout.setSpacing(6)
        for title, row, hint in (
            (
                self.tr("Video / main file (required)"),
                self.main_row,
                self.tr("Used for the preview and the exported video. It is the project's time reference."),
            ),
            (
                self.tr("Vocals only (optional)"),
                self.vocals_row,
                self.tr("Improves Auto-sync timing when available."),
            ),
            (
                self.tr("Music only (optional)"),
                self.music_row,
                self.tr("Instrumental track for karaoke without voice."),
            ),
        ):
            layout.addWidget(QLabel("<b>" + title + "</b>"))
            layout.addWidget(row)
            layout.addWidget(_hint(hint))
            layout.addSpacing(8)
        layout.addStretch()

    def stem_set(self) -> StemSet:
        return StemSet(
            mix=self.main_row.path,
            vocals=self.vocals_row.path,
            music=self.music_row.path,
        )

    def isComplete(self) -> bool:
        return bool(self.main_row.path)


class _LyricsPage(QWizardPage):
    """Step 3: paste the lyrics (can be left empty and added later)."""

    def __init__(self):
        super().__init__()
        self.setTitle(self.tr("Lyrics"))
        self.setSubTitle(
            self.tr("Paste the song lyrics. You can also add or edit them later.")
        )
        self.text_edit = QPlainTextEdit()
        self.text_edit.setPlaceholderText(
            self.tr("Separate phrases with a blank line.")
        )
        layout = QVBoxLayout(self)
        layout.addWidget(self.text_edit)


class NewProjectWizard(QWizard):
    """Collects everything needed to create a project; it creates nothing itself."""

    def __init__(self, parent=None, location: Optional[Path] = None):
        super().__init__(parent)
        self.setWindowTitle(self.tr("New Project"))
        self.setWizardStyle(QWizard.WizardStyle.ClassicStyle)
        self.setOption(QWizard.WizardOption.NoBackButtonOnStartPage, True)
        self.setMinimumSize(560, 440)
        self.setButtonText(QWizard.WizardButton.BackButton, self.tr("< Back"))
        self.setButtonText(QWizard.WizardButton.NextButton, self.tr("Next >"))
        self.setButtonText(QWizard.WizardButton.FinishButton, self.tr("Create Project"))
        self.setButtonText(QWizard.WizardButton.CancelButton, self.tr("Cancel"))

        self.name_page = _NamePage(location or default_projects_location())
        self.files_page = _FilesPage()
        self.lyrics_page = _LyricsPage()
        for page in (self.name_page, self.files_page, self.lyrics_page):
            self.addPage(page)
        self.currentIdChanged.connect(self._update_step_title)

    def _update_step_title(self, page_id: int):
        step = self.pageIds().index(page_id) + 1 if page_id in self.pageIds() else 1
        self.setWindowTitle(
            self.tr("New Project - Step %1 of %2")
            .replace("%1", str(step))
            .replace("%2", str(len(self.pageIds())))
        )

    def project_dir(self) -> Path:
        return self.name_page.project_dir()

    def stem_set(self) -> StemSet:
        return self.files_page.stem_set()

    def song_language(self) -> str:
        return self.name_page.song_language_combo.value()

    def lyrics_text(self) -> str:
        return self.lyrics_page.text_edit.toPlainText().strip()
