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
