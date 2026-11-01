"""Status codes for VideoExportWorker (no user-facing language in the QThread)."""

from __future__ import annotations

from src.core.user_errors import to_payload


class ExportStatus:
    """Stable tokens emitted on progress / finished signals."""

    CANCELLED = "cancelled"
    OK = "ok"
    OK_VIDEO = "ok_video"
    OK_ASS = "ok_ass"
    OK_VIDEO_ASS = "ok_video_ass"
    FAILED = "failed"

    GENERATING_ASS = "generating_ass"
    COPYING_ASS = "copying_ass"
    ASS_READY = "ass_ready"
    GENERATING_VIDEO = "generating_video"
    GENERATING_CLEAN_VIDEO = "generating_clean_video"

    @staticmethod
    def failed_message(exc: BaseException) -> str:
        """Encode a failure; the UI translates it (``core_error_text``)."""
        return f"{ExportStatus.FAILED}:{to_payload(exc)}"

    @staticmethod
    def parse_failed(message: str) -> str | None:
        """Return exception detail if ``message`` is a failed payload."""
        prefix = f"{ExportStatus.FAILED}:"
        if message.startswith(prefix):
            return message[len(prefix) :]
        if message == ExportStatus.FAILED:
            return ""
        return None
