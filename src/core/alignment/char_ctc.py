"""Character CTC forced aligner for HuggingFace ``Wav2Vec2ForCTC`` models.

Default model: ``NextFire/mms-300m-ForcedAligner-karaoke-ja-Latn`` (MMS-300m
fine-tuned on Japanese romaji karaoke timings; CC-BY-NC-SA-4.0, personal use).

Lines are separated by a ``<star>`` wildcard (max over non-blank emissions) so
ad-libs, backing vocals and untranscribed sounds have somewhere to go.
torch / transformers are imported lazily.
"""

from __future__ import annotations

import os
import re
import unicodedata
from dataclasses import dataclass
from typing import Any, Optional, Sequence

SAMPLE_RATE = 16000
DEFAULT_KARAOKE_MODEL = "NextFire/mms-300m-ForcedAligner-karaoke-ja-Latn"
STAR = "<star>"
# Emissions kept per aligner (one song = mix + vocals, plus speed views).
EMISSION_CACHE_SIZE = 4


def romaji_ctc_text(word: str) -> str:
    """Lowercase unaccented ``a-z`` + apostrophe (the karaoke model's alphabet)."""
    text = unicodedata.normalize("NFKD", word or "").lower()
    text = "".join(c for c in text if not unicodedata.combining(c))
    return re.sub(r"[^a-z']", "", text)


@dataclass
class WordSpan:
    start: float
    end: float
    score: float
    # Per-character ``(char, start, end, score)``; used for syllables.
    chars: list[tuple[str, float, float, float]]


class CharCTCAligner:
    """Whole-song (or windowed) CTC forced alignment over word lists."""

    def __init__(
        self,
        model_id: str = DEFAULT_KARAOKE_MODEL,
        *,
        device: Optional[str] = None,
        max_chunk_s: float = 240.0,
        overlap_s: float = 10.0,
        use_word_delimiter: bool = True,
    ) -> None:
        self.model_id = model_id
        self.device = device
        self.max_chunk_s = max_chunk_s
        self.overlap_s = overlap_s
        self.use_word_delimiter = use_word_delimiter
        self._model = None
        self._vocab: dict[str, int] = {}
        self._blank_id = 0
        self._delimiter_id: Optional[int] = None
        # (id(audio), speed) -> (audio, emissions, frame_times). The audio is
        # kept so its id cannot be reused by another array while cached (a
        # freed array's id may be handed to the next song's audio).
        self._cache: dict[tuple[int, float], tuple[Any, Any, Any]] = {}

    # -- model -----------------------------------------------------------
    def _load(self):
        if self._model is not None:
            return
        import torch
        from transformers import AutoModelForCTC, AutoProcessor

        from src.core.alignment.model_source import pretrained_args

        os.environ.setdefault("HF_HUB_DISABLE_SYMLINKS", "1")
        if self.device is None:
            self.device = "cuda" if torch.cuda.is_available() else "cpu"
        source, pin = pretrained_args(self.model_id)
        processor = AutoProcessor.from_pretrained(source, **pin)
        self._processor = processor
        self._vocab = {k.lower(): int(v) for k, v in processor.tokenizer.get_vocab().items()}
        self._blank_id = int(processor.tokenizer.pad_token_id)
        self._delimiter_id = self._vocab.get("|")
        model = AutoModelForCTC.from_pretrained(source, **pin)
        model.to(self.device)
        model.eval()
        if str(self.device).startswith("cuda"):
            model.half()
        self._model = model

    def _forward(self, tensor):
        """Raw logits ``(frames, vocab)`` for one normalized chunk."""
        return self._model(tensor).logits[0]

    def target_chars(self, text: str) -> list[str]:
        """Split one word's CTC text into vocabulary symbols."""
        return [c for c in text if c in self._vocab]

    def emissions(self, audio, speed: float = 1.0):
        """Log-probs ``(frames, vocab+1)`` (last column = wildcard) and frame times.

        ``speed`` != 1 resamples the audio first (time-stretch view); times are
        mapped back to the original clock.
        """
        key = (id(audio), speed)
        cached = self._cache.get(key)
        if cached is not None and cached[0] is audio:
            return cached[1], cached[2]
        import numpy as np
        import torch

        self._load()
        signal = np.asarray(audio, dtype=np.float32).reshape(-1)
        if speed != 1.0:
            import torchaudio.functional as AF

            signal = (
                AF.resample(
                    torch.from_numpy(signal),
                    int(round(SAMPLE_RATE * speed)),
                    SAMPLE_RATE,
                )
                .numpy()
                .astype(np.float32)
            )
        duration = len(signal) / SAMPLE_RATE
        chunks: list[tuple[float, float]] = []
        if duration <= self.max_chunk_s:
            chunks.append((0.0, duration))
        else:
            step = self.max_chunk_s - self.overlap_s
            start = 0.0
            while True:
                end = min(duration, start + self.max_chunk_s)
                chunks.append((start, end))
                if end >= duration:
                    break
                start += step

        parts, times = [], []
        dtype = next(self._model.parameters()).dtype
        with torch.inference_mode():
            for index, (c0, c1) in enumerate(chunks):
                piece = signal[int(c0 * SAMPLE_RATE) : int(c1 * SAMPLE_RATE)]
                piece = (piece - piece.mean()) / (piece.std() + 1e-7)
                tensor = torch.from_numpy(piece).to(self.device, dtype=dtype).unsqueeze(0)
                logits = self._forward(tensor).float()
                log_probs = torch.log_softmax(logits, dim=-1).cpu()
                frames = log_probs.shape[0]
                local = c0 + (np.arange(frames) + 0.5) * (c1 - c0) / frames
                keep_start = c0 if index == 0 else c0 + self.overlap_s / 2
                keep_end = c1 if index == len(chunks) - 1 else c1 - self.overlap_s / 2
                keep = (local >= keep_start) & (local < keep_end)
                parts.append(log_probs[torch.from_numpy(keep)])
                times.append(local[keep])
        emissions = torch.cat(parts)
        frame_times = np.concatenate(times) * speed  # back to original clock
        non_blank = torch.ones(emissions.shape[-1], dtype=torch.bool)
        non_blank[self._blank_id] = False
        if self._delimiter_id is not None:
            non_blank[self._delimiter_id] = False
        wildcard = emissions[:, non_blank].max(dim=-1).values
        emissions = torch.cat([emissions, wildcard.unsqueeze(-1)], dim=-1)
        while len(self._cache) >= EMISSION_CACHE_SIZE:
            self._cache.pop(next(iter(self._cache)))
        self._cache[key] = (audio, emissions, frame_times)
        return emissions, frame_times

    # -- alignment -------------------------------------------------------
    def align_lines(
        self,
        audio,
        lines: Sequence[Sequence[str]],
        *,
        window: Optional[tuple[float, float]] = None,
        speed: float = 1.0,
        line_stars: bool = True,
    ) -> list[list[Optional[WordSpan]]]:
        """Align ``lines`` (lists of CTC texts per word) inside ``window``."""
        import numpy as np
        import torch
        import torchaudio.functional as AF

        emissions, frame_times = self.emissions(audio, speed)
        star_id = emissions.shape[-1] - 1
        if window is not None:
            keep = (frame_times >= window[0]) & (frame_times < window[1])
            emissions = emissions[torch.from_numpy(keep)]
            frame_times = frame_times[keep]

        targets: list[int] = []
        owners: list[Optional[tuple[int, int, str]]] = []

        def push(label: int, owner: Optional[tuple[int, int, str]]):
            targets.append(label)
            owners.append(owner)

        push(star_id, None)
        for line_index, words in enumerate(lines):
            first = True
            for word_index, text in enumerate(words):
                if text == STAR:
                    # Word this model cannot spell (e.g. English for a kana model).
                    push(star_id, (line_index, word_index, STAR))
                    first = False
                    continue
                chars = self.target_chars(text)
                if not chars:
                    continue
                if not first and self.use_word_delimiter and self._delimiter_id is not None:
                    push(self._delimiter_id, None)
                first = False
                for char in chars:
                    push(self._vocab[char], (line_index, word_index, char))
            if line_stars:
                push(star_id, None)
        if line_stars is False:
            push(star_id, None)

        if len(targets) > emissions.shape[0]:
            raise ValueError("more targets than frames")
        path, scores = AF.forced_align(
            emissions.unsqueeze(0).float(),
            torch.tensor([targets], dtype=torch.int32),
            blank=self._blank_id,
        )
        frame_dur = float(np.median(np.diff(frame_times))) if len(frame_times) > 1 else 0.02
        merged = AF.merge_tokens(path[0], scores[0].exp(), blank=self._blank_id)
        if len(merged) != len(targets):
            raise ValueError("CTC path does not cover every target")
        spans = [(m.start, m.end, float(m.score)) for m in merged]

        out: list[list[Optional[WordSpan]]] = [[None] * len(words) for words in lines]
        for span, owner in zip(spans, owners):
            if owner is None or span is None:
                continue
            line_index, word_index, char = owner
            start = float(frame_times[span[0]])
            end = float(frame_times[min(span[1], len(frame_times)) - 1]) + frame_dur
            current = out[line_index][word_index]
            if current is None:
                out[line_index][word_index] = WordSpan(start, end, span[2], [(char, start, end, span[2])])
            else:
                current.chars.append((char, start, end, span[2]))
                current.end = max(current.end, end)
                n = len(current.chars)
                current.score = (current.score * (n - 1) + span[2]) / n
        return out
