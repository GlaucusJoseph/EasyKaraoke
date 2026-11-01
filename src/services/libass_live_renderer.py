"""libasslite-backed AssLiveRenderer (plan 2.1).

Native imports are isolated: missing DLLs / packages raise
``AssLiveNativeUnavailable`` from the factory, never at module import of
``ass_live_renderer``.
"""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Any, Optional

from src.services.ass_live_renderer import (
    AssLiveAssError,
    AssLiveError,
    AssLiveMediaError,
    AssLiveShutdownError,
    VideoRect,
)
from src.utils.ass_compose import compose_layers_rgba
from src.utils.ass_playres import ASS_PLAYRES_SIZE
from src.utils.fonts import fonts_dir

logger = logging.getLogger(__name__)

# PlayRes used by SubtitleGenerator / FFmpeg ass filter.
DEFAULT_STORAGE_SIZE = ASS_PLAYRES_SIZE


class AssLiveNativeUnavailable(AssLiveError):
    """libasslite (or its DLL bundle) is not available."""


def probe_libasslite() -> tuple[bool, str]:
    """Return ``(ok, detail)`` without constructing a renderer."""
    try:
        import libasslite  # noqa: F401
    except ImportError as exc:
        return False, f"import libasslite failed: {exc}"
    try:
        import libasslite_bundle

        path = libasslite_bundle.library_path()
        return True, f"libasslite + bundle library={path}"
    except Exception as exc:  # noqa: BLE001 — probe must not crash
        # Wrapper alone may still work with system/vcpkg DLL via LIBASSLITE_LIBRARY.
        return True, f"libasslite import OK; bundle probe: {exc}"


class LibassAssLiveRenderer:
    """ASS soft-subs via libasslite; clock is software (UI syncs QMediaPlayer)."""

    def __init__(self, *, libasslite_module: Any | None = None) -> None:
        if libasslite_module is None:
            try:
                import libasslite as libasslite_module
            except ImportError as exc:
                raise AssLiveNativeUnavailable(
                    "libasslite is not installed"
                ) from exc
            try:
                import libasslite_bundle

                # Activate DLL search path on Windows before AssRenderer.
                libasslite_bundle.library_path()
            except Exception as exc:  # noqa: BLE001
                logger.debug("libasslite_bundle.library_path probe: %s", exc)

        self._libasslite = libasslite_module
        self.media_path: Optional[Path] = None
        self.ass_path: Optional[Path] = None
        self.playing: bool = False
        self.position_seconds: float = 0.0
        self.video_rect: Optional[VideoRect] = None
        self.reload_count: int = 0
        self.load_ass_count: int = 0
        self._shutdown: bool = False
        self._native: Any | None = None

    def _ensure_alive(self) -> None:
        if self._shutdown:
            raise AssLiveShutdownError("renderer already shut down")

    def _build_native(self, ass_bytes: bytes) -> Any:
        directory = fonts_dir()
        if directory.is_dir():
            try:
                return self._libasslite.AssRenderer(
                    ass_bytes, fonts_dir=str(directory)
                )
            except TypeError:
                logger.debug("AssRenderer has no fonts_dir; using system fonts")
        try:
            return self._libasslite.AssRenderer(ass_bytes)
        except TypeError:
            return self._libasslite.AssRenderer(ass_bytes=ass_bytes)

    def _apply_document(self, ass_bytes: bytes) -> None:
        """Swap the document in place, or build the native renderer once.

        Rebuilding ``AssRenderer`` re-inits libass, rescans the font directory,
        re-creates the DirectWrite provider and drops the glyph cache — on every
        edit/drag refresh. ``set_document`` keeps all of that.
        """
        native = self._native
        if native is not None and hasattr(native, "set_document"):
            try:
                native.set_document(ass_bytes)
                return
            except Exception as exc:  # noqa: BLE001 — fall back to a rebuild
                logger.debug("set_document failed, rebuilding renderer: %s", exc)
        self._close_native()
        self._native = self._build_native(ass_bytes)

    def _close_native(self) -> None:
        native, self._native = self._native, None
        if native is None:
            return
        close = getattr(native, "close", None)
        if callable(close):
            try:
                close()
            except Exception as exc:  # noqa: BLE001
                logger.debug("AssRenderer.close: %s", exc)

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
        try:
            self._apply_document(p.read_bytes())
        except Exception as exc:  # noqa: BLE001
            self._close_native()
            raise AssLiveAssError(f"failed to load ASS: {p}: {exc}") from exc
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
            self._close_native()
            raise AssLiveAssError(f"ASS not found: {self.ass_path}")
        try:
            self._apply_document(self.ass_path.read_bytes())
        except Exception as exc:  # noqa: BLE001
            self._close_native()
            raise AssLiveAssError(
                f"failed to reload ASS: {self.ass_path}: {exc}"
            ) from exc
        self.reload_count += 1

    def set_video_rect(self, rect: VideoRect) -> None:
        self._ensure_alive()
        self.video_rect = rect

    def render_frame_rgba(
        self,
        frame_width: int,
        frame_height: int,
        *,
        storage_size: tuple[int, int] = DEFAULT_STORAGE_SIZE,
        background: tuple[int, int, int, int] = (0, 0, 0, 0),
    ) -> bytes:
        """Render ASS at ``position_seconds`` into an RGBA8888 buffer."""
        self._ensure_alive()
        if self._native is None:
            return bytes(
                compose_layers_rgba(
                    frame_width, frame_height, (), background=background
                )
            )
        ts_ms = int(self.position_seconds * 1000.0)
        result = self._native.render(
            timestamp_ms=ts_ms,
            frame_size=(frame_width, frame_height),
            storage_size=storage_size,
        )
        layers = getattr(result, "layers", ()) or ()
        return bytes(
            compose_layers_rgba(
                frame_width, frame_height, layers, background=background
            )
        )

    def shutdown(self) -> None:
        self._shutdown = True
        self.playing = False
        self._close_native()
