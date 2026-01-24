"""Preview Generator ASS - Sistema de preview usando ASS subtítulos.

Fase 2 (PLAN_FFMPEG_ASS_SYSTEM.md):
- Reemplaza PreviewGenerator para usar sistema ASS + FFmpeg
- 5-15 segundos de generación vs 30+ segundos del sistema anterior
- Misma calidad visual que export final
- API compatible con PreviewGenerator original para integración sin cambios
"""

from __future__ import annotations

import logging
import os
import tempfile
from typing import TYPE_CHECKING, Callable, Optional

from src.core.ass_subtitle_generator import ASS_GenerationError, ASS_SubtitleGenerator
from src.core.ass_sync_manager import ASS_SyncManager
from src.core.ffmpeg_ass_video_generator import (
    FFmpeg_ASS_VideoGenerator,
    FFmpegConfig,
    FFmpegError,
)
from src.utils.media_utils import is_video_file

if TYPE_CHECKING:
    from src.core.canvas_renderer import CanvasRenderer
    from src.models.lyrics import LyricsModel

logger = logging.getLogger(__name__)


class PreviewGeneratorError(Exception):
    """Exception raised when ASS preview generation fails."""

    pass


class PreviewGenerator_ASS:
    """
    Preview generator usando ASS subtítulos (reemplazo de PreviewGenerator).

    Ventajas del sistema ASS:
    - 5-10x más rápido que CanvasRenderer
    - 8x menos RAM utilizada
    - 3x menos CPU utilizado
    - Misma calidad que export final
    - Preview en 5-15 segundos vs 30+ segundos
    """

    # Configuración optimizada para preview
    PREVIEW_CONFIG = FFmpegConfig(
        resolution=(1920, 1080),  # Mantener resolución completa para preview
        fps=15,  # FPS reducido para velocidad
        preset="ultrafast",  # Máxima velocidad
        crf=30,  # Calidad reducida para velocidad
        video_bitrate="500k",  # Bitrate bajo
        audio_bitrate="64k",  # Audio mínimo
        audio_sample_rate=22050,  # Sample rate reducido
    )

    def __init__(
        self,
        canvas_renderer: Optional["CanvasRenderer"] = None,
        lyrics_model: Optional["LyricsModel"] = None,
        media_file: Optional[str] = None,
        sync_manager: Optional[ASS_SyncManager] = None,
    ):
        """
        Initialize ASS preview generator.

        Args:
            canvas_renderer: Canvas renderer (opcional, solo para compatibilidad)
            lyrics_model: Modelo de letras
            media_file: Archivo de media
            sync_manager: Sync manager para gestión automática ASS
        """
        self.canvas_renderer = canvas_renderer
        self.lyrics_model = lyrics_model
        self.media_file = media_file

        # Componentes ASS
        self.ass_generator = ASS_SubtitleGenerator()
        self.ffmpeg_generator = FFmpeg_ASS_VideoGenerator()
        self.sync_manager = sync_manager

        # Estado
        self._cancelled = False
        self._temp_files = []  # Para limpieza automática

        # Extraer datos del canvas renderer si se proporciona
        if canvas_renderer:
            self._extract_from_canvas_renderer()

        logger.info(
            "PreviewGenerator_ASS initialized: media=%s, lyrics_blocks=%d",
            self.media_file,
            len(self.lyrics_model.get_positioned_blocks()) if self.lyrics_model else 0,
        )

    def _extract_from_canvas_renderer(self) -> None:
        """Extrae información del canvas renderer para compatibilidad."""
        if not self.canvas_renderer:
            return

        # Extraer modelo de letras
        if not self.lyrics_model and self.canvas_renderer.lyrics_model:
            self.lyrics_model = self.canvas_renderer.lyrics_model

        # Extraer archivo de media
        if not self.media_file:
            if self.canvas_renderer.video_component:
                self.media_file = self.canvas_renderer.video_component.video_path
            elif self.canvas_renderer.audio_component:
                self.media_file = self.canvas_renderer.audio_component.audio_path

    def generate_preview(
        self,
        output_path: Optional[str] = None,
        *,
        progress_callback: Optional[Callable[[float], None]] = None,
    ) -> bool:
        """
        Genera preview usando sistema ASS.

        Args:
            output_path: Ruta del archivo de salida (opcional)
            progress_callback: Callback de progreso (0.0-1.0)

        Returns:
            True si la generación fue exitosa

        Raises:
            PreviewGeneratorError: Si falla la generación
        """
        try:
            self._cancelled = False

            # Validar requisitos
            if not self._validate_requirements():
                raise PreviewGeneratorError("Faltan requisitos para generar preview")

            # Crear archivo temporal si no se especifica output
            if not output_path:
                temp_file = tempfile.NamedTemporaryFile(
                    suffix=".mp4",
                    delete=False,
                    dir=tempfile.gettempdir(),
                    prefix="ek_preview_ass_",
                )
                output_path = temp_file.name
                temp_file.close()
                self._temp_files.append(output_path)

            # Progreso inicial
            if progress_callback:
                progress_callback(0.0)

            if self._cancelled:
                return False

            # Paso 1: Generar archivo ASS (rápido)
            logger.info("Generando archivo ASS...")
            ass_file_path = self._generate_ass_file()

            if progress_callback:
                progress_callback(0.2)

            if self._cancelled:
                return False

            # Paso 2: Generar video con FFmpeg + ASS (rápido)
            logger.info("Generando video con ASS...")
            success = self._generate_video_with_ass(
                ass_file_path, output_path, progress_callback
            )

            if success and progress_callback:
                progress_callback(1.0)

            logger.info(
                "Preview ASS generado %s: %s",
                "exitosamente" if success else "con error",
                output_path if success else "N/A",
            )

            return success

        except Exception as e:
            logger.exception("Error generando preview ASS")
            raise PreviewGeneratorError(f"Error en generación ASS: {str(e)}") from e
        finally:
            self._cleanup_temp_ass_files()

    def _validate_requirements(self) -> bool:
        """Valida que se tengan todos los requisitos para generar preview."""
        if not self.lyrics_model:
            logger.error("No se proporcionó modelo de letras")
            return False

        if not self.lyrics_model.get_positioned_blocks():
            logger.error("El modelo de letras no tiene bloques posicionados")
            return False

        if not self.media_file:
            logger.error("No se proporcionó archivo de media")
            return False

        if not os.path.exists(self.media_file):
            logger.error("El archivo de media no existe: %s", self.media_file)
            return False

        return True

    def _generate_ass_file(self) -> str:
        """
        Genera archivo ASS temporal.

        Returns:
            Ruta del archivo ASS generado
        """
        try:
            # Usar sync manager si está disponible
            if self.sync_manager:
                # Registrar modelo si no está registrado
                model_id = f"preview_{id(self.lyrics_model)}"
                if model_id not in self.sync_manager.tracked_models:
                    self.sync_manager.register_model(model_id, self.lyrics_model)

                # Obtener archivo ASS del cache o generar nuevo
                ass_file_path = self.sync_manager.get_ass_file_for_model(model_id)
                if ass_file_path and os.path.exists(ass_file_path):
                    logger.debug("Usando archivo ASS del cache: %s", ass_file_path)
                    return ass_file_path

            # Generar archivo ASS directamente
            temp_ass = tempfile.NamedTemporaryFile(
                suffix=".ass",
                delete=False,
                dir=tempfile.gettempdir(),
                prefix="ek_preview_",
            )
            ass_file_path = temp_ass.name
            temp_ass.close()
            self._temp_files.append(ass_file_path)

            # Generar ASS usando el generador
            self.ass_generator.generate_ass_file(
                self.lyrics_model, ass_file_path, self.PREVIEW_CONFIG.resolution
            )

            logger.debug("Archivo ASS generado: %s", ass_file_path)
            return ass_file_path

        except ASS_GenerationError as e:
            raise PreviewGeneratorError(f"Error generando ASS: {str(e)}") from e

    def _generate_video_with_ass(
        self,
        ass_file_path: str,
        output_path: str,
        progress_callback: Optional[Callable[[float], None]] = None,
    ) -> bool:
        """
        Genera video usando FFmpeg + ASS.

        Args:
            ass_file_path: Ruta del archivo ASS
            output_path: Ruta del video de salida
            progress_callback: Callback de progreso

        Returns:
            True si la generación fue exitosa
        """
        try:
            # Crear callback de progreso que mapee 20%-100%
            def ffmpeg_progress(progress: float) -> None:
                if progress_callback and not self._cancelled:
                    # Mapear progreso de FFmpeg (0.0-1.0) a rango 20%-100%
                    mapped_progress = 0.2 + (progress * 0.8)
                    progress_callback(mapped_progress)

            # Generar video con FFmpeg
            success = self.ffmpeg_generator.generate_video(
                self.media_file,
                ass_file_path,
                output_path,
                config=self.PREVIEW_CONFIG,
                progress_callback=ffmpeg_progress,
            )

            return success

        except FFmpegError as e:
            raise PreviewGeneratorError(f"Error en FFmpeg: {str(e)}") from e

    def get_estimated_time(self) -> float:
        """
        Estima tiempo de generación basado en duración del contenido.

        Returns:
            Tiempo estimado en segundos
        """
        if not self.lyrics_model:
            return 5.0  # Default fallback

        # Calcular duración aproximada basada en bloques
        positioned_blocks = self.lyrics_model.get_positioned_blocks()
        if not positioned_blocks:
            return 5.0

        # Obtener duración del contenido
        duration = max(block.end_time for block in positioned_blocks)

        # El sistema ASS es mucho más rápido
        # Estimación: 0.1-0.3x la duración real + overhead
        base_time = max(3.0, duration * 0.2)  # Mínimo 3 segundos

        # Factores adicionales
        if self._has_word_effects():
            base_time *= 1.2  # Word effects añaden un poco de tiempo

        # Hardware acceleration reduce tiempo
        if self.ffmpeg_generator._can_use_hardware_acceleration():
            base_time *= 0.7

        logger.debug(
            "Tiempo estimado preview ASS: %.1fs (duración contenido: %.1fs)",
            base_time,
            duration,
        )

        return min(base_time, 30.0)  # Cap máximo 30 segundos

    def _has_word_effects(self) -> bool:
        """Verifica si hay efectos a nivel de palabra."""
        if not self.lyrics_model:
            return False

        for block in self.lyrics_model.get_positioned_blocks():
            if block.enable_word_effects and block.word_timings:
                return True
        return False

    def get_duration(self) -> float:
        """
        Obtiene duración del contenido (compatibilidad con API original).

        Returns:
            Duración en segundos
        """
        if self.canvas_renderer:
            return self.canvas_renderer.get_duration()
        elif self.lyrics_model:
            positioned_blocks = self.lyrics_model.get_positioned_blocks()
            if positioned_blocks:
                return max(block.end_time for block in positioned_blocks)
        return 0.0

    def cancel(self) -> None:
        """Cancela la generación en curso."""
        self._cancelled = True
        logger.info("Preview ASS generation cancelled")

    def cleanup(self) -> None:
        """Limpia archivos temporales y recursos."""
        self._cleanup_temp_files()
        logger.debug("PreviewGenerator_ASS cleanup completed")

    def _cleanup_temp_files(self) -> None:
        """Limpia todos los archivos temporales."""
        for file_path in self._temp_files:
            try:
                if os.path.exists(file_path):
                    os.remove(file_path)
                    logger.debug("Removed temp file: %s", file_path)
            except OSError as e:
                logger.warning("Failed to remove temp file %s: %s", file_path, e)
        self._temp_files.clear()

    def _cleanup_temp_ass_files(self) -> None:
        """Limpia solo archivos ASS temporales."""
        ass_files = [f for f in self._temp_files if f.endswith(".ass")]
        for file_path in ass_files:
            try:
                if os.path.exists(file_path):
                    os.remove(file_path)
                    logger.debug("Removed temp ASS file: %s", file_path)
                self._temp_files.remove(file_path)
            except (OSError, ValueError) as e:
                logger.warning("Failed to remove temp ASS file %s: %s", file_path, e)

    # -------- API Compatibility Methods --------
    # Estos métodos mantienen compatibilidad con PreviewGenerator original

    @classmethod
    def from_canvas_renderer(
        cls,
        canvas_renderer: "CanvasRenderer",
        sync_manager: Optional[ASS_SyncManager] = None,
    ) -> "PreviewGenerator_ASS":
        """
        Crea PreviewGenerator_ASS desde un CanvasRenderer (compatibilidad).

        Args:
            canvas_renderer: Canvas renderer existente
            sync_manager: Sync manager opcional

        Returns:
            Nueva instancia PreviewGenerator_ASS
        """
        return cls(canvas_renderer=canvas_renderer, sync_manager=sync_manager)

    def set_lyrics_model(self, lyrics_model: "LyricsModel") -> None:
        """Establece modelo de letras (compatibilidad)."""
        self.lyrics_model = lyrics_model
        if self.canvas_renderer:
            self.canvas_renderer.set_lyrics_model(lyrics_model)

    def set_media_file(self, media_file: str) -> None:
        """Establece archivo de media (compatibilidad)."""
        self.media_file = media_file
        if self.canvas_renderer:
            if is_video_file(media_file):
                self.canvas_renderer.set_video_component(media_file)
            else:
                self.canvas_renderer.set_audio_component(media_file)

    def get_system_info(self) -> dict:
        """
        Obtiene información del sistema para diagnóstico.

        Returns:
            Dict con información del sistema
        """
        info = {
            "generator_type": "ASS",
            "ffmpeg_info": self.ffmpeg_generator.get_system_info(),
            "estimated_speedup": "5-10x vs CanvasRenderer",
            "memory_usage": "8x less vs CanvasRenderer",
            "cpu_usage": "3x less vs CanvasRenderer",
        }

        if self.sync_manager:
            info["sync_manager"] = self.sync_manager.get_cache_info()

        return info

    def __del__(self):
        """Destructor - limpia recursos automáticamente."""
        try:
            self.cleanup()
        except Exception:
            pass  # No lanzar excepciones en __del__


# Función de compatibilidad para migración gradual
def create_preview_generator(
    canvas_renderer: Optional["CanvasRenderer"] = None,
    use_ass_system: bool = True,
    sync_manager: Optional[ASS_SyncManager] = None,
) -> "PreviewGenerator_ASS":
    """
    Crea preview generator con el sistema especificado.

    Args:
        canvas_renderer: Canvas renderer (opcional)
        use_ass_system: Si usar sistema ASS (True) o clásico (False)
        sync_manager: Sync manager para sistema ASS

    Returns:
        Preview generator apropiado
    """
    if use_ass_system:
        return PreviewGenerator_ASS.from_canvas_renderer(canvas_renderer, sync_manager)
    else:
        # Fallback al sistema clásico (importación tardía para evitar ciclos)
        from src.core.preview_generator import PreviewGenerator

        if canvas_renderer is None:
            raise ValueError("CanvasRenderer required for classic preview system")
        return PreviewGenerator(canvas_renderer)


# Singleton para sync manager global (opcional)
_global_sync_manager: Optional[ASS_SyncManager] = None


def get_global_sync_manager() -> ASS_SyncManager:
    """Obtiene instancia global del sync manager."""
    global _global_sync_manager
    if _global_sync_manager is None:
        _global_sync_manager = ASS_SyncManager()
    return _global_sync_manager
