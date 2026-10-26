"""Tests for timing undo commands (plan 5.1)."""

from __future__ import annotations

import unittest

from src.core.timing_ops import BlockTiming, timing_from_block
from src.models import LyricsModel, WordTiming
from src.ui.undo_commands import SetBlockTimingCommand, SetWordTimingsCommand


class TestUndoCommands(unittest.TestCase):
    def test_undo_restores_before_timing(self) -> None:
        model = LyricsModel()
        block = model.add_block("one two")
        before = BlockTiming(
            1.0,
            2.0,
            (WordTiming("one", 1.0, 1.5), WordTiming("two", 1.5, 2.0)),
        )
        after = BlockTiming(
            3.0,
            5.0,
            (WordTiming("one", 3.0, 4.0), WordTiming("two", 4.0, 5.0)),
        )
        command = SetBlockTimingCommand(
            model=model,
            block_id=block.id,
            before=before,
            after=after,
            on_applied=lambda: None,
            text="Mover frase",
        )
        command.redo()
        command.undo()

        self.assertEqual(timing_from_block(block), before)

    def test_redo_reapplies_after_timing(self) -> None:
        model = LyricsModel()
        block = model.add_block("one")
        before = BlockTiming(0.0, 1.0)
        after = BlockTiming(2.0, 3.0)
        command = SetBlockTimingCommand(
            model=model,
            block_id=block.id,
            before=before,
            after=after,
            on_applied=lambda: None,
            text="Mover frase",
        )
        command.redo()

        self.assertEqual(timing_from_block(block), after)

    def test_on_applied_called_on_undo_and_redo(self) -> None:
        model = LyricsModel()
        block = model.add_block("one")
        calls: list[str] = []
        command = SetBlockTimingCommand(
            model=model,
            block_id=block.id,
            before=BlockTiming(0.0, 1.0),
            after=BlockTiming(1.0, 2.0),
            on_applied=lambda: calls.append("applied"),
            text="Mover frase",
        )
        command.redo()
        command.undo()

        self.assertEqual(calls, ["applied", "applied"])

    def test_word_command_roundtrip(self) -> None:
        model = LyricsModel()
        block = model.add_block("one two")
        before = (
            WordTiming("one", 0.0, 0.5),
            WordTiming("two", 0.5, 1.0),
        )
        after = (
            WordTiming("one", 1.0, 1.25),
            WordTiming("two", 1.25, 2.0),
        )
        command = SetWordTimingsCommand(
            model=model,
            block_id=block.id,
            before=before,
            after=after,
            on_applied=lambda: None,
            text="Ajustar palabras",
        )
        command.redo()
        self.assertEqual(tuple(block.word_timings), after)

        command.undo()

        self.assertEqual(tuple(block.word_timings), before)


if __name__ == "__main__":
    unittest.main()


class TestWordTimingSnapshotsKeepSyllables(unittest.TestCase):
    def test_undo_redo_keep_score_and_syllables(self) -> None:
        from src.models import SyllableTiming

        model = LyricsModel()
        block = model.add_block("kami")
        syllables = [SyllableTiming("ka", 1.0, 1.2), SyllableTiming("mi", 1.2, 1.5)]
        before = (WordTiming("kami", 1.0, 1.5, score=0.3, syllables=syllables),)
        after = (WordTiming("kami", 1.0, 1.5, score=1.0, syllables=syllables),)
        command = SetWordTimingsCommand(
            model=model, block_id=block.id, before=before, after=after,
            on_applied=lambda: None, text="accept",
        )
        command.redo()
        self.assertEqual(block.word_timings[0].score, 1.0)
        command.undo()
        restored = block.word_timings[0]
        self.assertEqual(restored.score, 0.3)
        self.assertEqual([s.text for s in restored.syllables], ["ka", "mi"])
        self.assertIsNot(restored.syllables[0], syllables[0])
