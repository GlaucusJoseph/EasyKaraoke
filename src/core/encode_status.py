"""Progress status codes for VideoGenerator (no user-facing language)."""

from __future__ import annotations


class EncodeStatus:
    """Stable tokens passed through ``progress_callback(..., status)``."""

    LOADING_MEDIA = "loading_media"
    ENCODING_BASE = "encoding_base"
    VIDEO_DONE = "video_done"
