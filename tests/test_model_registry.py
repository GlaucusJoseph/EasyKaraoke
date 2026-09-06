"""Alignment model registry: licenses, unit kinds, and product policy."""

from __future__ import annotations

import os
import subprocess
import sys
import unittest
from pathlib import Path

from src.core.alignment.model_registry import (
    AUTO_TUNING_DISMISSAL_REASON,
    AUTO_TUNING_ENABLED,
    EXTERNAL_DEPENDENCIES,
    MODELS,
    PERSONAL_BUILD,
    PERSONAL_BUILD_REASON,
    PRIMARY_SPIKE_CANDIDATE,
    PRODUCT_REQUIRES_COMMERCIAL_LICENSE,
    SECONDARY_SPIKE_CANDIDATE,
    UNIT_KINDS,
    LicensePolicyError,
    UnknownAlignmentModelError,
    assert_usable_in_product,
    get_external_dependency,
    get_model,
)

REPO_ROOT = Path(__file__).resolve().parents[1]
NOTICES_PATH = REPO_ROOT / "THIRD_PARTY_NOTICES.md"
BLOCKED_IMPORTS = ("torch", "torchaudio", "whisperx", "transformers")


class TestModelRegistry(unittest.TestCase):
    def test_registry_declares_license_for_every_model(self):
        self.assertTrue(MODELS)
        for model_id, spec in MODELS.items():
            self.assertEqual(spec.id, model_id)
            self.assertTrue(spec.license_id.strip())
            self.assertIsInstance(spec.commercial_ok, bool)
            self.assertIsInstance(spec.requires_language, bool)
            self.assertGreater(spec.approx_download_mb, 0)
            self.assertTrue(spec.source_url.startswith("https://"))

    def test_unit_kind_is_known_value(self):
        for spec in MODELS.values():
            self.assertIn(spec.unit_kind, UNIT_KINDS)

    def test_non_commercial_model_rejected_in_product_build(self):
        nc_models = [spec for spec in MODELS.values() if not spec.commercial_ok]
        self.assertTrue(nc_models)
        for spec in nc_models:
            with self.assertRaises(LicensePolicyError):
                assert_usable_in_product(spec.id, requires_commercial=True)
            assert_usable_in_product(spec.id, requires_commercial=False)

    def test_current_policy_allows_non_commercial_models(self):
        self.assertFalse(PRODUCT_REQUIRES_COMMERCIAL_LICENSE)
        assert_usable_in_product("mms_fa")

    def test_unknown_model_is_rejected(self):
        with self.assertRaises(UnknownAlignmentModelError):
            get_model("not_a_real_model")
        with self.assertRaises(UnknownAlignmentModelError):
            assert_usable_in_product("not_a_real_model")

    def test_spike_candidates_are_registered(self):
        self.assertIn(PRIMARY_SPIKE_CANDIDATE, MODELS)
        self.assertIn(SECONDARY_SPIKE_CANDIDATE, MODELS)
        self.assertEqual(MODELS[PRIMARY_SPIKE_CANDIDATE].unit_kind, "romanized")
        self.assertEqual(MODELS[SECONDARY_SPIKE_CANDIDATE].unit_kind, "phoneme")

    def test_third_party_notices_mentions_every_registered_model(self):
        notices = NOTICES_PATH.read_text(encoding="utf-8")
        self.assertTrue(notices)
        for spec in MODELS.values():
            self.assertIn(
                spec.id,
                notices,
                f"{spec.id} missing from THIRD_PARTY_NOTICES.md",
            )
            self.assertIn(
                spec.license_id,
                notices,
                f"{spec.license_id} missing from THIRD_PARTY_NOTICES.md",
            )

    def test_registry_is_pure_no_torch_import(self):
        env = os.environ.copy()
        env["PYTHONPATH"] = os.pathsep.join(
            [str(REPO_ROOT), env.get("PYTHONPATH", "")]
        )
        script = (
            "import sys\n"
            "from src.core.alignment import model_registry\n"
            "blocked = [name for name in "
            f"{BLOCKED_IMPORTS!r} if name in sys.modules]\n"
            "raise SystemExit('blocked:' + ','.join(blocked) if blocked else 0)\n"
        )
        result = subprocess.run(
            [sys.executable, "-c", script],
            cwd=str(REPO_ROOT),
            env=env,
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(result.returncode, 0, result.stderr)


    def test_personal_build_relaxes_installable_ceiling(self):
        """Fase 0: Personal build relaxes packaging ceiling; reason is documented."""
        self.assertTrue(PERSONAL_BUILD)
        self.assertTrue(PERSONAL_BUILD_REASON)
        self.assertIn("personal", PERSONAL_BUILD_REASON.lower())

    def test_espeak_ng_registered_with_license(self):
        """Fase 0: External G2P dependencies are registered with their licenses."""
        self.assertIn("espeak-ng", EXTERNAL_DEPENDENCIES)
        espeak_spec = get_external_dependency("espeak-ng")
        self.assertEqual(espeak_spec.license_id, "GPL-3.0-or-later")
        self.assertIn("GPL", espeak_spec.license_id)

    def test_auto_tuning_flag_is_disabled_by_default(self):
        """Fase 0: Auto-tuning is disabled with explicit dismissal reason."""
        self.assertFalse(AUTO_TUNING_ENABLED)
        self.assertTrue(AUTO_TUNING_DISMISSAL_REASON)
        self.assertIn("fine-tuning", AUTO_TUNING_DISMISSAL_REASON.lower())

    def test_third_party_notices_mentions_espeak_ng(self):
        """Fase 0: THIRD_PARTY_NOTICES.md explicitly documents espeak-ng."""
        notices = NOTICES_PATH.read_text(encoding="utf-8")
        self.assertIn("espeak-ng", notices)
        self.assertIn("GPL-3.0-or-later", notices)


if __name__ == "__main__":
    unittest.main()
