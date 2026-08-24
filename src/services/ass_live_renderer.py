"""Contract for live ASS preview renderers (plan Fase 1.1 / 2.1).

Pure Python — no Qt widgets. Native libass imports live in
``libass_live_renderer`` and are selected via ``create_ass_live_renderer``.
"""

from __future__ import annotations

import logging
import os
from dataclasses import dataclass
from pathlib import Path
from typing import Literal, Optional, Protocol, runtime_checkable

logger = logging.getLogger(__name__)

AssLiveBackend = Literal["libass", "fake"]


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
        render_frame_rgba(w, h, ...)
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

    def render_frame_rgba(
        self,
        frame_width: int,
        frame_height: int,
        *,
        storage_size: tuple[int, int] = (1920, 1080),
        background: tuple[int, int, int, int] = (0, 0, 0, 0),
    ) -> bytes:
        """RGBA8888 packed buffer at current ``position_seconds``."""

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

    def render_frame_rgba(
        self,
        frame_width: int,
        frame_height: int,
        *,
        storage_size: tuple[int, int] = (1920, 1080),
        background: tuple[int, int, int, int] = (0, 0, 0, 0),
    ) -> bytes:
        self._ensure_alive()
        del storage_size  # unused in fake
        br, bg, bb, ba = background
        buf = bytearray(frame_width * frame_height * 4)
        for i in range(0, len(buf), 4):
            buf[i] = br
            buf[i + 1] = bg
            buf[i + 2] = bb
            buf[i + 3] = ba
        return bytes(buf)

    def shutdown(self) -> None:
        self._shutdown = True
        self.playing = False


@dataclass(frozen=True, slots=True)
class AssLiveRendererHandle:
    """Factory result: renderer instance + backend id."""

    renderer: AssLiveRenderer
    backend: AssLiveBackend


def create_ass_live_renderer(
    *,
    force_fake: bool = False,
    force_libass: bool = False,
) -> AssLiveRendererHandle:
    """Choose fake vs libasslite according to env and availability.

    Env:
      ``EASYKARAOKE_ASS_LIVE`` = ``fake`` | ``libass`` (optional override)
      ``LIBASSLITE_LIBRARY`` / ``LIBASSLITE_BUNDLE`` — see libasslite docs
    """
    env = (os.environ.get("EASYKARAOKE_ASS_LIVE") or "").strip().lower()
    if force_fake or env == "fake":
        logger.debug("create_ass_live_renderer → fake (forced/env)")
        return AssLiveRendererHandle(FakeAssLiveRenderer(), "fake")

    want_libass = force_libass or env in ("", "libass", "auto", "native")
    if want_libass:
        from src.services.libass_live_renderer import (
            AssLiveNativeUnavailable,
            LibassAssLiveRenderer,
            probe_libasslite,
        )

        try:
            ok, detail = probe_libasslite()
            if not ok:
                raise AssLiveNativeUnavailable(detail)
            renderer = LibassAssLiveRenderer()
            logger.debug("create_ass_live_renderer → libass (%s)", detail)
            return AssLiveRendererHandle(renderer, "libass")
        except AssLiveNativeUnavailable:
            if force_libass or env == "libass":
                raise
            logger.debug("libass unavailable; falling back to fake", exc_info=True)
        except Exception as exc:  # noqa: BLE001
            if force_libass or env == "libass":
                raise AssLiveNativeUnavailable(str(exc)) from exc
            logger.debug("libass factory fallback: %s", exc)

    logger.debug("create_ass_live_renderer → fake (fallback)")
    return AssLiveRendererHandle(FakeAssLiveRenderer(), "fake")


__all__ = [
    "AssLiveAssError",
    "AssLiveBackend",
    "AssLiveError",
    "AssLiveMediaError",
    "AssLiveRenderer",
    "AssLiveRendererHandle",
    "AssLiveShutdownError",
    "FakeAssLiveRenderer",
    "VideoRect",
    "create_ass_live_renderer",
]
