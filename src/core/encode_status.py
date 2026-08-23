"""Progress status codes for VideoGenerator (no user-facing language)."""

from __future__ import annotations


class EncodeStatus:
    """Stable tokens passed through ``progress_callback(..., status)``."""

    LOADING_MEDIA = "loading_media"
    PREPARING_PREVIEW = "preparing_preview"
    GENERATING_PREVIEW = "generating_preview"
    ENCODING_BASE = "encoding_base"
    BASE_ENCODE_DONE = "base_encode_done"
    BURNING_ASS = "burning_ass"
    ASS_INSERTED = "ass_inserted"
    EXTRACTING_AUDIO = "extracting_audio"
    VIDEO_DONE = "video_done"
    AUDIO_DONE = "audio_done"
