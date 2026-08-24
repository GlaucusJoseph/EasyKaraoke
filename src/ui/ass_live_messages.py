"""User-facing copy for live ASS preview degradation (plan 2.3)."""

from __future__ import annotations

from typing import Callable


def ass_live_unavailable_title(tr: Callable[[str], str]) -> str:
    return tr("Live ASS preview unavailable")


def ass_live_unavailable_body(tr: Callable[[str], str]) -> str:
    return tr(
        "Native ASS rendering (libass) could not be loaded. "
        "The approximate on-screen overlay will be used instead. "
        "For a faithful preview, use Generate Preview, or check that "
        "libasslite is installed (see docs/procesos/ASS_LIVE_DEV.md)."
    )
