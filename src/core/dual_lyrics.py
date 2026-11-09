"""Bilingual lyrics: Japanese-script lines paired with their romaji.

Input format, inside one blank-line separated block::

    静寂の中　耳塞いでいた
    seijaku no naka mimi fusaide ita

A Japanese line followed by a Latin line is a pair: the romaji is the block's
primary text (Auto-sync, word timings, editing) and the Japanese line is the
alternate display text. The romaji may also come first with the Japanese
below it (handy to add Japanese to an existing romaji project); that order
pairs only when their kana readings match. Lines without Japanese script are
shared by both versions and may be written once or twice (an identical
repeated line counts once). A Japanese line without romaji stays as primary
text.

A kana line may sit between the two (Japanese / hiragana / romaji, a
triplet). It is the reading of the Japanese line and only spells the
furigana; the romaji still drives the timing::

    続く道
    つづくみち
    tsuzuku michi

Pairing only switches on when the lyrics contain at least one real pair, so
romaji-only or Japanese-only lyrics parse exactly as before. When the reading
dictionary is installed, a Japanese line and the Latin line below it only pair
if their kana readings resemble each other (an English line after a Japanese
line is not taken for its romaji).

The alternate text is never aligned on its own: each Japanese token borrows the
time of the romaji morae it matches (see ``alt_timed_lines``), so both versions
stay in sync by construction.
"""

from __future__ import annotations

import difflib
import re
import unicodedata
from dataclasses import dataclass
from typing import List, Optional, Sequence, Tuple

from src.core.alignment.ja_reading import (
    _tagger,
    is_japanese_script,
    japanese_reading,
    kana_to_moras,
)

# Minimum kana similarity for a Japanese line and the Latin line below it to
# count as a pair. Real pairs score 0.6-1.0 (reader mistakes on slang lower
# them); an unrelated English line scores near 0.
PAIR_MIN_SCORE = 0.4
# A kana line whose reading differs from the dictionary (ateji, poetic
# readings) still counts as the written reading when its romaji matches this well.
WRITTEN_READING_MIN_SCORE = 0.8

TimedPiece = Tuple[str, float, float]


# --------------------------------------------------------------------------
# Pair detection
# --------------------------------------------------------------------------


_VOWEL_KANA = {"A": "あ", "I": "い", "U": "う", "E": "え", "O": "お"}


def _expand_long_marks(text: str) -> str:
    """ー repeats the previous kana's vowel (やーー -> やああ), as romaji spells it."""
    out: List[str] = []
    for ch in text:
        if ch == "ー" and out:
            try:
                vowel = _VOWEL_KANA.get(unicodedata.name(out[-1])[-1])
            except ValueError:
                vowel = None
            out.append(vowel or ch)
        else:
            out.append(ch)
    return "".join(out)


def _norm_kana(text: str) -> str:
    # Particles: romaji spells は/を as "wa"/"o"; readings keep は/を.
    text = _expand_long_marks(text.replace("わ", "は").replace("を", "お"))
    # Held vowels are stretched to taste (ヤーーー / YAAAAAA): count them once.
    return re.sub(r"([あいうえお])\1+", r"\1", text)


def romaji_kana(line: str) -> str:
    from src.core.alignment.align_text import moras_to_kana, romaji_moras

    out = []
    for word in line.split():
        moras = romaji_moras(word)
        if moras:
            out.append(moras_to_kana(moras))
    return _norm_kana("".join(out))


def japanese_kana(line: str) -> str:
    return _norm_kana(
        "".join(japanese_reading(w) for w in line.split() if is_japanese_script(w))
    )


def pair_score(japanese_line: str, romaji_line: str) -> Optional[float]:
    """Kana similarity 0..1 of a pair, or None when it cannot be measured."""
    if _tagger() is None:
        return None
    jp = japanese_kana(japanese_line)
    if not jp:
        return None
    ro = romaji_kana(romaji_line)
    if not ro:
        return 0.0  # Latin text with no romaji in it (an English line)
    return difflib.SequenceMatcher(None, jp, ro, autojunk=False).ratio()


def _is_pair(japanese_line: str, latin_line: str, *, strict: bool = False) -> bool:
    """Japanese line + Latin line form a pair.

    ``strict`` (romaji written first, Japanese below) requires a measured kana
    match; Japanese-first pairs are accepted structurally without a reader.
    """
    if not latin_line.strip() or is_japanese_script(latin_line):
        return False
    if not is_japanese_script(japanese_line):
        return False
    score = pair_score(japanese_line, latin_line)
    if score is None:
        return not strict
    return score >= PAIR_MIN_SCORE


_KANJI = re.compile(r"[㐀-䶿一-鿿豈-﫿々〆〇ヶヵ]")


def _is_reading(japanese_line: str, kana_line: str) -> bool:
    """``kana_line`` is the kana reading of ``japanese_line``: no kanji in it
    and, with a dictionary, a kana spelling resembling the Japanese line's."""
    if not is_japanese_script(kana_line) or _KANJI.search(kana_line):
        return False
    if _tagger() is None:
        return True
    jp = japanese_kana(japanese_line)
    kana = japanese_kana(kana_line)
    if not jp or not kana:
        return False
    return difflib.SequenceMatcher(None, jp, kana, autojunk=False).ratio() >= PAIR_MIN_SCORE


def _is_triplet(lines: Sequence[str], i: int) -> bool:
    """Japanese line, its kana reading, then its romaji, starting at ``i``."""
    if i + 2 >= len(lines):
        return False
    japanese, kana, romaji = lines[i], lines[i + 1], lines[i + 2]
    if not is_japanese_script(japanese) or not _is_pair(kana, romaji):
        return False
    if _is_reading(japanese, kana):
        return True
    # Songs often sing kanji with a reading the dictionary does not give
    # (塵芥 sung ちりあくた, not じんかい). A kanji line followed by a pure-kana
    # line that the romaji spells out closely is still its written reading.
    if not _KANJI.search(japanese) or _KANJI.search(kana) or not is_japanese_script(kana):
        return False
    score = pair_score(kana, romaji)
    return score is not None and score >= WRITTEN_READING_MIN_SCORE


def _split_block(
    raw: str, dual: bool
) -> Tuple[str, Optional[str], bool, Optional[str]]:
    """``(primary, alt, had_pair, reading)`` for one raw block.

    ``reading`` has one line per alt line: the kana reading written in a
    triplet, or "" for lines without one (``None`` when there is none at all).
    """
    lines = raw.split("\n")
    primary: List[str] = []
    alt: List[str] = []
    reading: List[str] = []
    had_pair = False
    i = 0
    while i < len(lines):
        line = lines[i]
        nxt = lines[i + 1] if i + 1 < len(lines) else None
        if _is_triplet(lines, i):
            alt.append(line)
            reading.append(nxt.strip())
            primary.append(lines[i + 2])
            had_pair = True
            i += 3
            continue
        reading.append("")
        if is_japanese_script(line):
            if nxt is not None and _is_pair(line, nxt):
                alt.append(line)
                primary.append(nxt)
                had_pair = True
                i += 2
                continue
            primary.append(line)
            alt.append(line)
            i += 1
            continue
        if nxt is not None and _is_pair(nxt, line, strict=True):
            # Romaji written first with its Japanese line below it.
            primary.append(line)
            alt.append(nxt)
            had_pair = True
            i += 2
            continue
        # Shared line; in dual lyrics an identical repeated line counts once.
        step = 2 if dual and nxt is not None and nxt.strip() == line.strip() else 1
        primary.append(line)
        alt.append(line)
        i += step
    if not had_pair:
        return ("\n".join(primary) if dual else raw), None, False, None
    joined_reading = "\n".join(reading) if any(reading) else None
    return "\n".join(primary), "\n".join(alt), True, joined_reading


def split_dual_blocks(raw_blocks: Sequence[str]) -> List[Tuple[str, Optional[str]]]:
    """Split raw blocks into ``(primary_text, alt_text_or_None)``.

    Raw blocks come from ``parse_lyrics_to_blocks``. Without any Japanese /
    romaji pair in the whole lyrics, blocks are returned unchanged.
    """
    return [
        (primary, alt) for primary, alt, _ in split_dual_blocks_with_readings(raw_blocks)
    ]


def split_dual_blocks_with_readings(
    raw_blocks: Sequence[str],
) -> List[Tuple[str, Optional[str], Optional[str]]]:
    """Like ``split_dual_blocks`` plus each block's kana reading lines
    (Japanese / hiragana / romaji triplets); ``None`` when none was written."""
    dual = any(_split_block(raw, dual=False)[2] for raw in raw_blocks)
    if not dual:
        return [(raw, None, None) for raw in raw_blocks]
    out = []
    for raw in raw_blocks:
        primary, alt, _, reading = _split_block(raw, dual=True)
        out.append((primary, alt, reading if alt else None))
    return out


def pair_report(raw_blocks: Sequence[str]) -> List[Tuple[str, str, Optional[float]]]:
    """Every Japanese/romaji pair with its kana similarity (for review)."""
    report = []
    for raw in raw_blocks:
        lines = raw.split("\n")
        i = 0
        while i < len(lines) - 1:
            line, nxt = lines[i], lines[i + 1]
            if _is_triplet(lines, i):
                report.append((line, lines[i + 2], pair_score(nxt, lines[i + 2])))
                i += 3
                continue
            if is_japanese_script(line) and nxt.strip() and not is_japanese_script(nxt):
                report.append((line, nxt, pair_score(line, nxt)))
                i += 2
                continue
            if is_japanese_script(nxt) and line.strip() and not is_japanese_script(line):
                score = pair_score(nxt, line)
                if score is not None and score >= PAIR_MIN_SCORE:
                    report.append((nxt, line, score))
                    i += 2
                    continue
            i += 1
    return report


# --------------------------------------------------------------------------
# Timing the alternate text from the primary word timings
# --------------------------------------------------------------------------


def _latin_key(text: str) -> Optional[str]:
    letters = re.sub(r"[^a-z]", "", unicodedata.normalize("NFKD", text).lower())
    return f"lat:{letters}" if letters else None


def _norm_mora(mora: str) -> str:
    return {"wa": "ha", "wo": "o"}.get(mora, mora)


def _primary_keys(word: str) -> List[str]:
    from src.core.alignment.align_text import romaji_moras

    moras = romaji_moras(word)
    if moras:
        return [_norm_mora(m) for m in moras]
    key = _latin_key(word)
    return [key] if key else []


def _alt_tokens(line: str) -> List[Tuple[int, int, List[str]]]:
    """``(start, end, keys)`` per token of a Japanese line (dictionary needed)."""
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
        tokens.append((start, end, keys))
    return tokens


def _line_texts(line: str, tokens: Sequence[Tuple[int, int, List[str]]]) -> List[str]:
    """Token texts that rebuild ``line`` exactly (gaps go with the next token)."""
    texts = []
    cursor = 0
    for index, (_start, end, _) in enumerate(tokens):
        text = line[cursor:end]
        if index == len(tokens) - 1:
            text += line[end:]
        texts.append(text)
        cursor = end
    return texts


def alt_timed_lines(
    primary_words: Sequence[str],
    word_times: Sequence[Tuple[float, float]],
    alt_text: str,
) -> Optional[List[List[TimedPiece]]]:
    """Time the alternate text from the primary word timings.

    Returns one list of ``(text, start, end)`` per alt line; concatenating the
    texts of a line gives the original line. ``None`` when there is nothing to
    time (no words, mismatched timings or no reading dictionary).
    """
    matched = _match_alt(primary_words, word_times, alt_text)
    if matched is None:
        return None
    return [[(text, start, end) for text, start, end, _ in line] for line in matched]


@dataclass
class RubyGroup:
    """One column of the stacked display: Japanese text over romaji words.

    ``first_word``/``last_word`` index the block's words (inclusive);
    ``alt_pieces`` are the timed Japanese pieces drawn above them (may be
    empty when a romaji word has no Japanese counterpart).
    """

    alt_pieces: List[TimedPiece]
    first_word: int
    last_word: int

    @property
    def alt_text(self) -> str:
        return "".join(text for text, _, _ in self.alt_pieces)


def alt_groups(
    primary_text: str,
    word_times: Sequence[Tuple[float, float]],
    alt_text: str,
) -> Optional[List[List[RubyGroup]]]:
    """Column groups per line: each Japanese chunk with the romaji words it spells.

    Groups are the smallest runs where Japanese tokens and romaji words map
    onto each other (``静寂``↔``seijaku``, ``塞いで``↔``fusaide``). Every romaji
    word belongs to exactly one group, in order. ``None`` when the two
    versions do not have the same number of lines, a token maps across lines,
    or nothing can be timed.
    """
    primary_lines = primary_text.split("\n")
    alt_lines = alt_text.split("\n") if alt_text else []
    if len(primary_lines) != len(alt_lines):
        return None
    line_ranges = []
    words: List[str] = []
    for line in primary_lines:
        line_words = re.findall(r"\S+", line)
        line_ranges.append((len(words), len(words) + len(line_words)))
        words.extend(line_words)
    matched = _match_alt(words, word_times, alt_text)
    if matched is None:
        return None

    result: List[List[RubyGroup]] = []
    for (first, stop), pieces in zip(line_ranges, matched):
        # Merge tokens whose word spans overlap into column groups.
        spans: List[List] = []  # [lo, hi, pieces]
        pending: List[TimedPiece] = []  # untimed tokens before the first group
        for text, start, end, word_ids in pieces:
            piece = (text.strip(), start, end)
            if not word_ids:
                if not piece[0]:
                    continue
                (spans[-1][2] if spans else pending).append(piece)
                continue
            if min(word_ids) < first or max(word_ids) >= stop:
                return None
            lo, hi = min(word_ids), max(word_ids)
            if spans and lo <= spans[-1][1]:
                spans[-1][0] = min(spans[-1][0], lo)
                spans[-1][1] = max(spans[-1][1], hi)
                spans[-1][2].append(piece)
            else:
                spans.append([lo, hi, pending + [piece]])
                pending = []
        # A backwards match can overlap an earlier group: merge those too.
        merged: List[List] = []
        for span in sorted(spans, key=lambda s: s[0]):
            if merged and span[0] <= merged[-1][1]:
                merged[-1][1] = max(merged[-1][1], span[1])
                merged[-1][2].extend(span[2])
            else:
                merged.append(span)
        # Every romaji word in one group; uncovered words get no Japanese.
        groups: List[RubyGroup] = []
        word = first
        for lo, hi, group_pieces in merged:
            while word < lo:
                groups.append(RubyGroup([], word, word))
                word += 1
            groups.append(RubyGroup([p for p in group_pieces if p[0]], lo, hi))
            word = hi + 1
        while word < stop:
            groups.append(RubyGroup([], word, word))
            word += 1
        if pending and groups:
            groups[0].alt_pieces[:0] = [p for p in pending if p[0]]
        result.append(groups)
    return result


def _match_alt(
    primary_words: Sequence[str],
    word_times: Sequence[Tuple[float, float]],
    alt_text: str,
) -> Optional[List[List[Tuple[str, float, float, set]]]]:
    """Per alt line: ``(text, start, end, primary_word_indices)`` per token."""
    if not alt_text or not primary_words or len(primary_words) != len(word_times):
        return None
    if _tagger() is None:
        return None

    # Primary side: every mora/Latin unit gets a slice of its word's time.
    prim_keys: List[str] = []
    prim_times: List[Tuple[float, float]] = []
    prim_word: List[int] = []
    for index, (word, (start, end)) in enumerate(zip(primary_words, word_times)):
        keys = _primary_keys(word)
        if not keys:
            continue
        step = max(0.0, end - start) / len(keys)
        for k, key in enumerate(keys):
            prim_keys.append(key)
            prim_times.append((start + k * step, start + (k + 1) * step))
            prim_word.append(index)
    if not prim_keys:
        return None

    lines = alt_text.split("\n")
    line_tokens = [_alt_tokens(line) for line in lines]

    alt_keys: List[str] = []
    alt_owner: List[Tuple[int, int]] = []  # (line, token)
    for li, tokens in enumerate(line_tokens):
        for ti, (_, _, keys) in enumerate(tokens):
            for key in keys:
                alt_keys.append(key)
                alt_owner.append((li, ti))

    key_prim: List[Optional[int]] = [None] * len(alt_keys)
    matcher = difflib.SequenceMatcher(a=alt_keys, b=prim_keys, autojunk=False)
    for tag, a0, a1, b0, b1 in matcher.get_opcodes():
        if tag == "equal":
            for off in range(a1 - a0):
                key_prim[a0 + off] = b0 + off
        elif tag == "replace":
            # Reading mismatch (行く iku vs yuku): spread proportionally.
            span_a, span_b = a1 - a0, b1 - b0
            for off in range(span_a):
                key_prim[a0 + off] = b0 + (off * span_b) // span_a

    token_time: dict = {}
    token_words: dict = {}
    for owner, prim in zip(alt_owner, key_prim):
        if prim is None:
            continue
        timing = prim_times[prim]
        current = token_time.get(owner)
        token_time[owner] = (
            timing
            if current is None
            else (min(current[0], timing[0]), max(current[1], timing[1]))
        )
        token_words.setdefault(owner, set()).add(prim_word[prim])

    result: List[List[Tuple[str, float, float, set]]] = []
    previous_end = word_times[0][0]
    for li, (line, tokens) in enumerate(zip(lines, line_tokens)):
        if not tokens:
            result.append([(line, previous_end, previous_end, set())])
            continue
        pieces = []
        for ti, text in enumerate(_line_texts(line, tokens)):
            start, end = token_time.get((li, ti), (previous_end, previous_end))
            start = max(start, previous_end)
            end = max(end, start)
            pieces.append((text, start, end, token_words.get((li, ti), set())))
            previous_end = end
        result.append(pieces)
    return result


__all__ = [
    "PAIR_MIN_SCORE",
    "RubyGroup",
    "alt_groups",
    "alt_timed_lines",
    "pair_report",
    "pair_score",
    "split_dual_blocks",
    "split_dual_blocks_with_readings",
]
