"""Central factory for resolving forced-alignment backends (Fase 4).

Single selection point for alignment engines. Validates licensing and product
policy via model_registry before instantiation.
"""

from __future__ import annotations

from typing import Optional

from src.core.alignment.base import AlignmentBackend
from src.core.alignment.model_registry import assert_usable_in_product
from src.utils.config import get_auto_sync_align_engine, load_config

DEFAULT_ALIGN_ENGINE: str = "grapheme"
RECOMMENDED_VOCALS_ALIGN_ENGINE: str = "karaoke"
SUPPORTED_ALIGN_ENGINES: tuple[str, ...] = ("karaoke", "grapheme", "mms_fa", "phoneme_ipa")


def resolve_alignment_backend(
    engine_name: Optional[str] = None,
    *,
    has_vocals: bool = False,
) -> AlignmentBackend:
    """Resolve and return an AlignmentBackend honoring configuration and licenses."""
    if engine_name is not None:
        selected = engine_name
    else:
        cfg = load_config()
        selected = get_auto_sync_align_engine(
            config_override=cfg, has_vocals=has_vocals
        )
    normalized = (selected or DEFAULT_ALIGN_ENGINE).strip().lower()

    if normalized in ("phoneme_ipa", "phoneme", "ipa"):
        assert_usable_in_product("wav2vec2_lv60_espeak_cv_ft")
        from src.core.alignment.phonemic import PhonemeForcedAlignBackend

        return PhonemeForcedAlignBackend()

    if normalized == "phonetic":
        normalized = "mms_fa"

    if normalized == "mms_fa":
        assert_usable_in_product("mms_fa")
        from src.core.alignment.mms import MMSForcedAlignBackend

        return MMSForcedAlignBackend()

    # Default to proven grapheme wav2vec2 backend
    assert_usable_in_product("whisperx_wav2vec2")
    from src.core.alignment.wav2vec2 import Wav2Vec2ForcedAlignBackend

    return Wav2Vec2ForcedAlignBackend()
