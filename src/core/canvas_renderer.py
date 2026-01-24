"""Canvas renderer for composing video components.

This module provides the CanvasRenderer class that handles the complete
composition of a 16:9 canvas with video/audio components and text overlays.

Phase 2 scope (per PLAN_CANVAS_BASE.md):
- Composition of a full RGBA frame
- Component management (video/audio/text)
- Text overlay rendering using OpenGLTextRenderer (FreeType -> numpy RGBA)

Video frame extraction is intentionally left as TODO for the next phase.
"""

from __future__ import annotations

import logging
import os
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Any, Dict, List, Optional, Tuple

import numpy as np

from src.core.opengl_renderer import (
    FadeEffect,
    HighlightEffect,
    OpenGLRendererError,
    OpenGLTextRenderer,
    SlideEffect,
    TextStyle,
)
from src.core.video_component_renderer import (
    VideoComponentRenderer,
    VideoComponentRendererError,
)

if TYPE_CHECKING:
    from src.models import LyricBlock, LyricsModel

logger = logging.getLogger(__name__)


class CanvasRendererError(Exception):
    """Exception raised when canvas rendering fails."""


class CanvasComponent:
    """Base class for canvas components."""

    def __init__(self, start_time: float = 0.0, end_time: float = 0.0):
        self.start_time = float(start_time)
        self.end_time = float(end_time)

    def is_active(self, current_time: float) -> bool:
        """Check if component is active at given time."""

        return self.start_time <= current_time <= self.end_time


class VideoComponent(CanvasComponent):
    """Video component to be rendered in canvas."""

    def __init__(
        self,
        video_path: str,
        start_time: float = 0.0,
        end_time: float = 0.0,
        position: Tuple[int, int] = (0, 0),
        size: Optional[Tuple[int, int]] = None,
    ):
        super().__init__(start_time, end_time)
        self.video_path = video_path
        self.position = position  # (x, y) top-left corner
        self.size = size  # (width, height) or None for full canvas


class AudioComponent(CanvasComponent):
    """Audio component (affects canvas duration)."""

    def __init__(self, audio_path: str, duration: float):
        super().__init__(0.0, float(duration))
        self.audio_path = audio_path
        self.duration = float(duration)


@dataclass(frozen=True, slots=True)
class _TextLayout:
    align: str
    valign: str
    position_px: Tuple[int, int]


class CanvasRenderer:
    """Renderer for complete canvas composition."""

    # Aspect ratio 16:9
    DEFAULT_WIDTH = 1920
    DEFAULT_HEIGHT = 1080
    ASPECT_RATIO = 16.0 / 9.0
    DEFAULT_BACKGROUND_COLOR = (0, 0, 0)  # Black

    def __init__(
        self,
        width: int = DEFAULT_WIDTH,
        height: int = DEFAULT_HEIGHT,
        background_color: Tuple[int, int, int] = DEFAULT_BACKGROUND_COLOR,
    ):
        self.width = int(width)
        self.height = int(height)
        self.background_color = (
            int(background_color[0]),
            int(background_color[1]),
            int(background_color[2]),
        )

        if self.width <= 0 or self.height <= 0:
            raise CanvasRendererError("Canvas size must be positive.")

        # Initialize text renderer (style set per-block).
        try:
            self.text_renderer = OpenGLTextRenderer()
        except OpenGLRendererError as e:
            raise CanvasRendererError(f"Failed to initialize text renderer: {e}") from e

        # Components
        self.video_component: Optional[VideoComponent] = None
        self._video_renderer: Optional[VideoComponentRenderer] = None
        self.audio_component: Optional[AudioComponent] = None
        self.lyrics_model: Optional[LyricsModel] = None

        logger.info("CanvasRenderer initialized: %sx%s", self.width, self.height)

    # ---------- Component API ----------

    def set_video_component(
        self,
        video_path: str,
        position: Tuple[int, int] = (0, 0),
        size: Optional[Tuple[int, int]] = None,
    ) -> None:
        """Set video component."""

        from src.utils.media_utils import get_duration

        duration = get_duration(video_path)
        self.video_component = VideoComponent(
            video_path=video_path,
            start_time=0.0,
            end_time=duration,
            position=position,
            size=size,
        )
        try:
            # Use larger cache and more aggressive quantization for preview speed
            # (especially useful when generating preview videos)
            self._video_renderer = VideoComponentRenderer(
                video_path,
                cache_size=200,  # Larger cache for preview generation
                time_quantum=1.0 / 8.0,  # Match preview FPS for better cache hits
            )
        except VideoComponentRendererError as e:
            self._video_renderer = None
            raise CanvasRendererError(
                f"Failed to initialize video renderer: {e}"
            ) from e
        logger.info("Video component set: %s at %s", video_path, position)

    def set_audio_component(self, audio_path: str) -> None:
        """Set audio component (determines canvas duration)."""

        from src.utils.media_utils import get_duration

        duration = get_duration(audio_path)
        self.audio_component = AudioComponent(audio_path, duration)
        logger.info("Audio component set: %s, duration: %ss", audio_path, duration)

    def set_lyrics_model(self, lyrics_model: Optional[LyricsModel]) -> None:
        """Set lyrics model for text rendering."""

        self.lyrics_model = lyrics_model
        logger.debug("Lyrics model set")

    def get_duration(self) -> float:
        """Get canvas duration in seconds."""

        if self.video_component:
            return float(self.video_component.end_time)
        if self.audio_component:
            return float(self.audio_component.duration)
        return 0.0

    # ---------- Rendering ----------

    def render_frame(self, current_time: float) -> np.ndarray:
        """Render complete canvas frame at given time."""

        current_time = float(current_time)

        # Initialize frame with background color (opaque)
        frame = np.zeros((self.height, self.width, 4), dtype=np.uint8)
        frame[:, :, 0] = self.background_color[0]
        frame[:, :, 1] = self.background_color[1]
        frame[:, :, 2] = self.background_color[2]
        frame[:, :, 3] = 255

        # Render video component if active
        if self.video_component and self.video_component.is_active(current_time):
            video_frame = self._render_video_component(current_time)
            if video_frame is not None:
                frame = self._composite_frames(
                    frame, video_frame, self.video_component.position
                )

        # Render all active text blocks
        if self.lyrics_model:
            active_blocks = self._get_active_blocks(current_time)
            for block in active_blocks:
                overlay = self._render_text_block(block, current_time)
                if overlay is not None:
                    overlay_frame, overlay_pos = overlay
                    frame = self._composite_frames(frame, overlay_frame, overlay_pos)

        return frame

    def _render_video_component(self, current_time: float) -> Optional[np.ndarray]:
        """Render video component at given time.

        Uses VideoComponentRenderer (FFmpeg + PNG -> numpy RGBA).
        """

        if not self.video_component or not self._video_renderer:
            return None

        output_size = self.video_component.size
        if output_size is None:
            output_size = (self.width, self.height)

        try:
            return self._video_renderer.extract_frame(
                current_time, output_size=output_size
            )
        except VideoComponentRendererError as e:
            logger.warning("Video frame extraction failed: %s", e)
            return None

    def _normalize_styles(self, styles: Dict[str, Any]) -> Dict[str, Any]:
        """Normalize and validate styles dict to ensure all required fields exist.

        This ensures the style format matches what the video processor expects.

        Returns:
            Normalized styles dict with all required fields
        """
        normalized = styles.copy() if styles else {}

        # Ensure required fields with defaults
        normalized.setdefault("text_color", "#FFFFFF")
        normalized.setdefault("font_family", "Arial")
        normalized.setdefault("font_size", 48)
        normalized.setdefault("position", "Abajo")
        normalized.setdefault("stroke_width", 0)
        normalized.setdefault("stroke_color", "#000000")
        normalized.setdefault("effects", {})

        # Normalize effects sub-dict
        if not isinstance(normalized.get("effects"), dict):
            normalized["effects"] = {}
        effects = normalized["effects"]
        effects.setdefault("fade_in", 0.0)
        effects.setdefault("fade_out", 0.0)
        effects.setdefault("slide", None)
        effects.setdefault("highlight", None)

        return normalized

    def _render_text_block(
        self, block: "LyricBlock", current_time: float
    ) -> Optional[Tuple[np.ndarray, Tuple[int, int]]]:
        """Render a lyric block at given time into an overlay RGBA frame.

        Important: this returns a *tight* overlay (bounding box) plus its
        top-left position inside the canvas. This avoids rendering a full-canvas
        RGBA buffer per text block (significant perf/memory win for preview).
        """

        if not self.lyrics_model:
            return None

        # Resolve and normalize styles to ensure consistent format
        raw_styles = self.lyrics_model.resolve_block_styles(block) or {}
        styles = self._normalize_styles(raw_styles)

        # Debug: log resolved styles for troubleshooting
        logger.debug(
            "Rendering block id=%d, text=%r, font_family=%r, font_size=%d, position=%s",
            block.id,
            str(block.text)[:30],
            styles.get("font_family"),
            styles.get("font_size"),
            styles.get("position"),
        )

        # Calculate block progress (0.0-1.0)
        block_duration = max(float(block.duration()), 0.001)
        block_progress = (
            float(current_time) - float(block.start_time)
        ) / block_duration
        block_progress = max(0.0, min(1.0, block_progress))

        # Extract style parameters
        font_family = str(styles.get("font_family", "Arial"))
        font_size = int(styles.get("font_size", 48))
        text_color = self._parse_color_rgba(styles.get("text_color", "#FFFFFF"))

        # Optional stroke
        stroke_width = int(styles.get("stroke_width", 0) or 0)
        stroke_color = self._parse_color_rgba(styles.get("stroke_color", "#000000"))

        # Position / alignment
        layout = self._calculate_layout(styles.get("position", "Abajo"))

        # Font path resolution
        font_path_cfg = styles.get("font_path")
        font_path = (
            Path(font_path_cfg)
            if isinstance(font_path_cfg, (str, os.PathLike))
            and str(font_path_cfg).strip()
            else self._resolve_font_path(font_family)
        )
        if font_path is None or not font_path.exists():
            # Try fallback fonts before giving up
            logger.warning(
                "Could not resolve font for family=%r, trying fallbacks", font_family
            )
            for fallback_family in ["Arial", "DejaVu Sans", "Liberation Sans"]:
                font_path = self._resolve_font_path(fallback_family)
                if font_path and font_path.exists():
                    logger.info("Using fallback font: %s", fallback_family)
                    break
            if font_path is None or not font_path.exists():
                logger.error(
                    "Failed to resolve any font for block text=%r. Skipping render.",
                    str(block.text)[:50],
                )
                return None

        # Effects
        effects_config: Dict[str, Any] = styles.get("effects", {}) or {}
        fade, slide, highlight = self._calculate_effects(
            effects_config, block_progress, block_duration, text=str(block.text)
        )

        # Render text using OpenGLTextRenderer into a tight overlay.
        try:
            self.text_renderer.set_style(
                TextStyle(
                    font_path=font_path,
                    font_size_px=font_size,
                    color=text_color,
                    stroke_width_px=stroke_width,
                    stroke_color=stroke_color,
                )
            )

            overlay_frame = self.text_renderer.render_text(
                text=str(block.text),
                canvas_size=None,  # auto-size to bounding box
                position_px=(0, 0),
                align="left",
                valign="top",
                background=(0, 0, 0, 0),
                fade=fade,
                # Apply slide as an external position offset to avoid clipping
                # inside the tight bounding box.
                slide=None,
                highlight=highlight,
            )

            if overlay_frame is None or overlay_frame.size == 0:
                logger.warning(
                    "Empty overlay frame for block text=%r", str(block.text)[:50]
                )
                return None

            overlay_pos = self._compute_overlay_position(
                overlay_size=(int(overlay_frame.shape[1]), int(overlay_frame.shape[0])),
                layout=layout,
                slide=slide,
            )

            return overlay_frame, overlay_pos
        except Exception as e:
            logger.error("Error rendering text block: %s", e, exc_info=True)
            # Don't let one block failure stop the entire render
            return None

    def _compute_overlay_position(
        self,
        *,
        overlay_size: Tuple[int, int],
        layout: _TextLayout,
        slide: SlideEffect,
    ) -> Tuple[int, int]:
        """Compute top-left overlay position from layout and slide."""

        overlay_w, overlay_h = int(overlay_size[0]), int(overlay_size[1])

        # Anchor base
        if layout.align == "left":
            base_x = 0 + int(layout.position_px[0])
        elif layout.align == "right":
            base_x = self.width + int(layout.position_px[0])
        else:  # center
            base_x = (self.width // 2) + int(layout.position_px[0])

        if layout.valign == "top":
            base_y = 0 + int(layout.position_px[1])
        elif layout.valign == "bottom":
            base_y = self.height + int(layout.position_px[1])
        else:  # middle
            base_y = (self.height // 2) + int(layout.position_px[1])

        # Convert anchor to top-left
        if layout.align == "left":
            x = base_x
        elif layout.align == "right":
            x = base_x - overlay_w
        else:
            x = base_x - (overlay_w // 2)

        if layout.valign == "top":
            y = base_y
        elif layout.valign == "bottom":
            y = base_y - overlay_h
        else:
            y = base_y - (overlay_h // 2)

        # Slide: match OpenGLTextRenderer semantics (offset * (1 - progress))
        progress = max(0.0, min(1.0, float(slide.progress)))
        dx = int(round(float(slide.offset_px[0]) * (1.0 - progress)))
        dy = int(round(float(slide.offset_px[1]) * (1.0 - progress)))

        return (int(x + dx), int(y + dy))

    def _get_active_blocks(self, current_time: float) -> List["LyricBlock"]:
        """Get active blocks at given time."""

        if not self.lyrics_model:
            return []

        active: List["LyricBlock"] = []
        for block in self.lyrics_model.get_blocks():
            if float(block.start_time) <= current_time <= float(block.end_time):
                active.append(block)
        return active

    # ---------- Composition ----------

    def _composite_frames(
        self,
        base_frame: np.ndarray,
        overlay_frame: np.ndarray,
        position: Tuple[int, int] = (0, 0),
    ) -> np.ndarray:
        """Composite overlay frame over base frame."""

        if overlay_frame is None or overlay_frame.size == 0:
            return base_frame

        if base_frame.dtype != np.uint8 or overlay_frame.dtype != np.uint8:
            raise CanvasRendererError("Frames must be uint8 RGBA arrays.")

        if base_frame.ndim != 3 or base_frame.shape[2] != 4:
            raise CanvasRendererError("base_frame must have shape (H, W, 4).")
        if overlay_frame.ndim != 3 or overlay_frame.shape[2] != 4:
            raise CanvasRendererError("overlay_frame must have shape (H, W, 4).")

        overlay_height, overlay_width = overlay_frame.shape[:2]
        x, y = int(position[0]), int(position[1])

        # Calculate valid region
        x_start = max(0, x)
        y_start = max(0, y)
        x_end = min(self.width, x + overlay_width)
        y_end = min(self.height, y + overlay_height)

        if x_start >= x_end or y_start >= y_end:
            return base_frame  # Overlay is outside canvas

        # Calculate offsets in overlay
        overlay_x_start = x_start - x
        overlay_y_start = y_start - y
        overlay_x_end = overlay_x_start + (x_end - x_start)
        overlay_y_end = overlay_y_start + (y_end - y_start)

        # Extract regions
        base_region = base_frame[y_start:y_end, x_start:x_end]
        overlay_region = overlay_frame[
            overlay_y_start:overlay_y_end, overlay_x_start:overlay_x_end
        ]

        # Alpha compositing (straight alpha)
        overlay_alpha = overlay_region[:, :, 3].astype(np.float32) / 255.0
        overlay_alpha_3 = overlay_alpha[:, :, None]

        base_rgb = base_region[:, :, :3].astype(np.float32)
        over_rgb = overlay_region[:, :, :3].astype(np.float32)

        out_rgb = over_rgb * overlay_alpha_3 + base_rgb * (1.0 - overlay_alpha_3)
        base_region[:, :, :3] = np.clip(out_rgb + 0.5, 0, 255).astype(np.uint8)

        # Update alpha channel
        base_alpha = base_region[:, :, 3].astype(np.float32) / 255.0
        out_a = overlay_alpha + base_alpha * (1.0 - overlay_alpha)
        base_region[:, :, 3] = np.clip(out_a * 255.0 + 0.5, 0, 255).astype(np.uint8)

        return base_frame

    # ---------- Helpers ----------

    def _parse_color_rgba(self, color_value: Any) -> Tuple[int, int, int, int]:
        """Parse color from hex string or tuple into RGBA."""

        if isinstance(color_value, (tuple, list)):
            if len(color_value) == 4:
                r, g, b, a = color_value
                return (int(r), int(g), int(b), int(a))
            if len(color_value) == 3:
                r, g, b = color_value
                return (int(r), int(g), int(b), 255)

        if not isinstance(color_value, str):
            return (255, 255, 255, 255)

        s = color_value.strip().lstrip("#")
        try:
            if len(s) == 8:
                r = int(s[0:2], 16)
                g = int(s[2:4], 16)
                b = int(s[4:6], 16)
                a = int(s[6:8], 16)
                return (r, g, b, a)
            if len(s) == 6:
                r = int(s[0:2], 16)
                g = int(s[2:4], 16)
                b = int(s[4:6], 16)
                return (r, g, b, 255)
            if len(s) == 3:
                r = int(s[0] * 2, 16)
                g = int(s[1] * 2, 16)
                b = int(s[2] * 2, 16)
                return (r, g, b, 255)
        except Exception:
            pass

        return (255, 255, 255, 255)

    def _calculate_layout(self, position_config: Any) -> _TextLayout:
        """Calculate text layout from configuration.

        Supported:
        - "Arriba"/"Top": centered, top with margin
        - "Centro"/"Center": centered, middle
        - "Abajo"/"Bottom": centered, bottom with margin
        - dict: {"x": 0-100, "y": 0-100} where x affects a pixel offset and y affects vertical offset.
        """

        margin_top = max(20, int(self.height * 0.05))
        margin_bottom = max(50, int(self.height * 0.08))

        if isinstance(position_config, dict):
            x_percent = max(0, min(100, float(position_config.get("x", 50))))
            y_percent = max(0, min(100, float(position_config.get("y", 80))))
            # Use center alignment; x_percent becomes a pixel offset from center.
            x_px = int(round((x_percent - 50.0) / 100.0 * self.width))
            # y_percent: 0 top, 100 bottom -> convert to an offset from top.
            y_px = int(round((y_percent / 100.0) * self.height))
            return _TextLayout(align="center", valign="top", position_px=(x_px, y_px))

        if isinstance(position_config, str):
            p = position_config.strip().lower()
            if p in ("centro", "center", "middle"):
                return _TextLayout(align="center", valign="middle", position_px=(0, 0))
            if p in ("arriba", "top"):
                return _TextLayout(
                    align="center", valign="top", position_px=(0, margin_top)
                )
            if p in ("abajo", "bottom"):
                # bottom margin via negative y offset with valign='bottom'
                return _TextLayout(
                    align="center", valign="bottom", position_px=(0, -margin_bottom)
                )

        # Fallback: bottom
        return _TextLayout(
            align="center", valign="bottom", position_px=(0, -margin_bottom)
        )

    def _calculate_effects(
        self,
        effects_config: Dict[str, Any],
        block_progress: float,
        block_duration: float,
        *,
        text: str,
    ) -> Tuple[FadeEffect, SlideEffect, HighlightEffect]:
        """Calculate renderer effects based on config and block progress."""

        cfg = effects_config or {}

        # Fade in/out
        fade_in_duration = float(cfg.get("fade_in", 0.0) or 0.0)
        fade_out_duration = float(cfg.get("fade_out", 0.0) or 0.0)

        alpha = 1.0
        if fade_in_duration > 0 or fade_out_duration > 0:
            alpha = 1.0
            if fade_in_duration > 0 and block_progress < (
                fade_in_duration / block_duration
            ):
                denom = max(fade_in_duration / block_duration, 1e-6)
                alpha = block_progress / denom

            fade_out_start = (
                1.0 - (fade_out_duration / block_duration)
                if block_duration > 0
                else 1.0
            )
            if fade_out_duration > 0 and block_progress > fade_out_start:
                denom = max(fade_out_duration / block_duration, 1e-6)
                alpha = (1.0 - block_progress) / denom

            alpha = max(0.0, min(1.0, alpha))

        fade = FadeEffect(alpha=alpha)

        # Slide
        slide_type = cfg.get("slide")
        slide_progress = max(
            0.0, min(1.0, float(cfg.get("slide_progress", block_progress)))
        )

        offset_px = (0, 0)
        if isinstance(slide_type, str) and slide_type.strip():
            t = slide_type.strip().lower()
            dist = int(cfg.get("slide_distance_px", 80) or 80)
            if t in ("left", "izquierda"):
                offset_px = (-dist, 0)
            elif t in ("right", "derecha"):
                offset_px = (dist, 0)
            elif t in ("up", "arriba"):
                offset_px = (0, -dist)
            elif t in ("down", "abajo"):
                offset_px = (0, dist)

        slide = SlideEffect(offset_px=offset_px, progress=slide_progress)

        # Highlight
        highlight_cfg = cfg.get("highlight")
        highlight = HighlightEffect(start=0, end=0)
        if isinstance(highlight_cfg, dict) and text:
            highlight_start = float(highlight_cfg.get("start_time", 0.0) or 0.0)
            highlight_end = float(highlight_cfg.get("end_time", 1.0) or 1.0)

            if block_progress < highlight_start:
                hprog = 0.0
            elif block_progress > highlight_end:
                hprog = 1.0
            else:
                rng = max(highlight_end - highlight_start, 1e-6)
                hprog = (block_progress - highlight_start) / rng

            hprog = max(0.0, min(1.0, hprog))
            end_idx = int(round(len(text) * hprog))
            color = self._parse_color_rgba(highlight_cfg.get("color", "#FFE63C"))
            highlight = HighlightEffect(start=0, end=end_idx, color=color)

        return fade, slide, highlight

    def _resolve_font_path(self, font_family: str) -> Optional[Path]:
        """Best-effort font path resolution for common OSes.

        Returns:
            Path to font file if found, None otherwise
        """
        family = (font_family or "").strip().lower()
        if not family:
            family = "arial"

        logger.debug("Resolving font path for family=%r", font_family)

        # Common direct mappings
        windows_map: Dict[str, List[str]] = {
            "arial": ["arial.ttf", "arialbd.ttf"],
            "verdana": ["verdana.ttf", "verdanab.ttf"],
            "times new roman": ["times.ttf", "timesbd.ttf"],
            "tahoma": ["tahoma.ttf"],
            "segoe ui": ["segoeui.ttf", "segoeuib.ttf"],
            "calibri": ["calibri.ttf", "calibrib.ttf"],
        }

        linux_map: Dict[str, List[str]] = {
            "dejavu sans": ["DejaVuSans.ttf"],
            "arial": ["DejaVuSans.ttf"],  # fallback
        }

        mac_map: Dict[str, List[str]] = {
            "arial": ["Arial.ttf"],
            "helvetica": ["Helvetica.ttc", "Helvetica.ttf"],
        }

        def first_existing(base: Path, candidates: List[str]) -> Optional[Path]:
            for name in candidates:
                p = base / name
                if p.exists():
                    return p
            return None

        # Windows
        if sys.platform.startswith("win"):
            fonts_dir = Path(os.environ.get("WINDIR", "C:\\Windows")) / "Fonts"
            candidates = windows_map.get(family, [])
            # Try fuzzy: if family matches a key substring, include those candidates too.
            for k, vals in windows_map.items():
                if family in k or k in family:
                    candidates = candidates + vals
            candidates = list(dict.fromkeys(candidates))  # dedupe preserving order
            p = first_existing(fonts_dir, candidates) if candidates else None
            if p:
                return p

        # macOS
        if sys.platform == "darwin":
            dirs = [Path("/System/Library/Fonts"), Path("/Library/Fonts")]
            candidates = mac_map.get(family, [])
            for k, vals in mac_map.items():
                if family in k or k in family:
                    candidates = candidates + vals
            candidates = list(dict.fromkeys(candidates))
            for d in dirs:
                p = first_existing(d, candidates) if candidates else None
                if p:
                    return p

        # Linux
        dirs = [
            Path("/usr/share/fonts/truetype/dejavu"),
            Path("/usr/share/fonts"),
            Path.home() / ".fonts",
        ]
        candidates = linux_map.get(family, ["DejaVuSans.ttf"])
        for d in dirs:
            p = first_existing(d, candidates)
            if p:
                logger.debug("Resolved font %r -> %s", font_family, p)
                return p

        logger.warning("Could not resolve font path for family=%r", font_family)
        return None

    def cleanup(self) -> None:
        """Clean up resources."""

        if getattr(self, "_video_renderer", None) is not None:
            try:
                self._video_renderer.cleanup()
            except Exception:
                pass
        self._video_renderer = None

        if getattr(self, "text_renderer", None) is not None:
            try:
                self.text_renderer.cleanup()
            except Exception:
                pass
        logger.debug("CanvasRenderer cleaned up")
