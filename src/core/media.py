"""Media probing helpers (duration, video track detection).

Centralizes MoviePy/pydub probes duplicated across MainWindow, export dialog,
and control panel.
"""

from __future__ import annotations

import logging
import os
from pathlib import Path
from typing import Optional, Union

logger = logging.getLogger(__name__)

PathLike = Union[str, Path]


def get_media_duration(path: PathLike) -> Optional[float]:
    """Return media duration in seconds, or ``None`` if it cannot be probed.

    Tries MoviePy ``VideoFileClip``, then ``AudioFileClip``, then pydub.
    """
    file_path = str(path)
    if not file_path or not os.path.exists(file_path):
        return None

    duration = _duration_via_moviepy_video(file_path)
    if duration is not None:
        return duration

    duration = _duration_via_moviepy_audio(file_path)
    if duration is not None:
        return duration

    return _duration_via_pydub(file_path)


def media_has_video_track(path: PathLike) -> Optional[bool]:
    """Return whether the file has a video track, or ``None`` if unknown."""
    file_path = str(path)
    if not file_path or not os.path.exists(file_path):
        return None
    try:
        from moviepy.editor import VideoFileClip
    except ImportError:
        try:
            from moviepy import VideoFileClip  # type: ignore
        except ImportError:
            return None

    try:
        clip = VideoFileClip(file_path)
        has_video = clip.video is not None
        clip.close()
        return bool(has_video)
    except Exception as e:
        logger.debug("Video track probe failed for %s: %s", file_path, e)
        return None


def _duration_via_moviepy_video(file_path: str) -> Optional[float]:
    try:
        from moviepy.editor import VideoFileClip
    except ImportError:
        try:
            from moviepy import VideoFileClip  # type: ignore
        except ImportError:
            return None

    try:
        clip = VideoFileClip(file_path)
        duration = float(clip.duration) if clip.duration is not None else None
        clip.close()
        return duration
    except Exception as e:
        logger.debug("Video duration probe failed, will try audio: %s", e)
        return None


def _duration_via_moviepy_audio(file_path: str) -> Optional[float]:
    try:
        from moviepy.editor import AudioFileClip
    except ImportError:
        try:
            from moviepy import AudioFileClip  # type: ignore
        except ImportError:
            return None

    try:
        clip = AudioFileClip(file_path)
        duration = float(clip.duration) if clip.duration is not None else None
        clip.close()
        return duration
    except Exception as e:
        logger.debug("Audio duration probe failed: %s", e)
        return None


def _duration_via_pydub(file_path: str) -> Optional[float]:
    try:
        from pydub import AudioSegment
    except ImportError:
        return None

    try:
        audio = AudioSegment.from_file(file_path)
        return len(audio) / 1000.0
    except Exception as e:
        logger.debug("pydub duration probe failed: %s", e)
        return None
