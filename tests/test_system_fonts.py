"""System fonts offered after the bundled ones (Mincho, common Latin faces)."""

from pathlib import Path

import pytest

from src.utils import fonts
from src.utils.fonts import (
    CURATED_FONTS,
    JAPANESE_FONTS,
    LATIN_ONLY_FONTS,
    SYSTEM_JAPANESE_FONTS,
    SYSTEM_LATIN_FONTS,
    font_choices,
    japanese_font_choices,
)


@pytest.fixture
def fake_fonts_dir(tmp_path, monkeypatch):
    """A Windows fonts folder holding only the files the test creates."""
    monkeypatch.setattr(fonts, "_system_font_dirs", lambda: [tmp_path])
    fonts.installed_system_fonts.cache_clear()
    yield tmp_path
    fonts.installed_system_fonts.cache_clear()


def test_bundled_fonts_come_first_and_system_fonts_after(fake_fonts_dir):
    (fake_fonts_dir / "yumindb.ttf").write_bytes(b"")
    (fake_fonts_dir / "impact.ttf").write_bytes(b"")

    bundled, system = font_choices()
    assert bundled == CURATED_FONTS
    assert system == ["Impact", "Yu Mincho Demibold"]

    ja_bundled, ja_system = japanese_font_choices()
    assert ja_bundled == JAPANESE_FONTS
    assert ja_system == ["Yu Mincho Demibold"]  # no Latin fonts for Japanese


def test_missing_system_fonts_are_not_offered(fake_fonts_dir):
    assert font_choices()[1] == []
    assert japanese_font_choices()[1] == []


def test_both_faces_of_a_ttc_are_offered(fake_fonts_dir):
    (fake_fonts_dir / "msmincho.ttc").write_bytes(b"")
    assert japanese_font_choices()[1] == ["MS PMincho", "MS Mincho"]


def test_system_latin_fonts_use_the_japanese_font_for_kanji():
    assert {f.name for f in SYSTEM_LATIN_FONTS} <= LATIN_ONLY_FONTS
    assert not {f.name for f in SYSTEM_JAPANESE_FONTS} & LATIN_ONLY_FONTS


def test_every_japanese_font_shows_a_japanese_label():
    from src.utils.fonts import JAPANESE_DISPLAY_NAMES, font_display_name

    for name in [*JAPANESE_FONTS, *(f.name for f in SYSTEM_JAPANESE_FONTS)]:
        assert name in JAPANESE_DISPLAY_NAMES
    for font in SYSTEM_JAPANESE_FONTS:  # every system Japanese font is a Mincho
        assert "明朝" in font_display_name(font.name)
    assert font_display_name("Arial Bold") == "Arial Bold"


def test_combo_shows_the_label_but_stores_the_font_name():
    from PyQt6.QtWidgets import QApplication, QComboBox

    from src.ui.components.style_panel.style_form import _fill_font_combo

    app = QApplication.instance() or QApplication([])  # noqa: F841
    combo = QComboBox()
    _fill_font_combo(combo, "MS Mincho", [["Noto Sans JP Black"], ["MS Mincho"]])
    assert combo.currentText() == "MS Mincho  ·  ＭＳ 明朝"
    assert combo.currentData() == "MS Mincho"


def _installed(name):
    for spec, path in fonts.installed_system_fonts():
        if spec.name == name:
            return spec, path
    return None


@pytest.mark.parametrize("font", [*SYSTEM_LATIN_FONTS, *SYSTEM_JAPANESE_FONTS])
def test_offered_name_matches_the_file(font):
    """The ASS name must be a family or full name of that exact face."""
    path = fonts.system_font_path(font)
    if path is None:
        pytest.skip(f"{font.file} is not installed")
    from fontTools.ttLib import TTFont

    names = TTFont(str(path), lazy=True, fontNumber=font.index)["name"]
    candidates = {names.getDebugName(i) for i in (1, 4, 16)}
    assert font.name in candidates


def test_installed_mincho_is_measured_with_its_own_file():
    from src.core.text_measure import _estimate, text_width

    found = _installed("Yu Mincho Demibold") or _installed("MS PMincho")
    if found is None:
        pytest.skip("no Mincho font installed")
    spec, _ = found
    text = "静寂の中で"
    assert text_width(text, spec.name, 72) != pytest.approx(_estimate(text, 72))


def test_fonts_dirs_include_the_per_user_folder(monkeypatch):
    monkeypatch.setenv("WINDIR", r"C:\Windows")
    monkeypatch.setenv("LOCALAPPDATA", r"C:\Users\x\AppData\Local")
    assert fonts._system_font_dirs() == [
        Path(r"C:\Windows") / "Fonts",
        Path(r"C:\Users\x\AppData\Local") / "Microsoft" / "Windows" / "Fonts",
    ]
