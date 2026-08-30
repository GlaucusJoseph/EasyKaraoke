"""Tests for the debounced ASS refresh coordinator (plan 4.1)."""

from __future__ import annotations

import unittest

from src.ui.ass_refresh_coordinator import AssRefreshCoordinator


class FakeSignal:
    def __init__(self) -> None:
        self.callback = None

    def connect(self, callback) -> None:
        self.callback = callback

    def emit(self) -> None:
        if self.callback is not None:
            self.callback()


class FakeTimer:
    def __init__(self, _parent) -> None:
        self.timeout = FakeSignal()
        self.started_with = None
        self.stopped = 0
        self.single_shot = False

    def setSingleShot(self, value: bool) -> None:
        self.single_shot = value

    def start(self, interval: int) -> None:
        self.started_with = interval

    def stop(self) -> None:
        self.stopped += 1


def _coordinator(refresh_callable):
    timer = FakeTimer(None)
    coordinator = AssRefreshCoordinator(
        refresh_callable=refresh_callable,
        debounce_ms=120,
        timer_factory=lambda _parent: timer,
    )
    return coordinator, timer


class TestAssRefreshCoordinator(unittest.TestCase):
    def test_request_marks_pending(self) -> None:
        coordinator, timer = _coordinator(lambda: None)

        coordinator.request()

        self.assertTrue(coordinator.is_pending())
        self.assertEqual(timer.started_with, 120)
        self.assertTrue(timer.single_shot)

    def test_flush_runs_once_and_clears_pending(self) -> None:
        calls = []
        coordinator, timer = _coordinator(lambda: calls.append("refresh"))
        coordinator.request()

        coordinator.flush()
        coordinator.flush()

        self.assertEqual(calls, ["refresh"])
        self.assertFalse(coordinator.is_pending())
        self.assertEqual(timer.stopped, 1)

    def test_flush_without_pending_is_noop(self) -> None:
        calls = []
        coordinator, timer = _coordinator(lambda: calls.append("refresh"))

        coordinator.flush()

        self.assertEqual(calls, [])
        self.assertEqual(timer.stopped, 0)

    def test_many_requests_then_flush_runs_once(self) -> None:
        calls = []
        coordinator, timer = _coordinator(lambda: calls.append("refresh"))

        for _ in range(10):
            coordinator.request()
        coordinator.flush()

        self.assertEqual(calls, ["refresh"])
        self.assertEqual(timer.started_with, 120)

    def test_revision_increments_on_each_run(self) -> None:
        coordinator, _timer = _coordinator(lambda: None)

        coordinator.request()
        coordinator._run_now()
        coordinator.request()
        coordinator._run_now()

        self.assertEqual(coordinator.revision(), 2)

    def test_callable_exception_clears_pending(self) -> None:
        def fail() -> None:
            raise RuntimeError("boom")

        coordinator, _timer = _coordinator(fail)
        coordinator.request()

        coordinator.flush()

        self.assertFalse(coordinator.is_pending())
        self.assertEqual(coordinator.revision(), 1)


if __name__ == "__main__":
    unittest.main()
