"""Single source of truth for playback transport (plan 1.1).

The preview owns the media player. Other widgets use this coordinator to
control playback and observe the shared position and duration signals.
"""

from __future__ import annotations

from typing import Any

from PyQt6.QtCore import QObject, pyqtSignal
from PyQt6.QtMultimedia import QMediaPlayer


class PlaybackCoordinator(QObject):
    """Coordinate playback through the application's preview widget."""

    position_changed = pyqtSignal(float)
    duration_changed = pyqtSignal(float)
    playing_changed = pyqtSignal(bool)

    def __init__(self, preview: Any, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._preview = preview
        self._position = 0.0
        self._duration = float(getattr(preview, "duration", 0.0) or 0.0)
        self._rate = float(getattr(preview, "_playback_speed", 1.0) or 1.0)

        preview.position_changed.connect(self._on_position_changed)
        preview.duration_changed.connect(self._on_duration_changed)

    def _on_position_changed(self, position: float) -> None:
        self._position = float(position)
        self.position_changed.emit(self._position)

    def _on_duration_changed(self, duration: float) -> None:
        self._duration = max(0.0, float(duration))
        self.duration_changed.emit(self._duration)

    def _media_player(self) -> Any:
        return getattr(self._preview, "media_player", None)

    def _call_preview(self, method_name: str) -> None:
        method = getattr(self._preview, method_name, None)
        if callable(method):
            method()
            return

        player = self._media_player()
        player_method = getattr(player, method_name, None)
        if callable(player_method):
            player_method()

    def play(self) -> None:
        """Start playback when the preview has a usable media player."""
        if self._media_player() is None:
            return
        self._call_preview("play")
        self.playing_changed.emit(True)

    def pause(self) -> None:
        """Pause playback when the preview has a usable media player."""
        if self._media_player() is None:
            return
        self._call_preview("pause")
        self.playing_changed.emit(False)

    def toggle(self) -> None:
        """Toggle between playback and pause."""
        if self.is_playing():
            self.pause()
        else:
            self.play()

    def stop(self) -> None:
        """Stop playback and publish the stopped state."""
        if self._media_player() is None:
            return
        self._call_preview("stop")
        self._position = 0.0
        self.playing_changed.emit(False)

    def seek(self, seconds: float) -> None:
        """Seek to a clamped position, ignoring requests without media."""
        if not self.has_media() or self._media_player() is None:
            return

        position = max(0.0, float(seconds))
        if self._duration > 0:
            position = min(position, self._duration)
        self._preview.set_position(position)
        self._position = position

    def position(self) -> float:
        """Return the latest position emitted by the preview."""
        return self._position

    def duration(self) -> float:
        """Return the latest duration emitted by the preview."""
        return self._duration

    def is_playing(self) -> bool:
        """Return whether the preview's media player is currently playing."""
        player = self._media_player()
        if player is None:
            return False
        try:
            return (
                player.playbackState()
                == QMediaPlayer.PlaybackState.PlayingState
            )
        except (AttributeError, RuntimeError):
            return False

    def has_media(self) -> bool:
        """Return whether the preview reports a loaded media path."""
        return bool(getattr(self._preview, "current_file_path", None))

    def set_rate(self, rate: float) -> None:
        """Set playback rate through the preview."""
        self._rate = float(rate)
        method = getattr(self._preview, "set_playback_speed", None)
        if callable(method):
            method(self._rate)

    def rate(self) -> float:
        """Return the last requested playback rate."""
        return self._rate
