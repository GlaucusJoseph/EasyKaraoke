"""Contract for live ASS preview renderers (plan Fase 1.1).

Pure Python — no Qt widgets, no native libass imports here.
Real adapters land in Fase 2 behind this Protocol.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Optional, Protocol, runtime_checkable


@dataclass(frozen=True, slots=True)
class VideoRect:
    """Display rectangle for video + ASS alignment (pilar B)."""

    x: int
    y: int
    width: int
    height: int


class AssLiveError(Exception):
    """Base error for live ASS renderer operations."""


class AssLiveMediaError(AssLiveError):
    """Media path missing or unreadable."""


class AssLiveAssError(AssLiveError):
    """ASS path missing or failed to load."""


class AssLiveShutdownError(AssLiveError):
    """Operation after ``shutdown()``."""


@runtime_checkable
class AssLiveRenderer(Protocol):
    """Minimal port for soft-subs ASS in the preview clock.

    Methods (stable for Fase 2 adapters)::

        load_media(path)
        load_ass(path) / set_ass_path(path)
        play() / pause() / seek(seconds)
        reload_ass()
        set_video_rect(rect)
        shutdown()
    """

    def load_media(self, path: str | Path) -> None:
        """Bind media for playback; raise ``AssLiveMediaError`` if missing."""

    def load_ass(self, path: str | Path) -> None:
        """Load ASS from disk; raise ``AssLiveAssError`` if missing."""

    def set_ass_path(self, path: str | Path) -> None:
        """Alias of ``load_ass`` (path-only API preferred by some callers)."""

    def play(self) -> None:
        """Start or resume playback."""

    def pause(self) -> None:
        """Pause playback."""

    def seek(self, seconds: float) -> None:
        """Seek to ``seconds`` (non-negative)."""

    def reload_ass(self) -> None:
        """Re-read the current ASS path after regeneration on disk."""

    def set_video_rect(self, rect: VideoRect) -> None:
        """Update letterboxed display rect (video + ASS share this)."""

    def shutdown(self) -> None:
        """Release native resources; further calls raise ``AssLiveShutdownError``."""


class FakeAssLiveRenderer:
    """In-memory fake for unit tests (no native deps)."""

    def __init__(self) -> None:
        self.media_path: Optional[Path] = None
        self.ass_path: Optional[Path] = None
        self.playing: bool = False
        self.position_seconds: float = 0.0
        self.video_rect: Optional[VideoRect] = None
        self.reload_count: int = 0
        self.load_ass_count: int = 0
        self._shutdown: bool = False

    def _ensure_alive(self) -> None:
        if self._shutdown:
            raise AssLiveShutdownError("renderer already shut down")

    def load_media(self, path: str | Path) -> None:
        self._ensure_alive()
        p = Path(path)
        if not p.is_file():
            raise AssLiveMediaError(f"media not found: {p}")
        self.media_path = p

    def load_ass(self, path: str | Path) -> None:
        self._ensure_alive()
        p = Path(path)
        if not p.is_file():
            raise AssLiveAssError(f"ASS not found: {p}")
        self.ass_path = p
        self.load_ass_count += 1

    def set_ass_path(self, path: str | Path) -> None:
        self.load_ass(path)

    def play(self) -> None:
        self._ensure_alive()
        self.playing = True

    def pause(self) -> None:
        self._ensure_alive()
        self.playing = False

    def seek(self, seconds: float) -> None:
        self._ensure_alive()
        self.position_seconds = max(0.0, float(seconds))

    def reload_ass(self) -> None:
        self._ensure_alive()
        if self.ass_path is None:
            raise AssLiveAssError("reload_ass without loaded ASS path")
        if not self.ass_path.is_file():
            raise AssLiveAssError(f"ASS not found: {self.ass_path}")
        self.reload_count += 1

    def set_video_rect(self, rect: VideoRect) -> None:
        self._ensure_alive()
        self.video_rect = rect

    def shutdown(self) -> None:
        self._shutdown = True
        self.playing = False


__all__ = [
    "AssLiveAssError",
    "AssLiveError",
    "AssLiveMediaError",
    "AssLiveRenderer",
    "AssLiveShutdownError",
    "FakeAssLiveRenderer",
    "VideoRect",
]
