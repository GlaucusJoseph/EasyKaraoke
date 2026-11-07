"""Pure timing arithmetic for manual sync, without Qt or UI imports."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Sequence

from src.models import LyricBlock, LyricsModel, SyllableTiming, WordTiming

MIN_BLOCK_DURATION = 0.1
MIN_WORD_DURATION = 0.02
DEFAULT_PLACE_DURATION = 2.0


@dataclass(frozen=True)
class BlockTiming:
    """Immutable value object for a block's timing state."""

    start_time: float
    end_time: float
    word_timings: tuple[WordTiming, ...] = ()

    def __post_init__(self) -> None:
        object.__setattr__(self, "start_time", float(self.start_time))
        object.__setattr__(self, "end_time", float(self.end_time))
        object.__setattr__(
            self,
            "word_timings",
            tuple(_copy_word_timing(wt) for wt in self.word_timings),
        )

    def is_positioned(self) -> bool:
        """Return whether this value has a non-degenerate valid span."""
        return self.start_time >= 0.0 and self.end_time > self.start_time

    def duration(self) -> float:
        """Return the non-negative span duration."""
        return max(0.0, self.end_time - self.start_time)

def _copy_word_timing(word_timing: WordTiming) -> WordTiming:
    return WordTiming(
        word=word_timing.word,
        start_time=float(word_timing.start_time),
        end_time=float(word_timing.end_time),
        score=word_timing.score,
        syllables=(
            [
                SyllableTiming(
                    text=s.text,
                    start_time=float(s.start_time),
                    end_time=float(s.end_time),
                    score=s.score,
                )
                for s in word_timing.syllables
            ]
            if word_timing.syllables
            else None
        ),
    )


def _rescale_syllables(
    syllables: list[SyllableTiming] | None,
    new_start: float,
    new_end: float,
) -> list[SyllableTiming] | None:
    """Fit syllables into [new_start, new_end].

    A held syllable (a sustained vowel, ``kowasasena-i~~~``) absorbs the change
    in length first, so the sung syllables keep their pace when a word is
    trimmed or extended; whatever it cannot absorb is shared proportionally.
    """
    if not syllables:
        return None
    old_start = syllables[0].start_time
    old_end = syllables[-1].end_time
    old_dur = max(0.0001, old_end - old_start)
    new_dur = max(0.0, new_end - new_start)
    durations = _spread_compressed_syllables(
        _fitted_syllable_durations(
            [max(0.0, s.end_time - s.start_time) for s in syllables], old_dur, new_dur
        )
    )
    rescaled: list[SyllableTiming] = []
    prev = new_start
    for i, s in enumerate(syllables):
        if i == len(syllables) - 1:
            curr_end = new_end
        else:
            curr_end = max(prev, min(new_end, prev + durations[i]))
        rescaled.append(
            SyllableTiming(
                text=s.text,
                start_time=prev,
                end_time=curr_end,
                score=s.score,
            )
        )
        prev = curr_end
    return rescaled


def rescale_syllables(
    syllables: list[SyllableTiming] | None, new_start: float, new_end: float
) -> list[SyllableTiming] | None:
    """Public form of the syllable fit used when a word is resized."""
    return _rescale_syllables(syllables, new_start, new_end)


# A syllable at least this many times longer than the word's other syllables
# (their median) is a held note.
HELD_SYLLABLE_RATIO = 2.0


def _fitted_syllable_durations(
    durations: list[float], old_dur: float, new_dur: float
) -> list[float]:
    """Syllable durations for a word going from ``old_dur`` to ``new_dur``."""
    total = sum(durations)
    if total <= 0.0:
        return [new_dur / len(durations)] * len(durations)
    # Scale to the old span first (syllables may not cover the word exactly).
    durations = [d * old_dur / total for d in durations]
    if len(durations) > 1:
        held = max(range(len(durations)), key=durations.__getitem__)
        others = sorted(d for i, d in enumerate(durations) if i != held)
        typical = others[len(others) // 2]
        if durations[held] >= HELD_SYLLABLE_RATIO * max(typical, 1e-6):
            delta = new_dur - old_dur
            # Shrinking stops once the held note is as short as a sung syllable.
            absorbed = max(delta, typical - durations[held])
            durations[held] += absorbed
            old_dur += absorbed
    scale = new_dur / old_dur if old_dur > 0 else 0.0
    return [d * scale for d in durations]


# Nobody sings a syllable in under ~0.1 s: shorter ones are alignment artefacts
# (the CTC model squeezes "u-ta" into 1-2 frames before a held "e~~~").
COMPRESSED_SYLLABLE_S = 0.06
# Duration such a syllable is given back, taken from the word's longest ones.
SPREAD_SYLLABLE_S = 0.15


def _spread_compressed_syllables(durations: list[float]) -> list[float]:
    """Give squeezed syllables a singable length, taken from the longest ones."""
    count = len(durations)
    total = sum(durations)
    if count < 2 or total <= 0.0:
        return durations
    short = [i for i, d in enumerate(durations) if d < COMPRESSED_SYLLABLE_S]
    if not short:
        return durations
    target = min(SPREAD_SYLLABLE_S, total / count)
    need = sum(max(0.0, target - durations[i]) for i in short)
    excess = {
        i: d - target
        for i, d in enumerate(durations)
        if i not in short and d > target
    }
    available = sum(excess.values())
    if need <= 0.0 or available <= 0.0:
        return durations
    taken = min(need, available)
    out = list(durations)
    for i in short:
        out[i] += max(0.0, target - out[i]) * taken / need
    for i, e in excess.items():
        out[i] -= taken * e / available
    return out


def _clamp(value: float, lower: float, upper: float | None = None) -> float:
    result = max(lower, float(value))
    if upper is not None:
        result = min(result, upper)
    return result


def _media_upper_bound(media_duration: float) -> float | None:
    duration = float(media_duration)
    return duration if duration > 0.0 else None


def timing_from_block(block: LyricBlock) -> BlockTiming:
    """Copy a model block's timing into an immutable value object."""
    return BlockTiming(
        start_time=block.start_time,
        end_time=block.end_time,
        word_timings=block.word_timings,
    )


def apply_timing(model: LyricsModel, block_id: int, timing: BlockTiming) -> bool:
    """Write a timing value onto a model block without changing its text."""
    block = model.get_block(block_id)
    if block is None:
        return False

    block.start_time = timing.start_time
    block.end_time = timing.end_time
    block.word_timings = [
        _copy_word_timing(word_timing) for word_timing in timing.word_timings
    ]
    if not timing.is_positioned():
        block.word_timings = []
        if hasattr(block, "timing_source"):
            block.timing_source = "none"
    return True


def move_block(
    timing: BlockTiming, *, delta: float, media_duration: float
) -> BlockTiming:
    """Shift a block and every word by one clamped delta (I8)."""
    effective_delta = float(delta)
    upper = _media_upper_bound(media_duration)

    if timing.start_time + effective_delta < 0.0:
        effective_delta = -timing.start_time
    if upper is not None and timing.end_time + effective_delta > upper:
        effective_delta = upper - timing.end_time

    return BlockTiming(
        timing.start_time + effective_delta,
        timing.end_time + effective_delta,
        (
            WordTiming(
                word=word_timing.word,
                start_time=word_timing.start_time + effective_delta,
                end_time=word_timing.end_time + effective_delta,
                score=word_timing.score,
                syllables=(
                    [
                        SyllableTiming(
                            text=s.text,
                            start_time=s.start_time + effective_delta,
                            end_time=s.end_time + effective_delta,
                            score=s.score,
                        )
                        for s in word_timing.syllables
                    ]
                    if word_timing.syllables
                    else None
                ),
            )
            for word_timing in timing.word_timings
        ),
    )


def resize_block_start(
    timing: BlockTiming, *, new_start: float, media_duration: float
) -> BlockTiming:
    """Resize the left edge and re-fit words without proportional scaling."""
    upper = _media_upper_bound(media_duration)
    end = _clamp(timing.end_time, 0.0, upper)
    start = _clamp(new_start, 0.0, end - MIN_BLOCK_DURATION)
    if end - start < MIN_BLOCK_DURATION:
        start = max(0.0, end - MIN_BLOCK_DURATION)
    if end <= start:
        start = max(0.0, min(float(new_start), end))

    return BlockTiming(
        start,
        end,
        fit_word_timings(timing.word_timings, start=start, end=end),
    )


def resize_block_end(
    timing: BlockTiming, *, new_end: float, media_duration: float
) -> BlockTiming:
    """Resize the right edge and re-fit words without proportional scaling."""
    upper = _media_upper_bound(media_duration)
    start = _clamp(timing.start_time, 0.0, upper)
    end = _clamp(new_end, start + MIN_BLOCK_DURATION, upper)
    if end - start < MIN_BLOCK_DURATION:
        end = min(
            upper if upper is not None else start + MIN_BLOCK_DURATION,
            start + MIN_BLOCK_DURATION,
        )
    if end <= start:
        end = max(start, float(new_end))

    return BlockTiming(
        start,
        end,
        fit_word_timings(timing.word_timings, start=start, end=end),
    )


def place_block(
    *,
    at: float,
    media_duration: float,
    words: Sequence[str] = (),
    default_duration: float = DEFAULT_PLACE_DURATION,
    max_end: float | None = None,
) -> BlockTiming:
    """Create a non-degenerate span; word distribution is a separate operation."""
    upper = _media_upper_bound(media_duration)
    if max_end is not None:
        max_end_value = float(max_end)
        upper = max_end_value if upper is None else min(upper, max_end_value)

    requested_duration = max(MIN_BLOCK_DURATION, float(default_duration))
    start = max(0.0, float(at))
    end = start + requested_duration
    if upper is not None:
        end = min(end, upper)

    if end - start < MIN_BLOCK_DURATION:
        if upper is not None:
            end = upper
            start = max(0.0, end - MIN_BLOCK_DURATION)
        else:
            end = start + MIN_BLOCK_DURATION

    return BlockTiming(start, end)


def clear_timing() -> BlockTiming:
    """Return the canonical unpositioned timing with no word timings (I12)."""
    return BlockTiming(0.0, 0.0)


def fit_word_timings(
    word_timings: Sequence[WordTiming], *, start: float, end: float
) -> tuple[WordTiming, ...]:
    """Clamp words into a span, split overlaps, and enforce 20 ms minimums.

    Resizing intentionally re-fits rather than proportionally scaling words:
    repeated resizes then avoid accumulating rounding or scaling drift.
    """
    span_start = float(start)
    span_end = float(end)
    if span_end <= span_start:
        return tuple(
            WordTiming(
                word=word_timing.word,
                start_time=span_start,
                end_time=span_start,
                score=word_timing.score,
            )
            for word_timing in word_timings
        )

    repaired: list[WordTiming] = []
    for word_timing in word_timings:
        word_start = _clamp(word_timing.start_time, span_start, span_end)
        word_end = _clamp(word_timing.end_time, span_start, span_end)
        if word_end < word_start:
            word_end = word_start

        if word_end - word_start < MIN_WORD_DURATION:
            if word_start + MIN_WORD_DURATION <= span_end:
                word_end = word_start + MIN_WORD_DURATION
            else:
                word_start = max(span_start, span_end - MIN_WORD_DURATION)
                word_end = span_end
        repaired.append(
            WordTiming(
                word=word_timing.word,
                start_time=word_start,
                end_time=word_end,
                score=word_timing.score,
                syllables=_rescale_syllables(
                    word_timing.syllables, word_start, word_end
                ),
            )
        )

    for index in range(len(repaired) - 1):
        current = repaired[index]
        following = repaired[index + 1]
        if following.start_time < current.end_time:
            midpoint = (current.start_time + following.end_time) / 2.0
            repaired[index] = WordTiming(
                word=current.word,
                start_time=current.start_time,
                end_time=midpoint,
                score=current.score,
                syllables=_rescale_syllables(
                    current.syllables, current.start_time, midpoint
                ),
            )
            repaired[index + 1] = WordTiming(
                word=following.word,
                start_time=midpoint,
                end_time=following.end_time,
                score=following.score,
                syllables=_rescale_syllables(
                    following.syllables, midpoint, following.end_time
                ),
            )

    return tuple(repaired)


def distribute_syllables_evenly(word_timing: WordTiming) -> WordTiming:
    """The same word with its syllables (or its morae) given equal lengths."""
    if word_timing.syllables:
        texts = [s.text for s in word_timing.syllables]
    else:
        from src.core.alignment.align_text import mora_display_syllables

        texts = mora_display_syllables(word_timing.word)
    start, end = float(word_timing.start_time), float(word_timing.end_time)
    if len(texts) <= 1 or end <= start:
        return word_timing
    step = (end - start) / len(texts)
    syllables = [
        SyllableTiming(
            text=text,
            start_time=start + i * step,
            end_time=end if i == len(texts) - 1 else start + (i + 1) * step,
        )
        for i, text in enumerate(texts)
    ]
    return WordTiming(
        word=word_timing.word,
        start_time=start,
        end_time=end,
        score=word_timing.score,
        syllables=syllables,
    )


def distribute_words_evenly(
    words: Sequence[str], *, start: float, end: float
) -> tuple[WordTiming, ...]:
    """Split a span into equal, contiguous word timings."""
    if not words or end <= start:
        return ()
    duration = (float(end) - float(start)) / len(words)
    return tuple(
        WordTiming(
            word=word,
            start_time=float(start) + index * duration,
            end_time=float(start) + (index + 1) * duration,
        )
        for index, word in enumerate(words)
    )


def validate_block_timing(
    timing: BlockTiming,
    *,
    words: Sequence[str],
    media_duration: float | None = None,
) -> tuple[bool, str | None]:
    """Validate invariants I1-I11 and return the first violation."""
    if timing.start_time < 0.0:
        return False, "Block start is before zero"
    if timing.end_time < timing.start_time:
        return False, "Block end is before block start"
    if media_duration is not None and timing.end_time > float(media_duration):
        return False, "Block end is after media duration"

    if timing.is_positioned() and timing.duration() < MIN_BLOCK_DURATION:
        return False, "Block duration is below the minimum"
    if not timing.word_timings:
        return True, None
    if len(timing.word_timings) != len(words):
        return False, "Word timing count does not match block words"

    previous_start = -float("inf")
    for index, word_timing in enumerate(timing.word_timings):
        if word_timing.word != words[index]:
            return False, "Word timing token does not match block word"
        if not (
            timing.start_time
            <= word_timing.start_time
            < word_timing.end_time
            <= timing.end_time
        ):
            return False, "Word timing is outside block span"
        if word_timing.end_time - word_timing.start_time < MIN_WORD_DURATION:
            return False, "Word duration is below the minimum"
        if word_timing.start_time < previous_start:
            return False, "Word timings are not ordered"
        previous_start = word_timing.start_time

    return True, None
