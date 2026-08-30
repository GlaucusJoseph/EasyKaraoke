"""Debounced ASS regeneration for live timing edits (plan 4.1).

Many drag events collapse into one ASS rebuild; a commit can flush the latest
request immediately. This coordinator never runs FFmpeg itself.
"""

from __future__ import annotations

import logging
from collections.abc import Callable

from PyQt6.QtCore import QObject, QTimer

logger = logging.getLogger(__name__)


class AssRefreshCoordinator(QObject):
    """Schedule trailing ASS refreshes and expose an immediate flush."""

    def __init__(
        self,
        *,
        refresh_callable: Callable[[], None],
        debounce_ms: int = 120,
        parent: QObject | None = None,
        timer_factory: Callable[[QObject], QTimer] = QTimer,
    ) -> None:
        super().__init__(parent)
        self._refresh_callable = refresh_callable
        self._debounce_ms = debounce_ms
        self._pending = False
        self._revision = 0
        self._timer = timer_factory(self)
        self._timer.setSingleShot(True)
        self._timer.timeout.connect(self.flush)

    def request(self) -> None:
        """Schedule a trailing refresh, restarting the debounce timer."""
        self._pending = True
        self._timer.start(self._debounce_ms)

    def flush(self) -> None:
        """Execute one pending refresh immediately and clear its timer."""
        if not self._pending:
            return
        self._timer.stop()
        self._pending = False
        try:
            self._refresh_callable()
        except Exception as exc:  # noqa: BLE001
            logger.warning("ASS refresh failed: %s", exc)
        finally:
            self._revision += 1

    def _run_now(self) -> None:
        """Testable alias for the timer timeout path."""
        self.flush()

    def is_pending(self) -> bool:
        """Return whether a refresh is waiting to run."""
        return self._pending

    def revision(self) -> int:
        """Return the number of refresh executions."""
        return self._revision
