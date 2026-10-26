"""Tests for Phase 10: Eval gates documentation, packaging, i18n completeness, and CI model neutrality."""

from __future__ import annotations

import unittest
import xml.etree.ElementTree as ET
from pathlib import Path

from tests.test_module_boundaries import PURE_MODULES

REPO_ROOT = Path(__file__).resolve().parents[1]


class TestPhase10Gates(unittest.TestCase):
    """Ring A: Documentation, packaging invariants, and i18n checks."""

    def test_ci_test_selection_does_not_require_models(self):
        """Pure architectural modules in CI do not require acoustic model weights or torch."""
        self.assertTrue(len(PURE_MODULES) >= 8)
        # Ensure pure modules include the ones created across the project
        expected_pure = {
            "src.core.alignment.base",
            "src.core.alignment.tokens",
            "src.core.alignment.units",
            "src.core.alignment.model_registry",
            "src.core.alignment.romanize",
            "src.core.alignment.factory",
            "src.core.alignment.vocal_activity",
            "src.core.alignment.script_detect",
            "src.core.stems",
        }
        for mod in expected_pure:
            self.assertIn(mod, PURE_MODULES)

    def test_all_new_ui_strings_are_translated(self):
        """All UI strings for engine selection and tooltips exist in both ES and EN translation files."""
        es_path = REPO_ROOT / "resources" / "translations" / "easykaraoke_es.ts"
        en_path = REPO_ROOT / "resources" / "translations" / "easykaraoke_en.ts"

        self.assertTrue(es_path.exists())
        self.assertTrue(en_path.exists())

        def get_source_strings(ts_path: Path) -> set[str]:
            tree = ET.parse(ts_path)
            root = tree.getroot()
            sources = set()
            for msg in root.iter("message"):
                src = msg.find("source")
                if src is not None and src.text:
                    sources.add(src.text.strip())
            return sources

        es_sources = get_source_strings(es_path)
        en_sources = get_source_strings(en_path)

        # Current engine selector strings (PLAN_UI_REDISENO U6 dropped obsolete ones).
        critical_new_strings = [
            "Karaoke híbrido (3 modelos, recomendado)",
            "Grafémico (wav2vec2 clásico, reserva)",
            "Fonético / Multilingüe (MMS, reserva)",
            "Motor de alineación:",
        ]

        for s in critical_new_strings:
            self.assertIn(s, es_sources, f"String missing from easykaraoke_es.ts: {s}")
            self.assertIn(s, en_sources, f"String missing from easykaraoke_en.ts: {s}")

    def test_eval_gates_doc_lists_every_cycle_metric(self):
        """EVAL_GATES.md documents every metric exposed by the multilingual alignment cycle."""
        eval_gates_path = (
            REPO_ROOT
            / "build_tools"
            / "auto_sync_spike"
            / "fixtures"
            / "EVAL_GATES.md"
        )
        self.assertTrue(eval_gates_path.exists())
        text = eval_gates_path.read_text(encoding="utf-8")

        required_metrics = [
            "nesting_count",
            "monotonicity_violations",
            "max_word_duration",
            "align_units_kind",
            "align_model_id",
            "unit_dictionary_coverage",
            "wildcard_unit_rate",
            "align_language_source",
            "vocal_activity_coverage_s",
            "unmatched_activity_intervals",
            "stem_role_used",
            "degradation_step",
        ]

        for metric in required_metrics:
            self.assertIn(
                metric,
                text,
                f"Metric '{metric}' is not documented in EVAL_GATES.md",
            )

    def test_requirements_declare_every_runtime_import(self):
        """Core production requirements.txt declares third-party packages used in runtime."""
        req_path = REPO_ROOT / "requirements.txt"
        self.assertTrue(req_path.exists())
        req_text = req_path.read_text(encoding="utf-8").lower()

        core_packages = ["numpy", "scipy", "pyqt6", "whisperx", "torch", "librosa"]
        for pkg in core_packages:
            self.assertIn(
                pkg,
                req_text,
                f"Package '{pkg}' must be declared in requirements.txt",
            )


if __name__ == "__main__":
    unittest.main()
