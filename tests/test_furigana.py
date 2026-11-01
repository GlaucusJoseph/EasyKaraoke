"""Furigana: readings over kanji runs, taken from the romaji and its timing."""

import re

import pytest

pytest.importorskip("fugashi")

from src.core.furigana import furigana_lines, split_reading  # noqa: E402
from src.core.subtitle_generator import SubtitleGenerator  # noqa: E402
from src.models.lyrics import LyricsModel, SyllableTiming, WordTiming  # noqa: E402


def _times(text):
    words = re.findall(r"\S+", text)
    return [(i * 1.0, i * 1.0 + 0.9) for i in range(len(words))]


def _rubies(romaji, japanese):
    lines = furigana_lines(romaji, _times(romaji), japanese)
    assert lines is not None
    return [[(s.text, s.ruby_text) for s in line if s.ruby] for line in lines]


def test_split_reading_keeps_okurigana_out_of_the_reading():
    assert split_reading("塞いで", "ふさいで") == [("塞", (0, 2)), ("いで", (2, 4))]
    assert split_reading("言い聞かせ", "いいきかせ") == [
        ("言", (0, 1)),
        ("い", (1, 2)),
        ("聞", (2, 3)),
        ("かせ", (3, 5)),
    ]
    assert split_reading("塞いで", "ふさがって") is None


def test_only_kanji_runs_get_a_reading():
    (line,) = _rubies("seijaku no naka mimi fusaide ita", "静寂の中　耳塞いでいた")
    assert line == [("静寂", "せいじゃく"), ("中", "なか"), ("耳", "みみ"), ("塞", "ふさ")]


def test_reading_follows_the_sung_romaji_not_the_dictionary():
    (line,) = _rubies("kono hoshi no maji na sadame", "この地球の本気な運命")
    assert line == [("地球", "ほし"), ("本気", "まじ"), ("運命", "さだめ")]


def test_long_vowels_okurigana_and_iteration_marks():
    (line,) = _rubies("tōkyō ni ikō hitobito wo omou", "東京に行こう人々を思う")
    assert line == [
        ("東京", "とうきょう"),
        ("行", "い"),
        ("人々", "ひとびと"),
        ("思", "おも"),
    ]


def test_kana_katakana_and_latin_have_no_reading():
    (line,) = _rubies("baby kienai rifurein", "baby消えないリフレイン")
    assert line == [("消", "き")]


def test_segments_rebuild_the_line_and_stay_in_order():
    romaji = "kienai rifurein meguru\nchinmoku wo yosoou hodo, tsuyoku"
    japanese = "消えないリフレイン巡る\n沈黙を装う程、強く"
    lines = furigana_lines(romaji, _times(romaji), japanese)
    assert ["".join(s.text for s in line) for line in lines] == japanese.split("\n")
    pieces = [p for line in lines for s in line for p in s.pieces]
    starts = [start for _, start, _ in pieces]
    assert starts == sorted(starts)
    assert all(end >= start for _, start, end in pieces)


def test_reading_kana_take_the_time_of_their_morae():
    lines = furigana_lines("fusaide", [(2.0, 4.0)], "塞いで")
    kanji, *rest = lines[0]
    # fu sa i de: four morae of 0.5 s; 塞 = fu sa.
    assert kanji.ruby == [("ふ", 2.0, 2.5), ("さ", 2.5, 3.0)]
    assert kanji.pieces == [("塞", 2.0, 3.0)]
    assert [p for s in rest for p in s.pieces] == [("い", 3.0, 3.5), ("で", 3.5, 4.0)]
    assert not any(s.ruby for s in rest)


def test_syllable_timings_drive_the_reading_fill():
    syllables = [[("fu", 2.0, 2.2), ("sa", 2.2, 3.0), ("i", 3.0, 3.1), ("de", 3.1, 4.0)]]
    lines = furigana_lines("fusaide", [(2.0, 4.0)], "塞いで", syllables=syllables)
    assert lines[0][0].ruby == [("ふ", 2.0, 2.2), ("さ", 2.2, 3.0)]


def test_mismatched_texts_are_rejected():
    assert furigana_lines("a b", [(0, 1)], "静寂") is None  # timings ≠ words
    assert furigana_lines("seijaku", [(0, 1)], "静寂\n中") is None  # line counts


# --------------------------------------------------------------------------
# Subtitle output
# --------------------------------------------------------------------------

WORDS = ["seijaku", "no", "naka", "mimi", "fusaide", "ita"]


def _dialogues(tmp_path, syllables=False):
    model = LyricsModel()
    timings = [WordTiming(w, i * 1.0, i * 1.0 + 0.9) for i, w in enumerate(WORDS)]
    if syllables:
        timings[4].syllables = [
            SyllableTiming("fu", 4.0, 4.2),
            SyllableTiming("sa", 4.2, 4.6),
            SyllableTiming("i", 4.6, 4.7),
            SyllableTiming("de", 4.7, 4.9),
        ]
    model.add_block(
        text=" ".join(WORDS),
        alt_text="静寂の中　耳塞いでいた",
        start_time=0.0,
        end_time=6.0,
        word_timings=timings,
        timing_source="manual",
    )
    generator = SubtitleGenerator(model, tmp_path, lyrics_display="furigana")
    assert generator.generate_ass_file(force=True)
    content = (tmp_path / "subtitles.ass").read_text(encoding="utf-8")
    return [line for line in content.splitlines() if line.startswith("Dialogue:")]


def _plain(dialogue):
    return re.sub(r"\{[^}]*\}", "", dialogue.split(",,", 1)[1].split(",", 4)[-1])


def _pos(dialogue):
    x, y = re.search(r"\\pos\((-?\d+),(-?\d+)\)", dialogue).groups()
    return int(x), int(y)


def _event(dialogues, text):
    (event,) = [d for d in dialogues if _plain(d) == text]
    return event


def test_furigana_mode_centres_each_reading_over_its_kanji(tmp_path):
    dialogues = _dialogues(tmp_path)
    assert all("seijaku" not in d for d in dialogues)
    for kanji, reading in (("静寂", "せいじゃく"), ("中", "なか"), ("耳", "みみ"), ("塞", "ふさ")):
        kx, ky = _pos(_event(dialogues, kanji))
        rx, ry = _pos(_event(dialogues, reading))
        assert abs(kx - rx) <= 1
        assert ry < ky
        assert "\\fs" in _event(dialogues, reading)  # readings are drawn small
    # Kana between kanji are drawn without any reading over them.
    plain = {_plain(d) for d in dialogues}
    assert "いでいた" in plain and "の" in plain
    # Runs go left to right in lyric order.
    xs = [_pos(_event(dialogues, t))[0] for t in ("静寂", "の", "中", "耳", "塞", "いでいた")]
    assert xs == sorted(xs)


def test_furigana_reading_fills_with_the_romaji_syllables(tmp_path):
    reading = _event(_dialogues(tmp_path, syllables=True), "ふさ")
    assert "{\\kf20}ふ{\\kf40}さ" in reading


def test_furigana_mode_without_timings_falls_back_to_plain_japanese(tmp_path):
    model = LyricsModel()
    model.add_block(
        text=" ".join(WORDS), alt_text="静寂の中　耳塞いでいた", start_time=0.0, end_time=6.0
    )
    generator = SubtitleGenerator(model, tmp_path, lyrics_display="furigana")
    assert generator.generate_ass_file(force=True)
    content = (tmp_path / "subtitles.ass").read_text(encoding="utf-8")
    (line,) = [d for d in content.splitlines() if d.startswith("Dialogue:")]
    assert "静寂の中" in line and "せいじゃく" not in line


def test_small_vowels_match_the_plain_vowels_of_the_romaji():
    (line,) = _rubies("konkyo nee", "根拠無ぇ")
    assert line == [("根拠", "こんきょ"), ("無", "ね")]


def test_kana_read_into_the_previous_word_get_their_morae_back():
    romaji = "kiku mimi nashi"
    lines = furigana_lines(romaji, _times(romaji), "聞く耳無し")
    assert [(s.text, s.ruby_text) for s in lines[0] if s.ruby] == [("聞", "き"), ("耳無", "みみな")]
    (shi,) = [s for s in lines[0] if s.text == "し"]
    assert shi.start > lines[0][0].start  # timed on its own mora, not left behind


# --------------------------------------------------------------------------
# Japanese / hiragana / romaji triplets
# --------------------------------------------------------------------------

TRIPLETS = """大きい空
おおきいそら
ōkii sora

続く道を近づく
つづくみちをちかづく
tsuzuku michi wo chikazuku
鼻血と氷の通り
はなぢとこおりのとおり
hanaji to kōri no tōri

静寂の中　耳塞いでいた
seijaku no naka mimi fusaide ita
"""


def _block_rubies(block):
    words = block.text.split()
    lines = furigana_lines(
        block.text,
        [(i * 1.0, i * 1.0 + 0.9) for i in range(len(words))],
        block.alt_text,
        reading_text=block.reading_text,
    )
    return [(s.text, s.ruby_text) for line in lines for s in line if s.ruby]


def test_triplets_keep_romaji_as_text_and_kana_as_reading():
    from src.core.parser import parse_lyrics_to_model

    blocks = parse_lyrics_to_model(TRIPLETS).get_blocks()
    assert [(b.text, b.alt_text, b.reading_text) for b in blocks] == [
        ("ōkii sora", "大きい空", "おおきいそら"),
        (
            "tsuzuku michi wo chikazuku\nhanaji to kōri no tōri",
            "続く道を近づく\n鼻血と氷の通り",
            "つづくみちをちかづく\nはなぢとこおりのとおり",
        ),
        # Plain pairs still work next to triplets, without a reading.
        ("seijaku no naka mimi fusaide ita", "静寂の中　耳塞いでいた", None),
    ]


def test_written_kana_spell_what_romaji_cannot_tell():
    from src.core.parser import parse_lyrics_to_model

    first, second, _ = parse_lyrics_to_model(TRIPLETS).get_blocks()
    assert _block_rubies(first) == [("大", "おお"), ("空", "そら")]
    assert _block_rubies(second) == [
        ("続", "つづ"),
        ("道", "みち"),
        ("近", "ちか"),
        ("鼻血", "はなぢ"),
        ("氷", "こおり"),
        ("通", "とお"),
    ]


def test_without_kana_line_the_romaji_spelling_is_used():
    (line,) = _rubies("tsuzuku", "続く")
    assert line == [("続", "つず")]


def test_kana_line_must_be_the_reading_of_the_japanese_line():
    from src.core.dual_lyrics import split_dual_blocks_with_readings

    # A kana-only lyric line followed by an unrelated pair is not a triplet.
    raw = ["さよなら\nありがとう\narigatou"]
    assert split_dual_blocks_with_readings(raw) == [
        ("さよなら\narigatou", "さよなら\nありがとう", None)
    ]


def test_readings_survive_reparsing_with_preserved_timings():
    from src.core.parser import parse_lyrics_to_model, parse_lyrics_with_preserved_timings

    previous = parse_lyrics_to_model(TRIPLETS)
    edited = TRIPLETS.replace("おおきいそら", "おおきいそらー")
    blocks = parse_lyrics_with_preserved_timings(edited, previous).get_blocks()
    assert blocks[0].reading_text == "おおきいそらー"
    assert blocks[1].reading_text.startswith("つづく")


def test_reading_text_round_trips_through_project_data():
    from src.models.lyrics import LyricBlock

    block = LyricBlock(id=1, text="ōkii", alt_text="大きい", reading_text="おおきい")
    assert LyricBlock.from_dict(block.to_dict()).reading_text == "おおきい"
    assert "reading_text" not in LyricBlock(id=2, text="a").to_dict()
