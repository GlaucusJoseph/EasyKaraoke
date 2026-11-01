"""Core errors are translated when shown, including nested errors and payloads."""

import unittest
from pathlib import Path

from PyQt6.QtCore import QTranslator
from PyQt6.QtWidgets import QApplication

from src.core.stems import AutoSyncError
from src.core.user_errors import QT_TRANSLATE_NOOP, payload_text, to_payload
from src.core.video_generator import VideoGenerationError
from src.ui.core_error_messages import core_error_text
from src.workers.auto_sync_status import AutoSyncStatus

QM_ES = Path(__file__).resolve().parents[1] / "resources" / "translations" / "easykaraoke_es.qm"


def _nested_error() -> AutoSyncError:
    inner = AutoSyncError(QT_TRANSLATE_NOOP("CoreErrors", "There is no audio to sync."))
    return AutoSyncError(
        QT_TRANSLATE_NOOP("CoreErrors", "Global alignment of the segment failed: {error}"),
        error=inner,
    )


class TestUserErrors(unittest.TestCase):
    def test_str_is_english_source_with_params(self):
        error = VideoGenerationError(
            QT_TRANSLATE_NOOP("CoreErrors", "Media file not found: {path}"), path="C:/a.mp4"
        )
        self.assertEqual(str(error), "Media file not found: C:/a.mp4")

    def test_payload_round_trip_and_plain_text(self):
        error = _nested_error()
        self.assertEqual(payload_text(to_payload(error), None), str(error))
        self.assertEqual(payload_text(to_payload(RuntimeError("boom")), None), "boom")
        self.assertEqual(payload_text("not json", None), "not json")

    def test_braces_in_parameters_are_kept(self):
        error = AutoSyncError(
            QT_TRANSLATE_NOOP("CoreErrors", "Could not load the audio to align: {error}"),
            error="bad {key}",
        )
        self.assertEqual(str(error), "Could not load the audio to align: bad {key}")


class TestUserErrorsInSpanish(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.translator = QTranslator()
        self.assertTrue(self.translator.load(str(QM_ES)))
        self.app.installTranslator(self.translator)

    def tearDown(self):
        self.app.removeTranslator(self.translator)

    def test_nested_error_is_translated(self):
        self.assertEqual(
            core_error_text(_nested_error()),
            "La alineación global del tramo falló: No hay audio para sincronizar.",
        )

    def test_worker_payload_is_translated(self):
        message = AutoSyncStatus.failed_message(_nested_error())
        detail = AutoSyncStatus.parse_failed(message)
        self.assertEqual(
            core_error_text(detail),
            "La alineación global del tramo falló: No hay audio para sincronizar.",
        )


if __name__ == "__main__":
    unittest.main()
