"""Status codes for AutoSyncWorker (no user-facing language in the QThread)."""

from __future__ import annotations

from src.core.user_errors import to_payload


class AutoSyncStatus:
    """Stable tokens emitted on progress / finished signals."""

    LOADING_MODEL = "loading_model"
    ESTIMATING_SPEECH = "estimating_speech"
    ALIGNING = "aligning"
    MAPPING = "mapping"
    SEPARATING = "separating"
    CANCELLED = "cancelled"
    OK = "ok"
    FAILED = "failed"

    # Backward-compatible aliases (old Whisper ASR progress codes)
    LOADING_WHISPER = LOADING_MODEL
    TRANSCRIBING = ALIGNING

    @staticmethod
    def failed_message(exc: BaseException) -> str:
        """Encode a failure; the UI translates it (``core_error_text``)."""
        return f"{AutoSyncStatus.FAILED}:{to_payload(exc)}"

    @staticmethod
    def parse_failed(message: str) -> str | None:
        """Return exception detail if ``message`` is a failed payload."""
        prefix = f"{AutoSyncStatus.FAILED}:"
        if message.startswith(prefix):
            return message[len(prefix) :]
        if message == AutoSyncStatus.FAILED:
            return ""
        return None
