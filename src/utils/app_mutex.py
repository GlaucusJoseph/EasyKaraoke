"""Named Windows mutex held while EasyKaraoke runs.

The installer (Inno Setup ``AppMutex``) and the launcher's updater check it so
they never replace files of a running app. Keep the name in sync with
``build_tools/installer_windows.iss`` and ``EasyKaraokeLauncher.cs``.
"""

from __future__ import annotations

import sys

APP_MUTEX_NAME = "EasyKaraokeRunningMutex"

_handle = None


def hold_app_mutex() -> None:
    """Create the mutex for the life of the process (no-op off Windows)."""
    global _handle
    if sys.platform != "win32" or _handle is not None:
        return
    try:
        import ctypes

        _handle = ctypes.windll.kernel32.CreateMutexW(None, False, APP_MUTEX_NAME)
    except Exception:  # noqa: BLE001 — never block startup over this
        _handle = None
