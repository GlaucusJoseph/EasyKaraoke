"""Dialog for managing the three project media files."""

from pathlib import Path
from typing import Callable, Optional

from PyQt6.QtCore import QT_TRANSLATE_NOOP, QCoreApplication, QEvent
from PyQt6.QtWidgets import (
    QDialog,
    QDialogButtonBox,
    QFileDialog,
    QFormLayout,
    QGroupBox,
    QLabel,
    QPushButton,
    QVBoxLayout,
)

from src.core.stems import StemRole, StemSet, StemValidationResult, validate_stem_against_mix
from src.utils.theme import get_color

_AUDIO_PATTERNS = "*.mp3 *.wav *.m4a *.aac *.ogg *.flac"
_VIDEO_PATTERNS = "*.mp4 *.avi *.mkv *.mov *.wmv *.flv *.webm"


def _filter(label: str, patterns: str) -> str:
    return f"{QCoreApplication.translate('FileFilters', label)} ({patterns})"


def media_file_filters() -> str:
    """QFileDialog filter for the main file (audio or video), translated."""
    return ";;".join(
        (
            _filter(QT_TRANSLATE_NOOP("FileFilters", "Media Files"),
                    f"{_AUDIO_PATTERNS} {_VIDEO_PATTERNS}"),
            _filter(QT_TRANSLATE_NOOP("FileFilters", "Audio Files"), _AUDIO_PATTERNS),
            _filter(QT_TRANSLATE_NOOP("FileFilters", "Video Files"), _VIDEO_PATTERNS),
            _filter(QT_TRANSLATE_NOOP("FileFilters", "All Files"), "*.*"),
        )
    )


def audio_file_filters() -> str:
    """QFileDialog filter for the vocals / music stems, translated."""
    return ";;".join(
        (
            _filter(QT_TRANSLATE_NOOP("FileFilters", "Audio Files"),
                    f"{_AUDIO_PATTERNS} *.mp4 *.avi *.mkv"),
            _filter(QT_TRANSLATE_NOOP("FileFilters", "All Files"), "*.*"),
        )
    )


class ManageFilesDialog(QDialog):
    """Dialog for managing main, vocals-only and music-only media files."""

    def __init__(
        self,
        parent=None,
        main_file: Optional[str] = None,
        vocals_file: Optional[str] = None,
        music_file: Optional[str] = None,
        validator_fn: Optional[Callable[..., StemValidationResult]] = None,
    ):
        super().__init__(parent)
        self._main_file = main_file
        self._vocals_file = vocals_file
        self._music_file = music_file
        self._validator_fn = validator_fn or validate_stem_against_mix
        self._vocals_verdict: Optional[StemValidationResult] = None
        self._setup_ui()
        self._update_all_verdicts()

    def _setup_ui(self):
        self.setWindowTitle(self.tr("Manage Files"))
        self.setMinimumWidth(500)
        layout = QVBoxLayout(self)
        layout.setSpacing(14)

        # --- Main / Video ---
        main_group = QGroupBox(self.tr("Video / Main file"))
        main_fl = QFormLayout(main_group)
        self._main_label = QLabel(self._filename(self._main_file))
        self._main_label.setWordWrap(True)
        self._main_label.setStyleSheet(f"color: {get_color('text_secondary')};")
        self._main_status_label = QLabel()
        self._main_status_label.setWordWrap(True)
        main_browse = QPushButton(self.tr("Change..."))
        main_browse.clicked.connect(self._browse_main)
        main_fl.addRow(self.tr("File:"), self._main_label)
        main_fl.addRow(self.tr("Status:"), self._main_status_label)
        main_fl.addRow("", main_browse)
        tip = QLabel(self.tr("Used to generate the preview and the final exported video. It is "
                             "the project's time clock."))
        tip.setWordWrap(True)
        tip.setStyleSheet(f"color: {get_color('text_tertiary')}; font-size: 11px;")
        main_fl.addRow(tip)
        layout.addWidget(main_group)

        # --- Vocals only ---
        vocals_group = QGroupBox(self.tr("Vocals only (optional)"))
        vocals_fl = QFormLayout(vocals_group)
        self._vocals_label = QLabel(self._filename(self._vocals_file))
        self._vocals_label.setWordWrap(True)
        self._vocals_label.setStyleSheet(f"color: {get_color('text_secondary')};")
        self._vocals_status_label = QLabel()
        self._vocals_status_label.setWordWrap(True)
        vocals_browse = QPushButton(self.tr("Change..."))
        vocals_browse.clicked.connect(self._browse_vocals)
        vocals_clear = QPushButton(self.tr("Remove"))
        vocals_clear.clicked.connect(self._clear_vocals)
        vocals_fl.addRow(self.tr("File:"), self._vocals_label)
        vocals_fl.addRow(self.tr("Status:"), self._vocals_status_label)
        vocals_fl.addRow("", vocals_browse)
        vocals_fl.addRow("", vocals_clear)
        tip2 = QLabel(
            self.tr(
                "Optional. If loaded, Auto-sync will prefer this vocals track to estimate "
                "timings (better than the mix). Without vocals, it uses the main file."
            )
        )
        tip2.setWordWrap(True)
        tip2.setStyleSheet(f"color: {get_color('text_tertiary')}; font-size: 11px;")
        vocals_fl.addRow(tip2)
        layout.addWidget(vocals_group)

        # --- Music only ---
        music_group = QGroupBox(self.tr("Music only (no vocals)"))
        music_fl = QFormLayout(music_group)
        self._music_label = QLabel(self._filename(self._music_file))
        self._music_label.setWordWrap(True)
        self._music_label.setStyleSheet(f"color: {get_color('text_secondary')};")
        self._music_status_label = QLabel()
        self._music_status_label.setWordWrap(True)
        music_browse = QPushButton(self.tr("Change..."))
        music_browse.clicked.connect(self._browse_music)
        music_clear = QPushButton(self.tr("Remove"))
        music_clear.clicked.connect(self._clear_music)
        music_fl.addRow(self.tr("File:"), self._music_label)
        music_fl.addRow(self.tr("Status:"), self._music_status_label)
        music_fl.addRow("", music_browse)
        music_fl.addRow("", music_clear)
        tip3 = QLabel(self.tr("Optional. Instrumental track for playback or karaoke without "
                              "vocals. Never used for alignment."))
        tip3.setWordWrap(True)
        tip3.setStyleSheet(f"color: {get_color('text_tertiary')}; font-size: 11px;")
        music_fl.addRow(tip3)
        layout.addWidget(music_group)

        # Buttons
        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def _filename(self, path: Optional[str]) -> str:
        if not path:
            color = get_color("text_tertiary")
            return f"<i style='color:{color};'>{self.tr("Not loaded")}</i>"
        return Path(path).name

    def _update_all_verdicts(self):
        # 1. Main mix
        if self._main_file:
            self._main_status_label.setText(
                f"<span style='color:{get_color('alert_success')};'>✓ {self.tr("Mix clock")}</span>"
            )
        else:
            self._main_status_label.setText(
                f"<span style='color:{get_color('alert_warning')};'>{self.tr("No main file")}</span>"
            )

        # 2. Vocals
        if not self._vocals_file:
            self._vocals_verdict = None
            self._vocals_status_label.setText(
                f"<i style='color:{get_color('text_tertiary')};'>{self.tr("Not loaded")}</i>"
            )
        elif not self._main_file:
            self._vocals_verdict = None
            self._vocals_status_label.setText(
                f"<span style='color:{get_color('alert_warning')};'>{self.tr("Loaded (no mix to validate against)")}</span>"
            )
        else:
            try:
                res = self._validator_fn(self._main_file, self._vocals_file, StemRole.VOCALS)
                self._vocals_verdict = res
                if res.is_valid:
                    self._vocals_status_label.setText(
                        f"<span style='color:{get_color('alert_success')};'>✓ {self.tr("Valid for alignment")}</span>"
                    )
                else:
                    reason_msg = res.reject_reason or self.tr("doesn't match")
                    if res.reject_reason == "duration_mismatch":
                        reason_msg = self.tr("duration doesn't match mix")
                    elif res.reject_reason == "offset_unreliable":
                        reason_msg = self.tr("unreliable offset")
                    elif res.reject_reason == "offset_out_of_range":
                        reason_msg = self.tr("offset out of range")
                    self._vocals_status_label.setText(
                        f"<span style='color:{get_color('alert_error')};'>✗ {self.tr("Rejected:")} {reason_msg}</span>"
                    )
            except Exception as exc:  # noqa: BLE001
                self._vocals_verdict = None
                self._vocals_status_label.setText(
                    f"<span style='color:{get_color('alert_warning')};'>{self.tr("Validation unavailable:")} {exc}</span>"
                )

        # 3. Music
        if self._music_file:
            self._music_status_label.setText(
                f"<span style='color:{get_color('text_secondary')};'>✓ {self.tr("Instrumental track")}</span>"
            )
        else:
            self._music_status_label.setText(
                f"<i style='color:{get_color('text_tertiary')};'>{self.tr("Not loaded")}</i>"
            )

    def _browse_main(self):
        path, _ = QFileDialog.getOpenFileName(
            self, self.tr("Select main file"), "", media_file_filters()
        )
        if path:
            self._main_file = path
            self._main_label.setText(Path(path).name)
            self._update_all_verdicts()

    def _browse_vocals(self):
        path, _ = QFileDialog.getOpenFileName(
            self, self.tr("Select vocals-only file"), "", audio_file_filters()
        )
        if path:
            self._vocals_file = path
            self._vocals_label.setText(Path(path).name)
            self._update_all_verdicts()

    def _clear_vocals(self):
        self._vocals_file = None
        self._vocals_label.setText(self._filename(None))
        self._update_all_verdicts()

    def _browse_music(self):
        path, _ = QFileDialog.getOpenFileName(
            self, self.tr("Select music-only file"), "", audio_file_filters()
        )
        if path:
            self._music_file = path
            self._music_label.setText(Path(path).name)
            self._update_all_verdicts()

    def _clear_music(self):
        self._music_file = None
        self._music_label.setText(self._filename(None))
        self._update_all_verdicts()

    def get_main_file(self) -> Optional[str]:
        return self._main_file

    def get_vocals_file(self) -> Optional[str]:
        return self._vocals_file

    def get_music_file(self) -> Optional[str]:
        return self._music_file

    def get_vocals_verdict(self) -> Optional[StemValidationResult]:
        return self._vocals_verdict

    def get_stem_set(self) -> StemSet:
        return StemSet(
            mix=self._main_file,
            vocals=self._vocals_file,
            music=self._music_file,
        )

    def changeEvent(self, event: QEvent):
        if event.type() == QEvent.Type.LanguageChange:
            self.setWindowTitle(self.tr("Manage Files"))
        super().changeEvent(event)
