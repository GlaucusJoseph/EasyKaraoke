"""Vocal separation for Auto-Sync (PLAN_AUTO_SYNC_HIBRIDO Fase 6).

Wraps ``audio-separator`` (MelBand-Roformer "Kim" vocals model) with an
on-disk cache keyed by input file identity, so a song is separated once.
Benchmarked equal to a hand-made UVR stem for alignment; extra lead-vocal and
de-reverb passes were measured and did not help, so they are not offered.
Imported lazily: without ``audio-separator`` the hybrid engine uses the mix.
"""

from __future__ import annotations

import hashlib
import logging
import os
import threading
from pathlib import Path
from typing import Callable, Optional

from src.core.user_errors import QT_TRANSLATE_NOOP, UserFacingError

logger = logging.getLogger(__name__)

VOCALS_MODEL = "vocals_mel_band_roformer.ckpt"

_SEPARATOR = None
_SEPARATOR_LOCK = threading.Lock()


class SeparationUnavailable(UserFacingError, RuntimeError):
    """``audio-separator`` is not installed or the model could not run."""


def is_available() -> bool:
    try:
        import audio_separator  # noqa: F401

        return True
    except ImportError:
        return False


def default_model_dir() -> Path:
    return Path(
        os.environ.get(
            "EASYKARAOKE_SEPARATION_MODELS",
            Path.home() / ".easykaraoke" / "separation_models",
        )
    )


def _file_key(path: str, model: str) -> str:
    stat = os.stat(path)
    raw = f"{os.path.abspath(path)}|{stat.st_size}|{int(stat.st_mtime)}|{model}"
    return hashlib.sha1(raw.encode("utf-8")).hexdigest()[:16]


def release_separator() -> int:
    """Forget the shared Separator and its loaded model; returns 1 if one was held."""
    global _SEPARATOR
    with _SEPARATOR_LOCK:
        held, _SEPARATOR = _SEPARATOR, None
    return 0 if held is None else 1


def _run_separator(input_path: str, cache_dir: Path, model: str) -> list:
    """Run the shared Separator into ``cache_dir`` (call with the lock held)."""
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
        # load_model() reuses an already-loaded instance, which keeps the
        # output_dir of the first song separated this session; without this
        # the stem is written into another project's cache dir.
        instance = getattr(_SEPARATOR, "model_instance", None)
        if instance is not None:
            instance.output_dir = str(cache_dir)
        return _SEPARATOR.separate(input_path)
    except Exception as exc:  # noqa: BLE001
        raise SeparationUnavailable(
            QT_TRANSLATE_NOOP("CoreErrors", "Separation with {model} failed: {error}"),
            model=model,
            error=exc,
        ) from exc


def separate_vocals(
    input_path: str, cache_dir: str | Path, *, model: str = VOCALS_MODEL
) -> str:
    """Separate the vocals stem; returns its cached path."""
    cache_dir = Path(cache_dir)
    cache_dir.mkdir(parents=True, exist_ok=True)
    target = cache_dir / f"{Path(input_path).stem[:40]}_{_file_key(input_path, model)}_vocals.wav"
    if target.exists():
        return str(target)
    if not is_available():
        raise SeparationUnavailable(
            QT_TRANSLATE_NOOP("CoreErrors", "audio-separator is not installed."),
        )

    # The shared Separator is re-pointed at this song's cache dir: two runs at
    # once would write one song's stem into the other's project (and load the
    # model twice).
    with _SEPARATOR_LOCK:
        outputs = _run_separator(input_path, cache_dir, model)

    chosen = None
    for name in outputs:
        path = Path(name)
        if not path.is_absolute():
            path = cache_dir / path
        if "(vocals)" in path.stem.lower() and chosen is None:
            chosen = path
        else:
            path.unlink(missing_ok=True)
    if chosen is None or not chosen.exists():
        raise SeparationUnavailable(
            QT_TRANSLATE_NOOP("CoreErrors", "{model} did not produce the vocals track: {outputs}"),
            model=model,
            outputs=outputs,
        )
    chosen.replace(target)
    return str(target)


def prepare_vocals(
    mix_path: Optional[str],
    cache_dir: str | Path,
    *,
    progress: Optional[Callable[[str], None]] = None,
) -> Optional[str]:
    """Vocals separated from ``mix_path``, or None if separation is unavailable."""
    if not mix_path:
        return None
    if progress:
        progress("separating")
    try:
        return separate_vocals(mix_path, cache_dir)
    except SeparationUnavailable as exc:
        logger.warning("Vocal separation unavailable: %s", exc)
        return None
