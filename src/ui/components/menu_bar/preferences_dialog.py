"""Preferences dialog for EasyKaraoke application."""

from PyQt6.QtCore import QEvent, Qt
from PyQt6.QtWidgets import (
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QLabel,
    QVBoxLayout,
    QWidget,
)

from src.core.project_manager import ProjectManager
from src.utils.config import (
    get_auto_sync_quality_mode,
    get_language,
    get_whisper_audio_language,
    load_config,
    save_auto_sync_align_engine,
    save_auto_sync_quality_mode,
    save_language,
    save_whisper_audio_language,
)
from src.utils.translator import TranslationManager

# Whisper: (display label, language code). None/empty = auto-detect.
WHISPER_LANGUAGE_OPTIONS = [
    ("Auto", None),
    ("Español", "es"),
    ("English", "en"),
    ("Français", "fr"),
    ("Deutsch", "de"),
    ("Italiano", "it"),
    ("Português", "pt"),
    ("日本語", "ja"),
    ("中文", "zh"),
    ("한국어", "ko"),
    ("Русский", "ru"),
    ("Nederlands", "nl"),
    ("Polski", "pl"),
    ("Türkçe", "tr"),
    ("العربية", "ar"),
    ("Hindi", "hi"),
]


class PreferencesDialog(QDialog):
    """Dialog for application preferences/settings."""

    def __init__(
        self,
        parent=None,
        project_manager: ProjectManager = None,
        translation_manager: TranslationManager = None,
    ):
        """Initialize the preferences dialog."""
        super().__init__(parent)
        self.project_manager = project_manager
        self.translation_manager = translation_manager
        self._setup_ui()
        self._load_settings()

    def _setup_ui(self):
        """Set up the dialog UI."""
        self.setWindowTitle(self.tr("Preferences"))
        self.setMinimumWidth(400)

        # Main layout
        layout = QVBoxLayout()
        self.setLayout(layout)

        # Create form layout for settings
        form_widget = QWidget()
        form_layout = QFormLayout()
        form_widget.setLayout(form_layout)

        # Language section
        language_label = QLabel(self.tr("Language"))
        language_label.setProperty("subheading", True)
        language_label.setAlignment(Qt.AlignmentFlag.AlignLeft)
        form_layout.addRow(language_label)

        # Language selector (UI languages with real .ts/.qm only)
        self.language_combo = QComboBox()
        for code, label in TranslationManager.SUPPORTED_LANGUAGES.items():
            self.language_combo.addItem(label, code)
        self.language_combo.setToolTip(
            self.tr("Selecciona el idioma de la interfaz de usuario")
        )
        form_layout.addRow(self.tr("Idioma:"), self.language_combo)

        # Auto-sync (WhisperX) section
        whisper_label = QLabel(self.tr("Auto-sync (WhisperX)"))
        whisper_label.setProperty("subheading", True)
        whisper_label.setAlignment(Qt.AlignmentFlag.AlignLeft)
        form_layout.addRow(whisper_label)

        self.whisper_audio_language_combo = QComboBox()
        for label, code in WHISPER_LANGUAGE_OPTIONS:
            self.whisper_audio_language_combo.addItem(
                label, code
            )  # code is None for "Auto"
        self.whisper_audio_language_combo.setToolTip(
            self.tr(
                "Idioma del alineador de audio. Con alineación fonética/multilingüe, "
                "'Auto' detecta automáticamente la escritura (romaji latino, kana, etc.) "
                "y alinea por sonido sin forzar español. "
                "Con el motor grafémico heredado, 'Auto' se trata como Español."
            )
        )
        form_layout.addRow(
            self.tr("Idioma del audio:"), self.whisper_audio_language_combo
        )

        self.quality_mode_combo = QComboBox()
        self.quality_mode_combo.addItem(self.tr("Rápido (una pasada)"), "fast")
        self.quality_mode_combo.addItem(
            self.tr("Equilibrado (reintento estándar)"), "balanced"
        )
        self.quality_mode_combo.addItem(
            self.tr("Máxima calidad (refuerzo extra)"), "max"
        )
        self.quality_mode_combo.setToolTip(
            self.tr(
                "Define el esfuerzo del mismo alineador wav2vec2: Rápido hace "
                "una pasada; Equilibrado permite un reintento; Máxima prueba "
                "primero una separación más fina y prepara más refinamiento. "
                "No cambia de backend. El modelo se descarga en el primer uso."
            )
        )
        form_layout.addRow(self.tr("Modo de calidad:"), self.quality_mode_combo)

        self.align_engine_combo = QComboBox()
        self.align_engine_combo.addItem(
            self.tr("Fonemas IPA (wav2vec2-espeak, recomendado con voz)"), "phoneme_ipa"
        )
        self.align_engine_combo.addItem(
            self.tr("Grafémico (wav2vec2 clásico, reserva)"), "grapheme"
        )
        self.align_engine_combo.addItem(
            self.tr("Fonético / Multilingüe (MMS, reserva)"), "mms_fa"
        )
        self.align_engine_combo.setToolTip(
            self.tr(
                "Motor de alineación automática: Fonemas IPA es el motor recomendado "
                "cuando se dispone de la pista de voz separada (vocals), ofreciendo la "
                "mayor precisión y velocidad. Grafémico (wav2vec2 clásico) y Fonético "
                "(MMS) se conservan como alternativas de reserva/reversión."
            )
        )
        form_layout.addRow(
            self.tr("Motor de alineación:"), self.align_engine_combo
        )

        # Add form to main layout
        layout.addWidget(form_widget)

        # Add stretch to push buttons to bottom
        layout.addStretch()

        # Dialog buttons
        button_box = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        button_box.accepted.connect(self._save_and_accept)
        button_box.rejected.connect(self.reject)
        layout.addWidget(button_box)

    def _load_settings(self):
        """Load current settings into the dialog."""
        # Load language setting
        current_language = get_language()
        if current_language:
            index = self.language_combo.findData(current_language)
            if index >= 0:
                self.language_combo.setCurrentIndex(index)
        else:
            # Default to first item (Español)
            self.language_combo.setCurrentIndex(0)

        # Whisper audio language (None = auto → core uses es)
        whisper_lang = get_whisper_audio_language()
        idx = self.whisper_audio_language_combo.findData(whisper_lang)
        if idx >= 0:
            self.whisper_audio_language_combo.setCurrentIndex(idx)
        else:
            # Prefer fixed Spanish over Auto for accuracy when unset
            es_idx = self.whisper_audio_language_combo.findData("es")
            self.whisper_audio_language_combo.setCurrentIndex(
                es_idx if es_idx >= 0 else 0
            )

        quality = get_auto_sync_quality_mode()
        idx = self.quality_mode_combo.findData(quality)
        if idx >= 0:
            self.quality_mode_combo.setCurrentIndex(idx)
        else:
            self.quality_mode_combo.setCurrentIndex(
                self.quality_mode_combo.findData("balanced")
            )

        config = load_config()
        saved_engine = config.get("auto_sync_align_engine")
        if saved_engine:
            engine_idx = self.align_engine_combo.findData(saved_engine)
            if engine_idx >= 0:
                self.align_engine_combo.setCurrentIndex(engine_idx)
            else:
                self.align_engine_combo.setCurrentIndex(0)
        else:
            rec_idx = self.align_engine_combo.findData("phoneme_ipa")
            if rec_idx >= 0:
                self.align_engine_combo.setCurrentIndex(rec_idx)
            else:
                self.align_engine_combo.setCurrentIndex(0)

    def _save_and_accept(self):
        """Save settings and accept the dialog."""
        # Save Whisper preferences (before language, in case we add more later)
        save_whisper_audio_language(
            self.whisper_audio_language_combo.currentData()
        )
        save_auto_sync_quality_mode(self.quality_mode_combo.currentData())
        save_auto_sync_align_engine(self.align_engine_combo.currentData())

        # Save language setting
        selected_language = self.language_combo.currentData()
        if selected_language:
            save_language(selected_language)
            # Update translation if manager is available
            if self.translation_manager:
                # set_language already emits LanguageChange events
                self.translation_manager.set_language(selected_language)
                # Force update of main window and all widgets
                # Find the main window by traversing parent chain
                from src.ui.main_window import MainWindow

                parent = self.parent()
                while parent:
                    if isinstance(parent, MainWindow):
                        # Found MainWindow, update it and all its children
                        parent._retranslate_ui()
                        break
                    try:
                        parent = parent.parent()
                    except AttributeError:
                        break
                    if not parent:
                        break

        self.accept()

    def changeEvent(self, event: QEvent):
        """Handle language change events."""
        if event.type() == QEvent.Type.LanguageChange:
            self._retranslate_ui()
        super().changeEvent(event)

    def _retranslate_ui(self):
        """Retranslate UI elements when language changes."""
        self.setWindowTitle(self.tr("Preferences"))
        # Update all labels and texts
        # Language section
        for i in range(self.layout().count()):
            widget = self.layout().itemAt(i).widget()
            if isinstance(widget, QWidget):
                for child in widget.findChildren(QLabel):
                    if child.property("subheading"):
                        text = child.text()
                        if text in ["Language", "Idioma"]:
                            child.setText(self.tr("Language"))
        # Update form labels
        form_widget = self.findChild(QWidget)
        if form_widget:
            form_layout = form_widget.layout()
            if isinstance(form_layout, QFormLayout):
                for i in range(form_layout.rowCount()):
                    label = form_layout.itemAt(i, QFormLayout.ItemRole.LabelRole)
                    if label and label.widget():
                        label_text = label.widget().text()
                        if label_text in ["Idioma:", "Language:"]:
                            label.widget().setText(self.tr("Language:"))
        # Update combo box
        if hasattr(self, "language_combo"):
            self.language_combo.setToolTip(
                self.tr("Selecciona el idioma de la interfaz de usuario")
            )
