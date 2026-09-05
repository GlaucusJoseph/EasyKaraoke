"""TextUnitizer contract: grapheme path must match legacy tokenisation exactly."""

from __future__ import annotations

import json
import unittest
from pathlib import Path
from types import SimpleNamespace

from src.core.alignment.base import AlignToken
from src.core.alignment.tokens import build_align_tokens
from src.core.alignment.units import GraphemeUnitizer
from src.core.alignment.wav2vec2 import _tokens_to_labels, lyric_dictionary_coverage
from src.models import LyricsModel

GOLDEN_PATH = Path(__file__).resolve().parent / "fixtures" / "grapheme_unitizer_golden.json"


def _serialize(tokens) -> list[dict]:
    return [
        {
            "kind": token.kind,
            "char": token.char,
            "unit": token.unit,
            "block_id": token.block_id,
            "word_index": token.word_index,
        }
        for token in tokens
    ]


def _corpus_model(corpus: list[str]) -> LyricsModel:
    model = LyricsModel()
    for text in corpus:
        model.add_block(text)
    return model


class TestTextUnitizer(unittest.TestCase):
    def test_grapheme_unitizer_matches_legacy_tokens_exactly(self):
        golden = json.loads(GOLDEN_PATH.read_text(encoding="utf-8"))
        model = _corpus_model(golden["corpus"])
        blocks = model.get_blocks()
        self.assertEqual([block.id for block in blocks], golden["block_ids"])

        unitizer = GraphemeUnitizer()
        for stars_between, key in ((1, "stars_between_1"), (2, "stars_between_2")):
            expected = golden[key]
            unitized = unitizer.unitize(blocks, stars_between=stars_between)
            wrapped = build_align_tokens(blocks, stars_between=stars_between)
            serialized = _serialize(unitized)
            self.assertEqual(len(serialized), len(expected))
            for got, want in zip(serialized, expected):
                self.assertEqual(got["kind"], want["kind"])
                self.assertEqual(got["block_id"], want["block_id"])
                self.assertEqual(got["word_index"], want["word_index"])
                self.assertEqual(got["char"], want["char"])
                self.assertEqual(got["unit"], want["char"])
            self.assertEqual(_serialize(wrapped), serialized)

    def test_align_token_char_alias_still_works(self):
        from_char = AlignToken(kind="lyric", char="H", block_id=1, word_index=0)
        self.assertEqual(from_char.char, "H")
        self.assertEqual(from_char.unit, "H")

        from_unit = AlignToken(kind="lyric", unit="ó", block_id=1, word_index=0)
        self.assertEqual(from_unit.unit, "ó")
        self.assertEqual(from_unit.char, "ó")

        star = AlignToken(kind="star")
        self.assertIsNone(star.char)
        self.assertIsNone(star.unit)

    def test_star_placement_unchanged(self):
        golden = json.loads(GOLDEN_PATH.read_text(encoding="utf-8"))
        model = _corpus_model(golden["corpus"])
        blocks = model.get_blocks()
        for stars_between, key in ((1, "stars_between_1"), (2, "stars_between_2")):
            tokens = GraphemeUnitizer().unitize(blocks, stars_between=stars_between)
            expected_stars = [
                index
                for index, token in enumerate(golden[key])
                if token["kind"] == "star"
            ]
            got_stars = [
                index for index, token in enumerate(tokens) if token.kind == "star"
            ]
            self.assertEqual(got_stars, expected_stars)
            self.assertEqual(len(got_stars), sum(1 for token in golden[key] if token["kind"] == "star"))

    def test_word_index_survives_sanitization_gaps(self):
        model = LyricsModel()
        model.add_block("Hola 123 mundo")
        tokens = GraphemeUnitizer().unitize(model.get_blocks())
        lyric = [token for token in tokens if token.kind == "lyric" and token.unit != " "]
        self.assertEqual(lyric[0].unit.lower(), "h")
        self.assertEqual(lyric[0].word_index, 0)
        mundo = [token for token in lyric if token.unit and token.unit.lower() == "m"]
        self.assertEqual(mundo[0].word_index, 2)
        self.assertFalse(any(token.word_index == 1 for token in lyric))

    def test_backend_reads_unit_not_char(self):
        token = SimpleNamespace(kind="lyric", unit="h", char=None)
        labels = _tokens_to_labels(
            [token],
            {"h": 3, "|": 1},
            wildcard_id=9,
            blank_id=0,
        )
        self.assertEqual(labels, [3])
        coverage = lyric_dictionary_coverage(
            [token],
            {"h": 3},
            blank_id=0,
        )
        self.assertEqual(coverage["lyric_chars"], 1)
        self.assertEqual(coverage["in_dictionary"], 1)


if __name__ == "__main__":
    unittest.main()
