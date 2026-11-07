"""Single-phrase re-sync with fake aligners (no models, no audio files)."""

import numpy as np
import pytest

from src.core.hybrid_sync import ONSET_SHIFT_S, RESYNC_CONTEXT_S, SAMPLE_RATE, resync_block
from src.core.stems import AutoSyncError
from src.models import LyricBlock, WordTiming
from tests.test_hybrid_sync import DURATION_S, FakeAligner, _loader


def _block(start=10.0, end=13.0, text="kono keshiki wo kowasasenai"):
    block = LyricBlock(id=24, text=text, start_time=start, end_time=end)
    block.word_timings = [WordTiming("kono", start, end)]
    block.timing_source = "manual"
    return block


def _aligners():
    return {"romaji": FakeAligner(), "kana": FakeAligner(offset=0.03)}


def test_only_the_phrase_audio_plus_context_is_aligned():
    aligners = _aligners()
    seen = []
    original = aligners["romaji"].align_lines

    def spy(audio, lines, **kw):
        seen.append(len(audio))
        return original(audio, lines, **kw)

    aligners["romaji"].align_lines = spy
    resync_block(_block(), "mix.wav", "vocals.wav", aligners=aligners, audio_loader=_loader)
    clip_s = (13.0 + RESYNC_CONTEXT_S) - (10.0 - RESYNC_CONTEXT_S)
    assert seen and all(n == int(clip_s * SAMPLE_RATE) for n in seen)
    lines, window = aligners["kana"].calls[0]
    assert window == pytest.approx((RESYNC_CONTEXT_S, RESYNC_CONTEXT_S + 3.0))


def test_block_edges_are_kept_and_words_land_on_the_song_clock():
    block = _block()
    timings = resync_block(block, "mix.wav", "vocals.wav", aligners=_aligners(), audio_loader=_loader)
    assert [t.word for t in timings] == block.get_words()
    assert timings[0].start_time == pytest.approx(10.0)
    assert timings[-1].end_time == pytest.approx(13.0)
    # FakeAligner: word j at window start + 1 + j*0.5; three opinions (+0, +0, +0.03 kana) average +0.01.
    expected_second = 10.0 + 1.0 + 0.5 + 0.01 + ONSET_SHIFT_S
    assert timings[1].start_time == pytest.approx(expected_second, abs=1e-6)
    for a, b in zip(timings, timings[1:]):
        assert a.end_time <= b.start_time + 1e-9
    for t in timings:
        if t.syllables:
            assert t.syllables[0].start_time == pytest.approx(t.start_time)
            assert t.syllables[-1].end_time == pytest.approx(t.end_time)


def test_the_block_itself_is_not_modified():
    block = _block()
    resync_block(block, "mix.wav", None, aligners=_aligners(), audio_loader=_loader)
    assert block.start_time == 10.0 and block.end_time == 13.0
    assert [w.word for w in block.word_timings] == ["kono"]
    assert block.timing_source == "manual"


def test_context_is_clipped_at_the_song_edges():
    aligners = _aligners()
    timings = resync_block(
        _block(start=0.5, end=3.0), "mix.wav", None, aligners=aligners, audio_loader=_loader
    )
    _lines, window = aligners["romaji"].calls[0]
    assert window == pytest.approx((0.5, 3.0))
    assert timings[0].start_time == pytest.approx(0.5)
    assert timings[-1].end_time == pytest.approx(3.0)


def test_unpositioned_phrase_is_refused():
    block = LyricBlock(id=1, text="kono keshiki")
    with pytest.raises(AutoSyncError):
        resync_block(block, "mix.wav", None, aligners=_aligners(), audio_loader=_loader)


def test_every_opinion_failing_is_an_error():
    with pytest.raises(AutoSyncError):
        resync_block(
            _block(), "mix.wav", None,
            aligners={"romaji": FakeAligner(fail=True)}, audio_loader=_loader,
        )


def test_resync_block_to_audio_uses_the_hybrid_audio_inputs(monkeypatch, tmp_path):
    from src.core import auto_sync, hybrid_sync

    captured = {}

    def fake_resync(block, mix, vocals, **kw):
        captured.update(mix=mix, vocals=vocals, **kw)
        return ()

    monkeypatch.setattr(hybrid_sync, "resync_block", fake_resync)
    auto_sync.resync_block_to_audio(
        _block(),
        "song.mp4",
        audio_source="main",
        audio_meta={"mix_path": "song.mp4", "vocals_path": "v.wav",
                    "vocals_offset_applied": True, "vocals_offset_estimated_s": 0.2},
    )
    assert captured["mix"] == "song.mp4" and captured["vocals"] == "v.wav"
    assert captured["vocals_offset_s"] == 0.2 and captured["language"] == "ja"


def _block_with_words():
    from src.models import SyllableTiming

    block = LyricBlock(id=55, text="naguri utae", start_time=10.0, end_time=13.0)
    block.word_timings = [
        WordTiming("naguri", 10.0, 11.0, score=None,
                   syllables=[SyllableTiming("na", 10.0, 10.3), SyllableTiming("gu", 10.3, 10.6),
                              SyllableTiming("ri", 10.6, 11.0)]),
        WordTiming("utae", 11.0, 13.0, score=None,
                   syllables=[SyllableTiming("u", 11.0, 11.02), SyllableTiming("ta", 11.02, 11.06),
                              SyllableTiming("e", 11.06, 13.0)]),
    ]
    return block


def test_word_resync_only_aligns_that_word_and_keeps_its_edges():
    from src.core.hybrid_sync import resync_word_syllables

    block = _block_with_words()
    aligners = _aligners()
    timings = resync_word_syllables(
        block, 1, "mix.wav", "vocals.wav", aligners=aligners, audio_loader=_loader
    )
    lines, window = aligners["romaji"].calls[0]
    assert lines == [["utae"]]
    assert window == pytest.approx((RESYNC_CONTEXT_S, RESYNC_CONTEXT_S + 2.0))
    utae = timings[1]
    assert (utae.start_time, utae.end_time) == (11.0, 13.0)
    assert [s.text for s in utae.syllables] == ["u", "ta", "e"]
    assert utae.syllables[0].start_time == pytest.approx(11.0)
    assert utae.syllables[-1].end_time == pytest.approx(13.0)
    assert utae.syllables != block.word_timings[1].syllables
    # The other word is untouched.
    assert timings[0] == block.word_timings[0]


def test_word_resync_refuses_single_syllable_words():
    from src.core.hybrid_sync import resync_word_syllables

    block = LyricBlock(id=1, text="no", start_time=1.0, end_time=2.0)
    block.word_timings = [WordTiming("no", 1.0, 2.0)]
    with pytest.raises(AutoSyncError):
        resync_word_syllables(block, 0, "mix.wav", None, aligners=_aligners(), audio_loader=_loader)


def test_word_resync_refuses_a_bad_index():
    from src.core.hybrid_sync import resync_word_syllables

    with pytest.raises(AutoSyncError):
        resync_word_syllables(
            _block_with_words(), 5, "mix.wav", None, aligners=_aligners(), audio_loader=_loader
        )


def test_distribute_syllables_evenly():
    from src.core.timing_ops import distribute_syllables_evenly

    utae = _block_with_words().word_timings[1]
    even = distribute_syllables_evenly(utae)
    assert [s.text for s in even.syllables] == ["u", "ta", "e"]
    for s in even.syllables:
        assert s.end_time - s.start_time == pytest.approx(2.0 / 3)
    assert (even.start_time, even.end_time) == (11.0, 13.0)


def test_distribute_syllables_evenly_without_syllables_uses_the_morae():
    from src.core.timing_ops import distribute_syllables_evenly

    even = distribute_syllables_evenly(WordTiming("kokoro", 0.0, 0.9))
    assert [s.text for s in even.syllables] == ["ko", "ko", "ro"]
    assert even.syllables[1].start_time == pytest.approx(0.3)
