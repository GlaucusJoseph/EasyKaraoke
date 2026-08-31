"""Hard-cut helpers: positioned first/last phrases become audio barriers."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Optional, Sequence

from src.models import LyricBlock


@dataclass(frozen=True)
class AnchorCut:
    """A frozen phrase that splits the alignment problem."""

    index: int
    start: float
    end: float


def first_last_cuts_from_blocks(
    blocks: Sequence[LyricBlock],
) -> Optional[list[AnchorCut]]:
    """Return 1st+last positioned text blocks as hard cuts, else None.

    Unconstrained global align is not a product path: missing or inverted
    first/last timings mean the caller must degrade to windows.
    """
    usable = [
        index
        for index, block in enumerate(blocks)
        if (block.text or "").strip()
    ]
    if len(usable) < 2:
        return None
    first = blocks[usable[0]]
    last = blocks[usable[-1]]
    if not first.is_positioned() or not last.is_positioned():
        return None
    first_start = float(first.start_time)
    first_end = float(first.end_time)
    last_start = float(last.start_time)
    last_end = float(last.end_time)
    if first_end <= first_start or last_end <= last_start:
        return None
    if last_start < first_end:
        return None
    return [
        AnchorCut(index=usable[0], start=first_start, end=first_end),
        AnchorCut(index=usable[-1], start=last_start, end=last_end),
    ]


def resolve_anchor_cuts(
    blocks: Sequence[LyricBlock],
) -> tuple[list[AnchorCut], list[int], str]:
    """Return hard cuts from explicit anchors, else legacy first+last.

    Non-monotonic explicit anchors are omitted from the cut list (ids returned
    separately) so the remaining barriers still split the audio. Zero usable
    cuts means the caller must degrade — never unconstrained global align.
    """
    explicit: list[tuple[int, LyricBlock]] = []
    for index, block in enumerate(blocks):
        if not (block.text or "").strip():
            continue
        if getattr(block, "anchor", False) and block.is_positioned():
            explicit.append((index, block))

    if not explicit:
        legacy = first_last_cuts_from_blocks(blocks)
        if legacy:
            return legacy, [], "legacy"
        return [], [], "none"

    kept: list[AnchorCut] = []
    dropped: list[int] = []
    for index, block in explicit:
        start = float(block.start_time)
        end = float(block.end_time)
        if end <= start:
            dropped.append(block.id)
            continue
        candidate = AnchorCut(index=index, start=start, end=end)
        if kept and (
            candidate.index <= kept[-1].index or candidate.start < kept[-1].end
        ):
            dropped.append(block.id)
            continue
        kept.append(candidate)

    if not kept:
        return [], dropped, "none"
    return kept, dropped, "explicit"


def resolve_alignment_spans(
    n_blocks: int,
    anchors: Sequence[AnchorCut],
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
