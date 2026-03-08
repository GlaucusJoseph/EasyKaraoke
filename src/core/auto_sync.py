"""Auto-sync lyrics to audio using Whisper transcription.

Transcribes audio with word-level timestamps and (in later steps) assigns
them to LyricsModel blocks.
"""

from difflib import SequenceMatcher
from typing import List, Optional

from src.models import LyricBlock, LyricsModel, WordTiming

# Max Whisper words to skip when looking for a match for the current block word.
_MAX_SKIP_WHISPER_WORDS = 3
# Min similarity (0–1) to accept a Whisper word for a block word.
_MIN_WORD_SIMILARITY = 0.5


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
    """Normalize word for similarity comparison (lowercase, strip)."""
    return (word or "").strip().lower()


def _assign_blocks_phase1(
    blocks: List[LyricBlock],
    word_timestamps: List[dict],
) -> List[List[dict]]:
    """Match Whisper words to blocks by order; set block start_time/end_time.

    Returns, per block, the list of assigned word dicts (for Paso 4 word_timings).
    """
    result: List[List[dict]] = []
    wi = 0  # index into word_timestamps

    for block in blocks:
        block_words = block.get_words()
        assigned: List[dict] = []

        for expected in block_words:
            matched: Optional[dict] = None
            # Consume up to _MAX_SKIP_WHISPER_WORDS + 1 Whisper words; take first
            # that meets similarity, or skip.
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
                wi += 1  # skip this Whisper word, try next
            if matched is not None:
                assigned.append(matched)

        if assigned:
            block.start_time = assigned[0]["start"]
            block.end_time = assigned[-1]["end"]
        # If no words assigned, leave block times unchanged (unpositioned).
        result.append(assigned)

    return result


def _apply_word_timings_phase2(
    blocks: List[LyricBlock],
    assigned_per_block: List[List[dict]],
) -> None:
    """Set block.word_timings from assigned words; validate.

    If the number of assigned words matches block.get_words(), build
    WordTiming list. Otherwise leave word_timings empty for manual sync.
    After setting, runs block.validate_word_timings(); if invalid, clears
    word_timings for that block.
    """
    for block, assigned in zip(blocks, assigned_per_block):
        block_words = block.get_words()
        if len(assigned) != len(block_words):
            block.word_timings = []
            continue
        block.word_timings = [
            WordTiming(word=w["word"], start_time=w["start"], end_time=w["end"])
            for w in assigned
        ]
        valid, _ = block.validate_word_timings()
        if not valid:
            block.word_timings = []


def sync_lyrics_to_audio(
    lyrics_model: LyricsModel,
    audio_path: str,
    language: Optional[str] = None,
    model_name: str = "base",
) -> None:
    """Transcribe audio with Whisper and assign timings to lyrics blocks.

    Loads the model, transcribes with word_timestamps, extracts word list,
    assigns words to blocks (Paso 3: block start/end) and sets word_timings
    per block (Paso 4). Validates with block.validate_word_timings().
    """
    import whisper

    model = whisper.load_model(model_name)
    transcribe_kwargs: dict = {"word_timestamps": True}
    if language is not None:
        transcribe_kwargs["language"] = language

    result = model.transcribe(audio_path, **transcribe_kwargs)
    word_timestamps = _extract_word_timestamps(result)
    blocks = lyrics_model.get_blocks()
    # Paso 3: assign Whisper words to blocks; set block start_time / end_time.
    assigned_per_block = _assign_blocks_phase1(blocks, word_timestamps)
    # Paso 4: set block.word_timings from assigned words; validate.
    _apply_word_timings_phase2(blocks, assigned_per_block)
