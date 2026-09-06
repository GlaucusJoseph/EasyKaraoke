"""Tests for alignment factory and engine preferences (Fase 4)."""

from __future__ import annotations

import re
import unittest
from pathlib import Path
from unittest.mock import patch

from src.core.alignment import model_registry
from src.core.alignment.factory import (
    DEFAULT_ALIGN_ENGINE,
    RECOMMENDED_VOCALS_ALIGN_ENGINE,
    SUPPORTED_ALIGN_ENGINES,
    resolve_alignment_backend,
)
from src.core.alignment.mms import MMSForcedAlignBackend
from src.core.alignment.phonemic import PhonemeForcedAlignBackend
from src.core.alignment.wav2vec2 import Wav2Vec2ForcedAlignBackend
from src.utils.config import (
    get_auto_sync_align_engine,
    save_auto_sync_align_engine,
)

REPO_ROOT = Path(__file__).resolve().parents[1]


class TestAlignmentFactory(unittest.TestCase):
    def test_default_preference_keeps_grapheme_backend(self):
        """Safety belt: default preference returns the proven grapheme backend."""
        self.assertEqual(DEFAULT_ALIGN_ENGINE, "grapheme")
        backend = resolve_alignment_backend()
        self.assertIsInstance(backend, Wav2Vec2ForcedAlignBackend)

        backend_explicit = resolve_alignment_backend("grapheme")
        self.assertIsInstance(backend_explicit, Wav2Vec2ForcedAlignBackend)

    def test_factory_is_single_selection_point(self):
        """Outside factory.py (and tests/spike), no src/ file switches on engine strings."""
        engine_literals = set(SUPPORTED_ALIGN_ENGINES)
        engine_literals.add("mms_fa")
        engine_literals.add("phonetic")

        pattern = re.compile(
            r'(\bauto_sync_align_engine\b\s*==|backend\s*==\s*["\'](grapheme|phonetic|mms_fa)["\'])'
        )

        violations = []
        for py_path in (REPO_ROOT / "src").rglob("*.py"):
            if py_path.name == "factory.py":
                continue
            text = py_path.read_text(encoding="utf-8")
            if pattern.search(text):
                violations.append(str(py_path.relative_to(REPO_ROOT)))

        self.assertEqual(violations, [])

    def test_factory_rejects_non_commercial_model_when_policy_enforced(self):
        """Factory verifies product usability policy via model_registry."""
        # Temporarily flip policy to commercial-only to verify enforcement
        original_policy = model_registry.PRODUCT_REQUIRES_COMMERCIAL_LICENSE
        try:
            model_registry.PRODUCT_REQUIRES_COMMERCIAL_LICENSE = True
            with self.assertRaises(model_registry.LicensePolicyError):
                resolve_alignment_backend("mms_fa")
        finally:
            model_registry.PRODUCT_REQUIRES_COMMERCIAL_LICENSE = original_policy

    def test_config_migrates_missing_engine_key(self):
        """Missing or unrecognized auto_sync_align_engine defaults safely to 'grapheme'."""
        empty_config: dict = {}
        # If config has no key, get_auto_sync_align_engine returns default
        engine = get_auto_sync_align_engine(config_override=empty_config)
        self.assertEqual(engine, "grapheme")

        invalid_config = {"auto_sync_align_engine": "invalid_engine_name"}
        engine_invalid = get_auto_sync_align_engine(config_override=invalid_config)
        self.assertEqual(engine_invalid, "grapheme")

    def test_recommended_engine_constant_is_phoneme_ipa(self):
        """Phoneme IPA engine is the designated recommended engine when vocals are present."""
        self.assertEqual(RECOMMENDED_VOCALS_ALIGN_ENGINE, "phoneme_ipa")

    def test_get_auto_sync_align_engine_recommends_phoneme_ipa_when_vocals_present(self):
        """When unconfigured in settings, having vocals recommends phoneme_ipa."""
        empty_config: dict = {}
        engine_with_vocals = get_auto_sync_align_engine(
            config_override=empty_config, has_vocals=True
        )
        self.assertEqual(engine_with_vocals, "phoneme_ipa")

        engine_without_vocals = get_auto_sync_align_engine(
            config_override=empty_config, has_vocals=False
        )
        self.assertEqual(engine_without_vocals, "grapheme")

    def test_explicit_user_preference_overrides_stem_recommendation(self):
        """User preference always takes precedence over automatic stem recommendation."""
        # User explicitly wants grapheme
        config_grapheme = {"auto_sync_align_engine": "grapheme"}
        self.assertEqual(
            get_auto_sync_align_engine(config_override=config_grapheme, has_vocals=True),
            "grapheme",
        )

        # User explicitly wants mms_fa
        config_mms = {"auto_sync_align_engine": "mms_fa"}
        self.assertEqual(
            get_auto_sync_align_engine(config_override=config_mms, has_vocals=True),
            "mms_fa",
        )

        # User explicitly wants phoneme_ipa
        config_ipa = {"auto_sync_align_engine": "phoneme_ipa"}
        self.assertEqual(
            get_auto_sync_align_engine(config_override=config_ipa, has_vocals=False),
            "phoneme_ipa",
        )

    def test_resolve_backend_with_has_vocals(self):
        """Factory resolves recommended phoneme_ipa backend when has_vocals=True and unconfigured."""
        with patch("src.core.alignment.factory.load_config", return_value={}):
            backend = resolve_alignment_backend(has_vocals=True)
            self.assertIsInstance(backend, PhonemeForcedAlignBackend)

            backend_no_vocals = resolve_alignment_backend(has_vocals=False)
            self.assertIsInstance(backend_no_vocals, Wav2Vec2ForcedAlignBackend)

    def test_legacy_reserve_backends_remain_resolvable(self):
        """Grapheme and MMS engines remain 100% functional and resolvable as reserve engines."""
        backend_grapheme = resolve_alignment_backend("grapheme")
        self.assertIsInstance(backend_grapheme, Wav2Vec2ForcedAlignBackend)

        backend_mms = resolve_alignment_backend("mms_fa")
        self.assertIsInstance(backend_mms, MMSForcedAlignBackend)

        backend_ipa = resolve_alignment_backend("phoneme_ipa")
        self.assertIsInstance(backend_ipa, PhonemeForcedAlignBackend)


if __name__ == "__main__":
    unittest.main()
