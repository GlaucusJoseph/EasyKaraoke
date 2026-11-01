"""First-class stem roles, validation against mix clock, and deterministic resolution."""

from __future__ import annotations

import logging
import os
from dataclasses import dataclass
from enum import Enum
from typing import Any, Callable, Optional

from src.core.user_errors import QT_TRANSLATE_NOOP, UserFacingError


class AutoSyncError(UserFacingError):
    """WhisperX auto-sync failed (deps, OOM, audio, or align)."""


class VocalsRequiredError(AutoSyncError):
    """Raised when an alignment engine requires a vocals stem that is missing or rejected."""

logger = logging.getLogger(__name__)

DEFAULT_VOCALS_DURATION_TOLERANCE_S = 1.0
DEFAULT_VOCALS_OFFSET_MAX_S = 15.0
DEFAULT_VOCALS_OFFSET_MIN_CONFIDENCE = 0.25


class StemRole(str, Enum):
    """The three canonical stem roles in a project."""

    MIX = "mix"
    VOCALS = "vocals"
    MUSIC = "music"


@dataclass
class StemSet:
    """Paths to the three first-class stems (mix, vocals, music)."""

    mix: Optional[str] = None
    vocals: Optional[str] = None
    music: Optional[str] = None

    def get(self, role: StemRole | str) -> Optional[str]:
        role_str = role.value if isinstance(role, StemRole) else str(role)
        if role_str == StemRole.MIX.value:
            return self.mix
        if role_str == StemRole.VOCALS.value:
            return self.vocals
        if role_str == StemRole.MUSIC.value:
            return self.music
        return None

    def to_dict(self) -> dict[str, Optional[str]]:
        return {
            "mix": self.mix,
            "vocals": self.vocals,
            "music": self.music,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> StemSet:
        return cls(
            mix=data.get("mix"),
            vocals=data.get("vocals"),
            music=data.get("music"),
        )


@dataclass(frozen=True)
class StemValidationResult:
    """Validation verdict for a stem against the mix clock."""

    role: StemRole
    path: Optional[str]
    is_valid: bool
    reject_reason: Optional[str] = None
    offset_s: Optional[float] = None
    confidence: float = 0.0
    duration_s: Optional[float] = None
    mix_duration_s: Optional[float] = None


@dataclass(frozen=True)
class SyncAudioChoice:
    """Resolved stem for alignment with coherence metadata."""

    path: str
    audio_source: str  # "main" | "vocals" for backward compatibility
    stem_role_used: str = "mix"  # "mix" | "vocals"
    vocals_coherent: Optional[bool] = None
    reject_reason: Optional[str] = None
    mix_duration_s: Optional[float] = None
    vocals_duration_s: Optional[float] = None
    vocals_offset_estimated_s: Optional[float] = None
    vocals_offset_confidence: Optional[float] = None
    vocals_offset_applied: bool = False

    def to_report(self) -> dict:
        return {
            "stem_role_used": self.stem_role_used,
            "vocals_coherent": self.vocals_coherent,
            "vocals_reject_reason": self.reject_reason,
            "mix_duration_s": self.mix_duration_s,
            "vocals_duration_s": self.vocals_duration_s,
            "vocals_offset_estimated_s": self.vocals_offset_estimated_s,
            "vocals_offset_confidence": self.vocals_offset_confidence,
            "vocals_offset_applied": self.vocals_offset_applied,
        }


def validate_stem_against_mix(
    mix_path: str,
    stem_path: str,
    role: StemRole = StemRole.VOCALS,
    *,
    duration_tolerance_s: float = DEFAULT_VOCALS_DURATION_TOLERANCE_S,
    max_offset_s: float = DEFAULT_VOCALS_OFFSET_MAX_S,
    min_confidence: float = DEFAULT_VOCALS_OFFSET_MIN_CONFIDENCE,
    duration_fn: Optional[Callable[[str], Optional[float]]] = None,
    load_audio_fn: Optional[Callable[[str], Any]] = None,
    offset_estimator_fn: Optional[Callable[..., tuple[Optional[float], float]]] = None,
    sample_rate: int = 16000,
    isfile_fn: Optional[Callable[[str], bool]] = None,
) -> StemValidationResult:
    """Validate a vocals or music stem against the mix clock.

    Checks duration similarity and cross-correlation offset.
    """
    check_file = isfile_fn or os.path.isfile
    if not stem_path or not check_file(stem_path):
        return StemValidationResult(
            role=role,
            path=stem_path,
            is_valid=False,
            reject_reason="file_not_found",
        )
    if not mix_path or not check_file(mix_path):
        return StemValidationResult(
            role=role,
            path=stem_path,
            is_valid=False,
            reject_reason="mix_not_found",
        )

    if duration_fn is None:
        from src.core.media import get_media_duration

        duration_fn = get_media_duration

    mix_duration = duration_fn(mix_path)
    stem_duration = duration_fn(stem_path)

    if mix_duration is None or stem_duration is None:
        return StemValidationResult(
            role=role,
            path=stem_path,
            is_valid=False,
            reject_reason="duration_probe_failed",
            mix_duration_s=mix_duration,
            duration_s=stem_duration,
        )

    if abs(stem_duration - mix_duration) > duration_tolerance_s:
        return StemValidationResult(
            role=role,
            path=stem_path,
            is_valid=False,
            reject_reason="duration_mismatch",
            mix_duration_s=mix_duration,
            duration_s=stem_duration,
        )

    if offset_estimator_fn is None:
        from src.core.alignment.audio_align import estimate_stem_offset

        offset_estimator_fn = estimate_stem_offset

    if load_audio_fn is None:
        from src.core.auto_sync import _load_align_audio

        load_audio_fn = _load_align_audio

    try:
        mix_waveform = load_audio_fn(mix_path)
        stem_waveform = load_audio_fn(stem_path)
        offset_s, confidence = offset_estimator_fn(
            mix_waveform,
            stem_waveform,
            sample_rate,
        )
    except Exception as exc:  # noqa: BLE001
        logger.warning("Stem offset estimation failed: %s", exc)
        return StemValidationResult(
            role=role,
            path=stem_path,
            is_valid=False,
            reject_reason="offset_unreliable",
            mix_duration_s=mix_duration,
            duration_s=stem_duration,
        )

    if offset_s is None or confidence < min_confidence:
        return StemValidationResult(
            role=role,
            path=stem_path,
            is_valid=False,
            reject_reason="offset_unreliable",
            offset_s=offset_s,
            confidence=confidence,
            mix_duration_s=mix_duration,
            duration_s=stem_duration,
        )

    if abs(offset_s) > max_offset_s:
        return StemValidationResult(
            role=role,
            path=stem_path,
            is_valid=False,
            reject_reason="offset_out_of_range",
            offset_s=offset_s,
            confidence=confidence,
            mix_duration_s=mix_duration,
            duration_s=stem_duration,
        )

    return StemValidationResult(
        role=role,
        path=stem_path,
        is_valid=True,
        offset_s=offset_s,
        confidence=confidence,
        mix_duration_s=mix_duration,
        duration_s=stem_duration,
    )


def resolve_stems_for_alignment(
    stems: StemSet,
    *,
    align_engine: Optional[str] = None,
    duration_tolerance_s: float = DEFAULT_VOCALS_DURATION_TOLERANCE_S,
    max_offset_s: float = DEFAULT_VOCALS_OFFSET_MAX_S,
    min_confidence: float = DEFAULT_VOCALS_OFFSET_MIN_CONFIDENCE,
    duration_fn: Optional[Callable[[str], Optional[float]]] = None,
    load_audio_fn: Optional[Callable[[str], Any]] = None,
    offset_estimator_fn: Optional[Callable[..., tuple[Optional[float], float]]] = None,
    sample_rate: int = 16000,
    isfile_fn: Optional[Callable[[str], bool]] = None,
) -> SyncAudioChoice:
    """Deterministic selection of the audio track for Auto-sync.

    Selection policy:
    1. Music stem is NEVER selected for alignment.
    2. If vocals stem is present and valid against mix clock -> use vocals.
    3. If vocals stem is invalid or rejected -> fall back to mix with typed reason
       (EXCEPT for 'phoneme_ipa', which raises VocalsRequiredError).
    4. If only mix is present -> use mix (or raise VocalsRequiredError if phoneme_ipa).
    5. If only vocals is present -> use vocals.
    6. If neither mix nor vocals is present -> raise AutoSyncError.
    """
    check_file = isfile_fn or os.path.isfile
    mix_file = stems.mix
    vocals_file = stems.vocals

    mix_ok = bool(mix_file and check_file(mix_file))
    vocals_ok = bool(vocals_file and check_file(vocals_file))

    if not vocals_ok:
        if align_engine == "phoneme_ipa":
            raise VocalsRequiredError(
                QT_TRANSLATE_NOOP(
                    "CoreErrors",
                    "The IPA phonetic engine ('phoneme_ipa') requires the vocals track. "
                    "Provide the separated vocals track (UVR) to use this engine.",
                ),
            )
        if mix_ok:
            return SyncAudioChoice(
                path=mix_file,  # type: ignore[arg-type]
                audio_source="main",
                stem_role_used="mix",
            )
        raise AutoSyncError(
            QT_TRANSLATE_NOOP("CoreErrors", "Audio file not found: {path}"),
            path=vocals_file or mix_file,
        )

    if not mix_ok:
        return SyncAudioChoice(
            path=vocals_file,  # type: ignore[arg-type]
            audio_source="vocals",
            stem_role_used="vocals",
        )

    # Both mix and vocals exist: validate vocals against mix
    validation = validate_stem_against_mix(
        mix_path=mix_file,  # type: ignore[arg-type]
        stem_path=vocals_file,  # type: ignore[arg-type]
        role=StemRole.VOCALS,
        duration_tolerance_s=duration_tolerance_s,
        max_offset_s=max_offset_s,
        min_confidence=min_confidence,
        duration_fn=duration_fn,
        load_audio_fn=load_audio_fn,
        offset_estimator_fn=offset_estimator_fn,
        sample_rate=sample_rate,
        isfile_fn=isfile_fn,
    )

    if validation.is_valid:
        return SyncAudioChoice(
            path=vocals_file,  # type: ignore[arg-type]
            audio_source="vocals",
            stem_role_used="vocals",
            vocals_coherent=True,
            mix_duration_s=validation.mix_duration_s,
            vocals_duration_s=validation.duration_s,
            vocals_offset_estimated_s=validation.offset_s,
            vocals_offset_confidence=validation.confidence,
            vocals_offset_applied=True,
        )

    if align_engine == "phoneme_ipa":
        raise VocalsRequiredError(
            QT_TRANSLATE_NOOP(
                "CoreErrors",
                "The IPA phonetic engine ('phoneme_ipa') requires a consistent vocals track, "
                "but it was rejected: {reason}",
            ),
            reason=validation.reject_reason,
        )

    logger.warning(
        "Auto-sync: vocals rejected (%s); falling back to mix",
        validation.reject_reason,
    )
    return SyncAudioChoice(
        path=mix_file,  # type: ignore[arg-type]
        audio_source="main",
        stem_role_used="mix",
        vocals_coherent=False,
        reject_reason=validation.reject_reason,
        mix_duration_s=validation.mix_duration_s,
        vocals_duration_s=validation.duration_s,
        vocals_offset_estimated_s=validation.offset_s,
        vocals_offset_confidence=validation.confidence,
        vocals_offset_applied=False,
    )
