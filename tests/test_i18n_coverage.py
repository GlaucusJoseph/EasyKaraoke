"""Every visible UI string goes through tr() and both catalogs are complete (U6)."""

import xml.etree.ElementTree as ET
from pathlib import Path

from build_tools.i18n_check import ROOT, scan


def test_no_untranslated_ui_literals():
    found = [
        f"{path.relative_to(ROOT)}:{line}: {text}"
        for path in sorted((ROOT / "src").rglob("*.py"))
        for line, text in scan(path)
    ]
    assert found == []


def test_both_catalogs_are_fully_translated():
    for lang in ("en", "es"):
        tree = ET.parse(Path(ROOT) / "resources" / "translations" / f"easykaraoke_{lang}.ts")
        unfinished = [
            message.find("source").text
            for message in tree.getroot().iter("message")
            if message.find("translation").get("type") == "unfinished"
            or not (message.find("translation").text or "").strip()
        ]
        assert unfinished == [], (lang, unfinished[:5])
