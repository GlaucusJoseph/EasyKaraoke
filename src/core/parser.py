"""Parser for lyrics text into blocks and models.

Este módulo se encarga de:
- Partir el texto completo de la letra en bloques (separados por líneas en blanco).
- Construir un `LyricsModel` con `LyricBlock`s.
- Volver a parsear el texto preservando, en lo posible, los tiempos de bloques
  y de palabras ya sincronizados.
"""

import difflib
import re
from typing import List

from src.models import LyricBlock, LyricsModel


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
    block_texts = parse_lyrics_to_blocks(text)

    for block_text in block_texts:
        model.add_block(text=block_text)

    return model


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
            - `group`, `styles`, `style_mode`
            - `word_timings` (sincronización palabra por palabra)
    """
    new_model = LyricsModel()
    new_block_texts = parse_lyrics_to_blocks(text)

    previous_blocks = previous_model.get_blocks()
    previous_texts = [b.text for b in previous_blocks]

    # Sin bloques previos: parseo simple
    if not previous_blocks:
        for block_text in new_block_texts:
            new_model.add_block(text=block_text)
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
                new_block = new_model.add_block(
                    text=new_block_texts[new_idx],
                    start_time=prev_block.start_time,
                    end_time=prev_block.end_time,
                    group=prev_block.group,
                    styles=prev_block.styles.copy(),
                    style_mode=getattr(prev_block, "style_mode", "global"),
                    timing_source=getattr(prev_block, "timing_source", "none"),
                    anchor=getattr(prev_block, "anchor", False),
                )
                # También preservamos la sincronización palabra por palabra
                new_block.word_timings = [wt for wt in prev_block.word_timings]

        elif tag == "replace":
            # Región donde el texto de bloques cambia.
            old_count = i2 - i1
            new_count = j2 - j1

            if old_count == new_count:
                # Misma cantidad de bloques: alineamos por posición.
                for offset in range(old_count):
                    old_idx = i1 + offset
                    new_idx = j1 + offset
                    prev_block = previous_blocks[old_idx]
                    new_text = new_block_texts[new_idx]

                    # Compare normalized text (ignores differences in whitespace/newlines)
                    if _normalize_text_for_comparison(
                        new_text
                    ) == _normalize_text_for_comparison(prev_block.text):
                        # Texto igual (quizá con espacios/saltos de línea distintos) -> preservamos todo
                        new_block = new_model.add_block(
                            text=new_text,
                            start_time=prev_block.start_time,
                            end_time=prev_block.end_time,
                            group=prev_block.group,
                            styles=prev_block.styles.copy(),
                            style_mode=getattr(prev_block, "style_mode", "global"),
                            timing_source=getattr(prev_block, "timing_source", "none"),
                            anchor=getattr(prev_block, "anchor", False),
                        )
                        new_block.word_timings = [wt for wt in prev_block.word_timings]
                    else:
                        # Texto realmente distinto -> este bloque debe resincronizarse
                        new_model.add_block(text=new_text)
            else:
                # Distinto número de bloques (insertar/dividir/eliminar).
                # Todos los nuevos bloques de esta región se consideran nuevos (sin tiempos),
                # pero los bloques fuera de la región mantienen sus timings gracias al diff.
                for new_idx in range(j1, j2):
                    new_model.add_block(text=new_block_texts[new_idx])

        elif tag == "insert":
            # Bloques nuevos sin contraparte previa -> sin tiempos
            for new_idx in range(j1, j2):
                new_model.add_block(text=new_block_texts[new_idx])

        elif tag == "delete":
            # Bloques antiguos eliminados -> no se agregan al modelo nuevo
            continue

    return new_model
