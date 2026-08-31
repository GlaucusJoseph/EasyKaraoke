#!/usr/bin/env python3
"""Spike: one global wav2vec2 CTC forced alignment with ``<star>`` gaps."""

from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import torch

SPIKE_DIR = Path(__file__).resolve().parent
REPO_ROOT = SPIKE_DIR.parents[1]
sys.path.insert(0, str(REPO_ROOT))
sys.path.insert(0, str(SPIKE_DIR))

from metrics import summarize_run  # noqa: E402

from src.core.auto_sync import _sanitize_text_for_ctc  # noqa: E402
from src.models import LyricsModel, WordTiming  # noqa: E402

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


def _add_wildcard_column(emissions: torch.Tensor, blank_id: int) -> tuple[torch.Tensor, int]:
    non_blank = torch.ones(emissions.shape[-1], dtype=torch.bool)
    non_blank[blank_id] = False
    wildcard = emissions[:, non_blank].max(dim=-1).values
    return torch.cat((emissions, wildcard.unsqueeze(-1)), dim=-1), emissions.shape[-1]


def _model_emissions(model, metadata: dict, waveform: torch.Tensor, device: str) -> torch.Tensor:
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
            raise RuntimeError(f"Unsupported align model type: {metadata['type']}")
    return torch.log_softmax(emissions[0].detach().cpu(), dim=-1)


def compute_global_emissions(
    audio: np.ndarray,
    model,
    metadata: dict,
    *,
    device: str,
    chunk_seconds: float = DEFAULT_CHUNK_S,
    overlap_seconds: float = DEFAULT_OVERLAP_S,
) -> tuple[torch.Tensor, np.ndarray]:
    """Infer emissions in overlapping chunks and stitch their core regions."""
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
    for index, (sample_start, sample_end) in enumerate(chunks):
        chunk_audio = torch.from_numpy(audio[sample_start:sample_end]).float().unsqueeze(0)
        emission = _model_emissions(model, metadata, chunk_audio, device)
        chunk_start = sample_start / SAMPLE_RATE
        chunk_end = sample_end / SAMPLE_RATE
        local_times = chunk_start + (
            (np.arange(emission.shape[0], dtype=np.float64) + 0.5)
            * (chunk_end - chunk_start)
            / emission.shape[0]
        )
        keep_start = chunk_start if index == 0 else chunk_start + overlap_seconds / 2.0
        keep_end = chunk_end if index == len(chunks) - 1 else chunk_end - overlap_seconds / 2.0
        keep = (local_times >= keep_start) & (local_times < keep_end)
        if not keep.any():
            raise RuntimeError(f"Chunk {index} produced no stitchable emission frames")
        emission_parts.append(emission[torch.from_numpy(keep)])
        time_parts.append(local_times[keep])

    return torch.cat(emission_parts, dim=0), np.concatenate(time_parts)


def build_target_sequence(
    blocks,
    dictionary: dict[str, int],
    wildcard_id: int,
    blank_id: int = 0,
) -> tuple[torch.Tensor, list[dict]]:
    """Build CTC labels and metadata while inserting wildcard star tokens."""
    labels: list[int] = []
    metadata: list[dict] = []

    def add_star() -> None:
        labels.append(wildcard_id)
        metadata.append({"kind": "star"})

    def add_char(char: str, block_id: int, word_index: int | None) -> None:
        key = "|" if char == " " else char.lower()
        label = dictionary.get(key, wildcard_id)
        if label == blank_id:
            label = wildcard_id
        labels.append(label)
        metadata.append(
            {
                "kind": "lyric",
                "block_id": block_id,
                "word_index": word_index,
                "char": char,
            }
        )

    add_star()
    for block in blocks:
        clean_words = [
            _sanitize_text_for_ctc(word) for word in block.get_words()
        ]
        clean_words = [word for word in clean_words if word]
        if not clean_words:
            continue
        for word_index, word in enumerate(clean_words):
            for char in word:
                add_char(char, block.id, word_index)
            if word_index < len(clean_words) - 1:
                add_char(" ", block.id, None)
        add_star()

    if len(labels) <= 2:
        raise ValueError("No usable lyric tokens")
    return torch.tensor([labels], dtype=torch.long), metadata


def extract_token_spans(
    path_labels: torch.Tensor,
    path_scores: torch.Tensor,
    target_labels: torch.Tensor,
) -> list[dict | None]:
    """Recover sequential target spans from the frame-wise CTC path."""
    labels = path_labels.tolist()
    scores = path_scores.tolist()
    spans: list[dict | None] = []
    cursor = 0
    for target in target_labels.tolist():
        while cursor < len(labels) and labels[cursor] != target:
            cursor += 1
        if cursor >= len(labels):
            spans.append(None)
            continue
        start = cursor
        while cursor < len(labels) and labels[cursor] == target:
            cursor += 1
        spans.append(
            {
                "frame_start": start,
                "frame_end": cursor,
                "score": float(np.mean(scores[start:cursor])),
            }
        )
    return spans


def _segment_result(blocks, token_metadata: list[dict], token_spans: list[dict | None], frame_times: np.ndarray, duration: float) -> dict:
    by_block: dict[int, dict] = {}
    for metadata, span in zip(token_metadata, token_spans):
        if metadata.get("kind") != "lyric" or span is None:
            continue
        block_id = metadata["block_id"]
        entry = by_block.setdefault(
            block_id,
            {"spans": [], "words": {}},
        )
        start = float(frame_times[span["frame_start"]])
        end_index = min(span["frame_end"] - 1, len(frame_times) - 1)
        frame_duration = (
            float(np.median(np.diff(frame_times))) if len(frame_times) > 1 else 0.02
        )
        end = min(duration, float(frame_times[end_index]) + frame_duration)
        entry["spans"].append((start, end))
        word_index = metadata.get("word_index")
        if word_index is not None:
            entry["words"].setdefault(word_index, []).append((start, end))

    segments = []
    for block in blocks:
        entry = by_block.get(block.id)
        if not entry or not entry["spans"]:
            continue
        words = []
        for word_index, timings in sorted(entry["words"].items()):
            words.append(
                {
                    "word": block.get_words()[word_index],
                    "start": min(start for start, _ in timings),
                    "end": max(end for _, end in timings),
                }
            )
        segments.append(
            {
                "_block_id": block.id,
                "text": block.text,
                "start": min(start for start, _ in entry["spans"]),
                "end": max(end for _, end in entry["spans"]),
                "words": words,
            }
        )
    return {"segments": segments}


def _pseudo_blocks(result: dict, blocks) -> list[SimpleNamespace]:
    by_id = {block.id: block for block in blocks}
    pseudo = []
    for block in blocks:
        segment = next(
            (item for item in result["segments"] if item["_block_id"] == block.id),
            None,
        )
        words = []
        if segment:
            words = [
                WordTiming(
                    word=word["word"],
                    start_time=word["start"],
                    end_time=word["end"],
                )
                for word in segment.get("words", [])
            ]
            start, end = segment["start"], segment["end"]
        else:
            start = end = 0.0
        pseudo.append(
            SimpleNamespace(
                text=by_id[block.id].text,
                start_time=start,
                end_time=end,
                word_timings=words,
                is_positioned=lambda start=start, end=end: end > start,
            )
        )
    return pseudo


def load_fixture(fixture_id: str, audio_override: Path | None):
    fixtures = SPIKE_DIR / "fixtures"
    reference = json.loads(
        (fixtures / f"{fixture_id}.reference.json").read_text(encoding="utf-8")
    )
    lyrics = json.loads(
        (fixtures / f"{fixture_id}.lyrics.json").read_text(encoding="utf-8")
    )
    audio = (audio_override or (fixtures / reference["audio"])).resolve()
    model = LyricsModel()
    for block in lyrics["blocks"]:
        model.add_block(block["text"])
    return reference, model, audio


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--fixture", default="es_mix_synthetic")
    parser.add_argument("--audio", type=Path, default=None)
    parser.add_argument("--language", default="es")
    parser.add_argument("--device", default="cpu")
    parser.add_argument("--chunk-seconds", type=float, default=DEFAULT_CHUNK_S)
    parser.add_argument("--overlap-seconds", type=float, default=DEFAULT_OVERLAP_S)
    parser.add_argument("--out", type=Path, default=None)
    args = parser.parse_args()

    import torchaudio
    import whisperx

    reference, model, audio_path = load_fixture(args.fixture, args.audio)
    if not audio_path.is_file():
        print(f"ERROR: missing audio {audio_path}", file=sys.stderr)
        return 1

    t0 = time.perf_counter()
    audio = whisperx.load_audio(str(audio_path))
    model_a, metadata = whisperx.load_align_model(
        language_code=args.language,
        device=args.device,
    )
    dictionary = _dictionary_labels(metadata)
    blank_id = _blank_id(dictionary)
    emissions, frame_times = compute_global_emissions(
        audio,
        model_a,
        metadata,
        device=args.device,
        chunk_seconds=args.chunk_seconds,
        overlap_seconds=args.overlap_seconds,
    )
    emissions, wildcard_id = _add_wildcard_column(emissions, blank_id)
    targets, token_metadata = build_target_sequence(
        model.get_blocks(), dictionary, wildcard_id, blank_id
    )
    if emissions.shape[0] < targets.shape[1]:
        raise RuntimeError(
            f"Not enough emission frames ({emissions.shape[0]}) for "
            f"target tokens ({targets.shape[1]})"
        )
    aligned_labels, scores = torchaudio.functional.forced_align(
        emissions.unsqueeze(0),
        targets,
        blank=blank_id,
    )
    token_spans = extract_token_spans(aligned_labels[0], scores[0], targets[0])
    duration = len(audio) / SAMPLE_RATE
    result = _segment_result(
        model.get_blocks(),
        token_metadata,
        token_spans,
        frame_times,
        duration,
    )
    wall = time.perf_counter() - t0
    predicted = _pseudo_blocks(result, model.get_blocks())
    report = summarize_run(
        engine="wav2vec2.forced_align.global_star",
        model_name=str(metadata.get("language", args.language)),
        language=args.language,
        wall_clock_s=wall,
        predicted_blocks=predicted,
        reference_blocks=reference["blocks"],
        extra={
            "fixture_id": reference.get("id"),
            "audio": str(audio_path),
            "device": args.device,
            "chunk_seconds": args.chunk_seconds,
            "emission_overlap_seconds": args.overlap_seconds,
            "emission_frames": int(emissions.shape[0]),
            "target_tokens": int(targets.shape[1]),
            "wildcard_id": wildcard_id,
            "blank_id": blank_id,
            "predicted": result["segments"],
        },
    )
    output = args.out or (
        SPIKE_DIR / "fixtures" / f"spike_global_align_{args.fixture}_result.json"
    )
    output.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    print(json.dumps(report, indent=2, ensure_ascii=False))
    print(f"\nWrote {output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
