"""Pure script detection for lyric text (Ring A).

Categorizes Unicode character distributions into dominant writing scripts:
latin (including accented and romaji macrons), kana (Japanese), cjk,
cyrillic, hangul, greek, and arabic.
Pure module: no torch, whisperx, or external heavy dependencies.
"""

from __future__ import annotations


def detect_script(text: str) -> str:
    """Detect the dominant writing script in lyric text.

    Returns one of: ``"latin"``, ``"kana"``, ``"cyrillic"``, ``"cjk"``,
    ``"hangul"``, ``"greek"``, ``"arabic"``.
    Defaults to ``"latin"`` if text is empty or contains only symbols/numbers.
    """
    counts = {
        "latin": 0,
        "kana": 0,
        "cjk": 0,
        "cyrillic": 0,
        "hangul": 0,
        "greek": 0,
        "arabic": 0,
    }

    for char in text or "":
        cp = ord(char)
        # Latin: Basic Latin, Latin-1 Supplement, Latin Extended-A, B, Additional
        if (
            (0x0041 <= cp <= 0x005A)
            or (0x0061 <= cp <= 0x007A)
            or (0x00C0 <= cp <= 0x024F)
            or (0x1E00 <= cp <= 0x1EFF)
        ):
            counts["latin"] += 1
        elif (
            (0x3040 <= cp <= 0x309F)
            or (0x30A0 <= cp <= 0x30FF)
            or (0x31F0 <= cp <= 0x31FF)
        ):
            counts["kana"] += 1
        elif (
            (0x4E00 <= cp <= 0x9FFF)
            or (0x3400 <= cp <= 0x4DBF)
            or (0xF900 <= cp <= 0xFAFF)
        ):
            counts["cjk"] += 1
        elif (0x0400 <= cp <= 0x04FF) or (0x0500 <= cp <= 0x052F):
            counts["cyrillic"] += 1
        elif (
            (0xAC00 <= cp <= 0xD7AF)
            or (0x1100 <= cp <= 0x11FF)
            or (0x3130 <= cp <= 0x318F)
        ):
            counts["hangul"] += 1
        elif 0x0370 <= cp <= 0x03FF:
            counts["greek"] += 1
        elif (0x0600 <= cp <= 0x06FF) or (0x0750 <= cp <= 0x077F):
            counts["arabic"] += 1

    # If kana is present alongside CJK (Kanji), it's Japanese text -> kana
    if counts["kana"] > 0 and (counts["kana"] + counts["cjk"] >= counts["latin"]):
        return "kana"

    max_count = 0
    best_script = "latin"
    for script, count in counts.items():
        if count > max_count:
            max_count = count
            best_script = script

    return best_script
