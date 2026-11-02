"""Bundled karaoke fonts.

The app ships a short curated list of fonts in ``resources/fonts`` so that the
live preview (libass), the FFmpeg export and the Qt fallback overlay all render
the same typeface without depending on what is installed on the system.

A few common Windows fonts (Mincho for Japanese, popular Latin faces) are also
offered, after the bundled ones and only when they are installed.
"""

from __future__ import annotations

import logging
import os
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import List, Optional, Sequence, Tuple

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


@dataclass(frozen=True)
class SystemFont:
    """A Windows font offered after the bundled ones (only when installed).

    ``name`` is what goes in the ASS style: a family or full name that libass
    resolves through DirectWrite (styles are written with Bold=0, so heavy
    faces are named by their full name). ``qt_family``/``qt_weight`` select the
    same face in Qt widgets.
    """

    name: str
    file: str  # file name in the Windows fonts folder
    index: int  # face index inside a .ttc collection
    qt_family: str
    qt_weight: int


# Common Windows fonts in their heaviest weight (no kana/kanji).
SYSTEM_LATIN_FONTS: Tuple[SystemFont, ...] = (
    SystemFont("Arial Bold", "arialbd.ttf", 0, "Arial", 700),
    SystemFont("Verdana Bold", "verdanab.ttf", 0, "Verdana", 700),
    SystemFont("Segoe UI Black", "seguibl.ttf", 0, "Segoe UI", 900),
    SystemFont("Impact", "impact.ttf", 0, "Impact", 400),
)

# Mincho (明朝, serif) faces that ship with Windows (some come with the
# "Japanese Supplemental Fonts" optional feature). Heaviest first.
SYSTEM_JAPANESE_FONTS: Tuple[SystemFont, ...] = (
    SystemFont("Yu Mincho Demibold", "yumindb.ttf", 0, "Yu Mincho", 600),
    SystemFont("Yu Mincho", "yumin.ttf", 0, "Yu Mincho", 400),
    SystemFont("Yu Mincho Light", "yuminl.ttf", 0, "Yu Mincho", 300),
    SystemFont("BIZ UDPMincho Medium", "BIZ-UDMinchoM.ttc", 1, "BIZ UDPMincho", 500),
    SystemFont("BIZ UDMincho Medium", "BIZ-UDMinchoM.ttc", 0, "BIZ UDMincho", 500),
    SystemFont("MS PMincho", "msmincho.ttc", 1, "MS PMincho", 400),
    SystemFont("MS Mincho", "msmincho.ttc", 0, "MS Mincho", 400),
)

# Japanese label shown next to each Japanese font in the lists: its
# Japanese name from the font's name table, or its style (ゴシック = gothic /
# sans, 丸ゴシック = rounded gothic, 明朝 = Mincho / serif) when the font has
# no Japanese name.
JAPANESE_DISPLAY_NAMES = {
    "Noto Sans JP Black": "ゴシック",
    "Rounded Mplus 1c ExtraBold": "丸ゴシック",
    "Zen Maru Gothic Black": "丸ゴシック",
    "M PLUS 1p Black": "ゴシック",
    "BIZ UDPGothic Bold": "BIZ UDPゴシック Bold",
    "Dela Gothic One": "ゴシック",
    "Yu Mincho Demibold": "游明朝 Demibold",
    "Yu Mincho": "游明朝",
    "Yu Mincho Light": "游明朝 Light",
    "BIZ UDPMincho Medium": "BIZ UDP明朝 Medium",
    "BIZ UDMincho Medium": "BIZ UD明朝 Medium",
    "MS PMincho": "ＭＳ Ｐ明朝",
    "MS Mincho": "ＭＳ 明朝",
}


def font_display_name(name: str) -> str:
    """List label of a font: its name plus the Japanese label, if any."""
    label = JAPANESE_DISPLAY_NAMES.get(name)
    return f"{name}  ·  {label}" if label else name


# Fonts without kana/kanji: Japanese text in them uses the Japanese font.
LATIN_ONLY_FONTS = frozenset(
    {DEFAULT_FONT_FAMILY, "Nunito Black", *(f.name for f in SYSTEM_LATIN_FONTS)}
)


def _system_font_dirs() -> List[Path]:
    dirs = [Path(os.environ.get("WINDIR", r"C:\Windows")) / "Fonts"]
    local = os.environ.get("LOCALAPPDATA")
    if local:  # fonts installed "for this user only"
        dirs.append(Path(local) / "Microsoft" / "Windows" / "Fonts")
    return dirs


def system_font_path(font: SystemFont) -> Optional[Path]:
    """File of ``font`` on this PC, or ``None`` when it is not installed."""
    for directory in _system_font_dirs():
        path = directory / font.file
        if path.is_file():
            return path
    return None


@lru_cache(maxsize=1)
def installed_system_fonts() -> Tuple[Tuple[SystemFont, Path], ...]:
    """Offered system fonts present on this PC, with their files."""
    found = []
    for font in (*SYSTEM_LATIN_FONTS, *SYSTEM_JAPANESE_FONTS):
        path = system_font_path(font)
        if path is not None:
            found.append((font, path))
    return tuple(found)


def _installed_names(fonts: Sequence[SystemFont]) -> List[str]:
    installed = {font.name for font, _ in installed_system_fonts()}
    return [font.name for font in fonts if font.name in installed]


def font_choices() -> List[List[str]]:
    """Groups for the main font list: bundled fonts (recommended) first,
    then installed system fonts."""
    system = _installed_names(SYSTEM_LATIN_FONTS) + _installed_names(SYSTEM_JAPANESE_FONTS)
    return [list(CURATED_FONTS), system]


def japanese_font_choices() -> List[List[str]]:
    """Groups for the Japanese font list: bundled, then system Mincho."""
    return [list(JAPANESE_FONTS), _installed_names(SYSTEM_JAPANESE_FONTS)]


def qfont_for(name: str):
    """``QFont`` showing the face libass uses for the ASS font ``name``."""
    from PyQt6.QtGui import QFont

    for font in (*SYSTEM_LATIN_FONTS, *SYSTEM_JAPANESE_FONTS):
        if font.name == name:
            qfont = QFont(font.qt_family)
            qfont.setWeight(QFont.Weight(font.qt_weight))
            return qfont
    return QFont(name)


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
