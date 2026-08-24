"""Live ASS soft-subs layer for VideoPreview (plan 2.2).

Uses ``AssLiveRenderer.render_frame_rgba`` + ``QGraphicsPixmapItem`` on top of
``QGraphicsVideoItem`` (avoids QVideoWidget HWND stacking issues).
"""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Optional

from PyQt6.QtCore import Qt
from PyQt6.QtGui import QImage, QPixmap
from PyQt6.QtWidgets import QGraphicsPixmapItem, QGraphicsScene

from src.services.ass_live_renderer import (
    AssLiveAssError,
    AssLiveBackend,
    AssLiveRenderer,
    VideoRect,
    create_ass_live_renderer,
)

logger = logging.getLogger(__name__)


class AssLiveLayerController:
    """Owns renderer + pixmap item; clock comes from QMediaPlayer via ``paint_at``."""

    def __init__(self, *, force_fake: bool = False) -> None:
        handle = create_ass_live_renderer(force_fake=force_fake)
        self.renderer: AssLiveRenderer = handle.renderer
        self.backend: AssLiveBackend = handle.backend
        self.pixmap_item: Optional[QGraphicsPixmapItem] = None
        self.ass_path: Optional[Path] = None
        self._rgba_buf: bytes = b""
        self._active = False
        self._degraded = self.backend != "libass"

    @property
    def is_native(self) -> bool:
        return self.backend == "libass"

    @property
    def degraded(self) -> bool:
        """True when painting falls back to QPainter (no libass)."""
        return self._degraded or not self.is_native

    def ensure_item(self, scene: QGraphicsScene) -> QGraphicsPixmapItem:
        if self.pixmap_item is None:
            self.pixmap_item = QGraphicsPixmapItem()
            self.pixmap_item.setZValue(1001)
            self.pixmap_item.setTransformationMode(
                Qt.TransformationMode.SmoothTransformation
            )
            scene.addItem(self.pixmap_item)
        elif self.pixmap_item.scene() is not scene:
            if self.pixmap_item.scene() is not None:
                self.pixmap_item.scene().removeItem(self.pixmap_item)
            scene.addItem(self.pixmap_item)
        return self.pixmap_item

    def load_media(self, path: str | Path) -> None:
        try:
            self.renderer.load_media(path)
        except Exception as exc:  # noqa: BLE001
            logger.debug("ass live load_media: %s", exc)

    def bind_ass(self, path: Optional[Path]) -> bool:
        """Load ASS path; return True if live ASS is ready to paint."""
        self.ass_path = Path(path) if path else None
        if self.ass_path is None or not self.ass_path.is_file():
            self._active = False
            self.clear_pixmap()
            return False
        if not self.is_native:
            # Fake backend: keep QPainter overlay as visual until 2.3 messaging.
            self._active = False
            return False
        try:
            self.renderer.load_ass(self.ass_path)
            self._active = True
            return True
        except AssLiveAssError as exc:
            logger.warning("ass live bind failed: %s", exc)
            self._active = False
            self._degraded = True
            self.clear_pixmap()
            return False

    def reload_ass(self) -> bool:
        if not self.is_native or self.ass_path is None:
            return False
        if not self.ass_path.is_file():
            self._active = False
            self.clear_pixmap()
            return False
        try:
            self.renderer.reload_ass()
            self._active = True
            return True
        except AssLiveAssError as exc:
            logger.warning("ass live reload failed: %s", exc)
            self._active = False
            self._degraded = True
            self.clear_pixmap()
            return False

    def set_video_rect(self, x: int, y: int, w: int, h: int) -> None:
        try:
            self.renderer.set_video_rect(VideoRect(x, y, w, h))
        except Exception as exc:  # noqa: BLE001
            logger.debug("ass live set_video_rect: %s", exc)

    @property
    def active(self) -> bool:
        return self._active and self.is_native

    def clear_pixmap(self) -> None:
        if self.pixmap_item is not None:
            self.pixmap_item.setPixmap(QPixmap())
            self.pixmap_item.setVisible(False)

    def paint_at(
        self,
        seconds: float,
        *,
        frame_w: int,
        frame_h: int,
        scene: QGraphicsScene,
        origin_x: float = 0.0,
        origin_y: float = 0.0,
    ) -> None:
        if not self.active or frame_w <= 0 or frame_h <= 0:
            self.clear_pixmap()
            return
        item = self.ensure_item(scene)
        try:
            self.renderer.seek(seconds)
            rgba = self.renderer.render_frame_rgba(
                frame_w,
                frame_h,
                background=(0, 0, 0, 0),
            )
        except Exception as exc:  # noqa: BLE001
            logger.debug("ass live paint_at: %s", exc)
            self.clear_pixmap()
            return
        self._rgba_buf = rgba
        img = QImage(
            self._rgba_buf,
            frame_w,
            frame_h,
            frame_w * 4,
            QImage.Format.Format_RGBA8888,
        )
        item.setPixmap(QPixmap.fromImage(img.copy()))
        item.setPos(origin_x, origin_y)
        item.setVisible(True)

    def shutdown(self) -> None:
        try:
            self.renderer.shutdown()
        except Exception as exc:  # noqa: BLE001
            logger.debug("ass live shutdown: %s", exc)
        self._active = False
        self.clear_pixmap()
