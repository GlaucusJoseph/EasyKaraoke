"""Load CTC dictionaries for the coverage screen. Never downloads weights here."""

from __future__ import annotations

from typing import Callable

from src.core.alignment.model_registry import MODELS

DictionaryLoader = Callable[[], tuple[dict[str, int], int]]


def _load_mms_fa() -> tuple[dict[str, int], int]:
    from torchaudio.pipelines import MMS_FA

    labels = MMS_FA.get_labels(star=None)
    dictionary = {str(label): index for index, label in enumerate(labels)}
    blank_id = dictionary.get("-", 0)
    return dictionary, blank_id


def _load_whisperx_wav2vec2() -> tuple[dict[str, int], int]:
    import whisperx

    from src.core.alignment.wav2vec2 import _blank_id, _dictionary_labels

    _model, metadata = whisperx.load_align_model(language_code="es", device="cpu")
    dictionary = _dictionary_labels(metadata)
    return dictionary, _blank_id(dictionary)


LOADERS: dict[str, DictionaryLoader] = {
    "mms_fa": _load_mms_fa,
    "whisperx_wav2vec2": _load_whisperx_wav2vec2,
}


def try_load_dictionary(model_id: str) -> tuple[dict[str, int] | None, int, str | None]:
    """Return ``(dictionary, blank_id, skip_reason)``.

    Unknown models and missing optional deps become a skip, not a traceback.
    Weight files are not fetched here: MMS_FA labels live on the bundle object;
    WhisperX uses the already-cached ES align checkpoint if present.
    """
    if model_id not in MODELS:
        return None, 0, f"SKIP: unknown model {model_id!r}"
    loader = LOADERS.get(model_id)
    if loader is None:
        return None, 0, f"SKIP: no coverage-screen loader for {model_id!r}"
    try:
        dictionary, blank_id = loader()
    except ImportError as exc:
        return None, 0, f"SKIP: missing dependency for {model_id}: {exc}"
    except Exception as exc:  # noqa: BLE001
        return None, 0, f"SKIP: could not load dictionary for {model_id}: {exc}"
    return dictionary, blank_id, None
