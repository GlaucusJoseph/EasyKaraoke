"""Parser for lyrics text into blocks and models.

Este módulo se encarga de:
- Partir el texto completo de la letra en bloques (separados por líneas en blanco).
- Construir un `LyricsModel` con `LyricBlock`s.
- Volver a parsear el texto preservando, en lo posible, los tiempos de bloques
  y de palabras ya sincronizados.
"""

import difflib
import re
from copy import deepcopy
from typing import List, Optional, Tuple

from src.core.dual_lyrics import split_dual_blocks_with_readings
from src.models import LyricBlock, LyricsModel, WordTiming


def _normalize_text_for_comparison(text: str) -> str:
    """
    Normalize text for comparison by converting all whitespace (spaces, tabs, newlines)
    to single spaces and stripping leading/trailing whitespace.

    This allows blocks with the same words but different whitespace formatting
    (e.g., different line breaks) to be considered equal for synchronization purposes.

    Args:
        text: Text to normalize

    Returns:
        Normalized text with all whitespace converted to single spaces
    """
    # Replace all whitespace characters (spaces, tabs, newlines) with single space
    normalized = re.sub(r"\s+", " ", text)
    # Strip leading and trailing whitespace
    return normalized.strip()


def parse_lyrics_to_blocks(text: str) -> List[str]:
    """
    Parse lyrics text into blocks separated by empty lines (double newline).

    Args:
        text: The lyrics text to parse

    Returns:
        List of block texts (each block is a string, may contain newlines)

    Example:
        Input:
            "Hola, como estas?
            Mi amor, mi vida.

            Tengo hambre."

        Output:
            ["Hola, como estas?\\nMi amor, mi vida.", "Tengo hambre."]
    """
    if not text or not text.strip():
        return []

    # Normalize line endings
    normalized_text = text.replace("\r\n", "\n").replace("\r", "\n")

    blocks: List[str] = []
    current_block_lines: List[str] = []

    for line in normalized_text.split("\n"):
        # Empty line = separator between blocks
        if not line.strip():
            if current_block_lines:
                block_text = "\n".join(current_block_lines).strip()
                if block_text:
                    blocks.append(block_text)
                current_block_lines = []
        else:
            current_block_lines.append(line)

    # Last block (if any)
    if current_block_lines:
        block_text = "\n".join(current_block_lines).strip()
        if block_text:
            blocks.append(block_text)

    return blocks


def parse_lyrics_to_model(text: str) -> LyricsModel:
    """
    Parse lyrics text into a LyricsModel with LyricBlock objects.

    Args:
        text: The lyrics text to parse

    Returns:
        LyricsModel containing all parsed blocks
    """
    model = LyricsModel()

    # Japanese/romaji pairs: romaji is the block text, Japanese the alt text.
    for block_text, alt_text, reading in split_dual_blocks_with_readings(
        parse_lyrics_to_blocks(text)
    ):
        model.add_block(text=block_text, alt_text=alt_text, reading_text=reading)

    return model


def _add_preserved_block(
    model: LyricsModel, text: str, prev_block: LyricBlock, alt_text=None
) -> LyricBlock:
    """Add ``text`` keeping timings, word timings and appearance of ``prev_block``."""
    new_block = model.add_block(
        text=text,
        start_time=prev_block.start_time,
        end_time=prev_block.end_time,
        group=prev_block.group,
        styles=deepcopy(prev_block.styles),
        style_mode=prev_block.style_mode,
        timing_source=prev_block.timing_source,
        anchor=prev_block.anchor,
        slot=prev_block.slot,
        alt_text=alt_text,
    )
    new_block.word_timings = list(prev_block.word_timings)
    return new_block


def _word_key(word: str) -> str:
    """Comparison key for a word: case and punctuation do not matter."""
    return re.sub(r"[\W_]+", "", word.casefold()) or word


def _remap_by_words(
    old_blocks: List[LyricBlock], new_texts: List[str]
) -> List[Tuple[Optional[LyricBlock], Optional[dict]]]:
    """Carry word timings across a region where phrases were split or merged.

    Returns, per new block, ``(owner, timed)``: ``owner`` is the old block its
    first matched word came from (for appearance), ``timed`` the inherited
    timing or ``None`` when any word is new, changed or was never timed.
    """
    old_keys: List[str] = []
    old_refs: List[Tuple[LyricBlock, int, int, Optional[WordTiming], str]] = []
    for block in old_blocks:
        words = block.get_words()
        timed = block.is_positioned() and len(block.word_timings) == len(words)
        for index, word in enumerate(words):
            old_keys.append(_word_key(word))
            timing = block.word_timings[index] if timed else None
            old_refs.append((block, index, len(words), timing, word))

    new_words = [re.findall(r"\S+", text) for text in new_texts]
    new_keys = [_word_key(word) for words in new_words for word in words]
    matched: List[Optional[tuple]] = [None] * len(new_keys)
    matcher = difflib.SequenceMatcher(a=old_keys, b=new_keys, autojunk=False)
    for tag, a0, a1, b0, _ in matcher.get_opcodes():
        if tag == "equal":
            for off in range(a1 - a0):
                matched[b0 + off] = old_refs[a0 + off]

    results: List[Tuple[Optional[LyricBlock], Optional[dict]]] = []
    position = 0
    for words in new_words:
        refs = matched[position : position + len(words)]
        position += len(words)
        owner = next((ref[0] for ref in refs if ref is not None), None)
        if not words or any(ref is None or ref[3] is None for ref in refs):
            results.append((owner, None))
            continue
        timings = [
            WordTiming(
                word=word,
                start_time=ref[3].start_time,
                end_time=ref[3].end_time,
                score=ref[3].score,
                syllables=ref[3].syllables if word == ref[4] else None,
            )
            for word, ref in zip(words, refs)
        ]
        first, last = refs[0], refs[-1]
        # Keep the original block edges (lead-in / tail) where they still apply.
        start = first[0].start_time if first[1] == 0 else timings[0].start_time
        end = last[0].end_time if last[1] == last[2] - 1 else timings[-1].end_time
        ordered = all(b.start_time >= a.start_time for a, b in zip(timings, timings[1:]))
        if end <= start or not ordered:
            results.append((owner, None))
            continue
        results.append(
            (
                first[0],
                {
                    "word_timings": timings,
                    "start": start,
                    "end": end,
                    "timing_source": first[0].timing_source,
                    # An anchor stays only on the piece that still starts it.
                    "anchor": bool(first[0].anchor and first[1] == 0),
                },
            )
        )
    return results


def _add_remapped_block(
    model: LyricsModel, text: str, owner: LyricBlock, timed: dict, alt_text=None
) -> LyricBlock:
    """Add a split/merged phrase with the word timings it inherited."""
    new_block = model.add_block(
        text=text,
        start_time=timed["start"],
        end_time=timed["end"],
        group=owner.group,
        styles=deepcopy(owner.styles),
        style_mode=owner.style_mode,
        timing_source=timed["timing_source"],
        anchor=timed["anchor"],
        slot=owner.slot,
        alt_text=alt_text,
    )
    new_block.word_timings = list(timed["word_timings"])
    return new_block


def parse_lyrics_with_preserved_timings(
    text: str, previous_model: LyricsModel
) -> LyricsModel:
    """
    Parse lyrics text into a LyricsModel, preserving timings from previous blocks.

    Uso típico:
        - El usuario edita la letra en el editor.
        - Queremos volver a generar los bloques, pero conservando los tiempos
          de los bloques que no han cambiado.

    Enfoque nuevo:
        - Se hace un diff por bloques entre texto viejo y nuevo usando
          `difflib.SequenceMatcher`.
        - Solo las regiones que realmente cambian pierden tiempos.
        - Bloques cuyo texto se mantiene igual preservan:
            - `start_time`, `end_time`
            - `group`, `styles`, `style_mode`, `slot`
            - `word_timings` (sincronización palabra por palabra)
        - Un bloque editado en su lugar (misma cantidad de bloques en la región)
          pierde tiempos pero conserva grupo, slot y estilos.
    """
    new_model = LyricsModel()
    # Romaji (primary) texts drive the diff; the Japanese alt text of a block
    # always comes from the new lyrics (editing it never loses timings).
    full_split = split_dual_blocks_with_readings(parse_lyrics_to_blocks(text))
    split = [(primary, alt) for primary, alt, _ in full_split]
    new_block_texts = [primary for primary, _ in split]
    new_alt_texts = [alt for _, alt in split]
    new_readings = [reading for _, _, reading in full_split]

    previous_blocks = previous_model.get_blocks()
    previous_texts = [b.text for b in previous_blocks]

    # Sin bloques previos: parseo simple
    if not previous_blocks:
        for block_text, alt_text, reading in full_split:
            new_model.add_block(text=block_text, alt_text=alt_text, reading_text=reading)
        return new_model

    # Diff por bloques (secuencia de textos de bloque)
    matcher = difflib.SequenceMatcher(
        a=previous_texts,
        b=new_block_texts,
        autojunk=False,
    )

    for tag, i1, i2, j1, j2 in matcher.get_opcodes():
        if tag == "equal":
            # Bloques idénticos -> copiamos tiempos, estilos y word_timings
            for old_idx, new_idx in zip(range(i1, i2), range(j1, j2)):
                prev_block: LyricBlock = previous_blocks[old_idx]
                _add_preserved_block(
                    new_model,
                    new_block_texts[new_idx],
                    prev_block,
                    new_alt_texts[new_idx],
                )

        elif tag == "replace":
            # Región donde el texto de bloques cambia.
            old_count = i2 - i1
            new_count = j2 - j1
            # Palabra a palabra: separar o unir frases no cambia las palabras,
            # así que cada bloque nuevo puede heredar los tiempos de sus palabras.
            remapped = _remap_by_words(
                previous_blocks[i1:i2], new_block_texts[j1:j2]
            )

            for offset in range(new_count):
                new_idx = j1 + offset
                new_text = new_block_texts[new_idx]
                alt_text = new_alt_texts[new_idx]
                owner, timed = remapped[offset]

                # Misma cantidad de bloques: alineamos por posición.
                prev_block = previous_blocks[i1 + offset] if old_count == new_count else None

                # Compare normalized text (ignores differences in whitespace/newlines)
                if prev_block is not None and _normalize_text_for_comparison(
                    new_text
                ) == _normalize_text_for_comparison(prev_block.text):
                    # Texto igual (quizá con espacios/saltos de línea distintos) -> preservamos todo
                    _add_preserved_block(new_model, new_text, prev_block, alt_text)
                elif timed is not None:
                    # Frase separada/unida con las mismas palabras -> tiempos heredados
                    _add_remapped_block(new_model, new_text, owner, timed, alt_text)
                else:
                    # Texto realmente distinto -> resincronizar, pero el
                    # bloque sigue siendo "el mismo": conserva su aspecto.
                    appearance = prev_block or owner
                    if appearance is None:
                        new_model.add_block(text=new_text, alt_text=alt_text)
                        continue
                    new_model.add_block(
                        text=new_text,
                        group=appearance.group,
                        styles=deepcopy(appearance.styles),
                        style_mode=appearance.style_mode,
                        slot=appearance.slot,
                        alt_text=alt_text,
                    )

        elif tag == "insert":
            # Bloques nuevos sin contraparte previa -> sin tiempos
            for new_idx in range(j1, j2):
                new_model.add_block(
                    text=new_block_texts[new_idx], alt_text=new_alt_texts[new_idx]
                )

        elif tag == "delete":
            # Bloques antiguos eliminados -> no se agregan al modelo nuevo
            continue

    # One block per new block text, in order: the kana readings (triplets)
    # always come from the new lyrics, like the Japanese alt text.
    blocks = new_model.get_blocks()
    if len(blocks) == len(new_readings):
        for block, reading in zip(blocks, new_readings):
            block.reading_text = reading
    return new_model
