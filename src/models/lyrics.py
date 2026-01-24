"""Lyrics-related data models."""

import hashlib
from copy import deepcopy
from dataclasses import dataclass, field
from typing import Any, Callable, Dict, List, Optional

from src.utils.style_utils import deep_merge


@dataclass
class WordTiming:
    """Timing individual para una palabra."""

    word: str
    start_time: float  # Segundos desde inicio del bloque
    end_time: float  # Segundos desde inicio del bloque
    effects: Dict[str, Any] = field(default_factory=dict)

    def duration(self) -> float:
        """Get the duration of the word timing in seconds."""
        return max(0.0, self.end_time - self.start_time)

    def to_dict(self) -> Dict:
        """Convert word timing to dictionary for serialization."""
        return {
            "word": self.word,
            "start_time": self.start_time,
            "end_time": self.end_time,
            "effects": self.effects,
        }

    @classmethod
    def from_dict(cls, data: Dict) -> "WordTiming":
        """Create word timing from dictionary."""
        return cls(
            word=data.get("word", ""),
            start_time=data.get("start_time", 0.0),
            end_time=data.get("end_time", 0.0),
            effects=data.get("effects", {}),
        )


@dataclass
class LyricBlock:
    """Represents a single block of lyrics with timing and styling information."""

    id: int
    text: str
    start_time: float = 0.0
    end_time: float = 0.0
    group: Optional[str] = None
    styles: Dict = field(default_factory=dict)
    # Style source for this block:
    # - "global": use project global styles
    # - "group": use global + group styles (if group exists)
    # - "individual": use global + group (if any) + block overrides (styles)
    style_mode: str = "global"

    # NEW: Timing palabra por palabra
    word_timings: List[WordTiming] = field(default_factory=list)
    enable_word_effects: bool = False

    def to_dict(self) -> Dict:
        """Convert block to dictionary for serialization."""
        return {
            "id": self.id,
            "text": self.text,
            "start_time": self.start_time,
            "end_time": self.end_time,
            "group": self.group,
            "styles": self.styles,
            "style_mode": self.style_mode,
            "word_timings": [wt.to_dict() for wt in self.word_timings],
            "enable_word_effects": self.enable_word_effects,
        }

    @classmethod
    def from_dict(cls, data: Dict) -> "LyricBlock":
        """Create block from dictionary."""
        word_timings = []
        word_timings_data = data.get("word_timings", [])
        if isinstance(word_timings_data, list):
            word_timings = [WordTiming.from_dict(wt) for wt in word_timings_data]

        return cls(
            id=data.get("id", 0),
            text=data.get("text", ""),
            start_time=data.get("start_time", 0.0),
            end_time=data.get("end_time", 0.0),
            group=data.get("group"),
            styles=data.get("styles", {}),
            style_mode=data.get("style_mode", "global"),
            word_timings=word_timings,
            enable_word_effects=data.get("enable_word_effects", False),
        )

    def duration(self) -> float:
        """Get the duration of the block in seconds."""
        return max(0.0, self.end_time - self.start_time)

    def is_positioned(self) -> bool:
        """Check if the block has been positioned in time (has valid start/end times)."""
        return self.start_time >= 0.0 and self.end_time > self.start_time

    def get_word_at_time(self, time: float) -> Optional[WordTiming]:
        """Obtiene la palabra activa en un tiempo específico."""
        for word_timing in self.word_timings:
            word_start = self.start_time + word_timing.start_time
            word_end = self.start_time + word_timing.end_time
            if word_start <= time <= word_end:
                return word_timing
        return None

    def split_into_word_blocks(self) -> List["LyricBlock"]:
        """Divide el bloque en sub-bloques por palabra (para ASS)."""
        if not self.word_timings:
            return [self]

        word_blocks = []
        for word_timing in self.word_timings:
            word_block = LyricBlock(
                id=self.id,  # Keep same ID for tracking
                text=word_timing.word,
                start_time=self.start_time + word_timing.start_time,
                end_time=self.start_time + word_timing.end_time,
                group=self.group,
                styles={**self.styles, **word_timing.effects},
                style_mode=self.style_mode,
                word_timings=[],  # Word blocks don't have sub-word timings
                enable_word_effects=False,
            )
            word_blocks.append(word_block)
        return word_blocks


class LyricsModel:
    """Manages a collection of lyric blocks."""

    def __init__(self, blocks: Optional[List[LyricBlock]] = None):
        """Initialize the lyrics model with optional initial blocks."""
        self._blocks: List[LyricBlock] = blocks if blocks else []
        self._next_id = 1
        self.global_styles: Dict[str, Any] = {}
        # Project group configuration, stored as:
        # { "GroupName": { "styles": {..} } }
        self._groups: Dict[str, Dict[str, Any]] = {}

        # Change listeners for ASS sync manager
        self._change_listeners: List[Callable[[str, Dict], None]] = []

    def add_block(
        self,
        text: str,
        start_time: float = 0.0,
        end_time: float = 0.0,
        group: Optional[str] = None,
        styles: Optional[Dict] = None,
        style_mode: str = "global",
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
        )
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
        word_timings: Optional[List[WordTiming]] = None,
        enable_word_effects: Optional[bool] = None,
    ) -> bool:
        """Update a block's properties. Returns True if block was found and updated."""
        block = self.get_block(block_id)
        if not block:
            return False

        changed_fields = []

        if text is not None and block.text != text:
            block.text = text
            changed_fields.append("text")
        if start_time is not None and block.start_time != start_time:
            block.start_time = start_time
            changed_fields.append("timing")
        if end_time is not None and block.end_time != end_time:
            block.end_time = end_time
            changed_fields.append("timing")
        if group is not None and block.group != group:
            block.group = group
            changed_fields.append("group")
        if styles is not None and block.styles != styles:
            block.styles = styles
            changed_fields.append("styles")
        if style_mode is not None and block.style_mode != style_mode:
            block.style_mode = style_mode
            changed_fields.append("styles")
        if word_timings is not None:
            block.word_timings = word_timings
            changed_fields.append("word_timing")
        if (
            enable_word_effects is not None
            and block.enable_word_effects != enable_word_effects
        ):
            block.enable_word_effects = enable_word_effects
            changed_fields.append("word_effects")

        # Notify listeners if something changed
        if changed_fields:
            if any(field in changed_fields for field in ["text", "word_timing"]):
                self._notify_change(
                    "text_changed", {"block_id": block_id, "fields": changed_fields}
                )
            if any(field in changed_fields for field in ["styles", "style_mode"]):
                self._notify_change(
                    "style_changed", {"block_id": block_id, "fields": changed_fields}
                )
            if "timing" in changed_fields:
                self._notify_change(
                    "timing_changed", {"block_id": block_id, "fields": changed_fields}
                )
            if "word_timing" in changed_fields:
                self._notify_change(
                    "word_timing_changed",
                    {"block_id": block_id, "fields": changed_fields},
                )

        return True

    def get_blocks(self) -> List[LyricBlock]:
        """Get all blocks."""
        return self._blocks.copy()

    def get_blocks_by_group(self, group: str) -> List[LyricBlock]:
        """Get all blocks that belong to a specific group."""
        return [block for block in self._blocks if block.group == group]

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

    def set_groups(self, groups: Dict[str, Any]) -> None:
        """Set project group configuration (including group styles)."""
        normalized: Dict[str, Dict[str, Any]] = {}
        for name, cfg in (groups or {}).items():
            if isinstance(cfg, dict):
                new_cfg: Dict[str, Any] = deepcopy(cfg)
                styles = new_cfg.get("styles", {})
                new_cfg["styles"] = styles if isinstance(styles, dict) else {}
                normalized[name] = new_cfg
            else:
                normalized[name] = {"styles": {}}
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
            self._groups[group_name] = {"styles": {}}
            return

        if "styles" not in self._groups[group_name] or not isinstance(
            self._groups[group_name].get("styles"), dict
        ):
            self._groups[group_name]["styles"] = {}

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

        old_styles = self.get_group_styles(group_name)
        self.ensure_group(group_name)
        new_styles = styles if isinstance(styles, dict) else {}
        self._groups[group_name]["styles"] = new_styles

        # Notify if styles changed
        if old_styles != new_styles:
            self._notify_change(
                "style_changed", {"group": group_name, "type": "group_styles"}
            )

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
        """
        Resolve the effective styles for a block using the hierarchy:
        global -> group -> individual.

        The style resolution follows these rules:
        1. Start with global styles (applied to all blocks)
        2. If block belongs to a group AND style_mode is "group" or "individual":
           - Apply group styles on top of global styles (group overrides global)
        3. If style_mode is "individual":
           - Apply individual block styles on top of previous styles
           - Individual styles have the highest priority

        Args:
            block: The LyricBlock to resolve styles for

        Returns:
            Dictionary with resolved styles for the block

        Examples:
            - mode="global": Only global styles applied
            - mode="group", group="Chorus": global + chorus group styles
            - mode="individual", group="Verse": global + verse group + block individual styles
        """
        global_styles = self.global_styles or {}
        group_styles = self.get_group_styles(block.group) if block.group else {}

        mode = (block.style_mode or "global").lower()

        # Mode: "group" - Apply global + group styles
        if mode == "group":
            if block.group:
                # Group exists: merge global and group styles
                return deep_merge(global_styles, group_styles)
            # No group: fall back to global only
            return deep_merge(global_styles)

        # Mode: "individual" - Apply global + group + individual styles
        if mode == "individual":
            if block.group:
                # Has group: merge all three levels
                return deep_merge(global_styles, group_styles, block.styles or {})
            # No group: merge global + individual only
            return deep_merge(global_styles, block.styles or {})

        # Default mode: "global" - Only global styles
        return deep_merge(global_styles)

    def get_style_hierarchy_info(self, block: LyricBlock) -> Dict[str, Any]:
        """
        Get detailed information about style hierarchy for a block.

        Useful for debugging and understanding which styles are being applied.

        Args:
            block: The LyricBlock to analyze

        Returns:
            Dictionary with style hierarchy information including:
            - mode: The style mode of the block
            - has_group: Whether the block belongs to a group
            - group_name: Name of the group (if any)
            - global_styles: The global styles
            - group_styles: The group styles (if applicable)
            - individual_styles: The block's individual styles
            - resolved_styles: The final resolved styles
        """
        return {
            "mode": block.style_mode,
            "has_group": block.group is not None,
            "group_name": block.group,
            "global_styles": self.global_styles or {},
            "group_styles": self.get_group_styles(block.group) if block.group else {},
            "individual_styles": block.styles or {},
            "resolved_styles": self.resolve_block_styles(block),
        }

    def add_change_listener(self, listener: Callable[[str, Dict], None]) -> None:
        """Register a change listener for ASS sync manager."""
        if listener not in self._change_listeners:
            self._change_listeners.append(listener)

    def remove_change_listener(self, listener: Callable[[str, Dict], None]) -> None:
        """Remove a change listener."""
        if listener in self._change_listeners:
            self._change_listeners.remove(listener)

    def _notify_change(self, change_type: str, data: Dict) -> None:
        """Notify all listeners of a change."""
        for listener in self._change_listeners:
            try:
                listener(change_type, data)
            except Exception as e:
                print(f"Error in change listener: {e}")

    def calculate_model_hash(self) -> str:
        """Calculate a hash of the current model state for change detection."""
        # Create a string representation of the model state
        state_data = {
            "global_styles": self.global_styles,
            "groups": self._groups,
            "blocks": [block.to_dict() for block in self._blocks],
        }

        # Convert to string and hash
        state_str = str(sorted(state_data.items()))
        return hashlib.md5(state_str.encode()).hexdigest()
