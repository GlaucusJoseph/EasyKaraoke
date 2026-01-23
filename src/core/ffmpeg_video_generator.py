"""FFmpeg-based video generator using OpenGL for rendering.

This module generates karaoke videos by rendering frames with OpenGL
(using the same renderer as the preview) and then combining them
with the base video/audio using FFmpeg.
"""

from __future__ import annotations

import logging
import subprocess
import tempfile
from pathlib import Path
from typing import TYPE_CHECKING, Callable, Optional

import numpy as np
from PIL import Image

from src.core.opengl_renderer import OpenGLTextRenderer, OpenGLRendererError
from src.utils.media_utils import (
    MediaUtilsError,
    get_duration,
    get_video_resolution,
    is_video_file,
)

if TYPE_CHECKING:
    from src.models import LyricsModel

# Configure logging
logger = logging.getLogger(__name__)


class FFmpegVideoGeneratorError(Exception):
    """Exception raised when FFmpeg video generation fails."""

    pass


def get_ffmpeg_path() -> Optional[str]:
    """Obtener ruta a ffmpeg.

    Returns:
        Ruta a ffmpeg o None si no se encuentra
    """
    # Primero intentar ffmpeg en el PATH
    try:
        result = subprocess.run(
            ["ffmpeg", "-version"], capture_output=True, timeout=5, check=True
        )
        return "ffmpeg"
    except (subprocess.TimeoutExpired, FileNotFoundError, subprocess.CalledProcessError):
        pass

    # Intentar en directorio ffmpeg del proyecto
    ffmpeg_dir = Path("ffmpeg")
    if ffmpeg_dir.exists():
        if Path(ffmpeg_dir / "ffmpeg.exe").exists():
            return str(ffmpeg_dir / "ffmpeg.exe")
        elif Path(ffmpeg_dir / "ffmpeg").exists():
            return str(ffmpeg_dir / "ffmpeg")

    return None


class FFmpegVideoGenerator:
    """Generador de video usando OpenGL para renderizado + FFmpeg para composición.

    Esta clase usa el mismo motor de renderizado OpenGL que el preview,
    garantizando compatibilidad visual exacta entre preview y export.
    """

    # Default video settings
    DEFAULT_VIDEO_SIZE = (1920, 1080)
    DEFAULT_FPS = 30

    def __init__(self, lyrics_model: LyricsModel):
        """Inicializar generador de video.

        Args:
            lyrics_model: LyricsModel conteniendo bloques con timings y estilos

        Raises:
            FFmpegVideoGeneratorError: Si OpenGL renderer no está disponible
        """
        try:
            # Usar el MISMO renderer que el preview
            self.renderer = OpenGLTextRenderer(
                self.DEFAULT_VIDEO_SIZE[0], self.DEFAULT_VIDEO_SIZE[1]
            )
        except OpenGLRendererError as e:
            raise FFmpegVideoGeneratorError(f"OpenGL renderer not available: {e}") from e

        self.lyrics_model = lyrics_model

        # Ensure model has default global styles if none are set
        if not self.lyrics_model.global_styles:
            logger.warning("No global styles found, using defaults")
            self.lyrics_model.global_styles = {
                "text_color": "#FFFFFF",
                "font_family": "Arial",
                "font_size": 48,
                "position": "Abajo",
                "effects": {},
            }

        logger.info(
            f"FFmpegVideoGenerator initialized with {self.lyrics_model.count()} blocks"
        )

    def generate_video(
        self,
        media_file_path: str,
        output_path: str,
        video_size: Optional[tuple[int, int]] = None,
        fps: int = DEFAULT_FPS,
        progress_callback: Optional[Callable[[float, str], None]] = None,
    ) -> None:
        """Generar video renderizando frames con OpenGL y combinando con FFmpeg.

        Args:
            media_file_path: Ruta al archivo de video/audio base
            output_path: Ruta donde guardar el video generado
            video_size: Tamaño del video (width, height). Si None, usa resolución del video base o default
            fps: Frames por segundo
            progress_callback: Función callback(progress: float, message: str) para reportar progreso

        Raises:
            FFmpegVideoGeneratorError: Si la generación falla
        """
        if not Path(media_file_path).exists():
            raise FFmpegVideoGeneratorError(f"Media file not found: {media_file_path}")

        ffmpeg = get_ffmpeg_path()
        if not ffmpeg:
            raise FFmpegVideoGeneratorError(
                "FFmpeg is not available. Please install FFmpeg or place it in the 'ffmpeg/' directory."
            )

        # Determinar tamaño del video
        if video_size is None:
            resolution = get_video_resolution(media_file_path)
            if resolution:
                video_size = resolution
            else:
                video_size = self.DEFAULT_VIDEO_SIZE
                logger.warning(
                    f"Could not determine video resolution, using default: {video_size}"
                )

        # Obtener duración
        duration = get_duration(media_file_path)
        if duration <= 0:
            raise FFmpegVideoGeneratorError(
                f"Could not determine duration of media file: {media_file_path}"
            )

        self._report_progress(progress_callback, 0.0, "Iniciando generación de video...")

        # Crear directorio temporal para frames
        with tempfile.TemporaryDirectory(prefix="easykaraoke_frames_") as temp_dir:
            temp_path = Path(temp_dir)

            try:
                # 1. Renderizar todos los frames con OpenGL
                self._report_progress(progress_callback, 0.1, "Renderizando frames...")
                self._render_frames(duration, fps, video_size, temp_path, progress_callback)

                # 2. Combinar frames con video/audio usando FFmpeg
                self._report_progress(
                    progress_callback, 0.9, "Combinando con FFmpeg..."
                )
                self._combine_with_ffmpeg(
                    media_file_path, temp_path, output_path, fps, progress_callback
                )

                self._report_progress(progress_callback, 1.0, "Video generado exitosamente!")

            except Exception as e:
                logger.error(f"Error generating video: {e}", exc_info=True)
                raise FFmpegVideoGeneratorError(f"Video generation failed: {e}") from e

    def _render_frames(
        self,
        duration: float,
        fps: int,
        video_size: tuple[int, int],
        temp_dir: Path,
        progress_callback: Optional[Callable[[float, str], None]],
    ) -> None:
        """Renderizar todos los frames usando OpenGL (mismo motor que preview).

        Args:
            duration: Duración total en segundos
            fps: Frames por segundo
            video_size: Tamaño del video (width, height)
            temp_dir: Directorio temporal donde guardar frames
            progress_callback: Callback para reportar progreso
        """
        total_frames = int(duration * fps)
        logger.info(f"Rendering {total_frames} frames at {fps} fps")

        for frame_num in range(total_frames):
            current_time = frame_num / fps

            # Obtener bloques activos en este tiempo
            active_blocks = self._get_active_blocks(current_time)

            # Renderizar frame con OpenGL (EXACTAMENTE como en preview)
            # TODO: Implementar render_frame en OpenGLTextRenderer
            frame = self._render_frame(active_blocks, current_time, video_size)

            # Guardar frame como imagen PNG
            frame_path = temp_dir / f"frame_{frame_num:06d}.png"
            Image.fromarray(frame).save(frame_path)

            # Reportar progreso (80% del total para renderizado)
            if progress_callback and frame_num % max(1, total_frames // 100) == 0:
                progress = 0.1 + (0.7 * (frame_num / max(total_frames, 1)))
                progress_callback(
                    progress, f"Renderizando frames... {frame_num}/{total_frames}"
                )

    def _render_frame(
        self,
        active_blocks: list,
        current_time: float,
        video_size: tuple[int, int],
    ) -> np.ndarray:
        """Renderizar un frame con los bloques activos.

        Args:
            active_blocks: Lista de bloques activos en este tiempo
            current_time: Tiempo actual en segundos
            video_size: Tamaño del video (width, height)

        Returns:
            Array numpy RGBA del frame
        """
        # TODO: Implementar renderizado completo
        # Por ahora, retornar frame transparente como placeholder
        height, width = video_size[1], video_size[0]
        frame = np.zeros((height, width, 4), dtype=np.uint8)

        # Renderizar cada bloque activo
        for block in active_blocks:
            # Obtener estilos del bloque
            styles = self._get_block_styles(block)

            # Calcular progreso del bloque (0.0-1.0)
            block_progress = (current_time - block.start_time) / max(
                block.duration(), 0.001
            )
            block_progress = max(0.0, min(1.0, block_progress))

            # Renderizar texto del bloque
            # TODO: Usar renderer.render_text() cuando esté implementado
            pass

        return frame

    def _get_active_blocks(self, current_time: float) -> list:
        """Obtener bloques activos en un tiempo dado.

        Args:
            current_time: Tiempo en segundos

        Returns:
            Lista de bloques activos
        """
        active = []
        for block in self.lyrics_model.get_blocks():
            if block.start_time <= current_time <= block.end_time:
                active.append(block)
        return active

    def _get_block_styles(self, block) -> dict:
        """Obtener estilos completos de un bloque (global + group + individual).

        Args:
            block: LyricBlock

        Returns:
            Diccionario con estilos combinados
        """
        # TODO: Implementar lógica de combinación de estilos
        styles = self.lyrics_model.global_styles.copy()
        if block.group and block.group in self.lyrics_model.get_groups():
            # Combinar estilos del grupo
            pass
        if block.styles:
            # Aplicar estilos individuales
            styles.update(block.styles)
        return styles

    def _combine_with_ffmpeg(
        self,
        media_file_path: str,
        frames_dir: Path,
        output_path: str,
        fps: int,
        progress_callback: Optional[Callable[[float, str], None]],
    ) -> None:
        """Combinar frames renderizados con video/audio usando FFmpeg.

        Args:
            media_file_path: Ruta al archivo de video/audio base
            frames_dir: Directorio con frames renderizados
            output_path: Ruta de salida del video final
            fps: Frames por segundo
            progress_callback: Callback para reportar progreso
        """
        ffmpeg = get_ffmpeg_path()
        if not ffmpeg:
            raise FFmpegVideoGeneratorError("FFmpeg not available")

        # Construir comando FFmpeg
        # Si es video, combinar frames con video base
        # Si es audio, usar frames como video y audio como audio
        is_video = is_video_file(media_file_path)

        cmd = [
            ffmpeg,
            "-y",  # Sobrescribir output
            "-r",
            str(fps),  # Frame rate
            "-i",
            str(frames_dir / "frame_%06d.png"),  # Input frames
        ]

        if is_video:
            # Combinar frames con video base
            cmd.extend(["-i", media_file_path])  # Video base
            cmd.extend(
                [
                    "-filter_complex",
                    "[0:v][1:v]overlay=0:0[v]",  # Overlay frames sobre video
                ]
            )
            cmd.extend(["-map", "[v]", "-map", "1:a"])  # Video combinado + audio original
        else:
            # Solo audio: usar frames como video
            cmd.extend(["-i", media_file_path])  # Audio base
            cmd.extend(["-map", "0:v", "-map", "1:a"])  # Frames como video + audio

        # Encoding settings
        cmd.extend(
            [
                "-c:v",
                "libx264",
                "-preset",
                "medium",
                "-crf",
                "23",
                "-c:a",
                "aac",
                "-b:a",
                "192k",
                "-pix_fmt",
                "yuv420p",
                "-shortest",  # Terminar cuando el input más corto termine
                output_path,
            ]
        )

        logger.info(f"Running FFmpeg: {' '.join(cmd)}")

        try:
            # Ejecutar FFmpeg
            process = subprocess.Popen(
                cmd,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
                bufsize=1,
            )

            # TODO: Parsear progreso de FFmpeg stderr para reportar progreso real
            stdout, stderr = process.communicate()

            if process.returncode != 0:
                raise FFmpegVideoGeneratorError(
                    f"FFmpeg failed with return code {process.returncode}:\n{stderr}"
                )

            logger.info("FFmpeg encoding completed successfully")

        except subprocess.TimeoutExpired:
            raise FFmpegVideoGeneratorError("FFmpeg encoding timeout")
        except Exception as e:
            raise FFmpegVideoGeneratorError(f"FFmpeg encoding failed: {e}") from e

    def _report_progress(
        self,
        callback: Optional[Callable[[float, str], None]],
        progress: float,
        message: str,
    ) -> None:
        """Reportar progreso si hay callback.

        Args:
            callback: Función callback o None
            progress: Progreso (0.0-1.0)
            message: Mensaje de progreso
        """
        if callback:
            try:
                callback(progress, message)
            except Exception as e:
                logger.warning(f"Progress callback failed: {e}")
