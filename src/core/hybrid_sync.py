"""Hybrid karaoke Auto-Sync (PLAN_AUTO_SYNC_HIBRIDO).

Three independent CTC "opinions" align the fixed lyrics over the whole song —
no manual anchors needed:

- ``karaoke_mix``: romaji karaoke model (MMS-300m fine-tuned on Japanese
  karaoke timings) on the full mix;
- ``karaoke_vocals``: same model on the vocals stem;
- ``kana_vocals``: Japanese kana speech model on the vocals stem.

Non-Japanese songs (EVAL_MULTI_IDIOMA.md) use another profile: the w2v-BERT
lyrics model (trained on sung lyrics, multilingual) on the vocals stem and on
the mix, with its own onset shift per language (``LYRICS_ONSET_SHIFT_S``).
The Japanese path is unchanged.

Per word, onsets that agree (``AGREE_S``) are averaged; a word without a
majority keeps the best single opinion and is flagged as dubious. Explicit
user anchors stay frozen and split the song into independent windows.
Karaoke syllables come from morae (``align_text``); last words of a line are
extended over sustained notes using vocal activity on the stem.
"""

from __future__ import annotations

import logging
import os
import statistics
import threading
from dataclasses import dataclass, field
from typing import Callable, Optional, Sequence

from src.core.alignment.align_text import AlignWord, classify_block_words, mora_display_syllables
from src.core.alignment.char_ctc import STAR, CharCTCAligner, WordSpan, romaji_ctc_text
from src.core.stems import AutoSyncError
from src.core.sync_invariants import verify_monotonic, verify_no_nesting
from src.core.timing_ops import (
    BlockTiming,
    fit_word_timings,
    move_block,
    rescale_syllables,
)
from src.core.user_errors import QT_TRANSLATE_NOOP
from src.models import LyricBlock, LyricsModel, SyllableTiming, WordTiming

logger = logging.getLogger(__name__)

ENGINE_ID = "karaoke"
SAMPLE_RATE = 16000

AGREE_S = 0.12
# Measured on the benchmark (Fase 2): every model fires ~50-80 ms before the
# human-timed onset; +60 ms is the cross-validated shift.
ONSET_SHIFT_S = 0.06
# Non-Japanese songs use the w2v-BERT lyrics model (vocals + mix opinions).
# It fires late, not early; shifts are leave-one-song-out cross-validated on
# JamendoLyrics (EVAL_MULTI_IDIOMA.md). Unknown/auto language: pooled value.
LYRICS_ONSET_SHIFT_S = {"es": -0.03, "de": -0.055, "fr": -0.015, "en": -0.075}
LYRICS_DEFAULT_SHIFT_S = -0.045
# Its two opinions come from one model, so they agree more often; flag a word
# only when they are clearly apart (or both scored low). Measured from the
# median: with two opinions, 0.125 = more than 0.25 s between them.
LYRICS_AGREE_S = 0.125
# Gap above which the space between two words is a real pause, not legato.
PAUSE_GAP_S = 0.35
MAX_SUSTAIN_S = 4.0
MIN_WORD_S = 0.05

CONFIDENCE_ALL_AGREE = 1.0
CONFIDENCE_MAJORITY = 0.8
CONFIDENCE_SINGLE = 0.3
SINGLE_SCORE_OK = 0.3

_ALIGNER_CACHE: dict[str, CharCTCAligner] = {}
# Each aligner holds a 1-2 GB model: never build the same one twice at once.
_ALIGNER_LOCK = threading.Lock()


_REGISTRY_ID = {
    "kana": "sakasegawa_kana_ctc",
    "romaji": "nextfire_mms300m_karaoke_ja",
    "lyrics": "w2vbert_music_lyrics",
}


def _aligner(kind: str) -> CharCTCAligner:
    with _ALIGNER_LOCK:
        return _aligner_locked(kind)


def release_aligners() -> int:
    """Forget the cached aligners (their models are freed once unreferenced)."""
    with _ALIGNER_LOCK:
        count = len(_ALIGNER_CACHE)
        _ALIGNER_CACHE.clear()
    return count


def _aligner_locked(kind: str) -> CharCTCAligner:
    if kind not in _ALIGNER_CACHE:
        from src.core.alignment.model_registry import assert_usable_in_product

        assert_usable_in_product(_REGISTRY_ID[kind])
        if kind == "kana":
            from src.core.alignment.kana_ctc import KanaCTCAligner

            _ALIGNER_CACHE[kind] = KanaCTCAligner()
        elif kind == "lyrics":
            from src.core.alignment.w2vbert_ctc import W2VBertLyricsAligner

            _ALIGNER_CACHE[kind] = W2VBertLyricsAligner()
        else:
            _ALIGNER_CACHE[kind] = CharCTCAligner()
    return _ALIGNER_CACHE[kind]


def is_japanese_language(language: str) -> bool:
    return (language or "").strip().lower().startswith("ja")


@dataclass(frozen=True)
class _Profile:
    """Per-language engine setup: which opinions, onset shift, fusion rule."""

    japanese: bool
    shift_s: float
    agree_s: float
    model_id: str


def _profile(language: str) -> _Profile:
    if is_japanese_language(language):
        return _Profile(True, ONSET_SHIFT_S, AGREE_S, "nextfire_mms300m_karaoke_ja+kana_ctc")
    code = (language or "").strip().lower()[:2]
    return _Profile(
        False,
        LYRICS_ONSET_SHIFT_S.get(code, LYRICS_DEFAULT_SHIFT_S),
        LYRICS_AGREE_S,
        "w2vbert_music_lyrics",
    )


def _sources(mix, vocals, profile: _Profile) -> list[tuple[str, object, str]]:
    """``(opinion name, audio, aligner kind)``; order = preference on disagreement."""
    sources: list[tuple[str, object, str]] = []
    has_mix = mix is not None and len(mix)
    has_vocals = vocals is not None and len(vocals)
    if profile.japanese:
        if has_mix:
            sources.append(("karaoke_mix", mix, "romaji"))
        if has_vocals:
            sources.append(("karaoke_vocals", vocals, "romaji"))
            sources.append(("kana_vocals", vocals, "kana"))
    else:
        if has_vocals:
            sources.append(("lyrics_vocals", vocals, "lyrics"))
        if has_mix:
            sources.append(("lyrics_mix", mix, "lyrics"))
    return sources


def load_audio_16k(path: str):
    """Mono 16 kHz float32 via ffmpeg (any container the app accepts)."""
    import subprocess

    import numpy as np

    ffmpeg = _ffmpeg_binary()
    try:
        out = subprocess.run(
            [ffmpeg, "-nostdin", "-loglevel", "error", "-i", path,
             "-f", "s16le", "-ac", "1", "-ar", str(SAMPLE_RATE), "-"],
            capture_output=True,
            check=True,
        ).stdout
    except (OSError, subprocess.CalledProcessError) as exc:
        raise AutoSyncError(
            QT_TRANSLATE_NOOP("CoreErrors", "Could not load the audio {path}: {error}"),
            path=path,
            error=exc,
        ) from exc
    return np.frombuffer(out, np.int16).astype(np.float32) / 32768.0


def _ffmpeg_binary() -> str:
    import shutil
    from pathlib import Path

    bundled = Path(__file__).resolve().parents[2] / "ffmpeg" / (
        "ffmpeg.exe" if os.name == "nt" else "ffmpeg"
    )
    if bundled.exists():
        return str(bundled)
    return shutil.which("ffmpeg") or "ffmpeg"


def shift_to_mix_clock(vocals, offset_s: float):
    """Vocals sample ``t + offset`` ↔ mix time ``t`` (same convention as auto_sync)."""
    import numpy as np

    shift = int(round(offset_s * SAMPLE_RATE))
    if shift > 0:
        return vocals[shift:]
    if shift < 0:
        return np.concatenate([np.zeros(-shift, dtype=vocals.dtype), vocals])
    return vocals


@dataclass
class _Opinion:
    name: str
    spans: list[list[Optional[WordSpan]]]


@dataclass
class _WordResult:
    start: Optional[float]
    end: Optional[float]
    confidence: float
    chars: list[tuple[str, float, float, float]] = field(default_factory=list)


def _lines_for(words_per_block: Sequence[Sequence[AlignWord]], kind: str) -> list[list[str]]:
    lines = []
    for words in words_per_block:
        if kind == "kana":
            lines.append([w.kana if w.lang == "ja" else STAR for w in words])
        elif kind == "lyrics":
            from src.core.alignment.w2vbert_ctc import lyrics_ctc_text

            lines.append([lyrics_ctc_text(w.display) for w in words])
        else:
            lines.append([romaji_ctc_text(w.latin) for w in words])
    return lines


def fuse_word(
    spans: Sequence[Optional[WordSpan]],
    agree_s: float = AGREE_S,
    flag_low_scores: bool = False,
) -> _WordResult:
    """Fuse one word's opinions (order = preference when they disagree).

    ``flag_low_scores``: agreeing opinions that all scored below
    ``SINGLE_SCORE_OK`` still count as a single (dubious) opinion.
    """
    result = _fuse_word(spans, agree_s)
    if flag_low_scores and result.confidence > CONFIDENCE_SINGLE:
        scores = [s.score for s in spans if s is not None]
        if len(scores) > 1 and all(score < SINGLE_SCORE_OK for score in scores):
            result.confidence = CONFIDENCE_SINGLE
    return result


def _fuse_word(spans: Sequence[Optional[WordSpan]], agree_s: float) -> _WordResult:
    available = [s for s in spans if s is not None]
    if not available:
        return _WordResult(None, None, 0.0)
    starts = [s.start for s in available]
    median = statistics.median(starts)
    close = [s for s in available if abs(s.start - median) <= agree_s]
    if len(spans) == 1:
        # Mix-only run: no second opinion; fall back to the CTC score.
        start = available[0].start
        confidence = CONFIDENCE_MAJORITY if available[0].score >= SINGLE_SCORE_OK else CONFIDENCE_SINGLE
        chosen = available
    elif len(close) >= 2:
        start = sum(s.start for s in close) / len(close)
        confidence = CONFIDENCE_ALL_AGREE if len(close) == len(spans) else CONFIDENCE_MAJORITY
        chosen = close
    else:
        start = available[0].start
        confidence = CONFIDENCE_SINGLE
        chosen = [available[0]]
    # Character detail from the romaji opinion closest to the fused onset.
    detail = min(
        (s for s in chosen if s.chars and s.chars[0][0] != STAR),
        key=lambda s: abs(s.start - start),
        default=chosen[0],
    )
    delta = start - detail.start
    chars = [(c, a + delta, b + delta, sc) for c, a, b, sc in detail.chars]
    end = detail.end + delta
    return _WordResult(start, end, confidence, chars)


def _syllables_for(
    display: str, result: _WordResult, start: float, end: float
) -> Optional[list[SyllableTiming]]:
    parts = mora_display_syllables(display)
    if len(parts) <= 1:
        return None
    sizes = [len(romaji_ctc_text(p)) for p in parts]
    chars = [c for c in result.chars if c[0] != STAR]
    starts: list[float] = []
    if chars and sum(sizes) == len(chars) and all(sizes):
        cursor = 0
        for size in sizes:
            # Relative to the word onset: the fused/shifted start moves them all.
            starts.append(chars[cursor][1] - result.start + start)
            cursor += size
    else:
        total = max(1, sum(sizes))
        acc = 0
        for size in sizes:
            starts.append(start + (end - start) * acc / total)
            acc += size
    starts[0] = start
    for i in range(1, len(starts)):
        starts[i] = min(max(starts[i], starts[i - 1] + 0.01), end - 0.01 * (len(starts) - i))
    syllables = []
    for i, text in enumerate(parts):
        s_end = starts[i + 1] if i + 1 < len(parts) else end
        syllables.append(SyllableTiming(text=text, start_time=starts[i], end_time=s_end))
    return syllables


def _extend_over_sustain(
    end: float, limit: float, intervals: Optional[Sequence[tuple[float, float]]]
) -> float:
    """Extend a line-final word to the end of the vocal activity it sits in."""
    if not intervals:
        return end
    for a, b in intervals:
        if a <= end <= b:
            return max(end, min(b, limit, end + MAX_SUSTAIN_S))
        if a > end:
            break
    return end


def _explicit_anchor_windows(
    blocks: Sequence[LyricBlock], duration: float
) -> tuple[list[dict], list[int]]:
    """Windows between explicit, positioned, monotone user anchors."""
    from src.core.alignment.cuts import resolve_alignment_spans, resolve_anchor_cuts

    cuts, dropped, source = resolve_anchor_cuts(blocks)
    if source != "explicit":
        cuts = []
    try:
        return resolve_alignment_spans(len(blocks), cuts, duration), dropped
    except ValueError as exc:
        logger.warning("Hybrid sync: anchors unusable (%s); aligning whole song", exc)
        return resolve_alignment_spans(len(blocks), [], duration), dropped


def hybrid_sync(
    lyrics_model: LyricsModel,
    mix_path: Optional[str],
    vocals_path: Optional[str] = None,
    *,
    vocals_offset_s: float = 0.0,
    language: str = "ja",
    progress_callback: Optional[Callable[[str], None]] = None,
    aligners: Optional[dict[str, CharCTCAligner]] = None,
    audio_loader: Callable[[str], object] = load_audio_16k,
) -> dict:
    """Align ``lyrics_model`` in place; returns a quality report.

    ``aligners`` / ``audio_loader`` are test seams (keys ``romaji``/``kana``).
    """
    from src.core.auto_sync import build_quality_report

    def progress(code: str) -> None:
        if progress_callback is not None:
            progress_callback(code)

    if not mix_path and not vocals_path:
        raise AutoSyncError(
            QT_TRANSLATE_NOOP("CoreErrors", "There is no audio to sync."),
        )
    blocks = lyrics_model.get_blocks()
    text_blocks = [b for b in blocks if (b.text or "").strip()]
    if not text_blocks:
        raise AutoSyncError(
            QT_TRANSLATE_NOOP("CoreErrors", "There are no lyric blocks to align."),
        )

    progress("loading_model")
    mix = audio_loader(mix_path) if mix_path else None
    vocals = None
    if vocals_path:
        vocals = shift_to_mix_clock(audio_loader(vocals_path), vocals_offset_s)
    reference = mix if mix is not None else vocals
    duration = len(reference) / SAMPLE_RATE

    vocal_intervals = None
    if vocals is not None:
        from src.core.alignment.vocal_activity import detect_vocal_activity

        try:
            vocal_intervals = detect_vocal_activity(vocals, SAMPLE_RATE)
        except Exception as exc:  # noqa: BLE001
            logger.warning("Hybrid sync: vocal activity failed: %s", exc)

    get = (lambda kind: aligners[kind]) if aligners is not None else _aligner
    profile = _profile(language)
    sources = _sources(mix, vocals, profile)

    spans, dropped_anchor_ids = _explicit_anchor_windows(blocks, duration)
    progress("aligning")
    used_opinions: set[str] = set()
    for span in spans:
        if span["kind"] != "align":
            continue
        window_blocks = [
            blocks[i] for i in span["block_indices"] if (blocks[i].text or "").strip()
        ]
        if not window_blocks:
            continue
        words_per_block = [classify_block_words(b.get_words()) for b in window_blocks]
        opinions: list[_Opinion] = []
        for name, audio, kind in sources:
            try:
                aligner = get(kind)
                result = aligner.align_lines(
                    audio,
                    _lines_for(words_per_block, kind),
                    window=(span["start"], span["end"]),
                )
                opinions.append(_Opinion(name, result))
                used_opinions.add(name)
            except Exception as exc:  # noqa: BLE001
                logger.warning("Hybrid sync: opinion %s failed: %s", name, exc)
        if not opinions:
            raise AutoSyncError(
                QT_TRANSLATE_NOOP("CoreErrors", "No alignment model could process the audio."),
            )
        progress("mapping")
        _apply_window(window_blocks, opinions, vocal_intervals, span["end"], profile)

    _finalize_blocks(blocks)
    progress("mapping")
    violations = [*verify_monotonic(blocks), *verify_no_nesting(blocks)]
    report = build_quality_report(
        lyrics_model,
        audio_source="vocals" if vocals is not None else "main",
        invariant_violations=violations,
        align_engine=ENGINE_ID,
        dropped_anchor_ids=dropped_anchor_ids,
        align_language=language,
        align_language_source="user",
    )
    report["align_model_id"] = profile.model_id
    report["opinions_used"] = sorted(used_opinions)
    report["onset_shift_s"] = profile.shift_s
    report["anchor_mode"] = "explicit" if any(s["kind"] == "frozen" for s in spans) else "none"
    report["stem_role_used"] = "mix+vocals" if (mix is not None and vocals is not None) else (
        "mix" if mix is not None else "vocals"
    )
    report["vocals_offset_estimated_s"] = vocals_offset_s
    if report["positioned"] == 0:
        raise AutoSyncError(
            QT_TRANSLATE_NOOP("CoreErrors", "No block could be aligned to the audio."),
        )
    return report


# Audio kept around a re-synced phrase so the models hear it in context.
RESYNC_CONTEXT_S = 2.0


def resync_block(
    block: LyricBlock,
    mix_path: Optional[str],
    vocals_path: Optional[str] = None,
    *,
    vocals_offset_s: float = 0.0,
    language: str = "ja",
    progress_callback: Optional[Callable[[str], None]] = None,
    aligners: Optional[dict[str, CharCTCAligner]] = None,
    audio_loader: Callable[[str], object] = load_audio_16k,
) -> tuple[WordTiming, ...]:
    """Re-align one positioned phrase inside its current edges.

    Same opinions and fusion as :func:`hybrid_sync`, but only the phrase's
    audio (plus context) is processed and the block's start/end stay where
    the user put them: the first word starts at the block start and the last
    one ends at the block end. Returns the new word timings; ``block`` is
    not modified.
    """
    if not block.is_positioned():
        raise AutoSyncError(
            QT_TRANSLATE_NOOP(
                "CoreErrors", "The phrase must have timings before it can be re-synced."
            ),
        )
    return _align_span(
        block.id,
        block.text,
        float(block.start_time),
        float(block.end_time),
        mix_path,
        vocals_path,
        vocals_offset_s=vocals_offset_s,
        language=language,
        progress_callback=progress_callback,
        aligners=aligners,
        audio_loader=audio_loader,
    )


def resync_word_syllables(
    block: LyricBlock,
    word_index: int,
    mix_path: Optional[str],
    vocals_path: Optional[str] = None,
    *,
    vocals_offset_s: float = 0.0,
    language: str = "ja",
    progress_callback: Optional[Callable[[str], None]] = None,
    aligners: Optional[dict[str, CharCTCAligner]] = None,
    audio_loader: Callable[[str], object] = load_audio_16k,
) -> tuple[WordTiming, ...]:
    """Re-align the syllables of one word, keeping the word's start and end.

    Only the word's own span is aligned, so the models cannot drift to
    another part of the song. Returns the block's word timings with that
    word's syllables replaced; every other word is untouched.
    """
    timings = list(block.word_timings)
    if not 0 <= word_index < len(timings) or not (
        0.0 <= timings[word_index].start_time < timings[word_index].end_time
    ):
        raise AutoSyncError(
            QT_TRANSLATE_NOOP(
                "CoreErrors", "The word must have timings before it can be re-synced."
            ),
        )
    word = timings[word_index]
    if len(mora_display_syllables(word.word)) <= 1:
        raise AutoSyncError(
            QT_TRANSLATE_NOOP("CoreErrors", "This word has a single syllable."),
        )
    (aligned,) = _align_span(
        block.id,
        word.word,
        float(word.start_time),
        float(word.end_time),
        mix_path,
        vocals_path,
        vocals_offset_s=vocals_offset_s,
        language=language,
        progress_callback=progress_callback,
        aligners=aligners,
        audio_loader=audio_loader,
    )
    timings[word_index] = WordTiming(
        word=word.word,
        start_time=word.start_time,
        end_time=word.end_time,
        score=word.score,
        syllables=aligned.syllables,
    )
    return tuple(timings)


def _align_span(
    block_id: int,
    text: str,
    start: float,
    end: float,
    mix_path: Optional[str],
    vocals_path: Optional[str],
    *,
    vocals_offset_s: float,
    language: str,
    progress_callback: Optional[Callable[[str], None]],
    aligners: Optional[dict[str, CharCTCAligner]],
    audio_loader: Callable[[str], object],
) -> tuple[WordTiming, ...]:
    """Align ``text`` inside ``[start, end]`` (song clock), pinned to those edges."""

    def progress(code: str) -> None:
        if progress_callback is not None:
            progress_callback(code)

    if not mix_path and not vocals_path:
        raise AutoSyncError(
            QT_TRANSLATE_NOOP("CoreErrors", "There is no audio to sync."),
        )
    scratch = LyricBlock(id=block_id, text=text)
    words = scratch.get_words()
    if not words or end <= start:
        raise AutoSyncError(
            QT_TRANSLATE_NOOP("CoreErrors", "There are no lyric blocks to align."),
        )

    progress("loading_model")
    mix = audio_loader(mix_path) if mix_path else None
    vocals = None
    if vocals_path:
        vocals = shift_to_mix_clock(audio_loader(vocals_path), vocals_offset_s)
    reference = mix if mix is not None else vocals
    duration = len(reference) / SAMPLE_RATE
    clip_start = max(0.0, start - RESYNC_CONTEXT_S)
    clip_end = min(duration, end + RESYNC_CONTEXT_S)
    if clip_end <= start:
        raise AutoSyncError(
            QT_TRANSLATE_NOOP("CoreErrors", "No block could be aligned to the audio."),
        )

    def clip(audio):
        return audio[int(clip_start * SAMPLE_RATE) : int(clip_end * SAMPLE_RATE)]

    mix = clip(mix) if mix is not None else None
    vocals = clip(vocals) if vocals is not None else None

    vocal_intervals = None
    if vocals is not None and len(vocals):
        from src.core.alignment.vocal_activity import detect_vocal_activity

        try:
            vocal_intervals = detect_vocal_activity(vocals, SAMPLE_RATE)
        except Exception as exc:  # noqa: BLE001
            logger.warning("Re-sync: vocal activity failed: %s", exc)

    get = (lambda kind: aligners[kind]) if aligners is not None else _aligner
    profile = _profile(language)
    sources = _sources(mix, vocals, profile)

    # Times inside the clip are relative to clip_start.
    window = (start - clip_start, end - clip_start)
    words_per_block = [classify_block_words(words)]
    progress("aligning")
    opinions: list[_Opinion] = []
    for name, audio, kind in sources:
        try:
            result = get(kind).align_lines(
                audio, _lines_for(words_per_block, kind), window=window
            )
            opinions.append(_Opinion(name, result))
        except Exception as exc:  # noqa: BLE001
            logger.warning("Re-sync: opinion %s failed: %s", name, exc)
    if not opinions:
        raise AutoSyncError(
            QT_TRANSLATE_NOOP("CoreErrors", "No alignment model could process the audio."),
        )

    progress("mapping")
    scratch.start_time, scratch.end_time = window
    _apply_window([scratch], opinions, vocal_intervals, window[1], profile)
    if not scratch.word_timings:
        raise AutoSyncError(
            QT_TRANSLATE_NOOP("CoreErrors", "No block could be aligned to the audio."),
        )
    shifted = list(
        move_block(
            BlockTiming(scratch.start_time, scratch.end_time, tuple(scratch.word_timings)),
            delta=clip_start,
            media_duration=0.0,
        ).word_timings
    )
    return _pin_to_edges(shifted, start, end)


def _pin_to_edges(
    timings: list[WordTiming], start: float, end: float
) -> tuple[WordTiming, ...]:
    """First word starts at ``start``, last ends at ``end``; the rest fit inside."""
    first, last = timings[0], timings[-1]
    first_end = first.end_time if len(timings) > 1 else end
    timings[0] = WordTiming(
        word=first.word,
        start_time=start,
        end_time=max(first_end, start + MIN_WORD_S),
        score=first.score,
        syllables=rescale_syllables(first.syllables, start, max(first_end, start + MIN_WORD_S)),
    )
    if len(timings) > 1:
        last_start = min(last.start_time, end - MIN_WORD_S)
        timings[-1] = WordTiming(
            word=last.word,
            start_time=last_start,
            end_time=end,
            score=last.score,
            syllables=rescale_syllables(last.syllables, last_start, end),
        )
    return tuple(fit_word_timings(timings, start=start, end=end))


def _apply_window(
    window_blocks: Sequence[LyricBlock],
    opinions: Sequence[_Opinion],
    vocal_intervals: Optional[Sequence[tuple[float, float]]],
    window_end: float,
    profile: Optional[_Profile] = None,
) -> None:
    profile = profile or _profile("ja")
    shift = profile.shift_s
    fused: list[list[_WordResult]] = []
    for line_index, block in enumerate(window_blocks):
        words = block.get_words()
        fused.append(
            [
                fuse_word(
                    [op.spans[line_index][w] for op in opinions],
                    profile.agree_s,
                    flag_low_scores=not profile.japanese,
                )
                for w in range(len(words))
            ]
        )

    # Line start times, for limiting sustain extensions.
    line_starts = []
    for line in fused:
        starts = [w.start for w in line if w.start is not None]
        line_starts.append(min(starts) + shift if starts else None)

    previous_end = None
    for line_index, (block, line) in enumerate(zip(window_blocks, fused)):
        words = block.get_words()
        if not any(w.start is not None for w in line):
            continue
        _fill_missing(line)
        starts = [w.start + shift for w in line]
        for i in range(1, len(starts)):
            if starts[i] < starts[i - 1] + 0.02:
                starts[i] = starts[i - 1] + 0.02
                line[i].confidence = min(line[i].confidence, CONFIDENCE_SINGLE)
        if previous_end is not None and starts[0] < previous_end:
            starts[0] = previous_end
            for i in range(1, len(starts)):
                starts[i] = max(starts[i], starts[i - 1] + 0.02)
        next_line_start = next(
            (s for s in line_starts[line_index + 1 :] if s is not None), window_end
        )
        timings = []
        for i, (display, result) in enumerate(zip(words, line)):
            start = starts[i]
            raw_end = max(result.end + shift, start + MIN_WORD_S)
            if i + 1 < len(words):
                nxt = starts[i + 1]
                end = nxt if nxt - raw_end < PAUSE_GAP_S else raw_end
                end = min(end, nxt)
            else:
                end = _extend_over_sustain(raw_end, next_line_start - 0.05, vocal_intervals)
                end = min(end, max(next_line_start - 0.02, start + MIN_WORD_S))
            end = max(end, start + MIN_WORD_S)
            timings.append(
                WordTiming(
                    word=display,
                    start_time=start,
                    end_time=end,
                    score=result.confidence,
                    syllables=_syllables_for(display, result, start, end),
                )
            )
        block.start_time = timings[0].start_time
        block.end_time = timings[-1].end_time
        block.word_timings = list(fit_word_timings(timings, start=block.start_time, end=block.end_time))
        block.mark_timing_source("auto")
        previous_end = block.end_time


def _fill_missing(line: list[_WordResult]) -> None:
    """Words no opinion could place (punctuation-only, unknown chars): interpolate."""
    known = [i for i, w in enumerate(line) if w.start is not None]
    for i, word in enumerate(line):
        if word.start is not None:
            continue
        before = max((k for k in known if k < i), default=None)
        after = min((k for k in known if k > i), default=None)
        if before is not None:
            t = line[before].end if after is None else (line[before].end + line[after].start) / 2
        else:
            t = line[after].start - 0.1
        word.start, word.end, word.confidence = t, t + MIN_WORD_S, 0.0


def _finalize_blocks(blocks: Sequence[LyricBlock]) -> None:
    """Defensive pass: no block overlaps the next one."""
    positioned = [b for b in blocks if b.is_positioned()]
    for current, following in zip(positioned, positioned[1:]):
        if current.end_time > following.start_time:
            current.end_time = max(current.start_time + MIN_WORD_S, following.start_time)
            current.word_timings = list(
                fit_word_timings(current.word_timings, start=current.start_time, end=current.end_time)
            )
