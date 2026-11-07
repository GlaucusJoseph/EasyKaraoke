"""Undo commands for reversible timing edits (plan 5.1)."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import replace

from PyQt6.QtGui import QUndoCommand

from src.core.timing_ops import BlockTiming, apply_timing
from src.models import LyricsModel, WordTiming


def _copy_word_timings(
    word_timings: tuple[WordTiming, ...],
) -> tuple[WordTiming, ...]:
    """Copy word timings so a command keeps an immutable snapshot.

    Score (Auto-Sync confidence / review state) and syllables travel with
    the word: dropping them would erase karaoke syllables on undo/redo.
    """
    return tuple(
        WordTiming(
            word=word_timing.word,
            start_time=word_timing.start_time,
            end_time=word_timing.end_time,
            score=word_timing.score,
            syllables=(
                [replace(s) for s in word_timing.syllables]
                if word_timing.syllables
                else None
            ),
        )
        for word_timing in word_timings
    )


class SetBlockTimingCommand(QUndoCommand):
    """Apply one block timing snapshot in either undo or redo direction."""

    def __init__(
        self,
        *,
        model: LyricsModel,
        block_id: int,
        before: BlockTiming,
        after: BlockTiming,
        on_applied: Callable[[], None],
        text: str,
    ) -> None:
        super().__init__(text)
        self._model = model
        self._block_id = block_id
        self._before = before
        self._after = after
        self._on_applied = on_applied

    def undo(self) -> None:
        """Restore the timing captured before the gesture."""
        if apply_timing(self._model, self._block_id, self._before):
            self._on_applied()

    def redo(self) -> None:
        """Reapply the timing produced by the gesture."""
        if apply_timing(self._model, self._block_id, self._after):
            self._on_applied()


class ResyncBlockCommand(SetBlockTimingCommand):
    """Apply a single-phrase Auto-Sync result; undo restores its provenance too."""

    def __init__(self, *, source_before: str, **kwargs) -> None:
        super().__init__(**kwargs)
        self._source_before = source_before

    def _set_source(self, source: str) -> None:
        block = self._model.get_block(self._block_id)
        if block is not None:
            block.timing_source = source

    def undo(self) -> None:
        """Restore the timing and provenance the phrase had before."""
        self._set_source(self._source_before)
        super().undo()

    def redo(self) -> None:
        """Apply the re-synced timing, marked as Auto-Sync."""
        self._set_source("auto")
        super().redo()


class SetWordTimingsCommand(QUndoCommand):
    """Apply a reversible word-level timing edit for one lyric block."""

    def __init__(
        self,
        *,
        model: LyricsModel,
        block_id: int,
        before: tuple[WordTiming, ...],
        after: tuple[WordTiming, ...],
        on_applied: Callable[[], None],
        text: str,
    ) -> None:
        super().__init__(text)
        self._model = model
        self._block_id = block_id
        self._before = _copy_word_timings(before)
        self._after = _copy_word_timings(after)
        self._on_applied = on_applied

    def _apply(self, word_timings: tuple[WordTiming, ...]) -> None:
        block = self._model.get_block(self._block_id)
        if block is None:
            return
        block.word_timings = list(_copy_word_timings(word_timings))
        self._on_applied()

    def undo(self) -> None:
        """Restore the word timings captured before the edit."""
        self._apply(self._before)

    def redo(self) -> None:
        """Reapply the word timings produced by the edit."""
        self._apply(self._after)
