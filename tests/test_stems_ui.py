"""UI tests for stem management and validation verdicts display."""

from __future__ import annotations

import unittest

from PyQt6.QtWidgets import QApplication

from src.core.stems import StemRole, StemValidationResult
from src.ui.components.control_panel.manage_files_dialog import ManageFilesDialog


class TestStemsUI(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def test_ui_shows_validation_verdict_for_each_stem(self):
        # 1. Valid vocals stem scenario
        def mock_validator_valid(mix, stem, role):
            return StemValidationResult(
                role=role,
                path=stem,
                is_valid=True,
                offset_s=0.2,
                confidence=0.9,
                mix_duration_s=10.0,
                duration_s=10.0,
            )

        dialog = ManageFilesDialog(
            main_file="mix.wav",
            vocals_file="vocals.wav",
            music_file="music.wav",
            validator_fn=mock_validator_valid,
        )

        # Main stem indicates reference clock
        self.assertIn("Mix clock", dialog._main_status_label.text())

        # Vocals stem indicates valid verdict
        verdict = dialog.get_vocals_verdict()
        self.assertIsNotNone(verdict)
        self.assertTrue(verdict.is_valid)
        self.assertIn("Valid for alignment", dialog._vocals_status_label.text())

        # Music stem indicates instrumental role (never used for alignment)
        self.assertIn("Instrumental", dialog._music_status_label.text())

        # StemSet helper
        stems = dialog.get_stem_set()
        self.assertEqual(stems.mix, "mix.wav")
        self.assertEqual(stems.vocals, "vocals.wav")
        self.assertEqual(stems.music, "music.wav")

        # 2. Rejected vocals stem scenario (duration mismatch)
        def mock_validator_mismatch(mix, stem, role):
            return StemValidationResult(
                role=role,
                path=stem,
                is_valid=False,
                reject_reason="duration_mismatch",
                mix_duration_s=10.0,
                duration_s=15.0,
            )

        dialog2 = ManageFilesDialog(
            main_file="mix.wav",
            vocals_file="vocals.wav",
            validator_fn=mock_validator_mismatch,
        )
        verdict2 = dialog2.get_vocals_verdict()
        self.assertIsNotNone(verdict2)
        self.assertFalse(verdict2.is_valid)
        self.assertEqual(verdict2.reject_reason, "duration_mismatch")
        self.assertIn("duration", dialog2._vocals_status_label.text())

        # 3. Clearing vocals stem updates label
        dialog2._clear_vocals()
        self.assertIsNone(dialog2.get_vocals_file())
        self.assertIsNone(dialog2.get_vocals_verdict())
        self.assertIn("Not loaded", dialog2._vocals_status_label.text())


if __name__ == "__main__":
    unittest.main()
