"""Auto-sync lyrics to audio using Whisper transcription.

Transcribes audio with word-level timestamps guided by the provided lyrics,
then assigns word timings to LyricsModel blocks. The lyrics are always the
source of truth for word text and count; Whisper provides the timestamps.
"""

import re
from difflib import SequenceMatcher
from typing import List, Optional

from src.models import LyricBlock, LyricsModel, WordTiming

# Max Whisper words to skip when looking for a match for the current block word.
_MAX_SKIP_WHISPER_WORDS = 6
# Min similarity (0–1) to accept a Whisper word for a block word.
_MIN_WORD_SIMILARITY = 0.4


def _extract_word_timestamps(whisper_result: dict) -> List[dict]:
    """Build a flat list of words with start/end from Whisper result.

    Each item is {"word": str, "start": float, "end": float}.
    """
    words: List[dict] = []
    segments = whisper_result.get("segments") or []
    for segment in segments:
        segment_words = segment.get("words")
        if not segment_words:
            continue
        for w in segment_words:
            word = (w.get("word") or "").strip()
            words.append(
                {
                    "word": word,
                    "start": float(w.get("start", 0.0)),
                    "end": float(w.get("end", 0.0)),
                }
            )
    return words


def _normalize_for_match(word: str) -> str:
    """Normalize word for similarity comparison: lowercase, strip punctuation."""
    return re.sub(r"[^\w]", "", (word or "").lower())


def _interpolate_word_timings(
    lyrics_words: List[str],
    block_start: float,
    block_end: float,
) -> List[WordTiming]:
    """Distribute word timings proportionally across block duration.

    Used as fallback when Whisper's word count doesn't match the lyrics.
    The block start/end times come from the Whisper matching, so the overall
    block position is correct; only the per-word split is estimated.
    """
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
    """Fix common timing issues from Whisper output.

    1. Clamp each word's start/end to the block range.
    2. Resolve overlaps between consecutive words by splitting at midpoint.
    3. Ensure every word has at least 20ms duration.
    """
    if not word_timings:
        return word_timings

    MIN_DURATION = 0.02  # 20ms minimum per word

    repaired = []
    for wt in word_timings:
        start = max(wt.start_time, block_start)
        end = min(wt.end_time, block_end)
        if end - start < MIN_DURATION:
            end = min(start + MIN_DURATION, block_end)
        repaired.append(WordTiming(word=wt.word, start_time=start, end_time=end))

    # Fix overlaps between consecutive words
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


def _assign_blocks_phase1(
    blocks: List[LyricBlock],
    word_timestamps: List[dict],
) -> List[List[dict]]:
    """Match Whisper words to lyric blocks by sequential order.

    Sets block.start_time / block.end_time from the matched Whisper words.
    Returns, per block, the list of matched Whisper word dicts so phase 2
    can build word-level timings.
    """
    result: List[List[dict]] = []
    wi = 0  # current position in the Whisper word list

    for block in blocks:
        block_words = block.get_words()
        assigned: List[dict] = []

        for expected in block_words:
            matched: Optional[dict] = None
            for _ in range(_MAX_SKIP_WHISPER_WORDS + 1):
                if wi >= len(word_timestamps):
                    break
                candidate = word_timestamps[wi]
                cand_word = (candidate.get("word") or "").strip()
                ratio = SequenceMatcher(
                    None,
                    _normalize_for_match(expected),
                    _normalize_for_match(cand_word),
                ).ratio()
                if ratio >= _MIN_WORD_SIMILARITY:
                    matched = candidate
                    wi += 1
                    break
                wi += 1
            if matched is not None:
                assigned.append(matched)

        if assigned:
            block.start_time = assigned[0]["start"]
            block.end_time = assigned[-1]["end"]

        result.append(assigned)

    return result


def _resolve_block_overlaps(blocks: List[LyricBlock]) -> None:
    """Trim blocks so no two consecutive positioned blocks overlap in time.

    Processes blocks in lyric order (which is the intended playback order).
    When block[i] ends after block[i+1] starts, block[i].end_time is clamped
    to block[i+1].start_time.  If that makes block[i] degenerate (end <= start)
    it is marked as unpositioned so phase 2 skips it.
    """
    positioned_indices = [i for i, b in enumerate(blocks) if b.is_positioned()]

    for j in range(len(positioned_indices) - 1):
        idx_cur = positioned_indices[j]
        idx_nxt = positioned_indices[j + 1]
        cur = blocks[idx_cur]
        nxt = blocks[idx_nxt]

        if cur.end_time > nxt.start_time:
            cur.end_time = nxt.start_time
            # Mark degenerate block as unpositioned so it gets no word timings
            if cur.end_time <= cur.start_time:
                cur.start_time = 0.0
                cur.end_time = 0.0


def _apply_word_timings_phase2(
    blocks: List[LyricBlock],
    assigned_per_block: List[List[dict]],
) -> None:
    """Set block.word_timings for every positioned block.

    Strategy (lyrics are always the source of truth for word text):
    - Perfect Whisper match (count matches): use Whisper timestamps directly,
      repair overlaps/clamping issues.
    - Partial Whisper match (some words matched, block is positioned): distribute
      the lyrics words proportionally across the block's start/end time.
    - Block not positioned (no Whisper words at all): leave word_timings empty.
    """
    for block, assigned in zip(blocks, assigned_per_block):
        lyrics_words = block.get_words()

        if not lyrics_words or not block.is_positioned():
            block.word_timings = []
            continue

        if len(assigned) == len(lyrics_words):
            # Perfect match: use Whisper timestamps, keyed to lyrics words
            raw_timings = [
                WordTiming(
                    word=lyrics_words[i],
                    start_time=assigned[i]["start"],
                    end_time=assigned[i]["end"],
                )
                for i in range(len(lyrics_words))
            ]
            block.word_timings = _repair_word_timings(
                raw_timings, block.start_time, block.end_time
            )
        else:
            # Partial or zero match — block timing is set, distribute proportionally
            block.word_timings = _interpolate_word_timings(
                lyrics_words, block.start_time, block.end_time
            )


def sync_lyrics_to_audio(
    lyrics_model: LyricsModel,
    audio_path: str,
    language: Optional[str] = None,
    model_name: str = "base",
) -> None:
    """Transcribe audio with Whisper guided by the provided lyrics.

    Passes the full lyrics text as ``initial_prompt`` to Whisper so it biases
    its transcription towards the exact words the user supplied.  Word-level
    timestamps are then aligned to the lyric blocks:

    * Phase 1 – assign Whisper words to blocks, set block start/end times.
    * Phase 3 – resolve overlapping block time ranges so no two consecutive
      blocks share the same time window.
    * Phase 2 – build per-word ``WordTiming`` entries for every positioned block,
      using proportional interpolation as a fallback when Whisper's word count
      doesn't match the lyrics.
    """
    import whisper

    blocks = lyrics_model.get_blocks()

    # Build initial_prompt from all lyrics so Whisper biases towards the
    # exact words the user provided.  Whisper silently truncates if too long.
    initial_prompt = " ".join(
        word for block in blocks for word in block.get_words()
    )

    model = whisper.load_model(model_name)
    transcribe_kwargs: dict = {"word_timestamps": True}
    if language is not None:
        transcribe_kwargs["language"] = language
    if initial_prompt:
        transcribe_kwargs["initial_prompt"] = initial_prompt

    result = model.transcribe(audio_path, **transcribe_kwargs)
    word_timestamps = _extract_word_timestamps(result)

    # Phase 1: match Whisper words → blocks, set block start/end times.
    assigned_per_block = _assign_blocks_phase1(blocks, word_timestamps)
    # Phase 3: ensure no two consecutive blocks overlap in time.
    _resolve_block_overlaps(blocks)
    # Phase 2: build word_timings for every positioned block.
    _apply_word_timings_phase2(blocks, assigned_per_block)
