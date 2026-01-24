"""Generador de video usando FFmpeg + subtítulos ASS hardcodeados.

CONFIGURACIONES OPTIMIZADAS IMPLEMENTADAS:
- Preview (Velocidad Máxima): fast_bilinear, ultrafast, 15fps, buffers estables
- Export Final (Calidad Alta): lanczos, medium, 30fps, buffers grandes
- GPU NVIDIA: h264_nvenc, scale_npp, hwaccel nvdec
- GPU AMD: h264_vaapi, scale_vaapi, hwaccel vaapi

Implementa exactamente las especificaciones del plan (líneas 551-591).
"""

import json
import os
import subprocess
from dataclasses import dataclass
from typing import Any, Callable, Dict, List, Optional, Tuple

from src.core.ass_subtitle_generator import ASS_SubtitleGenerator
from src.models.lyrics import LyricsModel


@dataclass
class FFmpegConfig:
    """Configuración para FFmpeg."""

    resolution: Tuple[int, int] = (1920, 1080)
    fps: float = 30.0
    video_codec: str = "libx264"
    audio_codec: str = "aac"
    preset: str = "medium"
    crf: int = 18
    video_bitrate: str = "5000k"
    audio_bitrate: str = "256k"
    audio_sample_rate: int = 48000
    pixel_format: str = "yuv420p"
    use_hw_accel: bool = False
    hw_accel_type: str = "auto"  # "nvenc", "vaapi", "auto", "none"

    # Configuraciones avanzadas según plan (líneas 551-591)
    scale_flags: str = "lanczos"  # lanczos, fast_bilinear, bicubic
    maxrate: Optional[str] = None  # "750k", "8000k" - máximo bitrate
    bufsize: Optional[str] = None  # "1500k", "10000k" - buffer size
    movflags: Optional[str] = "+faststart"  # Para reproducción web optimizada
    force_style: Optional[str] = None  # Estilos forzados para ASS subtítulos

    extra_args: List[str] = None

    def __post_init__(self):
        if self.extra_args is None:
            self.extra_args = []


class FFmpegError(Exception):
    """Errores específicos de FFmpeg."""

    pass


class FFmpeg_ASS_VideoGenerator:
    """Genera video usando FFmpeg + ASS subtítulos hardcodeados."""

    # Configuraciones predefinidas según plan (líneas 554-590)
    PREVIEW_CONFIG = FFmpegConfig(
        resolution=(1920, 1080),
        fps=15,
        preset="ultrafast",
        crf=30,
        video_bitrate="500k",
        maxrate="750k",  # Plan: buffers estables para preview
        bufsize="1500k",  # Plan: buffer size para preview
        audio_bitrate="64k",
        audio_sample_rate=22050,
        scale_flags="fast_bilinear",  # Plan: velocidad máxima para preview
        force_style="'Outline=0,Shadow=0'",  # Plan: estilo optimizado
        movflags="+faststart",  # Plan: reproducción web optimizada
    )

    EXPORT_CONFIG = FFmpegConfig(
        resolution=(1920, 1080),
        fps=30,
        preset="medium",
        crf=18,
        video_bitrate="5000k",
        maxrate="8000k",  # Plan: buffer alto para export final
        bufsize="10000k",  # Plan: buffer grande para calidad
        audio_bitrate="256k",
        audio_sample_rate=48000,
        scale_flags="lanczos",  # Plan: mejor calidad para export
        movflags="+faststart",  # Plan: reproducción web optimizada
    )

    # GPU Configurations según plan (líneas 579-590)
    NVIDIA_GPU_CONFIG = FFmpegConfig(
        resolution=(1920, 1080),
        fps=30,
        preset="fast",  # Plan: NVENC preset fast
        crf=20,
        video_bitrate="6000k",
        maxrate="9000k",
        bufsize="12000k",
        audio_bitrate="256k",
        audio_sample_rate=48000,
        use_hw_accel=True,
        hw_accel_type="nvenc",
        video_codec="h264_nvenc",  # Plan: especificar NVENC
        scale_flags="lanczos",  # Calidad alta
        movflags="+faststart",
    )

    AMD_GPU_CONFIG = FFmpegConfig(
        resolution=(1920, 1080),
        fps=30,
        preset="fast",
        crf=20,
        video_bitrate="6000k",
        maxrate="9000k",
        bufsize="12000k",
        audio_bitrate="256k",
        audio_sample_rate=48000,
        use_hw_accel=True,
        hw_accel_type="vaapi",
        video_codec="h264_vaapi",  # Plan: especificar VAAPI
        scale_flags="lanczos",
        movflags="+faststart",
    )

    # Alias para compatibilidad
    GPU_EXPORT_CONFIG = NVIDIA_GPU_CONFIG

    def __init__(self, ffmpeg_path: str = "ffmpeg"):
        """
        Initialize the FFmpeg ASS video generator.

        Args:
            ffmpeg_path: Ruta al ejecutable ffmpeg
        """
        self.ffmpeg_path = ffmpeg_path
        self.ass_generator = ASS_SubtitleGenerator()

        # Verificar que FFmpeg esté disponible
        self._verify_ffmpeg()

        # Detectar capacidades de hardware
        self.hw_capabilities = self._detect_hardware_capabilities()

    def _verify_ffmpeg(self) -> None:
        """Verifica que FFmpeg esté disponible y funcionando."""
        try:
            result = subprocess.run(
                [self.ffmpeg_path, "-version"],
                capture_output=True,
                text=True,
                timeout=10,
            )
            if result.returncode != 0:
                raise FFmpegError(f"FFmpeg no disponible o con error: {result.stderr}")
        except (subprocess.TimeoutExpired, FileNotFoundError) as e:
            raise FFmpegError(f"No se pudo ejecutar FFmpeg: {str(e)}")

    def _detect_hardware_capabilities(self) -> Dict[str, bool]:
        """Detecta las capacidades de aceleración por hardware."""
        capabilities = {"nvenc": False, "vaapi": False, "qsv": False}

        try:
            # Obtener encoders disponibles
            result = subprocess.run(
                [self.ffmpeg_path, "-encoders"],
                capture_output=True,
                text=True,
                timeout=10,
            )

            if result.returncode == 0:
                output = result.stdout.lower()
                capabilities["nvenc"] = "h264_nvenc" in output
                capabilities["vaapi"] = "h264_vaapi" in output
                capabilities["qsv"] = "h264_qsv" in output

        except (subprocess.TimeoutExpired, FileNotFoundError):
            pass

        return capabilities

    def generate_video(
        self,
        media_file: str,
        ass_file: str,
        output_path: str,
        config: Optional[FFmpegConfig] = None,
        progress_callback: Optional[Callable[[float], None]] = None,
    ) -> bool:
        """
        Genera video con subtítulos ASS hardcodeados.

        Args:
            media_file: Ruta del archivo de media fuente
            ass_file: Ruta del archivo ASS con subtítulos
            output_path: Ruta del video de salida
            config: Configuración FFmpeg (usa EXPORT_CONFIG por defecto)
            progress_callback: Callback para progreso (opcional)

        Returns:
            True si la generación fue exitosa

        Raises:
            FFmpegError: Si falla la generación
        """
        if config is None:
            config = self.EXPORT_CONFIG

        # Validar archivos de entrada
        if not os.path.exists(media_file):
            raise FFmpegError(f"Archivo de media no encontrado: {media_file}")
        if not os.path.exists(ass_file):
            raise FFmpegError(f"Archivo ASS no encontrado: {ass_file}")

        # Crear directorio de salida si no existe
        os.makedirs(os.path.dirname(output_path), exist_ok=True)

        # Construir comando FFmpeg
        cmd = self._build_ffmpeg_command(media_file, ass_file, output_path, config)

        try:
            # Ejecutar FFmpeg con seguimiento de progreso
            success = self._execute_ffmpeg_with_progress(
                cmd, progress_callback, self._get_media_duration(media_file)
            )

            if not success:
                raise FFmpegError("FFmpeg falló durante la ejecución")

            # Verificar que el archivo de salida fue creado
            if not os.path.exists(output_path) or os.path.getsize(output_path) == 0:
                raise FFmpegError("El archivo de salida no fue creado o está vacío")

            return True

        except Exception as e:
            # Limpiar archivo de salida parcial si existe
            if os.path.exists(output_path):
                try:
                    os.remove(output_path)
                except OSError:
                    pass
            raise FFmpegError(f"Error generando video: {str(e)}")

    def generate_preview_video(
        self,
        media_file: str,
        lyrics_model: LyricsModel,
        output_path: str,
        progress_callback: Optional[Callable[[float], None]] = None,
    ) -> bool:
        """
        Genera video de preview optimizado para velocidad.

        Args:
            media_file: Archivo de media fuente
            lyrics_model: Modelo de letras
            output_path: Ruta del video de preview
            progress_callback: Callback de progreso (opcional)

        Returns:
            True si la generación fue exitosa
        """
        # Generar archivo ASS temporal
        temp_ass_file = None
        try:
            temp_ass_file = self.ass_generator.generate_temp_ass_file(
                lyrics_model, self.PREVIEW_CONFIG.resolution
            )

            # Generar video con configuración de preview
            return self.generate_video(
                media_file,
                temp_ass_file,
                output_path,
                self.PREVIEW_CONFIG,
                progress_callback,
            )

        finally:
            # Limpiar archivo ASS temporal
            if temp_ass_file and os.path.exists(temp_ass_file):
                try:
                    os.remove(temp_ass_file)
                except OSError:
                    pass

    def generate_export_video(
        self,
        media_file: str,
        lyrics_model: LyricsModel,
        output_path: str,
        use_gpu: bool = True,
        progress_callback: Optional[Callable[[float], None]] = None,
    ) -> bool:
        """
        Genera video de export con máxima calidad.

        Args:
            media_file: Archivo de media fuente
            lyrics_model: Modelo de letras
            output_path: Ruta del video final
            use_gpu: Intentar usar aceleración GPU
            progress_callback: Callback de progreso (opcional)

        Returns:
            True si la generación fue exitosa
        """
        # Seleccionar configuración según plan (líneas 579-590)
        if use_gpu and self._can_use_hardware_acceleration():
            # Plan: configuraciones específicas por tipo de GPU
            hw_type = self._get_best_hw_accel()
            if hw_type == "nvenc":
                config = self.NVIDIA_GPU_CONFIG
            elif hw_type == "vaapi":
                config = self.AMD_GPU_CONFIG
            else:
                config = self._optimize_config_for_hardware(self.GPU_EXPORT_CONFIG)
        else:
            config = self.EXPORT_CONFIG

        # Generar archivo ASS temporal
        temp_ass_file = None
        try:
            temp_ass_file = self.ass_generator.generate_temp_ass_file(
                lyrics_model, config.resolution
            )

            return self.generate_video(
                media_file, temp_ass_file, output_path, config, progress_callback
            )

        finally:
            if temp_ass_file and os.path.exists(temp_ass_file):
                try:
                    os.remove(temp_ass_file)
                except OSError:
                    pass

    def _build_ffmpeg_command(
        self, media_file: str, ass_file: str, output_path: str, config: FFmpegConfig
    ) -> List[str]:
        """Construye el comando FFmpeg."""
        cmd = [self.ffmpeg_path]

        # Hardware acceleration input
        if config.use_hw_accel and config.hw_accel_type != "none":
            if config.hw_accel_type == "auto":
                hw_type = self._get_best_hw_accel()
            else:
                hw_type = config.hw_accel_type

            if hw_type == "nvenc":
                cmd.extend(["-hwaccel", "nvdec"])
            elif hw_type == "vaapi":
                cmd.extend(["-hwaccel", "vaapi"])
            elif hw_type == "qsv":
                cmd.extend(["-hwaccel", "qsv"])

        # Input file
        cmd.extend(["-i", media_file])

        # Video filters
        filters = []

        # Scale filter (configuración según plan)
        width, height = config.resolution
        if config.use_hw_accel and self._get_best_hw_accel() == "nvenc":
            filters.append(f"scale_npp={width}:{height}")
        elif config.use_hw_accel and self._get_best_hw_accel() == "vaapi":
            filters.append(f"scale_vaapi={width}:{height}")
        else:
            # Plan: usar scale_flags específicos (fast_bilinear para preview, lanczos para export)
            filters.append(f"scale={width}:{height}:flags={config.scale_flags}")

        # Hardware download si es necesario para subtítulos
        if config.use_hw_accel and self._get_best_hw_accel() in ["nvenc", "vaapi"]:
            filters.append("hwdownload")

        # Subtítulos ASS (siempre en CPU)
        # Escapar ruta del archivo ASS para FFmpeg
        ass_file_escaped = ass_file.replace("\\", "\\\\").replace(":", "\\:")
        if config.force_style:
            # Plan: usar force_style configurado
            filters.append(
                f"subtitles={ass_file_escaped}:force_style={config.force_style}"
            )
        else:
            # Fallback por defecto
            filters.append(f"subtitles={ass_file_escaped}")

        # Hardware upload si se usó download
        if config.use_hw_accel and self._get_best_hw_accel() in ["nvenc", "vaapi"]:
            filters.append("hwupload")

        # Aplicar filtros
        if filters:
            cmd.extend(["-vf", ",".join(filters)])

        # Video codec y configuración (plan: codecs específicos para GPU)
        cmd.extend(["-c:v", config.video_codec])

        # Hardware acceleration auto-detection si no se especificó codec
        if config.use_hw_accel and config.video_codec == "libx264":
            hw_type = self._get_best_hw_accel()
            if hw_type == "nvenc":
                cmd[-1] = "h264_nvenc"  # Reemplazar el codec
            elif hw_type == "vaapi":
                cmd[-1] = "h264_vaapi"
            elif hw_type == "qsv":
                cmd[-1] = "h264_qsv"

        # Video parameters
        cmd.extend(["-r", str(config.fps)])

        if not config.use_hw_accel or config.video_codec == "libx264":
            cmd.extend(["-preset", config.preset])
            cmd.extend(["-crf", str(config.crf)])

        # Video bitrate configuration (plan: incluir maxrate y bufsize)
        cmd.extend(["-b:v", config.video_bitrate])
        if config.maxrate:
            cmd.extend(["-maxrate", config.maxrate])
        if config.bufsize:
            cmd.extend(["-bufsize", config.bufsize])
        cmd.extend(["-pix_fmt", config.pixel_format])

        # Audio parameters
        cmd.extend(["-c:a", config.audio_codec])
        cmd.extend(["-b:a", config.audio_bitrate])
        cmd.extend(["-ar", str(config.audio_sample_rate)])

        # Output optimizations (plan: movflags configurables)
        if config.movflags:
            cmd.extend(["-movflags", config.movflags])

        # Extra arguments
        if config.extra_args:
            cmd.extend(config.extra_args)

        # Overwrite output
        cmd.append("-y")

        # Output file
        cmd.append(output_path)

        return cmd

    def _execute_ffmpeg_with_progress(
        self,
        cmd: List[str],
        progress_callback: Optional[Callable[[float], None]],
        duration: float,
    ) -> bool:
        """Ejecuta FFmpeg con seguimiento de progreso."""
        try:
            process = subprocess.Popen(
                cmd,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
                bufsize=1,
                universal_newlines=True,
            )

            # Leer stderr para obtener progreso
            stderr_output = []
            while True:
                line = process.stderr.readline()
                if not line:
                    break

                stderr_output.append(line)

                # Buscar información de progreso
                if progress_callback and "time=" in line:
                    try:
                        # Extraer tiempo actual del procesamiento
                        time_part = line.split("time=")[1].split()[0]
                        current_time = self._parse_ffmpeg_time(time_part)

                        if duration > 0:
                            progress = min(100.0, (current_time / duration) * 100)
                            progress_callback(progress)
                    except (IndexError, ValueError):
                        pass

            # Esperar a que termine el proceso
            process.wait()

            if process.returncode != 0:
                error_msg = "\n".join(stderr_output[-10:])  # Últimas 10 líneas de error
                raise FFmpegError(
                    f"FFmpeg falló (código {process.returncode}): {error_msg}"
                )

            return True

        except subprocess.TimeoutExpired:
            process.kill()
            raise FFmpegError("FFmpeg timeout")
        except Exception as e:
            if process.poll() is None:
                process.terminate()
            raise FFmpegError(f"Error ejecutando FFmpeg: {str(e)}")

    def _get_media_duration(self, media_file: str) -> float:
        """Obtiene la duración del archivo de media usando ffprobe."""
        try:
            cmd = [
                "ffprobe",
                "-v",
                "quiet",
                "-print_format",
                "json",
                "-show_format",
                "-show_streams",
                media_file,
            ]

            result = subprocess.run(cmd, capture_output=True, text=True, timeout=10)

            if result.returncode == 0:
                data = json.loads(result.stdout)
                duration = float(data["format"]["duration"])
                return duration

        except (subprocess.TimeoutExpired, json.JSONDecodeError, KeyError, ValueError):
            pass

        # Fallback: asumir duración por defecto
        return 180.0  # 3 minutos

    def _parse_ffmpeg_time(self, time_str: str) -> float:
        """Parsea string de tiempo FFmpeg a segundos."""
        try:
            # Formato: HH:MM:SS.mmm
            parts = time_str.split(":")
            hours = float(parts[0])
            minutes = float(parts[1])
            seconds = float(parts[2])
            return hours * 3600 + minutes * 60 + seconds
        except (ValueError, IndexError):
            return 0.0

    def _can_use_hardware_acceleration(self) -> bool:
        """Verifica si se puede usar aceleración por hardware."""
        return any(self.hw_capabilities.values())

    def _get_best_hw_accel(self) -> str:
        """Obtiene el mejor tipo de aceleración por hardware disponible."""
        if self.hw_capabilities.get("nvenc", False):
            return "nvenc"
        elif self.hw_capabilities.get("vaapi", False):
            return "vaapi"
        elif self.hw_capabilities.get("qsv", False):
            return "qsv"
        else:
            return "none"

    def _optimize_config_for_hardware(self, config: FFmpegConfig) -> FFmpegConfig:
        """Optimiza configuración para el hardware disponible."""
        optimized = FFmpegConfig(**config.__dict__.copy())

        hw_type = self._get_best_hw_accel()

        if hw_type == "nvenc":
            # Optimizaciones para NVIDIA
            optimized.preset = "fast"
            optimized.extra_args.extend(["-rc", "vbr", "-cq", "20"])
        elif hw_type == "vaapi":
            # Optimizaciones para Intel/AMD VAAPI
            optimized.extra_args.extend(["-qp", "20"])
        elif hw_type == "qsv":
            # Optimizaciones para Intel QuickSync
            optimized.preset = "medium"
            optimized.extra_args.extend(["-global_quality", "20"])

        return optimized

    @classmethod
    def create_optimized_config(
        cls,
        purpose: str = "export",  # "preview", "export", "gpu_nvidia", "gpu_amd"
        resolution: Tuple[int, int] = (1920, 1080),
        custom_params: Optional[Dict[str, Any]] = None,
    ) -> FFmpegConfig:
        """
        Crea configuraciones optimizadas según las especificaciones del plan.

        Args:
            purpose: Tipo de configuración ("preview", "export", "gpu_nvidia", "gpu_amd")
            resolution: Resolución deseada
            custom_params: Parámetros personalizados adicionales

        Returns:
            FFmpegConfig optimizada según el plan
        """
        base_configs = {
            "preview": cls.PREVIEW_CONFIG,
            "export": cls.EXPORT_CONFIG,
            "gpu_nvidia": cls.NVIDIA_GPU_CONFIG,
            "gpu_amd": cls.AMD_GPU_CONFIG,
        }

        if purpose not in base_configs:
            raise ValueError(
                f"Purpose '{purpose}' not supported. Use: {list(base_configs.keys())}"
            )

        # Crear copia de configuración base
        base = base_configs[purpose]
        config_dict = {
            "resolution": resolution,
            "fps": base.fps,
            "video_codec": base.video_codec,
            "audio_codec": base.audio_codec,
            "preset": base.preset,
            "crf": base.crf,
            "video_bitrate": base.video_bitrate,
            "audio_bitrate": base.audio_bitrate,
            "audio_sample_rate": base.audio_sample_rate,
            "pixel_format": base.pixel_format,
            "use_hw_accel": base.use_hw_accel,
            "hw_accel_type": base.hw_accel_type,
            "scale_flags": base.scale_flags,
            "maxrate": base.maxrate,
            "bufsize": base.bufsize,
            "movflags": base.movflags,
            "force_style": base.force_style,
            "extra_args": base.extra_args[:] if base.extra_args else [],
        }

        # Aplicar parámetros personalizados
        if custom_params:
            config_dict.update(custom_params)

        return FFmpegConfig(**config_dict)

    def get_system_info(self) -> Dict[str, Any]:
        """
        Obtiene información del sistema para diagnóstico.

        Returns:
            Dict con información del sistema
        """
        info = {
            "ffmpeg_path": self.ffmpeg_path,
            "ffmpeg_available": True,
            "hardware_capabilities": self.hw_capabilities,
            "recommended_config": "GPU"
            if self._can_use_hardware_acceleration()
            else "CPU",
        }

        try:
            # Versión de FFmpeg
            result = subprocess.run(
                [self.ffmpeg_path, "-version"],
                capture_output=True,
                text=True,
                timeout=10,
            )
            if result.returncode == 0:
                lines = result.stdout.split("\n")
                info["ffmpeg_version"] = lines[0] if lines else "Unknown"
        except:
            info["ffmpeg_available"] = False
            info["ffmpeg_version"] = "Not available"

        return info

    @staticmethod
    def estimate_generation_time(
        media_duration: float, use_gpu: bool = False, is_preview: bool = False
    ) -> float:
        """
        Estima el tiempo de generación de video.

        Args:
            media_duration: Duración del media en segundos
            use_gpu: Si se usa aceleración GPU
            is_preview: Si es generación de preview

        Returns:
            Tiempo estimado en segundos
        """
        base_factor = 0.3 if is_preview else 0.8  # Preview es más rápido

        if use_gpu:
            base_factor *= 0.5  # GPU es ~2x más rápido

        # Factores adicionales
        overhead = 5.0  # Overhead fijo en segundos

        return (media_duration * base_factor) + overhead
