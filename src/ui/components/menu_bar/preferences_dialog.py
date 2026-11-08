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
    get_auto_sync_align_engine,
    get_auto_sync_quality_mode,
    get_language,
    get_whisper_audio_language,
    save_auto_sync_align_engine,
    save_auto_sync_quality_mode,
    save_language,
    save_whisper_audio_language,
)
from src.utils.translator import TranslationManager, available_languages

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

        # Language selector: every installed catalog, named in its own language
        self.language_combo = QComboBox()
        for code, label in available_languages().items():
            self.language_combo.addItem(label, code)
        self.language_combo.setToolTip(
            self.tr("Select the user interface language")
        )
        form_layout.addRow(self.tr("Language:"), self.language_combo)

        # Auto-sync section
        whisper_label = QLabel(self.tr("Auto-sync"))
        whisper_label.setProperty("subheading", True)
        whisper_label.setAlignment(Qt.AlignmentFlag.AlignLeft)
        form_layout.addRow(whisper_label)

        self.whisper_audio_language_combo = QComboBox()
        for label, code in WHISPER_LANGUAGE_OPTIONS:
            # code is None for auto-detect; language names stay in their own language
            self.whisper_audio_language_combo.addItem(
                self.tr("Auto") if code is None else label, code
            )
        self.whisper_audio_language_combo.setToolTip(
            self.tr(
                "Song language. With the karaoke engine, 'Auto' reads the lyrics: Japanese "
                "(Japanese script, kana or romaji) uses the Japanese karaoke models; any other "
                "language uses the multilingual sung-lyrics model. Lyrics that are clearly "
                "Japanese always use the Japanese models. With the phonetic engines, 'Auto' "
                "detects the script; with the legacy grapheme engine it is treated as Spanish."
            )
        )
        form_layout.addRow(
            self.tr("Audio language:"), self.whisper_audio_language_combo
        )

        self.quality_mode_combo = QComboBox()
        self.quality_mode_combo.addItem(self.tr("Fast (single pass)"), "fast")
        self.quality_mode_combo.addItem(
            self.tr("Balanced (standard retry)"), "balanced"
        )
        self.quality_mode_combo.addItem(
            self.tr("Maximum quality (extra refinement)"), "max"
        )
        self.quality_mode_combo.setToolTip(
            self.tr(
                "Sets the effort of the same wav2vec2 aligner: Fast does a single pass; Balanced "
                "allows one retry; Maximum first tries a finer separation and prepares more "
                "refinement. It does not change the backend. The model is downloaded on first use."
            )
        )
        form_layout.addRow(self.tr("Quality mode:"), self.quality_mode_combo)

        self.align_engine_combo = QComboBox()
        self.align_engine_combo.addItem(
            self.tr("Hybrid karaoke (3 models, recommended)"), "karaoke"
        )
        self.align_engine_combo.addItem(
            self.tr("IPA phonemes (wav2vec2-espeak, fallback)"), "phoneme_ipa"
        )
        self.align_engine_combo.addItem(
            self.tr("Grapheme (classic wav2vec2, fallback)"), "grapheme"
        )
        self.align_engine_combo.addItem(
            self.tr("Phonetic / Multilingual (MMS, fallback)"), "mms_fa"
        )
        self.align_engine_combo.setToolTip(
            self.tr(
                "Automatic alignment engine: Hybrid karaoke combines a model trained on Japanese "
                "karaoke (on the mix and the vocals) with a kana model; it needs no anchors and "
                "flags dubious words. If there is no vocals track, it separates one from the "
                "mix. The other engines are kept as fallbacks."
            )
        )
        form_layout.addRow(
            self.tr("Alignment engine:"), self.align_engine_combo
        )
        # Quality effort only applies to the single-model reserve engines.
        self.align_engine_combo.currentIndexChanged.connect(self._sync_quality_enabled)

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

        # Song language (None = Auto)
        whisper_lang = get_whisper_audio_language()
        idx = self.whisper_audio_language_combo.findData(whisper_lang)
        if idx >= 0:
            self.whisper_audio_language_combo.setCurrentIndex(idx)
        else:
            # Unset → Auto: the karaoke engine picks the profile from the lyrics
            self.whisper_audio_language_combo.setCurrentIndex(0)

        quality = get_auto_sync_quality_mode()
        idx = self.quality_mode_combo.findData(quality)
        if idx >= 0:
            self.quality_mode_combo.setCurrentIndex(idx)
        else:
            self.quality_mode_combo.setCurrentIndex(
                self.quality_mode_combo.findData("balanced")
            )

        engine_idx = self.align_engine_combo.findData(get_auto_sync_align_engine())
        self.align_engine_combo.setCurrentIndex(max(engine_idx, 0))
        self._sync_quality_enabled()

    def _sync_quality_enabled(self, *_args) -> None:
        self.quality_mode_combo.setEnabled(
            self.align_engine_combo.currentData() != "karaoke"
        )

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
                self.tr("Select the user interface language")
            )
