"""Minimal PyQt6 window: software canvas + libasslite ASS (plan 0.2 humo).

Not wired into MainWindow / VideoPreview.

Note: QVideoWidget is a native HWND on Windows and covers sibling overlays,
so this spike paints ASS onto an opaque QLabel. QMediaPlayer drives the clock
(and silent audio) without a video surface.
"""

from __future__ import annotations

import sys
import time
from pathlib import Path

from PyQt6.QtCore import Qt, QTimer, QUrl
from PyQt6.QtGui import QImage, QPixmap
from PyQt6.QtMultimedia import QAudioOutput, QMediaPlayer
from PyQt6.QtWidgets import (
    QApplication,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QPushButton,
    QSlider,
    QVBoxLayout,
    QWidget,
)

_SPIKE = Path(__file__).resolve().parent
_REPO_ROOT = _SPIKE.parents[1]
if getattr(sys, "frozen", False):
    # One-folder: writable out/ next to the .exe (not inside _internal).
    _SPIKE = Path(sys.executable).resolve().parent
    _REPO_ROOT = _SPIKE
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

from build_tools.ass_live_spike.ass_compose import compose_layers_rgba
from build_tools.ass_live_spike.make_fixtures import write_ass, write_silent_mp4

# Opaque canvas BG (same idea as smoke_headless) so white/pink glyphs are visible.
_CANVAS_BG = (16, 24, 48, 255)


def _load_libasslite():
    import libasslite

    return libasslite


class AssLiveSpikeWindow(QMainWindow):
    def __init__(self) -> None:
        super().__init__()
        self.setWindowTitle("ASS live spike 0.2 (libasslite) — not production")
        self.resize(960, 620)

        self._libasslite = _load_libasslite()
        self._out = _SPIKE / "out"
        self._out.mkdir(parents=True, exist_ok=True)
        self._ass_path = write_ass(self._out, primary="#FFFFFF")
        self._renderer = self._libasslite.AssRenderer(self._ass_path.read_bytes())
        self._frame_w = 854
        self._frame_h = 480
        self._storage = (1920, 1080)
        self._last_reload_ms: float | None = None
        self._primary_label = "white"

        central = QWidget()
        self.setCentralWidget(central)
        layout = QVBoxLayout(central)

        self._canvas = QLabel()
        self._canvas.setFixedSize(self._frame_w, self._frame_h)
        self._canvas.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._canvas.setStyleSheet("background-color: #101830;")
        layout.addWidget(self._canvas, alignment=Qt.AlignmentFlag.AlignCenter)

        self._status = QLabel("Ready")
        layout.addWidget(self._status)

        controls = QHBoxLayout()
        self._play_btn = QPushButton("Play/Pause")
        self._play_btn.clicked.connect(self._toggle_play)
        controls.addWidget(self._play_btn)

        self._seek = QSlider(Qt.Orientation.Horizontal)
        self._seek.setRange(0, 10_000)
        self._seek.sliderMoved.connect(self._on_seek)
        controls.addWidget(self._seek)

        self._reload_btn = QPushButton("Reload ASS (recolor)")
        self._reload_btn.clicked.connect(self._reload_ass_recolor)
        controls.addWidget(self._reload_btn)
        layout.addLayout(controls)

        hint = QLabel(
            "Canvas software (no QVideoWidget — native video hides overlays on Windows). "
            "Humo: play → karaoke \\kf; seek; Reload → pink text, no FFmpeg burn."
        )
        hint.setWordWrap(True)
        layout.addWidget(hint)

        self._player: QMediaPlayer | None = QMediaPlayer()
        self._audio = QAudioOutput()
        self._player.setAudioOutput(self._audio)
        # No video output: clock + silent AAC only.
        self._player.positionChanged.connect(self._on_position)
        self._player.durationChanged.connect(
            lambda d: self._seek.setRange(0, max(int(d), 1))
        )

        mp4 = self._out / "sample_black.mp4"
        if not mp4.is_file():
            created = write_silent_mp4(self._out)
            if created is None:
                self._status.setText("No FFmpeg → use slider only (no media clock)")
                self._player = None
            else:
                mp4 = created
        if self._player is not None and mp4.is_file():
            self._player.setSource(QUrl.fromLocalFile(str(mp4.resolve())))

        self._timer = QTimer(self)
        self._timer.setInterval(33)
        self._timer.timeout.connect(self._paint_ass)
        self._timer.start()
        self._paint_ass()

    def _position_ms(self) -> int:
        if self._player is None:
            return int(self._seek.value())
        return int(self._player.position())

    def _toggle_play(self) -> None:
        if self._player is None:
            return
        if self._player.playbackState() == QMediaPlayer.PlaybackState.PlayingState:
            self._player.pause()
        else:
            self._player.play()

    def _on_seek(self, value: int) -> None:
        if self._player is not None:
            self._player.setPosition(int(value))
        self._paint_ass()

    def _on_position(self, pos: int) -> None:
        if not self._seek.isSliderDown():
            self._seek.setValue(int(pos))

    def _reload_ass_recolor(self) -> None:
        t0 = time.perf_counter()
        self._ass_path = write_ass(self._out, primary="#FF66AA")
        self._renderer = self._libasslite.AssRenderer(self._ass_path.read_bytes())
        self._primary_label = "pink #FF66AA"
        self._paint_ass()
        self._last_reload_ms = (time.perf_counter() - t0) * 1000.0
        self._status.setText(
            f"ASS reloaded ({self._primary_label}) in {self._last_reload_ms:.0f} ms "
            "— no FFmpeg encode"
        )

    def _paint_ass(self) -> None:
        ts = self._position_ms()
        result = self._renderer.render(
            timestamp_ms=ts,
            frame_size=(self._frame_w, self._frame_h),
            storage_size=self._storage,
        )
        layers = list(result.layers)
        rgba = compose_layers_rgba(
            self._frame_w,
            self._frame_h,
            layers,
            background=_CANVAS_BG,
        )
        self._rgba_buf = bytes(rgba)
        img = QImage(
            self._rgba_buf,
            self._frame_w,
            self._frame_h,
            self._frame_w * 4,
            QImage.Format.Format_RGBA8888,
        )
        self._canvas.setPixmap(QPixmap.fromImage(img.copy()))
        extra = ""
        if self._last_reload_ms is not None:
            extra = (
                f" | last reload {self._last_reload_ms:.0f} ms "
                f"({self._primary_label})"
            )
        self._status.setText(f"t={ts} ms | layers={len(layers)}{extra}")


def main() -> int:
    try:
        _load_libasslite()
    except ImportError:
        print(
            "Install spike deps first:\n"
            "  venv/Scripts/pip.exe install -r "
            "build_tools/ass_live_spike/requirements-spike.txt",
            file=sys.stderr,
        )
        return 1

    app = QApplication(sys.argv)
    win = AssLiveSpikeWindow()
    win.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
