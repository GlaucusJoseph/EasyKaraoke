"""Alignment model registry: licenses, unit kinds, and product policy."""

from __future__ import annotations

import os
import subprocess
import sys
import unittest
from pathlib import Path

from src.core.alignment.model_registry import (
    MODELS,
    PRIMARY_SPIKE_CANDIDATE,
    PRODUCT_REQUIRES_COMMERCIAL_LICENSE,
    SECONDARY_SPIKE_CANDIDATE,
    UNIT_KINDS,
    LicensePolicyError,
    UnknownAlignmentModelError,
    assert_usable_in_product,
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


if __name__ == "__main__":
    unittest.main()
