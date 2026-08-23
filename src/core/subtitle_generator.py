"""Subtitle generator for ASS (Advanced SubStation Alpha) format.

This module generates ASS subtitle files that can be used with FFmpeg
to burn subtitles into videos.

Features:
- Generates complete ASS files with Script Info, Styles, and Events sections
- Supports style hierarchy (global -> group -> individual)
- Applies effects (fade, slide) using ASS override tags
- Caches generated files to avoid unnecessary regeneration
- Converts timings and colors to ASS format
"""

import hashlib
import json
import logging
import re
from pathlib import Path
from typing import Dict, List, Tuple

from src.models.lyrics import LyricBlock, LyricsModel

logger = logging.getLogger(__name__)


class SubtitleGenerator:
    """Generates ASS subtitle files from lyrics model."""

    def __init__(
        self,
        lyrics_model: LyricsModel,
        project_dir: Path,
        timing_offset_seconds: float = 0.0,
        uppercase: bool = False,
    ):
        """Initialize the subtitle generator.

        Args:
            lyrics_model: The lyrics model containing blocks and styles
            project_dir: Path to the project directory where ASS file will be saved
            timing_offset_seconds: Global timing offset applied ONLY to the generated ASS.
                Negative values make subtitles appear earlier (e.g., -0.5).
            uppercase: If True, convert subtitle text to uppercase in the generated ASS.
        """
        self.lyrics_model = lyrics_model
        self.project_dir = Path(project_dir)
        self.ass_file_path = self.project_dir / "subtitles.ass"
        self._cache_file = self.project_dir / ".ass_cache.json"
        self.timing_offset_seconds = float(timing_offset_seconds or 0.0)
        self.uppercase = bool(uppercase)

    def generate_ass_file(self, force: bool = False) -> bool:
        """Generate ASS subtitle file from lyrics model.

        Creates a complete ASS file with:
        - Script Info section
        - V4+ Styles section (with global, group, and individual styles)
        - Events section (with subtitle blocks)

        Uses caching to avoid regenerating if content hasn't changed.

        Args:
            force: If True, regenerate even if cache indicates no changes

        Returns:
            True if file was generated successfully, False otherwise
        """
        try:
            # Ensure project directory exists
            self.project_dir.mkdir(parents=True, exist_ok=True)

            # Check cache if not forcing regeneration
            if not force and self._is_up_to_date():
                logger.info("ASS file is up to date, skipping regeneration")
                return True

            # Build ASS file content
            ass_content = []
            ass_content.append(self._generate_script_info())
            ass_content.append(self._generate_styles_section())
            ass_content.append(self._generate_events_section())

            # Write to file
            with open(self.ass_file_path, "w", encoding="utf-8") as f:
                f.write("\n".join(ass_content))

            # Update cache
            self._update_cache()

            logger.info(f"✓ ASS file generated successfully: {self.ass_file_path}")
            return True

        except Exception as e:
            logger.error(f"✗ Error generating ASS file: {e}", exc_info=True)
            return False

    def _get_effective_dialogue_times(
        self, block: LyricBlock
    ) -> tuple[float, float, float]:
        """Compute effective dialogue start/end times and pre-roll.

        We support two behaviors:
        - Legacy shift (timing_offset_seconds > 0): shift both start and end.
        - Pre-roll (timing_offset_seconds < 0): start earlier, keep end unchanged.

        Returns:
            (start_seconds, end_seconds, preroll_seconds)
        """
        offset = float(self.timing_offset_seconds or 0.0)
        preroll = 0.0

        if offset < 0:
            # Pre-roll: show earlier but keep the original end time
            preroll = -offset
            start = block.start_time - preroll
            end = block.end_time
        else:
            # Legacy behavior: shift whole line
            start = block.start_time + offset
            end = block.end_time + offset

        # Clamp start to 0 to avoid negative ASS times
        if start < 0:
            start = 0.0

        # Ensure minimal duration
        if end <= start:
            end = start + 0.01

        return (start, end, preroll)

    def _compute_content_hash(self) -> str:
        """Compute hash of current lyrics model content for cache comparison.

        Returns:
            SHA256 hash string of the model's relevant data
        """
        # Collect all relevant data for hashing
        data = {
            "blocks": [
                {
                    "id": block.id,
                    "text": block.text,
                    "start_time": block.start_time,
                    "end_time": block.end_time,
                    "group": block.group,
                    "style_mode": block.style_mode,
                    "styles": block.styles,
                    "word_timings": [
                        {
                            "word": wt.word,
                            "start_time": wt.start_time,
                            "end_time": wt.end_time,
                        }
                        for wt in block.word_timings
                    ],
                }
                for block in self.lyrics_model.get_positioned_blocks()
            ],
            "global_styles": self.lyrics_model.global_styles,
            "groups": self.lyrics_model.get_groups_config(),
            "timing_offset_seconds": self.timing_offset_seconds,
            "uppercase": self.uppercase,
        }

        # Convert to JSON string and hash
        json_str = json.dumps(data, sort_keys=True, ensure_ascii=False)
        return hashlib.sha256(json_str.encode("utf-8")).hexdigest()

    def _is_up_to_date(self) -> bool:
        """Check if ASS file is up to date based on cache.

        Returns:
            True if file exists and cache indicates no changes, False otherwise
        """
        # If ASS file doesn't exist, must generate
        if not self.ass_file_path.exists():
            return False

        # If cache doesn't exist, must generate
        if not self._cache_file.exists():
            return False

        try:
            # Load cache
            with open(self._cache_file, "r", encoding="utf-8") as f:
                cache_data = json.load(f)

            # Compare hashes
            current_hash = self._compute_content_hash()
            cached_hash = cache_data.get("content_hash")

            if current_hash == cached_hash:
                return True  # No changes, file is up to date
            else:
                return False  # Changes detected, need to regenerate
        except Exception as e:
            logger.warning(f"Error reading cache, will regenerate: {e}")
            return False

    def _update_cache(self) -> None:
        """Update cache file with current content hash."""
        try:
            cache_data = {
                "content_hash": self._compute_content_hash(),
            }
            with open(self._cache_file, "w", encoding="utf-8") as f:
                json.dump(cache_data, f, indent=2)
        except Exception as e:
            logger.warning(f"Error updating cache: {e}")

    def _generate_script_info(self) -> str:
        """Generate [Script Info] section of ASS file.

        Returns:
            String containing Script Info section
        """
        # Always use 1920x1080 as the reference resolution for proportional positioning
        # This ensures subtitles maintain their relative position regardless of video resolution
        lines = [
            "[Script Info]",
            "Title: EasyKaraoke Subtitles",
            "ScriptType: v4.00+",
            "Collisions: Normal",
            "PlayDepth: 0",
            "PlayResX: 1920",
            "PlayResY: 1080",
            "",
        ]
        return "\n".join(lines)

    def _generate_styles_section(self) -> str:
        """Generate [V4+ Styles] section with all necessary styles.

        Creates styles for:
        - Default (global styles)
        - Each group (group styles)
        - Individual blocks use inline styles

        Returns:
            String containing V4+ Styles section
        """
        lines = [
            "[V4+ Styles]",
            "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, "
            "OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, "
            "ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, "
            "Alignment, MarginL, MarginR, MarginV, Encoding",
        ]

        # Default style (global styles)
        # Ensure global_styles has defaults merged in
        from src.utils.style_utils import DEFAULT_GLOBAL_STYLES

        merged_global_styles = {
            **DEFAULT_GLOBAL_STYLES,
            **self.lyrics_model.global_styles,
        }
        default_style = self._create_style_from_dict("Default", merged_global_styles)
        lines.append(default_style)

        # Group styles
        groups = self.lyrics_model.get_groups()
        for group_name in groups:
            group_styles = self.lyrics_model.get_group_styles(group_name)
            # Merge defaults + global + group styles for the group style
            from src.utils.style_utils import DEFAULT_GLOBAL_STYLES

            merged_styles = self._merge_styles(
                DEFAULT_GLOBAL_STYLES, self.lyrics_model.global_styles, group_styles
            )
            group_style = self._create_style_from_dict(
                f"Group_{group_name}", merged_styles
            )
            lines.append(group_style)

        lines.append("")  # Empty line at end
        return "\n".join(lines)

    def _create_style_from_dict(self, style_name: str, styles: Dict) -> str:
        """Create an ASS Style line from a style dictionary.

        Args:
            style_name: Name of the style
            styles: Dictionary with style properties (should already have defaults from resolve_block_styles)

        Returns:
            ASS Style line string
        """
        from src.utils.style_utils import DEFAULT_GLOBAL_STYLES

        # Merge with defaults to ensure all required fields exist
        # This is a safety measure in case styles dict is incomplete
        merged_styles = {**DEFAULT_GLOBAL_STYLES, **styles}

        # Extract style properties (now guaranteed to have defaults)
        font_family = merged_styles.get("font_family", "Arial")
        font_size = merged_styles.get("font_size", 48)
        text_color = merged_styles.get("text_color", "#FFFFFF")
        stroke_color = merged_styles.get("stroke_color", "#000000")
        stroke_width = merged_styles.get("stroke_width", 2)

        # Get karaoke secondary color (for unsung words)
        # This is the color that words have before they are "sung" in karaoke
        karaoke_secondary_color = merged_styles.get(
            "karaoke_secondary_color", "#808080"
        )  # Default: gray

        # Convert color to ASS format (BGR as &HBBGGRR&)
        primary_color = self._hex_to_ass_color(text_color)

        # Convert secondary color to ASS format
        secondary_color = self._hex_to_ass_color(karaoke_secondary_color)
        outline_color = self._hex_to_ass_color(stroke_color)
        back_color = "&H80000000&"  # Semi-transparent black
        bold = 0
        italic = 0
        underline = 0
        strikeout = 0
        scale_x = 100
        scale_y = 100
        spacing = 0
        angle = 0
        border_style = 1  # Opaque box
        try:
            outline = max(0, int(stroke_width))
        except (ValueError, TypeError):
            outline = 2  # Outline width
        shadow = 0  # Shadow depth

        # Determine base alignment from the configured position.
        #
        # IMPORTANTE:
        # - Para el estilo por defecto/global queremos que el Alignment de ASS
        #   refleje la posición global que el usuario eligió (Arriba/Centro/Abajo),
        #   de lo contrario todo queda visualmente centrado aunque en la app
        #   se haya configurado “Abajo”.
        # - Los overrides por-bloque siguen usando \pos y \an cuando la posición
        #   del bloque difiere de la posición base (ver _build_ass_tags).
        position_value = merged_styles.get("position", "Abajo")
        alignment = self._position_to_alignment(position_value)

        margin_l = 10
        margin_r = 10
        # Mantener un margin_v moderado; el Alignment ya mueve el bloque a
        # arriba/centro/abajo según corresponda.
        margin_v = 10
        encoding = 1  # ANSI

        # Build style line
        style_line = (
            f"Style: {style_name},{font_family},{font_size},"
            f"{primary_color},{secondary_color},{outline_color},{back_color},"
            f"{bold},{italic},{underline},{strikeout},"
            f"{scale_x},{scale_y},{spacing},{angle},"
            f"{border_style},{outline},{shadow},"
            f"{alignment},{margin_l},{margin_r},{margin_v},{encoding}"
        )

        return style_line

    def _generate_events_section(self) -> str:
        """Generate [Events] section with all subtitle blocks.

        Returns:
            String containing Events section
        """
        lines = [
            "[Events]",
            "Format: Layer, Start, End, Style, Name, MarginL, MarginR, "
            "MarginV, Effect, Text",
        ]

        # Get all positioned blocks
        blocks = self.lyrics_model.get_positioned_blocks()
        # Sort by start_time
        blocks = sorted(blocks, key=lambda b: b.start_time)

        for block in blocks:
            dialogue_line = self._create_dialogue_line(block)
            if dialogue_line:
                lines.append(dialogue_line)

        lines.append("")  # Empty line at end
        return "\n".join(lines)

    def _create_dialogue_line(self, block: LyricBlock) -> str:
        """Create a Dialogue line for a subtitle block.

        Args:
            block: The lyric block to convert

        Returns:
            ASS Dialogue line string
        """
        # Convert timings (apply either legacy shift or pre-roll)
        shifted_start, shifted_end, _ = self._get_effective_dialogue_times(block)

        # Clamp to avoid negative times in ASS
        if shifted_end <= 0:
            # Entire subtitle would end before 0:00; skip it.
            return ""

        start_time = self._seconds_to_ass_time(shifted_start)
        end_time = self._seconds_to_ass_time(shifted_end)

        # Determine style name
        from src.utils.style_utils import DEFAULT_GLOBAL_STYLES

        style_name = "Default"
        # Base styles should always include defaults
        base_styles = self._merge_styles(
            DEFAULT_GLOBAL_STYLES, self.lyrics_model.global_styles
        )
        if block.group and block.style_mode in ("group", "individual"):
            style_name = f"Group_{block.group}"
            # Get base styles for comparison (defaults + global + group)
            group_styles = self.lyrics_model.get_group_styles(block.group)
            base_styles = self._merge_styles(
                DEFAULT_GLOBAL_STYLES, self.lyrics_model.global_styles, group_styles
            )

        # Resolve block styles (global -> group -> individual)
        resolved_styles = self.lyrics_model.resolve_block_styles(block)

        # Build text with inline styles and effects
        # NEW: Apply word-by-word karaoke effect if word timings exist
        if block.has_word_timings() and len(block.word_timings) > 0:
            text = self._apply_karaoke_effect(block)
        else:
            # Original text handling
            raw_text = block.text.upper() if self.uppercase else block.text
            text = raw_text.replace("\n", "\\N")

        ass_tags = self._build_ass_tags(block, resolved_styles, base_styles)

        if ass_tags:
            text = f"{ass_tags}{text}"

        # Build dialogue line
        dialogue_line = (
            f"Dialogue: 0,{start_time},{end_time},{style_name},,0,0,0,,{text}"
        )

        return dialogue_line

    def _build_ass_tags(
        self, block: LyricBlock, styles: Dict, base_styles: Dict
    ) -> str:
        """Build ASS override tags for a block.

        This includes:
        - Color overrides (if different from base style)
        - Position overrides (if different from base style)
        - Effects (fade, slide)

        Args:
            block: The lyric block
            styles: Resolved styles for the block
            base_styles: Base styles (from style definition) for comparison

        Returns:
            String with ASS override tags (e.g., "{\\c&HFFFFFF&\\fad(500,500)}")
        """
        tags = []

        # Disable word wrapping - show text exactly as entered
        # \q2 = No wrapping (text displayed as-is, no automatic line breaks)
        tags.append("\\q2")

        # Color override (if different from base style)
        resolved_color = styles.get("text_color", "#FFFFFF")
        base_color = base_styles.get("text_color", "#FFFFFF")
        if resolved_color != base_color:
            # For override tags, don't include alpha
            color = self._hex_to_ass_color(resolved_color, include_alpha=False)
            tags.append(f"\\c{color}")

        # Font size override (if different from base style)
        resolved_font_size = styles.get("font_size", 48)
        base_font_size = base_styles.get("font_size", 48)
        if resolved_font_size != base_font_size:
            tags.append(f"\\fs{int(resolved_font_size)}")

        # Outline (border) override (if different from base style)
        resolved_stroke_color = styles.get("stroke_color", "#000000")
        base_stroke_color = base_styles.get("stroke_color", "#000000")
        if resolved_stroke_color != base_stroke_color:
            outline_ass = self._hex_to_ass_color(
                resolved_stroke_color, include_alpha=False
            )
            tags.append(f"\\3c{outline_ass}")

        resolved_stroke_width = styles.get("stroke_width", 2)
        base_stroke_width = base_styles.get("stroke_width", 2)
        try:
            resolved_bord = max(0, int(resolved_stroke_width))
        except (ValueError, TypeError):
            resolved_bord = 2
        try:
            base_bord = max(0, int(base_stroke_width))
        except (ValueError, TypeError):
            base_bord = 2
        if resolved_bord != base_bord:
            tags.append(f"\\bord{resolved_bord}")

        # Position override (if different from base style)
        resolved_position = styles.get("position", "Abajo")
        base_position = base_styles.get("position", "Abajo")

        # Normalize positions to dict format for comparison
        resolved_pos_dict = self._normalize_position_to_dict(resolved_position)
        base_pos_dict = self._normalize_position_to_dict(base_position)

        # Posicionamiento:
        # - Si la posición está expresada como dict de porcentajes {"x": .., "y": ..},
        #   la interpretamos como una posición absoluta en la pantalla y SIEMPRE
        #   generamos un \pos(...) para el bloque (aunque coincida con la base).
        # - Si es un preset ("Arriba", "Centro", "Abajo") o un porcentaje vertical
        #   legacy, solo generamos overrides cuando difiere de la posición base.
        if isinstance(resolved_position, dict):
            # Convert percentage coordinates to absolute pixels (based on 1920x1080)
            x_percent = resolved_pos_dict.get("x", 50)
            y_percent = resolved_pos_dict.get("y", 50)

            x_abs = int(1920 * x_percent / 100)
            y_abs = int(1080 * y_percent / 100)

            tags.append(f"\\pos({x_abs},{y_abs})")
            # Para posiciones absolutas, centramos el texto respecto a ese punto
            tags.append("\\an5")
        else:
            # Solo cuando la posición del bloque difiere de la base generamos override
            if resolved_pos_dict != base_pos_dict:
                x_percent = resolved_pos_dict.get("x", 50)
                y_percent = resolved_pos_dict.get("y", 50)

                x_abs = int(1920 * x_percent / 100)
                y_abs = int(1080 * y_percent / 100)

                tags.append(f"\\pos({x_abs},{y_abs})")

                # Alignment acorde al preset (Arriba/Centro/Abajo, etc.)
                alignment = self._position_to_alignment(resolved_position)
                tags.append(f"\\an{alignment}")

        # Effects (always applied if present, regardless of style mode)
        effects = styles.get("effects", {})
        if effects:
            # For pre-roll mode, we want subtitles visible earlier BUT keep
            # word karaoke timing and "end time" consistent.
            #
            # Note: \fad's fade-in is tied to dialogue start, so in pre-roll we
            # disable fade-in (otherwise it would also happen earlier).
            _, _, preroll_seconds = self._get_effective_dialogue_times(block)
            preroll_ms = int(max(0.0, preroll_seconds) * 1000)

            # Fade in/out
            fade_in = effects.get("fade_in", {})
            fade_out = effects.get("fade_out", {})
            fade_in_ms = 0
            fade_out_ms = 0

            if fade_in.get("enabled"):
                fade_in_ms = int(fade_in.get("duration", 0.5) * 1000)

            if fade_out.get("enabled"):
                fade_out_ms = int(fade_out.get("duration", 0.5) * 1000)

            if fade_in_ms > 0 or fade_out_ms > 0:
                if preroll_ms > 0:
                    # Keep subtitle visible during pre-roll: disable fade-in
                    fade_in_ms = 0
                tags.append(f"\\fad({fade_in_ms},{fade_out_ms})")

            # Slide effect
            slide = effects.get("slide", {})
            if slide.get("enabled"):
                slide_tags = self._build_slide_tags(
                    block, slide, resolved_position, preroll_ms=preroll_ms
                )
                if slide_tags:
                    tags.extend(slide_tags)

        # Combine all tags
        if tags:
            return "{" + "".join(tags) + "}"
        return ""

    def _build_slide_tags(
        self, block: LyricBlock, slide_config: Dict, position, preroll_ms: int = 0
    ) -> List[str]:
        """Build ASS tags for slide effect.

        Args:
            block: The lyric block
            slide_config: Slide effect configuration
            position: Position (dict, string, or number) for calculating base coordinates

        Returns:
            List of ASS tag strings for slide effect
        """
        tags = []
        direction = slide_config.get("direction", "Izquierda")
        duration = slide_config.get("duration", 0.5)

        # Calculate slide distance (we'll use a percentage of screen)
        # Since we don't know video dimensions, we'll use fixed pixel values
        # that will be scaled by the video renderer
        # Using 25% of screen width/height as slide distance
        slide_distance = 480  # pixels (25% of 1920)

        # Get base position from resolved styles
        base_x, base_y = self._get_position_coords(position)

        # Calculate start and end positions based on direction
        start_x, start_y = base_x, base_y
        end_x, end_y = base_x, base_y

        direction_lower = direction.lower()
        if "izquierda" in direction_lower or "left" in direction_lower:
            start_x = base_x - slide_distance
        elif "derecha" in direction_lower or "right" in direction_lower:
            start_x = base_x + slide_distance
        elif "arriba" in direction_lower or "top" in direction_lower:
            start_y = base_y - slide_distance
        elif "abajo" in direction_lower or "bottom" in direction_lower:
            start_y = base_y + slide_distance

        # Use \move for slide animation
        # Format: \move(x1,y1,x2,y2,start_ms,end_ms)
        start_ms = max(0, int(preroll_ms))
        end_ms = start_ms + int(duration * 1000)

        tags.append(
            f"\\move({int(start_x)},{int(start_y)},{int(end_x)},{int(end_y)},{start_ms},{end_ms})"
        )

        return tags

    def _normalize_position_to_dict(self, position) -> Dict[str, int]:
        """Normalize position value to dict format with x and y percentages.

        Args:
            position: Can be:
                - dict with "x" and "y" keys (percentages 0-100)
                - str preset name ("Abajo", "Centro", "Arriba")
                - int/float (legacy vertical percentage)

        Returns:
            Dict with "x" and "y" keys (percentages 0-100)
        """
        if isinstance(position, dict):
            return {
                "x": max(0, min(100, position.get("x", 50))),
                "y": max(0, min(100, position.get("y", 50))),
            }
        elif isinstance(position, (int, float)):
            # Legacy format: single percentage (vertical only, horizontal centered)
            return {"x": 50, "y": max(0, min(100, int(position)))}
        else:
            # Preset name
            position_lower = str(position).lower()
            if "arriba" in position_lower or "top" in position_lower:
                return {"x": 50, "y": 15}  # Center top
            elif "abajo" in position_lower or "bottom" in position_lower:
                return {"x": 50, "y": 85}  # Center bottom
            else:  # Centro/Center (default)
                return {"x": 50, "y": 50}  # Center

    def _get_position_coords(self, position: str) -> Tuple[int, int]:
        """Get approximate screen coordinates for a position preset.

        Args:
            position: Position name (e.g., "Abajo", "Centro", "Arriba") or dict

        Returns:
            Tuple of (x, y) coordinates (assuming 1920x1080 screen)
        """
        # Default to 1920x1080 resolution
        width, height = 1920, 1080

        # Normalize to dict format
        pos_dict = self._normalize_position_to_dict(position)

        # Convert percentages to absolute coordinates
        x = int(width * pos_dict["x"] / 100)
        y = int(height * pos_dict["y"] / 100)

        return (x, y)

    def _position_to_alignment(self, position) -> int:
        """Convert position name to ASS alignment code.

        ASS alignment codes:
        1 = Bottom left
        2 = Bottom center
        3 = Bottom right
        4 = Middle left
        5 = Middle center
        6 = Middle right
        7 = Top left
        8 = Top center
        9 = Top right

        Args:
            position: Position name (e.g., "Abajo", "Centro", "Arriba") or dict

        Returns:
            ASS alignment code (default: 5 = Middle center)
        """
        # If position is a dict, use center alignment (positioning done via \pos)
        if isinstance(position, dict):
            return 5  # Middle center

        position_lower = str(position).lower()

        if "arriba" in position_lower or "top" in position_lower:
            return 8  # Top center
        elif "abajo" in position_lower or "bottom" in position_lower:
            return 2  # Bottom center
        else:  # Centro/Center
            return 5  # Middle center

    def _seconds_to_ass_time(self, seconds: float) -> str:
        """Convert seconds to ASS time format (HH:MM:SS.CC).

        Args:
            seconds: Time in seconds (float)

        Returns:
            ASS time format string (e.g., "0:01:23.45")
        """
        hours = int(seconds // 3600)
        minutes = int((seconds % 3600) // 60)
        secs = int(seconds % 60)
        centiseconds = int((seconds % 1) * 100)

        return f"{hours}:{minutes:02d}:{secs:02d}.{centiseconds:02d}"

    def _hex_to_ass_color(self, hex_color: str, include_alpha: bool = True) -> str:
        """Convert hex color to ASS color format (&HBBGGRR& or &H00BBGGRR&).

        ASS uses BGR (Blue-Green-Red) format, not RGB.
        - For style definitions: use &H00BBGGRR& (with alpha)
        - For override tags (\\c): use &HBBGGRR& (without alpha)

        Args:
            hex_color: Hex color string (e.g., "#FFFFFF" or "FFFFFF")
            include_alpha: If True, include alpha channel (00 for opaque)

        Returns:
            ASS color format string (e.g., "&H00FFFFFF&" or "&HFFFFFF&")
        """
        # Remove # if present
        hex_color = hex_color.lstrip("#")

        # Parse RGB
        if len(hex_color) == 6:
            r = int(hex_color[0:2], 16)
            g = int(hex_color[2:4], 16)
            b = int(hex_color[4:6], 16)
        elif len(hex_color) == 3:
            # Short format (e.g., "FFF")
            r = int(hex_color[0], 16) * 17
            g = int(hex_color[1], 16) * 17
            b = int(hex_color[2], 16) * 17
        else:
            # Default to white
            r = g = b = 255

        # Convert to BGR format for ASS
        if include_alpha:
            # Format: &H00BBGGRR& (with alpha = 00 for opaque)
            return f"&H00{b:02X}{g:02X}{r:02X}&"
        else:
            # Format: &HBBGGRR& (without alpha, for override tags)
            return f"&H{b:02X}{g:02X}{r:02X}&"

    def _merge_styles(self, *style_dicts: Dict) -> Dict:
        """Merge multiple style dictionaries.

        Later dictionaries override earlier ones.

        Args:
            *style_dicts: Style dictionaries to merge

        Returns:
            Merged style dictionary
        """
        from src.utils.style_utils import deep_merge

        return deep_merge(*style_dicts)

    def _apply_karaoke_effect(self, block: LyricBlock) -> str:
        """Apply karaoke effect (word-by-word progressive color fill) to block text.

        Este método genera el texto ASS con tags \\kf (karaoke fill progresivo) para que
        las palabras cambien de color gradualmente de izquierda a derecha durante su
        tiempo de duración.

        Algoritmo:
        1. Verificar que el número de palabras coincida con el número de timings
        2. Para cada palabra:
           - Calcular tiempo relativo desde el inicio del bloque
           - Calcular duración de la palabra (end_time - start_time)
           - Calcular tiempo de espera hasta que empieza esta palabra (relativo a la anterior)
        3. Convertir duraciones a centisegundos
        4. Agregar tag {\\kf<duration>} antes de cada palabra
        5. Unir palabras con espacios y convertir newlines a \\N

        IMPORTANTE: \\kf es acumulativo. Cada tag espera desde el último \\kf.
        Por lo tanto, calculamos el tiempo de espera entre palabras consecutivas.

        Ejemplo:
            Bloque: start=0.0s, end=2.0s
            Palabras: ["Hola", "mundo"]
            Timings: [
                WordTiming("Hola", 0.0, 0.5),    # rel_start=0.0s, duration=0.5s
                WordTiming("mundo", 0.5, 1.0)    # rel_start=0.5s, duration=0.5s
            ]
            Resultado: "{\\kf50}Hola {\\kf50}mundo"

            Explicación:
            - "Hola": espera 0cs (inicio), fill durante 50cs
            - "mundo": espera 0cs (inmediatamente después de Hola), fill durante 50cs

        Uses ASS karaoke fill tags: {\\kf<duration>} for each word.
        Duration is in centiseconds (1/100th of a second).

        Args:
            block: LyricBlock with word timings

        Returns:
            ASS formatted text with karaoke fill tags
        """
        words = block.get_words()
        word_timings = block.word_timings

        # Validación: número de palabras debe coincidir con número de timings
        if len(words) != len(word_timings):
            # Mismatch: puede ocurrir si el usuario editó el texto después de sincronizar
            # En este caso, no podemos aplicar el efecto de karaoke de manera segura
            logger.warning(
                f"Word count mismatch for block {block.id}: "
                f"{len(words)} words but {len(word_timings)} timings. "
                f"Using plain text without karaoke effect"
            )
            fallback_text = block.text.upper() if self.uppercase else block.text
            return fallback_text.replace("\n", "\\N")

        # Construir texto con tags de karaoke fill progresivo
        # Formato: {\\kf<duration>}word
        # \\kf hace un fill progresivo (gradual) de izquierda a derecha
        # IMPORTANTE: \\kf es acumulativo. Cada tag espera desde el último \\kf.
        #
        # Cómo funciona \\kf:
        # - {\\kf50}palabra1 → fill durante 50cs (0-50cs desde inicio del diálogo)
        # - {\\kf30}palabra2 → espera 50cs más, luego fill durante 30cs (50-80cs desde inicio)
        #
        # PROBLEMA: Si palabra2 empieza en 67cs pero palabra1 termina en 58cs,
        # necesitamos agregar un tiempo de espera de 9cs antes de palabra2.
        #
        # SOLUCIÓN: Calcular el tiempo acumulado hasta ahora y comparar con rel_start
        # de la palabra actual. Si hay gap, usar \\k para la espera.
        result_parts = []

        # Tiempo acumulado desde el inicio del bloque (en centisegundos)
        # Este es el tiempo que ha pasado hasta ahora con todos los \kf anteriores
        accumulated_cs = 0

        if logger.isEnabledFor(logging.DEBUG):
            logger.debug(
                "_apply_karaoke_effect (\\kf): "
                "start=%.3fs end=%.3fs duration=%.3fs words=%d",
                block.start_time,
                block.end_time,
                block.end_time - block.start_time,
                len(words),
            )

        # Detectar saltos de línea en el texto original para preservarlos
        # Dividir el texto en líneas para mapear palabras a líneas
        text_lines = block.text.split("\n")

        # Crear un mapeo de palabras a sus líneas
        word_to_line = {}
        current_word_idx = 0
        for line_idx, line in enumerate(text_lines):
            line_words = re.findall(r"\S+", line)
            for word in line_words:
                if current_word_idx < len(words):
                    word_to_line[current_word_idx] = line_idx
                    current_word_idx += 1

        for i, (word, timing) in enumerate(zip(words, word_timings)):
            # Calcular tiempo relativo desde el inicio del bloque
            # In pre-roll mode, the dialogue starts earlier, so relative times
            # must include that pre-roll to keep karaoke timing aligned to the
            # original absolute times.
            _, _, preroll_seconds = self._get_effective_dialogue_times(block)
            dialogue_start = block.start_time - preroll_seconds
            rel_start = timing.start_time - dialogue_start
            rel_end = timing.end_time - dialogue_start
            word_duration = timing.end_time - timing.start_time

            # Convertir a centisegundos
            rel_start_cs = int(rel_start * 100)
            duration_cs = max(1, int(word_duration * 100))  # Mínimo 1cs para evitar 0

            # Calcular tiempo de espera necesario antes de esta palabra
            # Si la palabra anterior terminó antes de que esta empiece, hay un gap
            wait_cs = rel_start_cs - accumulated_cs

            # Si hay un gap negativo (palabras solapadas), usar 0
            wait_cs = max(0, wait_cs)

            if logger.isEnabledFor(logging.DEBUG):
                logger.debug(
                    "  Word %d '%s': abs=%.3f-%.3f rel=%.3fs (%dcs) "
                    "dur=%.3fs (%dcs) accumulated=%dcs wait=%dcs",
                    i + 1,
                    word,
                    timing.start_time,
                    timing.end_time,
                    rel_start,
                    rel_start_cs,
                    word_duration,
                    duration_cs,
                    accumulated_cs,
                    wait_cs,
                )

            # Si hay espera antes de esta palabra, agregar tag de espera
            # Usamos \\k (sin fill, solo espera) para mantener el color anterior
            if wait_cs > 0:
                result_parts.append(f"{{\\k{wait_cs}}}")
                # Actualizar tiempo acumulado con la espera
                accumulated_cs += wait_cs

            # Agregar tag de fill progresivo para esta palabra
            word_out = word.upper() if self.uppercase else word
            result_parts.append(f"{{\\kf{duration_cs}}}{word_out}")

            # Actualizar tiempo acumulado: agregar la duración del fill
            accumulated_cs += duration_cs

            # Detectar si hay un salto de línea después de esta palabra
            # Verificar si esta palabra y la siguiente están en líneas diferentes
            if i < len(words) - 1:
                current_line = word_to_line.get(i, -1)
                next_line = word_to_line.get(i + 1, -1)
                if current_line != -1 and next_line != -1 and current_line < next_line:
                    # Hay un salto de línea entre esta palabra y la siguiente
                    result_parts.append("\\N")

        # Unir palabras con espacios (los \N ya están insertados)
        result = " ".join(result_parts)

        # Limpiar espacios alrededor de \N
        # Usar raw strings para evitar problemas con escapes
        result = re.sub(r"\s+\\N\s+", r"\\N", result)
        result = re.sub(r"\\N\s+", r"\\N", result)
        result = re.sub(r"\s+\\N", r"\\N", result)

        if logger.isEnabledFor(logging.DEBUG):
            logger.debug(
                "Generated karaoke text (%d chars): %s",
                len(result),
                result[:200],
            )

        return result

    def get_ass_file_path(self) -> Path:
        """Get the path to the generated ASS file.

        Returns:
            Path to the ASS file
        """
        return self.ass_file_path
