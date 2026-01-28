"""Dialog for subtitle configuration settings.

These settings affect both preview generation and final export because they
modify how the ASS file is generated (not the stored block timings).
"""

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import (
    QCheckBox,
    QDialog,
    QDialogButtonBox,
    QLabel,
    QVBoxLayout,
)


class SubtitleSettingsDialog(QDialog):
    """Dialog to configure subtitle-generation options."""

    def __init__(
        self,
        parent=None,
        advance_subtitles: bool = False,
        uppercase_subtitles: bool = False,
    ):
        super().__init__(parent)
        self.setWindowTitle(self.tr("Configuración"))
        self.setModal(True)
        self.setMinimumWidth(460)

        self._advance_default = bool(advance_subtitles)
        self._uppercase_default = bool(uppercase_subtitles)

        self._setup_ui()

    def _setup_ui(self):
        layout = QVBoxLayout()
        self.setLayout(layout)

        title = QLabel(self.tr("<b>Configuración de subtítulos</b>"))
        title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(title)

        desc = QLabel(
            self.tr(
                "Estas opciones afectan tanto el <b>Preview</b> como la <b>Exportación final</b>.<br>"
                "No modifican los timings guardados del proyecto; solo cambian cómo se genera el archivo <code>.ass</code>."
            )
        )
        desc.setWordWrap(True)
        desc.setTextFormat(Qt.TextFormat.RichText)
        layout.addWidget(desc)

        self.advance_checkbox = QCheckBox(self.tr("Adelantar aparición de subtítulos 1.5s"))
        self.advance_checkbox.setChecked(self._advance_default)
        self.advance_checkbox.setToolTip(
            self.tr("Hace que los subtítulos aparezcan 1.5s antes (en el .ass).")
        )
        layout.addWidget(self.advance_checkbox)

        self.uppercase_checkbox = QCheckBox(self.tr("Convertir letras a MAYÚSCULAS"))
        self.uppercase_checkbox.setChecked(self._uppercase_default)
        self.uppercase_checkbox.setToolTip(
            self.tr("Convierte el texto mostrado en el .ass a mayúsculas.")
        )
        layout.addWidget(self.uppercase_checkbox)

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        ok_btn = buttons.button(QDialogButtonBox.StandardButton.Ok)
        cancel_btn = buttons.button(QDialogButtonBox.StandardButton.Cancel)
        if ok_btn:
            ok_btn.setText(self.tr("Guardar"))
        if cancel_btn:
            cancel_btn.setText(self.tr("Cancelar"))
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def get_settings(self) -> dict:
        """Return the selected settings as a serializable dict."""
        return {
            "advance_subtitles": bool(self.advance_checkbox.isChecked()),
            "uppercase_subtitles": bool(self.uppercase_checkbox.isChecked()),
        }

