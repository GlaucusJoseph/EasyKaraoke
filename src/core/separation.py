"""Vocal separation for Auto-Sync (PLAN_AUTO_SYNC_HIBRIDO Fase 6).

Wraps ``audio-separator`` (UVR models; Roformer family) with an on-disk cache
keyed by input file identity + model, so a song is separated once.
Imported lazily: the app runs without ``audio-separator`` installed (the
hybrid engine then uses the user's stem or the mix only).
"""

from __future__ import annotations

import hashlib
import logging
import os
from pathlib import Path
from typing import Callable, Optional

logger = logging.getLogger(__name__)

VOCALS_MODEL = "vocals_mel_band_roformer.ckpt"
LEAD_MODEL = "mel_band_roformer_karaoke_becruily.ckpt"
DEREVERB_MODEL = "deverb_bs_roformer_8_384dim_10depth.ckpt"

# Output stem holding what we want for each model.
_WANTED_STEM = {
    VOCALS_MODEL: "vocals",
    LEAD_MODEL: "vocals",
    DEREVERB_MODEL: "noreverb",
}

_SEPARATOR = None


class SeparationUnavailable(RuntimeError):
    """``audio-separator`` is not installed or the model could not run."""


def is_available() -> bool:
    try:
        import audio_separator  # noqa: F401

        return True
    except ImportError:
        return False


def default_model_dir() -> Path:
    return Path(os.environ.get("EASYKARAOKE_SEPARATION_MODELS", Path.home() / ".easykaraoke" / "separation_models"))


def _file_key(path: str, model: str) -> str:
    stat = os.stat(path)
    raw = f"{os.path.abspath(path)}|{stat.st_size}|{int(stat.st_mtime)}|{model}"
    return hashlib.sha1(raw.encode("utf-8")).hexdigest()[:16]


def separate_stem(
    input_path: str,
    model: str,
    cache_dir: str | Path,
    *,
    stem: Optional[str] = None,
) -> str:
    """Run one separation model; returns the cached path of the wanted stem."""
    cache_dir = Path(cache_dir)
    cache_dir.mkdir(parents=True, exist_ok=True)
    wanted = (stem or _WANTED_STEM.get(model, "vocals")).lower()
    target = cache_dir / f"{Path(input_path).stem[:40]}_{_file_key(input_path, model)}_{wanted}.wav"
    if target.exists():
        return str(target)
    if not is_available():
        raise SeparationUnavailable("audio-separator no está instalado.")

    global _SEPARATOR
    try:
        from audio_separator.separator import Separator

        if _SEPARATOR is None:
            _SEPARATOR = Separator(
                output_dir=str(cache_dir),
                model_file_dir=str(default_model_dir()),
                output_format="WAV",
                log_level=logging.WARNING,
            )
        _SEPARATOR.output_dir = str(cache_dir)
        _SEPARATOR.load_model(model_filename=model)
        outputs = _SEPARATOR.separate(input_path)
    except Exception as exc:  # noqa: BLE001
        raise SeparationUnavailable(f"Separación con {model} falló: {exc}") from exc

    chosen = None
    for name in outputs:
        path = Path(name)
        if not path.is_absolute():
            path = cache_dir / path
        label = path.stem.lower()
        if f"({wanted})" in label and chosen is None:
            chosen = path
        else:
            path.unlink(missing_ok=True)
    if chosen is None:
        raise SeparationUnavailable(f"{model} no produjo el stem {wanted!r}: {outputs}")
    chosen.replace(target)
    return str(target)


def prepare_vocals(
    mix_path: Optional[str],
    cache_dir: str | Path,
    *,
    user_vocals: Optional[str] = None,
    lead_only: bool = False,
    dereverb: bool = False,
    progress: Optional[Callable[[str], None]] = None,
) -> Optional[str]:
    """Vocals stem for alignment: the user's stem, or separated from the mix.

    ``lead_only`` / ``dereverb`` add the karaoke (lead vs backing) and
    de-reverb passes. Returns None when nothing can be produced.
    """
    source = user_vocals
    try:
        if source is None:
            if not mix_path:
                return None
            if progress:
                progress("separating")
            source = separate_stem(mix_path, VOCALS_MODEL, cache_dir)
        if lead_only:
            if progress:
                progress("separating")
            source = separate_stem(source, LEAD_MODEL, cache_dir)
        if dereverb:
            if progress:
                progress("separating")
            source = separate_stem(source, DEREVERB_MODEL, cache_dir)
    except SeparationUnavailable as exc:
        logger.warning("Vocal separation unavailable: %s", exc)
        return user_vocals
    return source
