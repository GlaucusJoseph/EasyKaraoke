"""License catalog and product-usability policy for alignment models.

This module is deliberately pure: no torch, torchaudio, whisperx, or
transformers. Product code must go through ``assert_usable_in_product``
before activating a model so a later phase cannot ship a license that
the policy forbids.
"""

from __future__ import annotations

from dataclasses import dataclass

UNIT_KINDS = frozenset({"grapheme", "phoneme", "romanized"})

# EasyKaraoke is free / personal (optional donations). CC-BY-NC models are
# allowed. Flip this single flag if distribution ever becomes commercial.
PRODUCT_REQUIRES_COMMERCIAL_LICENSE = False

# Installable ceiling (Fase 1): weights stay runtime-download, like today.
# Bundling model weights or a new native binary (e.g. espeak-ng) is STOP.
INSTALLABLE_BUNDLED_WEIGHTS_MB = 0
INSTALLABLE_ALLOW_NEW_NATIVE_BINARIES = False


class LicensePolicyError(Exception):
    """A registered model is not usable under the current product policy."""


class UnknownAlignmentModelError(KeyError):
    """``model_id`` is not in the registry."""


@dataclass(frozen=True)
class ModelSpec:
    id: str
    unit_kind: str
    license_id: str
    commercial_ok: bool
    requires_language: bool
    approx_download_mb: int
    source_url: str


MODELS: dict[str, ModelSpec] = {
    "mms_fa": ModelSpec(
        id="mms_fa",
        unit_kind="romanized",
        license_id="CC-BY-NC-4.0",
        commercial_ok=False,
        requires_language=False,
        approx_download_mb=1180,
        source_url=(
            "https://docs.pytorch.org/audio/stable/generated/"
            "torchaudio.pipelines.MMS_FA.html"
        ),
    ),
    "wav2vec2_lv60_espeak_cv_ft": ModelSpec(
        id="wav2vec2_lv60_espeak_cv_ft",
        unit_kind="phoneme",
        license_id="Apache-2.0",
        commercial_ok=True,
        requires_language=True,
        approx_download_mb=1260,
        source_url="https://huggingface.co/facebook/wav2vec2-lv-60-espeak-cv-ft",
    ),
    "whisperx_wav2vec2": ModelSpec(
        id="whisperx_wav2vec2",
        unit_kind="grapheme",
        license_id="Apache-2.0",
        commercial_ok=True,
        requires_language=True,
        approx_download_mb=360,
        source_url="https://github.com/m-bain/whisperX",
    ),
}

PRIMARY_SPIKE_CANDIDATE = "mms_fa"
SECONDARY_SPIKE_CANDIDATE = "wav2vec2_lv60_espeak_cv_ft"


def get_model(model_id: str) -> ModelSpec:
    try:
        return MODELS[model_id]
    except KeyError as exc:
        raise UnknownAlignmentModelError(model_id) from exc


def assert_usable_in_product(
    model_id: str,
    *,
    requires_commercial: bool | None = None,
) -> ModelSpec:
    """Raise ``LicensePolicyError`` if ``model_id`` is forbidden in this build.

    ``requires_commercial`` overrides the single policy constant so tests can
    lock the guard without flipping product policy.
    """
    spec = get_model(model_id)
    commercial_build = (
        PRODUCT_REQUIRES_COMMERCIAL_LICENSE
        if requires_commercial is None
        else requires_commercial
    )
    if commercial_build and not spec.commercial_ok:
        raise LicensePolicyError(
            f"model {spec.id!r} ({spec.license_id}) is not usable in a "
            "commercial product build"
        )
    return spec
