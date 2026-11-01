"""Map encode / preview / export status codes to translated UI labels."""

from __future__ import annotations

from PyQt6.QtCore import QCoreApplication

from src.core.encode_status import EncodeStatus
from src.ui.core_error_messages import core_error_text
from src.workers.export_status import ExportStatus
from src.workers.preview_status import PreviewStatus

translate = QCoreApplication.translate


def translate_encode_status(status: str) -> str:
    """Translate a progress status code; pass through unknown strings."""
    labels = {
        EncodeStatus.LOADING_MEDIA: translate("JobStatusMessages", "Loading media file..."),
        EncodeStatus.PREPARING_PREVIEW: translate("JobStatusMessages", "Preparing preview..."),
        EncodeStatus.GENERATING_PREVIEW: translate("JobStatusMessages", "Generating preview..."),
        EncodeStatus.ENCODING_BASE: translate("JobStatusMessages", "Encoding base video..."),
        EncodeStatus.BASE_ENCODE_DONE: translate("JobStatusMessages", "Base encode complete"),
        EncodeStatus.BURNING_ASS: translate("JobStatusMessages", "Burning ASS subtitles..."),
        EncodeStatus.ASS_INSERTED: translate("JobStatusMessages", "Subtitles inserted successfully"),
        EncodeStatus.EXTRACTING_AUDIO: translate("JobStatusMessages", "Extracting audio..."),
        EncodeStatus.VIDEO_DONE: translate("JobStatusMessages", "Video generated successfully"),
        EncodeStatus.AUDIO_DONE: translate("JobStatusMessages", "Audio exported successfully"),
        ExportStatus.GENERATING_ASS: translate("JobStatusMessages", "Generating ASS subtitle file..."),
        ExportStatus.COPYING_ASS: translate("JobStatusMessages", "Copying ASS subtitles..."),
        ExportStatus.ASS_READY: translate("JobStatusMessages", "ASS subtitles ready"),
        ExportStatus.EXTRACTING_AUDIO: translate("JobStatusMessages", "Extracting audio..."),
        ExportStatus.GENERATING_VIDEO: translate("JobStatusMessages", "Generating video with subtitles..."),
    }
    return labels.get(status, status)


def translate_preview_finished(message: str) -> str:
    """Translate preview finished codes (and failed:detail payloads)."""
    if message == PreviewStatus.CANCELLED:
        return translate("JobStatusMessages", "Generation cancelled")
    if message == PreviewStatus.OK:
        return translate("JobStatusMessages", "Preview generated successfully!")
    detail = PreviewStatus.parse_failed(message)
    if detail is not None:
        return translate("JobStatusMessages", "Error generating preview: ") + core_error_text(
            detail
        )
    return message


def translate_export_finished(message: str) -> str:
    """Translate export finished codes (and failed:detail payloads)."""
    labels = {
        ExportStatus.CANCELLED: translate("JobStatusMessages", "Export cancelled"),
        ExportStatus.OK: translate("JobStatusMessages", "Export completed successfully!"),
        ExportStatus.OK_VIDEO: translate("JobStatusMessages", "Video exported successfully!"),
        ExportStatus.OK_ASS: translate("JobStatusMessages", "ASS subtitles exported successfully!"),
        ExportStatus.OK_AUDIO: translate("JobStatusMessages", "Audio exported successfully!"),
    }
    if message in labels:
        return labels[message]
    detail = ExportStatus.parse_failed(message)
    if detail is not None:
        return translate("JobStatusMessages", "Error exporting: ") + core_error_text(detail)
    return message
