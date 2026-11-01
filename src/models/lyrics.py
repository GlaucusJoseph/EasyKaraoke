"""Lyrics-related data models."""

import re
from copy import deepcopy
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Sequence

from src.utils.layout import (
    DEFAULT_LAYOUT,
    normalize_layout,
    normalize_slot,
    slot_y_percent,
)
from src.utils.style_utils import deep_merge, normalize_position


@dataclass
class SyllableTiming:
    """Represents timing information for a single syllable within a word."""

    text: str
    start_time: float
    end_time: float
    score: Optional[float] = None

    def duration(self) -> float:
        """Get the duration of the syllable in seconds."""
        return max(0.0, self.end_time - self.start_time)

    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary for serialization."""
        data: Dict[str, Any] = {
            "text": self.text,
            "start_time": self.start_time,
            "end_time": self.end_time,
        }
        if self.score is not None:
            data["score"] = self.score
        return data

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "SyllableTiming":
        """Create from dictionary."""
        score = data.get("score")
        return cls(
            text=str(data.get("text", "")),
            start_time=float(data.get("start_time", 0.0)),
            end_time=float(data.get("end_time", 0.0)),
            score=float(score) if score is not None else None,
        )


@dataclass
class WordTiming:
    """Represents timing information for a single word."""

    word: str
    start_time: float
    end_time: float
    # Optional CTC confidence; absent for legacy/manual timings.
    score: Optional[float] = None
    syllables: Optional[List[SyllableTiming]] = None

    def duration(self) -> float:
        """Get the duration of the word in seconds."""
        return max(0.0, self.end_time - self.start_time)

    def to_dict(self) -> Dict:
        """Convert to dictionary for serialization."""
        data: Dict[str, Any] = {
            "word": self.word,
            "start_time": self.start_time,
            "end_time": self.end_time,
        }
        if self.score is not None:
            data["score"] = self.score
        if self.syllables is not None:
            data["syllables"] = [s.to_dict() for s in self.syllables]
        return data

    @classmethod
    def from_dict(cls, data: Dict) -> "WordTiming":
        """Create from dictionary."""
        score = data.get("score")
        syllables_data = data.get("syllables")
        syllables = (
            [SyllableTiming.from_dict(s) for s in syllables_data]
            if syllables_data is not None
            else None
        )
        return cls(
            word=data.get("word", ""),
            start_time=data.get("start_time", 0.0),
            end_time=data.get("end_time", 0.0),
            score=float(score) if score is not None else None,
            syllables=syllables,
        )


@dataclass
class LyricBlock:
    """Represents a single block of lyrics with timing and styling information."""

    id: int
    text: str
    start_time: float = 0.0
    end_time: float = 0.0
    group: Optional[str] = None
    # Sparse appearance overrides on top of global + group styles.
    styles: Dict = field(default_factory=dict)
    # Legacy field, kept for project.json compatibility. Style resolution no
    # longer depends on it (see LyricsModel.resolve_block_styles).
    style_mode: str = "global"
    # Screen slot ("upper" / "lower"); None = layout default slot.
    slot: Optional[str] = None
    # Word-level timings
    word_timings: List[WordTiming] = field(default_factory=list)
    # Timing provenance and explicit A+ anchor marker.
    timing_source: str = "none"
    anchor: bool = False
    # Alternate display text (Japanese script paired with the romaji in
    # ``text``). Display only: timings always follow ``text``.
    alt_text: Optional[str] = None
    # Kana reading of ``alt_text`` written by the user (Japanese / hiragana /
    # romaji lyrics), one line per alt line ("" where none was given). Only
    # used to spell the furigana; timing still follows ``text``.
    reading_text: Optional[str] = None

    def to_dict(self) -> Dict:
        """Convert block to dictionary for serialization."""
        data = {
            "id": self.id,
            "text": self.text,
            "start_time": self.start_time,
            "end_time": self.end_time,
            "group": self.group,
            "styles": self.styles,
            "style_mode": self.style_mode,
            "slot": self.slot,
            "word_timings": [wt.to_dict() for wt in self.word_timings],
            "timing_source": self.timing_source,
            "anchor": self.anchor,
        }
        if self.alt_text:
            data["alt_text"] = self.alt_text
        if self.reading_text:
            data["reading_text"] = self.reading_text
        return data

    @classmethod
    def from_dict(cls, data: Dict) -> "LyricBlock":
        """Create block from dictionary."""
        word_timings_data = data.get("word_timings", [])
        word_timings = [WordTiming.from_dict(wt) for wt in word_timings_data]
        start_time = data.get("start_time", 0.0)
        end_time = data.get("end_time", 0.0)
        is_positioned = start_time >= 0.0 and end_time > start_time
        timing_source = data.get(
            "timing_source",
            "unknown" if is_positioned else "none",
        )

        block = cls(
            id=data.get("id", 0),
            text=data.get("text", ""),
            start_time=start_time,
            end_time=end_time,
            group=data.get("group"),
            styles=data.get("styles", {}),
            style_mode=data.get("style_mode", "global"),
            slot=normalize_slot(data.get("slot")),
            word_timings=word_timings,
            timing_source=timing_source,
            anchor=bool(data.get("anchor", False)),
            alt_text=data.get("alt_text") or None,
            reading_text=data.get("reading_text") or None,
        )
        block.mark_timing_source(timing_source)
        return block

    def duration(self) -> float:
        """Get the duration of the block in seconds."""
        return max(0.0, self.end_time - self.start_time)

    def is_positioned(self) -> bool:
        """Check if the block has been positioned in time (has valid start/end times)."""
        return self.start_time >= 0.0 and self.end_time > self.start_time

    def mark_timing_source(self, source: str) -> None:
        """Set provenance, forcing ``none`` when the block is not positioned."""
        self.timing_source = source if self.is_positioned() else "none"

    def has_word_timings(self) -> bool:
        """Check if block has word-level timings."""
        return len(self.word_timings) > 0

    def get_words(self) -> List[str]:
        """Extract words from block text.

        IMPORTANTE: Este método debe extraer palabras de la misma manera que
        se mostrarán en el video. Usa regex para encontrar secuencias de
        caracteres no-espacio (\\S+), lo que preserva la puntuación adjunta
        a las palabras.

        Ejemplo:
            Texto: "¡Hola, mundo!"
            Resultado: ["¡Hola,", "mundo!"]

        Esto es importante porque los timings deben corresponder exactamente
        a cómo se muestran las palabras en pantalla.
        """
        # Split by whitespace, preserving punctuation
        # \S+ encuentra cualquier secuencia de caracteres no-espacio
        # Esto incluye letras, números y puntuación adjunta
        words = re.findall(r"\S+", self.text)
        return words

    def validate_word_timings(self) -> tuple[bool, Optional[str]]:
        """Validate that word timings are usable for karaoke rendering.

        Only rejects timings that would cause rendering errors:
        - Fewer timings than words in the block
        - Words completely out of order (negative sequence)
        - Every word has zero or negative duration

        Whisper naturally produces small overlaps and slight boundary
        mismatches; those are repaired by auto_sync before this is called
        and are not considered errors here.

        Returns:
            Tuple of (is_valid, error_message)
        """
        if not self.word_timings:
            return True, None

        # Count mismatch makes karaoke alignment impossible
        words = re.findall(r"\S+", self.text)
        if len(self.word_timings) != len(words):
            return (
                False,
                f"Word count mismatch: {len(words)} words but "
                f"{len(self.word_timings)} timings",
            )

        # Every word must have a positive duration
        for wt in self.word_timings:
            if wt.start_time >= wt.end_time:
                return False, f"Word '{wt.word}' has zero or negative duration"

        # Words must be in non-decreasing order by start time
        for i in range(len(self.word_timings) - 1):
            if self.word_timings[i + 1].start_time < self.word_timings[i].start_time:
                return False, "Word timings are not in sequential order"

        return True, None


class LyricsModel:
    """Manage lyric blocks and their project-level style configuration.

    Timing provenance and anchor fields are additive serialization fields.
    Legacy project dictionaries receive defaults in ``LyricBlock.from_dict``;
    no project-version migration is required.
    """

    def __init__(self, blocks: Optional[List[LyricBlock]] = None):
        """Initialize the lyrics model with optional initial blocks."""
        from src.utils.style_utils import DEFAULT_GLOBAL_STYLES

        self._blocks: List[LyricBlock] = blocks if blocks else []
        self._next_id = 1
        # Initialize global_styles with defaults to ensure all required fields exist
        self.global_styles: Dict[str, Any] = deepcopy(DEFAULT_GLOBAL_STYLES)
        # Project group configuration, stored as:
        # { "GroupName": { "styles": {..}, "color": "..." } }
        self._groups: Dict[str, Dict[str, Any]] = {}
        # Global color for blocks in global mode
        self._global_color: str = "#4682B4"  # Steel blue (default)
        # Vertical slot positions (see src/utils/layout.py)
        self.layout: Dict[str, int] = dict(DEFAULT_LAYOUT)

    def add_block(
        self,
        text: str,
        start_time: float = 0.0,
        end_time: float = 0.0,
        group: Optional[str] = None,
        styles: Optional[Dict] = None,
        style_mode: str = "global",
        word_timings: Optional[Sequence[WordTiming]] = None,
        timing_source: Optional[str] = None,
        anchor: Optional[bool] = None,
        slot: Optional[str] = None,
        alt_text: Optional[str] = None,
        reading_text: Optional[str] = None,
    ) -> LyricBlock:
        """Add a new block to the model."""
        block = LyricBlock(
            id=self._next_id,
            text=text,
            start_time=start_time,
            end_time=end_time,
            group=group,
            styles=styles or {},
            style_mode=style_mode,
            word_timings=list(word_timings) if word_timings is not None else [],
            timing_source=timing_source or "none",
            anchor=bool(anchor) if anchor is not None else False,
            slot=normalize_slot(slot),
            alt_text=alt_text or None,
            reading_text=reading_text or None,
        )
        block.mark_timing_source(block.timing_source)
        self._blocks.append(block)
        self._next_id += 1
        return block

    def remove_block(self, block_id: int) -> bool:
        """Remove a block by ID. Returns True if block was found and removed."""
        for i, block in enumerate(self._blocks):
            if block.id == block_id:
                self._blocks.pop(i)
                return True
        return False

    def get_block(self, block_id: int) -> Optional[LyricBlock]:
        """Get a block by ID."""
        for block in self._blocks:
            if block.id == block_id:
                return block
        return None

    def update_block(
        self,
        block_id: int,
        text: Optional[str] = None,
        start_time: Optional[float] = None,
        end_time: Optional[float] = None,
        group: Optional[str] = None,
        styles: Optional[Dict] = None,
        style_mode: Optional[str] = None,
        word_timings: Optional[Sequence[WordTiming]] = None,
        timing_source: Optional[str] = None,
        anchor: Optional[bool] = None,
    ) -> bool:
        """Update a block's properties. Returns True if block was found and updated."""
        block = self.get_block(block_id)
        if not block:
            return False

        if text is not None:
            block.text = text
        if start_time is not None:
            block.start_time = start_time
        if end_time is not None:
            block.end_time = end_time
        if group is not None:
            block.group = group
        if styles is not None:
            block.styles = styles
        if style_mode is not None:
            block.style_mode = style_mode
        if word_timings is not None:
            block.word_timings = list(word_timings)
        if timing_source is not None:
            block.mark_timing_source(timing_source)
        elif not block.is_positioned():
            block.timing_source = "none"
        if anchor is not None:
            block.anchor = bool(anchor)

        return True

    def get_blocks(self) -> List[LyricBlock]:
        """Get all blocks."""
        return self._blocks.copy()

    def get_blocks_by_group(self, group: str) -> List[LyricBlock]:
        """Get all blocks that belong to a specific group."""
        return [block for block in self._blocks if block.group == group]

    def get_anchor_blocks(self) -> List[LyricBlock]:
        """Return positioned blocks explicitly marked as anchors in document order."""
        return [
            block
            for block in self._blocks
            if block.is_positioned() and getattr(block, "anchor", False)
        ]

    def clear(self) -> None:
        """Clear all blocks."""
        self._blocks.clear()
        self._next_id = 1

    def count(self) -> int:
        """Get the number of blocks."""
        return len(self._blocks)

    def to_dict_list(self) -> List[Dict]:
        """Convert all blocks to a list of dictionaries for serialization."""
        return [block.to_dict() for block in self._blocks]

    def from_dict_list(self, data: List[Dict]) -> None:
        """Load blocks from a list of dictionaries."""
        self.clear()
        max_id = 0
        for block_data in data:
            block = LyricBlock.from_dict(block_data)
            self._blocks.append(block)
            max_id = max(max_id, block.id)
        self._next_id = max_id + 1

    def clone(self) -> "LyricsModel":
        """Deep-copy blocks and style config for background workers.

        Does not share ``LyricBlock`` instances with the source model.
        """
        clone = LyricsModel()
        clone.from_dict_list(self.to_dict_list())
        clone.global_styles = deepcopy(self.global_styles)
        clone.set_groups(self.get_groups_config())
        clone.set_global_color(self.get_global_color())
        clone.layout = normalize_layout(self.layout)
        return clone

    def clone_for_sync(self) -> "LyricsModel":
        """Snapshot for auto-sync workers (full clone; timings-only was enough,
        but styles copy is cheap and keeps one path)."""
        return self.clone()

    def set_groups(self, groups: Dict[str, Any]) -> None:
        """Set project group configuration (including group styles and colors)."""
        normalized: Dict[str, Dict[str, Any]] = {}
        for name, cfg in (groups or {}).items():
            if isinstance(cfg, dict):
                new_cfg: Dict[str, Any] = deepcopy(cfg)
                styles = new_cfg.get("styles", {})
                new_cfg["styles"] = styles if isinstance(styles, dict) else {}
                # Preserve color if it exists
                if "color" not in new_cfg:
                    new_cfg["color"] = None
                normalized[name] = new_cfg
            else:
                normalized[name] = {"styles": {}, "color": None}
        self._groups = normalized

    def get_groups_config(self) -> Dict[str, Dict[str, Any]]:
        """Get full groups configuration for serialization."""
        return deepcopy(self._groups)

    def ensure_group(self, group_name: str) -> None:
        """Ensure a group exists in the config."""
        if not group_name:
            return
        if group_name not in self._groups or not isinstance(
            self._groups.get(group_name), dict
        ):
            self._groups[group_name] = {"styles": {}, "color": None}
            return

        if "styles" not in self._groups[group_name] or not isinstance(
            self._groups[group_name].get("styles"), dict
        ):
            self._groups[group_name]["styles"] = {}

        # Ensure color exists
        if "color" not in self._groups[group_name]:
            self._groups[group_name]["color"] = None

    def get_group_styles(self, group_name: str) -> Dict[str, Any]:
        """Get the styles dict for a group (always returns a dict)."""
        if not group_name:
            return {}
        cfg = self._groups.get(group_name, {})
        styles = cfg.get("styles", {})
        return styles if isinstance(styles, dict) else {}

    def set_group_styles(self, group_name: str, styles: Dict[str, Any]) -> None:
        """Set the styles dict for a group."""
        if not group_name:
            return
        self.ensure_group(group_name)
        self._groups[group_name]["styles"] = styles if isinstance(styles, dict) else {}

    def rename_group(self, old_name: str, new_name: str) -> bool:
        """Rename a group, keeping its config and block assignments."""
        new_name = (new_name or "").strip()
        if not old_name or not new_name or new_name in self.get_groups():
            return False
        self.ensure_group(old_name)
        self._groups[new_name] = self._groups.pop(old_name)
        for block in self._blocks:
            if block.group == old_name:
                block.group = new_name
        return True

    def delete_group(self, group_name: str) -> int:
        """Remove a group; its blocks become ungrouped. Returns blocks affected."""
        self._groups.pop(group_name, None)
        affected = 0
        for block in self._blocks:
            if block.group == group_name:
                block.group = None
                affected += 1
        return affected

    def has_alt_text(self) -> bool:
        """True when any block carries an alternate (Japanese) display text."""
        return any(block.alt_text for block in self._blocks)

    def get_positioned_blocks(self) -> List[LyricBlock]:
        """Get all blocks that have been positioned in time."""
        return [block for block in self._blocks if block.is_positioned()]

    def get_unpositioned_blocks(self) -> List[LyricBlock]:
        """Get all blocks that haven't been positioned in time yet."""
        return [block for block in self._blocks if not block.is_positioned()]

    def get_groups(self) -> List[str]:
        """Get a list of all unique group names."""
        groups = set(self._groups.keys())
        for block in self._blocks:
            if block.group:
                groups.add(block.group)
        return sorted(groups)

    def resolve_block_styles(self, block: LyricBlock) -> Dict[str, Any]:
        """Resolve the effective appearance of a block.

        Always inherits: defaults → global → group (if the block has one) →
        block overrides (``block.styles``). ``style_mode`` is ignored.
        """
        from src.utils.style_utils import DEFAULT_GLOBAL_STYLES

        return deep_merge(
            DEFAULT_GLOBAL_STYLES,
            self.global_styles,
            self.get_group_styles(block.group) if block.group else {},
            block.styles,
        )

    def has_legacy_position(self, block: LyricBlock) -> bool:
        """True for old projects that stored a per-block position in styles."""
        return block.slot is None and "position" in (block.styles or {})

    def resolve_block_position(self, block: LyricBlock) -> Dict[str, int]:
        """Screen centre of a block as ``{"x", "y"}`` percentages."""
        if self.has_legacy_position(block):
            return normalize_position(block.styles["position"])
        return {"x": 50, "y": slot_y_percent(self.layout, block.slot)}

    def get_group_color(self, group_name: str) -> Optional[str]:
        """Get the color assigned to a group. Generates one if it doesn't exist."""
        if not group_name:
            return None

        self.ensure_group(group_name)
        color = self._groups[group_name].get("color")

        # Generate color if it doesn't exist
        if not color:
            color = self._generate_group_color(group_name)
            self._groups[group_name]["color"] = color

        return color

    def set_group_color(self, group_name: str, color: str) -> None:
        """Set the color for a group."""
        if not group_name:
            return
        self.ensure_group(group_name)
        self._groups[group_name]["color"] = color

    def get_global_color(self) -> str:
        """Get the global color. Returns default if not set."""
        if not hasattr(self, "_global_color") or not self._global_color:
            # Default global color
            self._global_color = "#4682B4"  # Steel blue
        return self._global_color

    def set_global_color(self, color: str) -> None:
        """Set the global color."""
        self._global_color = color

    def _generate_group_color(self, group_name: str) -> str:
        """Generate a deterministic color for a group based on its name."""
        import hashlib

        # Use hash of group name to generate consistent color
        hash_obj = hashlib.md5(group_name.encode())
        hash_int = int(hash_obj.hexdigest()[:8], 16)

        # Generate RGB values (avoid too dark or too light colors)
        r = (hash_int % 156) + 50  # 50-205
        g = ((hash_int // 256) % 156) + 50
        b = ((hash_int // 65536) % 156) + 50

        # Convert to hex
        return f"#{r:02X}{g:02X}{b:02X}"

    def get_block_color(self, block: LyricBlock) -> str:
        """Timeline color for a block: its group color, else the global color."""
        if block.group:
            return self.get_group_color(block.group)
        return self.get_global_color()
