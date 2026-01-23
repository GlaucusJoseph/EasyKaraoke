"""OpenGL preview widget for video with subtitles.

This widget uses QOpenGLWidget to render video preview with subtitles
using the same OpenGL renderer that will be used for final video generation.
"""

from __future__ import annotations

import logging
from typing import TYPE_CHECKING, Optional

# PySide6 imports (will be migrated from PyQt6)
try:
    from PySide6.QtCore import QTimer, Signal
    from PySide6.QtOpenGL import QOpenGLContext
    from PySide6.QtOpenGLWidgets import QOpenGLWidget

    PYSIDE6_AVAILABLE = True
except ImportError:
    # Fallback temporal a PyQt6 durante migración
    try:
        from PyQt6.QtCore import QTimer
        from PyQt6.QtCore import pyqtSignal as Signal
        from PyQt6.QtOpenGL import QOpenGLContext
        from PyQt6.QtOpenGLWidgets import QOpenGLWidget

        PYSIDE6_AVAILABLE = False
    except ImportError:
        QOpenGLWidget = None
        QTimer = None
        Signal = None
        PYSIDE6_AVAILABLE = False

from src.core.opengl_renderer import OpenGLRendererError, OpenGLTextRenderer

if TYPE_CHECKING:
    from src.models import LyricsModel

# Configure logging
logger = logging.getLogger(__name__)


class OpenGLPreviewWidget(QOpenGLWidget):
    """Widget OpenGL para preview de video con subtítulos.

    Este widget renderiza el preview usando OpenGL, garantizando que
    sea visualmente idéntico al video final generado.
    """

    # Señal emitida cuando el renderizado está listo
    render_ready = Signal() if Signal else None

    def __init__(self, parent=None):
        """Inicializar widget OpenGL.

        Args:
            parent: Widget padre
        """
        if QOpenGLWidget is None:
            raise RuntimeError(
                "QOpenGLWidget is not available. Please install PySide6 or PyQt6 with OpenGL support."
            )

        super().__init__(parent)

        self.renderer: Optional[OpenGLTextRenderer] = None
        self.current_time = 0.0
        self.lyrics_model: Optional[LyricsModel] = None

        # Timer para actualización continua durante playback
        self.update_timer = QTimer() if QTimer else None
        if self.update_timer:
            self.update_timer.timeout.connect(self._on_timer_update)
            self.update_timer.setInterval(33)  # ~30 FPS

        # Estado del widget
        self._initialized = False
        self._video_size = (1920, 1080)  # Tamaño de referencia del video

        logger.debug("OpenGLPreviewWidget initialized")

    def initializeGL(self):
        """Inicializar contexto OpenGL.

        Este método es llamado automáticamente por Qt cuando el contexto
        OpenGL está listo para ser usado.
        """
        try:
            # Inicializar renderer con tamaño de referencia
            self.renderer = OpenGLTextRenderer(self._video_size[0], self._video_size[1])
            self._initialized = True
            logger.info("OpenGL context initialized successfully")

            if self.render_ready:
                self.render_ready.emit()

        except OpenGLRendererError as e:
            logger.error(f"Failed to initialize OpenGL renderer: {e}")
            self._initialized = False

    def paintGL(self):
        """Renderizar frame actual.

        Este método es llamado automáticamente por Qt cuando el widget
        necesita ser repintado.
        """
        if not self._initialized or not self.renderer:
            return

        try:
            from OpenGL import GL

            # Obtener dimensiones del widget
            widget_width = self.width()
            widget_height = self.height()

            # Configurar viewport
            GL.glViewport(0, 0, widget_width, widget_height)

            # Limpiar el buffer con color negro
            GL.glClearColor(0.0, 0.0, 0.0, 1.0)
            GL.glClear(GL.GL_COLOR_BUFFER_BIT | GL.GL_DEPTH_BUFFER_BIT)

            # Habilitar blending para transparencia
            GL.glEnable(GL.GL_BLEND)
            GL.glBlendFunc(GL.GL_SRC_ALPHA, GL.GL_ONE_MINUS_SRC_ALPHA)

            # Configurar proyección ortográfica para el canvas completo
            GL.glMatrixMode(GL.GL_PROJECTION)
            GL.glLoadIdentity()
            video_width, video_height = self._video_size
            GL.glOrtho(0, video_width, video_height, 0, -1, 1)

            GL.glMatrixMode(GL.GL_MODELVIEW)
            GL.glLoadIdentity()

            if not self.lyrics_model:
                # Sin modelo de letras, solo mostrar fondo negro
                return

            # Obtener bloques activos según current_time
            active_blocks = self._get_active_blocks(self.current_time)

            # Acumular todos los frames renderizados
            import numpy as np

            video_width, video_height = self._video_size
            composite_frame = np.zeros((video_height, video_width, 4), dtype=np.uint8)

            # Renderizar cada bloque activo y acumular
            for block in active_blocks:
                try:
                    block_frame = self._render_block_to_frame(block, self.current_time)
                    if block_frame is not None:
                        # Compositar frame del bloque sobre el frame acumulado
                        self._composite_frames(composite_frame, block_frame)
                except Exception as e:
                    logger.error(
                        f"Error rendering block {block.id}: {e}", exc_info=True
                    )

            # Dibujar frame compuesto final
            if composite_frame.size > 0:
                self._draw_frame_to_opengl(composite_frame)

        except ImportError:
            logger.error("OpenGL not available for rendering")
        except Exception as e:
            logger.error(f"Error in paintGL: {e}", exc_info=True)

    def resizeGL(self, width: int, height: int):
        """Manejar cambio de tamaño del widget.

        Args:
            width: Nuevo ancho en píxeles
            height: Nuevo alto en píxeles
        """
        # Ajustar viewport de OpenGL
        if self.renderer:
            # El renderer mantiene su tamaño de referencia (1920x1080)
            # pero ajustamos el viewport para el widget
            from OpenGL import GL

            GL.glViewport(0, 0, width, height)

    def set_lyrics_model(self, lyrics_model: Optional[LyricsModel]):
        """Establecer modelo de letras para renderizar.

        Args:
            lyrics_model: LyricsModel o None para limpiar
        """
        self.lyrics_model = lyrics_model
        if self._initialized:
            self.update()  # Trigger repaint

    def update_time(self, time: float):
        """Actualizar tiempo de playback.

        Args:
            time: Tiempo actual en segundos
        """
        self.current_time = time
        if self._initialized:
            self.update()  # Trigger repaint

    def start_playback(self):
        """Iniciar actualización continua durante playback."""
        if self.update_timer:
            self.update_timer.start()

    def stop_playback(self):
        """Detener actualización continua."""
        if self.update_timer:
            self.update_timer.stop()

    def set_video_size(self, width: int, height: int):
        """Establecer tamaño de referencia del video.

        Args:
            width: Ancho en píxeles
            height: Alto en píxeles
        """
        self._video_size = (width, height)
        # Si el renderer ya está inicializado, necesitaríamos recrearlo
        # Por ahora, solo actualizamos la referencia
        logger.debug(f"Video size set to: {width}x{height}")

    def _get_active_blocks(self, current_time: float) -> list:
        """Obtener bloques activos en un tiempo dado.

        Args:
            current_time: Tiempo en segundos

        Returns:
            Lista de bloques activos
        """
        if not self.lyrics_model:
            return []

        active = []
        for block in self.lyrics_model.get_blocks():
            if block.start_time <= current_time <= block.end_time:
                active.append(block)
        return active

    def _render_block_to_frame(self, block, current_time: float):
        """Renderizar un bloque de letras a un frame numpy.

        Args:
            block: LyricBlock a renderizar
            current_time: Tiempo actual en segundos

        Returns:
            Array numpy con el frame renderizado o None si hay error
        """
        if not self.renderer or not self.lyrics_model:
            return None

        # Obtener estilos del bloque usando el método del modelo
        styles = self.lyrics_model.resolve_block_styles(block)

        # Calcular progreso del bloque (0.0-1.0)
        block_duration = max(block.duration(), 0.001)
        block_progress = (current_time - block.start_time) / block_duration
        block_progress = max(0.0, min(1.0, block_progress))

        # Extraer parámetros de estilo
        font_family = styles.get("font_family", "Arial")
        font_size = styles.get("font_size", 48)
        text_color = self._parse_color(styles.get("text_color", "#FFFFFF"))
        position = self._calculate_position(styles.get("position", "Abajo"))
        stroke_color = (0, 0, 0)  # Default black stroke
        stroke_width = 2  # Default 2px stroke
        effects_config = styles.get("effects", {})

        # Calcular efectos según tiempo
        effects = self._calculate_effects(
            effects_config, block_progress, block_duration
        )

        # Renderizar texto usando el renderer
        try:
            frame = self.renderer.render_text(
                text=block.text,
                font_family=font_family,
                font_size=font_size,
                color=text_color,
                position=position,
                stroke_color=stroke_color,
                stroke_width=stroke_width,
                effects=effects,
            )

            return frame

        except Exception as e:
            logger.error(f"Error rendering block text: {e}", exc_info=True)
            return None

    def _composite_frames(self, base_frame, overlay_frame):
        """Compositar overlay_frame sobre base_frame usando alpha blending.

        Args:
            base_frame: Frame base (modificado in-place)
            overlay_frame: Frame a superponer
        """
        import numpy as np

        if overlay_frame is None or overlay_frame.size == 0:
            return

        # Alpha compositing: out = src * src_alpha + dst * (1 - src_alpha)
        overlay_alpha = overlay_frame[:, :, 3:4].astype(np.float32) / 255.0
        base_alpha = base_frame[:, :, 3:4].astype(np.float32) / 255.0

        # Calcular alpha combinado
        combined_alpha = overlay_alpha + base_alpha * (1 - overlay_alpha)

        # Compositar canales RGB
        for i in range(3):  # R, G, B
            overlay_channel = overlay_frame[:, :, i].astype(np.float32)
            base_channel = base_frame[:, :, i].astype(np.float32)
            combined_channel = overlay_channel * overlay_alpha + base_channel * (
                1 - overlay_alpha
            )
            base_frame[:, :, i] = np.clip(combined_channel, 0, 255).astype(np.uint8)

        # Actualizar alpha
        base_frame[:, :, 3] = np.clip(combined_alpha * 255, 0, 255).astype(np.uint8)

    def _calculate_effects(
        self, effects_config: dict, block_progress: float, block_duration: float
    ) -> dict:
        """Calcular efectos según tiempo y progreso del bloque.

        Args:
            effects_config: Configuración de efectos del bloque
            block_progress: Progreso del bloque (0.0-1.0)
            block_duration: Duración total del bloque en segundos

        Returns:
            Diccionario con efectos calculados para el renderer
        """
        effects = {}

        # Fade in/out
        fade_in_duration = effects_config.get("fade_in", 0.0)
        fade_out_duration = effects_config.get("fade_out", 0.0)

        if fade_in_duration > 0 or fade_out_duration > 0:
            fade_progress = 1.0

            # Fade in
            if fade_in_duration > 0 and block_progress < (
                fade_in_duration / block_duration
            ):
                fade_progress = block_progress / (fade_in_duration / block_duration)

            # Fade out
            fade_out_start = 1.0 - (fade_out_duration / block_duration)
            if fade_out_duration > 0 and block_progress > fade_out_start:
                fade_progress = (1.0 - block_progress) / (
                    fade_out_duration / block_duration
                )

            effects["fade_progress"] = max(0.0, min(1.0, fade_progress))

        # Slide effect
        slide_type = effects_config.get("slide")
        if slide_type:
            effects["slide"] = slide_type
            # Calcular progreso del slide (puede ser diferente del fade)
            effects["slide_progress"] = block_progress

        # Highlight effect
        highlight_config = effects_config.get("highlight")
        if highlight_config:
            effects["highlight"] = highlight_config
            # Calcular progreso del highlight
            # El highlight puede tener su propio timing dentro del bloque
            highlight_start = highlight_config.get("start_time", 0.0)
            highlight_end = highlight_config.get("end_time", 1.0)

            if block_progress < highlight_start:
                effects["highlight_progress"] = 0.0
            elif block_progress > highlight_end:
                effects["highlight_progress"] = 1.0
            else:
                # Interpolar dentro del rango del highlight
                highlight_range = highlight_end - highlight_start
                if highlight_range > 0:
                    effects["highlight_progress"] = (
                        block_progress - highlight_start
                    ) / highlight_range
                else:
                    effects["highlight_progress"] = 0.0

        return effects

    def _parse_color(self, color_str: str) -> tuple[int, int, int]:
        """Parsear color desde string hexadecimal.

        Args:
            color_str: Color en formato "#RRGGBB" o "#RGB"

        Returns:
            Tupla RGB (0-255)
        """
        color_str = color_str.strip().lstrip("#")
        if len(color_str) == 6:
            r = int(color_str[0:2], 16)
            g = int(color_str[2:4], 16)
            b = int(color_str[4:6], 16)
        elif len(color_str) == 3:
            r = int(color_str[0] * 2, 16)
            g = int(color_str[1] * 2, 16)
            b = int(color_str[2] * 2, 16)
        else:
            # Default white
            r, g, b = 255, 255, 255

        return (r, g, b)

    def _calculate_position(self, position_config) -> tuple[int, int]:
        """Calcular posición (x, y) desde configuración.

        Args:
            position_config: Configuración de posición (string, dict con x/y, o porcentaje)

        Returns:
            Tupla (x, y) en píxeles
        """
        width, height = self._video_size

        if isinstance(position_config, dict):
            # Nuevo formato: dict con 'x' y 'y' en porcentajes (0-100)
            x_percent = max(0, min(100, position_config.get("x", 50)))
            y_percent = max(0, min(100, position_config.get("y", 50)))
            x = int((x_percent / 100.0) * width)
            y = int((y_percent / 100.0) * height)
            return (x, y)
        elif isinstance(position_config, str):
            # Posiciones predefinidas
            position_lower = position_config.lower()
            if position_lower in ("centro", "center"):
                return (width // 2, height // 2)
            elif position_lower in ("arriba", "top"):
                margin = max(20, int(height * 0.05))
                return (width // 2, margin)
            elif position_lower in ("abajo", "bottom"):
                margin = max(20, int(height * 0.05))
                return (width // 2, height - margin)
            else:
                # Default center
                return (width // 2, height // 2)
        elif isinstance(position_config, (int, float)):
            # Porcentaje vertical (0-100) - legacy format
            y = int((position_config / 100.0) * height)
            return (width // 2, y)
        else:
            # Default center
            return (width // 2, height // 2)

    def _draw_frame_to_opengl(self, frame):
        """Dibujar frame numpy array en el contexto OpenGL.

        Args:
            frame: Array numpy de forma (height, width, 4) con valores RGBA (0-255)
        """
        try:
            import numpy as np
            from OpenGL import GL

            if frame is None or frame.size == 0:
                return

            # Obtener dimensiones del frame (que coincide con _video_size)
            frame_height, frame_width = frame.shape[:2]

            # Crear textura desde el frame
            texture_id = GL.glGenTextures(1)
            GL.glBindTexture(GL.GL_TEXTURE_2D, texture_id)

            # Configurar parámetros de textura
            GL.glTexParameteri(GL.GL_TEXTURE_2D, GL.GL_TEXTURE_MIN_FILTER, GL.GL_LINEAR)
            GL.glTexParameteri(GL.GL_TEXTURE_2D, GL.GL_TEXTURE_MAG_FILTER, GL.GL_LINEAR)
            GL.glTexParameteri(
                GL.GL_TEXTURE_2D, GL.GL_TEXTURE_WRAP_S, GL.GL_CLAMP_TO_EDGE
            )
            GL.glTexParameteri(
                GL.GL_TEXTURE_2D, GL.GL_TEXTURE_WRAP_T, GL.GL_CLAMP_TO_EDGE
            )

            # Subir datos de la textura (flip verticalmente porque OpenGL usa origen inferior)
            frame_flipped = np.flipud(frame)
            GL.glTexImage2D(
                GL.GL_TEXTURE_2D,
                0,
                GL.GL_RGBA,
                frame_width,
                frame_height,
                0,
                GL.GL_RGBA,
                GL.GL_UNSIGNED_BYTE,
                frame_flipped,
            )

            # Dibujar quad con la textura cubriendo todo el canvas
            GL.glEnable(GL.GL_TEXTURE_2D)
            GL.glBegin(GL.GL_QUADS)

            GL.glTexCoord2f(0.0, 0.0)
            GL.glVertex2f(0.0, 0.0)

            GL.glTexCoord2f(1.0, 0.0)
            GL.glVertex2f(frame_width, 0.0)

            GL.glTexCoord2f(1.0, 1.0)
            GL.glVertex2f(frame_width, frame_height)

            GL.glTexCoord2f(0.0, 1.0)
            GL.glVertex2f(0.0, frame_height)

            GL.glEnd()

            # Limpiar textura
            GL.glDeleteTextures(1, [texture_id])
            GL.glDisable(GL.GL_TEXTURE_2D)

        except ImportError:
            logger.error("OpenGL or numpy not available for frame rendering")
        except Exception as e:
            logger.error(f"Error drawing frame to OpenGL: {e}", exc_info=True)

    def _on_timer_update(self):
        """Callback del timer para actualización continua."""
        if self._initialized:
            self.update()  # Trigger repaint

    def cleanup(self):
        """Limpiar recursos OpenGL."""
        self.stop_playback()
        if self.renderer:
            self.renderer.cleanup()
            self.renderer = None
        self._initialized = False
        logger.debug("OpenGLPreviewWidget cleaned up")
