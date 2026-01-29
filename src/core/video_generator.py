"""Video generation module for EasyKaraoke application.

This module handles the generation of the final karaoke video by combining
the original audio/video with styled subtitle overlays.

Features:
- Generates preview videos (720p, lower quality) for faster iteration
- Generates final videos (full quality) for export
- Supports FFmpeg subtitle insertion for better performance
- Supports MoviePy TextClip rendering (legacy method)
- Applies effects (fade, slide, highlight) to subtitles
"""

from __future__ import annotations

import logging
import platform
import queue
import subprocess
import sys
import threading
import time
from pathlib import Path
from typing import TYPE_CHECKING, Callable, Optional

import numpy as np

if TYPE_CHECKING:
    from src.models import LyricsModel

# MoviePy imports with version compatibility
try:
    # MoviePy 2.x uses different import path
    from moviepy import (
        AudioFileClip,
        ColorClip,
        CompositeVideoClip,
        TextClip,
        VideoFileClip,
    )

    MOVIEPY_AVAILABLE = True
except ImportError:
    # Fallback for MoviePy 1.x
    try:
        from moviepy.editor import (  # pyright: ignore[reportMissingImports]
            AudioFileClip,
            ColorClip,
            CompositeVideoClip,
            TextClip,
            VideoFileClip,
        )

        MOVIEPY_AVAILABLE = True
    except ImportError:
        MOVIEPY_AVAILABLE = False

# Configure logging
logger = logging.getLogger(__name__)


class VideoGenerationError(Exception):
    """Exception raised when video generation fails."""

    pass


class VideoGenerator:
    """Generates karaoke videos with styled subtitles."""

    # Default video settings
    DEFAULT_VIDEO_SIZE = (1920, 1080)
    DEFAULT_FPS = 30
    DEFAULT_BACKGROUND_COLOR = (0, 0, 0)  # Black

    # Preview video settings (optimized for speed over quality)
    PREVIEW_VIDEO_SIZE = (854, 480)  # SD 16:9, much faster than 720p
    PREVIEW_FPS = 24  # Slightly lower FPS is enough for preview
    PREVIEW_VIDEO_BITRATE = "1000k"  # Lower bitrate for faster encoding
    PREVIEW_AUDIO_BITRATE = "96k"  # Lower audio bitrate
    PREVIEW_ENCODING_PRESET = (
        "superfast"  # Faster than veryfast, still reasonably compatible
    )

    # Position mappings (position name -> (x, y) or function)
    POSITION_MAP = {
        "Centro": "center",
        "Arriba": ("center", 100),
        "Abajo": ("center", "bottom"),
    }

    def __init__(self, lyrics_model: LyricsModel):
        """Initialize video generator.

        Args:
            lyrics_model: LyricsModel containing blocks with timings and styles
        """
        if not MOVIEPY_AVAILABLE:
            raise VideoGenerationError(
                "MoviePy is not installed. Please install it to generate videos."
            )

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
            f"VideoGenerator initialized with {self.lyrics_model.count()} blocks"
        )
        logger.debug(f"Global styles: {self.lyrics_model.global_styles}")

    def _resolve_font_path(self, font_name: str) -> str:
        """Resolve font name to font file path.

        On Windows, MoviePy/Pillow requires full paths to font files.
        This method attempts to find the font file in system directories.

        Args:
            font_name: Name of the font (e.g., "Arial", "Times New Roman")

        Returns:
            Path to font file, or fallback font if not found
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

        # If all else fails, return the original name and let MoviePy try
        logger.warning(f"Could not resolve font path for '{font_name}', using as-is")
        return font_name

    def generate_video(
        self,
        media_file_path: str,
        output_path: str,
        video_size: Optional[tuple[int, int]] = None,
        fps: Optional[int] = None,
        video_bitrate: Optional[str] = None,
        encoding_preset: Optional[str] = None,
        progress_callback: Optional[Callable[[float, str], None]] = None,
        is_preview: bool = False,
        project_dir: Optional[Path] = None,
        ass_file_path: Optional[str] = None,
        use_ffmpeg_subtitles: bool = False,
    ) -> None:
        """Generate karaoke video with styled subtitles.

        Args:
            media_file_path: Path to the original audio/video file
            output_path: Path where the output video will be saved
            video_size: Optional video size (width, height). If None, uses original size
                       or default size for audio files
            fps: Optional frames per second for the output video. If None, uses original FPS
            video_bitrate: Optional video bitrate (e.g., "5000k"). If None, uses original or estimates
            encoding_preset: Optional encoding preset (e.g., "medium", "slow"). If None, uses defaults
            progress_callback: Optional callback function(progress: float, status: str)
                             where progress is 0.0 to 1.0
            is_preview: If True, generate a lower quality preview video
            project_dir: Optional project directory. Required if is_preview=True and
                        output_path is not provided
            ass_file_path: Path to ASS subtitle file. Required if use_ffmpeg_subtitles=True
            use_ffmpeg_subtitles: If True, generate video without subtítulos and insert
                                them using FFmpeg. If False, use MoviePy TextClip (default)

        Raises:
            VideoGenerationError: If video generation fails
        """
        try:
            # Handle preview mode: adjust output path and settings
            if is_preview:
                if project_dir:
                    output_path = str(Path(project_dir) / "preview.mp4")
                else:
                    # If no project_dir provided, use output_path as-is
                    # but log a warning
                    logger.warning(
                        "is_preview=True but project_dir not provided, "
                        "using provided output_path"
                    )
                logger.info(f"Generating preview video: {output_path}")

            self._report_progress(
                progress_callback, 0.0, "Cargando archivo de media..."
            )

            # Load media file
            media_file = Path(media_file_path)
            if not media_file.exists():
                raise VideoGenerationError(f"Media file not found: {media_file_path}")

            # Determine if it's audio or video
            is_video = self._is_video_file(media_file_path)

            # Load media file first to get original size, FPS, and bitrate if needed
            original_fps = None
            original_bitrate = None
            if is_video:
                base_clip = VideoFileClip(media_file_path)
                duration = base_clip.duration
                original_size = base_clip.size
                original_fps = base_clip.fps if hasattr(base_clip, "fps") else None
                # Try to get original bitrate from video metadata
                # Note: MoviePy doesn't directly expose bitrate, so we'll estimate if needed
                try:
                    # Estimate bitrate from file size and duration
                    file_size_bytes = Path(media_file_path).stat().st_size
                    duration_seconds = duration
                    if duration_seconds > 0:
                        # Rough estimate: assume 80% video, 20% audio
                        estimated_total_bitrate = (file_size_bytes * 8) / (
                            duration_seconds * 1000
                        )  # kbps
                        # Estimate video bitrate (subtract ~192k for audio)
                        original_bitrate = max(
                            1000, int(estimated_total_bitrate * 0.8 - 192)
                        )
                        original_bitrate = f"{original_bitrate}k"
                except Exception:
                    pass
            else:
                audio_clip = AudioFileClip(media_file_path)
                duration = audio_clip.duration
                original_size = None

            # Determine video size and fps based on preview mode
            if is_preview:
                # For preview, use lower resolution and FPS for speed
                size = self.PREVIEW_VIDEO_SIZE
                output_fps = self.PREVIEW_FPS
            else:
                # Normal mode: use provided size or original/default
                if is_video:
                    size = video_size or original_size
                    # Use provided fps, or original fps, or default
                    output_fps = (
                        fps
                        if fps is not None
                        else (original_fps if original_fps else self.DEFAULT_FPS)
                    )
                else:
                    size = video_size or self.DEFAULT_VIDEO_SIZE
                    output_fps = fps if fps is not None else self.DEFAULT_FPS

            # Apply size adjustments
            if is_video:
                # Resize video if needed (preview mode or explicit size change)
                if is_preview or (video_size and original_size != video_size):
                    if size and original_size != size:
                        base_clip = base_clip.resized(size)
                        logger.info(f"Resized video from {original_size} to {size}")
                else:
                    size = original_size
            else:
                # For audio files, create a black video background
                # audio_clip already loaded above
                # size already determined above

                # Create black background video
                base_clip = ColorClip(
                    size=size,
                    color=self.DEFAULT_BACKGROUND_COLOR,
                    duration=duration,
                )
                base_clip = base_clip.with_audio(audio_clip)

            # Handle subtitle generation based on method
            if use_ffmpeg_subtitles:
                # Generate video base without subtitles (will insert with FFmpeg later)
                if not ass_file_path:
                    raise VideoGenerationError(
                        "ass_file_path is required when use_ffmpeg_subtitles=True"
                    )
                ass_file = Path(ass_file_path)
                if not ass_file.exists():
                    raise VideoGenerationError(
                        f"ASS subtitle file not found: {ass_file_path}"
                    )

                logger.info(
                    "Using FFmpeg for subtitle insertion - generating base video only"
                )
                final_clip = base_clip
                logger.info(
                    f"Base video generated. Duration: {final_clip.duration:.2f}s. "
                    "Subtitles will be inserted with FFmpeg."
                )
            else:
                # Generate subtitles with MoviePy TextClip (original method)
                self._report_progress(
                    progress_callback, 0.1, "Generando clips de subtítulos..."
                )

                # Get positioned blocks
                blocks = self.lyrics_model.get_positioned_blocks()
                total_blocks = self.lyrics_model.count()
                logger.info(
                    f"Total blocks in model: {total_blocks}, "
                    f"Positioned blocks: {len(blocks)}"
                )

                if not blocks:
                    logger.warning(
                        "No positioned blocks found, generating video without subtitles"
                    )
                else:
                    # Log first few blocks for debugging
                    for i, block in enumerate(blocks[:3]):
                        logger.info(
                            f"Block {block.id}: '{block.text[:30]}...' "
                            f"[{block.start_time:.2f}s - {block.end_time:.2f}s] "
                            f"duration={block.duration():.2f}s"
                        )

                # Detect and log overlapping blocks
                overlaps = self._detect_overlapping_blocks(blocks)
                if overlaps:
                    logger.info(
                        f"Detected {len(overlaps)} overlapping block pairs. "
                        "They will be composited together."
                    )
                    for block1_id, block2_id, overlap_duration in overlaps[
                        :5
                    ]:  # Log first 5
                        logger.debug(
                            f"Blocks {block1_id} and {block2_id} overlap "
                            f"for {overlap_duration:.2f}s"
                        )

                # Generate text clips for each block
                text_clips = []
                for i, block in enumerate(blocks):
                    try:
                        # Report progress for text clip generation
                        block_progress = 0.1 + (0.7 * (i / max(len(blocks), 1)))
                        self._report_progress(
                            progress_callback,
                            block_progress,
                            f"Procesando bloque {i + 1}/{len(blocks)}...",
                        )

                        text_clip = self._create_text_clip_for_block(block, size)
                        if text_clip:
                            text_clips.append(text_clip)
                            logger.debug(f"✓ Text clip created for block {block.id}")
                        else:
                            logger.warning(
                                f"✗ Text clip returned None for block {block.id}"
                            )
                    except Exception as e:
                        logger.error(
                            f"Error creating text clip for block {block.id}: {e}",
                            exc_info=True,
                        )
                        # Continue with other blocks even if one fails

                self._report_progress(progress_callback, 0.8, "Combinando clips...")

                # Combine base clip with text overlays
                # CompositeVideoClip handles overlapping clips automatically:
                # - Clips are rendered in the order they appear in the list
                # - Later clips appear on top of earlier clips (z-index ordering)
                # - Each clip respects its start_time and duration
                # - Transparency is handled automatically
                # - Multiple overlapping text clips will be visible simultaneously
                if text_clips:
                    final_clip = CompositeVideoClip([base_clip] + text_clips)
                    logger.info(
                        f"Combined {len(text_clips)} text clips with base video/audio. "
                        f"Total duration: {final_clip.duration:.2f}s"
                    )
                else:
                    final_clip = base_clip
                    logger.info(
                        "No text clips to composite, using base clip only. "
                        f"Duration: {final_clip.duration:.2f}s"
                    )

            self._report_progress(progress_callback, 0.85, "Exportando video...")

            # Write output video
            output_file = Path(output_path)
            output_file.parent.mkdir(parents=True, exist_ok=True)

            # Get video duration for progress estimation
            video_duration = (
                final_clip.duration if hasattr(final_clip, "duration") else None
            )

            # Configure codec and quality based on preview mode
            codec = "libx264"
            audio_codec = "aac"

            if is_preview:
                # Lower quality settings for preview
                bitrate = self.PREVIEW_VIDEO_BITRATE
                audio_bitrate = self.PREVIEW_AUDIO_BITRATE
                preset = self.PREVIEW_ENCODING_PRESET
                logger.info(
                    f"Using preview settings: size={size}, fps={output_fps}, "
                    f"bitrate={bitrate}, audio_bitrate={audio_bitrate}, "
                    f"preset={preset}"
                )
            else:
                # Normal quality settings (use provided values, original, or defaults)
                if video_bitrate:
                    bitrate = video_bitrate
                elif original_bitrate:
                    bitrate = original_bitrate
                    logger.info(f"Using original video bitrate: {bitrate}")
                else:
                    # Estimate bitrate based on resolution
                    if size:
                        width, height = size
                        pixels = width * height
                        # Rough estimate: ~0.1 bits per pixel per frame at 30fps
                        estimated_bitrate = int((pixels * 0.1 * output_fps) / 1000)
                        bitrate = f"{max(2000, min(8000, estimated_bitrate))}k"
                        logger.info(f"Estimated bitrate based on resolution: {bitrate}")
                    else:
                        bitrate = "5000k"

                audio_bitrate = "192k"
                preset = encoding_preset if encoding_preset else "medium"
                logger.info(
                    f"Using export settings: size={size}, fps={output_fps}, "
                    f"bitrate={bitrate}, preset={preset}"
                )

            # If using FFmpeg subtitles, save to temporary file first
            if use_ffmpeg_subtitles:
                temp_output = (
                    output_file.parent / f"{output_file.stem}_temp{output_file.suffix}"
                )
                temp_output_path = str(temp_output)
            else:
                temp_output_path = str(output_file)

            # Additional FFmpeg parameters for better compatibility
            ffmpeg_params = []
            if is_preview:
                # For preview: add parameters to improve AAC compatibility
                ffmpeg_params.extend(
                    [
                        "-strict",
                        "-2",  # Allow experimental codecs (needed for some AAC features)
                        "-aac_coder",
                        "twoloop",  # Use two-loop AAC encoder for better compatibility
                    ]
                )
            else:
                # For final export: ensure high quality AAC
                ffmpeg_params.extend(
                    [
                        "-strict",
                        "-2",
                        "-aac_coder",
                        "twoloop",
                    ]
                )

            # Monitor write_videofile progress in a separate thread
            # MoviePy doesn't provide progress callbacks, so we estimate based on file size
            import os
            import threading

            initial_size = 0
            if os.path.exists(temp_output_path):
                initial_size = os.path.getsize(temp_output_path)

            progress_monitor_active = threading.Event()
            progress_monitor_active.set()

            def monitor_write_progress():
                """Monitor file size to estimate write progress."""
                last_progress_report = time.time()
                while progress_monitor_active.is_set():
                    try:
                        if os.path.exists(temp_output_path):
                            current_size = os.path.getsize(temp_output_path)
                            if video_duration and current_size > initial_size:
                                # Very rough estimate: assume linear file growth
                                # This is not accurate but gives visual feedback
                                size_progress = min(
                                    0.95,
                                    (current_size - initial_size)
                                    / max(1, current_size),
                                )
                                # Map to progress range 0.85-0.95 (for write_videofile)
                                estimated_progress = 0.85 + (size_progress * 0.1)

                                current_time = time.time()
                                if (
                                    current_time - last_progress_report > 0.5
                                ):  # Report every 0.5s
                                    self._report_progress(
                                        progress_callback,
                                        estimated_progress,
                                        f"Exportando video... ({int(size_progress * 100)}%)",
                                    )
                                    last_progress_report = current_time
                    except Exception:
                        pass
                    time.sleep(0.2)  # Check every 200ms

            # Start progress monitor thread
            monitor_thread = threading.Thread(
                target=monitor_write_progress, daemon=True
            )
            monitor_thread.start()

            try:
                final_clip.write_videofile(
                    temp_output_path,
                    fps=output_fps,
                    codec=codec,
                    audio_codec=audio_codec,
                    bitrate=bitrate,
                    audio_bitrate=audio_bitrate,
                    preset=preset,
                    threads=4,
                    logger=None,  # Suppress MoviePy progress bar
                    ffmpeg_params=ffmpeg_params if ffmpeg_params else None,
                )
            finally:
                # Stop progress monitor
                progress_monitor_active.clear()
                monitor_thread.join(timeout=1.0)

            # Clean up
            final_clip.close()
            base_clip.close()

            # Insert subtitles with FFmpeg if requested
            if use_ffmpeg_subtitles:
                self._report_progress(
                    progress_callback, 0.9, "Insertando subtítulos con FFmpeg..."
                )
                # Insert subtitles: temp file -> final output
                self.insert_subtitles_with_ffmpeg(
                    video_path=temp_output_path,
                    ass_file_path=ass_file_path,
                    output_path=str(output_file),
                    progress_callback=progress_callback,
                )
                # Remove temporary file
                try:
                    temp_output.unlink()
                    logger.debug(f"Removed temporary file: {temp_output_path}")
                except Exception as e:
                    logger.warning(f"Could not remove temporary file: {e}")

            self._report_progress(
                progress_callback, 1.0, "Video generado exitosamente!"
            )

        except VideoGenerationError:
            raise
        except Exception as e:
            logger.exception("Error generating video")
            raise VideoGenerationError(f"Failed to generate video: {e}") from e

    def _find_ffmpeg_executable(self) -> Optional[str]:
        """Find FFmpeg executable path.

        Checks in order:
        1. Bundled FFmpeg in project directory (ffmpeg/ffmpeg.exe or ffmpeg/ffmpeg)
        2. System PATH

        Returns:
            Path to FFmpeg executable, or None if not found
        """
        # Check for bundled FFmpeg first
        project_root = Path(__file__).parent.parent.parent
        ffmpeg_dir = project_root / "ffmpeg"

        if sys.platform == "win32":
            bundled_ffmpeg = ffmpeg_dir / "ffmpeg.exe"
        else:
            bundled_ffmpeg = ffmpeg_dir / "ffmpeg"

        if bundled_ffmpeg.exists():
            logger.debug(f"Found bundled FFmpeg: {bundled_ffmpeg}")
            return str(bundled_ffmpeg)

        # Check system PATH
        try:
            result = subprocess.run(
                ["ffmpeg", "-version"],
                capture_output=True,
                timeout=5,
                check=False,
            )
            if result.returncode == 0:
                logger.debug("Found FFmpeg in system PATH")
                return "ffmpeg"
        except (subprocess.TimeoutExpired, FileNotFoundError):
            pass

        return None

    def _check_ffmpeg_available(self) -> bool:
        """Check if FFmpeg is available on the system.

        Returns:
            True if FFmpeg is available, False otherwise
        """
        ffmpeg_path = self._find_ffmpeg_executable()
        if ffmpeg_path:
            try:
                result = subprocess.run(
                    [ffmpeg_path, "-version"],
                    capture_output=True,
                    timeout=5,
                    check=False,
                )
                return result.returncode == 0
            except (subprocess.TimeoutExpired, FileNotFoundError, OSError):
                return False
        return False

    def insert_subtitles_with_ffmpeg(
        self,
        video_path: str,
        ass_file_path: str,
        output_path: str,
        progress_callback: Optional[Callable[[float, str], None]] = None,
    ) -> None:
        """Insert ASS subtitles into video using FFmpeg.

        Args:
            video_path: Path to input video file
            ass_file_path: Path to ASS subtitle file
            output_path: Path for output video with subtitles
            progress_callback: Optional callback function(progress: float, status: str)

        Raises:
            VideoGenerationError: If FFmpeg is not available or insertion fails
        """
        # Check FFmpeg availability
        if not self._check_ffmpeg_available():
            raise VideoGenerationError(
                "FFmpeg is not available. Please install FFmpeg to insert subtitles.\n"
                "Download from: https://ffmpeg.org/download.html"
            )

        # Validate input files
        video_file = Path(video_path)
        ass_file = Path(ass_file_path)

        if not video_file.exists():
            raise VideoGenerationError(f"Video file not found: {video_path}")

        if not ass_file.exists():
            raise VideoGenerationError(f"ASS subtitle file not found: {ass_file_path}")

        # Get FFmpeg executable path
        ffmpeg_path = self._find_ffmpeg_executable()
        if not ffmpeg_path:
            raise VideoGenerationError("Could not find FFmpeg executable")

        # Prepare output directory
        output_file = Path(output_path)
        output_file.parent.mkdir(parents=True, exist_ok=True)

        self._report_progress(
            progress_callback, 0.0, "Insertando subtítulos con FFmpeg..."
        )

        # Build FFmpeg command
        # Use absolute paths to avoid issues with spaces in paths
        video_abs = str(video_file.absolute())
        ass_abs = str(ass_file.absolute())
        output_abs = str(output_file.absolute())

        # Always use 1920x1080 as original_size for proportional subtitle positioning
        # The ASS file is generated with PlayResX: 1920, PlayResY: 1080, so we must
        # always tell FFmpeg that the original resolution is 1920x1080, regardless of
        # the actual video resolution. This ensures subtitles maintain their relative
        # position when the video is resized (e.g., preview at 720p vs final at 1080p).
        original_size_str = "1920x1080"
        logger.debug(
            f"Using fixed original_size={original_size_str} for proportional subtitle positioning"
        )

        # FFmpeg command: ffmpeg -i input.mp4 -vf "ass=subtitles.ass" output.mp4
        # Escape the ASS file path properly for Windows (handle spaces and special chars)
        # On Windows, FFmpeg's ass filter requires special escaping for paths with spaces
        # Each backslash and colon needs to be escaped, and then those escapes re-escaped
        # The safest approach: use forward slashes (which FFmpeg accepts on Windows)
        # and escape colons and spaces properly

        # Convert to forward slashes (FFmpeg accepts these on Windows)
        ass_path_escaped = ass_abs.replace("\\", "/")

        # Escape colons in the path (e.g., C:/ becomes C\:/)
        # This is critical because colons are used as parameter separators in FFmpeg filters
        ass_path_escaped = ass_path_escaped.replace(":", "\\:")

        # Escape spaces by using single quotes around the entire path
        # FFmpeg filter syntax: ass='path with spaces.ass' or ass=path:original_size=WxH
        # When we have both a path with spaces AND parameters, we need to quote the path

        # Build filter string with original_size if available
        # Note: original_size is important when video was resized, as it tells ASS filter
        # the original video dimensions for proper subtitle positioning
        if original_size_str:
            # FFmpeg filter syntax: ass='path':original_size=WxH
            # The path must be quoted if it has spaces, and colons must be escaped
            # We've already escaped colons, so now we quote the path
            filter_str = f"ass='{ass_path_escaped}':original_size={original_size_str}"
        else:
            # If path has spaces, quote it
            if " " in ass_path_escaped:
                filter_str = f"ass='{ass_path_escaped}'"
            else:
                filter_str = f"ass={ass_path_escaped}"

        cmd = [
            ffmpeg_path,
            "-loglevel",
            "error",  # Only show errors (not warnings), suppress info and debug
            "-hide_banner",  # Hide FFmpeg banner
            "-err_detect",
            "ignore_err",  # Ignore minor errors when reading input (tolerates minor encoding issues)
            "-fflags",
            "+genpts+igndts",  # Generate PTS and ignore DTS to handle problematic streams
            "-i",
            video_abs,
            "-vf",
            filter_str,
            "-c:v",
            "libx264",
            "-c:a",
            "aac",  # Re-encode audio to avoid AAC compatibility issues
            "-b:a",
            "192k",  # Audio bitrate
            "-strict",
            "-2",  # Allow experimental codecs for better AAC compatibility
            "-aac_coder",
            "twoloop",  # Use two-loop AAC encoder for better compatibility
            "-flags",
            "+global_header",  # Better compatibility for some players
            "-y",  # Overwrite output file if exists
            "-nostats",  # Disable printing encoding progress/statistics
            output_abs,
        ]

        logger.debug(f"Running FFmpeg command: {' '.join(cmd)}")

        try:
            # Run FFmpeg with improved error handling
            # Use threading to read stderr to avoid blocking
            process = subprocess.Popen(
                cmd,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                universal_newlines=True,
                bufsize=1,
            )

            # Use a queue to read stderr in a separate thread to avoid blocking
            stderr_queue = queue.Queue()
            stderr_lines = []

            def read_stderr():
                """Read stderr in a separate thread and filter non-critical warnings."""
                try:
                    for line in process.stderr:
                        # Filter out non-critical warnings to reduce noise
                        line_lower = line.lower()
                        line_stripped = line.strip()

                        # Skip empty lines
                        if not line_stripped:
                            continue

                        # Suppress ALL AAC and H264 decoder messages (they're non-critical)
                        # These are just warnings about input stream quality, not actual errors
                        if line_lower.startswith("[aac @") or line_lower.startswith(
                            "[h264 @"
                        ):
                            # Skip all decoder messages - they're just warnings about input stream
                            continue

                        # Filter FFmpeg info messages that are not errors
                        is_info_message = any(
                            info in line_lower
                            for info in [
                                "frame=",
                                "fps=",
                                "q=",
                                "size=",
                                "time=",
                                "bitrate=",
                                "speed=",
                                "input #",
                                "stream #",
                                "metadata:",
                                "duration:",
                                "start:",
                            ]
                        )

                        # Skip info messages (they're not errors)
                        if is_info_message:
                            continue

                        # Only queue real errors (not decoder warnings or info messages)
                        # Check for actual error keywords, but exclude decoder warnings
                        if any(
                            error_keyword in line_lower
                            for error_keyword in [
                                "error",
                                "failed",
                                "cannot",
                                "unable",
                                "not found",
                                "no such",
                                "permission denied",
                                "access denied",
                            ]
                        ):
                            # Double-check it's not a decoder warning masquerading as an error
                            if not ("[aac @" in line_lower or "[h264 @" in line_lower):
                                stderr_queue.put(line)
                except Exception as e:
                    logger.warning(f"Error reading stderr: {e}")
                finally:
                    stderr_queue.put(None)  # Signal end

            # Start reading stderr in background thread
            stderr_thread = threading.Thread(target=read_stderr, daemon=True)
            stderr_thread.start()

            # Monitor progress (FFmpeg outputs progress to stderr)
            # Read from queue with timeout to avoid infinite blocking
            last_progress_time = 0
            last_progress_value = 0.5  # Start at 50% (beginning of FFmpeg step)
            video_duration = None

            # Try to get video duration for better progress estimation
            try:
                from moviepy.editor import VideoFileClip

                clip = VideoFileClip(video_path)
                video_duration = clip.duration
                clip.close()
            except Exception:
                pass

            while True:
                try:
                    output = stderr_queue.get(timeout=0.5)
                    if output is None:  # End signal
                        break
                    if output:
                        line = output.strip()
                        # Only add to stderr_lines if it's a real error (already filtered)
                        stderr_lines.append(line)

                        # Try to parse FFmpeg progress from stderr
                        # FFmpeg outputs: time=00:00:12.34 or frame=1234
                        progress_updated = False
                        if video_duration:
                            # Try to extract time from line
                            import re

                            time_match = re.search(r"time=(\d+):(\d+):(\d+\.\d+)", line)
                            if time_match:
                                hours = int(time_match.group(1))
                                minutes = int(time_match.group(2))
                                seconds = float(time_match.group(3))
                                elapsed_time = hours * 3600 + minutes * 60 + seconds
                                if video_duration > 0:
                                    progress_ratio = min(
                                        0.95, elapsed_time / video_duration
                                    )
                                    # Map to progress range 0.5-0.95 (for FFmpeg subtitle insertion)
                                    estimated_progress = 0.5 + (progress_ratio * 0.45)
                                    last_progress_value = estimated_progress
                                    progress_updated = True

                        # Log only real errors at debug level (these are already filtered)
                        # The messages that reach here are actual errors, not decoder warnings
                        logger.debug(f"FFmpeg error message: {line}")

                        # Report progress
                        current_time = time.time()
                        if progress_updated or (
                            current_time - last_progress_time > 1.0
                        ):
                            if not progress_updated:
                                # Increment progress slowly if no time info available
                                last_progress_value = min(
                                    0.95, last_progress_value + 0.01
                                )
                            self._report_progress(
                                progress_callback,
                                last_progress_value,
                                "Procesando subtítulos...",
                            )
                            last_progress_time = current_time
                except queue.Empty:
                    # Check if process is still running
                    if process.poll() is not None:
                        # Process finished, read remaining stderr
                        break
                    # Report progress even if no output (FFmpeg is working)
                    current_time = time.time()
                    if current_time - last_progress_time > 1.0:
                        # Slowly increment progress to show activity
                        last_progress_value = min(0.95, last_progress_value + 0.005)
                        self._report_progress(
                            progress_callback,
                            last_progress_value,
                            "Procesando subtítulos...",
                        )
                        last_progress_time = current_time

            # Wait for stderr thread to finish
            stderr_thread.join(timeout=1.0)

            # Read any remaining stderr
            while True:
                try:
                    output = stderr_queue.get_nowait()
                    if output is None:
                        break
                    if output:
                        stderr_lines.append(output.strip())
                except queue.Empty:
                    break

            # Wait for process to complete
            return_code = process.wait()

            # Verify output file was created and has content
            output_file = Path(output_abs)
            if not output_file.exists():
                raise VideoGenerationError(
                    f"FFmpeg completed but output file was not created: {output_path}\n"
                    f"Return code: {return_code}"
                )

            if output_file.stat().st_size == 0:
                raise VideoGenerationError(
                    f"FFmpeg completed but output file is empty: {output_path}\n"
                    f"Return code: {return_code}"
                )

            if return_code != 0:
                # Filter out non-critical warnings from error output
                # But keep real errors like "Error", "failed", "cannot", etc.
                critical_errors = []
                for line in stderr_lines:
                    line_lower = line.lower()

                    # Skip non-critical AAC warnings
                    is_aac_warning = "[aac @" in line_lower and any(
                        warning in line_lower
                        for warning in [
                            "channel element",
                            "is not allocated",
                            "sample rate index",
                            "number of bands",
                            "exceeds limit",
                            "reserved bit set",
                            "prediction is not allowed",
                            "invalid band type",
                            "sbr was found",
                            "input buffer exhausted",
                            "ms_present",
                            "pulse tool not allowed",
                            "clipped noise gain",
                            "audible artifact",
                            "bug in the decoder",
                            "not implemented",
                            "update your ffmpeg",
                            "upload a sample",
                            "number of scalefactor bands",
                        ]
                    )

                    # Skip non-critical h264 warnings
                    is_h264_warning = "[h264 @" in line_lower and any(
                        warning in line_lower
                        for warning in [
                            "invalid nal unit size",
                            "missing picture in access unit",
                            "packet corrupt",
                            "partial file",
                        ]
                    )

                    # Skip info messages
                    is_info_message = any(
                        info in line_lower
                        for info in [
                            "frame=",
                            "fps=",
                            "q=",
                            "size=",
                            "time=",
                            "bitrate=",
                            "speed=",
                        ]
                    )

                    # Suppress ALL AAC and H264 decoder messages (they're non-critical)
                    # These are just warnings about input stream quality, not actual errors
                    is_decoder_message = (
                        line_lower.startswith("[aac @")
                        or line_lower.startswith("[h264 @")
                        or is_aac_warning
                        or is_h264_warning
                    )

                    # Keep only real errors (contain error keywords and not filtered)
                    is_real_error = any(
                        keyword in line_lower
                        for keyword in [
                            "error",
                            "failed",
                            "cannot",
                            "unable",
                            "invalid",
                            "not found",
                            "no such",
                            "permission denied",
                            "access denied",
                        ]
                    ) and not (
                        is_aac_warning
                        or is_h264_warning
                        or is_info_message
                        or is_decoder_message
                    )

                    if is_real_error:
                        critical_errors.append(line)

                # If we filtered everything but process failed, show generic error
                if not critical_errors:
                    error_output = (
                        "FFmpeg process failed. The video file may be corrupted or "
                        "in an unsupported format. Please check the input video file."
                    )
                else:
                    error_output = "\n".join(critical_errors[-10:])  # Last 10 lines

                raise VideoGenerationError(
                    f"FFmpeg failed with return code {return_code}.\n{error_output}"
                )

            self._report_progress(
                progress_callback, 1.0, "Subtítulos insertados exitosamente!"
            )
            logger.info(f"✓ Subtitles inserted successfully: {output_path}")
            logger.debug(f"Output file size: {output_file.stat().st_size} bytes")

        except subprocess.TimeoutExpired:
            raise VideoGenerationError("FFmpeg process timed out")
        except FileNotFoundError:
            raise VideoGenerationError(f"FFmpeg executable not found at: {ffmpeg_path}")
        except Exception as e:
            logger.exception("Error running FFmpeg")
            raise VideoGenerationError(f"Failed to insert subtitles: {e}") from e

    def _detect_overlapping_blocks(self, blocks: list) -> list[tuple[int, int, float]]:
        """Detect blocks that overlap in time.

        Args:
            blocks: List of LyricBlock instances

        Returns:
            List of tuples (block1_id, block2_id, overlap_duration) for overlapping blocks
        """
        overlaps = []
        for i, block1 in enumerate(blocks):
            for block2 in blocks[i + 1 :]:
                # Check if blocks overlap
                overlap_start = max(block1.start_time, block2.start_time)
                overlap_end = min(block1.end_time, block2.end_time)
                overlap_duration = overlap_end - overlap_start

                if overlap_duration > 0:
                    overlaps.append((block1.id, block2.id, overlap_duration))

        return overlaps

    def _create_text_clip_for_block(
        self, block, video_size: tuple[int, int]
    ) -> Optional[TextClip]:
        """Create a MoviePy TextClip for a lyric block with styles applied.

        This method applies the style hierarchy: global -> group -> individual
        - Global styles are applied to all blocks
        - If block belongs to a group, group styles override global styles
        - Individual block styles override both global and group styles

        Args:
            block: LyricBlock instance with timing and style information
            video_size: Tuple of (width, height) for the video

        Returns:
            TextClip with styles applied, or None if block is invalid
        """
        # Skip blocks with no duration
        if block.duration() <= 0:
            logger.warning(f"Block {block.id} has no duration, skipping")
            return None

        # Resolve block styles using the model's hierarchy (global -> group -> individual)
        styles = self.lyrics_model.resolve_block_styles(block)

        # Log style application for debugging
        logger.info(
            f"Creating text clip for block {block.id}: '{block.text[:30]}...' "
            f"[{block.start_time:.2f}s - {block.end_time:.2f}s]"
        )
        logger.debug(
            f"  mode={block.style_mode}, group={block.group}, "
            f"resolved styles: {list(styles.keys())}"
        )

        # Extract and validate style properties
        text = block.text
        text_color = self._validate_color(styles.get("text_color", "#FFFFFF"))
        stroke_color = self._validate_color(styles.get("stroke_color", "#000000"))
        font_family = styles.get("font_family", "Arial")
        font_size = self._validate_font_size(styles.get("font_size", 48))
        position_name = styles.get("position", "Abajo")
        effects = styles.get("effects", {})
        try:
            stroke_width = max(0, int(styles.get("stroke_width", 2)))
        except (ValueError, TypeError):
            stroke_width = 2

        # Validate effects configuration
        effects = self._validate_effects(effects)

        # Convert hex color to RGB tuple if needed
        if isinstance(text_color, str) and text_color.startswith("#"):
            text_color = self._hex_to_rgb(text_color)
        if isinstance(stroke_color, str) and stroke_color.startswith("#"):
            stroke_color = self._hex_to_rgb(stroke_color)

        # Resolve font name to font file path
        font_path = self._resolve_font_path(font_family)

        # Create base text clip
        try:
            # MoviePy 2.x has a different API for TextClip
            # We need to be compatible with both versions
            logger.debug(
                f"  Creating TextClip with: font={font_path}, size={font_size}, color={text_color}"
            )

            # Try to create text clip with available parameters
            try:
                # MoviePy 2.x simplified API
                kwargs = {
                    "text": text,
                    "font": font_path,
                    "font_size": font_size,
                    "color": text_color,
                }
                if stroke_width > 0:
                    kwargs["stroke_color"] = stroke_color
                    kwargs["stroke_width"] = stroke_width
                text_clip = TextClip(**kwargs)
                logger.debug("  TextClip created with basic parameters")
            except TypeError as e:
                # If that fails, try with even more basic parameters
                logger.warning(f"  Stroke parameters not supported: {e}")
                text_clip = TextClip(
                    text=text,
                    font=font_path,
                    font_size=font_size,
                    color=text_color,
                )

            logger.debug(f"  TextClip created successfully, size={text_clip.size}")

            # Set timing
            text_clip = text_clip.with_start(block.start_time)
            text_clip = text_clip.with_duration(block.duration())
            logger.debug(
                f"  Timing set: start={block.start_time}s, duration={block.duration()}s"
            )

            # Map position to MoviePy position format (needs text size for accurate centering)
            position = self._get_moviepy_position(
                position_name, video_size, text_clip.size
            )

            # Set position
            text_clip = text_clip.with_position(position)
            logger.debug(f"  Position set: {position}")

            # Apply effects
            if effects:
                logger.debug(f"  Applying effects: {list(effects.keys())}")
                text_clip = self._apply_effects(text_clip, effects, block.duration())

            logger.info(f"✓ Successfully created text clip for block {block.id}")
            return text_clip

        except Exception as e:
            logger.error(
                f"✗ Error creating TextClip for block {block.id}: {e}", exc_info=True
            )
            return None

    def _apply_effects(
        self, text_clip: TextClip, effects: dict, duration: float
    ) -> TextClip:
        """Apply visual effects to a text clip.

        Args:
            text_clip: The TextClip to apply effects to
            effects: Dictionary of effect parameters
            duration: Duration of the clip in seconds

        Returns:
            TextClip with effects applied
        """
        # Apply fade in effect
        fade_in_duration = effects.get("fade_in", 0.0)
        if fade_in_duration > 0:
            fade_in_duration = min(fade_in_duration, duration / 2)
            text_clip = text_clip.fadein(fade_in_duration)

        # Apply fade out effect
        fade_out_duration = effects.get("fade_out", 0.0)
        if fade_out_duration > 0:
            fade_out_duration = min(fade_out_duration, duration / 2)
            text_clip = text_clip.fadeout(fade_out_duration)

        # Apply slide effect
        slide_type = effects.get("slide")
        if slide_type:
            text_clip = self._apply_slide_effect(text_clip, slide_type, duration)

        # Apply highlight effect (color change over time)
        highlight_config = effects.get("highlight")
        if highlight_config:
            text_clip = self._apply_highlight_effect(
                text_clip, highlight_config, duration
            )

        # Additional effects can be added here (zoom, rotate, etc.)

        return text_clip

    def _apply_slide_effect(
        self, text_clip: TextClip, slide_type: str, duration: float
    ) -> TextClip:
        """Apply slide animation to text clip.

        Args:
            text_clip: The TextClip to animate
            slide_type: Type of slide animation ("left", "right", "up", "down")
            duration: Duration of the animation

        Returns:
            TextClip with slide animation applied
        """
        # Get clip size
        w, h = text_clip.size

        # Define position functions for different slide types
        if slide_type == "left":
            # Slide from right to center
            def position(t):
                progress = min(t / duration, 1.0)
                x = w * (1 - progress)
                return (x, "center")

            return text_clip.with_position(position)

        elif slide_type == "right":
            # Slide from left to center
            def position(t):
                progress = min(t / duration, 1.0)
                x = -w * (1 - progress)
                return (x, "center")

            return text_clip.with_position(position)

        elif slide_type == "up":
            # Slide from bottom to position
            def position(t):
                progress = min(t / duration, 1.0)
                y = h * (1 - progress)
                return ("center", y)

            return text_clip.with_position(position)

        elif slide_type == "down":
            # Slide from top to position
            def position(t):
                progress = min(t / duration, 1.0)
                y = -h * (1 - progress)
                return ("center", y)

            return text_clip.with_position(position)

        return text_clip

    def _apply_highlight_effect(
        self, text_clip: TextClip, highlight_config: dict, duration: float
    ) -> TextClip:
        """Apply color highlight effect to text clip.

        The highlight effect changes the text color dynamically over time.
        This is implemented by creating clips with different colors and using
        opacity transitions to smoothly blend between them.

        Args:
            text_clip: The TextClip to apply highlight to
            highlight_config: Dictionary with highlight parameters:
                - "start_color": Initial color (hex string or RGB tuple)
                - "end_color": Final color (hex string or RGB tuple)
                - "start_time": When to start color transition (0.0 to 1.0, default 0.0)
                - "end_time": When to end color transition (0.0 to 1.0, default 1.0)
            duration: Duration of the clip in seconds

        Returns:
            TextClip with highlight effect applied (or original if effect fails)
        """
        try:
            # Extract configuration
            start_color = highlight_config.get("start_color", "#FFFFFF")
            end_color = highlight_config.get("end_color", "#FFFF00")  # Yellow
            start_time_ratio = highlight_config.get("start_time", 0.0)
            end_time_ratio = highlight_config.get("end_time", 1.0)

            # Convert colors to RGB if they're hex strings
            if isinstance(start_color, str) and start_color.startswith("#"):
                start_color = self._hex_to_rgb(start_color)
            if isinstance(end_color, str) and end_color.startswith("#"):
                end_color = self._hex_to_rgb(end_color)

            # Calculate actual times
            start_time = duration * max(0.0, min(1.0, start_time_ratio))
            end_time = duration * max(0.0, min(1.0, end_time_ratio))
            transition_duration = max(0.1, end_time - start_time)

            # Create a second text clip with the highlight color
            # We'll use the original clip's properties
            highlight_clip = text_clip.copy()

            # Apply dynamic opacity to create color transition effect
            # This simulates color change by fading between two colored clips
            def opacity_function(t):
                """Calculate opacity based on time for smooth transition."""
                if t < start_time:
                    return 0.0  # Fully transparent (show original color)
                elif t > end_time:
                    return 1.0  # Fully opaque (show highlight color)
                else:
                    # Linear fade in during transition
                    progress = (t - start_time) / transition_duration
                    return progress

            # Apply the opacity function using fl_time
            # Note: This creates a smooth blend effect between original and highlight colors
            highlight_clip = highlight_clip.fl_time(
                lambda t: t, apply_to=[], keep_duration=True
            )

            # Apply time-based opacity transformation
            def make_frame_with_opacity(get_frame, t):
                """Apply dynamic opacity to simulate color change."""
                frame = get_frame(t)
                alpha = opacity_function(t)

                # Blend between start and end colors
                if alpha < 1.0:
                    # Interpolate colors
                    r = int(start_color[0] + (end_color[0] - start_color[0]) * alpha)
                    g = int(start_color[1] + (end_color[1] - start_color[1]) * alpha)
                    b = int(start_color[2] + (end_color[2] - start_color[2]) * alpha)

                    # Apply color tint to frame
                    # This is a simplified color adjustment
                    frame_array = np.array(frame, dtype=float)
                    if len(frame_array.shape) == 3 and frame_array.shape[2] >= 3:
                        # Normalize and apply color tint
                        target_color = np.array([r, g, b], dtype=float)

                        # Blend towards target color
                        for i in range(3):
                            channel = frame_array[:, :, i]
                            # Only adjust non-black pixels (text)
                            mask = channel > 10
                            if mask.any():
                                blend_factor = alpha
                                channel[mask] = (
                                    channel[mask] * (1 - blend_factor)
                                    + target_color[i] * blend_factor
                                )

                        frame = np.clip(frame_array, 0, 255).astype("uint8")

                return frame

            # Apply the transformation
            text_clip = text_clip.fl(
                lambda get_frame, t: make_frame_with_opacity(get_frame, t)
            )

            return text_clip

        except Exception as e:
            logger.warning(f"Could not apply highlight effect: {e}")
            # Return original clip if effect fails
            return text_clip

    def _get_moviepy_position(
        self,
        position_value,
        video_size: tuple[int, int],
        text_size: tuple[int, int] = None,
    ) -> tuple | str:
        """Convert position value to MoviePy position format.

        Positions can be dict with x/y, percentages (int/float), or preset names (str).
        Percentages represent where the CENTER of the text should be positioned.

        Args:
            position_value: Position as dict {'x': 0-100, 'y': 0-100}, single percentage (0-100), or preset name
            video_size: Tuple of (width, height) for the video
            text_size: Tuple of (width, height) for the text clip (needed for centering calculations)

        Returns:
            MoviePy position (tuple of (x, y) in pixels for top-left corner, or special strings)
        """
        if isinstance(position_value, dict):
            # New format: dict with 'x' and 'y' percentage keys
            # Percentages indicate where the CENTER of the text should be
            x_percent = max(0, min(100, position_value.get("x", 50)))
            y_percent = max(0, min(100, position_value.get("y", 50)))

            # Calculate center position in pixels
            center_x = video_size[0] * x_percent / 100
            center_y = video_size[1] * y_percent / 100

            # Convert to top-left corner position (MoviePy uses top-left)
            if text_size:
                x = int(center_x - text_size[0] / 2)
                y = int(center_y - text_size[1] / 2)
                # Ensure text fits in frame
                x = max(0, min(x, video_size[0] - text_size[0]))
                y = max(0, min(y, video_size[1] - text_size[1]))
                return (x, y)
            else:
                # Fallback if text size not available (shouldn't happen normally)
                return (int(center_x), int(center_y))

        elif isinstance(position_value, (int, float)):
            # Legacy format: single percentage (vertical only, horizontal centered)
            y_percent = max(0, min(100, position_value))
            y = int(video_size[1] * y_percent / 100)
            return ("center", y)
        else:
            # Legacy preset-based positioning (for backward compatibility)
            # Calculate margin as 5% of video height
            margin = max(20, int(video_size[1] * 0.05))

            # Normalize to handle both Spanish and English
            position_normalized = str(position_value).lower()

            if position_normalized in ("arriba", "top"):
                # Position at top with margin
                return ("center", margin)
            elif position_normalized in ("abajo", "bottom"):
                # Position at bottom with margin
                return ("center", video_size[1] - margin)
            else:  # Centro/Center (default)
                return "center"

    def _is_video_file(self, file_path: str) -> bool:
        """Check if file is a video file based on extension.

        Args:
            file_path: Path to the media file

        Returns:
            True if file is a video, False if audio
        """
        video_extensions = {".mp4", ".avi", ".mkv", ".mov", ".flv", ".wmv", ".webm"}
        file_ext = Path(file_path).suffix.lower()
        return file_ext in video_extensions

    def _validate_color(self, color) -> str | tuple[int, int, int]:
        """Validate and normalize color value.

        Args:
            color: Color value (hex string or RGB tuple)

        Returns:
            Valid color value (hex string or RGB tuple)
        """
        if isinstance(color, str):
            # Validate hex color
            if not color.startswith("#"):
                logger.warning(f"Invalid color format: {color}, using default #FFFFFF")
                return "#FFFFFF"
            # Remove # and check length
            hex_part = color.lstrip("#")
            if len(hex_part) not in [3, 6]:
                logger.warning(f"Invalid hex color length: {color}, using default")
                return "#FFFFFF"
            return color
        elif isinstance(color, (tuple, list)) and len(color) == 3:
            # Validate RGB tuple
            try:
                r, g, b = color
                if all(0 <= c <= 255 for c in [r, g, b]):
                    return tuple(color)
            except (ValueError, TypeError):
                pass
            logger.warning(f"Invalid RGB color: {color}, using default")
            return "#FFFFFF"
        else:
            logger.warning(f"Invalid color type: {type(color)}, using default")
            return "#FFFFFF"

    def _validate_font_size(self, size) -> int:
        """Validate font size value.

        Args:
            size: Font size value

        Returns:
            Valid font size (integer between 8 and 200)
        """
        try:
            size = int(size)
            if size < 8:
                logger.warning(f"Font size {size} too small, using minimum 8")
                return 8
            elif size > 200:
                logger.warning(f"Font size {size} too large, using maximum 200")
                return 200
            return size
        except (ValueError, TypeError):
            logger.warning(f"Invalid font size: {size}, using default 48")
            return 48

    def _validate_effects(self, effects: dict) -> dict:
        """Validate effects configuration.

        Args:
            effects: Dictionary of effect parameters

        Returns:
            Validated effects dictionary
        """
        if not isinstance(effects, dict):
            logger.warning(f"Invalid effects type: {type(effects)}, using empty dict")
            return {}

        validated = {}

        # Validate fade_in
        if "fade_in" in effects:
            try:
                fade_in = float(effects["fade_in"])
                if fade_in < 0:
                    logger.warning("fade_in must be positive, ignoring")
                else:
                    validated["fade_in"] = fade_in
            except (ValueError, TypeError):
                logger.warning(f"Invalid fade_in value: {effects['fade_in']}")

        # Validate fade_out
        if "fade_out" in effects:
            try:
                fade_out = float(effects["fade_out"])
                if fade_out < 0:
                    logger.warning("fade_out must be positive, ignoring")
                else:
                    validated["fade_out"] = fade_out
            except (ValueError, TypeError):
                logger.warning(f"Invalid fade_out value: {effects['fade_out']}")

        # Validate slide
        if "slide" in effects:
            slide = effects["slide"]
            if slide in ["left", "right", "up", "down"]:
                validated["slide"] = slide
            else:
                logger.warning(
                    f"Invalid slide direction: {slide}, "
                    "must be one of: left, right, up, down"
                )

        # Validate highlight
        if "highlight" in effects:
            highlight = effects["highlight"]
            if isinstance(highlight, dict):
                validated["highlight"] = highlight
                # Could add more detailed validation of highlight parameters here
            else:
                logger.warning(f"Invalid highlight config type: {type(highlight)}")

        return validated

    def _hex_to_rgb(self, hex_color: str) -> tuple[int, int, int]:
        """Convert hex color string to RGB tuple.

        Args:
            hex_color: Hex color string (e.g., "#FFFFFF")

        Returns:
            RGB tuple (r, g, b)
        """
        hex_color = hex_color.lstrip("#")
        return tuple(int(hex_color[i : i + 2], 16) for i in (0, 2, 4))

    def _report_progress(
        self,
        callback: Optional[Callable[[float, str], None]],
        progress: float,
        status: str,
    ) -> None:
        """Report progress to callback if available.

        Args:
            callback: Progress callback function
            progress: Progress value from 0.0 to 1.0
            status: Status message string
        """
        if callback:
            try:
                callback(progress, status)
            except Exception as e:
                logger.warning(f"Error in progress callback: {e}")
