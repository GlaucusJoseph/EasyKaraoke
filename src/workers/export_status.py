"""Status codes for VideoExportWorker (no user-facing language in the QThread)."""

from __future__ import annotations


class ExportStatus:
    """Stable tokens emitted on progress / finished signals."""

    CANCELLED = "cancelled"
    OK = "ok"
    OK_VIDEO = "ok_video"
    OK_ASS = "ok_ass"
    OK_AUDIO = "ok_audio"
    FAILED = "failed"

    GENERATING_ASS = "generating_ass"
    COPYING_ASS = "copying_ass"
    ASS_READY = "ass_ready"
    EXTRACTING_AUDIO = "extracting_audio"
    GENERATING_VIDEO = "generating_video"

    @staticmethod
    def failed_message(exc: BaseException) -> str:
        """Encode a failure with technical detail for the UI to display."""
        return f"{ExportStatus.FAILED}:{exc}"

    @staticmethod
    def parse_failed(message: str) -> str | None:
        """Return exception detail if ``message`` is a failed payload."""
        prefix = f"{ExportStatus.FAILED}:"
        if message.startswith(prefix):
            return message[len(prefix) :]
        if message == ExportStatus.FAILED:
            return ""
        return None
