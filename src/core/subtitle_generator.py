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
from typing import Dict, List, Optional, Tuple

from src.core.layout import compute_display_windows
from src.models.lyrics import LyricBlock, LyricsModel
from src.utils.fonts import DEFAULT_JAPANESE_FONT, LATIN_ONLY_FONTS
from src.utils.preview_overlay import effective_block_window
from src.utils.style_utils import (
    DEFAULT_GLOBAL_STYLES,
    deep_merge,
    japanese_row_styles,
    position_to_ass_alignment,
    position_to_pixel_coords,
)

logger = logging.getLogger(__name__)

# Which text of bilingual blocks to show (blocks without alt_text always show
# their main text).
LYRICS_DISPLAY_PRIMARY = "primary"  # romaji / main text
LYRICS_DISPLAY_ALT = "alt"  # Japanese script
LYRICS_DISPLAY_BOTH = "both"
LYRICS_DISPLAY_FURIGANA = "furigana"  # Japanese script with readings over the kanji
LYRICS_DISPLAY_MODES = (
    LYRICS_DISPLAY_PRIMARY,
    LYRICS_DISPLAY_ALT,
    LYRICS_DISPLAY_BOTH,
    LYRICS_DISPLAY_FURIGANA,
)

# In "both" mode the row that is not the main text is drawn smaller.
DUAL_SECOND_ROW_SCALE = 0.8
# Approximate rendered line height as a multiple of the font size.
LINE_HEIGHT_FACTOR = 1.25
# Gap between the two rows, as a multiple of the font size.
DUAL_ROW_GAP_FACTOR = 0.15
# Column ("ruby") layout of "both" mode: gap between the glyph ink of the two
# rows of a line and between lines, as a multiple of the font size (plus the
# outline width of both rows).
RUBY_ROW_GAP_FACTOR = 0.06
RUBY_LINE_GAP_FACTOR = 0.3
# Furigana mode: reading size relative to the Japanese text, gap between the
# reading ink and the kanji ink (plus both outlines) and the overhang a reading
# may take past its kanji over neighbouring kana, as multiples of the font size.
FURIGANA_SCALE = 0.5
FURIGANA_GAP_FACTOR = 0.03
FURIGANA_OVERHANG_FACTOR = 0.25

# Bump when the generated ASS changes for the same project data, so cached
# subtitles.ass files are regenerated (2: user text is escaped).
ASS_FORMAT_VERSION = 2

# A backslash that would start an ASS escape: line break (\N, \n), hard space
# (\h) or literal brace (\{, \}). A WORD JOINER after it keeps the backslash
# visible without libass reading the pair as an escape.
_ASS_ESCAPE_START = re.compile(r"\\(?=[Nnh{}])")
_WORD_JOINER = "⁠"


def escape_ass_text(text: str) -> str:
    r"""Make user text safe to put in an ASS Dialogue line.

    Braces would open an override block (``Ooh {x2}`` renders as ``Ooh``) and
    ``\N``/``\h`` typed in a lyric would become a break or a hard space.
    Newlines are left for the caller to turn into ``\N``; carriage returns
    are dropped.
    """
    text = text.replace("\r", "")
    text = _ASS_ESCAPE_START.sub("\\\\" + _WORD_JOINER, text)
    return text.replace("{", r"\{").replace("}", r"\}")


def normalize_lyrics_display(value) -> str:
    return value if value in LYRICS_DISPLAY_MODES else LYRICS_DISPLAY_PRIMARY


class SubtitleGenerator:
    """Generates ASS subtitle files from lyrics model."""

    def __init__(
        self,
        lyrics_model: LyricsModel,
        project_dir: Path,
        timing_offset_seconds: float = 0.0,
        uppercase: bool = False,
        fill_lead_seconds: float = 0.0,
        lyrics_display: str = LYRICS_DISPLAY_PRIMARY,
        alt_on_top: bool = True,
    ):
        """Initialize the subtitle generator.

        Args:
            lyrics_model: The lyrics model containing blocks and styles
            project_dir: Path to the project directory where ASS file will be saved
            timing_offset_seconds: Global timing offset applied ONLY to the generated ASS.
                Negative values make subtitles appear earlier (e.g., -0.5).
            uppercase: If True, convert subtitle text to uppercase in the generated ASS.
            fill_lead_seconds: Paint each syllable this much before its detected
                time (karaoke cue ahead of the voice). Appearance is unchanged.
            lyrics_display: For bilingual blocks, show the main text
                (``primary``), the Japanese alt text (``alt``) or ``both``.
            alt_on_top: In ``both`` mode, draw the Japanese row above the main one.

        The Japanese rows use the ``ja_*`` style keys (font, colors, outline,
        shadow), inherited like any other style.
        """
        self.lyrics_display = normalize_lyrics_display(lyrics_display)
        self.alt_on_top = bool(alt_on_top)
        self.lyrics_model = lyrics_model
        self.project_dir = Path(project_dir)
        self.ass_file_path = self.project_dir / "subtitles.ass"
        self._cache_file = self.project_dir / ".ass_cache.json"
        self.timing_offset_seconds = float(timing_offset_seconds or 0.0)
        self.uppercase = bool(uppercase)
        self.fill_lead_seconds = max(0.0, float(fill_lead_seconds or 0.0))
        # Block id → on-screen (start, end); computed per generation
        self._display_windows: Optional[Dict[int, Tuple[float, float]]] = None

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
            self._display_windows = None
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
        """On-screen start/end of a block and its karaoke lead-in.

        - Legacy shift (timing_offset_seconds > 0): shift both start and end.
        - Pre-roll (timing_offset_seconds < 0): appear earlier (keeping the
          end), waiting for the previous phrase at the same height to leave
          (see ``compute_display_windows``), so the lead varies per block.

        Returns:
            (start_seconds, end_seconds, lead_seconds) where lead is how long
            the block is visible before it starts being sung (0 for shifts).
        """
        if self._display_windows is None:
            self._display_windows = compute_display_windows(
                self.lyrics_model, self.timing_offset_seconds
            )
        window = self._display_windows.get(block.id)
        if window is None:
            window = effective_block_window(block, self.timing_offset_seconds)
        start, end = window
        lead = 0.0
        if self.timing_offset_seconds < 0:
            lead = max(0.0, block.start_time - start)
        return (start, end, lead)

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
                    "alt_text": block.alt_text,
                    "reading_text": block.reading_text,
                    "start_time": block.start_time,
                    "end_time": block.end_time,
                    "group": block.group,
                    "style_mode": block.style_mode,
                    "slot": block.slot,
                    "styles": block.styles,
                    "word_timings": [
                        {
                            "word": wt.word,
                            "start_time": wt.start_time,
                            "end_time": wt.end_time,
                            "syllables": [
                                [syl.text, syl.start_time, syl.end_time]
                                for syl in wt.syllables or ()
                            ],
                        }
                        for wt in block.word_timings
                    ],
                }
                for block in self.lyrics_model.get_positioned_blocks()
            ],
            "global_styles": self.lyrics_model.global_styles,
            "groups": self.lyrics_model.get_groups_config(),
            "layout": self.lyrics_model.layout,
            "timing_offset_seconds": self.timing_offset_seconds,
            "uppercase": self.uppercase,
            "fill_lead_seconds": self.fill_lead_seconds,
            "lyrics_display": self.lyrics_display,
            "alt_on_top": self.alt_on_top,
            "ass_format_version": ASS_FORMAT_VERSION,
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
        except Exception as e:  # noqa: BLE001 - cache is best-effort; regenerate on any failure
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
        except Exception as e:  # noqa: BLE001 - cache is best-effort; regenerate on any failure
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

        # Default style (defaults + global styles)
        merged_global_styles = self._merge_styles(
            DEFAULT_GLOBAL_STYLES, self.lyrics_model.global_styles
        )
        default_style = self._create_style_from_dict("Default", merged_global_styles)
        lines.append(default_style)

        # Group styles (defaults + global + group)
        groups = self.lyrics_model.get_groups()
        for group_name in groups:
            group_styles = self.lyrics_model.get_group_styles(group_name)
            merged_styles = self._merge_styles(
                DEFAULT_GLOBAL_STYLES, self.lyrics_model.global_styles, group_styles
            )
            group_style = self._create_style_from_dict(
                self._group_style_name(group_name), merged_styles
            )
            lines.append(group_style)

        lines.append("")  # Empty line at end
        return "\n".join(lines)

    @staticmethod
    def _group_style_name(group_name: str) -> str:
        """ASS style name for a group (commas would break the Style line)."""
        return f"Group_{str(group_name).replace(',', ';')}"

    def _create_style_from_dict(self, style_name: str, styles: Dict) -> str:
        """Create an ASS Style line from a style dictionary.

        Args:
            style_name: Name of the style
            styles: Dictionary with style properties (should already have defaults from resolve_block_styles)

        Returns:
            ASS Style line string
        """
        # Merge with defaults to ensure all required fields exist
        # This is a safety measure in case styles dict is incomplete
        merged_styles = {**DEFAULT_GLOBAL_STYLES, **styles}

        # Extract style properties (now guaranteed to have defaults)
        font_family = merged_styles["font_family"]
        font_size = merged_styles["font_size"]
        text_color = merged_styles["text_color"]
        stroke_color = merged_styles["stroke_color"]
        stroke_width = merged_styles["stroke_width"]

        # Color words have before they are "sung" in karaoke
        karaoke_secondary_color = merged_styles["karaoke_secondary_color"]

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
        border_style = 1  # Outline + drop shadow
        outline = self._non_negative_int(stroke_width, 2)
        shadow = self._non_negative_int(merged_styles.get("shadow"), 0)

        # Determine base alignment from the configured position.
        #
        # IMPORTANTE:
        # - Para el estilo por defecto/global queremos que el Alignment de ASS
        #   refleje la posición global que el usuario eligió (Arriba/Centro/Abajo),
        #   de lo contrario todo queda visualmente centrado aunque en la app
        #   se haya configurado “Abajo”.
        # - Los overrides por-bloque siguen usando \pos y \an cuando la posición
        #   del bloque difiere de la posición base (ver _build_ass_tags).
        position_value = merged_styles.get("position", "bottom")
        alignment = position_to_ass_alignment(position_value)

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
            lines.extend(self._create_dialogue_lines(block))

        lines.append("")  # Empty line at end
        return "\n".join(lines)

    def _create_dialogue_lines(self, block: LyricBlock) -> List[str]:
        """All Dialogue lines of a block (two rows in bilingual ``both`` mode)."""
        if block.alt_text and self.lyrics_display == LYRICS_DISPLAY_BOTH:
            ruby = self._ruby_dialogue_lines(block)
            if ruby is not None:
                return ruby
        if block.alt_text and self.lyrics_display == LYRICS_DISPLAY_FURIGANA:
            furigana = self._furigana_dialogue_lines(block)
            if furigana is not None:
                return furigana
        out = []
        for kind, y_offset, scale in self._display_rows(block):
            line = self._create_dialogue_line(
                block, kind=kind, y_offset=y_offset, scale=scale
            )
            if line:
                out.append(line)
        return out

    def _display_rows(self, block: LyricBlock) -> List[Tuple[str, float, float]]:
        """``(kind, y_offset_px, font_scale)`` rows for a block.

        ``kind`` is ``primary`` (main/romaji text) or ``alt`` (Japanese). In
        ``both`` mode the two rows are stacked around the block position and
        the top row is drawn smaller, like a reading aid over the main line.
        """
        if not block.alt_text or self.lyrics_display == LYRICS_DISPLAY_PRIMARY:
            return [("primary", 0.0, 1.0)]
        if self.lyrics_display in (LYRICS_DISPLAY_ALT, LYRICS_DISPLAY_FURIGANA):
            return [("alt", 0.0, 1.0)]

        styles = self.lyrics_model.resolve_block_styles(block)
        font_size = self._non_negative_int(styles.get("font_size"), 72) or 72
        top_kind, bottom_kind = ("alt", "primary") if self.alt_on_top else ("primary", "alt")
        texts = {"primary": block.text, "alt": block.alt_text}
        top_lines = texts[top_kind].count("\n") + 1
        bottom_lines = texts[bottom_kind].count("\n") + 1
        second = self._second_row_scale(styles)
        size = {"primary": 1.0, "alt": self._japanese_size_ratio(styles)}

        top_height = top_lines * font_size * second * size[top_kind] * LINE_HEIGHT_FACTOR
        bottom_height = bottom_lines * font_size * size[bottom_kind] * LINE_HEIGHT_FACTOR
        total = top_height + font_size * DUAL_ROW_GAP_FACTOR + bottom_height
        return [
            (top_kind, -total / 2 + top_height / 2, second),
            (bottom_kind, total / 2 - bottom_height / 2, 1.0),
        ]

    def _create_dialogue_line(
        self,
        block: LyricBlock,
        kind: str = "primary",
        y_offset: float = 0.0,
        scale: float = 1.0,
    ) -> str:
        """Create a Dialogue line for a subtitle block.

        Args:
            block: The lyric block to convert
            kind: ``primary`` (block text) or ``alt`` (Japanese alt text)
            y_offset: Vertical shift in PlayRes pixels (stacked rows)
            scale: Font size factor for this row

        Returns:
            ASS Dialogue line string
        """
        # Build text with inline styles and effects
        if kind == "alt":
            text = self._alt_karaoke_text(block)
            shown = block.alt_text or ""
        elif block.has_word_timings() and len(block.word_timings) > 0:
            # Word-by-word karaoke effect
            text = self._apply_karaoke_effect(block)
            shown = block.text
        else:
            # Original text handling
            raw_text = block.text.upper() if self.uppercase else block.text
            text = escape_ass_text(raw_text).replace("\n", "\\N")
            shown = block.text

        if kind == "alt":
            _, _, styles = self._style_context(block)
            scale *= self._japanese_scale(styles)
        return self._dialogue(
            block, text, shown, y_offset=y_offset, scale=scale, alt=kind == "alt"
        )

    def _style_context(self, block: LyricBlock) -> Tuple[str, Dict, Dict]:
        """``(style_name, base_styles, resolved_styles)`` of a block."""
        style_name = "Default"
        # Base styles should always include defaults
        base_styles = self._merge_styles(
            DEFAULT_GLOBAL_STYLES, self.lyrics_model.global_styles
        )
        if block.group:
            style_name = self._group_style_name(block.group)
            # Get base styles for comparison (defaults + global + group)
            group_styles = self.lyrics_model.get_group_styles(block.group)
            base_styles = self._merge_styles(
                DEFAULT_GLOBAL_STYLES, self.lyrics_model.global_styles, group_styles
            )
        # Resolve block styles (global -> group -> individual)
        return style_name, base_styles, self.lyrics_model.resolve_block_styles(block)

    def _row_font_family(self, styles: Dict, shown: str, alt: bool = False) -> str:
        """Font of a row: the Japanese font for the Japanese (alt) rows, else
        the style font (or the Japanese font if it has no kanji to show)."""
        japanese_font = japanese_row_styles(styles)["font_family"]
        if alt:
            return japanese_font
        family = styles.get("font_family") or DEFAULT_GLOBAL_STYLES["font_family"]
        if family in LATIN_ONLY_FONTS and self._has_japanese(shown):
            return japanese_font
        return family

    @classmethod
    def _japanese_size_ratio(cls, styles: Dict) -> float:
        """Japanese text size (``ja_font_size``) relative to the romaji size;
        1.0 when it is unset (same as romaji)."""
        ja_size = styles.get("ja_font_size")
        if ja_size in (None, ""):
            return 1.0
        font_size = cls._non_negative_int(styles.get("font_size"), 72) or 72
        return (cls._non_negative_int(ja_size, font_size) or font_size) / font_size

    @classmethod
    def _japanese_scale(cls, styles: Dict) -> float:
        """Size factor of Japanese rows: the Japanese size (``ja_font_size``,
        or the romaji size), with every Japanese font at the same visual
        kanji size."""
        from src.core.text_measure import kanji_size_factor

        return cls._japanese_size_ratio(styles) * kanji_size_factor(
            japanese_row_styles(styles)["font_family"], DEFAULT_JAPANESE_FONT
        )

    @staticmethod
    def _second_row_scale(styles: Dict) -> float:
        """Shrink factor of the top row in "both" mode. With an explicit
        Japanese size each row keeps exactly the size set for it."""
        if styles.get("ja_font_size") not in (None, ""):
            return 1.0
        return DUAL_SECOND_ROW_SCALE

    def _dialogue(
        self,
        block: LyricBlock,
        text: str,
        shown: str,
        *,
        x_offset: float = 0.0,
        y_offset: float = 0.0,
        scale: float = 1.0,
        alt: bool = False,
    ) -> str:
        """One Dialogue event of a block: its window, style, position and text.

        ``text`` is the ASS text (karaoke tags included), ``shown`` the plain
        text (to pick a CJK font when needed), ``alt`` marks a Japanese row.
        """
        # Convert timings (apply either legacy shift or pre-roll)
        shifted_start, shifted_end, _ = self._get_effective_dialogue_times(block)

        # Clamp to avoid negative times in ASS
        if shifted_end <= 0:
            # Entire subtitle would end before 0:00; skip it.
            return ""

        start_time = self._seconds_to_ass_time(shifted_start)
        end_time = self._seconds_to_ass_time(shifted_end)
        style_name, base_styles, resolved_styles = self._style_context(block)
        # Japanese rows: their own font/colors/outline/shadow become overrides.
        row_styles = japanese_row_styles(resolved_styles) if alt else resolved_styles
        if alt:
            # The Japanese size comes in through ``scale`` (see _japanese_scale).
            row_styles["font_size"] = resolved_styles.get("font_size")

        ass_tags = self._build_ass_tags(
            block, row_styles, base_styles, y_offset=y_offset, x_offset=x_offset
        )

        row_tags = []
        if scale != 1.0:
            font_size = self._non_negative_int(resolved_styles.get("font_size"), 72)
            row_tags.append(f"\\fs{max(1, round(font_size * scale))}")
        family = self._row_font_family(resolved_styles, shown, alt=alt)
        if family != row_styles.get("font_family"):
            row_tags.append(f"\\fn{family}")
        if row_tags:
            text = "{" + "".join(row_tags) + "}" + text

        if ass_tags:
            text = f"{ass_tags}{text}"

        # Build dialogue line
        return f"Dialogue: 0,{start_time},{end_time},{style_name},,0,0,0,,{text}"

    def _ruby_dialogue_lines(self, block: LyricBlock) -> Optional[List[str]]:
        """Both versions in columns: each Japanese chunk over its romaji words.

        Every column is its own pair of events, centred on the same x, so
        ``静寂`` sits exactly over ``seijaku``. Columns are as wide as the
        wider of the two texts (romaji words spread out under long Japanese,
        like furigana). ``None`` when the block cannot be split into columns
        (no word timings, different line counts); the caller then stacks the
        two full rows instead.
        """
        words = block.get_words()
        if not block.word_timings or len(words) != len(block.word_timings):
            return None
        from src.core.dual_lyrics import alt_groups
        from src.core.text_measure import text_ink, text_width

        lines = alt_groups(
            block.text,
            [(wt.start_time, wt.end_time) for wt in block.word_timings],
            block.alt_text or "",
        )
        if not lines:
            return None

        _, _, styles = self._style_context(block)
        font_size = self._non_negative_int(styles.get("font_size"), 72) or 72
        second = self._second_row_scale(styles)
        alt_scale = (second if self.alt_on_top else 1.0) * self._japanese_scale(styles)
        primary_scale = 1.0 if self.alt_on_top else second
        alt_size = max(1, round(font_size * alt_scale))
        primary_size = max(1, round(font_size * primary_scale))
        primary_family = self._row_font_family(styles, block.text)
        alt_family = self._row_font_family(styles, block.alt_text or "", alt=True)

        # Vertical: the two rows of a line sit right on top of each other.
        # Spacing comes from the real glyph ink (not the font's line box,
        # which is mostly empty space), plus room for both outlines.
        border = self._non_negative_int(styles.get("stroke_width"), 2)
        alt_border = self._non_negative_int(
            japanese_row_styles(styles).get("stroke_width"), border
        )
        row_gap = border + alt_border + font_size * RUBY_ROW_GAP_FACTOR
        line_gap = border + alt_border + font_size * RUBY_LINE_GAP_FACTOR

        def row_text(groups, alt: bool) -> str:
            if alt:
                text = "".join(g.alt_text for g in groups)
            else:
                text = " ".join(" ".join(words[g.first_word : g.last_word + 1]) for g in groups)
            return text.upper() if self.uppercase else text

        pairs = []  # per line: (top-row ink top, distance between centres, pair height)
        for groups in lines:
            alt_ink = text_ink(row_text(groups, True), alt_family, alt_size)
            primary_ink = text_ink(row_text(groups, False), primary_family, primary_size)
            top_ink, bottom_ink = (
                (alt_ink, primary_ink) if self.alt_on_top else (primary_ink, alt_ink)
            )
            if not any(g.alt_pieces for g in groups):
                # Nothing to draw in the Japanese row of this line.
                lone = primary_ink
                pairs.append((lone[0], 0.0, lone[1] - lone[0], True))
                continue
            distance = top_ink[1] - bottom_ink[0] + row_gap
            height = distance + bottom_ink[1] - top_ink[0]
            pairs.append((top_ink[0], distance, height, False))
        total_height = sum(p[2] for p in pairs) + line_gap * (len(pairs) - 1)

        space = text_width(" ", primary_family, primary_size)
        events: List[str] = []
        pair_ink_top = -total_height / 2
        for groups, (ink_top, distance, height, lone) in zip(lines, pairs):
            top_y = pair_ink_top - ink_top
            bottom_y = top_y + distance
            pair_ink_top += height + line_gap
            if lone:
                primary_y = alt_y = top_y
            elif self.alt_on_top:
                alt_y, primary_y = top_y, bottom_y
            else:
                primary_y, alt_y = top_y, bottom_y

            columns = []
            for group in groups:
                primary_words = words[group.first_word : group.last_word + 1]
                primary_shown = " ".join(primary_words)
                alt_shown = group.alt_text
                if self.uppercase:
                    primary_shown, alt_shown = primary_shown.upper(), alt_shown.upper()
                width = max(
                    text_width(primary_shown, primary_family, primary_size),
                    text_width(alt_shown, alt_family, alt_size),
                )
                columns.append((group, primary_shown, width))

            line_width = sum(w for _, _, w in columns) + space * (len(columns) - 1)
            x = -line_width / 2
            for group, primary_shown, width in columns:
                center = x + width / 2
                x += width + space
                pieces = self._word_pieces(block, group.first_word, group.last_word)
                events.append(
                    self._dialogue(
                        block,
                        self._kf_text(block, [pieces]),
                        primary_shown,
                        x_offset=center,
                        y_offset=primary_y,
                        scale=primary_scale,
                    )
                )
                if group.alt_pieces:
                    events.append(
                        self._dialogue(
                            block,
                            self._kf_text(block, [group.alt_pieces]),
                            group.alt_text,
                            x_offset=center,
                            y_offset=alt_y,
                            scale=alt_scale,
                            alt=True,
                        )
                    )
        return [event for event in events if event]

    def _furigana_dialogue_lines(self, block: LyricBlock) -> Optional[List[str]]:
        """Japanese text with the sung reading in small kana over each kanji run.

        The reading and its timing come from the romaji (see ``furigana``).
        The line is cut into runs: each kanji run is its own event with its
        reading centred above it, the kana between them are one event each, so
        both rows line up by construction. A reading wider than its kanji may
        overhang a little over neighbouring kana; beyond that the kanji run
        gets extra room. ``None`` when the texts do not line up (the caller
        then shows the plain Japanese row).
        """
        words = block.get_words()
        if not block.word_timings or len(words) != len(block.word_timings):
            return None
        from src.core.furigana import furigana_lines
        from src.core.text_measure import text_ink, text_width

        lines = furigana_lines(
            block.text,
            [(wt.start_time, wt.end_time) for wt in block.word_timings],
            block.alt_text or "",
            syllables=[
                [(s.text, s.start_time, s.end_time) for s in wt.syllables]
                if wt.syllables
                else None
                for wt in block.word_timings
            ],
            reading_text=block.reading_text,
        )
        if not lines:
            return None

        _, _, styles = self._style_context(block)
        font_size = self._non_negative_int(styles.get("font_size"), 72) or 72
        base_scale = self._japanese_scale(styles)
        ruby_scale = base_scale * FURIGANA_SCALE
        base_size = max(1, round(font_size * base_scale))
        ruby_size = max(1, round(font_size * ruby_scale))
        family = self._row_font_family(styles, block.alt_text or "", alt=True)
        border = self._non_negative_int(
            japanese_row_styles(styles).get("stroke_width"),
            self._non_negative_int(styles.get("stroke_width"), 2),
        )
        ruby_gap = 2 * border + font_size * FURIGANA_GAP_FACTOR
        line_gap = 2 * border + font_size * RUBY_LINE_GAP_FACTOR
        overhang = base_size * FURIGANA_OVERHANG_FACTOR

        # Runs of a line: (text, pieces, ruby pieces); whitespace-only runs are
        # blank slots (no event), kana/punctuation between kanji are merged.
        line_runs = []
        for segments in lines:
            runs: List[Tuple[str, list, list]] = []
            for seg in segments:
                blank = not seg.text.strip()
                if seg.ruby or blank or not runs or runs[-1][2] or not runs[-1][0].strip():
                    runs.append((seg.text, list(seg.pieces), list(seg.ruby)))
                else:
                    text, pieces, _ = runs[-1]
                    runs[-1] = (text + seg.text, pieces + list(seg.pieces), [])
            line_runs.append(runs)

        # Vertical: every line keeps room for its readings so the line pitch
        # is even; the reading row sits just above the kanji ink.
        ruby_ink = text_ink("あ", family, ruby_size)
        layout = []  # per line: (ruby y, base y)
        heights = []
        for runs in line_runs:
            line_text = "".join(text for text, _, _ in runs)
            base_ink = text_ink(line_text.strip() or "あ", family, base_size)
            distance = ruby_ink[1] - base_ink[0] + ruby_gap
            heights.append((ruby_ink[0], distance, distance + base_ink[1] - ruby_ink[0]))
        total_height = sum(h[2] for h in heights) + line_gap * (len(heights) - 1)
        ink_top = -total_height / 2
        for top, distance, height in heights:
            ruby_y = ink_top - top
            layout.append((ruby_y, ruby_y + distance))
            ink_top += height + line_gap

        events: List[str] = []
        for runs, (ruby_y, base_y) in zip(line_runs, layout):
            base_widths = [text_width(text, family, base_size) for text, _, _ in runs]
            slots = []
            for index, (_text, _, ruby) in enumerate(runs):
                width = base_widths[index]
                if ruby:
                    ruby_width = text_width(
                        "".join(t for t, _, _ in ruby), family, ruby_size
                    )
                    allow = 0.0
                    for neighbour in (index - 1, index + 1):
                        if neighbour < 0 or neighbour >= len(runs):
                            allow += overhang
                        elif not runs[neighbour][2]:
                            allow += min(overhang, base_widths[neighbour] / 2)
                    width = max(width, ruby_width - allow)
                slots.append(width)

            x = -sum(slots) / 2
            for (text, pieces, ruby), width in zip(runs, slots):
                center = x + width / 2
                x += width
                if not text.strip():
                    continue
                events.append(
                    self._dialogue(
                        block,
                        self._kf_text(block, [pieces]),
                        text,
                        x_offset=center,
                        y_offset=base_y,
                        scale=base_scale,
                        alt=True,
                    )
                )
                if ruby:
                    events.append(
                        self._dialogue(
                            block,
                            self._kf_text(block, [ruby]),
                            "".join(t for t, _, _ in ruby),
                            x_offset=center,
                            y_offset=ruby_y,
                            scale=ruby_scale,
                            alt=True,
                        )
                    )
        return [event for event in events if event]

    def _word_pieces(
        self, block: LyricBlock, first: int, last: int
    ) -> List[Tuple[str, float, float]]:
        """Timed pieces (syllables when known) of words ``first..last``."""
        words = block.get_words()
        pieces = []
        for index in range(first, last + 1):
            timing = block.word_timings[index]
            separator = " " if index < last else ""
            if timing.syllables:
                syllables = [(s.text, s.start_time, s.end_time) for s in timing.syllables]
                text, start, end = syllables[-1]
                syllables[-1] = (text + separator, start, end)
                pieces.extend(syllables)
            else:
                pieces.append(
                    (words[index] + separator, timing.start_time, timing.end_time)
                )
        return pieces

    def _kf_text(self, block: LyricBlock, lines: List[List[Tuple[str, float, float]]]) -> str:
        """Karaoke text for timed pieces (one list per line), relative to the
        block's dialogue start; same waits and fill lead as the main text."""
        _, _, lead_seconds = self._get_effective_dialogue_times(block)
        dialogue_start = block.start_time - lead_seconds
        accumulated_cs = 0
        rendered_lines = []
        for pieces in lines:
            parts = []
            for piece_text, start, end in pieces:
                rel_start_cs = int((start - self.fill_lead_seconds - dialogue_start) * 100)
                wait_cs = max(0, rel_start_cs - accumulated_cs)
                if wait_cs > 0:
                    parts.append(f"{{\\k{wait_cs}}}")
                    accumulated_cs += wait_cs
                duration_cs = max(0, int(round((end - start) * 100)))
                shown = piece_text.upper() if self.uppercase else piece_text
                parts.append(f"{{\\kf{duration_cs}}}{escape_ass_text(shown)}")
                accumulated_cs += duration_cs
            rendered_lines.append("".join(parts))
        return "\\N".join(rendered_lines)

    @staticmethod
    def _has_japanese(text: str) -> bool:
        from src.core.alignment.ja_reading import is_japanese_script

        return is_japanese_script(text or "")

    def _alt_karaoke_text(self, block: LyricBlock) -> str:
        """Japanese alt text with karaoke tags borrowed from the romaji timings.

        Each Japanese token is filled while the romaji morae it matches are
        sung (see ``dual_lyrics.alt_timed_lines``). Without usable timings the
        alt text is shown plain.
        """
        alt = block.alt_text or ""
        timed = None
        words = block.get_words()
        if block.word_timings and len(words) == len(block.word_timings):
            from src.core.dual_lyrics import alt_timed_lines

            timed = alt_timed_lines(
                words,
                [(wt.start_time, wt.end_time) for wt in block.word_timings],
                alt,
            )
        if not timed:
            plain = alt.upper() if self.uppercase else alt
            return escape_ass_text(plain).replace("\n", "\\N")
        return self._kf_text(block, timed)

    def _build_ass_tags(
        self,
        block: LyricBlock,
        styles: Dict,
        base_styles: Dict,
        y_offset: float = 0.0,
        x_offset: float = 0.0,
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

        def differs(key: str) -> bool:
            return styles.get(key) != base_styles.get(key)

        # Font family override (if different from base style)
        if differs("font_family") and styles.get("font_family"):
            tags.append(f"\\fn{styles['font_family']}")

        # Font size override (if different from base style)
        if differs("font_size"):
            tags.append(f"\\fs{self._non_negative_int(styles.get('font_size'), 48)}")

        # Color overrides; override tags don't include alpha
        # \c = sung (primary), \2c = unsung (secondary), \3c = outline
        for key, tag in (
            ("text_color", "\\c"),
            ("karaoke_secondary_color", "\\2c"),
            ("stroke_color", "\\3c"),
        ):
            if differs(key) and styles.get(key):
                color = self._hex_to_ass_color(styles[key], include_alpha=False)
                tags.append(f"{tag}{color}")

        # Outline width and shadow depth overrides
        for key, tag, fallback in (
            ("stroke_width", "\\bord", 2),
            ("shadow", "\\shad", 0),
        ):
            resolved_value = self._non_negative_int(styles.get(key), fallback)
            base_value = self._non_negative_int(base_styles.get(key), fallback)
            if resolved_value != base_value:
                tags.append(f"{tag}{resolved_value}")

        # Position: every block is placed explicitly at its slot centre
        # (or its legacy per-block position). \move replaces \pos for slides.
        position = self.lyrics_model.resolve_block_position(block)
        effects = styles.get("effects", {}) or {}
        slide_enabled = bool((effects.get("slide") or {}).get("enabled"))
        tags.append("\\an5")
        if not slide_enabled:
            x_abs, y_abs = position_to_pixel_coords(position)
            tags.append(f"\\pos({round(x_abs + x_offset)},{round(y_abs + y_offset)})")

        if effects:
            # For pre-roll mode, we want subtitles visible earlier BUT keep
            # word karaoke timing and "end time" consistent.
            #
            # Note: \fad's fade-in is tied to dialogue start, so in pre-roll we
            # disable fade-in (otherwise it would also happen earlier).
            _, _, lead_seconds = self._get_effective_dialogue_times(block)
            preroll_ms = int(lead_seconds * 1000)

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
                    block,
                    slide,
                    position,
                    preroll_ms=preroll_ms,
                    y_offset=y_offset,
                    x_offset=x_offset,
                )
                if slide_tags:
                    tags.extend(slide_tags)

        # Combine all tags
        if tags:
            return "{" + "".join(tags) + "}"
        return ""

    def _build_slide_tags(
        self,
        block: LyricBlock,
        slide_config: Dict,
        position,
        preroll_ms: int = 0,
        y_offset: float = 0.0,
        x_offset: float = 0.0,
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
        base_x, base_y = position_to_pixel_coords(position)
        base_x = round(base_x + x_offset)
        base_y = round(base_y + y_offset)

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
        return deep_merge(*style_dicts)

    @staticmethod
    def _non_negative_int(value, fallback: int) -> int:
        """Coerce a numeric style value to a non-negative int."""
        try:
            return max(0, int(value))
        except (ValueError, TypeError):
            return fallback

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
            return escape_ass_text(fallback_text).replace("\n", "\\N")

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
            for _word in line_words:
                if current_word_idx < len(words):
                    word_to_line[current_word_idx] = line_idx
                    current_word_idx += 1

        for i, (word, timing) in enumerate(zip(words, word_timings)):
            # Calcular tiempo relativo desde el inicio del bloque
            # In pre-roll mode, the dialogue starts earlier, so relative times
            # must include that pre-roll to keep karaoke timing aligned to the
            # original absolute times.
            _, _, lead_seconds = self._get_effective_dialogue_times(block)
            dialogue_start = block.start_time - lead_seconds
            # Fill lead paints ahead of the voice; if it would start before the
            # phrase is visible, the wait clamps to 0 and later words catch up.
            rel_start = timing.start_time - self.fill_lead_seconds - dialogue_start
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

            # Agregar tag de fill progresivo: por sílaba si existen, o por palabra
            if timing.syllables:
                syl_durs = [
                    max(1, int(round(s.duration() * 100)))
                    for s in timing.syllables
                ]
                # Adjust rounding discrepancy to match exact word duration_cs
                diff = duration_cs - sum(syl_durs)
                if diff != 0 and syl_durs:
                    syl_durs[-1] = max(1, syl_durs[-1] + diff)

                syl_parts = []
                for s, dur in zip(timing.syllables, syl_durs):
                    s_text = s.text.upper() if self.uppercase else s.text
                    syl_parts.append(f"{{\\kf{dur}}}{escape_ass_text(s_text)}")

                result_parts.append("".join(syl_parts))
                accumulated_cs += sum(syl_durs)
            else:
                word_out = word.upper() if self.uppercase else word
                result_parts.append(f"{{\\kf{duration_cs}}}{escape_ass_text(word_out)}")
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
