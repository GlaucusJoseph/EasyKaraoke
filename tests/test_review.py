"""Dubious-word review navigation and acceptance (Ring A)."""

from src.core.review import accept_word, dubious_targets, next_dubious_target
from src.models import LyricBlock, WordTiming


def _block(block_id, start, scores):
    words = [
        WordTiming(word=f"w{i}", start_time=start + i, end_time=start + i + 0.5, score=s)
        for i, s in enumerate(scores)
    ]
    return LyricBlock(
        id=block_id,
        text=" ".join(w.word for w in words),
        start_time=start,
        end_time=start + len(scores),
        word_timings=words,
    )


def test_targets_are_time_ordered_and_skip_confident_or_manual_words():
    blocks = [_block(2, 10.0, [0.3, None]), _block(1, 0.0, [1.0, 0.3, 0.8])]
    targets = dubious_targets(blocks)
    assert [(t.block_id, t.word_index) for t in targets] == [(1, 1), (2, 0)]


def test_next_target_after_playhead_wraps_around():
    blocks = [_block(1, 0.0, [0.3, 1.0]), _block(2, 10.0, [0.3])]
    assert next_dubious_target(blocks, 0.0).block_id == 2
    assert next_dubious_target(blocks, 10.0).block_id == 1  # wrap
    assert next_dubious_target([_block(3, 0.0, [1.0])], 0.0) is None


def test_accept_word_keeps_timing_and_clears_dubious():
    block = _block(1, 0.0, [0.3, 0.3])
    accepted = accept_word(block.word_timings, 1)
    assert accepted[1].score == 1.0
    assert accepted[1].start_time == block.word_timings[1].start_time
    assert accepted[0].score == 0.3
