"""Stop child processes (FFmpeg, ffprobe, ...) from flashing console windows.

The installed app is a GUI executable with no console. On Windows, every
console program it launches (our own FFmpeg calls, but also third-party ones
such as ``whisperx.load_audio`` or pydub) then gets a brand-new console window
that pops up and closes. :func:`install` patches ``subprocess.Popen`` once so
every child is created with ``CREATE_NO_WINDOW`` unless the caller explicitly
asked for a console.

It is a no-op off Windows and when the app already runs inside a console
(development from a terminal), so child output keeps going to that terminal.
"""

from __future__ import annotations

import subprocess
import sys

CREATE_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000)
_CONSOLE_FLAGS = (
    getattr(subprocess, "CREATE_NEW_CONSOLE", 0x00000010)
    | getattr(subprocess, "DETACHED_PROCESS", 0x00000008)
    | CREATE_NO_WINDOW
)

_installed = False


def _has_console() -> bool:
    try:
        import ctypes

        return bool(ctypes.windll.kernel32.GetConsoleWindow())
    except (AttributeError, OSError):
        return True  # Unknown: leave subprocess behaviour untouched.


def apply_no_window(kwargs: dict) -> dict:
    """Add ``CREATE_NO_WINDOW`` unless the caller chose a console mode."""
    flags = kwargs.get("creationflags") or 0
    if not flags & _CONSOLE_FLAGS:
        kwargs["creationflags"] = flags | CREATE_NO_WINDOW
    return kwargs


def install(force: bool = False) -> bool:
    """Patch ``subprocess.Popen`` for the whole process. Returns True if applied."""
    global _installed
    if _installed:
        return True
    if sys.platform != "win32":
        return False
    if not force and _has_console():
        return False

    original_init = subprocess.Popen.__init__

    def __init__(self, *args, **kwargs):
        original_init(self, *args, **apply_no_window(kwargs))

    subprocess.Popen.__init__ = __init__  # type: ignore[method-assign]
    _installed = True
    return True
