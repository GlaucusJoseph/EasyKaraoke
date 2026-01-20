"""Parser for lyrics text into blocks."""

from typing import List

from src.models import LyricsModel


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
            ["Hola, como estas?\nMi amor, mi vida.", "Tengo hambre."]
    """
    if not text or not text.strip():
        return []

    # Split by double newline (empty lines)
    # First, normalize different line ending formats
    normalized_text = text.replace("\r\n", "\n").replace("\r", "\n")

    # Split by double newline (one or more empty lines)
    # Using split with '\n\n' and then filtering empty strings
    blocks = []
    current_block_lines = []

    for line in normalized_text.split("\n"):
        # If we encounter an empty line and we have content, it's a block separator
        if not line.strip():
            if current_block_lines:
                # Join the accumulated lines into a block
                block_text = "\n".join(current_block_lines).strip()
                if block_text:  # Only add non-empty blocks
                    blocks.append(block_text)
                current_block_lines = []
        else:
            current_block_lines.append(line)

    # Add the last block if there's any content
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
