"""Map encode / preview / export status codes to translated UI labels."""

from __future__ import annotations

from typing import Callable

from src.core.encode_status import EncodeStatus
from src.workers.export_status import ExportStatus
from src.workers.preview_status import PreviewStatus


def translate_encode_status(status: str, tr: Callable[[str], str]) -> str:
    """Translate a progress status code; pass through unknown strings."""
    labels = {
        EncodeStatus.LOADING_MEDIA: tr("Loading media file..."),
        EncodeStatus.PREPARING_PREVIEW: tr("Preparing preview..."),
        EncodeStatus.GENERATING_PREVIEW: tr("Generating preview..."),
        EncodeStatus.ENCODING_BASE: tr("Encoding base video..."),
        EncodeStatus.BASE_ENCODE_DONE: tr("Base encode complete"),
        EncodeStatus.BURNING_ASS: tr("Burning ASS subtitles..."),
        EncodeStatus.ASS_INSERTED: tr("Subtitles inserted successfully"),
        EncodeStatus.EXTRACTING_AUDIO: tr("Extracting audio..."),
        EncodeStatus.VIDEO_DONE: tr("Video generated successfully"),
        EncodeStatus.AUDIO_DONE: tr("Audio exported successfully"),
        ExportStatus.GENERATING_ASS: tr("Generating ASS subtitle file..."),
        ExportStatus.COPYING_ASS: tr("Copying ASS subtitles..."),
        ExportStatus.ASS_READY: tr("ASS subtitles ready"),
        ExportStatus.EXTRACTING_AUDIO: tr("Extracting audio..."),
        ExportStatus.GENERATING_VIDEO: tr("Generating video with subtitles..."),
    }
    return labels.get(status, status)


def translate_preview_finished(message: str, tr: Callable[[str], str]) -> str:
    """Translate preview finished codes (and failed:detail payloads)."""
    if message == PreviewStatus.CANCELLED:
        return tr("Generation cancelled")
    if message == PreviewStatus.OK:
        return tr("Preview generated successfully!")
    detail = PreviewStatus.parse_failed(message)
    if detail is not None:
        return tr("Error generating preview: ") + detail
    return message


def translate_export_finished(message: str, tr: Callable[[str], str]) -> str:
    """Translate export finished codes (and failed:detail payloads)."""
    labels = {
        ExportStatus.CANCELLED: tr("Export cancelled"),
        ExportStatus.OK: tr("Export completed successfully!"),
        ExportStatus.OK_VIDEO: tr("Video exported successfully!"),
        ExportStatus.OK_ASS: tr("ASS subtitles exported successfully!"),
        ExportStatus.OK_AUDIO: tr("Audio exported successfully!"),
    }
    if message in labels:
        return labels[message]
    detail = ExportStatus.parse_failed(message)
    if detail is not None:
        return tr("Error exporting: ") + detail
    return message
