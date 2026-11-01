"""User-facing copy for live ASS preview degradation (plan 2.3)."""

from __future__ import annotations

from PyQt6.QtCore import QCoreApplication

translate = QCoreApplication.translate


def ass_live_unavailable_title() -> str:
    return translate("AssLiveMessages", "Live ASS preview unavailable")


def ass_live_unavailable_body() -> str:
    return translate(
        "AssLiveMessages",
        "Native ASS rendering (libass) could not be loaded. "
        "The approximate on-screen overlay will be used instead. "
        "For a faithful preview, use Generate Preview, or check that "
        "libasslite is installed (see docs/procesos/ASS_LIVE_DEV.md)."
    )
