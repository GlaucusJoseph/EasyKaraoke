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


def parse_lyrics_with_preserved_timings(
    text: str, previous_model: LyricsModel
) -> LyricsModel:
    """
    Parse lyrics text into a LyricsModel, preserving timings from previous blocks.

    This function is useful when the user edits the lyrics text but you want to
    keep the timing information they've already set up for blocks that still exist.

    Args:
        text: The new lyrics text to parse
        previous_model: The previous LyricsModel with existing timing information

    Returns:
        LyricsModel containing new blocks with preserved timings where possible

    Algorithm:
        1. Parse new text into blocks
        2. For each new block, search for a matching block in previous_model by text
        3. If found, copy the timing information (start_time, end_time)
        4. If not found, leave timings at default (0.0)
    """
    # Parse new text into blocks
    new_model = LyricsModel()
    block_texts = parse_lyrics_to_blocks(text)

    # Get previous blocks for comparison
    previous_blocks = previous_model.get_blocks()

    # Create a mapping of text -> block for quick lookup
    # We use a list because multiple blocks can have the same text
    text_to_blocks: dict[str, List] = {}
    for prev_block in previous_blocks:
        normalized_text = prev_block.text.strip()
        if normalized_text not in text_to_blocks:
            text_to_blocks[normalized_text] = []
        text_to_blocks[normalized_text].append(prev_block)

    # Track which previous blocks we've already matched
    # to avoid reusing the same timing for multiple new blocks
    matched_block_ids = set()

    # Create new blocks with preserved timings
    for block_text in block_texts:
        normalized_text = block_text.strip()

        # Try to find a matching previous block
        start_time = 0.0
        end_time = 0.0
        group = None
        styles = {}
        style_mode = "global"

        if normalized_text in text_to_blocks:
            # Find first unmatched block with this text
            for prev_block in text_to_blocks[normalized_text]:
                if prev_block.id not in matched_block_ids:
                    # Found a match! Copy timing info
                    start_time = prev_block.start_time
                    end_time = prev_block.end_time
                    group = prev_block.group
                    styles = prev_block.styles.copy()
                    style_mode = getattr(prev_block, "style_mode", "global")
                    matched_block_ids.add(prev_block.id)
                    break

        # Add block with preserved or default timings
        new_model.add_block(
            text=block_text,
            start_time=start_time,
            end_time=end_time,
            group=group,
            styles=styles,
            style_mode=style_mode,
        )

    return new_model
