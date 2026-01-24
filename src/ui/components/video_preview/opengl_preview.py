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
from PySide6.QtCore import QMutex, QMutexLocker, QThread, Signal, Slot
from PySide6.QtGui import QImage, QPainter
from PySide6.QtOpenGLWidgets import QOpenGLWidget

from src.core.canvas_renderer import CanvasRenderer


class CanvasRenderThread(QThread):
    """Thread para renderizar frames del canvas sin bloquear UI.

    - Throttling: limita FPS en el thread.
    - Frame skipping: si se actualiza el tiempo muchas veces, solo renderiza el último.
    """

    frame_ready = Signal(
        object, float, float
    )  # frame (np.ndarray), timestamp, render_ms
    render_error = Signal(str)

    def __init__(
        self, canvas_renderer: CanvasRenderer, parent=None, *, target_fps: float = 30.0
    ):
        super().__init__(parent)
        self.canvas_renderer = canvas_renderer
        self._target_fps = float(max(1.0, min(60.0, target_fps)))

        self._lock = QMutex()
        self._running = True
        self._current_time = 0.0
        self._dirty = True  # force first render

    def set_target_fps(self, fps: float) -> None:
        with QMutexLocker(self._lock):
            self._target_fps = float(max(1.0, min(60.0, fps)))

    def update_time(self, t: float) -> None:
        """Actualizar tiempo objetivo para renderizado."""
        with QMutexLocker(self._lock):
            self._current_time = float(t)
            self._dirty = True

    def stop(self) -> None:
        """Detener thread."""
        with QMutexLocker(self._lock):
            self._running = False
        self.wait(2000)

    def run(self) -> None:
        last_rendered_time: Optional[float] = None

        while True:
            start = time.perf_counter()

            with QMutexLocker(self._lock):
                if not self._running:
                    break
                t = float(self._current_time)
                dirty = bool(self._dirty)
                fps = float(self._target_fps)
                # Clear dirty; any new update_time while rendering will set it again.
                self._dirty = False

            # If nothing changed, sleep a bit and continue (avoid wasting CPU).
            if (
                not dirty
                and last_rendered_time is not None
                and abs(t - last_rendered_time) < 1e-9
            ):
                self.msleep(5)
                continue

            try:
                render_start = time.perf_counter()
                frame = self.canvas_renderer.render_frame(t)
                render_ms = (time.perf_counter() - render_start) * 1000.0
                self.frame_ready.emit(frame, t, float(render_ms))
                last_rendered_time = t
            except Exception as e:
                self.render_error.emit(str(e))

            # Throttling: limitar FPS (si el render tarda más, esto ya hace frame-skipping)
            frame_time = 1.0 / max(1.0, fps)
            elapsed = time.perf_counter() - start
            sleep_s = max(0.0, frame_time - elapsed)
            if sleep_s > 0:
                self.msleep(int(sleep_s * 1000))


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
        target_fps: int = 30,
    ):
        super().__init__(parent)

        self.canvas_renderer: CanvasRenderer = canvas_renderer or CanvasRenderer(
            960, 540
        )
        self.current_time: float = 0.0

        self._has_frame: bool = False

        self._latest_frame: Optional[np.ndarray] = None
        self._latest_qimage: Optional[QImage] = None
        self._latest_render_ms: float = 0.0

        # Render thread (async)
        self._render_thread: Optional[CanvasRenderThread] = None
        self.set_canvas_renderer(self.canvas_renderer, target_fps=target_fps)

        # When widget is destroyed, stop thread cleanly.
        self.destroyed.connect(self._shutdown_thread)

    # -------- Public API --------

    def set_canvas_renderer(
        self, canvas_renderer: CanvasRenderer, *, target_fps: Optional[int] = None
    ) -> None:
        """Configurar canvas renderer y (re)iniciar thread de renderizado."""

        self.canvas_renderer = canvas_renderer

        # Stop previous thread
        if self._render_thread is not None:
            try:
                self._render_thread.stop()
            except Exception:
                pass
            self._render_thread = None

        # Start new thread
        fps = 30 if target_fps is None else int(target_fps)
        self._render_thread = CanvasRenderThread(
            self.canvas_renderer, self, target_fps=fps
        )
        self._render_thread.frame_ready.connect(self._on_frame_ready)
        self._render_thread.render_error.connect(self.render_error.emit)
        self._render_thread.start()

        self._latest_frame = None
        self._latest_qimage = None
        self._has_frame = False
        self.update()

    def update_time(self, t: float) -> None:
        """Update current time (seconds) and schedule rendering."""

        self.current_time = float(t)
        if self._render_thread is not None:
            self._render_thread.update_time(self.current_time)

    def set_target_fps(self, fps: int) -> None:
        if self._render_thread is not None:
            self._render_thread.set_target_fps(float(fps))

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
        if self._render_thread is None:
            return
        try:
            self._render_thread.stop()
        except Exception:
            pass
        self._render_thread = None
