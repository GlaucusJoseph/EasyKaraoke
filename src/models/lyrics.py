"""Lyrics-related data models."""

import re
from copy import deepcopy
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

from src.utils.style_utils import deep_merge


@dataclass
class WordTiming:
    """Represents timing information for a single word."""

    word: str
    start_time: float
    end_time: float

    def duration(self) -> float:
        """Get the duration of the word in seconds."""
        return max(0.0, self.end_time - self.start_time)

    def to_dict(self) -> Dict:
        """Convert to dictionary for serialization."""
        return {
            "word": self.word,
            "start_time": self.start_time,
            "end_time": self.end_time,
        }

    @classmethod
    def from_dict(cls, data: Dict) -> "WordTiming":
        """Create from dictionary."""
        return cls(
            word=data.get("word", ""),
            start_time=data.get("start_time", 0.0),
            end_time=data.get("end_time", 0.0),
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
    # Word-level timings
    word_timings: List[WordTiming] = field(default_factory=list)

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
        }

    @classmethod
    def from_dict(cls, data: Dict) -> "LyricBlock":
        """Create block from dictionary."""
        word_timings_data = data.get("word_timings", [])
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
        )

    def duration(self) -> float:
        """Get the duration of the block in seconds."""
        return max(0.0, self.end_time - self.start_time)

    def is_positioned(self) -> bool:
        """Check if the block has been positioned in time (has valid start/end times)."""
        return self.start_time >= 0.0 and self.end_time > self.start_time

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
        """Validate that word timings are within block range and sequential.

        Este método valida:
        1. Que todos los timings estén dentro del rango del bloque
        2. Que cada palabra tenga un timing válido (start < end)
        3. Que las palabras sean secuenciales (no se solapen demasiado)
        4. Que el orden de timings corresponda al orden de las palabras

        Reglas de validación:
        - start_time de palabra >= start_time del bloque
        - end_time de palabra <= end_time del bloque
        - start_time < end_time para cada palabra
        - Palabras consecutivas pueden tener un solapamiento máximo de 0.1s
        - La siguiente palabra no puede empezar antes que la anterior

        Returns:
            Tuple of (is_valid, error_message)
        """
        if not self.word_timings:
            # Sin timings es válido (bloque sin sincronización palabra por palabra)
            return True, None

        # Validación 1: Verificar que todos los timings estén dentro del rango del bloque
        for wt in self.word_timings:
            if wt.start_time < self.start_time:
                return False, f"Word '{wt.word}' starts before block start time"
            if wt.end_time > self.end_time:
                return False, f"Word '{wt.word}' ends after block end time"
            if wt.start_time >= wt.end_time:
                return False, f"Word '{wt.word}' has invalid timing (start >= end)"

        # Validación 2: Verificar que las palabras sean secuenciales
        # Esto previene que palabras se solapen demasiado o estén en orden incorrecto
        for i in range(len(self.word_timings) - 1):
            current = self.word_timings[i]
            next_word = self.word_timings[i + 1]

            # Verificar que la siguiente palabra no empiece antes que la anterior
            if next_word.start_time < current.start_time:
                return False, "Words are not in sequential order"

            # Permitir un pequeño solapamiento (hasta 0.1s) para casos donde
            # una palabra termina justo cuando empieza la siguiente
            # Pero no permitir solapamientos mayores a 0.1s
            if next_word.start_time < current.end_time - 0.1:
                return False, "Words overlap too much (more than 0.1s)"

        return True, None


class LyricsModel:
    """Manages a collection of lyric blocks."""

    def __init__(self, blocks: Optional[List[LyricBlock]] = None):
        """Initialize the lyrics model with optional initial blocks."""
        from src.utils.style_utils import DEFAULT_GLOBAL_STYLES

        self._blocks: List[LyricBlock] = blocks if blocks else []
        self._next_id = 1
        # Initialize global_styles with defaults to ensure all required fields exist
        self.global_styles: Dict[str, Any] = DEFAULT_GLOBAL_STYLES.copy()
        # Project group configuration, stored as:
        # { "GroupName": { "styles": {..}, "color": "..." } }
        self._groups: Dict[str, Dict[str, Any]] = {}
        # Global color for blocks in global mode
        self._global_color: str = "#4682B4"  # Steel blue (default)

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
        1. Start with DEFAULT_GLOBAL_STYLES (base defaults)
        2. Apply global styles on top (global overrides defaults)
        3. If block belongs to a group AND style_mode is "group" or "individual":
           - Apply group styles on top (group overrides global)
        4. If style_mode is "individual":
           - Apply individual block styles on top (individual has highest priority)

        Args:
            block: The LyricBlock to resolve styles for

        Returns:
            Dictionary with resolved styles for the block (always includes defaults)

        Examples:
            - mode="global": defaults + global styles
            - mode="group", group="Chorus": defaults + global + chorus group styles
            - mode="individual", group="Verse": defaults + global + verse group + block individual styles
        """
        from src.utils.style_utils import DEFAULT_GLOBAL_STYLES

        # Always start with defaults to ensure all required fields exist
        resolved = DEFAULT_GLOBAL_STYLES.copy()

        # Apply global styles (if any)
        if self.global_styles:
            resolved = deep_merge(resolved, self.global_styles)

        # Get group styles if applicable
        group_styles = self.get_group_styles(block.group) if block.group else {}

        mode = (block.style_mode or "global").lower()

        # Mode: "group" - Apply global + group styles
        if mode == "group":
            if block.group and group_styles:
                # Group exists: merge group styles on top
                resolved = deep_merge(resolved, group_styles)
            return resolved

        # Mode: "individual" - Apply global + group + individual styles
        if mode == "individual":
            if block.group and group_styles:
                # Has group: merge group styles first
                resolved = deep_merge(resolved, group_styles)
            # Apply individual block styles (highest priority)
            if block.styles:
                resolved = deep_merge(resolved, block.styles)
            return resolved

        # Default mode: "global" - Only defaults + global styles
        return resolved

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
        """Get the color for a block based on its style mode and group."""
        mode = (block.style_mode or "global").lower()
        
        if mode == "global":
            return self.get_global_color()
        elif mode == "group":
            if block.group:
                return self.get_group_color(block.group)
            else:
                return self.get_global_color()
        else:  # individual
            # Generate random color for individual blocks
            import random
            # Use block ID as seed for consistency
            random.seed(block.id)
            r = random.randint(50, 255)
            g = random.randint(50, 255)
            b = random.randint(50, 255)
            return f"#{r:02X}{g:02X}{b:02X}"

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
