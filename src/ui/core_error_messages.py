"""Show core errors (``src.core.user_errors``) in the current UI language."""

from __future__ import annotations

from PyQt6.QtCore import QCoreApplication

from src.core.user_errors import ERROR_CONTEXT, UserFacingError, payload_text


def _translate(text: str) -> str:
    return QCoreApplication.translate(ERROR_CONTEXT, text)


def core_error_text(error: BaseException | str) -> str:
    """Translated message for an exception or a worker error payload."""
    if isinstance(error, UserFacingError):
        return error.localized(_translate)
    if isinstance(error, BaseException):
        return str(error)
    return payload_text(error, _translate)
