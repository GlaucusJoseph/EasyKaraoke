"""Unit tests for encode/preview/export status → UI label mapping (12.3)."""

from __future__ import annotations

import unittest

from src.core.encode_status import EncodeStatus
from src.ui.job_status_messages import (
    translate_encode_status,
    translate_export_finished,
    translate_preview_finished,
)
from src.workers.export_status import ExportStatus
from src.workers.preview_status import PreviewStatus


class TestJobStatusMessages(unittest.TestCase):
    def test_encode_status_translated(self):
        label = translate_encode_status(EncodeStatus.BURNING_ASS)
        self.assertEqual(label, "Burning ASS subtitles...")
        self.assertNotEqual(label, EncodeStatus.BURNING_ASS)

    def test_unknown_status_passthrough(self):
        self.assertEqual(translate_encode_status("custom"), "custom")

    def test_preview_cancelled_and_failed(self):
        self.assertIn(
            "cancel",
            translate_preview_finished(PreviewStatus.CANCELLED).lower(),
        )
        msg = translate_preview_finished(
            PreviewStatus.failed_message(RuntimeError("boom"))
        )
        self.assertIn("boom", msg)

    def test_export_ok_modes(self):
        self.assertNotEqual(
            translate_export_finished(ExportStatus.OK_ASS),
            ExportStatus.OK_ASS,
        )
