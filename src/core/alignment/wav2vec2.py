"""Wav2vec2 CTC forced-alignment backend (WhisperX align model + torchaudio)."""

from __future__ import annotations

import os
from typing import Any, Optional, Sequence

from src.core.alignment.base import (
    AlignedToken,
    AlignmentBackend,
    AlignmentError,
    AlignToken,
    TokenAlignment,
)
from src.core.alignment.tokens import extract_token_spans
from src.core.user_errors import QT_TRANSLATE_NOOP

SAMPLE_RATE = 16000
DEFAULT_CHUNK_S = 30.0
DEFAULT_OVERLAP_S = 2.0


def _blank_id(dictionary: dict[str, int]) -> int:
    for key in ("[pad]", "<pad>"):
        if key in dictionary:
            return int(dictionary[key])
    return 0


def _dictionary_labels(metadata: dict) -> dict[str, int]:
    return {str(key).lower(): int(value) for key, value in metadata["dictionary"].items()}


def _token_unit(token: AlignToken) -> str:
    """Canonical alignable unit; ``char`` remains a legacy alias."""
    return (getattr(token, "unit", None) or getattr(token, "char", None) or "")


def _token_dictionary_key(char: str) -> str:
    return "|" if char == " " else char.lower()


def lyric_dictionary_coverage(
    tokens: Sequence[AlignToken],
    dictionary: dict[str, int],
    *,
    blank_id: int = 0,
) -> dict[str, Any]:
    """Count lyric characters that exist in the CTC dictionary (spaces ignored)."""
    total = 0
    in_dictionary = 0
    for token in tokens:
        if token.kind != "lyric":
            continue
        char = _token_unit(token)
        if not char or char == " ":
            continue
        total += 1
        label = dictionary.get(_token_dictionary_key(char))
        if label is not None and label != blank_id:
            in_dictionary += 1
    return {
        "lyric_chars": total,
        "in_dictionary": in_dictionary,
        "oov": total - in_dictionary,
        "in_dictionary_rate": (in_dictionary / total) if total else None,
    }


def _tokens_to_labels(
    tokens: Sequence[AlignToken],
    dictionary: dict[str, int],
    wildcard_id: int,
    blank_id: int,
) -> list[int]:
    labels: list[int] = []
    for token in tokens:
        if token.kind == "star":
            labels.append(wildcard_id)
            continue
        char = _token_unit(token)
        label = dictionary.get(_token_dictionary_key(char), wildcard_id)
        if label == blank_id:
            label = wildcard_id
        labels.append(label)
    return labels


class Wav2Vec2ForcedAlignBackend(AlignmentBackend):
    """One global (or windowed) CTC pass using WhisperX's wav2vec2 align model."""

    def __init__(
        self,
        *,
        chunk_seconds: float = DEFAULT_CHUNK_S,
        overlap_seconds: float = DEFAULT_OVERLAP_S,
    ) -> None:
        self.chunk_seconds = chunk_seconds
        self.overlap_seconds = overlap_seconds
        self._emission_cache: dict[tuple[int, str, str], tuple[Any, Any]] = {}
        self._model_cache: dict[tuple[str, str], tuple[Any, dict]] = {}

    def align_global(
        self,
        audio: Any,
        tokens: Sequence[AlignToken],
        language: str,
        device: str,
        *,
        window: Optional[tuple[float, float]] = None,
        vocal_intervals: Optional[Sequence[tuple[float, float]]] = None,
    ) -> TokenAlignment:
        import numpy as np
        import torch
        import torchaudio

        if not tokens:
            raise AlignmentError(
                QT_TRANSLATE_NOOP("CoreErrors", "There are no tokens to align."),
            )
        if not hasattr(torchaudio.functional, "forced_align"):
            raise AlignmentError(
                QT_TRANSLATE_NOOP(
                    "CoreErrors",
                    "torchaudio.functional.forced_align is not available. torchaudio>=2.2 is "
                    "required (validated pin: 2.8.0).",
                ),
            )

        os.environ.setdefault("HF_HUB_DISABLE_SYMLINKS", "1")
        audio_np = np.asarray(audio, dtype=np.float32).reshape(-1)
        duration = float(len(audio_np) / SAMPLE_RATE)
        window_start, window_end = (0.0, duration) if window is None else window
        if window_end <= window_start:
            raise AlignmentError(
                QT_TRANSLATE_NOOP("CoreErrors", "Empty alignment window [{start}, {end})"),
                start=window_start,
                end=window_end,
            )

        model, metadata = self._load_align_model(language, device)
        dictionary = _dictionary_labels(metadata)
        blank_id = _blank_id(dictionary)
        emissions, frame_times = self._cached_emissions(
            audio_np, model, metadata, language, device
        )
        vocal_mask = None
        if vocal_intervals is not None:
            from src.core.alignment.vocal_activity import is_frame_vocal

            vocal_mask = is_frame_vocal(frame_times, vocal_intervals)
        emissions, wildcard_id = _add_wildcard_column(
            emissions, blank_id, vocal_mask=vocal_mask
        )
        emissions, frame_times = _slice_emissions(
            emissions, frame_times, window_start, window_end
        )
        labels = _tokens_to_labels(tokens, dictionary, wildcard_id, blank_id)
        if emissions.shape[0] < len(labels):
            raise AlignmentError(
                QT_TRANSLATE_NOOP(
                    "CoreErrors",
                    "Not enough emission frames ({frames}) for {tokens} tokens.",
                ),
                frames=emissions.shape[0],
                tokens=len(labels),
            )
        targets = torch.tensor([labels], dtype=torch.long)
        try:
            aligned_labels, scores = torchaudio.functional.forced_align(
                emissions.unsqueeze(0),
                targets,
                blank=blank_id,
            )
        except Exception as exc:  # noqa: BLE001
            raise AlignmentError(
                QT_TRANSLATE_NOOP("CoreErrors", "forced_align failed: {error}"),
                error=exc,
            ) from exc

        spans = extract_token_spans(
            aligned_labels[0].tolist(),
            scores[0].tolist(),
            labels,
        )
        frame_duration = (
            float(np.median(np.diff(frame_times))) if len(frame_times) > 1 else 0.02
        )
        aligned: list[AlignedToken] = []
        for token, span in zip(tokens, spans):
            if span is None:
                continue
            start = float(frame_times[span["frame_start"]])
            end_index = min(span["frame_end"] - 1, len(frame_times) - 1)
            end = min(window_end, float(frame_times[end_index]) + frame_duration)
            if end <= start:
                end = min(window_end, start + frame_duration)
            aligned.append(
                AlignedToken(
                    token=token,
                    start=start,
                    end=end,
                    score=float(span["score"]),
                )
            )
        return TokenAlignment(tokens=aligned, duration=window_end)

    def _load_align_model(self, language: str, device: str):
        cache_key = (language, device)
        cached = self._model_cache.get(cache_key)
        if cached is not None:
            return cached
        try:
            import whisperx
        except ImportError as exc:
            raise AlignmentError(
                QT_TRANSLATE_NOOP(
                    "CoreErrors",
                    "WhisperX is not installed. Install the Auto-sync dependencies (whisperx) "
                    "and try again.",
                ),
            ) from exc
        try:
            model, metadata = whisperx.load_align_model(
                language_code=language, device=device
            )
        except Exception as exc:  # noqa: BLE001
            raise AlignmentError(
                QT_TRANSLATE_NOOP("CoreErrors", "Could not load the alignment model: {error}"),
                error=exc,
            ) from exc
        self._model_cache[cache_key] = (model, metadata)
        return model, metadata

    def _cached_emissions(self, audio, model, metadata, language: str, device: str):
        cache_key = (id(audio), language, device)
        cached = self._emission_cache.get(cache_key)
        if cached is not None:
            return cached
        emissions, frame_times = compute_global_emissions(
            audio,
            model,
            metadata,
            device=device,
            chunk_seconds=self.chunk_seconds,
            overlap_seconds=self.overlap_seconds,
        )
        self._emission_cache[cache_key] = (emissions, frame_times)
        return emissions, frame_times


def _add_wildcard_column(emissions, blank_id: int, vocal_mask=None):
    import torch

    non_blank = torch.ones(emissions.shape[-1], dtype=torch.bool)
    non_blank[blank_id] = False
    wildcard = emissions[:, non_blank].max(dim=-1).values
    if vocal_mask is not None:
        non_vocal = torch.from_numpy(~vocal_mask).to(emissions.device)
        wildcard = torch.where(
            non_vocal,
            torch.maximum(wildcard, emissions[:, blank_id]),
            wildcard,
        )
    return torch.cat((emissions, wildcard.unsqueeze(-1)), dim=-1), emissions.shape[-1]


def _slice_emissions(emissions, frame_times, start_s: float, end_s: float):
    import numpy as np
    import torch

    keep = (frame_times >= start_s) & (frame_times < end_s)
    if not np.any(keep):
        raise AlignmentError(
            QT_TRANSLATE_NOOP("CoreErrors", "No emission frames in [{start}, {end})"),
            start=start_s,
            end=end_s,
        )
    return emissions[torch.from_numpy(keep)], frame_times[keep]


def _model_emissions(model, metadata: dict, waveform, device: str):
    import torch

    lengths = None
    if waveform.shape[-1] < 400:
        lengths = torch.as_tensor([waveform.shape[-1]], device=device)
        waveform = torch.nn.functional.pad(waveform, (0, 400 - waveform.shape[-1]))
    with torch.inference_mode():
        if metadata["type"] == "torchaudio":
            emissions, _ = model(waveform.to(device), lengths=lengths)
        elif metadata["type"] == "huggingface":
            emissions = model(waveform.to(device)).logits
        else:
            raise AlignmentError(
                QT_TRANSLATE_NOOP("CoreErrors", "Unsupported alignment model type: {type}"),
                type=metadata['type'],
            )
    return torch.log_softmax(emissions[0].detach().cpu(), dim=-1)


def compute_global_emissions(
    audio,
    model,
    metadata: dict,
    *,
    device: str,
    chunk_seconds: float = DEFAULT_CHUNK_S,
    overlap_seconds: float = DEFAULT_OVERLAP_S,
):
    """Infer emissions in overlapping chunks and stitch their core regions."""
    import numpy as np
    import torch

    if chunk_seconds <= 0:
        raise ValueError("chunk_seconds must be positive")
    if overlap_seconds < 0 or overlap_seconds >= chunk_seconds:
        raise ValueError("overlap_seconds must be in [0, chunk_seconds)")

    duration = len(audio) / SAMPLE_RATE
    if duration <= chunk_seconds:
        chunks = [(0, len(audio))]
    else:
        step = chunk_seconds - overlap_seconds
        chunks = []
        start = 0.0
        while start < duration:
            end = min(duration, start + chunk_seconds)
            chunks.append((int(start * SAMPLE_RATE), int(end * SAMPLE_RATE)))
            if end >= duration:
                break
            start += step

    emission_parts = []
    time_parts = []
    try:
        for index, (sample_start, sample_end) in enumerate(chunks):
            chunk_audio = (
                torch.from_numpy(audio[sample_start:sample_end]).float().unsqueeze(0)
            )
            emission = _model_emissions(model, metadata, chunk_audio, device)
            chunk_start = sample_start / SAMPLE_RATE
            chunk_end = sample_end / SAMPLE_RATE
            local_times = chunk_start + (
                (np.arange(emission.shape[0], dtype=np.float64) + 0.5)
                * (chunk_end - chunk_start)
                / emission.shape[0]
            )
            keep_start = chunk_start if index == 0 else chunk_start + overlap_seconds / 2.0
            keep_end = (
                chunk_end if index == len(chunks) - 1 else chunk_end - overlap_seconds / 2.0
            )
            keep = (local_times >= keep_start) & (local_times < keep_end)
            if not keep.any():
                raise AlignmentError(
                    QT_TRANSLATE_NOOP(
                        "CoreErrors",
                        "Chunk {chunk} produced no stitchable emission frames",
                    ),
                    chunk=index,
                )
            emission_parts.append(emission[torch.from_numpy(keep)])
            time_parts.append(local_times[keep])
    except AlignmentError:
        raise
    except Exception as exc:  # noqa: BLE001
        raise AlignmentError(
            QT_TRANSLATE_NOOP("CoreErrors", "Could not compute the CTC emission: {error}"),
            error=exc,
        ) from exc

    return torch.cat(emission_parts, dim=0), np.concatenate(time_parts)
