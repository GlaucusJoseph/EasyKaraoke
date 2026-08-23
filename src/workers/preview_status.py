"""Status codes for PreviewGenerationWorker (no user-facing language in the QThread)."""

from __future__ import annotations


class PreviewStatus:
    """Stable tokens emitted on progress / finished signals."""

    CANCELLED = "cancelled"
    OK = "ok"
    FAILED = "failed"

    @staticmethod
    def failed_message(exc: BaseException) -> str:
        """Encode a failure with technical detail for the UI to display."""
        return f"{PreviewStatus.FAILED}:{exc}"

    @staticmethod
    def parse_failed(message: str) -> str | None:
        """Return exception detail if ``message`` is a failed payload."""
        prefix = f"{PreviewStatus.FAILED}:"
        if message.startswith(prefix):
            return message[len(prefix) :]
        if message == PreviewStatus.FAILED:
            return ""
        return None
