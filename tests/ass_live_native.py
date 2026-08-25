"""Optional native libass helpers for tests (plan 5.2).

CI without DLL/wheels must skip cleanly — never list nodeids in
``ci_known_failures.txt`` for missing natives.
"""

from __future__ import annotations

import unittest

import pytest

from src.services.ass_live_renderer import AssLiveRendererHandle, create_ass_live_renderer
from src.services.libass_live_renderer import AssLiveNativeUnavailable, probe_libasslite

# Pytest marker registered in pyproject.toml [tool.pytest.ini_options].
ass_live = pytest.mark.ass_live


def require_ass_live_native() -> None:
    """Skip when libasslite import or probe fails (Linux CI without native OK)."""
    try:
        import libasslite  # noqa: F401
    except ImportError as exc:
        raise unittest.SkipTest(f"libasslite not installed: {exc}") from exc
    try:
        import libasslite_bundle  # noqa: F401
    except ImportError as exc:
        raise unittest.SkipTest(f"libasslite_bundle not installed: {exc}") from exc

    ok, detail = probe_libasslite()
    if not ok:
        raise unittest.SkipTest(f"libass native probe failed: {detail}")


def create_or_skip_ass_live_native() -> AssLiveRendererHandle:
    """``force_libass=True`` factory, or skip if native stack cannot start."""
    require_ass_live_native()
    try:
        handle = create_ass_live_renderer(force_libass=True)
    except AssLiveNativeUnavailable as exc:
        raise unittest.SkipTest(f"libass native unavailable: {exc}") from exc
    if handle.backend != "libass":
        raise unittest.SkipTest(f"expected libass backend, got {handle.backend!r}")
    return handle
