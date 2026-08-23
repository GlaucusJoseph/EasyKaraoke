"""Tests for UI translation language list."""

import unittest

from src.utils.translator import TranslationManager


class TestSupportedLanguages(unittest.TestCase):
    def test_only_es_and_en(self):
        langs = TranslationManager.SUPPORTED_LANGUAGES
        self.assertEqual(set(langs.keys()), {"es", "en"})
        self.assertNotIn("fr", langs)
        self.assertNotIn("de", langs)

    def test_get_available_languages_matches(self):
        # No QApplication needed — static dict copy
        self.assertEqual(
            TranslationManager.SUPPORTED_LANGUAGES,
            {"es": "Español", "en": "English"},
        )


if __name__ == "__main__":
    unittest.main()
