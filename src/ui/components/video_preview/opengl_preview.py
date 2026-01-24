"""OpenGL preview widget for rendering the full canvas.

Phase 4.1 (PLAN_CANVAS_BASE.md):
- QOpenGLWidget from scratch
- Integration with CanvasRenderer
- Render full canvas in paintGL()
- CRITICAL: async rendering to avoid blocking UI (QThread)
- Throttling (<= 60 FPS) + frame skipping if render is slow
"""

from __future__ import annotations

import time
from typing import Optional

import numpy as np
from PySide6.QtCore import QObject, QThread, QTimer, Signal, Slot
from PySide6.QtGui import QImage, QPainter
from PySide6.QtOpenGLWidgets import QOpenGLWidget

from src.core.canvas_renderer import CanvasRenderer


class _CanvasRenderWorker(QObject):
    """Worker object that renders frames in a background thread.

    Strategy: keep only the latest requested timestamp (frame skipping).
    """

    frame_ready = Signal(object, float, float)  # frame (np.ndarray), time, render_ms
    error = Signal(str)

    def __init__(self, canvas_renderer: CanvasRenderer):
        super().__init__()
        self._canvas_renderer = canvas_renderer
        self._pending_time: Optional[float] = None
        self._rendering = False

    @Slot(float)
    def request_render(self, t: float) -> None:
        # Keep only the latest request. If a render is in progress, it will pick this up.
        self._pending_time = float(t)
        if self._rendering:
            return

        self._rendering = True
        try:
            while True:
                pending = self._pending_time
                self._pending_time = None
                if pending is None:
                    break

                start = time.perf_counter()
                frame = self._canvas_renderer.render_frame(pending)
                ms = (time.perf_counter() - start) * 1000.0
                self.frame_ready.emit(frame, float(pending), float(ms))
        except Exception as e:
            self.error.emit(str(e))
        finally:
            self._rendering = False


class OpenGLPreviewWidget(QOpenGLWidget):
    """OpenGL preview widget that displays the composed canvas.

    Notes:
    - The expensive `CanvasRenderer.render_frame()` runs in a worker thread.
    - The UI thread only uploads/draws the latest frame.
    """

    render_error = Signal(str)

    def __init__(
        self,
        parent=None,
        *,
        canvas_renderer: Optional[CanvasRenderer] = None,
        target_fps: int = 60,
    ):
        super().__init__(parent)

        self.canvas_renderer: CanvasRenderer = canvas_renderer or CanvasRenderer(
            960, 540
        )
        self.current_time: float = 0.0

        self._target_fps = max(1, min(60, int(target_fps)))
        self._timer = QTimer(self)
        self._timer.setInterval(int(round(1000 / self._target_fps)))
        self._timer.timeout.connect(self._on_tick)
        self._timer.start()

        self._last_requested_time: Optional[float] = None
        self._pending_time: Optional[float] = None
        self._has_frame: bool = False

        self._latest_frame: Optional[np.ndarray] = None
        self._latest_qimage: Optional[QImage] = None
        self._latest_render_ms: float = 0.0

        # Worker thread for rendering frames
        self._thread = QThread(self)
        self._worker = _CanvasRenderWorker(self.canvas_renderer)
        self._worker.moveToThread(self._thread)
        self._worker.frame_ready.connect(self._on_frame_ready)
        self._worker.error.connect(self.render_error.emit)
        self._thread.start()

        # When widget is destroyed, stop thread cleanly.
        self.destroyed.connect(self._shutdown_thread)

    # -------- Public API --------

    def set_canvas_renderer(self, canvas_renderer: CanvasRenderer) -> None:
        """Replace the canvas renderer used for preview."""

        self.canvas_renderer = canvas_renderer
        # Recreate worker in the same thread (keep things simple/safe).
        old_worker = self._worker
        self._worker = _CanvasRenderWorker(self.canvas_renderer)
        self._worker.moveToThread(self._thread)
        self._worker.frame_ready.connect(self._on_frame_ready)
        self._worker.error.connect(self.render_error.emit)
        old_worker.deleteLater()

        self._latest_frame = None
        self._latest_qimage = None
        self._has_frame = False
        self.update()

    def update_time(self, t: float) -> None:
        """Update current time (seconds) and schedule rendering."""

        self.current_time = float(t)
        self._pending_time = self.current_time

    def set_target_fps(self, fps: int) -> None:
        self._target_fps = max(1, min(60, int(fps)))
        self._timer.setInterval(int(round(1000 / self._target_fps)))

    # -------- QOpenGLWidget overrides --------

    def initializeGL(self) -> None:
        # No explicit GL resources needed when using QPainter on QOpenGLWidget.
        pass

    def resizeGL(self, w: int, h: int) -> None:
        _ = (w, h)
        # Rendering resolution is controlled by the CanvasRenderer instance.
        # We intentionally do not auto-resize it here (preview can use a fixed, low-res renderer).
        pass

    def paintGL(self) -> None:
        painter = QPainter(self)
        try:
            painter.fillRect(self.rect(), 0x000000)

            if not self._has_frame or self._latest_qimage is None:
                return

            target = self._compute_target_rect()
            painter.drawImage(target, self._latest_qimage)
        finally:
            painter.end()

    # -------- Internals --------

    def _compute_target_rect(self):
        """Letterbox the rendered frame to preserve aspect ratio."""

        rect = self.rect()
        if rect.width() <= 0 or rect.height() <= 0:
            return rect

        # Use renderer's logical aspect ratio.
        rw, rh = int(self.canvas_renderer.width), int(self.canvas_renderer.height)
        if rw <= 0 or rh <= 0:
            return rect

        target_ar = rw / rh
        widget_ar = rect.width() / rect.height()

        if widget_ar > target_ar:
            # Widget too wide -> pillarbox
            h = rect.height()
            w = int(round(h * target_ar))
        else:
            # Widget too tall -> letterbox
            w = rect.width()
            h = int(round(w / target_ar))

        x = rect.x() + (rect.width() - w) // 2
        y = rect.y() + (rect.height() - h) // 2
        return rect.__class__(x, y, w, h)

    def _on_tick(self) -> None:
        # Throttle to target FPS; skip frames automatically by only rendering latest time.
        if self._pending_time is None:
            return

        t = float(self._pending_time)
        self._pending_time = None
        self._last_requested_time = t

        # Send request to worker thread
        QTimer.singleShot(0, lambda: self._worker.request_render(t))

    @Slot(object, float, float)
    def _on_frame_ready(self, frame_obj: object, t: float, render_ms: float) -> None:
        _ = t
        self._latest_render_ms = float(render_ms)

        frame = frame_obj
        if not isinstance(frame, np.ndarray):
            return
        if frame.ndim != 3 or frame.shape[2] != 4:
            return
        if frame.dtype != np.uint8:
            frame = frame.astype(np.uint8)

        # Convert to QImage (copy to detach from numpy memory lifetime).
        h, w = int(frame.shape[0]), int(frame.shape[1])
        bytes_per_line = w * 4
        qimg = QImage(
            frame.data, w, h, bytes_per_line, QImage.Format.Format_RGBA8888
        ).copy()

        self._latest_frame = frame
        self._latest_qimage = qimg
        self._has_frame = True
        self.update()

    @Slot()
    def _shutdown_thread(self) -> None:
        try:
            if self._thread.isRunning():
                self._thread.quit()
                self._thread.wait(2000)
        except Exception:
            pass
