"""Auto-sync lyrics to audio using WhisperX forced alignment.

The user's lyric text is the source of truth. WhisperX (wav2vec2 align)
supplies only timestamps. There is no ASR transcription and no greedy
matching in the productive path.
"""

from __future__ import annotations

import logging
import os
import re
from typing import List, Optional, Sequence

from src.core.media import get_media_duration
from src.models import LyricBlock, LyricsModel, WordTiming

logger = logging.getLogger(__name__)

# Sample rate used by whisperx.load_audio
_WHISPERX_SR = 16000


class AutoSyncError(Exception):
    """WhisperX auto-sync failed (deps, OOM, audio, or align)."""


def _normalize_for_match(word: str) -> str:
    """Normalize for token pairing only (never written back to lyrics)."""
    return re.sub(r"[^\w]", "", (word or "").lower(), flags=re.UNICODE)


def _interpolate_word_timings(
    lyrics_words: List[str],
    block_start: float,
    block_end: float,
) -> List[WordTiming]:
    """Distribute display words evenly across a block span (local gap repair)."""
    if not lyrics_words or block_end <= block_start:
        return []
    n = len(lyrics_words)
    duration = block_end - block_start
    word_duration = duration / n
    return [
        WordTiming(
            word=lyrics_words[i],
            start_time=block_start + i * word_duration,
            end_time=block_start + (i + 1) * word_duration,
        )
        for i in range(n)
    ]


def _repair_word_timings(
    word_timings: List[WordTiming],
    block_start: float,
    block_end: float,
) -> List[WordTiming]:
    """Clamp, fix consecutive overlaps, and enforce a minimum word duration."""
    if not word_timings:
        return word_timings

    min_duration = 0.02  # 20ms

    repaired = []
    for wt in word_timings:
        start = max(wt.start_time, block_start)
        end = min(wt.end_time, block_end)
        if end - start < min_duration:
            end = min(start + min_duration, block_end)
        repaired.append(WordTiming(word=wt.word, start_time=start, end_time=end))

    for i in range(len(repaired) - 1):
        cur = repaired[i]
        nxt = repaired[i + 1]
        if nxt.start_time < cur.end_time:
            mid = (cur.start_time + nxt.end_time) / 2.0
            repaired[i] = WordTiming(
                word=cur.word, start_time=cur.start_time, end_time=mid
            )
            repaired[i + 1] = WordTiming(
                word=nxt.word, start_time=mid, end_time=nxt.end_time
            )

    return repaired


def _resolve_block_overlaps(blocks: List[LyricBlock]) -> None:
    """Split overlaps between consecutive positioned blocks at the midpoint.

    Prefer redistributing the shared window over clearing a whole block.
    Only mark a block unpositioned if the midpoint split still yields a
    degenerate interval.
    """
    positioned_indices = [i for i, b in enumerate(blocks) if b.is_positioned()]

    for j in range(len(positioned_indices) - 1):
        idx_cur = positioned_indices[j]
        idx_nxt = positioned_indices[j + 1]
        cur = blocks[idx_cur]
        nxt = blocks[idx_nxt]

        if cur.end_time <= nxt.start_time:
            continue

        mid = (cur.start_time + nxt.end_time) / 2.0
        # Keep mid inside the overlap region when possible
        mid = min(max(mid, nxt.start_time), cur.end_time)
        mid = max(mid, cur.start_time + 0.01)
        mid = min(mid, nxt.end_time - 0.01)

        cur.end_time = mid
        nxt.start_time = mid

        if cur.end_time <= cur.start_time:
            cur.start_time = 0.0
            cur.end_time = 0.0
            cur.word_timings = []
        if nxt.end_time <= nxt.start_time:
            nxt.start_time = 0.0
            nxt.end_time = 0.0
            nxt.word_timings = []


def _build_equal_split_segments(
    blocks: Sequence[LyricBlock],
    duration: float,
) -> List[dict]:
    """Rough windows for WhisperX align: equal split of audio among blocks."""
    usable = [b for b in blocks if (b.text or "").strip()]
    if not usable or duration <= 0:
        return []
    n = len(usable)
    slot = duration / n
    segments = []
    for i, block in enumerate(usable):
        segments.append(
            {
                "text": block.text.strip(),
                "start": i * slot,
                "end": (i + 1) * slot,
                "_block_id": block.id,
            }
        )
    return segments


def _map_align_words_to_display(
    display_words: List[str],
    align_words: Sequence[dict],
    block_start: float,
    block_end: float,
) -> List[WordTiming]:
    """Pair align timings with display tokens; never rewrite lyric text."""
    timed = [
        w
        for w in align_words
        if w.get("start") is not None and w.get("end") is not None
    ]
    if not display_words:
        return []
    if not timed:
        return _interpolate_word_timings(display_words, block_start, block_end)

    if len(timed) == len(display_words):
        raw = [
            WordTiming(
                word=display_words[i],
                start_time=float(timed[i]["start"]),
                end_time=float(timed[i]["end"]),
            )
            for i in range(len(display_words))
        ]
        return _repair_word_timings(raw, block_start, block_end)

    # Count mismatch: keep block span from align endpoints, interpolate words
    span_start = float(timed[0]["start"])
    span_end = float(timed[-1]["end"])
    if span_end <= span_start:
        span_start, span_end = block_start, block_end
    return _interpolate_word_timings(display_words, span_start, span_end)


def _apply_align_result_to_blocks(
    blocks: List[LyricBlock],
    align_result: dict,
    segments_in: List[dict],
) -> None:
    """Write WhisperX align segments onto LyricBlocks (text unchanged)."""
    by_id = {b.id: b for b in blocks}
    out_segments = align_result.get("segments") or []

    for i, seg_in in enumerate(segments_in):
        block_id = seg_in.get("_block_id")
        block = by_id.get(block_id) if block_id is not None else None
        if block is None and i < len(blocks):
            block = blocks[i]
        if block is None:
            continue

        display_words = block.get_words()
        if i >= len(out_segments):
            continue

        seg = out_segments[i]
        align_words = seg.get("words") or []
        timed = [
            w
            for w in align_words
            if w.get("start") is not None and w.get("end") is not None
        ]
        if timed:
            block.start_time = float(timed[0]["start"])
            block.end_time = float(timed[-1]["end"])
        else:
            start = seg.get("start")
            end = seg.get("end")
            if start is not None and end is not None and float(end) > float(start):
                block.start_time = float(start)
                block.end_time = float(end)
            else:
                continue

        block.word_timings = _map_align_words_to_display(
            display_words, align_words, block.start_time, block.end_time
        )


def _import_whisperx():
    try:
        import whisperx
    except ImportError as exc:
        raise AutoSyncError(
            "WhisperX no está instalado. Instala las dependencias de Auto-sync "
            "(whisperx) e inténtalo de nuevo."
        ) from exc
    return whisperx


def _run_whisperx_align(
    audio_path: str,
    segments: List[dict],
    *,
    language: str,
    device: str,
) -> dict:
    """Load audio + align model and run forced alignment (no ASR text)."""
    whisperx = _import_whisperx()
    try:
        audio = whisperx.load_audio(audio_path)
        model_a, metadata = whisperx.load_align_model(
            language_code=language, device=device
        )
        # Strip internal keys before calling WhisperX
        clean = [
            {"text": s["text"], "start": s["start"], "end": s["end"]} for s in segments
        ]
        return whisperx.align(
            clean,
            model_a,
            metadata,
            audio,
            device,
            return_char_alignments=False,
        )
    except AutoSyncError:
        raise
    except Exception as exc:  # noqa: BLE001 — surface as typed sync failure
        raise AutoSyncError(f"WhisperX align falló: {exc}") from exc


def build_quality_report(lyrics_model: LyricsModel) -> dict:
    """Classify each block after sync: exact | partial | failed.

    - failed: not positioned
    - exact: positioned, word_timings count matches display words, validates
    - partial: positioned but incomplete / interpolated / invalid word timings
    """
    blocks = lyrics_model.get_blocks()
    per_block = []
    counts = {"exact": 0, "partial": 0, "failed": 0}
    dubious_ids: List[int] = []

    for block in blocks:
        if not (block.text or "").strip():
            continue
        if not block.is_positioned():
            status = "failed"
        else:
            words = block.get_words()
            wts = block.word_timings or []
            valid, _ = block.validate_word_timings()
            if words and len(wts) == len(words) and valid:
                status = "exact"
            else:
                status = "partial"
        counts[status] += 1
        per_block.append({"block_id": block.id, "status": status, "text": block.text})
        if status != "exact":
            dubious_ids.append(block.id)

    return {
        "counts": counts,
        "blocks": per_block,
        "dubious_block_ids": dubious_ids,
        "positioned": counts["exact"] + counts["partial"],
        "total_text_blocks": counts["exact"] + counts["partial"] + counts["failed"],
    }


def sync_lyrics_to_audio(
    lyrics_model: LyricsModel,
    audio_path: str,
    language: Optional[str] = None,
    model_name: str = "base",
    *,
    quality_mode: Optional[str] = None,
    device: Optional[str] = None,
) -> dict:
    """Align fixed user lyrics to ``audio_path`` with WhisperX.

    Mutates ``lyrics_model`` in place (caller should pass a clone).
    ``model_name`` / ``quality_mode`` are reserved for prefs (Fase 4);
    alignment uses the language-specific wav2vec2 model from WhisperX.

    Returns:
        Quality report dict from :func:`build_quality_report`.

    Raises:
        AutoSyncError: missing deps, bad audio, OOM, align failure, or
            zero positioned blocks.
    """
    del model_name, quality_mode  # reserved; align model is language-driven

    if not audio_path or not os.path.isfile(audio_path):
        raise AutoSyncError(f"Archivo de audio no encontrado: {audio_path!r}")

    lang = (language or "es").strip().lower()
    if lang in ("", "auto"):
        # Forced align needs a concrete language code for the wav2vec2 model.
        lang = "es"
        logger.info("Auto-sync: language auto/empty → using %s for align", lang)

    blocks = lyrics_model.get_blocks()
    if not blocks or not any((b.text or "").strip() for b in blocks):
        raise AutoSyncError("No hay bloques de letra para alinear.")

    duration = get_media_duration(audio_path)
    if duration is None or duration <= 0:
        # Fallback: let whisperx load and infer length
        whisperx = _import_whisperx()
        try:
            audio = whisperx.load_audio(audio_path)
            duration = float(len(audio) / _WHISPERX_SR)
        except Exception as exc:  # noqa: BLE001
            raise AutoSyncError(
                f"No se pudo obtener la duración del audio: {exc}"
            ) from exc

    segments = _build_equal_split_segments(blocks, float(duration))
    if not segments:
        raise AutoSyncError("No hay texto usable en los bloques.")

    if device is None:
        try:
            import torch

            device = "cuda" if torch.cuda.is_available() else "cpu"
        except ImportError:
            device = "cpu"

    align_result = _run_whisperx_align(
        audio_path, segments, language=lang, device=device
    )
    _apply_align_result_to_blocks(blocks, align_result, segments)
    _resolve_block_overlaps(blocks)

    # Re-repair word timings after block boundary edits
    for block in blocks:
        if block.is_positioned() and block.word_timings:
            block.word_timings = _repair_word_timings(
                block.word_timings, block.start_time, block.end_time
            )

    report = build_quality_report(lyrics_model)
    if report["positioned"] == 0:
        raise AutoSyncError(
            "Ningún bloque pudo alinearse al audio. "
            "Comprueba el idioma, el archivo principal y que la letra coincida."
        )
    return report
