"""Slot layout helpers and overlap-based slot assignment."""

import unittest

from src.core.layout import assign_slots, compute_display_windows, fill_missing_slots
from src.core.lyrics_hydrate import lyrics_model_from_project_data
from src.models import LyricsModel
from src.models.lyrics import LyricBlock
from src.utils.layout import (
    DEFAULT_LAYOUT,
    SLOT_LOWER,
    SLOT_UPPER,
    normalize_layout,
    normalize_slot,
    slot_y_percent,
)


def _block(block_id: int, start: float, end: float) -> LyricBlock:
    return LyricBlock(id=block_id, text=f"b{block_id}", start_time=start, end_time=end)


class TestLayoutHelpers(unittest.TestCase):
    def test_normalize_layout_fills_and_clamps(self):
        self.assertEqual(normalize_layout(None), DEFAULT_LAYOUT)
        self.assertEqual(
            normalize_layout({"upper_y": 150, "lower_y": "x"}),
            {"upper_y": 100, "lower_y": DEFAULT_LAYOUT["lower_y"]},
        )

    def test_unassigned_slot_uses_lower(self):
        self.assertEqual(slot_y_percent(None, None), DEFAULT_LAYOUT["lower_y"])
        self.assertEqual(slot_y_percent(None, SLOT_UPPER), DEFAULT_LAYOUT["upper_y"])

    def test_normalize_slot(self):
        self.assertEqual(normalize_slot("upper"), SLOT_UPPER)
        self.assertIsNone(normalize_slot("center"))
        self.assertIsNone(normalize_slot(None))


class TestAssignSlots(unittest.TestCase):
    def test_non_overlapping_blocks_all_go_upper(self):
        blocks = [_block(1, 0, 2), _block(2, 3, 5), _block(3, 6, 8)]
        result = assign_slots(blocks)
        self.assertEqual(set(result.slots.values()), {SLOT_UPPER})
        self.assertEqual(result.conflicts, 0)

    def test_overlapping_chain_alternates(self):
        blocks = [_block(1, 0, 4), _block(2, 3, 7), _block(3, 6, 10), _block(4, 20, 22)]
        slots = assign_slots(blocks).slots
        self.assertEqual(
            [slots[i] for i in (1, 2, 3, 4)],
            [SLOT_UPPER, SLOT_LOWER, SLOT_UPPER, SLOT_UPPER],
        )

    def test_preroll_creates_overlap(self):
        blocks = [_block(1, 0, 4), _block(2, 5, 9)]
        self.assertEqual(assign_slots(blocks).slots[2], SLOT_UPPER)
        with_preroll = assign_slots(blocks, timing_offset_seconds=-1.5)
        self.assertEqual(with_preroll.slots[2], SLOT_LOWER)

    def test_three_blocks_at_once_counts_conflict(self):
        blocks = [_block(1, 0, 10), _block(2, 1, 10), _block(3, 2, 10)]
        result = assign_slots(blocks)
        self.assertEqual(result.conflicts, 1)
        self.assertEqual(result.count(SLOT_UPPER), 2)

    def test_long_phrase_spanning_two_keeps_its_line(self):
        # A spans B and C; C must not take A's line and cut it
        blocks = [_block(1, 0, 10), _block(2, 1, 4), _block(3, 5, 8)]
        result = assign_slots(blocks)
        self.assertEqual(
            [result.slots[i] for i in (1, 2, 3)],
            [SLOT_UPPER, SLOT_LOWER, SLOT_LOWER],
        )
        self.assertEqual(result.conflicts, 0)

    def test_long_phrase_with_preroll_shares_lower_line(self):
        # With pre-roll C overlaps B on screen, but B is done before C is sung
        blocks = [_block(1, 0, 10), _block(2, 1, 4), _block(3, 4.5, 8)]
        result = assign_slots(blocks, timing_offset_seconds=-1.5)
        self.assertEqual(result.slots[3], SLOT_LOWER)
        self.assertEqual(result.conflicts, 1)  # appears with less anticipation

    def test_fixed_slots_are_kept(self):
        blocks = [_block(1, 0, 4), _block(2, 3, 7), _block(3, 6, 10)]
        slots = assign_slots(blocks, fixed={1: SLOT_LOWER}).slots
        self.assertEqual([slots[i] for i in (1, 2, 3)], [SLOT_LOWER, SLOT_UPPER, SLOT_LOWER])

    def test_fill_missing_slots_only_touches_unassigned(self):
        blocks = [_block(1, 0, 4), _block(2, 3, 7), _block(3, 6, 10), _block(4, 0, 0)]
        blocks[0].slot = SLOT_LOWER
        self.assertEqual(fill_missing_slots(blocks), 2)
        self.assertEqual([b.slot for b in blocks], [SLOT_LOWER, SLOT_UPPER, SLOT_LOWER, None])
        self.assertEqual(fill_missing_slots(blocks), 0)

    def test_unpositioned_and_document_order(self):
        blocks = [_block(2, 3, 7), _block(1, 0, 4), _block(3, 0, 0)]
        slots = assign_slots(blocks).slots
        self.assertEqual(slots, {1: SLOT_UPPER, 2: SLOT_LOWER})


class TestDisplayWindows(unittest.TestCase):
    """A phrase waits for its line to be free instead of overlapping it."""

    def _model(self, *specs):
        model = LyricsModel()
        for text, start, end, slot in specs:
            model.add_block(text, start, end, slot=slot)
        return model

    def test_full_preroll_when_line_is_free(self):
        model = self._model(("a", 0.5, 3.0, "upper"), ("b", 5.0, 8.0, "upper"))
        windows = compute_display_windows(model, -1.5)
        self.assertEqual(windows[1], (0.0, 3.0))  # clamped at 0
        self.assertEqual(windows[2], (3.5, 8.0))

    def test_waits_for_previous_phrase_in_same_line(self):
        # The case from the screenshot: BAN (upper), ZUN (lower), NUN (upper)
        model = self._model(
            ("BAN", 10.0, 12.0, "upper"),
            ("ZUN", 11.0, 12.5, "lower"),
            ("NUN", 12.6, 13.5, "upper"),
        )
        windows = compute_display_windows(model, -1.5)
        self.assertEqual(windows[1], (8.5, 12.0))
        self.assertEqual(windows[2], (9.5, 12.5))
        # NUN wanted 11.1 but BAN is on screen until 12.0
        self.assertEqual(windows[3], (12.0, 13.5))

    def test_previous_phrase_is_cut_when_next_must_be_sung(self):
        model = self._model(("a", 10.0, 14.0, "upper"), ("b", 12.0, 15.0, "upper"))
        windows = compute_display_windows(model, -1.5)
        self.assertEqual(windows[1], (8.5, 12.0))
        self.assertEqual(windows[2], (12.0, 15.0))

    def test_other_line_does_not_delay(self):
        model = self._model(("a", 10.0, 14.0, "upper"), ("b", 12.0, 15.0, "lower"))
        self.assertEqual(compute_display_windows(model, -1.5)[2], (10.5, 15.0))

    def test_legacy_shift_is_unchanged(self):
        model = self._model(("a", 1.0, 2.0, "upper"), ("b", 1.5, 3.0, "upper"))
        self.assertEqual(compute_display_windows(model, 0.5), {1: (1.5, 2.5), 2: (2.0, 3.5)})

    def test_ass_karaoke_lead_matches_shortened_window(self):
        import tempfile
        from pathlib import Path

        from src.core.subtitle_generator import SubtitleGenerator
        from src.models import WordTiming

        model = self._model(("BAN", 10.0, 12.0, "upper"), ("NUN", 12.6, 13.5, "upper"))
        model.get_block(2).word_timings = [WordTiming("NUN", 12.6, 13.5)]
        with tempfile.TemporaryDirectory() as tmp:
            gen = SubtitleGenerator(model, Path(tmp), timing_offset_seconds=-1.5)
            gen.generate_ass_file(force=True)
            ass = gen.get_ass_file_path().read_text(encoding="utf-8")
        nun = [line for line in ass.splitlines() if line.endswith("NUN")][0]
        self.assertTrue(nun.startswith("Dialogue: 0,0:00:12.00,0:00:13.50,"))
        # ~0.6 s lead instead of 1.5 s (centiseconds are truncated)
        self.assertRegex(nun, r"\{\\k(59|60)\} \{\\kf90\}NUN")


class TestModelLayout(unittest.TestCase):
    def test_resolve_ignores_style_mode(self):
        model = LyricsModel()
        model.set_group_styles("Coro", {"text_color": "#111111"})
        block = model.add_block("x", group="Coro", style_mode="global")
        block.styles = {"font_size": 99}
        resolved = model.resolve_block_styles(block)
        self.assertEqual(resolved["text_color"], "#111111")
        self.assertEqual(resolved["font_size"], 99)

    def test_block_position_from_slot_or_legacy(self):
        model = LyricsModel()
        block = model.add_block("x", slot="upper")
        self.assertEqual(model.resolve_block_position(block), {"x": 50, "y": 45})
        legacy = model.add_block("y", styles={"position": {"x": 30, "y": 20}})
        self.assertEqual(model.resolve_block_position(legacy), {"x": 30, "y": 20})

    def test_slot_and_layout_round_trip(self):
        model = lyrics_model_from_project_data(
            {
                "blocks": [{"id": 1, "text": "a", "slot": "upper"}],
                "layout": {"upper_y": 30},
            }
        )
        self.assertEqual(model.get_block(1).slot, SLOT_UPPER)
        self.assertEqual(model.layout, {"upper_y": 30, "lower_y": 75})
        self.assertEqual(model.to_dict_list()[0]["slot"], SLOT_UPPER)
        self.assertEqual(model.clone().layout, model.layout)


if __name__ == "__main__":
    unittest.main()
