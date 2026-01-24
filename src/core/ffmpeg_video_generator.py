"""FFmpeg-based video generator for exporting composed canvas.

Phase 6.1 (PLAN_CANVAS_BASE.md):
- Integrates with CanvasRenderer to render full canvas frames
- Uses FFmpeg to encode frames + audio into final video
- Supports progress reporting and cancellation
"""

from __future__ import annotations

import logging
import subprocess
import tempfile
from pathlib import Path
from typing import Optional

from PIL import Image

from src.core.canvas_renderer import CanvasRenderer
from src.core.video_component_renderer import _get_ffmpeg_path

logger = logging.getLogger(__name__)


class FFmpegVideoGeneratorError(Exception):
    """Exception raised when video generation fails."""


class FFmpegVideoGenerator:
    """Generate video from CanvasRenderer using FFmpeg."""

    def __init__(
        self,
        canvas_renderer: CanvasRenderer,
        *,
        fps: float = 30.0,
        output_path: Optional[str] = None,
    ):
        """Initialize video generator.

        Args:
            canvas_renderer: Configured CanvasRenderer (with video/audio/lyrics set)
            fps: Output video frame rate
            output_path: Optional output path (can be set later)
        """
        self.canvas_renderer = canvas_renderer
        self.fps = float(fps)
        self.output_path: Optional[str] = output_path

        ffmpeg = _get_ffmpeg_path()
        if not ffmpeg:
            raise FFmpegVideoGeneratorError(
                "FFmpeg is not available. Please install it or place it in the 'ffmpeg/' directory."
            )
        self._ffmpeg = ffmpeg

        self._cancelled = False

    def generate_video(
        self,
        output_path: str,
        *,
        fps: Optional[float] = None,
        progress_callback: Optional[callable] = None,
    ) -> bool:
        """Generate video file from canvas.

        Args:
            output_path: Path to output video file
            fps: Override frame rate (uses self.fps if None)
            progress_callback: Optional callback(progress: float) where 0.0-1.0

        Returns:
            True if successful, False if cancelled or error

        Raises:
            FFmpegVideoGeneratorError: If generation fails
        """
        self._cancelled = False
        fps_actual = float(fps) if fps is not None else self.fps

        duration = self.canvas_renderer.get_duration()
        if duration <= 0:
            raise FFmpegVideoGeneratorError("Canvas duration is zero or invalid.")

        total_frames = int(round(duration * fps_actual))
        frame_time = 1.0 / fps_actual

        logger.info(
            "Generating video: %s frames at %.2f FPS, duration=%.2fs",
            total_frames,
            fps_actual,
            duration,
        )

        # Strategy: render frames to temporary PNG files, then encode with FFmpeg
        with tempfile.TemporaryDirectory(prefix="ek_video_") as tmpdir:
            tmp_path = Path(tmpdir)

            # Render frames
            if not self._render_frames(
                tmp_path, total_frames, frame_time, duration, progress_callback
            ):
                return False

            # Combine with FFmpeg
            if not self._combine_with_ffmpeg(
                tmp_path, output_path, fps_actual, duration
            ):
                return False

        logger.info("Video generation complete: %s", output_path)
        return True

    def cancel(self) -> None:
        """Cancel video generation (safe to call from any thread)."""
        self._cancelled = True

    # -------- Internals --------

    def _render_frames(
        self,
        tmp_dir: Path,
        total_frames: int,
        frame_time: float,
        duration: float,
        progress_callback: Optional[callable],
    ) -> bool:
        """Render canvas frames to temporary PNG files.

        Returns:
            True if successful, False if cancelled
        """
        for frame_idx in range(total_frames):
            if self._cancelled:
                logger.info("Video generation cancelled")
                return False

            t = min(float(frame_idx) * frame_time, duration)
            frame_path = tmp_dir / f"frame_{frame_idx:06d}.png"

            try:
                # Render frame using CanvasRenderer
                frame = self.canvas_renderer.render_frame(t)

                if frame is None or frame.size == 0:
                    logger.warning("Empty frame at t=%.3f, skipping", t)
                    continue

                # Convert RGBA numpy to PIL Image and save as PNG
                # Use optimize=False and compress_level=1 for faster saves in preview
                img = Image.fromarray(frame, mode="RGBA")
                img.save(frame_path, "PNG", optimize=False, compress_level=1)

                # Progress callback
                if progress_callback is not None:
                    progress = float(frame_idx + 1) / float(total_frames)
                    progress_callback(progress)

            except Exception as e:
                logger.error("Error rendering frame %d at t=%.3f: %s", frame_idx, t, e)
                # Continue with next frame rather than failing completely
                continue

        return True

    def _combine_with_ffmpeg(
        self, tmp_dir: Path, output_path: str, fps: float, duration: float
    ) -> bool:
        """Combine rendered frames + audio into final video using FFmpeg.

        Returns:
            True if successful, False if error
        """
        if self._cancelled:
            return False

        # Get audio source from canvas renderer
        audio_path: Optional[str] = None
        if self.canvas_renderer.audio_component:
            audio_path = self.canvas_renderer.audio_component.audio_path
        elif self.canvas_renderer.video_component:
            # Use audio from video if available
            audio_path = self.canvas_renderer.video_component.video_path

        w = int(self.canvas_renderer.width)
        h = int(self.canvas_renderer.height)

        # Build FFmpeg command
        # Input: PNG sequence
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

        # Output settings (HIGH QUALITY for final export)
        cmd += [
            "-c:v",
            "libx264",
            "-preset",
            "medium",  # Good balance of quality/speed
            "-crf",
            "18",  # Higher quality than preview (lower CRF = better quality)
            "-b:v",
            "8000k",  # High bitrate for 1080p quality
            "-maxrate", 
            "10000k",  # Max bitrate ceiling
            "-bufsize",
            "16000k",  # Buffer size for consistent quality
            "-pix_fmt",
            "yuv420p",  # Compatibility
            "-vf",
            f"scale={w}:{h}:flags=lanczos",  # High quality scaling
        ]

        # Audio codec if audio present (HIGH QUALITY for final export)
        if audio_path:
            cmd += [
                "-c:a", "aac", 
                "-b:a", "256k",  # Higher quality audio than preview
                "-ar", "48000",  # Full sample rate (vs 22050 in preview)
                "-ac", "2",      # Stereo
                "-shortest"
            ]

        cmd.append(str(output_path))

        try:
            logger.info("Running FFmpeg to encode video...")
            result = subprocess.run(
                cmd,
                capture_output=True,
                text=True,
                check=True,
                timeout=max(300, int(duration * 2)),  # Reasonable timeout
            )
            return True
        except subprocess.TimeoutExpired:
            logger.error("FFmpeg encoding timeout")
            raise FFmpegVideoGeneratorError("FFmpeg encoding timeout") from None
        except subprocess.CalledProcessError as e:
            stderr = (e.stderr or "").strip()
            logger.error("FFmpeg encoding failed: %s", stderr)
            raise FFmpegVideoGeneratorError(f"FFmpeg encoding failed: {stderr}") from e
        except Exception as e:
            logger.error("Unexpected error during FFmpeg encoding: %s", e)
            raise FFmpegVideoGeneratorError(f"Encoding error: {e}") from e
