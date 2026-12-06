"""Auto-sync lyrics to audio using global wav2vec2 forced alignment.

The user's lyric text is the source of truth (order and display). With first
and last phrases positioned, a single CTC pass (plus ``<star>`` wildcards)
aligns the interior between those hard cuts. Without anchors the previous
speech-clock windows remain only as a marked-dubious degradation step.
There is no greedy matching / SequenceMatcher in the productive path.
"""

from __future__ import annotations

import json
import logging
import os
from copy import deepcopy
from dataclasses import dataclass
from typing import Any, Callable, List, Optional, Sequence, Tuple

from src.core.alignment.audio_align import estimate_stem_offset
from src.core.alignment.base import AlignmentBackend, AlignmentError
from src.core.alignment.cuts import (
    AnchorCut,
    resolve_alignment_spans,
    resolve_anchor_cuts,
)
from src.core.alignment.tokens import (
    build_align_tokens,
    sanitize_text_for_ctc,
    segments_in_for_blocks,
    token_alignment_to_segments,
)
from src.core.media import get_media_duration
from src.core.sync_invariants import (
    clamp_suspicious_durations,
    enforce_monotonic,
    verify_duration_limits,
    verify_identity_mapping,
    verify_monotonic,
    verify_no_nesting,
    violations_to_dict,
)
from src.core.timing_ops import (
    apply_timing,
    fit_word_timings,
    timing_from_block,
)
from src.models import LyricBlock, LyricsModel, SyllableTiming, WordTiming

logger = logging.getLogger(__name__)

# Sample rate of the 16 kHz decode (_decode_16k, same as WhisperX expects)
_WHISPERX_SR = 16000
_DEFAULT_SPEECH_MARGIN_S = 0.5
_ASR_MODEL_DEFAULT = "base"
DEFAULT_LOW_WORD_CONFIDENCE_THRESHOLD = 0.5

SpeechInterval = Tuple[float, float]
AnchorSpan = Tuple[float, float]


@dataclass(frozen=True)
class AutoSyncQualityProfile:
    """Effort knobs for auto-sync modes; all modes use the same CTC backend."""

    mode: str
    stars_between_options: Tuple[int, ...]
    word_refinement_passes: int
    extra_scoring: bool


_QUALITY_PROFILES = {
    "fast": AutoSyncQualityProfile(
        mode="fast",
        stars_between_options=(1,),
        word_refinement_passes=0,
        extra_scoring=False,
    ),
    "balanced": AutoSyncQualityProfile(
        mode="balanced",
        stars_between_options=(1, 2),
        word_refinement_passes=1,
        extra_scoring=False,
    ),
    "max": AutoSyncQualityProfile(
        mode="max",
        stars_between_options=(2, 1),
        word_refinement_passes=2,
        extra_scoring=True,
    ),
}


def resolve_quality_profile(quality_mode: Optional[str]) -> AutoSyncQualityProfile:
    """Normalize a persisted quality mode without changing the align backend."""
    mode = (quality_mode or "balanced").strip().lower()
    return _QUALITY_PROFILES.get(mode, _QUALITY_PROFILES["balanced"])


DEFAULT_ALIGN_LANGUAGE = "es"


def resolve_align_language_and_source(
    language: Optional[str],
    *,
    align_engine: Optional[str] = None,
    text: Optional[str] = None,
) -> Tuple[str, str]:
    """Resolve acoustic align language and whether it was 'user', 'detected', or 'default'.

    Policy:
    1. Explicit user language always wins (source="user").
    2. With phonetic engine ('mms_fa' / 'phonetic' / 'romanized'):
       - If text is provided: detects dominant script (source="detected").
       - If no text: returns "auto" (source="default"). Never forces Spanish!
    3. With legacy grapheme engine:
       - Empty/auto defaults to Spanish "es" (source="default").
    """
    raw = (language or "").strip().lower()
    if raw and raw != "auto":
        return raw, "user"

    is_phonetic = align_engine in (
        "mms_fa",
        "phonetic",
        "romanized",
        "phoneme_ipa",
        "wav2vec2_lv60_espeak_cv_ft",
    )
    if is_phonetic:
        if text and text.strip():
            from src.core.alignment.script_detect import detect_script

            return detect_script(text), "detected"
        return "auto", "default"

    return DEFAULT_ALIGN_LANGUAGE, "default"


from src.core.stems import AutoSyncError, VocalsRequiredError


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


# Re-export for existing tests / spike scripts.
_sanitize_text_for_ctc = sanitize_text_for_ctc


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
        audio = _decode_16k(audio_path)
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
            QT_TRANSLATE_NOOP("CoreErrors", "Could not estimate the vocal timeline: {error}"),
            error=exc,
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
                score=(
                    float(timed[i]["score"])
                    if timed[i].get("score") is not None
                    else None
                ),
                syllables=(
                    [
                        SyllableTiming.from_dict(s)
                        for s in timed[i]["syllables"]
                    ]
                    if timed[i].get("syllables")
                    else None
                ),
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
    """Write WhisperX segments onto blocks using a strict ID mapping."""
    by_id = {b.id: b for b in blocks}
    out_segments = align_result.get("segments") or []
    if not verify_identity_mapping(blocks, segments_in):
        raise AutoSyncError(
            QT_TRANSLATE_NOOP("CoreErrors", "The input segment mapping is not 1:1 by _block_id."),
        )

    out_by_id = {}
    for segment in out_segments:
        block_id = segment.get("_block_id")
        if block_id is None or block_id in out_by_id:
            raise AutoSyncError(
                QT_TRANSLATE_NOOP(
                    "CoreErrors",
                    "WhisperX did not return a unique _block_id for each segment.",
                ),
            )
        out_by_id[block_id] = segment

    expected_ids = {segment["_block_id"] for segment in segments_in}
    if set(out_by_id) != expected_ids:
        raise AutoSyncError(
            QT_TRANSLATE_NOOP(
                "CoreErrors",
                "The WhisperX result does not keep the 1:1 identity of the blocks.",
            ),
        )

    for seg_in in segments_in:
        block_id = seg_in["_block_id"]
        block = by_id[block_id]

        display_words = block.get_words()
        seg = out_by_id[block_id]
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
            QT_TRANSLATE_NOOP(
                "CoreErrors",
                "WhisperX is not installed. Install the Auto-sync dependencies (whisperx) and "
                "try again.",
            ),
        ) from exc
    return whisperx


def _attach_align_identity(align_result: dict, segments_in: Sequence[dict]) -> dict:
    """Restore IDs when WhisperX drops private input keys.

    WhisperX 3.8.6 does not preserve ``_block_id`` in its output. The only
    permitted sidecar transfer is a length- and text-validated one-to-one
    transfer; an unvalidated index fallback is rejected.
    """
    output = align_result.get("segments") or []
    if all(segment.get("_block_id") is not None for segment in output):
        return align_result
    if len(output) != len(segments_in):
        raise AutoSyncError(
            QT_TRANSLATE_NOOP(
                "CoreErrors",
                "WhisperX dropped _block_id and changed the number of segments.",
            ),
        )
    for segment_in, segment_out in zip(segments_in, output):
        expected = _sanitize_text_for_ctc(segment_in.get("text", ""))
        actual = _sanitize_text_for_ctc(segment_out.get("text", ""))
        if actual and actual != expected:
            raise AutoSyncError(
                QT_TRANSLATE_NOOP(
                    "CoreErrors",
                    "WhisperX returned segments with an incompatible order or text.",
                ),
            )
        segment_out["_block_id"] = segment_in.get("_block_id")
    return align_result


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
        audio = _decode_16k(audio_path)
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
        result = whisperx.align(
            clean,
            model_a,
            metadata,
            audio,
            device,
            return_char_alignments=False,
        )
        return _attach_align_identity(result, segments)
    except AutoSyncError:
        raise
    except Exception as exc:  # noqa: BLE001 — surface as typed sync failure
        raise AutoSyncError(
            QT_TRANSLATE_NOOP("CoreErrors", "WhisperX alignment failed: {error}"),
            error=exc,
        ) from exc


from src.core.stems import (
    DEFAULT_VOCALS_DURATION_TOLERANCE_S,
    StemSet,
    SyncAudioChoice,
    resolve_stems_for_alignment,
)
from src.core.user_errors import QT_TRANSLATE_NOOP

DIAGNOSTIC_ENV = "EASYKARAOKE_AUTO_SYNC_DIAGNOSTIC"


def write_sync_diagnostic(
    payload: dict,
    path: Optional[str] = None,
) -> Optional[str]:
    """Dump a JSON diagnostic artifact when a path or env var is set.

    Opt-in via ``EASYKARAOKE_AUTO_SYNC_DIAGNOSTIC`` (file path). Failures
    are logged and never abort a successful sync.
    """
    dest = (path or os.environ.get(DIAGNOSTIC_ENV) or "").strip()
    if not dest:
        return None
    try:
        with open(dest, "w", encoding="utf-8") as handle:
            json.dump(payload, handle, indent=2, ensure_ascii=False)
    except OSError as exc:
        logger.warning("Auto-sync diagnostic dump failed: %s", exc)
        return None
    return dest


def resolve_sync_audio_path(
    main_audio: Optional[str],
    vocals_file: Optional[str] = None,
    *,
    duration_tolerance_s: float = DEFAULT_VOCALS_DURATION_TOLERANCE_S,
) -> SyncAudioChoice:
    """Prefer a temporally coherent vocals stem; otherwise the main mix.

    Delegates to ``src.core.stems.resolve_stems_for_alignment``.
    """
    return resolve_stems_for_alignment(
        StemSet(mix=main_audio, vocals=vocals_file),
        duration_tolerance_s=duration_tolerance_s,
        duration_fn=get_media_duration,
        load_audio_fn=_load_align_audio,
        offset_estimator_fn=estimate_stem_offset,
        sample_rate=_WHISPERX_SR,
        isfile_fn=os.path.isfile,
    )


def build_quality_report(  # noqa: C901 - legacy hot spot, split before lowering the ratchet
    lyrics_model: LyricsModel,
    *,
    windows_fallback: bool = False,
    segments_in: Optional[Sequence[dict]] = None,
    audio_source: Optional[str] = None,
    edge_tol_s: float = 0.08,
    invariant_violations: Optional[Sequence[object]] = None,
    normalized_block_ids: Optional[Sequence[int]] = None,
    suspicious_block_ids: Optional[Sequence[int]] = None,
    degradation_step: Optional[str] = None,
    align_engine: Optional[str] = None,
    dropped_anchor_ids: Optional[Sequence[int]] = None,
    vocals_coherent: Optional[bool] = None,
    vocals_reject_reason: Optional[str] = None,
    low_confidence_threshold: float = DEFAULT_LOW_WORD_CONFIDENCE_THRESHOLD,
    vocal_activity_coverage_s: Optional[float] = None,
    unmatched_activity_intervals: Optional[Sequence[Tuple[float, float]]] = None,
    align_language: Optional[str] = None,
    align_language_source: Optional[str] = None,
) -> dict:
    """Classify each block after sync: exact | partial | failed.

    - failed: not positioned
    - exact: positioned, word_timings count matches display words, validates
    - partial: positioned but incomplete / interpolated / invalid word timings

    Temporal signals:
    - ``windows_fallback`` → mark blocks dubious (downgrade exact→partial)
    - ``degradation_step`` → mark blocks dubious (windows path / failed global)
    - onset stuck to segment window left edge → dubious / partial
    - word scores are exposed as 0..1 CTC confidences; low words are listed
      using ``low_confidence_threshold`` and downgrade exact→partial
    - words that exceeded the duration clamp are listed as dubious too
    """
    blocks = lyrics_model.get_blocks()
    per_block = []
    counts = {"exact": 0, "partial": 0, "failed": 0}
    dubious_ids: List[int] = []
    dubious_word_targets: List[dict] = []
    all_word_scores: List[float] = []
    if invariant_violations is None:
        invariant_violations = [
            *verify_monotonic(blocks),
            *verify_no_nesting(blocks),
            *verify_duration_limits(blocks),
        ]
    invariant_violations = list(invariant_violations)
    violations_by_id = {}
    for violation in invariant_violations:
        violations_by_id.setdefault(violation.block_id, []).append(violation.code)
    normalized_ids = set(normalized_block_ids or [])
    suspicious_ids = set(suspicious_block_ids or [])
    dropped_ids = set(dropped_anchor_ids or [])
    clamped_words_by_id: dict[int, list[int]] = {}
    for violation in invariant_violations:
        if violation.code == "word_duration_limit" and violation.word_index is not None:
            clamped_words_by_id.setdefault(violation.block_id, []).append(
                int(violation.word_index)
            )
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
        low_conf_indices: List[int] = []
        dubious_word_indices: List[int] = []
        if not block.is_positioned():
            status = "failed"
        else:
            words = block.get_words()
            wts = block.word_timings or []
            word_scores = [
                float(wt.score)
                for wt in wts
                if wt.score is not None
            ]
            all_word_scores.extend(word_scores)
            valid, _ = block.validate_word_timings()
            if words and len(wts) == len(words) and valid:
                status = "exact"
            else:
                status = "partial"

            low_conf_indices = [
                index
                for index, wt in enumerate(wts)
                if wt.score is not None
                and float(wt.score) < float(low_confidence_threshold)
            ]
            if low_conf_indices:
                reasons.append("low_word_confidence")
            if windows_fallback:
                reasons.append("windows_fallback")
            if degradation_step:
                reasons.append(f"degraded:{degradation_step}")
            reasons.extend(violations_by_id.get(block.id, []))
            if block.id in normalized_ids:
                reasons.append("monotonicity_normalized")
            if block.id in suspicious_ids:
                reasons.append("duration_limit")
            if block.id in dropped_ids:
                reasons.append("nonmonotonic_anchor")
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
            dubious_word_indices = sorted(
                set(low_conf_indices) | set(clamped_words_by_id.get(block.id, []))
            )

        counts[status] += 1
        entry = {
            "block_id": block.id,
            "status": status,
            "text": block.text,
            "start_time": (
                float(block.start_time) if block.start_time is not None else None
            ),
            "end_time": (
                float(block.end_time) if block.end_time is not None else None
            ),
        }
        if block.is_positioned():
            entry["word_confidences"] = [
                float(wt.score) if wt.score is not None else None
                for wt in (block.word_timings or [])
            ]
            scored = [
                float(wt.score)
                for wt in (block.word_timings or [])
                if wt.score is not None
            ]
            entry["mean_word_confidence"] = (
                sum(scored) / len(scored) if scored else None
            )
            entry["low_conf_word_indices"] = low_conf_indices
            entry["dubious_word_indices"] = dubious_word_indices
            for word_index in dubious_word_indices:
                dubious_word_targets.append(
                    {"block_id": block.id, "word_index": word_index}
                )
        if reasons:
            entry["reasons"] = reasons
        per_block.append(entry)
        if status != "exact":
            dubious_ids.append(block.id)

    return {
        "counts": counts,
        "blocks": per_block,
        "dubious_block_ids": dubious_ids,
        "dubious_word_targets": dubious_word_targets,
        "positioned": counts["exact"] + counts["partial"],
        "total_text_blocks": counts["exact"] + counts["partial"] + counts["failed"],
        "windows_fallback": windows_fallback,
        "audio_source": audio_source,
        "invariants_ok": not invariant_violations,
        "invariant_violations": violations_to_dict(invariant_violations),
        "mean_word_confidence": (
            sum(all_word_scores) / len(all_word_scores)
            if all_word_scores
            else None
        ),
        "low_conf_word_count": sum(
            score < float(low_confidence_threshold) for score in all_word_scores
        ),
        "low_confidence_threshold": float(low_confidence_threshold),
        "degradation_step": degradation_step,
        "align_engine": align_engine,
        "dropped_anchor_ids": list(dropped_ids),
        "vocals_coherent": vocals_coherent,
        "vocals_reject_reason": vocals_reject_reason,
        "vocal_activity_coverage_s": vocal_activity_coverage_s,
        "unmatched_activity_intervals": list(unmatched_activity_intervals or []),
        "align_language": align_language,
        "align_language_source": align_language_source,
    }


ENGINE_GLOBAL = "wav2vec2.forced_align.global_star"
ENGINE_KARAOKE = "karaoke"
ENGINE_WINDOWS = "windows_degraded"


def _decode_16k(audio_path: str):
    """16 kHz mono float32, decoded with the bundled FFmpeg when present.

    ``whisperx.load_audio`` runs a bare ``ffmpeg`` from PATH, which the
    installer does not set up. Same command and output (s16le / 32768).
    """
    from src.core.hybrid_sync import load_audio_16k

    return load_audio_16k(audio_path)


def _load_align_audio(audio_path: str):
    """Load the 16 kHz mono waveform used by the global align backend."""
    try:
        return _decode_16k(audio_path)
    except AutoSyncError:
        raise
    except Exception as exc:  # noqa: BLE001
        raise AutoSyncError(
            QT_TRANSLATE_NOOP("CoreErrors", "Could not load the audio to align: {error}"),
            error=exc,
        ) from exc


def _restore_timings(lyrics_model: LyricsModel, snapshots: dict) -> list[int]:
    restored = []
    for block_id, timing in snapshots.items():
        if apply_timing(lyrics_model, block_id, timing):
            restored.append(block_id)
    return restored


def _shift_block_timings(blocks: Sequence[LyricBlock], delta_s: float) -> None:
    """Move aligned output onto the mix clock without changing lyric text."""
    delta = float(delta_s)
    for block in blocks:
        if not block.is_positioned():
            continue
        block.start_time += delta
        block.end_time += delta
        block.word_timings = [
            WordTiming(
                word=word.word,
                start_time=word.start_time + delta,
                end_time=word.end_time + delta,
                score=word.score,
                syllables=(
                    [
                        SyllableTiming(
                            text=s.text,
                            start_time=s.start_time + delta,
                            end_time=s.end_time + delta,
                            score=s.score,
                        )
                        for s in word.syllables
                    ]
                    if word.syllables
                    else None
                ),
            )
            for word in block.word_timings
        ]


def _shift_segment_times(segments: Sequence[dict], delta_s: float) -> None:
    """Move serialized segment/word times by the same clock delta."""
    delta = float(delta_s)
    for segment in segments:
        if segment.get("start") is not None:
            segment["start"] = float(segment["start"]) + delta
        if segment.get("end") is not None:
            segment["end"] = float(segment["end"]) + delta
        for word in segment.get("words") or []:
            if word.get("start") is not None:
                word["start"] = float(word["start"]) + delta
            if word.get("end") is not None:
                word["end"] = float(word["end"]) + delta


def _align_with_windows(
    blocks: List[LyricBlock],
    audio_path: str,
    *,
    language: str,
    device: str,
    model_name: str,
    duration: float,
    span: Optional[AnchorSpan],
    progress: Callable[[str], None],
    audio_time_offset_s: float = 0.0,
    vocal_intervals: Optional[Sequence[Tuple[float, float]]] = None,
) -> Tuple[List[dict], bool]:
    """Speech-clock / equal-split windows + WhisperX align (degradation only)."""
    progress("estimating_speech")
    whisper_lang = (
        language
        if (language and len(language) <= 3 and language != "auto")
        else DEFAULT_ALIGN_LANGUAGE
    )
    if vocal_intervals is not None:
        intervals = list(vocal_intervals)
        logger.info(
            "Auto-sync speech-timeline: using %d vocal intervals from vocal stem (ASR skipped)",
            len(intervals),
        )
    else:
        try:
            intervals = _estimate_speech_intervals(
                audio_path, language=whisper_lang, device=device, model_name=model_name
            )
        except AutoSyncError as exc:
            logger.warning(
                "Auto-sync speech-timeline failed (%s); using equal-split fallback",
                exc,
            )
            intervals = []

    audio_span = (
        (
            span[0] + audio_time_offset_s,
            span[1] + audio_time_offset_s,
        )
        if span is not None
        else None
    )
    segments, windows_fallback = _build_speech_clock_segments(
        blocks,
        intervals,
        duration=float(duration),
        span=audio_span,
        margin_s=_DEFAULT_SPEECH_MARGIN_S,
    )
    if not segments:
        raise AutoSyncError(
            QT_TRANSLATE_NOOP("CoreErrors", "The blocks have no usable text."),
        )
    if windows_fallback:
        logger.warning(
            "Auto-sync: equal-split fallback (%s)",
            "inside anchor span" if span else "full duration",
        )
    progress("aligning")
    align_result = _run_whisperx_align(
        audio_path, segments, language=whisper_lang, device=device
    )
    progress("mapping")
    _apply_align_result_to_blocks(blocks, align_result, segments)
    _shift_block_timings(blocks, -audio_time_offset_s)
    _shift_segment_times(segments, -audio_time_offset_s)
    return segments, windows_fallback


def _align_span_with_backend(
    interior: List[LyricBlock],
    backend: AlignmentBackend,
    audio,
    *,
    language: str,
    device: str,
    window: Tuple[float, float],
    stars_between_options: Sequence[int] = (1, 2),
    score_candidates: bool = False,
    vocal_intervals: Optional[Sequence[Tuple[float, float]]] = None,
) -> List[dict]:
    """Align one interior window, optionally scoring multiple target layouts."""
    last_error: BaseException | None = None
    snapshots = {block.id: timing_from_block(block) for block in interior}
    options = tuple(dict.fromkeys(int(value) for value in stars_between_options))
    if not options:
        raise ValueError("stars_between_options must not be empty")
    candidates: list[tuple[float, list[dict], dict]] = []

    unitizer = None
    if getattr(backend, "kind", "") == "romanized":
        from src.core.alignment.romanize import RomanizedUnitizer

        unitizer = RomanizedUnitizer()
    elif getattr(backend, "kind", "") == "phoneme":
        from src.core.alignment.g2p import PhonemicUnitizer

        unitizer = PhonemicUnitizer(language=language)

    def restore_snapshots() -> None:
        for block_id, timing in snapshots.items():
            block = next(b for b in interior if b.id == block_id)
            block.start_time = timing.start_time
            block.end_time = timing.end_time
            block.word_timings = list(timing.word_timings)

    for stars_between in options:
        restore_snapshots()
        try:
            tokens = build_align_tokens(
                interior, unitizer=unitizer, stars_between=stars_between
            )
            align_kwargs: dict[str, Any] = {"window": window}
            if vocal_intervals is not None:
                import inspect

                sig = inspect.signature(backend.align_global)
                if "vocal_intervals" in sig.parameters or any(
                    p.kind == inspect.Parameter.VAR_KEYWORD
                    for p in sig.parameters.values()
                ):
                    align_kwargs["vocal_intervals"] = vocal_intervals

            alignment = backend.align_global(
                audio,
                tokens,
                language,
                device,
                **align_kwargs,
            )
            align_result = token_alignment_to_segments(
                interior, alignment, unit_kind=getattr(backend, "kind", None)
            )
            segments_in = segments_in_for_blocks(interior, window[0], window[1])
            _apply_align_result_to_blocks(interior, align_result, segments_in)
            violations = [
                *verify_monotonic(interior),
                *verify_no_nesting(interior),
            ]
            if violations:
                last_error = AlignmentError(
                    QT_TRANSLATE_NOOP(
                        "CoreErrors", "The global alignment broke the phrase order invariants"
                    ),
                )
                continue
            if not score_candidates:
                return align_result["segments"]
            segments = deepcopy(align_result["segments"])
            confidence = [
                float(segment["score"])
                for segment in segments
                if segment.get("score") is not None
            ]
            candidates.append(
                (
                    sum(confidence) / len(confidence) if confidence else 0.0,
                    segments,
                    {block.id: timing_from_block(block) for block in interior},
                )
            )
        except (AlignmentError, AutoSyncError, ValueError, RuntimeError) as exc:
            last_error = exc
    if candidates:
        _, segments, best_timings = max(candidates, key=lambda item: item[0])
        for block_id, timing in best_timings.items():
            block = next(b for b in interior if b.id == block_id)
            block.start_time = timing.start_time
            block.end_time = timing.end_time
            block.word_timings = list(timing.word_timings)
        return segments
    restore_snapshots()
    raise AutoSyncError(
        QT_TRANSLATE_NOOP("CoreErrors", "Global alignment of the segment failed: {error}"),
        error=last_error,
    ) from last_error


def _refine_word_timings_with_backend(
    blocks: Sequence[LyricBlock],
    backend: AlignmentBackend,
    audio,
    *,
    language: str,
    device: str,
    passes: int,
    audio_time_offset_s: float = 0.0,
    excluded_block_ids: Optional[Sequence[int]] = None,
) -> list[int]:
    """Refine words inside fixed block spans, accepting only better scores."""
    if passes <= 0:
        return []
    excluded_ids = set(excluded_block_ids or [])
    refined_ids: list[int] = []

    unitizer = None
    if getattr(backend, "kind", "") == "romanized":
        from src.core.alignment.romanize import RomanizedUnitizer

        unitizer = RomanizedUnitizer()
    elif getattr(backend, "kind", "") == "phoneme":
        from src.core.alignment.g2p import PhonemicUnitizer

        unitizer = PhonemicUnitizer(language=language)

    for block in blocks:
        if block.id in excluded_ids or not block.is_positioned():
            continue
        display_words = block.get_words()
        if not display_words:
            continue
        block_window = (
            block.start_time + audio_time_offset_s,
            block.end_time + audio_time_offset_s,
        )
        for _ in range(passes):
            try:
                tokens = build_align_tokens(
                    [block], unitizer=unitizer, stars_between=1
                )
                alignment = backend.align_global(
                    audio,
                    tokens,
                    language,
                    device,
                    window=block_window,
                )
                result = token_alignment_to_segments(
                    [block], alignment, unit_kind=getattr(backend, "kind", None)
                )
                segments = result.get("segments") or []
                if len(segments) != 1:
                    break
                aligned_words = deepcopy(segments[0].get("words") or [])
                _shift_segment_times(aligned_words, -audio_time_offset_s)
                timed_words = [
                    word
                    for word in aligned_words
                    if word.get("start") is not None and word.get("end") is not None
                ]
                if len(timed_words) != len(display_words):
                    break
                candidate = _repair_word_timings(
                    _map_align_words_to_display(
                        display_words,
                        timed_words,
                        block.start_time,
                        block.end_time,
                    ),
                    block.start_time,
                    block.end_time,
                )
                original_word_timings = block.word_timings
                block.word_timings = candidate
                valid, _ = block.validate_word_timings()
                block.word_timings = original_word_timings
                if not valid or len(candidate) != len(display_words):
                    break
                if any(
                    word.start_time < block.start_time - 1e-9
                    or word.end_time > block.end_time + 1e-9
                    for word in candidate
                ):
                    break
                candidate_scores = [
                    float(word.score)
                    for word in candidate
                    if word.score is not None
                ]
                current_scores = [
                    float(word.score)
                    for word in block.word_timings or []
                    if word.score is not None
                ]
                candidate_mean = (
                    sum(candidate_scores) / len(candidate_scores)
                    if candidate_scores
                    else -1.0
                )
                current_mean = (
                    sum(current_scores) / len(current_scores)
                    if current_scores
                    else -1.0
                )
                if candidate_mean <= current_mean + 1e-6:
                    break
                block.word_timings = candidate
                if block.id not in refined_ids:
                    refined_ids.append(block.id)
            except (AlignmentError, AutoSyncError, ValueError, RuntimeError):
                break
    return refined_ids


def _align_with_global_cuts(
    blocks: List[LyricBlock],
    cuts: Sequence[AnchorCut],
    backend: Optional[AlignmentBackend],
    audio,
    *,
    language: str,
    device: str,
    duration: float,
    progress: Callable[[str], None],
    audio_path: Optional[str] = None,
    model_name: str = _ASR_MODEL_DEFAULT,
    audio_time_offset_s: float = 0.0,
    stars_between_options: Sequence[int] = (1, 2),
    score_candidates: bool = False,
    vocal_intervals: Optional[Sequence[Tuple[float, float]]] = None,
) -> Tuple[List[dict], Optional[str], bool]:
    """Freeze cut blocks and align each interior window independently.

    A failed interior window degrades to speech-clock/equal-split **inside
    that window only**; other cuts stay barriers.
    """
    progress("aligning")
    spans = resolve_alignment_spans(len(blocks), cuts, duration)
    segments: List[dict] = []
    degradation_step: Optional[str] = None
    windows_fallback = False
    for span in spans:
        if span["kind"] == "frozen":
            block = blocks[span["block_indices"][0]]
            segments.append(
                {
                    "_block_id": block.id,
                    "text": block.text,
                    "start": span["start"],
                    "end": span["end"],
                    "frozen": True,
                }
            )
            continue
        interior = [blocks[index] for index in span["block_indices"]]
        if not any((block.text or "").strip() for block in interior):
            continue
        mix_window = (span["start"], span["end"])
        window = (
            span["start"] + audio_time_offset_s,
            span["end"] + audio_time_offset_s,
        )
        progress("mapping")
        try:
            if backend is None:
                raise AutoSyncError(
                    QT_TRANSLATE_NOOP(
                        "CoreErrors",
                        "There is no global alignment backend for the interior.",
                    ),
                )
            aligned_segments = _align_span_with_backend(
                interior,
                backend,
                audio,
                language=language,
                device=device,
                window=window,
                stars_between_options=stars_between_options,
                score_candidates=score_candidates,
                vocal_intervals=vocal_intervals,
            )
            _shift_block_timings(interior, -audio_time_offset_s)
            _shift_segment_times(aligned_segments, -audio_time_offset_s)
            segments.extend(aligned_segments)
        except (AlignmentError, AutoSyncError, ValueError, RuntimeError) as exc:
            if not audio_path:
                raise
            logger.warning(
                "Auto-sync: span [%.3f, %.3f) failed (%s); degrading that window",
                window[0],
                window[1],
                exc,
            )
            window_segments, fallback = _align_with_windows(
                interior,
                audio_path,
                language=language,
                device=device,
                model_name=model_name,
                duration=duration,
                span=mix_window,
                progress=progress,
                audio_time_offset_s=audio_time_offset_s,
                vocal_intervals=vocal_intervals,
            )
            segments.extend(window_segments)
            degradation_step = "global_failed"
            windows_fallback = windows_fallback or fallback
    return segments, degradation_step, windows_fallback


def _usable_global_cuts(
    blocks: Sequence[LyricBlock],
    duration: float,
) -> Tuple[Optional[List[AnchorCut]], List[int], str]:
    cuts, dropped, source = resolve_anchor_cuts(blocks)
    if not cuts:
        return None, dropped, source
    kept: List[AnchorCut] = []
    for cut in cuts:
        if cut.start >= float(duration):
            dropped.append(blocks[cut.index].id)
            continue
        kept.append(cut)
    if not kept:
        return None, dropped, "none" if source != "explicit" else source
    try:
        resolve_alignment_spans(len(blocks), kept, float(duration))
    except ValueError as exc:
        logger.warning("Auto-sync: hard cuts unusable (%s); degrading", exc)
        return None, dropped, source
    return kept, dropped, source


def _hybrid_audio_inputs(
    audio_path: Optional[str],
    *,
    audio_source: Optional[str],
    meta: dict,
    progress_callback: Optional[Callable[[str], None]],
) -> tuple[Optional[str], Optional[str], float, bool]:
    """``(mix, vocals, vocals_offset_s, separated)`` for the hybrid engine."""
    mix = meta.get("mix_path") or (audio_path if audio_source != "vocals" else None)
    vocals = meta.get("vocals_path") or (audio_path if audio_source == "vocals" else None)
    offset = 0.0
    if vocals and meta.get("vocals_offset_applied"):
        offset = float(meta.get("vocals_offset_estimated_s") or 0.0)
    separated = False
    if vocals is None and mix and meta.get("separation_cache_dir"):
        from src.core.separation import prepare_vocals

        vocals = prepare_vocals(
            mix, meta["separation_cache_dir"], progress=progress_callback
        )
        separated = vocals is not None
    return mix, vocals, offset, separated


def resync_block_to_audio(
    block: LyricBlock,
    audio_path: str,
    *,
    language: Optional[str] = None,
    audio_source: Optional[str] = None,
    audio_meta: Optional[dict] = None,
    progress_callback: Optional[Callable[[str], None]] = None,
    word_index: Optional[int] = None,
) -> Tuple[WordTiming, ...]:
    """Re-sync one phrase with the hybrid engine, keeping its start and end.

    With ``word_index``, only that word's syllables are re-synced (the word
    keeps its start and end). Uses the same audio as a full Auto-Sync (mix +
    vocals, separated vocals from the project cache). Returns the block's
    new word timings.
    """
    from src.core.alignment.karaoke_language import resolve_karaoke_language
    from src.core.hybrid_sync import resync_block, resync_word_syllables

    mix, vocals, offset, _separated = _hybrid_audio_inputs(
        audio_path,
        audio_source=audio_source,
        meta=audio_meta or {},
        progress_callback=progress_callback,
    )
    lang, _source = resolve_karaoke_language([block], language)
    if word_index is not None:
        return resync_word_syllables(
            block,
            word_index,
            mix,
            vocals,
            vocals_offset_s=offset,
            language=lang,
            progress_callback=progress_callback,
        )
    return resync_block(
        block,
        mix,
        vocals,
        vocals_offset_s=offset,
        language=lang,
        progress_callback=progress_callback,
    )


def _sync_with_hybrid(
    lyrics_model: LyricsModel,
    audio_path: str,
    *,
    language: Optional[str],
    audio_source: Optional[str],
    audio_meta: Optional[dict],
    progress_callback: Optional[Callable[[str], None]],
) -> dict:
    """Hybrid karaoke engine: mix + vocals (user stem or separated from mix)."""
    from src.core.alignment.karaoke_language import resolve_karaoke_language
    from src.core.hybrid_sync import hybrid_sync

    meta = audio_meta or {}
    mix, vocals, offset, separated = _hybrid_audio_inputs(
        audio_path,
        audio_source=audio_source,
        meta=meta,
        progress_callback=progress_callback,
    )
    lang, lang_source = resolve_karaoke_language(lyrics_model.get_blocks(), language)
    report = hybrid_sync(
        lyrics_model,
        mix,
        vocals,
        vocals_offset_s=offset,
        language=lang,
        progress_callback=progress_callback,
    )
    report["align_language"] = lang
    report["align_language_source"] = lang_source
    report["vocals_offset_applied"] = bool(offset)
    for key in ("vocals_coherent", "vocals_reject_reason", "mix_duration_s", "vocals_duration_s"):
        report[key] = meta.get(key)
    report["vocals_separated"] = separated
    return report


def _validate_sync_inputs(audio_path: str, blocks: Sequence[LyricBlock]) -> None:
    """Raise :class:`AutoSyncError` when there is no audio or nothing to align."""
    if not audio_path or not os.path.isfile(audio_path):
        raise AutoSyncError(
            QT_TRANSLATE_NOOP("CoreErrors", "Audio file not found: {path}"),
            path=audio_path,
        )
    if not blocks or not any((b.text or "").strip() for b in blocks):
        raise AutoSyncError(
            QT_TRANSLATE_NOOP("CoreErrors", "There are no lyric blocks to align."),
        )


def _require_vocals_for_phonetic(
    backend_engine: Optional[str],
    alignment_backend: Optional[AlignmentBackend],
    audio_source: Optional[str],
) -> None:
    """The IPA engine only works on an isolated vocals stem."""
    needs_vocals = backend_engine in (
        "phoneme_ipa",
        "wav2vec2_lv60_espeak_cv_ft",
    ) or getattr(alignment_backend, "requires_vocals", False)
    if needs_vocals and audio_source != "vocals":
        raise VocalsRequiredError(
            QT_TRANSLATE_NOOP(
                "CoreErrors",
                "The IPA phonetic engine ('phoneme_ipa') requires the vocals track, not "
                "the mix. Provide the separated vocals track (UVR) to use this engine.",
            ),
        )


def _resolve_audio_duration(audio_path: str) -> float:
    """Media duration in seconds, decoding with WhisperX when probing fails."""
    duration = get_media_duration(audio_path)
    if duration is None or duration <= 0:
        whisperx = _import_whisperx()
        try:
            loaded = _decode_16k(audio_path)
            duration = float(len(loaded) / _WHISPERX_SR)
        except Exception as exc:  # noqa: BLE001 - surfaced as a typed AutoSyncError
            raise AutoSyncError(
                QT_TRANSLATE_NOOP("CoreErrors", "Could not get the audio duration: {error}"),
                error=exc,
            ) from exc
    return float(duration)


def _resolve_device(device: Optional[str]) -> str:
    """Explicit device, else CUDA when torch sees it, else CPU."""
    if device is not None:
        return device
    try:
        import torch

        return "cuda" if torch.cuda.is_available() else "cpu"
    except ImportError:
        return "cpu"


def _vocals_time_offset(audio_source: Optional[str], audio_meta: Optional[dict]) -> float:
    """Seconds the vocals stem is shifted against the mix clock (0 when unused)."""
    meta = audio_meta or {}
    if audio_source == "vocals" and meta.get("vocals_offset_applied", False):
        return float(meta.get("vocals_offset_estimated_s") or 0.0)
    return 0.0


def _resolve_vocal_intervals(
    vocal_intervals: Optional[Sequence[Tuple[float, float]]],
    audio_meta: Optional[dict],
    audio_source: Optional[str],
    audio_path: str,
    audio_time_offset_s: float,
) -> Optional[List[Tuple[float, float]]]:
    """Vocal-activity prior: explicit > audio_meta > detected on the vocals stem.

    Detection failures are logged and yield ``None`` (no prior), never an error.
    """
    if vocal_intervals is not None:
        return [tuple(item) for item in vocal_intervals]  # type: ignore[misc]
    if audio_meta and "vocal_intervals" in audio_meta:
        return [tuple(item) for item in audio_meta["vocal_intervals"]]  # type: ignore[misc]
    if audio_source != "vocals" or not audio_path or not os.path.isfile(audio_path):
        return None
    try:
        from src.core.alignment.vocal_activity import detect_vocal_activity

        v_audio = _load_align_audio(audio_path)
        raw_intervals = detect_vocal_activity(v_audio, _WHISPERX_SR)
        if audio_time_offset_s == 0.0:
            return raw_intervals
        return [
            (max(0.0, s - audio_time_offset_s), max(0.0, e - audio_time_offset_s))
            for s, e in raw_intervals
        ]
    except Exception as exc:  # noqa: BLE001 - the prior is optional
        logger.warning("Auto-sync: vocal activity detection failed: %s", exc)
        return None


def _is_phonetic_backend(backend: Optional[AlignmentBackend]) -> bool:
    """Phonetic backends may fail on missing deps; they degrade to grapheme."""
    return getattr(backend, "kind", "") in ("romanized", "phoneme") or getattr(
        backend, "model_id", ""
    ) in ("mms_fa", "wav2vec2_lv60_espeak_cv_ft")


@dataclass
class _CutAlignment:
    """Outcome of aligning the spans between hard cuts."""

    segments: Optional[List[dict]]
    degraded: Optional[str]
    fallback: bool
    backend: Optional[AlignmentBackend]
    audio: Any


def _align_between_cuts(
    blocks: List[LyricBlock],
    cuts: Sequence[Any],
    backend: Optional[AlignmentBackend],
    *,
    align_engine: str,
    audio_path: str,
    audio_source: Optional[str],
    duration: float,
    language: str,
    device: str,
    model_name: str,
    progress: Callable[[str], None],
    audio_time_offset_s: float,
    quality_profile: AutoSyncQualityProfile,
    vocal_intervals: Optional[List[Tuple[float, float]]],
    allow_degradation: bool,
) -> _CutAlignment:
    """Align every interior span with the CTC backend, keeping the cuts fixed.

    The backend and its audio are created lazily, only when a span needs
    alignment. A failing phonetic backend degrades once to the grapheme
    wav2vec2 backend; any other failure propagates.
    """
    audio = None
    spans = resolve_alignment_spans(len(blocks), cuts, duration)
    needs_align = any(item["kind"] == "align" for item in spans)
    if needs_align:
        if backend is None:
            from src.core.alignment.factory import resolve_alignment_backend

            backend = resolve_alignment_backend(
                align_engine, has_vocals=(audio_source == "vocals")
            )
            audio = _load_align_audio(audio_path)
        else:
            import numpy as np

            audio = np.zeros(max(1, int(duration * _WHISPERX_SR)), dtype=np.float32)

    def run(active_backend: Optional[AlignmentBackend]):
        return _align_with_global_cuts(
            blocks,
            cuts,
            active_backend,
            audio,
            language=language,
            device=device,
            duration=duration,
            progress=progress,
            audio_path=audio_path,
            model_name=model_name,
            audio_time_offset_s=audio_time_offset_s,
            stars_between_options=quality_profile.stars_between_options,
            score_candidates=quality_profile.extra_scoring,
            vocal_intervals=vocal_intervals,
        )

    if not needs_align:
        segments, degraded, fallback = run(backend)
        return _CutAlignment(segments, degraded, fallback, backend, audio)

    try:
        segments, degraded, fallback = run(backend)
    except Exception as exc:  # noqa: BLE001 - re-raised unless the backend is phonetic
        if not _is_phonetic_backend(backend):
            raise
        logger.warning(
            "Auto-sync: phonetic alignment failed (%s); degrading to grapheme", exc
        )
        degraded = "phonetic_unavailable"
        from src.core.alignment.wav2vec2 import Wav2Vec2ForcedAlignBackend

        backend = Wav2Vec2ForcedAlignBackend()
        try:
            segments, _, fallback = run(backend)
        except Exception:
            if not allow_degradation:
                raise
            segments = []
            fallback = True
    return _CutAlignment(segments, degraded, fallback, backend, audio)


@dataclass
class _InvariantRepair:
    """What the post-alignment invariant pass found and fixed."""

    violations: list
    suspicious_block_ids: list
    normalized_block_ids: list


def _enforce_block_invariants(blocks: List[LyricBlock]) -> _InvariantRepair:
    """Record invariant violations, then clamp, reorder and repair timings."""
    violations = [
        *verify_monotonic(blocks),
        *verify_no_nesting(blocks),
        *verify_duration_limits(blocks),
    ]
    suspicious_block_ids = clamp_suspicious_durations(blocks)
    normalized_block_ids = enforce_monotonic(blocks)
    _resolve_block_overlaps(blocks)
    for block in blocks:
        if block.is_positioned() and block.word_timings:
            block.word_timings = _repair_word_timings(
                block.word_timings, block.start_time, block.end_time
            )
    return _InvariantRepair(violations, suspicious_block_ids, normalized_block_ids)


def _vocal_activity_summary(
    vocal_intervals: Optional[List[Tuple[float, float]]],
    blocks: Sequence[LyricBlock],
) -> Tuple[Optional[float], List[Tuple[float, float]]]:
    """Total sung time and the sung stretches no positioned block covers."""
    if vocal_intervals is None:
        return None, []
    from src.core.alignment.vocal_activity import (
        find_unmatched_activity_intervals,
        total_vocal_activity_duration,
    )

    positioned_spans = [
        (float(b.start_time), float(b.end_time))
        for b in blocks
        if b.is_positioned() and float(b.end_time) > float(b.start_time)
    ]
    return (
        total_vocal_activity_duration(vocal_intervals),
        find_unmatched_activity_intervals(
            vocal_intervals,
            positioned_spans,
            min_unmatched_duration_s=0.5,
        ),
    )


def _add_run_metadata(
    report: dict,
    *,
    cuts: Optional[Sequence[Any]],
    span: Optional[AnchorSpan],
    anchor_mode: str,
    anchors_preserved: list,
    quality_profile: AutoSyncQualityProfile,
    lang: str,
    lang_source: str,
    refined_block_ids: list,
    backend: Optional[AlignmentBackend],
    audio_source: Optional[str],
    audio_meta: Optional[dict],
) -> None:
    """Extend the quality report with anchors, quality profile, model and stems."""
    if cuts:
        report["anchor_span"] = [cuts[0].start, cuts[-1].end]
    else:
        report["anchor_span"] = list(span) if span is not None else None
    report["anchor_mode"] = anchor_mode
    report["anchors_preserved"] = anchors_preserved
    report["quality_mode"] = quality_profile.mode
    report["align_language"] = lang
    report["align_language_source"] = lang_source
    report["quality_word_refinement_passes"] = quality_profile.word_refinement_passes
    report["quality_extra_scoring"] = quality_profile.extra_scoring
    report["refined_word_block_ids"] = refined_block_ids
    report["align_units_kind"] = getattr(backend, "kind", "grapheme")
    report["align_model_id"] = getattr(backend, "model_id", "whisperx_wav2vec2")
    report["wildcard_unit_rate"] = float(getattr(backend, "last_wildcard_rate", 0.0))
    report["stem_role_used"] = (audio_meta or {}).get("stem_role_used") or (
        "vocals" if audio_source == "vocals" else "mix"
    )
    if audio_meta:
        report["mix_duration_s"] = audio_meta.get("mix_duration_s")
        report["vocals_duration_s"] = audio_meta.get("vocals_duration_s")
        report["vocals_offset_estimated_s"] = audio_meta.get("vocals_offset_estimated_s")
        report["vocals_offset_confidence"] = audio_meta.get("vocals_offset_confidence")
        report["vocals_offset_applied"] = bool(
            audio_meta.get("vocals_offset_applied", False)
        )
    else:
        report["vocals_offset_estimated_s"] = None
        report["vocals_offset_confidence"] = None
        report["vocals_offset_applied"] = False


def _write_run_diagnostic(
    report: dict,
    segments: Optional[List[dict]],
    cuts: Optional[Sequence[Any]],
) -> None:
    """Persist the per-run diagnostic sidecar."""
    write_sync_diagnostic(
        {
            "align_engine": report.get("align_engine"),
            "align_language": report.get("align_language"),
            "align_language_source": report.get("align_language_source"),
            "degradation_step": report.get("degradation_step"),
            "stem_role_used": report.get("stem_role_used"),
            "stem_reject_reason": report.get("vocals_reject_reason"),
            "vocal_activity_coverage_s": report.get("vocal_activity_coverage_s"),
            "unmatched_activity_intervals": report.get("unmatched_activity_intervals"),
            "anchor_mode": report.get("anchor_mode"),
            "anchor_span": report.get("anchor_span"),
            "dropped_anchor_ids": report.get("dropped_anchor_ids"),
            "invariants_ok": report.get("invariants_ok"),
            "invariant_violations": report.get("invariant_violations"),
            "segments": segments,
            "cuts": [
                {"index": cut.index, "start": cut.start, "end": cut.end}
                for cut in (cuts or [])
            ],
            "quality_report": report,
        }
    )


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
    alignment_backend: Optional[AlignmentBackend] = None,
    audio_meta: Optional[dict] = None,
    align_engine: Optional[str] = None,
    allow_degradation: bool = True,
    vocal_intervals: Optional[Sequence[Tuple[float, float]]] = None,
) -> dict:
    """Align fixed user lyrics to ``audio_path``.

    The ``karaoke`` engine (default for Japanese) is delegated whole to
    :func:`_sync_with_hybrid`. The other engines run these stages:

    1. validate inputs and resolve language, duration, device and vocal prior;
    2. align: positioned anchors (any monotonic subset; legacy first+last if
       none are marked) are hard cuts and each interior span is aligned with
       the CTC backend. Without usable cuts, speech-clock windows are a
       marked-dubious degradation step — never unconstrained global;
    3. enforce block invariants and restore the frozen anchors;
    4. optionally refine word timings;
    5. build the quality report and write the diagnostic sidecar.

    Mutates ``lyrics_model`` in place (caller should pass a clone).
    ``model_name`` selects the ASR model used only for degraded windows;
    alignment uses the language-specific wav2vec2 model from WhisperX.
    ``quality_mode`` selects effort within the same wav2vec2 backend:
    ``fast`` uses one target layout, ``balanced`` keeps the standard retry,
    and ``max`` tries the finer target layout first. Word-refinement pass
    counts are exposed for the next refinement phase.
    ``alignment_backend`` is a test seam; production constructs the wav2vec2
    backend lazily.

    Returns:
        Quality report dict from :func:`build_quality_report`, plus
        ``windows_fallback`` / ``anchor_span`` / ``align_engine`` metadata.

    Raises:
        AutoSyncError: missing deps, bad audio, OOM, align failure, or
            zero positioned blocks.
    """
    quality_profile = resolve_quality_profile(quality_mode)

    def _progress(code: str) -> None:
        if progress_callback is not None:
            progress_callback(code)

    blocks = lyrics_model.get_blocks()
    _validate_sync_inputs(audio_path, blocks)

    if align_engine == ENGINE_KARAOKE and alignment_backend is None:
        return _sync_with_hybrid(
            lyrics_model,
            audio_path,
            language=language,
            audio_source=audio_source,
            audio_meta=audio_meta,
            progress_callback=progress_callback,
        )

    # 1. Inputs.
    backend_engine = align_engine or getattr(alignment_backend, "model_id", None)
    _require_vocals_for_phonetic(backend_engine, alignment_backend, audio_source)
    lang, lang_source = resolve_align_language_and_source(
        language,
        align_engine=backend_engine,
        text=" ".join((b.text or "") for b in blocks),
    )
    requested = None if language is None else str(language).strip().lower()
    if requested in (None, "", "auto"):
        logger.info(
            "Auto-sync: language auto/empty → %s (source=%s, engine=%s)",
            lang,
            lang_source,
            backend_engine,
        )
    duration = _resolve_audio_duration(audio_path)
    device = _resolve_device(device)

    span = _resolve_anchor_span(blocks)
    cuts, dropped_anchor_ids, cut_source = _usable_global_cuts(blocks, duration)
    anchor_mode = cut_source if cuts else "none"
    frozen_snapshots = {}
    if cuts is not None:
        frozen_snapshots = {
            blocks[cut.index].id: timing_from_block(blocks[cut.index]) for cut in cuts
        }
    if cuts:
        logger.info(
            "Auto-sync hard cuts: %s n=%d span [%.3f, %.3f]",
            cut_source,
            len(cuts),
            cuts[0].start,
            cuts[-1].end,
        )

    asr_name = (model_name or _ASR_MODEL_DEFAULT).strip() or _ASR_MODEL_DEFAULT
    align_engine = align_engine or getattr(alignment_backend, "model_id", None) or ENGINE_GLOBAL
    audio_time_offset_s = _vocals_time_offset(audio_source, audio_meta)
    resolved_vocal_intervals = _resolve_vocal_intervals(
        vocal_intervals, audio_meta, audio_source, audio_path, audio_time_offset_s
    )

    # 2. Alignment.
    degradation_step: Optional[str] = None
    backend = alignment_backend
    audio = None
    if cuts is None:
        align_engine = ENGINE_WINDOWS
        degradation_step = "no_anchors"
        logger.info("Auto-sync: no hard cuts; degrading to windows")
        report_segments, windows_fallback = _align_with_windows(
            blocks,
            audio_path,
            language=lang,
            device=device,
            model_name=asr_name,
            duration=duration,
            span=span,
            progress=_progress,
            audio_time_offset_s=audio_time_offset_s,
            vocal_intervals=resolved_vocal_intervals,
        )
    else:
        aligned = _align_between_cuts(
            blocks,
            cuts,
            backend,
            align_engine=align_engine,
            audio_path=audio_path,
            audio_source=audio_source,
            duration=duration,
            language=lang,
            device=device,
            model_name=asr_name,
            progress=_progress,
            audio_time_offset_s=audio_time_offset_s,
            quality_profile=quality_profile,
            vocal_intervals=resolved_vocal_intervals,
            allow_degradation=allow_degradation,
        )
        report_segments = aligned.segments
        backend, audio = aligned.backend, aligned.audio
        if aligned.degraded:
            degradation_step = aligned.degraded
            align_engine = ENGINE_WINDOWS
        windows_fallback = aligned.fallback

    # 3. Invariants; anchors win over anything the aligner produced.
    repair = _enforce_block_invariants(blocks)
    _restore_timings(lyrics_model, frozen_snapshots)

    # 4. Word refinement.
    refined_block_ids: list[int] = []
    if (
        cuts
        and backend is not None
        and audio is not None
        and quality_profile.word_refinement_passes > 0
    ):
        refined_block_ids = _refine_word_timings_with_backend(
            blocks,
            backend,
            audio,
            language=lang,
            device=device,
            passes=quality_profile.word_refinement_passes,
            audio_time_offset_s=audio_time_offset_s,
            excluded_block_ids=frozen_snapshots,
        )
    anchors_preserved = [
        block_id
        for block_id in frozen_snapshots
        if getattr(lyrics_model.get_block(block_id), "anchor", False)
    ]

    # 5. Report.
    vocal_activity_coverage_s, unmatched_activity_intervals = _vocal_activity_summary(
        resolved_vocal_intervals, blocks
    )
    report = build_quality_report(
        lyrics_model,
        windows_fallback=windows_fallback,
        segments_in=report_segments if degradation_step else None,
        audio_source=audio_source,
        invariant_violations=repair.violations,
        normalized_block_ids=repair.normalized_block_ids,
        suspicious_block_ids=repair.suspicious_block_ids,
        degradation_step=degradation_step,
        align_engine=align_engine,
        dropped_anchor_ids=dropped_anchor_ids,
        vocals_coherent=(audio_meta or {}).get("vocals_coherent"),
        vocals_reject_reason=(audio_meta or {}).get("vocals_reject_reason"),
        vocal_activity_coverage_s=vocal_activity_coverage_s,
        unmatched_activity_intervals=unmatched_activity_intervals,
        align_language=lang,
        align_language_source=lang_source,
    )
    _add_run_metadata(
        report,
        cuts=cuts,
        span=span,
        anchor_mode=anchor_mode,
        anchors_preserved=anchors_preserved,
        quality_profile=quality_profile,
        lang=lang,
        lang_source=lang_source,
        refined_block_ids=refined_block_ids,
        backend=backend,
        audio_source=audio_source,
        audio_meta=audio_meta,
    )
    if report["positioned"] == 0:
        raise AutoSyncError(
            QT_TRANSLATE_NOOP(
                "CoreErrors",
                "No block could be aligned to the audio. Check the language, the main file and "
                "that the lyrics match.",
            ),
        )
    _write_run_diagnostic(report, report_segments, cuts)
    return report
