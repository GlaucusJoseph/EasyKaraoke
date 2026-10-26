"""Hybrid karaoke engine with fake aligners (Ring B: no models, no audio files)."""

import numpy as np
import pytest

from src.core.alignment.char_ctc import STAR, WordSpan
from src.core.hybrid_sync import (
    AGREE_S,
    CONFIDENCE_ALL_AGREE,
    CONFIDENCE_SINGLE,
    ONSET_SHIFT_S,
    fuse_word,
    hybrid_sync,
)
from src.core.stems import AutoSyncError
from src.core.sync_invariants import verify_monotonic, verify_no_nesting
from src.models import LyricBlock, LyricsModel

DURATION_S = 20.0


def _span(start, text="ka", length=0.3):
    step = length / max(1, len(text))
    chars = [(c, start + i * step, start + (i + 1) * step, 0.9) for i, c in enumerate(text)]
    return WordSpan(start, start + length, 0.9, chars)


class FakeAligner:
    """Places word ``j`` of line ``i`` at ``base + i*4 + j*0.5 + offset``."""

    def __init__(self, offset=0.0, overrides=None, fail=False):
        self.offset = offset
        self.overrides = overrides or {}
        self.fail = fail
        self.calls = []

    def align_lines(self, audio, lines, *, window=None, speed=1.0, line_stars=True):
        if self.fail:
            raise RuntimeError("boom")
        self.calls.append((lines, window))
        base = window[0] if window else 0.0
        out = []
        for i, words in enumerate(lines):
            row = []
            for j, text in enumerate(words):
                start = self.overrides.get((i, j), base + 1.0 + i * 4 + j * 0.5 + self.offset)
                row.append(_span(start, "" if text == STAR else text))
            out.append(row)
        return out


def _model(*texts):
    return LyricsModel([LyricBlock(id=i + 1, text=t) for i, t in enumerate(texts)])


def _loader(_path):
    return np.zeros(int(DURATION_S * 16000), dtype=np.float32)


def test_three_agreeing_opinions_place_every_word_without_anchors():
    model = _model("Ake no myōjō", "Sugu utsu No way!")
    romaji, kana = FakeAligner(), FakeAligner(offset=0.03)
    report = hybrid_sync(
        model, "mix.wav", "vocals.wav",
        aligners={"romaji": romaji, "kana": kana}, audio_loader=_loader,
    )
    blocks = model.get_blocks()
    assert all(b.is_positioned() for b in blocks)
    assert not verify_monotonic(blocks) and not verify_no_nesting(blocks)
    first = blocks[0].word_timings[0]
    assert first.start_time == pytest.approx(1.0 + 0.01 + ONSET_SHIFT_S, abs=1e-6)
    assert first.score == CONFIDENCE_ALL_AGREE
    assert report["align_engine"] == "karaoke"
    assert report["opinions_used"] == ["kana_vocals", "karaoke_mix", "karaoke_vocals"]
    assert report["dubious_word_targets"] == []
    # English words reach the kana model as wildcards, Japanese as kana.
    kana_lines = kana.calls[0][0]
    assert kana_lines[0] == ["あけ", "の", "みょうじょう"]
    assert kana_lines[1][-2:] == [STAR, STAR]


def test_disagreement_is_flagged_and_keeps_first_opinion():
    spans = [_span(5.0), _span(6.0), _span(7.0)]
    fused = fuse_word(spans)
    assert fused.start == 5.0
    assert fused.confidence == CONFIDENCE_SINGLE
    majority = fuse_word([_span(5.0), _span(9.0), _span(5.0 + AGREE_S / 2)])
    assert majority.start == pytest.approx(5.0 + AGREE_S / 4)


def test_dubious_words_reach_report_targets():
    model = _model("Ake no myōjō")
    romaji = FakeAligner()
    kana = FakeAligner(overrides={(0, 1): 9.0})
    # Make the vocals romaji opinion disagree on the same word too.
    calls = {"n": 0}
    original = romaji.align_lines

    def romaji_lines(audio, lines, **kw):
        calls["n"] += 1
        out = original(audio, lines, **kw)
        if calls["n"] == 2:
            out[0][1] = _span(12.0)
        return out

    romaji.align_lines = romaji_lines
    report = hybrid_sync(
        model, "mix.wav", "vocals.wav",
        aligners={"romaji": romaji, "kana": kana}, audio_loader=_loader,
    )
    assert {"block_id": 1, "word_index": 1} in report["dubious_word_targets"]


def test_explicit_anchor_is_frozen_and_splits_windows():
    model = _model("uno dos", "tres cuatro", "cinco seis")
    anchor = model.get_blocks()[1]
    anchor.start_time, anchor.end_time, anchor.anchor = 8.0, 9.0, True
    romaji = FakeAligner()
    hybrid_sync(
        model, "mix.wav", None, language="es",
        aligners={"romaji": romaji}, audio_loader=_loader,
    )
    blocks = model.get_blocks()
    assert (blocks[1].start_time, blocks[1].end_time) == (8.0, 9.0)
    windows = [window for _, window in romaji.calls]
    assert windows == [(0.0, 8.0), (9.0, DURATION_S)]
    assert blocks[0].end_time <= 8.0 <= blocks[2].start_time


def test_failed_opinion_is_skipped_but_all_failing_raises():
    model = _model("Ake no")
    report = hybrid_sync(
        model, "mix.wav", "vocals.wav",
        aligners={"romaji": FakeAligner(), "kana": FakeAligner(fail=True)},
        audio_loader=_loader,
    )
    assert "kana_vocals" not in report["opinions_used"]
    with pytest.raises(AutoSyncError):
        hybrid_sync(
            _model("Ake no"), "mix.wav", None,
            aligners={"romaji": FakeAligner(fail=True)}, audio_loader=_loader,
        )


def test_syllables_follow_morae_and_cover_the_word():
    model = _model("Kamitsuita mirai")
    hybrid_sync(
        model, "mix.wav", None,
        aligners={"romaji": FakeAligner()}, audio_loader=_loader,
    )
    word = model.get_blocks()[0].word_timings[0]
    assert [s.text for s in word.syllables] == ["Ka", "mi", "tsu", "i", "ta"]
    assert word.syllables[0].start_time == pytest.approx(word.start_time)
    assert word.syllables[-1].end_time == pytest.approx(word.end_time)
    assert all(a.end_time == pytest.approx(b.start_time) for a, b in zip(word.syllables, word.syllables[1:]))


def test_legato_words_touch_and_line_end_extends_over_vocal_activity(monkeypatch):
    import src.core.alignment.vocal_activity as va

    monkeypatch.setattr(va, "detect_vocal_activity", lambda *a, **k: [(0.5, 3.4)])
    model = _model("Ake no")
    hybrid_sync(
        model, "mix.wav", "vocals.wav",
        aligners={"romaji": FakeAligner(), "kana": FakeAligner()}, audio_loader=_loader,
    )
    first, last = model.get_blocks()[0].word_timings
    assert first.end_time == pytest.approx(last.start_time)
    assert last.end_time == pytest.approx(3.4)
