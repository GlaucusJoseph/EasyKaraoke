#!/usr/bin/env python3
"""Spike: one global wav2vec2 CTC forced alignment with ``<star>`` gaps."""

from __future__ import annotations

import argparse
import json
import sys
import time
from dataclasses import dataclass
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import torch

SPIKE_DIR = Path(__file__).resolve().parent
REPO_ROOT = SPIKE_DIR.parents[1]
sys.path.insert(0, str(REPO_ROOT))
sys.path.insert(0, str(SPIKE_DIR))

from metrics import (  # noqa: E402
    mae_ms,
    nested_reference_indices,
    order_metrics,
    phrase_onset_pairs_for_indices,
    summarize_run,
)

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


@dataclass(frozen=True)
class AnchorCut:
    index: int
    start: float
    end: float


def first_last_anchor_cuts(reference_blocks: list[dict]) -> list[AnchorCut]:
    """Treat the first and last reference phrases as hard barriers."""
    if len(reference_blocks) < 2:
        raise ValueError("first-last anchors require at least two phrases")
    first = reference_blocks[0]
    last = reference_blocks[-1]
    first_start = float(first["ref_start"])
    first_end = float(first["ref_end"])
    last_start = float(last["ref_start"])
    last_end = float(last["ref_end"])
    if first_end <= first_start or last_end <= last_start:
        raise ValueError("anchor phrases must have end > start")
    if last_start <= first_end:
        raise ValueError("first and last anchors are not monotonic")
    return [
        AnchorCut(index=0, start=first_start, end=first_end),
        AnchorCut(index=len(reference_blocks) - 1, start=last_start, end=last_end),
    ]


def resolve_alignment_spans(
    n_blocks: int,
    anchors: list[AnchorCut],
    duration: float,
) -> list[dict]:
    """Partition blocks into frozen anchors and alignable windows between them."""
    if n_blocks <= 0:
        raise ValueError("n_blocks must be positive")
    if duration <= 0:
        raise ValueError("duration must be positive")
    if not anchors:
        return [
            {
                "kind": "align",
                "start": 0.0,
                "end": duration,
                "block_indices": list(range(n_blocks)),
            }
        ]

    ordered = sorted(anchors, key=lambda cut: cut.index)
    seen: set[int] = set()
    for cut in ordered:
        if cut.index in seen:
            raise ValueError(f"duplicate anchor index {cut.index}")
        if cut.index < 0 or cut.index >= n_blocks:
            raise ValueError(f"anchor index {cut.index} out of range")
        if cut.end <= cut.start:
            raise ValueError(f"anchor {cut.index} has empty span")
        seen.add(cut.index)
    for previous, current in zip(ordered, ordered[1:]):
        if current.index <= previous.index:
            raise ValueError("anchor indices must increase")
        if current.start < previous.end:
            raise ValueError("anchor times overlap or invert")

    spans: list[dict] = []
    prev_index = -1
    prev_end = 0.0
    for cut in ordered:
        interior = list(range(prev_index + 1, cut.index))
        if interior:
            window_start = prev_end
            window_end = min(cut.start, duration)
            if window_end <= window_start:
                raise ValueError(
                    f"empty align window for blocks {interior} "
                    f"[{window_start}, {window_end})"
                )
            spans.append(
                {
                    "kind": "align",
                    "start": window_start,
                    "end": window_end,
                    "block_indices": interior,
                }
            )
        spans.append(
            {
                "kind": "frozen",
                "start": cut.start,
                "end": cut.end,
                "block_indices": [cut.index],
            }
        )
        prev_index = cut.index
        prev_end = cut.end

    trailing = list(range(prev_index + 1, n_blocks))
    if trailing:
        window_end = duration
        if window_end <= prev_end:
            raise ValueError("trailing lyric blocks have no audio after last anchor")
        spans.append(
            {
                "kind": "align",
                "start": prev_end,
                "end": window_end,
                "block_indices": trailing,
            }
        )
    return spans


def slice_emissions(
    emissions: torch.Tensor,
    frame_times: np.ndarray,
    start_s: float,
    end_s: float,
) -> tuple[torch.Tensor, np.ndarray]:
    """Keep emission frames whose timestamps fall in ``[start_s, end_s)``."""
    keep = (frame_times >= start_s) & (frame_times < end_s)
    if not np.any(keep):
        raise RuntimeError(f"no emission frames in [{start_s}, {end_s})")
    return emissions[torch.from_numpy(keep)], frame_times[keep]


def frozen_segment(block, start: float, end: float) -> dict:
    return {
        "_block_id": block.id,
        "text": block.text,
        "start": float(start),
        "end": float(end),
        "words": [],
        "frozen": True,
    }


def merge_span_segments(blocks, spans: list[dict], aligned_by_key: dict[int, list[dict]]) -> list[dict]:
    """Restore original block order from frozen copies and aligned windows."""
    by_id: dict[int, dict] = {}
    for span_index, span in enumerate(spans):
        if span["kind"] == "frozen":
            block = blocks[span["block_indices"][0]]
            by_id[block.id] = frozen_segment(block, span["start"], span["end"])
            continue
        for segment in aligned_by_key.get(span_index, []):
            by_id[int(segment["_block_id"])] = segment
    return [by_id[block.id] for block in blocks if block.id in by_id]


def interior_report(
    predicted,
    reference_blocks: list[dict],
    interior_indices: list[int],
) -> dict:
    nested = nested_reference_indices(reference_blocks)
    clean_indices = [index for index in interior_indices if index not in nested]
    interior_pairs = phrase_onset_pairs_for_indices(
        predicted, reference_blocks, interior_indices
    )
    clean_pairs = phrase_onset_pairs_for_indices(
        predicted, reference_blocks, clean_indices
    )
    interior_blocks = [predicted[index] for index in interior_indices]
    return {
        "interior_indices": interior_indices,
        "nested_reference_indices": nested,
        "interior_phrase_onset_mae_ms": (
            round(mae_ms(interior_pairs), 1) if interior_pairs else None
        ),
        "interior_clean_phrase_onset_mae_ms": (
            round(mae_ms(clean_pairs), 1) if clean_pairs else None
        ),
        **{
            f"interior_{key}": value
            for key, value in order_metrics(interior_blocks).items()
        },
    }


def forced_align_blocks(
    blocks,
    emissions: torch.Tensor,
    frame_times: np.ndarray,
    dictionary: dict[str, int],
    wildcard_id: int,
    blank_id: int,
    duration: float,
) -> dict:
    import torchaudio

    if not blocks:
        return {"segments": []}
    targets, token_metadata = build_target_sequence(
        blocks, dictionary, wildcard_id, blank_id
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
    result = _segment_result(
        blocks,
        token_metadata,
        token_spans,
        frame_times,
        duration,
    )
    return {
        "segments": result["segments"],
        "target_tokens": int(targets.shape[1]),
    }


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
    parser.add_argument(
        "--anchors",
        choices=("none", "first-last"),
        default="none",
        help="Hard cuts: none = unconstrained global; first-last = freeze 1st+last refs.",
    )
    parser.add_argument("--out", type=Path, default=None)
    args = parser.parse_args()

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
    duration = len(audio) / SAMPLE_RATE
    blocks = model.get_blocks()
    engine = "wav2vec2.forced_align.global_star"
    extra_spans: list[dict] = []
    target_tokens = 0

    if args.anchors == "none":
        aligned = forced_align_blocks(
            blocks,
            emissions,
            frame_times,
            dictionary,
            wildcard_id,
            blank_id,
            duration,
        )
        result = {"segments": aligned["segments"]}
        target_tokens = aligned["target_tokens"]
    else:
        engine = "wav2vec2.forced_align.global_star.anchors_first_last"
        anchors = first_last_anchor_cuts(reference["blocks"])
        if anchors[-1].start >= duration:
            raise RuntimeError(
                f"Last anchor start {anchors[-1].start:.3f}s is beyond "
                f"audio duration {duration:.3f}s"
            )
        spans = resolve_alignment_spans(len(blocks), anchors, duration)
        extra_spans = spans
        aligned_by_key: dict[int, list[dict]] = {}
        for span_index, span in enumerate(spans):
            if span["kind"] != "align":
                continue
            window_emissions, window_times = slice_emissions(
                emissions, frame_times, span["start"], span["end"]
            )
            window_blocks = [blocks[index] for index in span["block_indices"]]
            aligned = forced_align_blocks(
                window_blocks,
                window_emissions,
                window_times,
                dictionary,
                wildcard_id,
                blank_id,
                span["end"],
            )
            aligned_by_key[span_index] = aligned["segments"]
            target_tokens += aligned["target_tokens"]
        result = {"segments": merge_span_segments(blocks, spans, aligned_by_key)}

    wall = time.perf_counter() - t0
    predicted = _pseudo_blocks(result, blocks)
    extra = {
        "fixture_id": reference.get("id"),
        "audio": str(audio_path),
        "device": args.device,
        "anchors": args.anchors,
        "chunk_seconds": args.chunk_seconds,
        "emission_overlap_seconds": args.overlap_seconds,
        "emission_frames": int(emissions.shape[0]),
        "target_tokens": target_tokens,
        "wildcard_id": wildcard_id,
        "blank_id": blank_id,
        "audio_duration_s": round(duration, 3),
        "predicted": result["segments"],
        "alignment_spans": extra_spans,
    }
    if args.anchors == "first-last" and len(blocks) > 2:
        extra.update(
            interior_report(
                predicted,
                reference["blocks"],
                list(range(1, len(blocks) - 1)),
            )
        )
        extra["block0_onset_abs_err_ms"] = round(
            abs(
                float(predicted[0].start_time)
                - float(reference["blocks"][0]["ref_start"])
            )
            * 1000.0,
            1,
        )
    report = summarize_run(
        engine=engine,
        model_name=str(metadata.get("language", args.language)),
        language=args.language,
        wall_clock_s=wall,
        predicted_blocks=predicted,
        reference_blocks=reference["blocks"],
        extra=extra,
    )
    if args.out:
        output = args.out
    elif args.anchors == "first-last":
        output = SPIKE_DIR / "fixtures" / f"spike_global_anchors_{args.fixture}_result.json"
    else:
        output = SPIKE_DIR / "fixtures" / f"spike_global_align_{args.fixture}_result.json"
    output.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    print(json.dumps(report, indent=2, ensure_ascii=False))
    print(f"\nWrote {output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
