"""Errors raised by the core whose message is shown to the user.

The core has no Qt dependency, so it cannot translate. Instead each message is
an English template marked with ``QT_TRANSLATE_NOOP("CoreErrors", ...)``
(pylupdate extracts the marker by name) plus named parameters::

    raise AutoSyncError(
        QT_TRANSLATE_NOOP("CoreErrors", "Could not load the audio {path}: {error}"),
        path=path,
        error=exc,
    )

``str(error)`` is the English text (logs). The UI translates the template when
it shows the error, then fills the parameters; a parameter that is itself a
``UserFacingError`` is translated too. Workers pass errors to the UI as a
payload string (``to_payload`` / ``payload_text``).
"""

from __future__ import annotations

import json
from typing import Any, Callable, Optional

ERROR_CONTEXT = "CoreErrors"

Translate = Callable[[str], str]


def QT_TRANSLATE_NOOP(context: str, text: str) -> str:  # noqa: N802 - Qt marker name
    """Mark ``text`` for extraction; translation happens in the UI."""
    return text


class UserFacingError(Exception):
    """Exception with a translatable message template."""

    def __init__(self, template: str, **params: Any):
        self.template = template
        self.params = params
        super().__init__(_render(_to_dict(self), None))

    def localized(self, translate: Translate) -> str:
        return _render(_to_dict(self), translate)


def _to_dict(exc: BaseException) -> dict:
    if isinstance(exc, UserFacingError):
        return {
            "t": exc.template,
            "p": {
                name: _to_dict(value) if isinstance(value, BaseException) else str(value)
                for name, value in exc.params.items()
            },
        }
    return {"m": str(exc)}


def _render(data: dict, translate: Optional[Translate]) -> str:
    if "t" not in data:
        return data.get("m", "")
    template = data["t"]
    text = translate(template) if translate else template
    values = {
        name: _render(value, translate) if isinstance(value, dict) else value
        for name, value in data.get("p", {}).items()
    }
    if not values:
        return text
    try:
        return text.format(**values)
    except (KeyError, IndexError, ValueError):
        # A broken translation must not hide the error: use the source text.
        return template.format(**values)


def to_payload(exc: BaseException) -> str:
    """Serialize ``exc`` for a worker signal."""
    return json.dumps(_to_dict(exc), ensure_ascii=False)


def payload_text(payload: str, translate: Optional[Translate]) -> str:
    """Display text for a ``to_payload`` string (plain text passes through)."""
    try:
        data = json.loads(payload)
    except (TypeError, ValueError):
        return payload
    if not isinstance(data, dict):
        return payload
    return _render(data, translate)
