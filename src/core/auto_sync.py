"""Auto-sync lyrics to audio using WhisperX forced alignment.

The user's lyric text is the source of truth. Rough windows come from a
speech-timeline (ASR timestamps only; ASR text discarded) and optional
first/last manual anchors (mode A+). WhisperX wav2vec2 align supplies fine
timestamps. There is no greedy matching / SequenceMatcher in the productive path.
"""

from __future__ import annotations

import logging
import os
import re
from typing import Callable, List, Optional, Sequence, Tuple

from src.core.media import get_media_duration
from src.core.timing_ops import (
    apply_timing,
    fit_word_timings,
    timing_from_block,
)
from src.models import LyricBlock, LyricsModel, WordTiming

logger = logging.getLogger(__name__)

# Sample rate used by whisperx.load_audio
_WHISPERX_SR = 16000
_DEFAULT_SPEECH_MARGIN_S = 0.5
_ASR_MODEL_DEFAULT = "base"

SpeechInterval = Tuple[float, float]
AnchorSpan = Tuple[float, float]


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
    return list(
        fit_word_timings(
            word_timings,
            start=block_start,
            end=block_end,
        )
    )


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


def _sanitize_text_for_ctc(text: str) -> str:
    """Sanitize lyric text for wav2vec2/CTC align only (display stays intact).

    Strips punctuation / symbols that become OOV wildcards in WhisperX align
    (upstream issues #1220 / #1449). Letters (incl. accents), digits, apostrophe
    and hyphen are kept; whitespace is collapsed.
    """
    raw = (text or "").strip()
    if not raw:
        return raw
    cleaned = re.sub(r"[^\w\s'\-]", " ", raw, flags=re.UNICODE)
    cleaned = re.sub(r"_", " ", cleaned)  # \w includes underscore
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    return cleaned if cleaned else raw


def _build_equal_split_segments(
    blocks: Sequence[LyricBlock],
    duration: float,
    *,
    t0: float = 0.0,
    t1: Optional[float] = None,
) -> List[dict]:
    """Rough windows: equal split of ``[t0, t1]`` (default full duration)."""
    usable = [b for b in blocks if (b.text or "").strip()]
    end = float(duration if t1 is None else t1)
    start = float(t0)
    if not usable or end <= start:
        return []
    n = len(usable)
    slot = (end - start) / n
    segments = []
    for i, block in enumerate(usable):
        segments.append(
            {
                "text": block.text.strip(),
                "start": start + i * slot,
                "end": start + (i + 1) * slot,
                "_block_id": block.id,
            }
        )
    return segments


def _resolve_anchor_span(blocks: Sequence[LyricBlock]) -> Optional[AnchorSpan]:
    """Resolve an explicit anchor span, falling back to legacy first/last.

    Returns ``(first.start_time, last.end_time)`` when ``t1 > t0``, else None.
    """
    explicit = [
        block
        for block in blocks
        if getattr(block, "anchor", False) and block.is_positioned()
    ]
    if len(explicit) >= 2:
        first, last = explicit[0], explicit[-1]
        t0 = float(first.start_time)
        t1 = float(last.end_time)
        return (t0, t1) if t1 > t0 else None

    usable = [b for b in blocks if (b.text or "").strip()]
    if len(usable) < 1:
        return None
    first, last = usable[0], usable[-1]
    if not first.is_positioned() or not last.is_positioned():
        return None
    t0 = float(first.start_time)
    t1 = float(last.end_time)
    if t1 <= t0:
        return None
    return (t0, t1)


def _merge_speech_intervals(
    raw: Sequence[SpeechInterval],
    *,
    gap_merge_s: float = 0.3,
) -> List[SpeechInterval]:
    cleaned = [(float(a), float(b)) for a, b in raw if b > a]
    if not cleaned:
        return []
    cleaned.sort(key=lambda x: x[0])
    out: List[SpeechInterval] = [cleaned[0]]
    for a, b in cleaned[1:]:
        la, lb = out[-1]
        if a <= lb + gap_merge_s:
            out[-1] = (la, max(lb, b))
        else:
            out.append((a, b))
    return out


def _clip_speech_intervals(
    intervals: Sequence[SpeechInterval],
    span: AnchorSpan,
) -> List[SpeechInterval]:
    t0, t1 = span
    out: List[SpeechInterval] = []
    for a, b in intervals:
        aa, bb = max(a, t0), min(b, t1)
        if bb > aa:
            out.append((aa, bb))
    return out


def _speech_time_to_wall(
    speech_t: float,
    intervals: Sequence[SpeechInterval],
) -> float:
    """Map cumulative speech-time onto wall-clock via concatenated intervals."""
    if not intervals:
        return speech_t
    remaining = max(0.0, float(speech_t))
    last_end = intervals[0][0]
    for a, b in intervals:
        dur = b - a
        if remaining <= dur:
            return a + remaining
        remaining -= dur
        last_end = b
    return last_end


def _build_speech_clock_segments(
    blocks: Sequence[LyricBlock],
    intervals: Sequence[SpeechInterval],
    *,
    duration: float,
    span: Optional[AnchorSpan] = None,
    margin_s: float = _DEFAULT_SPEECH_MARGIN_S,
) -> Tuple[List[dict], bool]:
    """Map lyric blocks onto the speech clock (optional A+ span).

    Returns ``(segments, windows_fallback)``. Fallback uses equal-split inside
    the span (if any) or full ``[0, duration]`` when speech intervals are empty.
    """
    usable = [b for b in blocks if (b.text or "").strip()]
    if not usable or duration <= 0:
        return [], True

    work: List[SpeechInterval] = list(intervals)
    if span is not None:
        work = _clip_speech_intervals(work, span)

    speech_s = sum(b - a for a, b in work)
    if speech_s <= 0.05 or not work:
        if span is not None:
            return (
                _build_equal_split_segments(
                    usable, duration, t0=span[0], t1=span[1]
                ),
                True,
            )
        return _build_equal_split_segments(usable, duration), True

    n = len(usable)
    slot = speech_s / n
    segments: List[dict] = []
    for i, block in enumerate(usable):
        s0 = _speech_time_to_wall(i * slot, work)
        s1 = _speech_time_to_wall((i + 1) * slot, work)
        start = max(0.0, s0 - margin_s)
        end = min(float(duration), max(s1 + margin_s, start + 0.05))
        if span is not None:
            start = max(start, span[0])
            end = min(end, span[1])
            if end <= start:
                end = min(float(duration), start + 0.05)
        segments.append(
            {
                "text": block.text.strip(),
                "start": start,
                "end": end,
                "_block_id": block.id,
            }
        )
    return segments, False


def _estimate_speech_intervals(
    audio_path: str,
    *,
    language: str,
    device: str,
    model_name: str = _ASR_MODEL_DEFAULT,
) -> List[SpeechInterval]:
    """ASR → voice intervals only (WhisperX / faster-whisper). Text discarded."""
    # Windows HF cache often cannot create symlinks without Developer Mode.
    os.environ.setdefault("HF_HUB_DISABLE_SYMLINKS", "1")

    whisperx = _import_whisperx()
    try:
        audio = whisperx.load_audio(audio_path)
        model = whisperx.load_model(
            model_name,
            device,
            compute_type="int8" if device == "cpu" else "float16",
            language=language,
        )
        result = model.transcribe(
            audio, batch_size=8 if device != "cpu" else 4
        )
    except AutoSyncError:
        raise
    except Exception as exc:  # noqa: BLE001
        raise AutoSyncError(
            f"No se pudo estimar la línea temporal de voz: {exc}"
        ) from exc

    segs = result.get("segments") or []
    raw: List[SpeechInterval] = []
    for s in segs:
        if s.get("start") is None or s.get("end") is None:
            continue
        raw.append((float(s["start"]), float(s["end"])))
    merged = _merge_speech_intervals(raw)
    logger.info(
        "Auto-sync speech-timeline: %d ASR segs → %d intervals (text discarded)",
        len(raw),
        len(merged),
    )
    return merged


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
        # Strip internal keys; sanitize text for CTC only (display unchanged)
        clean = [
            {
                "text": _sanitize_text_for_ctc(s["text"]),
                "start": s["start"],
                "end": s["end"],
            }
            for s in segments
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


def resolve_sync_audio_path(
    main_audio: Optional[str],
    vocals_file: Optional[str] = None,
) -> tuple[str, str]:
    """Prefer usable vocals stem; otherwise main mix.

    Returns ``(path, audio_source)`` where ``audio_source`` is
    ``\"vocals\"`` or ``\"main\"``.
    """
    if vocals_file and os.path.isfile(vocals_file):
        return vocals_file, "vocals"
    if main_audio and os.path.isfile(main_audio):
        return main_audio, "main"
    raise AutoSyncError(
        f"Archivo de audio no encontrado: {vocals_file or main_audio!r}"
    )


def build_quality_report(
    lyrics_model: LyricsModel,
    *,
    windows_fallback: bool = False,
    segments_in: Optional[Sequence[dict]] = None,
    audio_source: Optional[str] = None,
    edge_tol_s: float = 0.08,
) -> dict:
    """Classify each block after sync: exact | partial | failed.

    - failed: not positioned
    - exact: positioned, word_timings count matches display words, validates
    - partial: positioned but incomplete / interpolated / invalid word timings

    Temporal signals (Fase 4):
    - ``windows_fallback`` → mark blocks dubious (downgrade exact→partial)
    - onset stuck to segment window left edge → dubious / partial
    """
    blocks = lyrics_model.get_blocks()
    per_block = []
    counts = {"exact": 0, "partial": 0, "failed": 0}
    dubious_ids: List[int] = []
    seg_by_id = {}
    if segments_in:
        for seg in segments_in:
            bid = seg.get("_block_id")
            if bid is not None:
                seg_by_id[bid] = seg

    for block in blocks:
        if not (block.text or "").strip():
            continue
        reasons: List[str] = []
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

            if windows_fallback:
                reasons.append("windows_fallback")
            seg = seg_by_id.get(block.id)
            if seg is not None and block.is_positioned():
                try:
                    seg_start = float(seg["start"])
                    if abs(float(block.start_time) - seg_start) <= edge_tol_s:
                        reasons.append("onset_stuck_to_window_edge")
                except (TypeError, ValueError, KeyError):
                    pass
            if reasons and status == "exact":
                status = "partial"

        counts[status] += 1
        entry = {
            "block_id": block.id,
            "status": status,
            "text": block.text,
        }
        if reasons:
            entry["reasons"] = reasons
        per_block.append(entry)
        if status != "exact":
            dubious_ids.append(block.id)

    return {
        "counts": counts,
        "blocks": per_block,
        "dubious_block_ids": dubious_ids,
        "positioned": counts["exact"] + counts["partial"],
        "total_text_blocks": counts["exact"] + counts["partial"] + counts["failed"],
        "windows_fallback": windows_fallback,
        "audio_source": audio_source,
    }


def sync_lyrics_to_audio(
    lyrics_model: LyricsModel,
    audio_path: str,
    language: Optional[str] = None,
    model_name: str = "base",
    *,
    quality_mode: Optional[str] = None,
    device: Optional[str] = None,
    progress_callback: Optional[Callable[[str], None]] = None,
    audio_source: Optional[str] = None,
) -> dict:
    """Align fixed user lyrics to ``audio_path`` with WhisperX.

    Pipeline: optional A+ anchors → speech intervals (ASR text discarded) →
    speech-clock windows (equal-split fallback) → wav2vec2 align → map/repair.

    Mutates ``lyrics_model`` in place (caller should pass a clone).
    ``model_name`` selects the ASR model used only for speech intervals;
    alignment uses the language-specific wav2vec2 model from WhisperX.
    ``quality_mode`` is reserved for prefs.
    ``progress_callback`` receives stable status codes (estimating_speech,
    aligning, mapping) when provided.
    ``audio_source`` is recorded in the quality report (``vocals`` | ``main``).

    Returns:
        Quality report dict from :func:`build_quality_report`, plus
        ``windows_fallback`` / ``anchor_span`` metadata.

    Raises:
        AutoSyncError: missing deps, bad audio, OOM, align failure, or
            zero positioned blocks.
    """
    del quality_mode  # reserved

    def _progress(code: str) -> None:
        if progress_callback is not None:
            progress_callback(code)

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

    if device is None:
        try:
            import torch

            device = "cuda" if torch.cuda.is_available() else "cpu"
        except ImportError:
            device = "cpu"

    span = _resolve_anchor_span(blocks)
    explicit_anchor_count = sum(
        1
        for block in blocks
        if getattr(block, "anchor", False) and block.is_positioned()
    )
    anchor_mode = (
        "explicit"
        if explicit_anchor_count >= 2 and span is not None
        else "legacy"
        if span is not None
        else "none"
    )
    anchor_snapshots = {
        block.id: timing_from_block(block)
        for block in blocks
        if getattr(block, "anchor", False) and block.is_positioned()
    }
    if span is not None:
        logger.info(
            "Auto-sync anchors A+: span [%.3f, %.3f]", span[0], span[1]
        )

    asr_name = (model_name or _ASR_MODEL_DEFAULT).strip() or _ASR_MODEL_DEFAULT
    _progress("estimating_speech")
    try:
        intervals = _estimate_speech_intervals(
            audio_path, language=lang, device=device, model_name=asr_name
        )
    except AutoSyncError as exc:
        logger.warning(
            "Auto-sync speech-timeline failed (%s); using equal-split fallback",
            exc,
        )
        intervals = []

    segments, windows_fallback = _build_speech_clock_segments(
        blocks,
        intervals,
        duration=float(duration),
        span=span,
        margin_s=_DEFAULT_SPEECH_MARGIN_S,
    )
    if not segments:
        raise AutoSyncError("No hay texto usable en los bloques.")
    if windows_fallback:
        logger.warning(
            "Auto-sync: equal-split fallback (%s)",
            "inside anchor span" if span else "full duration",
        )

    _progress("aligning")
    align_result = _run_whisperx_align(
        audio_path, segments, language=lang, device=device
    )
    _progress("mapping")
    _apply_align_result_to_blocks(blocks, align_result, segments)
    _resolve_block_overlaps(blocks)

    # Re-repair word timings after block boundary edits
    for block in blocks:
        if block.is_positioned() and block.word_timings:
            block.word_timings = _repair_word_timings(
                block.word_timings, block.start_time, block.end_time
            )

    anchors_preserved = []
    for block_id, timing in anchor_snapshots.items():
        if apply_timing(lyrics_model, block_id, timing):
            anchors_preserved.append(block_id)

    report = build_quality_report(
        lyrics_model,
        windows_fallback=windows_fallback,
        segments_in=segments,
        audio_source=audio_source,
    )
    report["anchor_span"] = list(span) if span is not None else None
    report["anchor_mode"] = anchor_mode
    report["anchors_preserved"] = anchors_preserved
    if report["positioned"] == 0:
        raise AutoSyncError(
            "Ningún bloque pudo alinearse al audio. "
            "Comprueba el idioma, el archivo principal y que la letra coincida."
        )
    return report
