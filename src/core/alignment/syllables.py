"""Syllable-level segmentation and timing from aligned IPA phonemes (Fase 5).

Pure module (Ring A, no torch). Groups aligned IPA phonemes into syllables by
vowel nucleus and computes exact syllable-level timings for ASS \\kf tags.
"""

from __future__ import annotations

import re
from typing import Sequence, Tuple, Union

from src.models.lyrics import SyllableTiming

# Standard and extended IPA vowel symbols
_IPA_VOWELS = {
    "a", "e", "i", "o", "u", "y", "ø", "œ", "ɐ", "ɑ", "ɒ", "ɔ",
    "ə", "ɛ", "ɜ", "ɞ", "ɤ", "ɨ", "ɪ", "ɯ", "ɵ", "ɶ", "ʉ", "ʊ",
    "ʌ", "ʏ", "ɚ", "ɝ", "ã", "ẽ", "ĩ", "õ", "ũ", "ɑ̃", "ɛ̃", "ɔ̃",
    "œ̃", "ä", "ë", "ï", "ö", "ü", "æ",
}

# Recognized multi-character IPA diphthong units
_IPA_DIPHTHONGS = {
    "aɪ", "eɪ", "ɔɪ", "aʊ", "oʊ", "əʊ", "ɪə", "ɛə", "ʊə",
    "ai", "ei", "oi", "au", "ou",
}

# Common onset consonant clusters (allowed in onset across ES, EN, JA)
_ALLOWED_ONSETS = {
    # Liquid clusters
    "pr", "pl", "br", "bl", "tr", "dr", "kr", "kl", "ɡr", "ɡl", "fr", "fl",
    # Palatalized onsets (Japanese Yōon / English)
    "kj", "ɡj", "sj", "zj", "tj", "dj", "nj", "hj", "bj", "pj", "mj", "ɾj", "rj",
    "tɕ", "dʑ", "ɕ", "ɸ", "ts",
    # Sibilant clusters
    "st", "sp", "sk", "str", "spr", "skr",
}


def is_ipa_vowel(phone: str) -> bool:
    """Return True if the given phoneme token represents a vowel nucleus."""
    if not phone or not isinstance(phone, str):
        return False
    clean = phone.strip().rstrip("ː:").replace("̃", "")
    if clean in _IPA_DIPHTHONGS:
        return True
    if clean in _IPA_VOWELS:
        return True
    # Check first character if compound
    if len(clean) > 0 and clean[0] in _IPA_VOWELS:
        return True
    return False


def _is_glide(phone: str) -> bool:
    """Check if phoneme is a semivowel glide (j, w, ɥ, ɰ)."""
    return phone in ("j", "w", "ɥ", "ɰ")


def _is_diphthong_sequence(v1: str, v2: str) -> bool:
    """Check if two consecutive vowels naturally form a diphthong."""
    combo = f"{v1}{v2}".rstrip("ː:")
    if combo in _IPA_DIPHTHONGS:
        return True
    # Common falling/rising diphthongs
    if v1 in ("a", "e", "o") and v2 in ("i", "u", "ɪ", "ʊ"):
        return True
    if v1 in ("i", "u", "ɪ", "ʊ") and v2 in ("a", "e", "o"):
        return True
    return False


PhoneTuple = Tuple[str, float, float, float]  # (phone, start, end, score)


def group_phonemes_into_syllables(
    phones: Sequence[Union[PhoneTuple, dict]],
) -> list[list[PhoneTuple]]:
    """Group aligned phonemes into syllables by vowel nucleus (Maximum Onset Principle)."""
    if not phones:
        return []

    # Normalize to tuples (phone, start, end, score)
    norm: list[PhoneTuple] = []
    for p in phones:
        if isinstance(p, dict):
            norm.append((
                str(p.get("phone") or p.get("text", "")),
                float(p.get("start", 0.0)),
                float(p.get("end", 0.0)),
                float(p.get("score", 1.0)),
            ))
        else:
            norm.append((str(p[0]), float(p[1]), float(p[2]), float(p[3])))

    # Find nucleus vowel indices (merging adjacent diphthongs)
    nuclei: list[list[int]] = []
    i = 0
    while i < len(norm):
        phone = norm[i][0]
        if is_ipa_vowel(phone):
            nucleus = [i]
            # Check for diphthong continuation
            if i + 1 < len(norm) and is_ipa_vowel(norm[i + 1][0]):
                if _is_diphthong_sequence(phone, norm[i + 1][0]):
                    nucleus.append(i + 1)
                    i += 1
            nuclei.append(nucleus)
        i += 1

    # If 0 or 1 nucleus: entire phoneme sequence is 1 syllable
    if len(nuclei) <= 1:
        return [norm]

    # Partition phonemes across nuclei using Maximum Onset Principle (MOP)
    syllable_slices: list[list[PhoneTuple]] = []
    for k in range(len(nuclei)):
        if k == 0:
            start_idx = 0
        else:
            # Intervening consonants between previous nucleus end and current nucleus start
            prev_nucleus_end = nuclei[k - 1][-1]
            curr_nucleus_start = nuclei[k][0]
            intervening = list(range(prev_nucleus_end + 1, curr_nucleus_start))

            if not intervening:
                start_idx = curr_nucleus_start
            elif len(intervening) == 1:
                # V-CV: consonant goes to next onset
                start_idx = intervening[0]
            elif len(intervening) == 2:
                c1_idx, c2_idx = intervening[0], intervening[1]
                cluster = norm[c1_idx][0] + norm[c2_idx][0]
                if cluster in _ALLOWED_ONSETS:
                    start_idx = c1_idx
                else:
                    start_idx = c2_idx
            else:
                # 3+ consonants: first goes to coda, rest to onset
                start_idx = intervening[1]

        if k < len(nuclei) - 1:
            next_prev_end = nuclei[k][-1]
            next_curr_start = nuclei[k + 1][0]
            next_intervening = list(range(next_prev_end + 1, next_curr_start))
            if not next_intervening:
                end_idx = next_prev_end + 1
            elif len(next_intervening) == 1:
                end_idx = next_intervening[0]
            elif len(next_intervening) == 2:
                c1_idx, c2_idx = next_intervening[0], next_intervening[1]
                cluster = norm[c1_idx][0] + norm[c2_idx][0]
                if cluster in _ALLOWED_ONSETS:
                    end_idx = c1_idx
                else:
                    end_idx = c2_idx
            else:
                end_idx = next_intervening[1]
        else:
            end_idx = len(norm)

        syllable_slices.append(norm[start_idx:end_idx])

    return syllable_slices


def _partition_romaji_word(word: str, target_count: int) -> list[str]:
    """Tokenize a Romaji word into morae matching target syllable count."""
    # Common Romaji mora patterns
    mora_regex = re.compile(
        r"(?:[kK][kK]|[sS][sS]|[tT][tT]|[pP][pP])?"  # Optional gemination
        r"(?:[kKsStTcCfFhHmMnyYrwWɡgGzZjdDbBpP][yYhH]?)?"  # Onset
        r"[aAiIuUeEoOāīūēōâîûêô]+"  # Vowel(s)
        r"|[nN](?![aAiIuUeEoOāīūēōâîûêô])",  # Syllabic nasal
        re.IGNORECASE,
    )
    tokens = mora_regex.findall(word)
    if not tokens or "".join(tokens) != word:
        return _proportional_partition(word, target_count)

    if len(tokens) == target_count:
        return tokens

    # If extracted morae count differs from target, merge adjacent
    if len(tokens) > target_count:
        # Merge trailing morae into prior
        res = tokens[:target_count]
        res[-1] += "".join(tokens[target_count:])
        return res

    return _proportional_partition(word, target_count)


def _partition_spanish_word(word: str, target_count: int) -> list[str]:
    """Syllabify a Spanish word using orthographic rules."""
    # Vowels in Spanish
    vowels = "aeiouáéíóúüAEIOUÁÉÍÓÚÜ"
    # Find vowel cluster intervals
    v_intervals = [m.span() for m in re.finditer(f"[{vowels}]+", word)]
    if not v_intervals:
        return _proportional_partition(word, target_count)

    if len(v_intervals) == 1 or target_count <= 1:
        return [word]

    # Split consonants between vowel clusters
    parts: list[str] = []
    prev_boundary = 0
    inseparable = {
        "pr", "pl", "br", "bl", "fr", "fl", "tr", "dr", "cr", "cl",
        "gr", "gl", "ch", "ll", "rr", "th", "sh", "ph", "wh",
    }

    for k in range(len(v_intervals) - 1):
        v1_end = v_intervals[k][1]
        v2_start = v_intervals[k + 1][0]
        consonants = word[v1_end:v2_start]

        if not consonants:
            boundary = v1_end
        elif len(consonants) == 1:
            boundary = v1_end
        elif len(consonants) == 2:
            if consonants.lower() in inseparable:
                boundary = v1_end
            else:
                boundary = v1_end + 1
        else:
            if consonants[-2:].lower() in inseparable:
                boundary = v2_start - 2
            else:
                boundary = v1_end + 1

        parts.append(word[prev_boundary:boundary])
        prev_boundary = boundary

    parts.append(word[prev_boundary:])

    if len(parts) == target_count:
        return parts

    if len(parts) > target_count:
        merged = parts[:target_count]
        merged[-1] += "".join(parts[target_count:])
        return merged

    return _proportional_partition(word, target_count)


def _proportional_partition(word: str, target_count: int) -> list[str]:
    """Evenly divide letters into target_count parts, preserving display text."""
    if target_count <= 1 or len(word) <= 1:
        return [word]

    target_count = min(target_count, len(word))
    chars_per_part = len(word) / target_count
    parts = []
    last_idx = 0
    for i in range(target_count):
        next_idx = len(word) if i == target_count - 1 else int(round((i + 1) * chars_per_part))
        next_idx = max(last_idx + 1, min(next_idx, len(word) - (target_count - i - 1)))
        parts.append(word[last_idx:next_idx])
        last_idx = next_idx
    return parts


def partition_word_text(
    word_text: str,
    target_count: int,
    language: str = "auto",
) -> list[str]:
    """Partition word_text into target_count syllable substrings.

    Guarantees:
    - len(result) == target_count
    - "".join(result) == word_text
    - every substring is nonempty (when len(word_text) >= target_count)
    """
    if target_count <= 1 or not word_text:
        return [word_text]

    lang = (language or "auto").strip().lower()
    if lang in ("ja", "jp", "japanese"):
        parts = _partition_romaji_word(word_text, target_count)
    elif lang in ("es", "spanish", "es-es", "es-la"):
        parts = _partition_spanish_word(word_text, target_count)
    else:
        # Try Spanish/Latin rule first as it handles general Romance/phonetic vowels
        parts = _partition_spanish_word(word_text, target_count)
        if len(parts) != target_count:
            parts = _proportional_partition(word_text, target_count)

    # Invariant safety belt
    if len(parts) != target_count or "".join(parts) != word_text:
        parts = _proportional_partition(word_text, target_count)

    return parts


def syllabify_phonemes(
    phonemes: Sequence[Union[PhoneTuple, str]],
) -> list[list[str]]:
    """Group phonemes into syllable clusters and return lists of phone strings."""
    if not phonemes:
        return []
    tuples: list[PhoneTuple] = []
    for i, p in enumerate(phonemes):
        if isinstance(p, str):
            tuples.append((p, float(i), float(i + 1), 1.0))
        else:
            tuples.append(p)
    groups = group_phonemes_into_syllables(tuples)
    return [[p[0] for p in group] for group in groups]


def syllabify_word(
    word_text: str,
    aligned_phonemes: Sequence[Union[PhoneTuple, dict]],
    word_start: float,
    word_end: float,
    language: str = "auto",
) -> list[SyllableTiming]:
    """Convert aligned phonemes and word bounds into contiguous SyllableTiming objects.

    Guarantees:
    - Sum of syllable durations == (word_end - word_start).
    - "".join(s.text for s in syllables) == word_text.
    - Syllables are monotonic and strictly contiguous.
    """
    if not word_text:
        return []

    word_duration = max(0.0, word_end - word_start)

    # 1. Group phonemes into syllables
    groups = group_phonemes_into_syllables(aligned_phonemes)
    num_syllables = max(1, len(groups))

    # 2. Partition display text into matching syllable strings
    text_parts = partition_word_text(word_text, num_syllables, language=language)
    num_syllables = len(text_parts)

    if num_syllables == 1 or word_duration <= 0.0:
        avg_score = (
            sum(float(p[3] if not isinstance(p, dict) else p.get("score", 1.0)) for p in aligned_phonemes)
            / len(aligned_phonemes)
            if aligned_phonemes
            else None
        )
        return [
            SyllableTiming(
                text=word_text,
                start_time=word_start,
                end_time=word_end,
                score=avg_score,
            )
        ]

    # 3. Calculate internal syllable boundary timestamps
    raw_boundaries: list[float] = []
    for k in range(len(groups) - 1):
        prev_group = groups[k]
        next_group = groups[k + 1]
        prev_end = prev_group[-1][2]
        next_start = next_group[0][1]
        midpoint = (prev_end + next_start) / 2.0
        raw_boundaries.append(midpoint)

    # If text parts and groups count mismatch, interpolate boundaries
    while len(raw_boundaries) < num_syllables - 1:
        step = word_duration / num_syllables
        raw_boundaries.append(word_start + (len(raw_boundaries) + 1) * step)
    raw_boundaries = raw_boundaries[: num_syllables - 1]

    # Enforce strictly clamped, monotonic boundaries within [word_start, word_end]
    clamped_boundaries: list[float] = []
    last_bound = word_start
    min_step = 0.01  # At least 10ms per syllable if possible
    for idx, b in enumerate(raw_boundaries):
        remaining_slots = num_syllables - 1 - idx
        max_allowed = word_end - remaining_slots * min_step
        min_allowed = last_bound + min_step
        if min_allowed > max_allowed:
            # Fall back to proportional spacing
            bound = word_start + ((idx + 1) / num_syllables) * word_duration
        else:
            bound = max(min_allowed, min(b, max_allowed))
        clamped_boundaries.append(bound)
        last_bound = bound

    # 4. Construct SyllableTiming objects
    syllables: list[SyllableTiming] = []
    prev_time = word_start
    for i, part in enumerate(text_parts):
        curr_end = word_end if i == num_syllables - 1 else clamped_boundaries[i]
        # Calculate syllable score
        group = groups[i] if i < len(groups) else []
        score = (
            sum(p[3] for p in group) / len(group)
            if group
            else None
        )
        syllables.append(
            SyllableTiming(
                text=part,
                start_time=prev_time,
                end_time=curr_end,
                score=score,
            )
        )
        prev_time = curr_end

    return syllables
