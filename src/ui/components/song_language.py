"""Song language selector (project setting): which Auto-Sync models are used."""

from __future__ import annotations

from PyQt6.QtWidgets import QComboBox

from src.core.alignment.karaoke_language import (
    SONG_LANGUAGE_AUTO,
    SONG_LANGUAGE_JA,
    SONG_LANGUAGE_MULTI,
    normalize_song_language,
)


class SongLanguageCombo(QComboBox):
    """Automatic / Japanese (with English) / Multilingual (other languages)."""

    def __init__(self, parent=None):
        super().__init__(parent)
        for value in (SONG_LANGUAGE_AUTO, SONG_LANGUAGE_JA, SONG_LANGUAGE_MULTI):
            self.addItem("", value)
        self.retranslate()

    def retranslate(self) -> None:
        for index, text in enumerate(
            (
                self.tr("Automatic (recommended)"),
                self.tr("Japanese (with English)"),
                self.tr("Multilingual (other languages)"),
            )
        ):
            self.setItemText(index, text)
        self.setToolTip(
            self.tr(
                "Which Auto-Sync models this song uses.\n"
                "Automatic: reads the lyrics; Japanese lyrics use the Japanese models, "
                "any other language the multilingual model.\n"
                "Japanese (with English): Japanese songs, also with lines in English.\n"
                "Multilingual: Spanish, English, German, French... and mixes of them; "
                "the language is detected from the lyrics."
            )
        )

    def value(self) -> str:
        return normalize_song_language(self.currentData())

    def set_value(self, value: object) -> None:
        self.setCurrentIndex(max(0, self.findData(normalize_song_language(value))))
