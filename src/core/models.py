"""Data models for EasyKaraoke application."""

from dataclasses import dataclass, field
from typing import Dict, List, Optional


@dataclass
class LyricBlock:
    """Represents a single block of lyrics with timing and styling information."""

    id: int
    text: str
    start_time: float = 0.0
    end_time: float = 0.0
    group: Optional[str] = None
    styles: Dict = field(default_factory=dict)

    def to_dict(self) -> Dict:
        """Convert block to dictionary for serialization."""
        return {
            "id": self.id,
            "text": self.text,
            "start_time": self.start_time,
            "end_time": self.end_time,
            "group": self.group,
            "styles": self.styles,
        }

    @classmethod
    def from_dict(cls, data: Dict) -> "LyricBlock":
        """Create block from dictionary."""
        return cls(
            id=data.get("id", 0),
            text=data.get("text", ""),
            start_time=data.get("start_time", 0.0),
            end_time=data.get("end_time", 0.0),
            group=data.get("group"),
            styles=data.get("styles", {}),
        )

    def duration(self) -> float:
        """Get the duration of the block in seconds."""
        return max(0.0, self.end_time - self.start_time)

    def is_positioned(self) -> bool:
        """Check if the block has been positioned in time (has valid start/end times)."""
        return self.start_time >= 0.0 and self.end_time > self.start_time


class LyricsModel:
    """Manages a collection of lyric blocks."""

    def __init__(self, blocks: Optional[List[LyricBlock]] = None):
        """Initialize the lyrics model with optional initial blocks."""
        self._blocks: List[LyricBlock] = blocks if blocks else []
        self._next_id = 1

    def add_block(
        self,
        text: str,
        start_time: float = 0.0,
        end_time: float = 0.0,
        group: Optional[str] = None,
        styles: Optional[Dict] = None,
    ) -> LyricBlock:
        """Add a new block to the model."""
        block = LyricBlock(
            id=self._next_id,
            text=text,
            start_time=start_time,
            end_time=end_time,
            group=group,
            styles=styles or {},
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

    def get_positioned_blocks(self) -> List[LyricBlock]:
        """Get all blocks that have been positioned in time."""
        return [block for block in self._blocks if block.is_positioned()]

    def get_unpositioned_blocks(self) -> List[LyricBlock]:
        """Get all blocks that haven't been positioned in time yet."""
        return [block for block in self._blocks if not block.is_positioned()]

    def get_groups(self) -> List[str]:
        """Get a list of all unique group names."""
        groups = set()
        for block in self._blocks:
            if block.group:
                groups.add(block.group)
        return sorted(list(groups))
