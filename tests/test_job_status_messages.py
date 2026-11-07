"""Unit tests for encode/export status → UI label mapping (12.3)."""

from __future__ import annotations

import unittest

from src.core.encode_status import EncodeStatus
from src.ui.job_status_messages import (
    translate_encode_status,
    translate_export_finished,
)
from src.workers.export_status import ExportStatus


class TestJobStatusMessages(unittest.TestCase):
    def test_encode_status_translated(self):
        label = translate_encode_status(EncodeStatus.ENCODING_BASE)
        self.assertEqual(label, "Encoding base video...")
        self.assertNotEqual(label, EncodeStatus.ENCODING_BASE)

    def test_unknown_status_passthrough(self):
        self.assertEqual(translate_encode_status("custom"), "custom")

    def test_export_ok_modes(self):
        self.assertNotEqual(
            translate_export_finished(ExportStatus.OK_ASS),
            ExportStatus.OK_ASS,
        )
