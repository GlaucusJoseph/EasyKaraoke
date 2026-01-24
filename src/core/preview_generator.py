"""Preview Generator - Optimized for fast preview generation.

Fase 1 (PLAN_PREVIEW_SYSTEM.md):
- Hereda de FFmpegVideoGenerator con configuración optimizada para velocidad
- Parámetros FFmpeg ajustados para preview rápido (ultrafast, baja calidad)
- Gestión de archivos temporales
- Progress callbacks para UI responsive
"""

from __future__ import annotations

import logging
import tempfile
from pathlib import Path
from typing import Optional

from src.core.canvas_renderer import CanvasRenderer
from src.core.ffmpeg_video_generator import (
    FFmpegVideoGenerator,
    FFmpegVideoGeneratorError,
)

logger = logging.getLogger(__name__)


class PreviewGeneratorError(FFmpegVideoGeneratorError):
    """Exception raised when preview generation fails."""


class PreviewGenerator(FFmpegVideoGenerator):
    """Generator optimizado para preview rápido de baja calidad.

    Diferencias con FFmpegVideoGenerator:
    - Resolución más baja (640x360 por defecto)
    - FPS reducido (15 por defecto)
    - Preset ultrafast para máxima velocidad
    - CRF más alto (peor calidad, mejor velocidad)
    - Bitrate reducido
    """

    # Configuración predeterminada para velocidad máxima
    DEFAULT_PREVIEW_CONFIG = {
        "resolution": (640, 360),  # 16:9 ratio, good balance
        "fps": 15.0,  # Half of normal 30fps
        "bitrate_video": "500k",  # Low bitrate for speed
        "bitrate_audio": "64k",  # Minimal audio bitrate
        "preset": "ultrafast",  # Fastest encoding preset
        "crf": 35,  # High CRF = lower quality but faster
    }

    def __init__(
        self,
        canvas_renderer: CanvasRenderer,
        *,
        preview_config: Optional[dict] = None,
        fps: Optional[float] = None,
        output_path: Optional[str] = None,
    ):
        """Initialize preview generator with optimized settings.

        Args:
            canvas_renderer: Configured CanvasRenderer (with video/audio/lyrics set)
            preview_config: Optional config override (uses DEFAULT_PREVIEW_CONFIG by default)
            fps: Override FPS (uses preview_config fps if None)
            output_path: Optional output path (can be set later)
        """
        # Merge config with defaults
        config = self.DEFAULT_PREVIEW_CONFIG.copy()
        if preview_config:
            config.update(preview_config)

        self.preview_config = config

        # Use preview FPS or config FPS
        preview_fps = fps if fps is not None else config["fps"]

        # Initialize parent with preview FPS
        super().__init__(canvas_renderer, fps=preview_fps, output_path=output_path)

        # Store original canvas size (preview scaling happens in FFmpeg)
        self._original_width = canvas_renderer.width
        self._original_height = canvas_renderer.height
        
        preview_width, preview_height = config["resolution"]

        logger.info(
            "PreviewGenerator initialized: rendering at %dx%d (optimized for speed), FFmpeg scaling to %dx%d @ %.1f FPS",
            self._original_width,
            self._original_height,
            preview_width,
            preview_height,
            preview_fps,
        )

    def generate_preview(
        self,
        output_path: Optional[str] = None,
        *,
        progress_callback: Optional[callable] = None,
    ) -> bool:
        """Genera preview rápido con configuración optimizada.

        Args:
            output_path: Path for output file (creates temp file if None)
            progress_callback: Optional callback(progress: float) where 0.0-1.0

        Returns:
            True if successful, False if cancelled or error

        Raises:
            PreviewGeneratorError: If generation fails
        """
        if output_path is None:
            # Create temporary file for preview
            with tempfile.NamedTemporaryFile(
                suffix=".mp4",
                delete=False,
                dir=tempfile.gettempdir(),
                prefix="ek_preview_",
            ) as tmp:
                output_path = tmp.name

        self.output_path = output_path

        try:
            return self.generate_video(
                output_path, fps=self.fps, progress_callback=progress_callback
            )
        except FFmpegVideoGeneratorError as e:
            raise PreviewGeneratorError(f"Preview generation failed: {e}") from e

    def get_estimated_time(self) -> float:
        """Estima tiempo de generación basado en duración del contenido.

        Returns:
            Estimated generation time in seconds
        """
        duration = self.canvas_renderer.get_duration()
        if duration <= 0:
            return 0.0

        # Rough estimation based on experience:
        # Preview generation is typically 3-5x faster than real-time
        # But factor in initial overhead and rendering time
        base_time = max(2.0, duration * 0.3)  # Minimum 2 seconds overhead

        # Adjust for resolution - lower res = faster
        width, height = self.preview_config["resolution"]
        resolution_factor = (width * height) / (1920 * 1080)  # Relative to 1080p

        estimated = base_time * resolution_factor

        logger.debug(
            "Estimated preview time: %.1fs (duration=%.1fs, resolution=%dx%d)",
            estimated,
            duration,
            width,
            height,
        )

        return estimated

    def cleanup(self) -> None:
        """Clean up resources (canvas size was never modified, so no restoration needed)."""
        # Canvas renderer was never modified, so no cleanup needed
        logger.debug("PreviewGenerator cleanup completed")

    # -------- Override FFmpeg settings for preview --------

    def _combine_with_ffmpeg(
        self, tmp_dir: Path, output_path: str, fps: float, duration: float
    ) -> bool:
        """Override with preview-optimized FFmpeg parameters."""
        if self._cancelled:
            return False

        # Get audio source from canvas renderer
        audio_path: Optional[str] = None
        if self.canvas_renderer.audio_component:
            audio_path = self.canvas_renderer.audio_component.audio_path
        elif self.canvas_renderer.video_component:
            # Use audio from video if available
            audio_path = self.canvas_renderer.video_component.video_path

        width, height = self.preview_config["resolution"]

        # Build FFmpeg command with preview-optimized settings
        cmd = [
            self._ffmpeg,
            "-y",  # Overwrite output
            "-framerate",
            f"{fps:.2f}",
            "-i",
            str(tmp_dir / "frame_%06d.png"),
        ]

        # Add audio if available
        if audio_path and Path(audio_path).exists():
            cmd += ["-i", str(audio_path)]

        # Video encoding settings (OPTIMIZED FOR SPEED)
        cmd += [
            "-c:v",
            "libx264",
            "-preset",
            self.preview_config["preset"],  # ultrafast
            "-crf",
            str(self.preview_config["crf"]),  # 35 (lower quality)
            "-b:v",
            self.preview_config["bitrate_video"],  # 500k
            "-pix_fmt",
            "yuv420p",  # Compatibility
            "-vf",
            f"scale={width}:{height}",  # Preview resolution
        ]

        # Audio codec if audio present (OPTIMIZED FOR SPEED)
        if audio_path:
            cmd += [
                "-c:a",
                "aac",
                "-b:a",
                self.preview_config["bitrate_audio"],  # 64k
                "-ac",
                "2",  # Force stereo (faster than analyzing)
                "-ar",
                "22050",  # Lower sample rate for speed
                "-shortest",
            ]

        cmd.append(str(output_path))

        try:
            logger.info("Running FFmpeg for preview generation...")
            logger.debug("FFmpeg command: %s", " ".join(cmd))

            import subprocess

            result = subprocess.run(
                cmd,
                capture_output=True,
                text=True,
                check=True,
                timeout=max(60, int(duration * 2)),  # More generous timeout for preview
            )

            logger.info("Preview generation complete: %s", output_path)
            return True

        except subprocess.TimeoutExpired:
            logger.error("FFmpeg preview encoding timeout")
            raise PreviewGeneratorError("FFmpeg preview encoding timeout") from None
        except subprocess.CalledProcessError as e:
            stderr = (e.stderr or "").strip()
            logger.error("FFmpeg preview encoding failed: %s", stderr)
            raise PreviewGeneratorError(
                f"FFmpeg preview encoding failed: {stderr}"
            ) from e
        except Exception as e:
            logger.error("Unexpected error during FFmpeg preview encoding: %s", e)
            raise PreviewGeneratorError(f"Preview encoding error: {e}") from e

    def __del__(self):
        """Destructor - no cleanup needed since canvas wasn't modified."""
        pass
