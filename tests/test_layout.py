"""Slot layout helpers and overlap-based slot assignment."""

import unittest

from src.core.layout import assign_slots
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

    def test_unpositioned_and_document_order(self):
        blocks = [_block(2, 3, 7), _block(1, 0, 4), _block(3, 0, 0)]
        slots = assign_slots(blocks).slots
        self.assertEqual(slots, {1: SLOT_UPPER, 2: SLOT_LOWER})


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
