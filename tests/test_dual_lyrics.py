"""Bilingual lyrics: Japanese/romaji pairs → romaji timings, Japanese display."""

import re

import pytest

pytest.importorskip("fugashi")

from src.core.dual_lyrics import (  # noqa: E402
    alt_timed_lines,
    pair_report,
    split_dual_blocks,
)
from src.core.parser import (  # noqa: E402
    parse_lyrics_to_blocks,
    parse_lyrics_to_model,
    parse_lyrics_with_preserved_timings,
)
from src.core.subtitle_generator import SubtitleGenerator  # noqa: E402
from src.models.lyrics import LyricBlock, LyricsModel, WordTiming  # noqa: E402

DUAL = """静寂の中　耳塞いでいた
seijaku no naka mimi fusaide ita

hey spread resonance
hey spread resonance

Turn up up up

消えないリフレイン巡る
kienai rifurein meguru
沈黙を装う程、強く
chinmoku wo yosoou hodo, tsuyoku
"""


def test_romaji_only_lyrics_are_unchanged():
    raw = ["bye bye\nbye bye", "seijaku no naka"]
    assert split_dual_blocks(raw) == [(raw[0], None), (raw[1], None)]


def test_japanese_only_lyrics_are_unchanged():
    raw = ["静寂の中　耳塞いでいた\n消えないリフレイン巡る"]
    assert split_dual_blocks(raw) == [(raw[0], None)]


def test_pairs_split_into_romaji_text_and_japanese_alt():
    blocks = split_dual_blocks(parse_lyrics_to_blocks(DUAL))
    assert blocks[0] == ("seijaku no naka mimi fusaide ita", "静寂の中　耳塞いでいた")
    # Repeated English line counts once; a single English line is shared.
    assert blocks[1] == ("hey spread resonance", None)
    assert blocks[2] == ("Turn up up up", None)
    # Multi-line block keeps its line structure on both sides.
    assert blocks[3] == (
        "kienai rifurein meguru\nchinmoku wo yosoou hodo, tsuyoku",
        "消えないリフレイン巡る\n沈黙を装う程、強く",
    )


def test_english_line_after_japanese_line_is_not_its_romaji():
    raw = [
        "静寂の中　耳塞いでいた\nseijaku no naka mimi fusaide ita",
        "本音でぶつかり合おうよ\nLet's party tonight!",
    ]
    blocks = split_dual_blocks(raw)
    assert blocks[1] == ("本音でぶつかり合おうよ\nLet's party tonight!", None)


def test_romaji_first_with_japanese_below_also_pairs():
    raw = ["seijaku no naka mimi fusaide ita\n静寂の中　耳塞いでいた", "hey spread resonance"]
    assert split_dual_blocks(raw) == [
        ("seijaku no naka mimi fusaide ita", "静寂の中　耳塞いでいた"),
        ("hey spread resonance", None),
    ]


def test_english_line_before_a_japanese_pair_is_not_paired_with_it():
    raw = ["hey spread resonance\n手を伸ばせ空へ\nte wo nobase sora e"]
    ((primary, alt),) = split_dual_blocks(raw)
    assert primary == "hey spread resonance\nte wo nobase sora e"
    assert alt == "hey spread resonance\n手を伸ばせ空へ"


def test_adding_japanese_below_an_existing_synced_project_keeps_timings():
    romaji = "seijaku no naka mimi fusaide ita\n\nkienai rifurein meguru"
    model = parse_lyrics_to_model(romaji)
    for block, (start, end) in zip(model.get_blocks(), [(27.6, 30.6), (30.7, 33.9)]):
        model.update_block(
            block.id,
            start_time=start,
            end_time=end,
            word_timings=[WordTiming(w, start, end) for w in block.get_words()],
            timing_source="manual",
        )
    with_japanese = (
        "seijaku no naka mimi fusaide ita\n静寂の中　耳塞いでいた\n\n"
        "kienai rifurein meguru\n消えないリフレイン巡る"
    )
    new_model = parse_lyrics_with_preserved_timings(with_japanese, model)
    blocks = new_model.get_blocks()
    assert [(b.start_time, b.end_time) for b in blocks] == [(27.6, 30.6), (30.7, 33.9)]
    assert all(b.word_timings and b.timing_source == "manual" for b in blocks)
    assert blocks[1].alt_text == "消えないリフレイン巡る"


def test_pair_report_scores_pairs():
    report = pair_report(parse_lyrics_to_blocks(DUAL))
    assert len(report) == 3
    assert all(score is not None and score > 0.8 for _, _, score in report)


def test_model_keeps_alt_text_through_serialization():
    model = parse_lyrics_to_model(DUAL)
    first = model.get_blocks()[0]
    assert first.text == "seijaku no naka mimi fusaide ita"
    assert first.alt_text == "静寂の中　耳塞いでいた"
    again = LyricBlock.from_dict(first.to_dict())
    assert again.alt_text == first.alt_text
    # Blocks without Japanese do not write the key (old projects unchanged).
    assert "alt_text" not in model.get_blocks()[1].to_dict()
    assert model.has_alt_text()


def test_editing_only_the_japanese_keeps_timings():
    model = parse_lyrics_to_model(DUAL)
    block = model.get_blocks()[0]
    model.update_block(block.id, start_time=1.0, end_time=4.0)
    edited = DUAL.replace("静寂の中", "静寂のなか")
    new_model = parse_lyrics_with_preserved_timings(edited, model)
    new_block = new_model.get_blocks()[0]
    assert (new_block.start_time, new_block.end_time) == (1.0, 4.0)
    assert new_block.alt_text.startswith("静寂のなか")


WORDS = ["seijaku", "no", "naka", "mimi", "fusaide", "ita"]
TIMES = [(0.0, 1.0), (1.0, 2.0), (2.0, 3.0), (3.0, 4.0), (4.0, 5.0), (5.0, 6.0)]


def test_alt_timing_rebuilds_line_and_follows_romaji():
    line = "静寂の中　耳塞いでいた"
    (pieces,) = alt_timed_lines(WORDS, TIMES, line)
    assert "".join(text for text, _, _ in pieces) == line
    timing = {text.strip("　"): (start, end) for text, start, end in pieces}
    assert timing["静寂"] == pytest.approx((0.0, 1.0))
    assert timing["中"] == pytest.approx((2.0, 3.0))
    assert timing["耳"] == pytest.approx((3.0, 4.0))
    starts = [start for _, start, _ in pieces]
    assert starts == sorted(starts)


def test_alt_timing_needs_matching_word_timings():
    assert alt_timed_lines(WORDS, TIMES[:-1], "静寂の中") is None


def _model_with_timed_pair():
    model = LyricsModel()
    model.add_block(
        text=" ".join(WORDS),
        alt_text="静寂の中　耳塞いでいた",
        start_time=0.0,
        end_time=6.0,
        word_timings=[WordTiming(w, s, e) for w, (s, e) in zip(WORDS, TIMES)],
        timing_source="manual",
    )
    return model


def _dialogues(tmp_path, **kwargs):
    generator = SubtitleGenerator(_model_with_timed_pair(), tmp_path, **kwargs)
    assert generator.generate_ass_file(force=True)
    content = (tmp_path / "subtitles.ass").read_text(encoding="utf-8")
    return [line for line in content.splitlines() if line.startswith("Dialogue:")]


def _pos_y(dialogue):
    return int(re.search(r"\\pos\(\d+,(-?\d+)\)", dialogue).group(1))


def test_primary_mode_is_the_classic_output(tmp_path):
    (line,) = _dialogues(tmp_path)
    assert "seijaku" in line and "静寂" not in line


def test_alt_mode_shows_japanese_with_karaoke_and_cjk_font(tmp_path):
    (line,) = _dialogues(tmp_path, lyrics_display="alt")
    assert "静寂" in line and "seijaku" not in line
    assert "\\kf" in line
    assert "\\fnNoto Sans JP Black" in line


def _pos(dialogue):
    x, y = re.search(r"\\pos\((-?\d+),(-?\d+)\)", dialogue).groups()
    return int(x), int(y)


def _event_with(dialogues, text):
    (event,) = [d for d in dialogues if re.search(r"\}" + text + r"(\s|$|\{)", d)]
    return event


def test_both_mode_puts_each_japanese_chunk_over_its_romaji(tmp_path):
    dialogues = _dialogues(tmp_path, lyrics_display="both", alt_on_top=True)
    for japanese, romaji in (("静寂", "seijaku"), ("中", "naka"), ("耳", "mimi")):
        jp_x, jp_y = _pos(_event_with(dialogues, japanese))
        ro_x, ro_y = _pos(_event_with(dialogues, romaji))
        assert jp_x == ro_x
        assert jp_y < ro_y
    # Columns run left to right in lyric order.
    xs = [_pos(_event_with(dialogues, w))[0] for w in ("seijaku", "no", "naka", "mimi")]
    assert xs == sorted(xs)
    assert "\\fs" in _event_with(dialogues, "静寂")  # the top row is drawn smaller

    dialogues = _dialogues(tmp_path, lyrics_display="both", alt_on_top=False)
    assert _pos(_event_with(dialogues, "seijaku"))[1] < _pos(_event_with(dialogues, "静寂"))[1]


def _styled_dialogues(tmp_path, global_styles, **kwargs):
    model = _model_with_timed_pair()
    model.global_styles.update(global_styles)
    generator = SubtitleGenerator(model, tmp_path, **kwargs)
    assert generator.generate_ass_file(force=True)
    content = (tmp_path / "subtitles.ass").read_text(encoding="utf-8")
    return [line for line in content.splitlines() if line.startswith("Dialogue:")]


def test_japanese_font_style_is_used_for_japanese_rows_only(tmp_path):
    dialogues = _styled_dialogues(
        tmp_path, {"ja_font_family": "Zen Maru Gothic Black"}, lyrics_display="both"
    )
    assert "\\fnZen Maru Gothic Black" in _event_with(dialogues, "静寂")
    assert "\\fn" not in _event_with(dialogues, "seijaku")


def test_japanese_colors_outline_and_shadow_are_its_own(tmp_path):
    dialogues = _styled_dialogues(
        tmp_path,
        {
            "ja_text_color": "#FF0000",  # sung → \c (BGR)
            "ja_karaoke_secondary_color": "#00FF00",  # unsung → \2c
            "ja_stroke_color": "#0000FF",  # outline → \3c
            "ja_stroke_width": 9,
            "ja_shadow": 4,
        },
        lyrics_display="both",
    )
    japanese = _event_with(dialogues, "静寂")
    romaji = _event_with(dialogues, "seijaku")
    for tag in ("\\c&H0000FF&", "\\2c&H00FF00&", "\\3c&HFF0000&", "\\bord9", "\\shad4"):
        assert tag in japanese
        assert tag not in romaji


def test_unset_japanese_styles_follow_the_romaji(tmp_path):
    dialogues = _styled_dialogues(tmp_path, {"text_color": "#FF0000"}, lyrics_display="both")
    # Same style as the romaji row: no Japanese-only color override.
    assert "\\c&" not in _event_with(dialogues, "静寂")


def test_every_japanese_font_is_bundled_and_measurable():
    from src.core.text_measure import _bundled_fonts
    from src.utils.fonts import JAPANESE_FONTS

    bundled = _bundled_fonts()
    assert all(family.lower() in bundled for family in JAPANESE_FONTS)


def test_both_mode_without_word_timings_stacks_two_full_rows(tmp_path):
    model = LyricsModel()
    model.add_block(
        text=" ".join(WORDS), alt_text="静寂の中　耳塞いでいた", start_time=0.0, end_time=6.0
    )
    generator = SubtitleGenerator(model, tmp_path, lyrics_display="both")
    assert generator.generate_ass_file(force=True)
    content = (tmp_path / "subtitles.ass").read_text(encoding="utf-8")
    top, bottom = [line for line in content.splitlines() if line.startswith("Dialogue:")]
    assert "静寂の中" in top and "seijaku no naka" in bottom
    assert _pos_y(top) < _pos_y(bottom)


def test_alt_groups_pair_japanese_chunks_with_romaji_words():
    from src.core.dual_lyrics import alt_groups

    (groups,) = alt_groups(" ".join(WORDS), TIMES, "静寂の中　耳塞いでいた")
    pairs = [(g.alt_text, WORDS[g.first_word : g.last_word + 1]) for g in groups]
    assert pairs == [
        ("静寂", ["seijaku"]),
        ("の", ["no"]),
        ("中", ["naka"]),
        ("耳", ["mimi"]),
        ("塞いで", ["fusaide"]),
        ("いた", ["ita"]),
    ]
    # Every romaji word in exactly one group, in order.
    covered = [i for g in groups for i in range(g.first_word, g.last_word + 1)]
    assert covered == list(range(len(WORDS)))


def test_blocks_without_japanese_ignore_the_display_mode(tmp_path):
    model = LyricsModel()
    model.add_block(text="hey spread resonance", start_time=0.0, end_time=2.0)
    generator = SubtitleGenerator(model, tmp_path, lyrics_display="both")
    assert generator.generate_ass_file(force=True)
    content = (tmp_path / "subtitles.ass").read_text(encoding="utf-8")
    dialogues = [line for line in content.splitlines() if line.startswith("Dialogue:")]
    assert len(dialogues) == 1 and "hey spread resonance" in dialogues[0]


def _font_sizes(dialogue):
    return [int(size) for size in re.findall(r"\\fs(\d+)", dialogue)]


def test_japanese_size_is_its_own_in_japanese_mode(tmp_path):
    (line,) = _styled_dialogues(tmp_path, {"ja_font_size": 100}, lyrics_display="alt")
    assert _font_sizes(line) == [100]


def test_japanese_size_leaves_the_romaji_size_alone(tmp_path):
    dialogues = _styled_dialogues(
        tmp_path, {"font_size": 60, "ja_font_size": 100}, lyrics_display="both"
    )
    # An explicit Japanese size is used as is (no "smaller top row" shrink).
    assert _font_sizes(_event_with(dialogues, "静寂")) == [100]
    assert _font_sizes(_event_with(dialogues, "seijaku")) == []


def test_unset_japanese_size_follows_the_romaji_size(tmp_path):
    dialogues = _styled_dialogues(tmp_path, {"font_size": 60}, lyrics_display="both")
    # Top row drawn at 80 % of the romaji size, as before.
    assert _font_sizes(_event_with(dialogues, "静寂")) == [48]


def test_furigana_scales_with_the_japanese_size(tmp_path):
    dialogues = _styled_dialogues(tmp_path, {"ja_font_size": 100}, lyrics_display="furigana")
    def event(text):
        (found,) = [d for d in dialogues if re.sub(r"\{[^}]*\}", "", d).endswith("," + text)]
        return found

    assert _font_sizes(event("静寂")) == [100]
    assert _font_sizes(event("せいじゃく")) == [50]


def test_katakana_long_vowel_triplet_is_detected():
    from src.core.dual_lyrics import _split_block

    raw = "ヤーーーーーーー\nヤーーーーーーー\nYAAAAAAAAAAAAA"
    primary, alt, had_pair, reading = _split_block(raw, True)
    assert had_pair
    assert primary == "YAAAAAAAAAAAAA"
    assert alt == "ヤーーーーーーー"
    assert reading == "ヤーーーーーーー"


def test_triplet_with_reading_unknown_to_the_dictionary():
    from src.core.dual_lyrics import _split_block

    primary, alt, had_pair, reading = _split_block("塵芥\nちりあくた\nchiriakuta", True)
    assert had_pair
    assert primary == "chiriakuta"
    assert alt == "塵芥"
    assert reading == "ちりあくた"
