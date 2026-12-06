"""wav2vec2-espeak IPA phonemic forced alignment backend.

Imports torch, torchaudio, and transformers lazily inside methods so module
import remains fast and pure.
"""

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
from src.core.alignment.g2p import (
    ESPEAK_BLANK_ID,
    ESPEAK_STAR_ID,
    prepare_phonemic_tokens,
    wildcard_unit_rate,
)
from src.core.alignment.tokens import extract_token_spans
from src.core.user_errors import QT_TRANSLATE_NOOP

DEFAULT_CHUNK_S: float = 30.0
DEFAULT_OVERLAP_S: float = 2.0
SAMPLE_RATE: int = 16000


class PhonemeForcedAlignBackend(AlignmentBackend):
    """Multilingual forced alignment backend using wav2vec2-lv-60-espeak-cv-ft.

    Requires an isolated vocals stem for alignment accuracy.
    """

    kind: str = "phoneme"
    model_id: str = "wav2vec2_lv60_espeak_cv_ft"
    requires_vocals: bool = True

    def __init__(
        self,
        *,
        model: Any = None,
        chunk_seconds: float = DEFAULT_CHUNK_S,
        overlap_seconds: float = DEFAULT_OVERLAP_S,
    ) -> None:
        self._model = model
        self.chunk_seconds = chunk_seconds
        self.overlap_seconds = overlap_seconds
        self._emission_cache: dict[int, tuple[Any, Any]] = {}
        self.last_wildcard_rate: float = 0.0

    def _get_model(self, device: str = "cpu"):
        if self._model is not None:
            return self._model

        try:
            from transformers import Wav2Vec2ForCTC
        except ImportError as exc:
            raise AlignmentError(
                QT_TRANSLATE_NOOP(
                    "CoreErrors",
                    "transformers is not installed. Install the wav2vec2-espeak dependencies.",
                ),
            ) from exc

        try:
            # Pinned like the registry models; kept out of model_registry
            # because that list is what the installer prefetches, and this
            # backend is personal-use only (GPL espeak-ng).
            self._model = Wav2Vec2ForCTC.from_pretrained(
                "facebook/wav2vec2-lv-60-espeak-cv-ft",
                revision="ae45363bf3413b374fecd9dc8bc1df0e24c3b7f4",
            )
            self._model.to(device)
            self._model.eval()
        except Exception as exc:  # noqa: BLE001
            raise AlignmentError(
                QT_TRANSLATE_NOOP(
                    "CoreErrors",
                    "Could not load the wav2vec2-espeak model: {error}",
                ),
                error=exc,
            ) from exc

        return self._model

    def _compute_emissions(self, audio_np, device: str = "cpu"):
        import numpy as np
        import torch

        audio_id = id(audio_np)
        cached = self._emission_cache.get(audio_id)
        if cached is not None:
            return cached

        model = self._get_model(device)
        duration = float(len(audio_np) / SAMPLE_RATE)
        step = self.chunk_seconds - self.overlap_seconds
        chunks: list[tuple[int, int]] = []
        start = 0.0

        if duration <= self.chunk_seconds:
            chunks.append((0, len(audio_np)))
        else:
            while start < duration:
                end = min(duration, start + self.chunk_seconds)
                chunks.append((int(start * SAMPLE_RATE), int(end * SAMPLE_RATE)))
                if end >= duration:
                    break
                start += step

        emission_parts = []
        time_parts = []

        with torch.no_grad():
            for idx, (s_start, s_end) in enumerate(chunks):
                chunk = (
                    torch.from_numpy(audio_np[s_start:s_end])
                    .float()
                    .unsqueeze(0)
                    .to(device)
                )
                output = model(chunk)
                logits = getattr(output, "logits", output)
                em = torch.log_softmax(logits[0], dim=-1).detach().cpu()

                chunk_start = s_start / SAMPLE_RATE
                chunk_end = s_end / SAMPLE_RATE
                num_frames = em.shape[0]
                local_times = chunk_start + (
                    (np.arange(num_frames, dtype=np.float64) + 0.5)
                    * (chunk_end - chunk_start)
                    / num_frames
                )

                keep_start = (
                    chunk_start
                    if idx == 0
                    else chunk_start + self.overlap_seconds / 2.0
                )
                keep_end = (
                    chunk_end
                    if idx == len(chunks) - 1
                    else chunk_end - self.overlap_seconds / 2.0
                )
                keep = (local_times >= keep_start) & (local_times < keep_end)

                if not np.any(keep):
                    raise AlignmentError(
                        QT_TRANSLATE_NOOP(
                            "CoreErrors",
                            "Chunk {chunk} produced no stitchable emission frames",
                        ),
                        chunk=idx,
                    )

                emission_parts.append(em[torch.from_numpy(keep)])
                time_parts.append(local_times[keep])

        raw_emissions = torch.cat(emission_parts, dim=0)
        times = np.concatenate(time_parts)

        # Dynamic wildcard: enhance ESPEAK_STAR_ID (<unk>, index 3) with max over non-blank
        vocab_size = raw_emissions.shape[-1]
        non_blank = torch.ones(vocab_size, dtype=torch.bool)
        non_blank[ESPEAK_BLANK_ID] = False
        wildcard_vals = raw_emissions[:, non_blank].max(dim=-1).values

        emissions = raw_emissions.clone()
        emissions[:, ESPEAK_STAR_ID] = torch.maximum(
            emissions[:, ESPEAK_STAR_ID],
            wildcard_vals,
        )

        self._emission_cache[audio_id] = (emissions, times)
        return emissions, times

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
                    "torchaudio.functional.forced_align is not available.",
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

        emissions, frame_times = self._compute_emissions(audio_np, device=device)
        keep = (frame_times >= window_start) & (frame_times < window_end)
        if not np.any(keep):
            raise AlignmentError(
                QT_TRANSLATE_NOOP("CoreErrors", "No emission frames in [{start}, {end})"),
                start=window_start,
                end=window_end,
            )

        win_emissions = emissions[torch.from_numpy(keep)].clone()
        win_times = frame_times[keep]

        if vocal_intervals is not None:
            from src.core.alignment.vocal_activity import is_frame_vocal

            vocal_mask = is_frame_vocal(win_times, vocal_intervals)
            non_vocal = torch.from_numpy(~vocal_mask)
            win_emissions[:, ESPEAK_STAR_ID] = torch.where(
                non_vocal,
                torch.maximum(
                    win_emissions[:, ESPEAK_STAR_ID],
                    win_emissions[:, ESPEAK_BLANK_ID],
                ),
                win_emissions[:, ESPEAK_STAR_ID],
            )

        filtered_tokens, target_ids = prepare_phonemic_tokens(tokens)
        self.last_wildcard_rate = wildcard_unit_rate(filtered_tokens, target_ids)
        if len(target_ids) < 2:
            raise AlignmentError(
                QT_TRANSLATE_NOOP("CoreErrors", "Not enough usable tokens to align."),
            )

        if win_emissions.shape[0] < len(target_ids):
            raise AlignmentError(
                QT_TRANSLATE_NOOP(
                    "CoreErrors",
                    "Not enough emission frames ({frames}) for {tokens} tokens.",
                ),
                frames=win_emissions.shape[0],
                tokens=len(target_ids),
            )

        targets = torch.tensor([target_ids], dtype=torch.int32)
        try:
            aligned_labels, scores = torchaudio.functional.forced_align(
                win_emissions.unsqueeze(0),
                targets,
                blank=ESPEAK_BLANK_ID,
            )
        except Exception as exc:  # noqa: BLE001
            raise AlignmentError(
                QT_TRANSLATE_NOOP("CoreErrors", "forced_align failed: {error}"),
                error=exc,
            ) from exc

        spans = extract_token_spans(
            aligned_labels[0].tolist(),
            scores[0].tolist(),
            target_ids,
        )

        frame_duration = (
            float(np.median(np.diff(win_times))) if len(win_times) > 1 else 0.02
        )
        aligned: list[AlignedToken] = []

        for token, span in zip(filtered_tokens, spans):
            if span is None:
                continue
            start = float(win_times[span["frame_start"]])
            end_index = min(span["frame_end"] - 1, len(win_times) - 1)
            end = min(window_end, float(win_times[end_index]) + frame_duration)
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

        return TokenAlignment(
            tokens=aligned, duration=window_end, unit_kind="phoneme"
        )
