"""Translation manager for EasyKaraoke application."""

from pathlib import Path
from typing import Optional

from PySide6.QtCore import QLocale, QTranslator
from PySide6.QtWidgets import QApplication

from src.utils.config import load_config, save_config


class TranslationManager:
    """Manages application translations."""

    # Supported languages
    SUPPORTED_LANGUAGES = {
        "es": "Español",
        "en": "English",
        "fr": "Français",
        "de": "Deutsch",
    }

    def __init__(self, app: QApplication):
        """Initialize the translation manager.

        Args:
            app: The QApplication instance
        """
        self.app = app
        self.translator = QTranslator()
        self.current_language: Optional[str] = None

    def get_translations_dir(self) -> Path:
        """Get the path to the translations directory."""
        # Get the project root (assuming this file is in src/utils/)
        project_root = Path(__file__).parent.parent.parent
        translations_dir = project_root / "resources" / "translations"
        return translations_dir

    def load_translation(self, language_code: Optional[str] = None) -> bool:
        """Load translation for a specific language.

        Args:
            language_code: Language code (e.g., 'es', 'en'). If None, detects from system or config.

        Returns:
            True if translation was loaded successfully, False otherwise.
        """
        # Remove existing translator
        self.app.removeTranslator(self.translator)
        self.translator = QTranslator()

        # Determine language to use
        if language_code is None:
            # Try to get from config first
            config = load_config()
            language_code = config.get("language")

            # If not in config, detect from system
            if not language_code:
                system_locale = QLocale.system()
                language_code = system_locale.name()[
                    :2
                ]  # Get first 2 chars (e.g., 'es', 'en')

        # Validate language code
        if language_code not in self.SUPPORTED_LANGUAGES:
            # Default to English if not supported
            language_code = "en"

        # Build translation file path
        translations_dir = self.get_translations_dir()
        translation_file = translations_dir / f"easykaraoke_{language_code}.qm"

        # Try to load translation
        translation_loaded = False
        if translation_file.exists():
            if self.translator.load(str(translation_file)):
                self.app.installTranslator(self.translator)
                translation_loaded = True
        else:
            # If .qm doesn't exist, check if .ts exists (for development)
            # Note: In production, .ts files should be compiled to .qm first
            ts_file = translations_dir / f"easykaraoke_{language_code}.ts"
            if ts_file.exists():
                # For development: we can't load .ts directly, but we'll still
                # change the language setting and emit events
                pass

        self.current_language = language_code
        # Save to config
        config = load_config()
        config["language"] = language_code
        save_config(config)

        # Emit LanguageChange event to all widgets to reload texts
        # This must be done AFTER installing the translator
        from PySide6.QtCore import QEvent
        # Process events first to ensure translator is installed
        self.app.processEvents()
        # Now send LanguageChange events to all widgets
        for widget in self.app.allWidgets():
            if widget:
                change_event = QEvent(QEvent.Type.LanguageChange)
                self.app.sendEvent(widget, change_event)
        # Also process events to ensure events are handled
        self.app.processEvents()

        return translation_loaded

    def set_language(self, language_code: str) -> bool:
        """Set the application language.

        Args:
            language_code: Language code (e.g., 'es', 'en')

        Returns:
            True if language was set successfully, False otherwise.
        """
        return self.load_translation(language_code)

    def get_current_language(self) -> Optional[str]:
        """Get the current language code."""
        return self.current_language

    def get_available_languages(self) -> dict:
        """Get dictionary of available languages."""
        return self.SUPPORTED_LANGUAGES.copy()

    @staticmethod
    def get_translation_path(language_code: str) -> Path:
        """Get the path to a translation file.

        Args:
            language_code: Language code (e.g., 'es', 'en')

        Returns:
            Path to the translation file (.qm)
        """
        project_root = Path(__file__).parent.parent.parent
        translations_dir = project_root / "resources" / "translations"
        return translations_dir / f"easykaraoke_{language_code}.qm"
