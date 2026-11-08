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

# Build type and packaging ceiling (updated 2026-09-05 for PLAN_AUTO_SYNC_FONEMAS_IPA):
# EasyKaraoke is for personal use by the developer, not distributed to third parties.
# The historical 0 MB bundled weights and no-new-native-binaries ceiling (from Fase 1
# of the previous multilingue cycle) is relaxed for this personal build.
PERSONAL_BUILD = True
PERSONAL_BUILD_REASON = (
    "Personal build (2026-09-05): EasyKaraoke is strictly for personal use by the developer. "
    "Packaging limits (0 MB bundled, no native binaries) are relaxed for this build, allowing "
    "espeak-ng and heavier weights without third-party installer constraints."
)
INSTALLABLE_BUNDLED_WEIGHTS_MB = 2000 if PERSONAL_BUILD else 0
INSTALLABLE_ALLOW_NEW_NATIVE_BINARIES = True if PERSONAL_BUILD else False

# Auto-tuning / fine-tuning flag (decided 2026-09-05 for PLAN_AUTO_SYNC_FONEMAS_IPA):
# Fine-tuning the acoustic model with manual editor corrections was evaluated and ruled out
# in conversation: manual data curation cost outweighs expected benefits.
AUTO_TUNING_ENABLED = False
AUTO_TUNING_DISMISSAL_REASON = (
    "Acoustic model fine-tuning / auto-tuning was evaluated and ruled out on 2026-09-05: "
    "manual dataset curation cost exceeds expected accuracy gain. Not part of this or "
    "future cycles unless explicitly re-evaluated."
)


class LicensePolicyError(Exception):
    """A registered model is not usable under the current product policy."""


class UnknownAlignmentModelError(KeyError):
    """``model_id`` is not in the registry."""


@dataclass(frozen=True)
class ExternalDependencySpec:
    name: str
    role: str
    license_id: str
    notes: str


EXTERNAL_DEPENDENCIES: dict[str, ExternalDependencySpec] = {
    "espeak-ng": ExternalDependencySpec(
        name="espeak-ng",
        role="G2P (phonemizer backend binary)",
        license_id="GPL-3.0-or-later",
        notes=(
            "External system binary used for IPA G2P transcription. Acceptable in "
            "personal, non-distributed builds. If distributed to third parties in the "
            "future, licensing of the combined work must be re-evaluated (BLOCKING)."
        ),
    ),
    "phonemizer": ExternalDependencySpec(
        name="phonemizer",
        role="G2P Python wrapper library",
        license_id="GPL-3.0-or-later",
        notes="Python library interfacing with espeak-ng for multilingual IPA phonemization.",
    ),
}


def get_external_dependency(name: str) -> ExternalDependencySpec:
    try:
        return EXTERNAL_DEPENDENCIES[name]
    except KeyError as exc:
        raise KeyError(f"External dependency {name!r} is not registered") from exc


@dataclass(frozen=True)
class ModelSpec:
    id: str
    unit_kind: str
    license_id: str
    commercial_ok: bool
    requires_language: bool
    approx_download_mb: int
    source_url: str
    # Hugging Face repo + pinned commit. Empty = not a pinned HF download.
    repo_id: str = ""
    revision: str = ""


# Extra HF repos loaded alongside a registered model (e.g. the kana model's
# encoder config). Keep in sync with build_tools/installer/prefetch_models.py.
EXTRA_PINNED_REPOS: dict[str, str] = {
    "reazon-research/japanese-wav2vec2-large": "55969d3700533972fcc4ff0e3747f0bc3c21e4c1",
}


def pinned_revision(repo_id: str) -> str | None:
    """Pinned commit for ``repo_id`` (None = unpinned: latest upstream)."""
    for spec in MODELS.values():
        if spec.repo_id == repo_id and spec.revision:
            return spec.revision
    return EXTRA_PINNED_REPOS.get(repo_id)


def pinned_repos() -> dict[str, str]:
    """Every pinned ``repo_id -> revision`` (update checks, backups)."""
    pins = {s.repo_id: s.revision for s in MODELS.values() if s.repo_id and s.revision}
    pins.update(EXTRA_PINNED_REPOS)
    return pins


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
    "nextfire_mms300m_karaoke_ja": ModelSpec(
        id="nextfire_mms300m_karaoke_ja",
        unit_kind="romanized",
        license_id="CC-BY-NC-SA-4.0",
        commercial_ok=False,
        requires_language=False,
        approx_download_mb=1270,
        source_url="https://huggingface.co/NextFire/mms-300m-ForcedAligner-karaoke-ja-Latn",
        repo_id="NextFire/mms-300m-ForcedAligner-karaoke-ja-Latn",
        revision="2ab2b5f46539ee284703c281f286b01d2410ee12",
    ),
    "sakasegawa_kana_ctc": ModelSpec(
        id="sakasegawa_kana_ctc",
        unit_kind="grapheme",
        license_id="Apache-2.0",
        commercial_ok=True,
        requires_language=True,
        approx_download_mb=1270,
        source_url="https://huggingface.co/sakasegawa/japanese-wav2vec2-large-hiragana-ctc",
        repo_id="sakasegawa/japanese-wav2vec2-large-hiragana-ctc",
        revision="d30d246cd24a225821d03d183de7bb2e769e18df",
    ),
    # Char CTC trained on full song mixes (multilingual). Non-Japanese songs
    # in the karaoke engine (EVAL_MULTI_IDIOMA.md, 2026-11-08).
    "w2vbert_music_lyrics": ModelSpec(
        id="w2vbert_music_lyrics",
        unit_kind="grapheme",
        license_id="MIT",
        commercial_ok=True,
        requires_language=False,
        approx_download_mb=2330,
        source_url="https://huggingface.co/mrfakename/w2v-bert-2.0-music-lyrics-ctc",
        repo_id="mrfakename/w2v-bert-2.0-music-lyrics-ctc",
        revision="1be91455793f86de803ac0707303a0998e423ce1",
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
ACTIVE_PHONEMIC_CANDIDATE = "wav2vec2_lv60_espeak_cv_ft"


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
