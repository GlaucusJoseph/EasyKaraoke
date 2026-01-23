"""OpenGL renderer for text rendering with styles and effects.

This module provides the core OpenGL-based text rendering functionality
that will be used by both the preview widget and the video generator.
It uses FreeType for font rendering to ensure compatibility with FFmpeg.
"""

from __future__ import annotations

import logging
import platform
from pathlib import Path
from typing import Optional, Tuple

import numpy as np

try:
    from OpenGL import GL
    from OpenGL.GL import shaders
    OPENGL_AVAILABLE = True
except ImportError:
    OPENGL_AVAILABLE = False
    GL = None
    shaders = None

try:
    import freetype
    FREETYPE_AVAILABLE = True
except ImportError:
    FREETYPE_AVAILABLE = False
    freetype = None

# Configure logging
logger = logging.getLogger(__name__)


class OpenGLRendererError(Exception):
    """Exception raised when OpenGL rendering fails."""

    pass


class OpenGLTextRenderer:
    """Renderer OpenGL para texto con estilos y efectos.

    Esta clase maneja el renderizado de texto usando OpenGL y FreeType,
    garantizando compatibilidad visual con FFmpeg que también usa FreeType.
    """

    # Default video settings
    DEFAULT_VIDEO_WIDTH = 1920
    DEFAULT_VIDEO_HEIGHT = 1080

    def __init__(self, width: int = DEFAULT_VIDEO_WIDTH, height: int = DEFAULT_VIDEO_HEIGHT):
        """Inicializar renderer con resolución.

        Args:
            width: Ancho del canvas de renderizado en píxeles
            height: Alto del canvas de renderizado en píxeles

        Raises:
            OpenGLRendererError: Si OpenGL o FreeType no están disponibles
        """
        if not OPENGL_AVAILABLE:
            raise OpenGLRendererError(
                "PyOpenGL is not installed. Please install it: pip install PyOpenGL PyOpenGL-accelerate"
            )

        if not FREETYPE_AVAILABLE:
            raise OpenGLRendererError(
                "FreeType is not installed. Please install it: pip install freetype-py"
            )

        self.width = width
        self.height = height
        self.face_cache: dict[tuple[str, int], any] = {}  # Cache de fuentes cargadas

        # OpenGL context state (will be initialized when needed)
        self._initialized = False
        self._fbo = None
        self._texture = None

        logger.info(f"OpenGLTextRenderer initialized: {width}x{height}")

    def _load_font(self, font_path: str, size: int):
        """Cargar fuente con FreeType.

        Args:
            font_path: Ruta al archivo de fuente
            size: Tamaño de fuente en píxeles

        Returns:
            Face de FreeType cargada
        """
        cache_key = (font_path, size)
        if cache_key not in self.face_cache:
            try:
                face = freetype.Face(font_path)
                face.set_char_size(size * 64)  # FreeType usa unidades de 1/64
                self.face_cache[cache_key] = face
                logger.debug(f"Loaded font: {font_path} at size {size}")
            except Exception as e:
                logger.error(f"Failed to load font {font_path}: {e}")
                raise OpenGLRendererError(f"Could not load font: {font_path}") from e

        return self.face_cache[cache_key]

    def _resolve_font_path(self, font_name: str) -> Optional[str]:
        """Resolver ruta de fuente desde nombre.

        Args:
            font_name: Nombre de la fuente (ej: "Arial", "Times New Roman")

        Returns:
            Ruta al archivo de fuente, o None si no se encuentra
        """
        system = platform.system()

        # Common font name to filename mappings
        font_mappings = {
            "Arial": ["arial.ttf", "Arial.ttf", "ArialMT.ttf"],
            "Times New Roman": ["times.ttf", "Times.ttf", "TimesNewRoman.ttf"],
            "Courier New": ["cour.ttf", "Courier.ttf", "CourierNew.ttf"],
            "Verdana": ["verdana.ttf", "Verdana.ttf"],
            "Georgia": ["georgia.ttf", "Georgia.ttf"],
            "Comic Sans MS": ["comic.ttf", "ComicSansMS.ttf"],
            "Impact": ["impact.ttf", "Impact.ttf"],
            "Calibri": ["calibri.ttf", "Calibri.ttf"],
        }

        # Try to get font filenames for the requested font
        font_filenames = font_mappings.get(
            font_name, [f"{font_name.lower()}.ttf", f"{font_name}.ttf"]
        )

        if system == "Windows":
            # Windows font directories
            font_dirs = [
                Path("C:/Windows/Fonts"),
                Path.home() / "AppData/Local/Microsoft/Windows/Fonts",
            ]

            for font_dir in font_dirs:
                if not font_dir.exists():
                    continue

                for font_filename in font_filenames:
                    font_path = font_dir / font_filename
                    if font_path.exists():
                        logger.debug(f"Resolved font '{font_name}' to: {font_path}")
                        return str(font_path)

            # Fallback: try to find any .ttf font in Windows/Fonts
            fallback_fonts = ["arial.ttf", "calibri.ttf", "segoeui.ttf", "tahoma.ttf"]
            for fallback in fallback_fonts:
                fallback_path = Path("C:/Windows/Fonts") / fallback
                if fallback_path.exists():
                    logger.warning(
                        f"Could not find font '{font_name}', using fallback: {fallback_path}"
                    )
                    return str(fallback_path)

        elif system == "Darwin":  # macOS
            font_dirs = [
                Path("/System/Library/Fonts"),
                Path("/Library/Fonts"),
                Path.home() / "Library/Fonts",
            ]

            for font_dir in font_dirs:
                if not font_dir.exists():
                    continue

                for font_filename in font_filenames:
                    font_path = font_dir / font_filename
                    if font_path.exists():
                        logger.debug(f"Resolved font '{font_name}' to: {font_path}")
                        return str(font_path)

        elif system == "Linux":
            font_dirs = [
                Path("/usr/share/fonts/truetype"),
                Path("/usr/share/fonts/TTF"),
                Path.home() / ".fonts",
            ]

            for font_dir in font_dirs:
                if not font_dir.exists():
                    continue

                # On Linux, fonts are often in subdirectories
                for font_path in font_dir.rglob("*.ttf"):
                    if any(
                        fn.lower() in font_path.name.lower() for fn in font_filenames
                    ):
                        logger.debug(f"Resolved font '{font_name}' to: {font_path}")
                        return str(font_path)

        # If all else fails, return None
        logger.warning(f"Could not resolve font path for '{font_name}'")
        return None

    def render_text(
        self,
        text: str,
        font_family: str,
        font_size: int,
        color: Tuple[int, int, int],
        position: Tuple[int, int],
        stroke_color: Tuple[int, int, int] = (0, 0, 0),
        stroke_width: int = 2,
        effects: Optional[dict] = None,
    ) -> np.ndarray:
        """Renderizar texto a array numpy (RGBA).

        Args:
            text: Texto a renderizar
            font_family: Familia de fuente
            font_size: Tamaño de fuente en píxeles
            color: Color RGB del texto (0-255)
            position: Posición (x, y) en píxeles
            stroke_color: Color RGB del contorno (0-255)
            stroke_width: Ancho del contorno en píxeles
            effects: Diccionario con efectos a aplicar (fade, slide, highlight)

        Returns:
            Array numpy de forma (height, width, 4) con valores RGBA (0-255)
        """
        if not text:
            # Retornar canvas transparente
            return np.zeros((self.height, self.width, 4), dtype=np.uint8)

        logger.debug(
            f"Rendering text: '{text}' at {position} with font {font_family} size {font_size}"
        )

        # Resolver ruta de fuente
        font_path = self._resolve_font_path(font_family)
        if not font_path:
            logger.warning(f"Could not resolve font '{font_family}', skipping text render")
            return np.zeros((self.height, self.width, 4), dtype=np.uint8)

        # Cargar fuente
        try:
            face = self._load_font(font_path, font_size)
        except OpenGLRendererError as e:
            logger.error(f"Failed to load font: {e}")
            return np.zeros((self.height, self.width, 4), dtype=np.uint8)

        # Aplicar efectos de posición (slide)
        final_position = position
        if effects and "slide" in effects:
            slide_type = effects.get("slide")
            slide_progress = effects.get("slide_progress", 1.0)
            final_position = self.apply_slide_effect(position, slide_type, slide_progress)

        # Aplicar efectos de color (highlight)
        final_color = color
        if effects and "highlight" in effects:
            highlight_progress = effects.get("highlight_progress", 0.0)
            final_color = self.apply_highlight_effect(color, effects["highlight"], highlight_progress)

        # Renderizar texto con FreeType
        text_bitmap, text_width, text_height, baseline = self._render_text_bitmap(
            face, text, font_size, stroke_width
        )

        if text_bitmap is None:
            return np.zeros((self.height, self.width, 4), dtype=np.uint8)

        # Crear canvas RGBA
        frame = np.zeros((self.height, self.width, 4), dtype=np.uint8)

        # Calcular posición final (ajustar para baseline)
        x, y = final_position
        # Ajustar y para baseline (el baseline retornado ya incluye padding)
        # Necesitamos ajustar para que el texto se posicione correctamente
        y += baseline - (stroke_width + 2)  # Ajustar por padding

        # Aplicar stroke primero (si existe)
        if stroke_width > 0:
            stroke_bitmap = self._render_text_stroke(face, text, font_size, stroke_width)
            if stroke_bitmap is not None:
                # El stroke debe tener las mismas dimensiones que el texto
                stroke_height, stroke_width_actual = stroke_bitmap.shape
                self._blit_bitmap(
                    frame, stroke_bitmap, x, y, stroke_color, stroke_width_actual, stroke_height
                )

        # Aplicar texto sobre el stroke
        self._blit_bitmap(frame, text_bitmap, x, y, final_color, text_width, text_height)

        # Aplicar efectos de fade
        if effects:
            fade_progress = effects.get("fade_progress", 1.0)
            if fade_progress < 1.0:
                frame = self.apply_fade_effect(frame, fade_progress)

        return frame

    def _render_text_bitmap(
        self, face, text: str, font_size: int, stroke_width: int
    ) -> Tuple[Optional[np.ndarray], int, int, int]:
        """Renderizar texto a bitmap usando FreeType.

        Args:
            face: FreeType Face cargada
            text: Texto a renderizar
            font_size: Tamaño de fuente
            stroke_width: Ancho del stroke (para calcular padding)

        Returns:
            Tupla (bitmap, width, height, baseline) donde bitmap es array numpy
        """
        try:
            # Configurar renderizado
            face.set_char_size(font_size * 64)  # FreeType usa unidades de 1/64

            # Calcular dimensiones del texto
            pen_x = 0
            pen_y = 0
            max_width = 0
            line_height = 0
            max_ascent = 0
            max_descent = 0
            glyphs = []
            line_count = 1

            # Primera pasada: calcular métricas de línea
            face.load_char("M")  # Cargar un carácter para obtener métricas de línea
            line_metrics = face.size
            line_height_pixels = (line_metrics.height >> 6) or font_size
            line_ascent = (line_metrics.ascender >> 6) or int(font_size * 0.8)
            line_descent = abs((line_metrics.descender >> 6)) or int(font_size * 0.2)

            # Procesar cada carácter
            for char in text:
                if char == "\n":
                    # Nueva línea
                    max_width = max(max_width, pen_x)
                    pen_x = 0
                    pen_y += int(line_height_pixels * 1.2)  # Line spacing
                    line_count += 1
                    continue

                # Cargar glyph
                face.load_char(char)
                glyph = face.glyph
                bitmap = glyph.bitmap

                # Obtener métricas
                metrics = glyph.metrics
                width = metrics.width >> 6  # Convertir de unidades 1/64 a píxeles
                height = metrics.height >> 6
                bearing_x = glyph.bitmap_left
                bearing_y = glyph.bitmap_top
                advance = metrics.horiAdvance >> 6

                # Actualizar dimensiones
                max_ascent = max(max_ascent, bearing_y)
                max_descent = max(max_descent, height - bearing_y)
                max_width = max(max_width, pen_x + bearing_x + width)

                glyphs.append(
                    {
                        "bitmap": bitmap,
                        "x": pen_x + bearing_x,
                        "y": pen_y + line_ascent - bearing_y,
                        "width": bitmap.width,
                        "height": bitmap.rows,
                    }
                )

                pen_x += advance

            # Calcular dimensiones finales
            max_width = max(max_width, pen_x)
            # Altura total = altura de primera línea + altura de líneas adicionales
            text_height = line_ascent + line_descent + int((line_count - 1) * line_height_pixels * 1.2)
            baseline = line_ascent

            # Agregar padding para stroke
            padding = stroke_width + 2
            total_width = max_width + (padding * 2)
            total_height = text_height + (padding * 2)

            # Crear bitmap
            bitmap_array = np.zeros((total_height, total_width), dtype=np.uint8)

            # Renderizar glyphs
            for glyph_info in glyphs:
                bitmap = glyph_info["bitmap"]
                x = glyph_info["x"] + padding
                y = glyph_info["y"] + padding
                width = glyph_info["width"]
                height = glyph_info["height"]

                # Copiar bitmap del glyph
                if width > 0 and height > 0:
                    # Asegurar que no exceda los límites
                    y_end = min(y + height, total_height)
                    x_end = min(x + width, total_width)
                    h = y_end - y
                    w = x_end - x

                    if h > 0 and w > 0:
                        # FreeType bitmap puede tener padding, copiar solo la parte válida
                        bitmap_data = np.array(bitmap.buffer, dtype=np.uint8).reshape(
                            (bitmap.rows, bitmap.width)
                        )
                        bitmap_array[y:y_end, x:x_end] = np.maximum(
                            bitmap_array[y:y_end, x:x_end],
                            bitmap_data[:h, :w],
                        )

            return bitmap_array, total_width, total_height, baseline + padding

        except Exception as e:
            logger.error(f"Error rendering text bitmap: {e}", exc_info=True)
            return None, 0, 0, 0

    def _render_text_stroke(
        self, face, text: str, font_size: int, stroke_width: int
    ) -> Optional[np.ndarray]:
        """Renderizar stroke/outline del texto.

        Args:
            face: FreeType Face cargada
            text: Texto a renderizar
            font_size: Tamaño de fuente
            stroke_width: Ancho del stroke

        Returns:
            Bitmap con el stroke renderizado
        """
        if stroke_width <= 0:
            return None

        try:
            # Renderizar texto base
            text_bitmap, width, height, baseline = self._render_text_bitmap(
                face, text, font_size, 0
            )

            if text_bitmap is None:
                return None

            # Aplicar dilatación morfológica para crear stroke
            from scipy import ndimage

            # Crear kernel circular para stroke
            kernel_size = stroke_width * 2 + 1
            y, x = np.ogrid[:kernel_size, :kernel_size]
            center = kernel_size // 2
            kernel = (x - center) ** 2 + (y - center) ** 2 <= (stroke_width) ** 2
            kernel = kernel.astype(np.uint8)

            # Dilatar el bitmap
            stroke_bitmap = ndimage.binary_dilation(text_bitmap > 0, structure=kernel).astype(
                np.uint8
            ) * 255

            return stroke_bitmap

        except ImportError:
            # Si scipy no está disponible, usar método simple
            logger.warning("scipy not available, using simple stroke rendering")
            return self._render_text_stroke_simple(face, text, font_size, stroke_width)
        except Exception as e:
            logger.error(f"Error rendering stroke: {e}", exc_info=True)
            return None

    def _render_text_stroke_simple(
        self, face, text: str, font_size: int, stroke_width: int
    ) -> Optional[np.ndarray]:
        """Renderizar stroke usando método simple (sin scipy).

        Args:
            face: FreeType Face cargada
            text: Texto a renderizar
            font_size: Tamaño de fuente
            stroke_width: Ancho del stroke

        Returns:
            Bitmap con el stroke renderizado
        """
        # Renderizar texto base
        text_bitmap, width, height, baseline = self._render_text_bitmap(face, text, font_size, 0)

        if text_bitmap is None:
            return None

        # Crear bitmap para stroke con padding adicional
        padding = stroke_width + 2
        stroke_bitmap = np.zeros(
            (height + padding * 2, width + padding * 2), dtype=np.uint8
        )

        # Renderizar texto en múltiples posiciones alrededor para crear stroke
        offsets = []
        for dx in range(-stroke_width, stroke_width + 1):
            for dy in range(-stroke_width, stroke_width + 1):
                # Usar distancia euclidiana para crear stroke circular
                distance = np.sqrt(dx * dx + dy * dy)
                if distance <= stroke_width:
                    offsets.append((dx, dy))

        # Aplicar cada offset
        text_padded = np.zeros(
            (height + padding * 2, width + padding * 2), dtype=np.uint8
        )
        text_padded[padding : padding + height, padding : padding + width] = text_bitmap

        for dx, dy in offsets:
            if dx == 0 and dy == 0:
                continue
            # Shift del texto y combinar
            shifted = np.roll(np.roll(text_padded, dy, axis=0), dx, axis=1)
            stroke_bitmap = np.maximum(stroke_bitmap, shifted)

        # Extraer región original (sin padding extra)
        return stroke_bitmap[padding : padding + height, padding : padding + width]

    def _blit_bitmap(
        self,
        canvas: np.ndarray,
        bitmap: np.ndarray,
        x: int,
        y: int,
        color: Tuple[int, int, int],
        width: int,
        height: int,
    ):
        """Copiar bitmap a canvas en posición específica con color.

        Args:
            canvas: Canvas RGBA donde copiar
            bitmap: Bitmap fuente (grayscale)
            x: Posición X
            y: Posición Y
            color: Color RGB a aplicar
            width: Ancho del bitmap
            height: Alto del bitmap
        """
        canvas_height, canvas_width = canvas.shape[:2]

        # Calcular región válida
        x_start = max(0, x)
        y_start = max(0, y)
        x_end = min(canvas_width, x + width)
        y_end = min(canvas_height, y + height)

        if x_start >= x_end or y_start >= y_end:
            return  # Fuera de los límites

        # Calcular offsets en el bitmap
        bitmap_x_start = x_start - x
        bitmap_y_start = y_start - y
        bitmap_x_end = bitmap_x_start + (x_end - x_start)
        bitmap_y_end = bitmap_y_start + (y_end - y_start)

        # Extraer región del bitmap
        bitmap_region = bitmap[bitmap_y_start:bitmap_y_end, bitmap_x_start:bitmap_x_end]

        # Aplicar color y alpha
        r, g, b = color
        alpha = bitmap_region.astype(np.float32) / 255.0

        # Blend con canvas existente (alpha compositing)
        canvas_region = canvas[y_start:y_end, x_start:x_end].copy()
        canvas_alpha = canvas_region[:, :, 3].astype(np.float32) / 255.0

        # Alpha compositing: out = src * src_alpha + dst * (1 - src_alpha)
        # Para cada canal RGB
        for i, channel_value in enumerate([r, g, b]):
            src_channel = channel_value * alpha
            dst_channel = canvas_region[:, :, i].astype(np.float32) * canvas_alpha
            combined_channel = src_channel + dst_channel * (1 - alpha)
            canvas[y_start:y_end, x_start:x_end, i] = np.clip(combined_channel, 0, 255).astype(
                np.uint8
            )

        # Combinar alphas: out_alpha = src_alpha + dst_alpha * (1 - src_alpha)
        combined_alpha = alpha + canvas_alpha * (1 - alpha)
        canvas[y_start:y_end, x_start:x_end, 3] = np.clip(combined_alpha * 255, 0, 255).astype(
            np.uint8
        )

    def _apply_effects(self, frame: np.ndarray, effects: dict) -> np.ndarray:
        """Aplicar efectos al frame.

        Args:
            frame: Frame RGBA a modificar
            effects: Diccionario con efectos

        Returns:
            Frame modificado
        """
        result = frame.copy()

        # Aplicar fade si está presente
        if "fade_progress" in effects:
            result = self.apply_fade_effect(result, effects["fade_progress"])

        return result

    def apply_fade_effect(self, frame: np.ndarray, progress: float) -> np.ndarray:
        """Aplicar efecto fade in/out.

        Args:
            frame: Frame RGBA
            progress: Progreso del fade (0.0 = transparente, 1.0 = opaco)

        Returns:
            Frame con fade aplicado
        """
        if progress <= 0.0:
            # Completamente transparente
            result = frame.copy()
            result[:, :, 3] = 0
            return result
        elif progress >= 1.0:
            # Completamente opaco
            return frame

        # Aplicar alpha multiplicativo
        result = frame.copy()
        result[:, :, 3] = (result[:, :, 3] * progress).astype(np.uint8)
        return result

    def apply_slide_effect(
        self, position: Tuple[int, int], slide_type: str, progress: float
    ) -> Tuple[int, int]:
        """Calcular posición con efecto slide.

        Args:
            position: Posición final (x, y)
            slide_type: Tipo de slide ("left", "right", "up", "down", "center")
            progress: Progreso del slide (0.0 = inicio, 1.0 = final)

        Returns:
            Nueva posición (x, y) calculada
        """
        x, y = position

        if slide_type == "left":
            # Deslizar desde la izquierda
            x = int(x - (self.width * (1 - progress)))
        elif slide_type == "right":
            # Deslizar desde la derecha
            x = int(x + (self.width * (1 - progress)))
        elif slide_type == "up":
            # Deslizar desde arriba
            y = int(y - (self.height * (1 - progress)))
        elif slide_type == "down":
            # Deslizar desde abajo
            y = int(y + (self.height * (1 - progress)))
        elif slide_type == "center":
            # Deslizar desde el centro (zoom in)
            # TODO: Implementar zoom
            pass

        return (x, y)

    def apply_highlight_effect(
        self,
        color: Tuple[int, int, int],
        highlight_config: dict,
        progress: float,
    ) -> Tuple[int, int, int]:
        """Calcular color con efecto highlight.

        Args:
            color: Color base RGB (0-255)
            highlight_config: Configuración del highlight
                - highlight_color: Color RGB del highlight
                - highlight_progress: Progreso del highlight (0.0-1.0)
            progress: Progreso del efecto (0.0-1.0)

        Returns:
            Color RGB modificado
        """
        base_r, base_g, base_b = color
        highlight_color = highlight_config.get("highlight_color", (255, 255, 0))
        highlight_r, highlight_g, highlight_b = highlight_color
        highlight_progress = highlight_config.get("highlight_progress", 0.0)

        # Interpolar entre color base y highlight según progress
        if progress <= highlight_progress:
            # Usar color highlight
            t = progress / highlight_progress if highlight_progress > 0 else 0
            r = int(base_r + (highlight_r - base_r) * t)
            g = int(base_g + (highlight_g - base_g) * t)
            b = int(base_b + (highlight_b - base_b) * t)
        else:
            # Volver a color base
            t = (progress - highlight_progress) / (1.0 - highlight_progress) if highlight_progress < 1.0 else 0
            r = int(highlight_r + (base_r - highlight_r) * t)
            g = int(highlight_g + (base_g - highlight_g) * t)
            b = int(highlight_b + (base_b - highlight_b) * t)

        return (r, g, b)

    def cleanup(self):
        """Limpiar recursos OpenGL."""
        # TODO: Limpiar FBOs, texturas, shaders, etc.
        self.face_cache.clear()
        self._initialized = False
        logger.debug("OpenGLTextRenderer cleaned up")
