"""OpenGL + FreeType based text rendering utilities.

This module provides a small, self-contained renderer that:
- Rasterizes text using FreeType (via freetype-py)
- Produces RGBA numpy arrays suitable for composition / video rendering
- Provides basic karaoke-friendly effects (fade, slide, highlight)
- Supports a simple stroke (outline) around the text

Notes
-----
Despite the name, the main output is a CPU-side numpy RGBA buffer. An optional
`to_gl_texture()` helper is provided to upload this buffer to an OpenGL texture
when an active GL context exists.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Optional, Sequence, Tuple, Union

import numpy as np


class OpenGLRendererError(Exception):
    """Raised when text rendering fails or required dependencies are missing."""


RGBA = Tuple[int, int, int, int]
Point = Tuple[int, int]


@dataclass(frozen=True, slots=True)
class TextStyle:
    """Basic style parameters for text rendering."""

    font_path: Union[str, Path]
    font_size_px: int = 48
    color: RGBA = (255, 255, 255, 255)
    stroke_width_px: int = 0
    stroke_color: RGBA = (0, 0, 0, 255)
    dpi: int = 72
    line_spacing: float = 1.0


@dataclass(frozen=True, slots=True)
class FadeEffect:
    """Fade effect applied to final alpha (0..1)."""

    alpha: float = 1.0


@dataclass(frozen=True, slots=True)
class SlideEffect:
    """Slide effect: text starts offset and moves into final position.

    - offset_px: where the text starts (relative to final position)
    - progress: 0..1, where 0 = fully offset, 1 = at final position
    """

    offset_px: Point = (0, 0)
    progress: float = 1.0


@dataclass(frozen=True, slots=True)
class HighlightEffect:
    """Highlight a character range [start, end) using an alternate color."""

    start: int = 0
    end: int = 0
    color: RGBA = (255, 230, 60, 255)


def _clamp01(x: float) -> float:
    if x < 0.0:
        return 0.0
    if x > 1.0:
        return 1.0
    return x


def _require_freetype():
    try:
        import freetype  # type: ignore

        return freetype
    except Exception as e:  # pragma: no cover
        raise OpenGLRendererError(
            "FreeType bindings are not available. Install `freetype-py`."
        ) from e


def _rgba_tuple(color: Sequence[int]) -> RGBA:
    if len(color) != 4:
        raise OpenGLRendererError("Color must be an RGBA tuple with 4 integers.")
    r, g, b, a = (int(color[0]), int(color[1]), int(color[2]), int(color[3]))
    return (
        max(0, min(255, r)),
        max(0, min(255, g)),
        max(0, min(255, b)),
        max(0, min(255, a)),
    )


def _alpha_blend_region(dst: np.ndarray, src_rgba: np.ndarray) -> None:
    """Alpha blend src into dst in-place (straight alpha)."""

    if dst.size == 0:
        return
    if dst.shape != src_rgba.shape:
        raise OpenGLRendererError("Blend region shape mismatch.")

    # Work in float for correctness; these regions are typically small glyphs.
    dst_f = dst.astype(np.float32) / 255.0
    src_f = src_rgba.astype(np.float32) / 255.0

    src_a = src_f[..., 3:4]
    dst_a = dst_f[..., 3:4]

    out_a = src_a + dst_a * (1.0 - src_a)
    out_rgb = src_f[..., :3] * src_a + dst_f[..., :3] * (1.0 - src_a)

    out = np.concatenate([out_rgb, out_a], axis=-1)
    dst[:] = np.clip(out * 255.0 + 0.5, 0, 255).astype(np.uint8)


def _dilate_mask(mask: np.ndarray, radius_px: int) -> np.ndarray:
    """Simple max-filter dilation implemented with numpy shifts."""

    if radius_px <= 0:
        return mask
    if mask.ndim != 2:
        raise OpenGLRendererError("Mask must be 2D.")

    h, w = mask.shape
    out = mask.copy()
    r = int(radius_px)

    # Diamond-ish dilation by shifts within radius.
    for dy in range(-r, r + 1):
        for dx in range(-r, r + 1):
            if dx == 0 and dy == 0:
                continue
            if abs(dx) + abs(dy) > r:
                continue

            y0_src = max(0, -dy)
            y1_src = min(h, h - dy)
            x0_src = max(0, -dx)
            x1_src = min(w, w - dx)

            y0_dst = max(0, dy)
            y1_dst = min(h, h + dy)
            x0_dst = max(0, dx)
            x1_dst = min(w, w + dx)

            if y0_src >= y1_src or x0_src >= x1_src:
                continue

            out[y0_dst:y1_dst, x0_dst:x1_dst] = np.maximum(
                out[y0_dst:y1_dst, x0_dst:x1_dst], mask[y0_src:y1_src, x0_src:x1_src]
            )

    return out


class OpenGLTextRenderer:
    """Render text into an RGBA numpy array using FreeType."""

    def __init__(self, style: Optional[TextStyle] = None):
        self._freetype = _require_freetype()
        self._style: Optional[TextStyle] = None
        self._face = None
        self._glyph_cache: dict[Tuple[str, int, int], dict] = {}

        if style is not None:
            self.set_style(style)

    @property
    def style(self) -> TextStyle:
        if self._style is None:
            raise OpenGLRendererError("Renderer style not set. Call set_style().")
        return self._style

    def set_style(self, style: TextStyle) -> None:
        font_path = Path(style.font_path)
        if not font_path.exists():
            raise OpenGLRendererError(f"Font not found: {font_path}")
        if style.font_size_px <= 0:
            raise OpenGLRendererError("font_size_px must be > 0.")

        try:
            face = self._freetype.Face(str(font_path))
            # Prefer pixel sizes for predictable results.
            face.set_pixel_sizes(0, int(style.font_size_px))
        except Exception as e:
            raise OpenGLRendererError(f"Failed to load font: {font_path}") from e

        self._style = TextStyle(
            font_path=font_path,
            font_size_px=int(style.font_size_px),
            color=_rgba_tuple(style.color),
            stroke_width_px=int(style.stroke_width_px),
            stroke_color=_rgba_tuple(style.stroke_color),
            dpi=int(style.dpi),
            line_spacing=float(style.line_spacing),
        )
        self._face = face
        self._glyph_cache.clear()

    def measure_text(self, text: str) -> Tuple[int, int]:
        """Return (width, height) required to render `text` with current style."""

        if self._face is None:
            raise OpenGLRendererError("Renderer not initialized. Call set_style().")
        lines = text.splitlines() or [""]

        asc, desc, line_h = self._get_metrics_px()
        line_h = int(round(line_h * max(0.1, self.style.line_spacing)))
        widths = [self._measure_line_px(line) for line in lines]
        w = max(widths) if widths else 0
        h = max(1, len(lines)) * line_h

        # Add padding for stroke / descenders.
        pad = max(2, self.style.stroke_width_px + 2)
        return (w + pad * 2, h + pad * 2 + int(round(desc)))

    def render_text(
        self,
        text: str,
        *,
        canvas_size: Optional[Tuple[int, int]] = None,
        position_px: Point = (0, 0),
        align: str = "left",
        valign: str = "top",
        background: RGBA = (0, 0, 0, 0),
        fade: Optional[FadeEffect] = None,
        slide: Optional[SlideEffect] = None,
        highlight: Optional[HighlightEffect] = None,
    ) -> np.ndarray:
        """Render `text` to an RGBA numpy buffer (H, W, 4) uint8.

        Args:
            canvas_size: Optional (width, height). If None, auto-sized to text.
            position_px: Top-left offset inside the canvas.
            align: 'left'|'center'|'right' within the canvas.
            valign: 'top'|'middle'|'bottom' within the canvas.
            background: RGBA background fill (defaults transparent).
            fade: Global alpha multiplier.
            slide: Slide effect applied as additional position offset.
            highlight: Optional character range highlight.
        """

        if self._face is None:
            raise OpenGLRendererError("Renderer not initialized. Call set_style().")

        fade = fade or FadeEffect(1.0)
        slide = slide or SlideEffect((0, 0), 1.0)
        highlight = highlight or HighlightEffect(0, 0, (0, 0, 0, 0))

        fade_alpha = _clamp01(float(fade.alpha))
        slide_progress = _clamp01(float(slide.progress))
        slide_dx = int(round(slide.offset_px[0] * (1.0 - slide_progress)))
        slide_dy = int(round(slide.offset_px[1] * (1.0 - slide_progress)))

        if canvas_size is None:
            w, h = self.measure_text(text)
        else:
            w, h = int(canvas_size[0]), int(canvas_size[1])
            if w <= 0 or h <= 0:
                raise OpenGLRendererError("canvas_size must be positive.")

        bg = np.array(_rgba_tuple(background), dtype=np.uint8)
        canvas = np.zeros((h, w, 4), dtype=np.uint8)
        canvas[:] = bg

        # Layout
        pad = max(2, self.style.stroke_width_px + 2)
        asc, desc, line_h_raw = self._get_metrics_px()
        line_h = int(round(line_h_raw * max(0.1, self.style.line_spacing)))
        lines = text.splitlines() or [""]
        line_widths = [self._measure_line_px(line) for line in lines]
        block_w = max(line_widths) if line_widths else 0
        block_h = len(lines) * line_h

        # Vertical alignment adjusts base Y (top of text block).
        if valign == "top":
            base_y = pad + position_px[1]
        elif valign in {"middle", "center"}:
            base_y = (h - block_h) // 2 + position_px[1]
        elif valign == "bottom":
            base_y = h - block_h - pad + position_px[1]
        else:
            raise OpenGLRendererError("valign must be 'top', 'middle', or 'bottom'.")

        # Slide affects final position.
        base_y += slide_dy
        base_x_global = pad + position_px[0] + slide_dx

        # First pass: build a full text mask (for stroke) and also render fill.
        mask = np.zeros((h, w), dtype=np.uint8)
        global_char_index = 0

        for li, line in enumerate(lines):
            line_w = line_widths[li] if li < len(line_widths) else 0
            if align == "left":
                line_x = base_x_global
            elif align == "center":
                line_x = (w - line_w) // 2 + position_px[0] + slide_dx
            elif align == "right":
                line_x = w - line_w - pad + position_px[0] + slide_dx
            else:
                raise OpenGLRendererError("align must be 'left', 'center', or 'right'.")

            baseline_y = base_y + li * line_h + int(round(asc))
            pen_x = int(line_x)
            prev_glyph_index: Optional[int] = None

            for ch in line:
                glyph = self._get_glyph(ch)
                if glyph["empty"]:
                    # Advance for whitespace.
                    pen_x += glyph["advance"]
                    global_char_index += 1
                    prev_glyph_index = glyph["glyph_index"]
                    continue

                # Kerning
                if (
                    prev_glyph_index is not None
                    and self._face.has_kerning
                    and glyph["glyph_index"] is not None
                ):
                    try:
                        kern = self._face.get_kerning(
                            prev_glyph_index, glyph["glyph_index"]
                        )
                        pen_x += int(round(kern.x / 64.0))
                    except Exception:
                        pass

                x = pen_x + glyph["left"]
                y = baseline_y - glyph["top"]

                bmp = glyph["bitmap"]
                gh, gw = bmp.shape

                # Clip
                x0 = max(0, x)
                y0 = max(0, y)
                x1 = min(w, x + gw)
                y1 = min(h, y + gh)
                if x0 < x1 and y0 < y1:
                    sx0 = x0 - x
                    sy0 = y0 - y
                    sx1 = sx0 + (x1 - x0)
                    sy1 = sy0 + (y1 - y0)

                    glyph_mask = bmp[sy0:sy1, sx0:sx1]
                    mask[y0:y1, x0:x1] = np.maximum(mask[y0:y1, x0:x1], glyph_mask)

                    # Fill color possibly overridden by highlight.
                    if highlight.start <= global_char_index < highlight.end:
                        fill = _rgba_tuple(highlight.color)
                    else:
                        fill = self.style.color

                    src = np.zeros((y1 - y0, x1 - x0, 4), dtype=np.uint8)
                    src[..., 0] = fill[0]
                    src[..., 1] = fill[1]
                    src[..., 2] = fill[2]

                    # Alpha = (glyph_mask * fill_alpha) / 255
                    fill_a = int(fill[3])
                    src[..., 3] = (
                        (glyph_mask.astype(np.uint16) * fill_a) // 255
                    ).astype(np.uint8)

                    _alpha_blend_region(canvas[y0:y1, x0:x1], src)

                pen_x += glyph["advance"]
                global_char_index += 1
                prev_glyph_index = glyph["glyph_index"]

            # Account for newline in global indexing (keeps a stable mapping).
            if li < len(lines) - 1:
                global_char_index += 1

        # Stroke pass (under the fill): generate outline mask and blend.
        if self.style.stroke_width_px > 0 and self.style.stroke_color[3] > 0:
            dilated = _dilate_mask(mask, self.style.stroke_width_px)
            outline = np.clip(
                dilated.astype(np.int16) - mask.astype(np.int16), 0, 255
            ).astype(np.uint8)
            if np.any(outline):
                sr, sg, sb, sa = self.style.stroke_color
                stroke = np.zeros_like(canvas)
                stroke[..., 0] = sr
                stroke[..., 1] = sg
                stroke[..., 2] = sb
                stroke[..., 3] = ((outline.astype(np.uint16) * int(sa)) // 255).astype(
                    np.uint8
                )
                # Blend stroke under current canvas content:
                # We approximate by blending stroke into a copy with background,
                # then blending current canvas over it. For typical use, this is fine.
                under = np.zeros_like(canvas)
                under[:] = bg
                _alpha_blend_region(under, stroke)
                _alpha_blend_region(under, canvas)
                canvas = under

        # Fade effect (scale alpha)
        if fade_alpha < 1.0:
            canvas = canvas.copy()
            canvas[..., 3] = np.clip(
                canvas[..., 3].astype(np.float32) * fade_alpha + 0.5, 0, 255
            ).astype(np.uint8)

        return canvas

    def to_gl_texture(self, rgba: np.ndarray) -> int:
        """Upload an RGBA buffer to an OpenGL texture and return texture id.

        Requires an active OpenGL context.
        """

        try:
            from OpenGL import GL  # type: ignore
        except Exception as e:  # pragma: no cover
            raise OpenGLRendererError("PyOpenGL is not available.") from e

        if rgba.ndim != 3 or rgba.shape[2] != 4 or rgba.dtype != np.uint8:
            raise OpenGLRendererError("Expected rgba with shape (H, W, 4) uint8.")

        h, w, _ = rgba.shape
        tex = GL.glGenTextures(1)
        GL.glBindTexture(GL.GL_TEXTURE_2D, tex)
        GL.glTexParameteri(GL.GL_TEXTURE_2D, GL.GL_TEXTURE_MIN_FILTER, GL.GL_LINEAR)
        GL.glTexParameteri(GL.GL_TEXTURE_2D, GL.GL_TEXTURE_MAG_FILTER, GL.GL_LINEAR)
        GL.glTexParameteri(GL.GL_TEXTURE_2D, GL.GL_TEXTURE_WRAP_S, GL.GL_CLAMP_TO_EDGE)
        GL.glTexParameteri(GL.GL_TEXTURE_2D, GL.GL_TEXTURE_WRAP_T, GL.GL_CLAMP_TO_EDGE)
        GL.glPixelStorei(GL.GL_UNPACK_ALIGNMENT, 1)
        GL.glTexImage2D(
            GL.GL_TEXTURE_2D,
            0,
            GL.GL_RGBA,
            w,
            h,
            0,
            GL.GL_RGBA,
            GL.GL_UNSIGNED_BYTE,
            rgba.tobytes(),
        )
        GL.glBindTexture(GL.GL_TEXTURE_2D, 0)
        return int(tex)

    def cleanup(self) -> None:
        """Release cached resources.

        This renderer primarily holds CPU-side caches (glyph bitmaps) and a
        FreeType face. Calling this method is safe and makes subsequent use
        require re-setting the style.
        """

        self._glyph_cache.clear()
        self._face = None

    # -------- Internals --------

    def _get_metrics_px(self) -> Tuple[float, float, float]:
        """Return (ascender_px, descender_px_abs, line_height_px)."""

        assert self._face is not None
        size = self._face.size
        if size is None:
            # Fallback to font size if size isn't available.
            fs = float(self.style.font_size_px)
            return (0.8 * fs, 0.2 * fs, fs)

        # size.metrics is already a SizeMetrics object, not an object with .metrics
        try:
            metrics = size.metrics
            if metrics is None:
                raise AttributeError
        except (AttributeError, TypeError):
            # Fallback if metrics access fails
            fs = float(self.style.font_size_px)
            return (0.8 * fs, 0.2 * fs, fs)

        # 26.6 units -> pixels
        asc = metrics.ascender / 64.0
        desc = abs(metrics.descender / 64.0)
        height = metrics.height / 64.0
        if height <= 0:
            height = float(self.style.font_size_px)
        return (float(asc), float(desc), float(height))

    def _measure_line_px(self, line: str) -> int:
        assert self._face is not None
        pen_x = 0
        prev_glyph_index: Optional[int] = None

        for ch in line:
            glyph = self._get_glyph(ch)
            if (
                prev_glyph_index is not None
                and self._face.has_kerning
                and glyph["glyph_index"] is not None
            ):
                try:
                    kern = self._face.get_kerning(
                        prev_glyph_index, glyph["glyph_index"]
                    )
                    pen_x += int(round(kern.x / 64.0))
                except Exception:
                    pass
            pen_x += glyph["advance"]
            prev_glyph_index = glyph["glyph_index"]
        return int(pen_x)

    def _get_glyph(self, ch: str) -> dict:
        """Return cached glyph rasterization for a single character."""

        assert self._face is not None
        style = self.style
        key = (ch, style.font_size_px, 1)
        cached = self._glyph_cache.get(key)
        if cached is not None:
            return cached

        # Render to grayscale bitmap
        try:
            glyph_index = self._face.get_char_index(ord(ch))
            flags = self._freetype.FT_LOAD_RENDER | self._freetype.FT_LOAD_TARGET_NORMAL
            self._face.load_char(ch, flags)
            g = self._face.glyph
            bmp = g.bitmap
            width, rows = int(bmp.width), int(bmp.rows)
            if width == 0 or rows == 0:
                out = {
                    "empty": True,
                    "advance": int(round(g.advance.x / 64.0)),
                    "left": int(g.bitmap_left),
                    "top": int(g.bitmap_top),
                    "bitmap": np.zeros((0, 0), dtype=np.uint8),
                    "glyph_index": int(glyph_index)
                    if glyph_index is not None
                    else None,
                }
            else:
                # Handle different freetype-py buffer formats
                # Some versions return bytes, others return a list
                buffer_data = bmp.buffer
                if isinstance(buffer_data, list):
                    # Convert list to numpy array directly
                    buf = np.array(buffer_data, dtype=np.uint8)
                elif isinstance(buffer_data, (bytes, bytearray)):
                    # Use frombuffer for bytes-like objects
                    buf = np.frombuffer(buffer_data, dtype=np.uint8)
                else:
                    # Try to convert to array
                    buf = np.array(buffer_data, dtype=np.uint8)

                # FreeType bitmap is row-major, 8-bit grayscale.
                bitmap = buf.reshape(rows, width).copy()
                out = {
                    "empty": False,
                    "advance": int(round(g.advance.x / 64.0)),
                    "left": int(g.bitmap_left),
                    "top": int(g.bitmap_top),
                    "bitmap": bitmap,
                    "glyph_index": int(glyph_index)
                    if glyph_index is not None
                    else None,
                }
        except Exception as e:
            raise OpenGLRendererError(f"Failed to render glyph: {repr(ch)}") from e

        self._glyph_cache[key] = out
        return out
