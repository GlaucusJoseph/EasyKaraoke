"""Measure rendered text width the way libass sizes fonts.

ASS font size is the font's line height (libass, like VSFilter, uses the
OS/2 ``usWinAscent + usWinDescent`` as the "real dimension"), not its em size,
so the em size in pixels is ``size * unitsPerEm / (winAscent + winDescent)``.
Widths are measured with Pillow on the bundled font files and on the offered
system fonts that are installed; other fonts fall back to a per-character
estimate.
"""

from __future__ import annotations

import logging
import unicodedata
from functools import lru_cache
from pathlib import Path
from typing import Dict, Optional, Tuple

logger = logging.getLogger(__name__)

# (file, face index in a .ttc, em-per-ASS-size factor, descent share).
_FontInfo = Tuple[Path, int, float, float]


def _metrics(font) -> Tuple[float, float]:
    upem = font["head"].unitsPerEm
    os2 = font["OS/2"]
    height = os2.usWinAscent + os2.usWinDescent
    factor = upem / height if height else 1.0
    descent_share = os2.usWinDescent / height if height else 0.2
    return factor, descent_share


@lru_cache(maxsize=1)
def _bundled_fonts() -> Dict[str, _FontInfo]:
    """Lowercase family / full names of the bundled fonts → font info."""
    from src.utils.fonts import font_files

    mapping: Dict[str, _FontInfo] = {}
    try:
        from fontTools.ttLib import TTFont
    except ImportError:
        return mapping
    for path in font_files():
        try:
            font = TTFont(str(path), lazy=True)
            factor, descent_share = _metrics(font)
            names = font["name"]
            candidates = set()
            for name_id in (1, 4, 16):
                record = names.getDebugName(name_id)
                if record:
                    candidates.add(record)
            family = names.getDebugName(16) or names.getDebugName(1)
            sub = names.getDebugName(17) or names.getDebugName(2)
            if family and sub:
                candidates.add(f"{family} {sub}")
            for name in candidates:
                mapping[name.lower()] = (path, 0, factor, descent_share)
        except Exception as exc:  # noqa: BLE001
            logger.debug("Could not read font %s: %s", path, exc)
    return mapping


@lru_cache(maxsize=1)
def _known_fonts() -> Dict[str, _FontInfo]:
    """Bundled fonts plus the installed system fonts the app offers.

    System fonts are keyed only by their offered ASS name: their family
    names are shared by several weights (e.g. every "Yu Mincho" file).
    """
    from src.utils.fonts import installed_system_fonts

    mapping = dict(_bundled_fonts())
    try:
        from fontTools.ttLib import TTFont
    except ImportError:
        return mapping
    for spec, path in installed_system_fonts():
        try:
            font = TTFont(str(path), lazy=True, fontNumber=spec.index)
            factor, descent_share = _metrics(font)
            mapping.setdefault(spec.name.lower(), (path, spec.index, factor, descent_share))
        except Exception as exc:  # noqa: BLE001
            logger.debug("Could not read font %s: %s", path, exc)
    return mapping


@lru_cache(maxsize=64)
def _pil_font(path: str, em_px: float, index: int = 0):
    from PIL import ImageFont

    return ImageFont.truetype(path, size=em_px, index=index)


def _estimate(text: str, size: float) -> float:
    width = 0.0
    for char in text:
        wide = unicodedata.east_asian_width(char) in ("W", "F")
        width += size * (0.82 if wide else 0.5)
    return width


def text_width(text: str, family: Optional[str], size: float) -> float:
    """Advance width in ASS pixels of ``text`` in ``family`` at ASS ``size``."""
    if not text:
        return 0.0
    found = _known_fonts().get((family or "").lower())
    if found is None:
        return _estimate(text, size)
    path, index, factor, _ = found
    try:
        return float(_pil_font(str(path), round(size * factor, 2), index).getlength(text))
    except Exception as exc:  # noqa: BLE001
        logger.debug("Measuring with %s failed: %s", path, exc)
        return _estimate(text, size)


def text_ink(text: str, family: Optional[str], size: float) -> Tuple[float, float]:
    """Vertical extent ``(top, bottom)`` of the glyph ink of ``text``,
    relative to the centre of its line box (where ``\\an5\\pos`` puts it).

    The line box is ``size`` tall (win ascent + descent) with the baseline at
    ``size * (1/2 - descent_share)`` below the centre.
    """
    found = _known_fonts().get((family or "").lower())
    if found is None or not text.strip():
        return (-0.35 * size, 0.3 * size)
    path, index, factor, descent_share = found
    baseline = size * (0.5 - descent_share)
    try:
        font = _pil_font(str(path), round(size * factor, 2), index)
        _, top, _, bottom = font.getbbox(text, anchor="ls")
    except Exception as exc:  # noqa: BLE001
        logger.debug("Measuring ink with %s failed: %s", path, exc)
        return (-0.35 * size, 0.3 * size)
    return (baseline + top, baseline + bottom)


@lru_cache(maxsize=32)
def kanji_size_factor(family: str, reference: str) -> float:
    """Size multiplier that makes ``family``'s kanji as tall as ``reference``'s.

    Fonts map the same ASS size to very different glyph sizes (their line
    boxes differ), so switching the Japanese font would also resize the text.
    """
    sample = "漢字静寂"
    top, bottom = text_ink(sample, family, 100.0)
    ref_top, ref_bottom = text_ink(sample, reference, 100.0)
    height, ref_height = bottom - top, ref_bottom - ref_top
    if height <= 0 or ref_height <= 0:
        return 1.0
    return ref_height / height


__all__ = ["kanji_size_factor", "text_ink", "text_width"]
