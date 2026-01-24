"""Video component renderer for canvas.

This module handles extraction and rendering of video frames as components
within the canvas.

Implementation notes (Phase 3):
- Uses FFmpeg via subprocess to extract a single frame at a given timestamp
- Converts the extracted image to numpy RGBA using Pillow
- Includes a small LRU cache for realtime preview performance
"""

from __future__ import annotations

import io
import logging
import subprocess
from collections import OrderedDict
from pathlib import Path
from typing import Optional, Tuple

import numpy as np
from PIL import Image

from src.utils.media_utils import get_duration, get_video_resolution

logger = logging.getLogger(__name__)


class VideoComponentRendererError(Exception):
    """Exception raised when video frame extraction/rendering fails."""


def _get_ffmpeg_path() -> Optional[str]:
    """Best-effort discovery of ffmpeg binary.

    Mirrors the project's ffprobe lookup strategy:
    - try `ffmpeg` from PATH
    - try `ffmpeg/ffmpeg(.exe)` within project
    """

    try:
        subprocess.run(
            ["ffmpeg", "-version"], capture_output=True, timeout=5, check=True
        )
        return "ffmpeg"
    except (
        subprocess.TimeoutExpired,
        FileNotFoundError,
        subprocess.CalledProcessError,
    ):
        pass

    ffmpeg_dir = Path("ffmpeg")
    if ffmpeg_dir.exists():
        if (ffmpeg_dir / "ffmpeg.exe").exists():
            return str(ffmpeg_dir / "ffmpeg.exe")
        if (ffmpeg_dir / "ffmpeg").exists():
            return str(ffmpeg_dir / "ffmpeg")

    return None


class _LRUFrameCache:
    def __init__(self, max_items: int = 64):
        self.max_items = int(max_items)
        self._data: "OrderedDict[tuple, np.ndarray]" = OrderedDict()

    def get(self, key: tuple) -> Optional[np.ndarray]:
        value = self._data.get(key)
        if value is None:
            return None
        self._data.move_to_end(key)
        return value

    def put(self, key: tuple, value: np.ndarray) -> None:
        self._data[key] = value
        self._data.move_to_end(key)
        while len(self._data) > self.max_items:
            self._data.popitem(last=False)

    def clear(self) -> None:
        self._data.clear()


class VideoComponentRenderer:
    """Renderer for video components in canvas."""

    def __init__(
        self,
        video_path: str,
        *,
        cache_size: int = 96,
        time_quantum: float = 1.0 / 30.0,
        ffmpeg_timeout_s: float = 10.0,
    ):
        """Initialize video component renderer.

        Args:
            video_path: Path to video file
            cache_size: Max cached frames
            time_quantum: Time quantization step for caching (seconds)
            ffmpeg_timeout_s: Subprocess timeout per frame extraction
        """

        self.video_path = str(video_path)
        self._duration = None  # Lazy-loaded
        self._resolution = None  # Lazy-loaded

        self._cache = _LRUFrameCache(max_items=cache_size)
        self._time_quantum = float(max(1e-6, time_quantum))
        self._timeout_s = float(max(1.0, ffmpeg_timeout_s))

        ffmpeg = _get_ffmpeg_path()
        if not ffmpeg:
            raise VideoComponentRendererError(
                "FFmpeg is not available. Please install it or place it in the 'ffmpeg/' directory."
            )
        self._ffmpeg = ffmpeg

        logger.info("VideoComponentRenderer initialized: %s", video_path)

    @property
    def duration(self) -> float:
        """Get video duration (lazy-loaded to prevent blocking during init)."""
        if self._duration is None:
            try:
                self._duration = float(get_duration(self.video_path))
            except Exception:
                self._duration = 0.0  # Fallback to prevent blocking
        return self._duration

    @property
    def resolution(self) -> tuple[int, int]:
        """Get video resolution (lazy-loaded to prevent blocking during init)."""
        if self._resolution is None:
            try:
                self._resolution = get_video_resolution(self.video_path) or (1920, 1080)
            except Exception:
                self._resolution = (1920, 1080)  # Fallback to prevent blocking
        return self._resolution

    def extract_frame(
        self, time: float, output_size: Optional[Tuple[int, int]] = None
    ) -> Optional[np.ndarray]:
        """Extract frame at given time using FFmpeg.

        Args:
            time: Time in seconds
            output_size: Output size (width, height) or None for original

        Returns:
            Array numpy RGBA or None if error
        """

        try:
            t = float(time)
        except Exception:
            t = 0.0

        if self.duration > 0:
            t = max(0.0, min(self.duration, t))
        else:
            t = max(0.0, t)

        size_key: Optional[Tuple[int, int]] = None
        if output_size is not None:
            w, h = int(output_size[0]), int(output_size[1])
            if w > 0 and h > 0:
                size_key = (w, h)

        # Quantize time for caching (realtime preview friendly)
        tq = self._time_quantum
        t_key = round(t / tq) * tq
        cache_key = (t_key, size_key)

        cached = self._cache.get(cache_key)
        if cached is not None:
            return cached

        frame = self._extract_frame_ffmpeg(t_key, size_key)
        if frame is None:
            return None

        self._cache.put(cache_key, frame)
        return frame

    def cleanup(self) -> None:
        """Clear cached frames."""

        self._cache.clear()

    # ---------- Internals ----------

    def _extract_frame_ffmpeg(
        self, time_s: float, output_size: Optional[Tuple[int, int]]
    ) -> Optional[np.ndarray]:
        """Extract a single frame as PNG over stdout and decode to RGBA."""

        # Build ffmpeg command
        cmd = [
            self._ffmpeg,
            "-hide_banner",
            "-loglevel",
            "error",
            "-ss",
            f"{time_s:.6f}",
            "-i",
            self.video_path,
            "-frames:v",
            "1",
        ]

        if output_size is not None:
            w, h = output_size
            # Fast, deterministic scaling for preview/export composition.
            cmd += ["-vf", f"scale={w}:{h}"]

        cmd += [
            "-f",
            "image2pipe",
            "-vcodec",
            "png",
            "pipe:1",
        ]

        try:
            result = subprocess.run(
                cmd,
                capture_output=True,
                check=True,
                timeout=self._timeout_s,
            )
            png_bytes = result.stdout
            if not png_bytes:
                return None

            img = Image.open(io.BytesIO(png_bytes))
            img = img.convert("RGBA")
            arr = np.array(img, dtype=np.uint8)

            if arr.ndim != 3 or arr.shape[2] != 4:
                raise VideoComponentRendererError(
                    f"Unexpected decoded frame shape: {arr.shape}"
                )
            return arr
        except subprocess.TimeoutExpired as e:
            logger.warning("FFmpeg timeout extracting frame at %ss", time_s)
            raise VideoComponentRendererError(
                "FFmpeg timeout while extracting frame."
            ) from e
        except subprocess.CalledProcessError as e:
            stderr = (e.stderr or b"").decode(errors="ignore")
            logger.warning("FFmpeg failed extracting frame: %s", stderr.strip())
            raise VideoComponentRendererError(f"FFmpeg failed: {stderr.strip()}") from e
        except VideoComponentRendererError:
            raise
        except Exception as e:
            raise VideoComponentRendererError(
                "Failed to extract or decode frame."
            ) from e
