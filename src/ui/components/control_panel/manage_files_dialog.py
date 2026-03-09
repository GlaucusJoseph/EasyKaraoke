"""Dialog for managing the three project media files."""

from pathlib import Path
from typing import Optional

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
    ):
        super().__init__(parent)
        self._main_file = main_file
        self._vocals_file = vocals_file
        self._music_file = music_file
        self._setup_ui()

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
        main_browse = QPushButton(self.tr("Cambiar..."))
        main_browse.clicked.connect(self._browse_main)
        main_fl.addRow(self.tr("Archivo:"), self._main_label)
        main_fl.addRow("", main_browse)
        tip = QLabel(self.tr("Se usa para generar el preview y el video final exportado."))
        tip.setWordWrap(True)
        tip.setStyleSheet(f"color: {get_color('text_tertiary')}; font-size: 11px;")
        main_fl.addRow(tip)
        layout.addWidget(main_group)

        # --- Vocals only ---
        vocals_group = QGroupBox(self.tr("Solo vocales  (para Auto-sync)"))
        vocals_fl = QFormLayout(vocals_group)
        self._vocals_label = QLabel(self._filename(self._vocals_file))
        self._vocals_label.setWordWrap(True)
        self._vocals_label.setStyleSheet(f"color: {get_color('text_secondary')};")
        vocals_browse = QPushButton(self.tr("Cambiar..."))
        vocals_browse.clicked.connect(self._browse_vocals)
        vocals_clear = QPushButton(self.tr("Quitar"))
        vocals_clear.clicked.connect(self._clear_vocals)
        vocals_fl.addRow(self.tr("Archivo:"), self._vocals_label)
        vocals_fl.addRow("", vocals_browse)
        vocals_fl.addRow("", vocals_clear)
        tip2 = QLabel(
            self.tr(
                "Opcional. Audio con únicamente la voz (sin música), p. ej. obtenido con UVR. "
                "Si se proporciona, Auto-sync lo usa en lugar del archivo principal para "
                "mejorar la precisión de la transcripción con Whisper."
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
        music_browse = QPushButton(self.tr("Cambiar..."))
        music_browse.clicked.connect(self._browse_music)
        music_clear = QPushButton(self.tr("Quitar"))
        music_clear.clicked.connect(self._clear_music)
        music_fl.addRow(self.tr("Archivo:"), self._music_label)
        music_fl.addRow("", music_browse)
        music_fl.addRow("", music_clear)
        tip3 = QLabel(self.tr("Opcional. Reservado para usos futuros."))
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

    def _browse_main(self):
        path, _ = QFileDialog.getOpenFileName(
            self, self.tr("Seleccionar archivo principal"), "", _MEDIA_FILTERS
        )
        if path:
            self._main_file = path
            self._main_label.setText(Path(path).name)

    def _browse_vocals(self):
        path, _ = QFileDialog.getOpenFileName(
            self, self.tr("Seleccionar archivo de solo vocales"), "", _AUDIO_FILTERS
        )
        if path:
            self._vocals_file = path
            self._vocals_label.setText(Path(path).name)

    def _clear_vocals(self):
        self._vocals_file = None
        self._vocals_label.setText(self._filename(None))

    def _browse_music(self):
        path, _ = QFileDialog.getOpenFileName(
            self, self.tr("Seleccionar archivo de solo música"), "", _AUDIO_FILTERS
        )
        if path:
            self._music_file = path
            self._music_label.setText(Path(path).name)

    def _clear_music(self):
        self._music_file = None
        self._music_label.setText(self._filename(None))

    def get_main_file(self) -> Optional[str]:
        return self._main_file

    def get_vocals_file(self) -> Optional[str]:
        return self._vocals_file

    def get_music_file(self) -> Optional[str]:
        return self._music_file

    def changeEvent(self, event: QEvent):
        if event.type() == QEvent.Type.LanguageChange:
            self.setWindowTitle(self.tr("Manage Files"))
        super().changeEvent(event)
