"""Furigana for bilingual lyrics: the romaji says how each kanji is sung.

For a Japanese/romaji pair (see ``dual_lyrics``) every kanji run of the
Japanese line gets a hiragana reading drawn above it, like a Japanese karaoke
screen. Kana, katakana and Latin text never get one.

The reading comes from the romaji, not the dictionary: songs often use
readings no dictionary would pick (運命 sung *sadame*, 本気 *maji*, 地球
*hoshi*). The dictionary (fugashi + UniDic) is only used to cut the line into
words and to line them up with the romaji morae; the morae that fall on a word
are its sung reading, and the word's own kana (okurigana, particles) anchor
which part of that reading belongs to each kanji run (塞いで ← *fusaide* gives
塞 = ふさ).

Timing also comes from the romaji: every reading kana borrows the time of the
mora it spells, so the furigana fills together with the voice.
"""

from __future__ import annotations

import difflib
import re
from dataclasses import dataclass, field
from typing import List, Optional, Sequence, Tuple

from src.core.alignment.ja_reading import (
    _tagger,
    _to_hiragana,
    is_japanese_script,
    japanese_reading,
    kana_to_moras,
)

TimedPiece = Tuple[str, float, float]

# Characters that take a reading: CJK ideographs (+ ext A, compatibility),
# iteration / abbreviation marks and the counter ヶ/ケ-like small marks.
_KANJI_CHAR = re.compile(r"[㐀-䶿一-鿿豈-﫿々〆〇ヶヵ]")
_KANA_CHAR = re.compile(r"[぀-ゟ゠-ヿー]")


def has_kanji(text: str) -> bool:
    return bool(_KANJI_CHAR.search(text or ""))


@dataclass
class FuriganaSegment:
    """A piece of a Japanese line with its timing and optional reading.

    ``pieces`` are the timed parts of ``text`` (their texts concatenate to
    ``text``); ``ruby`` the timed reading kana drawn above it, empty for
    everything that is not a kanji run.
    """

    text: str
    pieces: List[TimedPiece]
    ruby: List[TimedPiece] = field(default_factory=list)

    @property
    def ruby_text(self) -> str:
        return "".join(text for text, _, _ in self.ruby)

    @property
    def start(self) -> float:
        return self.pieces[0][1] if self.pieces else 0.0

    @property
    def end(self) -> float:
        return self.pieces[-1][2] if self.pieces else 0.0


# --------------------------------------------------------------------------
# Romaji side: one unit per mora (or per Latin word), with its time
# --------------------------------------------------------------------------


@dataclass
class _Unit:
    key: str  # matching key (normalised mora or "lat:...")
    mora: Optional[str]  # canonical mora; None for Latin words
    start: float
    end: float
    spelling: Optional[str] = None  # kana from the user's reading line


def _norm_mora(mora: str) -> str:
    # Particles: romaji spells は/を as "wa"/"o"; readings keep は/を.
    # づ/ぢ sound like ず/じ (the dictionary spells them du/di).
    return {"wa": "ha", "wo": "o", "du": "zu", "di": "ji"}.get(mora, mora)


def _latin_key(text: str) -> Optional[str]:
    from src.core.dual_lyrics import _latin_key as latin_key

    return latin_key(text)


def _word_units(
    word: str,
    start: float,
    end: float,
    syllables: Optional[Sequence[TimedPiece]] = None,
) -> List[_Unit]:
    """Morae of a romaji word, each with a slice of the word's time.

    With syllable timings (Auto-sync), each syllable's time is shared by the
    morae it spells (``san`` → ``sa`` + ``N``); otherwise the word's time is
    split evenly.
    """
    from src.core.alignment.align_text import romaji_moras

    moras = romaji_moras(word)
    if not moras:
        key = _latin_key(word)
        return [_Unit(key, None, start, end)] if key else []

    if syllables:
        timed: List[Tuple[str, float, float]] = []
        for text, s_start, s_end in syllables:
            s_moras = romaji_moras(text) or []
            if not s_moras:
                continue
            step = max(0.0, s_end - s_start) / len(s_moras)
            for k, mora in enumerate(s_moras):
                timed.append((mora, s_start + k * step, s_start + (k + 1) * step))
        if [m for m, _, _ in timed] == moras:
            return [_Unit(_norm_mora(m), m, s, e) for m, s, e in timed]

    step = max(0.0, end - start) / len(moras)
    return [
        _Unit(_norm_mora(m), m, start + k * step, start + (k + 1) * step)
        for k, m in enumerate(moras)
    ]


def _mora_kana(moras: Sequence[str]) -> List[str]:
    """Hiragana of each mora (a long-vowel mark spells the vowel it repeats)."""
    from src.core.alignment.align_text import moras_to_kana

    out = []
    for index in range(len(moras)):
        before = moras_to_kana(moras[:index]) if index else ""
        out.append(moras_to_kana(moras[: index + 1])[len(before) :])
    return out


def _units_kana(units: Sequence[_Unit]) -> List[str]:
    """Hiragana of each unit: the user's kana spelling when known, else the
    spelling of its romaji mora."""
    spelled = _mora_kana([u.mora for u in units])
    return [u.spelling if u.spelling is not None else k for u, k in zip(units, spelled)]


# Same sound, different kana: compare readings by sound so the romaji (timing)
# can be lined up with the written kana (spelling).
_SAME_SOUND = {"du": "zu", "di": "ji", "wa": "ha", "wo": "o"}


def _sound_keys(moras: Sequence[str]) -> List[str]:
    """Keys that ignore spelling: ず/づ, じ/ぢ, and long vowels (おう/おお/ō,
    えい/ええ/ē, ー) all compare equal."""
    keys: List[str] = []
    vowel = ""
    for mora in moras:
        key = _SAME_SOUND.get(mora, mora)
        if key == "-" and vowel:
            key = vowel
        elif key == "u" and vowel == "o":
            key = "o"
        elif key == "i" and vowel == "e":
            key = "e"
        keys.append(key)
        vowel = key[-1] if key[-1:] in "aiueo" else ""
    return keys


def _apply_spellings(units: Sequence[_Unit], reading_line: str) -> None:
    """Spell each romaji mora with the kana the user wrote for the line.

    The kana line and the romaji are lined up by sound; morae that do not
    line up one to one keep their romaji spelling.
    """
    from src.core.alignment.ja_reading import kana_mora_chunks

    kana = "".join(c for c in _to_hiragana(reading_line) if _KANA_CHAR.match(c))
    chunks = kana_mora_chunks(kana) if kana else None
    sung = [u for u in units if u.mora is not None]
    if not chunks or not sung:
        return
    kana_keys = _sound_keys([m for m, _ in chunks])
    unit_keys = _sound_keys([u.mora for u in sung])
    matcher = difflib.SequenceMatcher(a=unit_keys, b=kana_keys, autojunk=False)
    for tag, a0, a1, b0, b1 in matcher.get_opcodes():
        if tag == "equal" or (tag == "replace" and a1 - a0 == b1 - b0):
            for off in range(a1 - a0):
                sung[a0 + off].spelling = chunks[b0 + off][1]


# --------------------------------------------------------------------------
# Japanese side: tokens of a line
# --------------------------------------------------------------------------


@dataclass
class _Token:
    start: int  # char offsets in the line
    end: int
    keys: List[str]  # dictionary morae (normalised), used only for matching


def _tokens(line: str) -> List[_Token]:
    tagger = _tagger()
    tokens = []
    pos = 0
    for tok in tagger(line):
        surface = tok.surface
        start = line.find(surface, pos)
        if start < 0:
            continue
        end = start + len(surface)
        pos = end
        if is_japanese_script(surface):
            moras = kana_to_moras(japanese_reading(surface)) or []
            keys = [_norm_mora(m) for m in moras]
        else:
            key = _latin_key(surface)
            keys = [key] if key else []
        tokens.append(_Token(start, end, keys))
    return tokens


# --------------------------------------------------------------------------
# Splitting a word's reading over its kanji runs (okurigana)
# --------------------------------------------------------------------------


def _runs(surface: str) -> List[Tuple[str, bool]]:
    """``(text, is_kanji)`` runs of a word."""
    runs: List[Tuple[str, bool]] = []
    for char in surface:
        kanji = bool(_KANJI_CHAR.match(char))
        if runs and runs[-1][1] == kanji:
            runs[-1] = (runs[-1][0] + char, kanji)
        else:
            runs.append((char, kanji))
    return runs


# Small vowels written for a drawn-out sound (無ぇ, ダセェ) are sung as plain
# vowels in romaji (nee, dasee). Same length, so spans stay valid.
_SMALL_TO_FULL = str.maketrans("ぁぃぅぇぉ", "あいうえお")


def _norm_kana(text: str) -> str:
    """Hiragana with small vowels made full (for comparing kana spellings)."""
    return _to_hiragana(text).translate(_SMALL_TO_FULL)


def split_reading(surface: str, reading: str) -> Optional[List[Tuple[str, Optional[Tuple[int, int]]]]]:
    """Share ``reading`` among the runs of ``surface``.

    Returns ``(run_text, (start, end))`` per run, the span being where the run
    is read inside ``reading``; kana runs must match the reading literally.
    ``None`` when the word's kana cannot be found in the reading.

    >>> split_reading("塞いで", "ふさいで")
    [('塞', (0, 2)), ('いで', (2, 4))]
    """
    runs = _runs(surface)
    if not runs:
        return None
    pattern = "".join(
        "(.+?)" if kanji else "(" + re.escape(_norm_kana(text)) + ")" for text, kanji in runs
    )
    match = re.fullmatch(pattern, _norm_kana(reading))
    if match is None:
        return None
    return [(text, match.span(i + 1)) for i, (text, _) in enumerate(runs)]


# --------------------------------------------------------------------------
# Lining the romaji up with a Japanese line
# --------------------------------------------------------------------------


def _token_spans(tokens: Sequence[_Token], units: Sequence[_Unit]) -> List[Tuple[int, int]]:
    """Which romaji units each token is sung on: ``(first, stop)`` per token.

    The spans cover the units in order without overlap; romaji with no
    Japanese counterpart goes to the token before it (the reading the singer
    actually used, e.g. a dictionary ``いう`` sung ``yuu``).
    """
    alt_keys: List[str] = []
    owner: List[int] = []
    for index, token in enumerate(tokens):
        alt_keys.extend(token.keys)
        owner.extend([index] * len(token.keys))
    prim_keys = [u.key for u in units]

    first: List[Optional[int]] = [None] * len(tokens)
    matcher = difflib.SequenceMatcher(a=alt_keys, b=prim_keys, autojunk=False)
    for tag, a0, a1, b0, b1 in matcher.get_opcodes():
        if tag == "equal":
            mapped = [(a0 + off, b0 + off) for off in range(a1 - a0)]
        elif tag == "replace":
            # Reading mismatch (行く iku vs yuku): spread proportionally.
            span_a, span_b = a1 - a0, b1 - b0
            mapped = [(a0 + off, b0 + (off * span_b) // span_a) for off in range(span_a)]
        else:
            continue
        for a, b in mapped:
            token = owner[a]
            if first[token] is None or b < first[token]:
                first[token] = b

    # Monotone starts; the first timed token also takes any leading romaji.
    starts: List[Optional[int]] = []
    floor = 0
    seen = False
    for value in first:
        if value is None:
            starts.append(None)
            continue
        value = 0 if not seen else max(value, floor)
        seen = True
        floor = value
        starts.append(value)

    spans: List[Tuple[int, int]] = []
    for index, start in enumerate(starts):
        if start is None:
            spans.append((-1, -1))
            continue
        stop = next((s for s in starts[index + 1 :] if s is not None), len(units))
        spans.append((start, max(start, stop)))
    return spans


def _give_kana_tokens_their_morae(
    line: str,
    tokens: Sequence[_Token],
    spans: List[Tuple[int, int]],
    units: Sequence[_Unit],
) -> None:
    """Kana tokens left without romaji take it back from the word before them.

    The dictionary sometimes reads a kana ending into the previous word
    (耳無|し both matched by ``mimi nashi``); when the end of that word's sung
    reading spells the untimed kana, those morae move to the kana.
    """
    for index in range(len(tokens) - 1):
        lo, hi = spans[index]
        if lo < 0:
            continue
        follow = index + 1
        tail = ""
        while follow < len(tokens) and spans[follow][0] < 0:
            surface = line[tokens[follow].start : tokens[follow].end]
            if has_kanji(surface) or not _KANA_CHAR.search(surface):
                break
            tail += _norm_kana(surface)
            follow += 1
        if not tail:
            continue
        sung = [k for k in range(lo, hi) if units[k].mora is not None]
        kana = _units_kana([units[k] for k in sung])
        taken = ""
        count = 0
        while count < len(kana) and len(taken) < len(tail):
            taken = _norm_kana(kana[len(kana) - 1 - count]) + taken
            count += 1
        if taken != tail or count == len(kana):
            continue
        cut = sung[len(sung) - count]
        spans[index] = (lo, cut)
        # Hand each kana token its own morae, in order.
        pos = cut
        for k in range(index + 1, follow):
            surface = _norm_kana(line[tokens[k].start : tokens[k].end])
            start = pos
            spelled = ""
            while pos < hi and len(spelled) < len(surface):
                if units[pos].mora is not None:
                    spelled += _norm_kana(_units_kana([units[pos]])[0])
                pos += 1
            spans[k] = (start, pos if k < follow - 1 else hi)


def _timed_reading_pieces(
    units: Sequence[_Unit], kana: Sequence[str], span: Tuple[int, int]
) -> Optional[List[TimedPiece]]:
    """Units whose kana exactly cover chars ``span`` of the joined reading."""
    lo, hi = span
    pos = 0
    pieces: List[TimedPiece] = []
    for unit, text in zip(units, kana):
        start, end = pos, pos + len(text)
        pos = end
        if start >= lo and end <= hi:
            pieces.append((text, unit.start, unit.end))
        elif start < hi and end > lo:
            return None  # the span cuts a mora in two
    return pieces or None


def _segments_for_token(
    surface: str, units: Sequence[_Unit], fallback_time: float
) -> List[FuriganaSegment]:
    """Segments of one word, sung on ``units`` (may be empty)."""
    sung = [u for u in units if u.mora is not None]
    if not units:
        return [FuriganaSegment(surface, [(surface, fallback_time, fallback_time)])]
    start, end = units[0].start, units[-1].end
    whole = [FuriganaSegment(surface, [(surface, start, end)])]
    if not sung:
        return whole

    kana = _units_kana(sung)
    reading = "".join(kana)

    if not has_kanji(surface):
        # Kana word: fill it mora by mora when its spelling is the sung one.
        if _norm_kana(surface) == reading:
            pos = 0
            pieces = []
            for unit, text in zip(sung, kana):
                pieces.append((surface[pos : pos + len(text)], unit.start, unit.end))
                pos += len(text)
            return [FuriganaSegment(surface, pieces)]
        return whole

    parts = split_reading(surface, reading)
    if parts is None:
        # The word's kana are not in the sung reading (romaji typo, slang):
        # keep the whole reading over the whole word rather than guess.
        return [FuriganaSegment(surface, [(surface, start, end)], [(reading, start, end)])]

    segments: List[FuriganaSegment] = []
    for text, span in parts:
        timed = _timed_reading_pieces(sung, kana, span)
        if timed is None:
            return [
                FuriganaSegment(surface, [(surface, start, end)], [(reading, start, end)])
            ]
        run_start, run_end = timed[0][1], timed[-1][2]
        if has_kanji(text):
            segments.append(FuriganaSegment(text, [(text, run_start, run_end)], timed))
        else:
            pieces = []
            pos = 0
            for piece_text, s, e in timed:
                pieces.append((text[pos : pos + len(piece_text)], s, e))
                pos += len(piece_text)
            segments.append(FuriganaSegment(text, pieces))
    # Romaji left after the last kana (rare: "-" units, extra syllables) only
    # stretches the timing of the word's last segment.
    last = segments[-1]
    if last.pieces and last.pieces[-1][2] < end:
        text, s, _ = last.pieces[-1]
        last.pieces[-1] = (text, s, end)
    return segments


def _line_segments(
    line: str, units: Sequence[_Unit], previous_end: float
) -> Tuple[List[FuriganaSegment], float]:
    tokens = _tokens(line)
    if not tokens:
        return [FuriganaSegment(line, [(line, previous_end, previous_end)])], previous_end
    spans = _token_spans(tokens, units)
    _give_kana_tokens_their_morae(line, tokens, spans, units)

    segments: List[FuriganaSegment] = []
    cursor = 0
    for token, (lo, hi) in zip(tokens, spans):
        if token.start > cursor:  # spaces / punctuation fugashi skipped
            gap = line[cursor : token.start]
            segments.append(FuriganaSegment(gap, [(gap, previous_end, previous_end)]))
        surface = line[token.start : token.end]
        token_units = units[lo:hi] if lo >= 0 else []
        for segment in _segments_for_token(surface, token_units, previous_end):
            # Keep the line monotone (a backwards match never rewinds the fill).
            segment.pieces = _clamp(segment.pieces, previous_end)
            segment.ruby = _clamp(segment.ruby, previous_end)
            previous_end = max(previous_end, segment.end)
            segments.append(segment)
        cursor = token.end
    if cursor < len(line):
        tail = line[cursor:]
        segments.append(FuriganaSegment(tail, [(tail, previous_end, previous_end)]))
    return segments, previous_end


def _clamp(pieces: List[TimedPiece], floor: float) -> List[TimedPiece]:
    out = []
    for text, start, end in pieces:
        start = max(start, floor)
        end = max(end, start)
        out.append((text, start, end))
        floor = end
    return out


def furigana_lines(
    primary_text: str,
    word_times: Sequence[Tuple[float, float]],
    alt_text: str,
    syllables: Optional[Sequence[Optional[Sequence[TimedPiece]]]] = None,
    reading_text: Optional[str] = None,
) -> Optional[List[List[FuriganaSegment]]]:
    """Segments of each Japanese line, kanji runs carrying their sung reading.

    ``primary_text`` is the romaji (one line per Japanese line), ``word_times``
    its word timings and ``syllables`` the optional syllable timings of each
    word. ``reading_text`` is the kana reading the user wrote for each line
    (Japanese / hiragana / romaji lyrics; "" where none): it only spells the
    readings (つづく, おおきい), the romaji still decides timing and which
    kana belong to each kanji. Concatenating a line's segment texts gives the
    Japanese line back.
    ``None`` when the two texts do not line up (different line counts, word
    count ≠ timing count) or no reading dictionary is installed.
    """
    if not alt_text or _tagger() is None:
        return None
    primary_lines = primary_text.split("\n")
    alt_lines = alt_text.split("\n")
    if len(primary_lines) != len(alt_lines):
        return None
    words_per_line = [re.findall(r"\S+", line) for line in primary_lines]
    total = sum(len(w) for w in words_per_line)
    if total == 0 or total != len(word_times):
        return None
    if syllables is not None and len(syllables) != total:
        syllables = None

    reading_lines = reading_text.split("\n") if reading_text else []
    if len(reading_lines) != len(alt_lines):
        reading_lines = [""] * len(alt_lines)

    result: List[List[FuriganaSegment]] = []
    previous_end = word_times[0][0]
    index = 0
    for line_words, alt_line, reading_line in zip(words_per_line, alt_lines, reading_lines):
        units: List[_Unit] = []
        for word in line_words:
            start, end = word_times[index]
            units.extend(
                _word_units(word, start, end, syllables[index] if syllables else None)
            )
            index += 1
        if reading_line.strip():
            _apply_spellings(units, reading_line)
        segments, previous_end = _line_segments(alt_line, units, previous_end)
        result.append(segments)
    return result


__all__ = ["FuriganaSegment", "furigana_lines", "has_kanji", "split_reading"]
