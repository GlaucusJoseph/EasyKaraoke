"""Translation manager for EasyKaraoke application.

Source strings in the code are English. Every other UI language is one
compiled catalog ``resources/translations/easykaraoke_<code>.qm``; adding a
language only takes adding its catalog (the list below is discovered from the
files; each catalog names its own language, see ``LANGUAGE_NAME_SOURCE``).
"""

from pathlib import Path
from typing import Optional

from PyQt6.QtCore import QT_TRANSLATE_NOOP, QEvent, QLibraryInfo, QLocale, QTranslator
from PyQt6.QtWidgets import QApplication

from src.utils.config import load_config, save_config

# Language the tr() source strings are written in (needs no catalog).
SOURCE_LANGUAGE = "en"
CATALOG_PREFIX = "easykaraoke_"
TRANSLATIONS_DIR = Path(__file__).resolve().parents[2] / "resources" / "translations"


# Each catalog translates this into the name of its own language
# ("English" → "Español"); that is the name shown in Preferences.
LANGUAGE_NAME_CONTEXT = "LanguageName"
LANGUAGE_NAME_SOURCE = QT_TRANSLATE_NOOP("LanguageName", "English")


def language_display_name(code: str, translations_dir: Path = TRANSLATIONS_DIR) -> str:
    """Name of a language in that language ("es" → "Español")."""
    if code == SOURCE_LANGUAGE:
        return LANGUAGE_NAME_SOURCE
    translator = QTranslator()
    if translator.load(str(translations_dir / f"{CATALOG_PREFIX}{code}.qm")):
        name = translator.translate(LANGUAGE_NAME_CONTEXT, LANGUAGE_NAME_SOURCE)
        if name:
            return name
    return code


def available_languages(translations_dir: Path = TRANSLATIONS_DIR) -> dict[str, str]:
    """UI languages installed: ``{code: display name}``, sorted by name."""
    codes = {SOURCE_LANGUAGE}
    codes.update(
        path.stem[len(CATALOG_PREFIX):]
        for path in translations_dir.glob(f"{CATALOG_PREFIX}*.qm")
    )
    names = {code: language_display_name(code, translations_dir) for code in codes}
    return dict(sorted(names.items(), key=lambda item: item[1].casefold()))


class TranslationManager:
    """Manages application translations."""

    def __init__(self, app: QApplication, translations_dir: Path = TRANSLATIONS_DIR):
        """Initialize the translation manager.

        Args:
            app: The QApplication instance
            translations_dir: Folder holding the ``easykaraoke_<code>.qm`` catalogs
        """
        self.app = app
        self.translations_dir = translations_dir
        self.translator = QTranslator()
        # Qt's own strings (OK/Cancel/Yes/No, file dialogs, context menus).
        self.qt_translator = QTranslator()
        self.current_language: Optional[str] = None

    def get_translations_dir(self) -> Path:
        """Get the path to the translations directory."""
        return self.translations_dir

    def get_available_languages(self) -> dict[str, str]:
        """Installed UI languages, ``{code: display name}``."""
        return available_languages(self.translations_dir)

    def load_translation(self, language_code: Optional[str] = None) -> bool:
        """Load translation for a specific language.

        Args:
            language_code: Language code (e.g., 'es', 'en'). If None, uses the
                saved preference, else the system language.

        Returns:
            True if an application catalog was loaded, False otherwise (the
            source language needs none).
        """
        self.app.removeTranslator(self.translator)
        self.app.removeTranslator(self.qt_translator)
        self.translator = QTranslator()
        self.qt_translator = QTranslator()

        if language_code is None:
            language_code = load_config().get("language") or QLocale.system().name()[:2]

        if language_code not in self.get_available_languages():
            language_code = SOURCE_LANGUAGE

        # Qt's bundled catalog for standard dialogs and buttons
        qt_dir = QLibraryInfo.path(QLibraryInfo.LibraryPath.TranslationsPath)
        if self.qt_translator.load(f"qtbase_{language_code}", qt_dir):
            self.app.installTranslator(self.qt_translator)

        translation_loaded = False
        catalog = self.translations_dir / f"{CATALOG_PREFIX}{language_code}.qm"
        if catalog.exists() and self.translator.load(str(catalog)):
            self.app.installTranslator(self.translator)
            translation_loaded = True

        self.current_language = language_code
        config = load_config()
        config["language"] = language_code
        save_config(config)

        # Every widget rebuilds its texts on LanguageChange.
        self.app.processEvents()
        for widget in self.app.allWidgets():
            if widget:
                self.app.sendEvent(widget, QEvent(QEvent.Type.LanguageChange))
        self.app.processEvents()

        return translation_loaded

    def set_language(self, language_code: str) -> bool:
        """Set the application language (see ``load_translation``)."""
        return self.load_translation(language_code)
