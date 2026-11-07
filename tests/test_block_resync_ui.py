"""Undo command and worker for single-phrase re-sync."""

from src.core.timing_ops import BlockTiming, timing_from_block
from src.models import LyricBlock, LyricsModel, SyllableTiming, WordTiming
from src.ui.undo_commands import ResyncBlockCommand
from src.workers.auto_sync_status import AutoSyncStatus
from src.workers.block_resync_worker import BlockResyncWorker


def _model():
    block = LyricBlock(id=3, text="kono keshiki", start_time=1.0, end_time=2.0)
    block.word_timings = [WordTiming("kono", 1.0, 1.5), WordTiming("keshiki", 1.5, 2.0)]
    block.timing_source = "manual"
    return LyricsModel([block]), block


def _new_timings():
    return (
        WordTiming("kono", 1.0, 1.3, score=1.0,
                   syllables=[SyllableTiming("ko", 1.0, 1.15), SyllableTiming("no", 1.15, 1.3)]),
        WordTiming("keshiki", 1.3, 2.0, score=0.8),
    )


def test_resync_command_applies_auto_timings_and_undo_restores_manual():
    model, block = _model()
    applied = []
    command = ResyncBlockCommand(
        model=model,
        block_id=3,
        before=timing_from_block(block),
        after=BlockTiming(1.0, 2.0, _new_timings()),
        source_before=block.timing_source,
        on_applied=lambda: applied.append(block.timing_source),
        text="Re-sync phrase",
    )
    command.redo()
    assert block.timing_source == "auto"
    assert [w.end_time for w in block.word_timings] == [1.3, 2.0]
    assert [s.text for s in block.word_timings[0].syllables] == ["ko", "no"]
    assert (block.start_time, block.end_time) == (1.0, 2.0)

    command.undo()
    assert block.timing_source == "manual"
    assert [w.end_time for w in block.word_timings] == [1.5, 2.0]
    assert applied == ["auto", "manual"]


def test_worker_returns_the_core_result(monkeypatch):
    from src.core import auto_sync

    _model_, block = _model()
    monkeypatch.setattr(auto_sync, "resync_block_to_audio", lambda *a, **k: _new_timings())
    worker = BlockResyncWorker(block, "song.mp4", audio_meta={})
    results = []
    worker.resync_finished.connect(lambda *args: results.append(args))
    worker.run()  # synchronous: same code the thread runs
    ok, code, block_id, timings = results[-1]
    assert ok and code == AutoSyncStatus.OK and block_id == 3
    assert [w.word for w in timings] == ["kono", "keshiki"]


def test_worker_reports_core_errors(monkeypatch):
    from src.core import auto_sync

    def boom(*_a, **_k):
        raise RuntimeError("no audio")

    _model_, block = _model()
    monkeypatch.setattr(auto_sync, "resync_block_to_audio", boom)
    worker = BlockResyncWorker(block, "song.mp4")
    results = []
    worker.resync_finished.connect(lambda *args: results.append(args))
    worker.run()
    ok, code, block_id, timings = results[-1]
    assert not ok and timings is None and AutoSyncStatus.parse_failed(code) is not None


def test_worker_works_on_a_copy_of_the_block():
    _model_, block = _model()
    worker = BlockResyncWorker(block, "song.mp4")
    block.text = "changed"
    assert worker._block.text == "kono keshiki"


def test_word_panel_even_syllables_emits_the_new_timings():
    from unittest.mock import MagicMock

    from tests.test_word_timings_panel import _panel

    block = LyricBlock(id=7, text="utae kokoro", start_time=0.0, end_time=2.0)
    block.word_timings = [
        WordTiming("utae", 0.0, 1.5, syllables=[SyllableTiming("u", 0.0, 0.02),
                                                SyllableTiming("ta", 0.02, 0.04),
                                                SyllableTiming("e", 0.04, 1.5)]),
        WordTiming("kokoro", 1.5, 2.0),
    ]
    panel = _panel(block)
    word_model = MagicMock()
    word_model.get_blocks.return_value = [MagicMock(id=101), MagicMock(id=102)]
    panel.timeline_widget.get_blocks_model.return_value = word_model
    emitted = []
    panel.word_timings_committed = MagicMock()
    panel.word_timings_committed.emit.side_effect = lambda bid, t: emitted.append((bid, t))
    panel.word_syllables_resync_requested = MagicMock()

    panel._on_word_syllables_even_requested(101)
    bid, timings = emitted[-1]
    assert bid == 7
    assert [round(s.end_time - s.start_time, 3) for s in timings[0].syllables] == [0.5, 0.5, 0.5]
    assert timings[1] == block.word_timings[1]

    panel._on_word_syllables_resync_requested(102)
    panel.word_syllables_resync_requested.emit.assert_called_once_with(7, 1)


def test_worker_passes_the_word_index(monkeypatch):
    from src.core import auto_sync

    seen = {}

    def fake(*_a, **k):
        seen.update(k)
        return _new_timings()

    _model_, block = _model()
    monkeypatch.setattr(auto_sync, "resync_block_to_audio", fake)
    worker = BlockResyncWorker(block, "song.mp4", word_index=1)
    worker.run()
    assert seen["word_index"] == 1
