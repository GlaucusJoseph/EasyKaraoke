"""Persist auto-sync quality reports as sidecar JSON under sync_reports/."""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

from src.models import LyricsModel
from src.ui.main_window import MainWindow
from src.workers.auto_sync_status import AutoSyncStatus
from tests.test_main_window_transport_wiring import _stub_main_window

SAMPLE_REPORT = {
    "align_engine": "phoneme_ipa",
    "align_model_id": "wav2vec2_lv60_espeak_cv_ft",
    "align_language": "latin",
    "align_language_source": "detected",
    "degradation_step": None,
    "wildcard_unit_rate": 0.0,
    "mean_word_confidence": 0.91,
    "wall_clock_s": 1.23,
}


class TestWriteSyncReport(unittest.TestCase):
    def setUp(self):
        self._tmpdir = tempfile.TemporaryDirectory()
        self.project_dir = Path(self._tmpdir.name) / "DemoSong"
        self.project_dir.mkdir()

    def tearDown(self):
        self._tmpdir.cleanup()

    def test_write_sync_report_persists_full_dict_with_descriptive_name(self):
        window = _stub_main_window()
        with patch("src.ui.main_window_auto_sync.datetime") as mock_datetime:
            mock_datetime.now.return_value.strftime.return_value = "20260908_120000"
            MainWindow._write_sync_report(window, SAMPLE_REPORT, self.project_dir)

        reports_dir = self.project_dir / "sync_reports"
        expected = reports_dir / "20260908_120000_phoneme_ipa_latin_detected.json"
        self.assertTrue(expected.is_file())
        loaded = json.loads(expected.read_text(encoding="utf-8"))
        self.assertEqual(loaded, SAMPLE_REPORT)

    def test_write_sync_report_skips_unsaved_project_without_raising(self):
        window = _stub_main_window()
        with self.assertLogs("src.ui.main_window_auto_sync", level="WARNING"):
            MainWindow._write_sync_report(window, SAMPLE_REPORT, None)

    def test_write_sync_report_ignores_non_path_project_dir(self):
        window = _stub_main_window()
        with self.assertLogs("src.ui.main_window_auto_sync", level="WARNING"):
            MainWindow._write_sync_report(window, SAMPLE_REPORT, MagicMock())
        self.assertFalse(Path("MagicMock").exists())

    def test_on_auto_sync_finished_writes_report_after_success(self):
        window = _stub_main_window()
        window._auto_sync_progress_dialog = None
        window._show_auto_sync_quality_summary = MagicMock()
        window._write_sync_report = MagicMock()
        window.project_manager.current_project_path = self.project_dir
        window.timeline_widget.get_blocks_model.return_value = LyricsModel()
        worker = MagicMock()
        worker.was_cancelled = False
        worker.quality_report = SAMPLE_REPORT
        window._auto_sync_worker = worker

        MainWindow._on_auto_sync_finished(window, True, AutoSyncStatus.OK, [])

        window._write_sync_report.assert_called_once_with(
            SAMPLE_REPORT, self.project_dir
        )

    def test_on_auto_sync_finished_skips_write_when_cancelled(self):
        window = _stub_main_window()
        window._auto_sync_progress_dialog = None
        window._write_sync_report = MagicMock()
        window.project_manager.current_project_path = self.project_dir
        worker = MagicMock()
        worker.was_cancelled = True
        worker.quality_report = SAMPLE_REPORT
        window._auto_sync_worker = worker

        with patch("src.ui.main_window_auto_sync.QMessageBox"):
            MainWindow._on_auto_sync_finished(
                window, False, AutoSyncStatus.CANCELLED, None
            )

        window._write_sync_report.assert_not_called()


if __name__ == "__main__":
    unittest.main()
