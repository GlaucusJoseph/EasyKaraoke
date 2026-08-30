"""Tests for the single playback transport coordinator (plan 1.1)."""

from __future__ import annotations

import unittest

from PyQt6.QtCore import QObject, pyqtSignal
from PyQt6.QtMultimedia import QMediaPlayer

from src.ui.playback_coordinator import PlaybackCoordinator


class FakeMediaPlayer:
    def __init__(self) -> None:
        self.state = QMediaPlayer.PlaybackState.PausedState

    def playbackState(self):
        return self.state


class FakePreview(QObject):
    position_changed = pyqtSignal(float)
    duration_changed = pyqtSignal(float)

    def __init__(self) -> None:
        super().__init__()
        self.current_file_path = "song.mp3"
        self.duration = 10.0
        self._playback_speed = 1.0
        self.media_player = FakeMediaPlayer()
        self.positions: list[float] = []
        self.play_calls = 0
        self.pause_calls = 0
        self.stop_calls = 0
        self.rates: list[float] = []

    def set_position(self, position: float) -> None:
        self.positions.append(position)

    def play(self) -> None:
        self.play_calls += 1
        self.media_player.state = QMediaPlayer.PlaybackState.PlayingState

    def pause(self) -> None:
        self.pause_calls += 1
        self.media_player.state = QMediaPlayer.PlaybackState.PausedState

    def stop(self) -> None:
        self.stop_calls += 1
        self.media_player.state = QMediaPlayer.PlaybackState.StoppedState

    def set_playback_speed(self, rate: float) -> None:
        self.rates.append(rate)


class TestPlaybackCoordinator(unittest.TestCase):
    def setUp(self) -> None:
        self.preview = FakePreview()
        self.coordinator = PlaybackCoordinator(self.preview)

    def test_seek_clamps_to_duration(self) -> None:
        self.coordinator.seek(-5)
        self.coordinator.seek(999)

        self.assertEqual(self.preview.positions, [0.0, 10.0])

    def test_seek_without_media_is_noop(self) -> None:
        self.preview.current_file_path = None

        self.coordinator.seek(5)

        self.assertEqual(self.preview.positions, [])

    def test_position_changed_is_reemitted(self) -> None:
        received: list[float] = []
        self.coordinator.position_changed.connect(received.append)

        self.preview.position_changed.emit(3.5)

        self.assertEqual(received, [3.5])
        self.assertEqual(self.coordinator.position(), 3.5)

    def test_duration_changed_updates_duration(self) -> None:
        self.preview.duration_changed.emit(42.0)

        self.assertEqual(self.coordinator.duration(), 42.0)

    def test_toggle_plays_when_paused_and_pauses_when_playing(self) -> None:
        self.coordinator.toggle()
        self.assertEqual(self.preview.play_calls, 1)
        self.assertTrue(self.coordinator.is_playing())

        self.coordinator.toggle()
        self.assertEqual(self.preview.pause_calls, 1)
        self.assertFalse(self.coordinator.is_playing())

    def test_set_rate_delegates(self) -> None:
        self.coordinator.set_rate(0.5)

        self.assertEqual(self.preview.rates, [0.5])
        self.assertEqual(self.coordinator.rate(), 0.5)


if __name__ == "__main__":
    unittest.main()
