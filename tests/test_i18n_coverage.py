"""Every visible UI string goes through tr() and both catalogs are complete (U6)."""

import xml.etree.ElementTree as ET
from pathlib import Path

from PyQt6.lupdate import lupdate

from build_tools.i18n_check import (
    ROOT,
    scan,
    scan_tr_misuse,
    scan_untranslatable_errors,
    user_facing_error_classes,
)

TRANSLATIONS = Path(ROOT) / "resources" / "translations"


def _catalog_keys(path: Path) -> set[tuple[str, str]]:
    return {
        (context.find("name").text, message.find("source").text)
        for context in ET.parse(path).getroot().iter("context")
        for message in context.iter("message")
    }


def test_no_untranslated_ui_literals():
    found = [
        f"{path.relative_to(ROOT)}:{line}: {text}"
        for path in sorted((ROOT / "src").rglob("*.py"))
        for line, text in scan(path)
    ]
    assert found == []


def test_no_tr_calls_that_cannot_translate():
    found = [
        f"{path.relative_to(ROOT)}:{line}: {text}"
        for path in sorted((ROOT / "src").rglob("*.py"))
        for line, text in scan_tr_misuse(path)
    ]
    assert found == []


def test_user_facing_errors_use_translatable_templates():
    classes = user_facing_error_classes()
    found = [
        f"{path.relative_to(ROOT)}:{line}: {text}"
        for path in sorted((ROOT / "src").rglob("*.py"))
        for line, text in scan_untranslatable_errors(path, classes)
    ]
    assert found == []


def test_catalogs_contain_every_source_string(tmp_path):
    """Strings in the code but missing from a catalog (wrong context, never
    extracted) always show in their source language."""
    fresh = tmp_path / "fresh.ts"
    lupdate([str(Path(ROOT) / "src")], [str(fresh)], no_summary=True)
    expected = _catalog_keys(fresh)
    for lang in ("en", "es"):
        missing = expected - _catalog_keys(TRANSLATIONS / f"easykaraoke_{lang}.ts")
        assert missing == set(), (lang, sorted(missing)[:5])


def test_both_catalogs_are_fully_translated():
    for lang in ("en", "es"):
        tree = ET.parse(TRANSLATIONS / f"easykaraoke_{lang}.ts")
        unfinished = [
            message.find("source").text
            for message in tree.getroot().iter("message")
            if message.find("translation").get("type") == "unfinished"
            or not (message.find("translation").text or "").strip()
        ]
        assert unfinished == [], (lang, unfinished[:5])
