"""Tests for UI translation language discovery."""

import shutil
import tempfile
import unittest
from pathlib import Path

from src.utils.translator import (
    SOURCE_LANGUAGE,
    TRANSLATIONS_DIR,
    available_languages,
    language_display_name,
)


class TestAvailableLanguages(unittest.TestCase):
    def test_installed_catalogs(self):
        self.assertEqual(available_languages(), {"en": "English", "es": "Español"})

    def test_new_catalog_is_picked_up_without_code_changes(self):
        with tempfile.TemporaryDirectory() as tmp:
            shutil.copy(TRANSLATIONS_DIR / "easykaraoke_es.qm", tmp)
            Path(tmp, "easykaraoke_fr.qm").write_bytes(b"")  # unreadable: named by code
            Path(tmp, "other_de.qm").write_bytes(b"")  # not an app catalog
            self.assertEqual(
                available_languages(Path(tmp)),
                {"en": "English", "es": "Español", "fr": "fr"},
            )

    def test_source_language_needs_no_catalog(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.assertEqual(list(available_languages(Path(tmp))), [SOURCE_LANGUAGE])

    def test_each_catalog_names_its_own_language(self):
        self.assertEqual(language_display_name("es"), "Español")
        self.assertEqual(language_display_name("en"), "English")


if __name__ == "__main__":
    unittest.main()
