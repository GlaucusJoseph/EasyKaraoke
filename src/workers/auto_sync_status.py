"""Status codes for AutoSyncWorker (no user-facing language in the QThread)."""

from __future__ import annotations


class AutoSyncStatus:
    """Stable tokens emitted on progress / finished signals."""

    LOADING_WHISPER = "loading_whisper"
    TRANSCRIBING = "transcribing"
    CANCELLED = "cancelled"
    OK = "ok"
    FAILED = "failed"

    @staticmethod
    def failed_message(exc: BaseException) -> str:
        """Encode a failure with technical detail for the UI to display."""
        return f"{AutoSyncStatus.FAILED}:{exc}"

    @staticmethod
    def parse_failed(message: str) -> str | None:
        """Return exception detail if ``message`` is a failed payload."""
        prefix = f"{AutoSyncStatus.FAILED}:"
        if message.startswith(prefix):
            return message[len(prefix) :]
        if message == AutoSyncStatus.FAILED:
            return ""
        return None
