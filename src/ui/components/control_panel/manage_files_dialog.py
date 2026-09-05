"""Dialog for managing the three project media files."""

from pathlib import Path
from typing import Callable, Optional

from PyQt6.QtCore import QEvent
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

_MEDIA_FILTERS = (
    "Media Files (*.mp3 *.wav *.m4a *.aac *.ogg *.flac "
    "*.mp4 *.avi *.mkv *.mov *.wmv *.flv *.webm);;"
    "Audio Files (*.mp3 *.wav *.m4a *.aac *.ogg *.flac);;"
    "Video Files (*.mp4 *.avi *.mkv *.mov *.wmv *.flv *.webm);;"
    "All Files (*.*)"
)
_AUDIO_FILTERS = (
    "Audio Files (*.mp3 *.wav *.m4a *.aac *.ogg *.flac *.mp4 *.avi *.mkv);;"
    "All Files (*.*)"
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
        main_group = QGroupBox(self.tr("Video / Archivo principal"))
        main_fl = QFormLayout(main_group)
        self._main_label = QLabel(self._filename(self._main_file))
        self._main_label.setWordWrap(True)
        self._main_label.setStyleSheet(f"color: {get_color('text_secondary')};")
        self._main_status_label = QLabel()
        self._main_status_label.setWordWrap(True)
        main_browse = QPushButton(self.tr("Cambiar..."))
        main_browse.clicked.connect(self._browse_main)
        main_fl.addRow(self.tr("Archivo:"), self._main_label)
        main_fl.addRow(self.tr("Estado:"), self._main_status_label)
        main_fl.addRow("", main_browse)
        tip = QLabel(self.tr("Se usa para generar el preview y el video final exportado. Es el reloj temporal del proyecto."))
        tip.setWordWrap(True)
        tip.setStyleSheet(f"color: {get_color('text_tertiary')}; font-size: 11px;")
        main_fl.addRow(tip)
        layout.addWidget(main_group)

        # --- Vocals only ---
        vocals_group = QGroupBox(self.tr("Solo vocales (opcional)"))
        vocals_fl = QFormLayout(vocals_group)
        self._vocals_label = QLabel(self._filename(self._vocals_file))
        self._vocals_label.setWordWrap(True)
        self._vocals_label.setStyleSheet(f"color: {get_color('text_secondary')};")
        self._vocals_status_label = QLabel()
        self._vocals_status_label.setWordWrap(True)
        vocals_browse = QPushButton(self.tr("Cambiar..."))
        vocals_browse.clicked.connect(self._browse_vocals)
        vocals_clear = QPushButton(self.tr("Quitar"))
        vocals_clear.clicked.connect(self._clear_vocals)
        vocals_fl.addRow(self.tr("Archivo:"), self._vocals_label)
        vocals_fl.addRow(self.tr("Estado:"), self._vocals_status_label)
        vocals_fl.addRow("", vocals_browse)
        vocals_fl.addRow("", vocals_clear)
        tip2 = QLabel(
            self.tr(
                "Opcional. Si está cargada, Auto-sync preferirá esta pista de "
                "vocales para estimar tiempos (mejor que la mezcla). Si no hay "
                "vocales, usa el archivo principal."
            )
        )
        tip2.setWordWrap(True)
        tip2.setStyleSheet(f"color: {get_color('text_tertiary')}; font-size: 11px;")
        vocals_fl.addRow(tip2)
        layout.addWidget(vocals_group)

        # --- Music only ---
        music_group = QGroupBox(self.tr("Solo música  (sin vocales)"))
        music_fl = QFormLayout(music_group)
        self._music_label = QLabel(self._filename(self._music_file))
        self._music_label.setWordWrap(True)
        self._music_label.setStyleSheet(f"color: {get_color('text_secondary')};")
        self._music_status_label = QLabel()
        self._music_status_label.setWordWrap(True)
        music_browse = QPushButton(self.tr("Cambiar..."))
        music_browse.clicked.connect(self._browse_music)
        music_clear = QPushButton(self.tr("Quitar"))
        music_clear.clicked.connect(self._clear_music)
        music_fl.addRow(self.tr("Archivo:"), self._music_label)
        music_fl.addRow(self.tr("Estado:"), self._music_status_label)
        music_fl.addRow("", music_browse)
        music_fl.addRow("", music_clear)
        tip3 = QLabel(self.tr("Opcional. Pista instrumental para reproducción o karaoke sin voz. Nunca se usa para alinear."))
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
            return f"<i style='color:{color};'>{self.tr('No cargado')}</i>"
        return Path(path).name

    def _update_all_verdicts(self):
        # 1. Main mix
        if self._main_file:
            self._main_status_label.setText(
                f"<span style='color:{get_color('alert_success')};'>✓ {self.tr('Reloj de mezcla')}</span>"
            )
        else:
            self._main_status_label.setText(
                f"<span style='color:{get_color('alert_warning')};'>{self.tr('Sin archivo principal')}</span>"
            )

        # 2. Vocals
        if not self._vocals_file:
            self._vocals_verdict = None
            self._vocals_status_label.setText(
                f"<i style='color:{get_color('text_tertiary')};'>{self.tr('No cargado')}</i>"
            )
        elif not self._main_file:
            self._vocals_verdict = None
            self._vocals_status_label.setText(
                f"<span style='color:{get_color('alert_warning')};'>{self.tr('Cargado (sin mezcla para validar)')}</span>"
            )
        else:
            try:
                res = self._validator_fn(self._main_file, self._vocals_file, StemRole.VOCALS)
                self._vocals_verdict = res
                if res.is_valid:
                    self._vocals_status_label.setText(
                        f"<span style='color:{get_color('alert_success')};'>✓ {self.tr('Válido para alineación')}</span>"
                    )
                else:
                    reason_msg = res.reject_reason or self.tr("no coincide")
                    if res.reject_reason == "duration_mismatch":
                        reason_msg = self.tr("duración no coincide con mezcla")
                    elif res.reject_reason == "offset_unreliable":
                        reason_msg = self.tr("desfase no confiable")
                    elif res.reject_reason == "offset_out_of_range":
                        reason_msg = self.tr("desfase fuera de rango")
                    self._vocals_status_label.setText(
                        f"<span style='color:{get_color('alert_error')};'>✗ {self.tr('Rechazado:')} {reason_msg}</span>"
                    )
            except Exception as exc:  # noqa: BLE001
                self._vocals_verdict = None
                self._vocals_status_label.setText(
                    f"<span style='color:{get_color('alert_warning')};'>{self.tr('Validación no disponible:')} {exc}</span>"
                )

        # 3. Music
        if self._music_file:
            self._music_status_label.setText(
                f"<span style='color:{get_color('text_secondary')};'>✓ {self.tr('Pista instrumental')}</span>"
            )
        else:
            self._music_status_label.setText(
                f"<i style='color:{get_color('text_tertiary')};'>{self.tr('No cargado')}</i>"
            )

    def _browse_main(self):
        path, _ = QFileDialog.getOpenFileName(
            self, self.tr("Seleccionar archivo principal"), "", _MEDIA_FILTERS
        )
        if path:
            self._main_file = path
            self._main_label.setText(Path(path).name)
            self._update_all_verdicts()

    def _browse_vocals(self):
        path, _ = QFileDialog.getOpenFileName(
            self, self.tr("Seleccionar archivo de solo vocales"), "", _AUDIO_FILTERS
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
            self, self.tr("Seleccionar archivo de solo música"), "", _AUDIO_FILTERS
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
