"""Bundled karaoke fonts.

The app ships a short curated list of fonts in ``resources/fonts`` so that the
live preview (libass), the FFmpeg export and the Qt fallback overlay all render
the same typeface without depending on what is installed on the system.
"""

from __future__ import annotations

import logging
from pathlib import Path
from typing import List

logger = logging.getLogger(__name__)

DEFAULT_FONT_FAMILY = "Montserrat ExtraBold"

# Fonts with kana/kanji, for lyrics in Japanese script (all SIL OFL, chosen
# for karaoke: heavy strokes that stay legible with a thick outline).
DEFAULT_JAPANESE_FONT = "Noto Sans JP Black"
JAPANESE_FONTS: List[str] = [
    DEFAULT_JAPANESE_FONT,  # neutral heavy gothic, widest kanji coverage
    "Rounded Mplus 1c ExtraBold",  # rounded, friendly
    "Zen Maru Gothic Black",  # rounded, softer and wider
    "M PLUS 1p Black",  # geometric gothic, pairs well with Montserrat
    "BIZ UDPGothic Bold",  # universal-design gothic, most legible at a glance
    "Dela Gothic One",  # very heavy display face, high impact
]

# Family names exposed in the style panel (must exist in resources/fonts).
CURATED_FONTS: List[str] = [
    DEFAULT_FONT_FAMILY,
    "Nunito Black",
    *JAPANESE_FONTS,
]


def fonts_dir() -> Path:
    """Directory holding the bundled ``.ttf``/``.otf`` files."""
    project_root = Path(__file__).parent.parent.parent
    return project_root / "resources" / "fonts"


def font_files() -> List[Path]:
    """All bundled font files (sorted, may be empty)."""
    directory = fonts_dir()
    if not directory.is_dir():
        return []
    return sorted(
        p for p in directory.iterdir() if p.suffix.lower() in (".ttf", ".otf")
    )


def register_app_fonts() -> List[str]:
    """Register bundled fonts with Qt so widgets and the overlay can use them.

    Must be called after the ``QApplication`` exists. Returns the registered
    family names.
    """
    from PyQt6.QtGui import QFontDatabase

    families: List[str] = []
    for path in font_files():
        font_id = QFontDatabase.addApplicationFont(str(path))
        if font_id < 0:
            logger.warning("Could not register font: %s", path)
            continue
        families.extend(QFontDatabase.applicationFontFamilies(font_id))
    logger.debug("Registered app fonts: %s", families)
    return families
