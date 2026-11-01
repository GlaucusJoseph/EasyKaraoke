"""Video generation module for EasyKaraoke application.

Preview and export: one-pass FFmpeg (scale/color + optional ASS burn-in).
No MoviePy encode path. Subtitles are never rendered via TextClip.
"""

from __future__ import annotations

import logging
import math
import queue
import subprocess
import sys
import threading
import time
from copy import deepcopy
from pathlib import Path
from typing import TYPE_CHECKING, Callable, Optional

from src.core.encode_status import EncodeStatus
from src.core.user_errors import QT_TRANSLATE_NOOP, UserFacingError
from src.utils.fonts import fonts_dir
from src.utils.style_utils import DEFAULT_GLOBAL_STYLES

if TYPE_CHECKING:
    from src.models import LyricsModel

# Configure logging
logger = logging.getLogger(__name__)


def hidden_subprocess_kwargs() -> dict:
    """Kwargs so FFmpeg/ffprobe do not flash a console window on Windows.

    No-op on non-Windows. Safe to merge into ``subprocess.run`` / ``Popen``.
    """
    if sys.platform != "win32":
        return {}
    # Available on Windows since Python 3.7; hardcode fallback if missing.
    flags = getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000)
    return {"creationflags": flags}


class VideoGenerationError(UserFacingError):
    """Exception raised when video generation fails."""

    pass


class VideoGenerationCancelled(VideoGenerationError):
    """Raised when encode/export was aborted by user cancel."""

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
    # ASS files are authored against this PlayRes; FFmpeg ass filter must know it
    # so karaoke positions stay proportional after preview scale-down.
    ASS_PLAYRES = "1920x1080"

    # Monotonic progress phases (0–1). Avoids the old 85–95% encode trap and
    # the ASS burn reset to 0 that made the bar jump backwards.
    PROGRESS_LOAD = 0.02
    PROGRESS_ENCODE_START = 0.05
    PROGRESS_ENCODE_END_WITH_ASS = 0.70
    PROGRESS_ENCODE_END_NO_ASS = 0.98
    PROGRESS_ASS_END = 0.99

    def __init__(self, lyrics_model: LyricsModel):
        """Initialize video generator.

        Args:
            lyrics_model: LyricsModel containing blocks with timings and styles
        """
        self.lyrics_model = lyrics_model
        self._cancel_event = threading.Event()
        self._ffmpeg_process: Optional[subprocess.Popen] = None
        self._ffmpeg_lock = threading.Lock()

        # Ensure model has default global styles if none are set
        if not self.lyrics_model.global_styles:
            logger.warning("No global styles found, using defaults")
            self.lyrics_model.global_styles = deepcopy(DEFAULT_GLOBAL_STYLES)

        logger.info(
            f"VideoGenerator initialized with {self.lyrics_model.count()} blocks"
        )
        logger.debug(f"Global styles: {self.lyrics_model.global_styles}")

    def request_cancel(self) -> None:
        """Signal cancel and terminate any active FFmpeg process (best-effort)."""
        self._cancel_event.set()
        self._terminate_ffmpeg_process()
        logger.info("Video generation cancel requested")

    def is_cancel_requested(self) -> bool:
        """Return True if cancel was requested."""
        return self._cancel_event.is_set()

    def _raise_if_cancelled(self) -> None:
        """Raise VideoGenerationCancelled when cancel was requested."""
        if self._cancel_event.is_set():
            raise VideoGenerationCancelled(
                QT_TRANSLATE_NOOP("CoreErrors", "Video generation cancelled"),
            )

    def _terminate_ffmpeg_process(self) -> None:
        """Terminate/kill the active FFmpeg Popen if still running."""
        with self._ffmpeg_lock:
            process = self._ffmpeg_process
        if process is None or process.poll() is not None:
            return
        try:
            logger.info(
                "Terminating FFmpeg process pid=%s", getattr(process, "pid", "?")
            )
            process.terminate()
            try:
                process.wait(timeout=2.0)
            except subprocess.TimeoutExpired:
                logger.warning("FFmpeg did not exit after terminate; killing")
                process.kill()
                try:
                    process.wait(timeout=2.0)
                except subprocess.TimeoutExpired:
                    logger.warning("FFmpeg still alive after kill")
        except Exception as e:
            logger.warning("Error terminating FFmpeg process: %s", e)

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
        audio_file_path: Optional[str] = None,
    ) -> None:
        """Generate karaoke video via one-pass FFmpeg (preview and export).

        Args:
            media_file_path: Path to the original audio/video file
            output_path: Path where the output video will be saved
            video_size: Optional video size (width, height). If None, keeps source
                       size for video or uses default size for audio files
            fps: Optional frames per second. If None, uses source FPS or default
            video_bitrate: Optional video bitrate (e.g., "5000k")
            encoding_preset: Optional encoding preset (e.g., "medium", "slow")
            progress_callback: Optional callback ``(progress 0..1, status)``
            is_preview: If True, use preview quality settings and ``preview.mp4``
            project_dir: Optional project directory (preview output location)
            ass_file_path: Optional ASS path burned in the same FFmpeg pass
            audio_file_path: Optional audio track replacing the media's audio
                (e.g. the music-only stem for an instrumental karaoke)

        Raises:
            VideoGenerationError: If video generation fails
        """
        try:
            if is_preview:
                if project_dir:
                    output_path = str(Path(project_dir) / "preview.mp4")
                else:
                    logger.warning(
                        "is_preview=True but project_dir not provided, "
                        "using provided output_path"
                    )
                logger.info(f"Generating preview video: {output_path}")
                if ass_file_path:
                    self._generate_fast_preview(
                        media_file_path=media_file_path,
                        output_path=output_path,
                        ass_file_path=ass_file_path,
                        progress_callback=progress_callback,
                    )
                    return

            self._generate_ffmpeg_video(
                media_file_path=media_file_path,
                output_path=output_path,
                video_size=video_size,
                fps=fps,
                video_bitrate=video_bitrate,
                encoding_preset=encoding_preset,
                ass_file_path=ass_file_path,
                is_preview=is_preview,
                progress_callback=progress_callback,
                audio_file_path=audio_file_path,
            )
        except VideoGenerationError:
            raise
        except Exception as e:
            logger.exception("Error generating video")
            raise VideoGenerationError(
                QT_TRANSLATE_NOOP("CoreErrors", "Failed to generate the video: {error}"),
                error=e,
            ) from e

    def _generate_ffmpeg_video(
        self,
        media_file_path: str,
        output_path: str,
        *,
        video_size: Optional[tuple[int, int]],
        fps: Optional[int],
        video_bitrate: Optional[str],
        encoding_preset: Optional[str],
        ass_file_path: Optional[str],
        is_preview: bool,
        progress_callback: Optional[Callable[[float, str], None]],
        audio_file_path: Optional[str] = None,
    ) -> None:
        """One-pass FFmpeg encode for export (and preview without ASS)."""
        media_file = Path(media_file_path)
        if not media_file.exists():
            raise VideoGenerationError(
                QT_TRANSLATE_NOOP("CoreErrors", "Media file not found: {path}"),
                path=media_file_path,
            )
        if audio_file_path and not Path(audio_file_path).exists():
            raise VideoGenerationError(
                QT_TRANSLATE_NOOP("CoreErrors", "Audio file not found: {path}"),
                path=audio_file_path,
            )

        burn_ass = False
        if ass_file_path:
            ass_file = Path(ass_file_path)
            if not ass_file.exists():
                raise VideoGenerationError(
                    QT_TRANSLATE_NOOP("CoreErrors", "ASS subtitle file not found: {path}"),
                    path=ass_file_path,
                )
            burn_ass = True
        else:
            logger.warning(
                "No ASS file provided — generating video without subtitles"
            )

        if not self._check_ffmpeg_available():
            raise VideoGenerationError(
                QT_TRANSLATE_NOOP(
                    "CoreErrors",
                    "FFmpeg is not available. Please install FFmpeg to generate videos.\n"
                    "Download from: https://ffmpeg.org/download.html",
                ),
            )
        ffmpeg_path = self._find_ffmpeg_executable()
        if not ffmpeg_path:
            raise VideoGenerationError(
                QT_TRANSLATE_NOOP("CoreErrors", "Could not find the FFmpeg executable"),
            )

        Path(output_path).parent.mkdir(parents=True, exist_ok=True)

        self._report_progress(
            progress_callback, self.PROGRESS_LOAD, EncodeStatus.LOADING_MEDIA
        )

        from src.core.media import get_media_duration

        duration = get_media_duration(media_file_path)
        is_video = self._is_video_file(media_file_path)
        if not is_video and (duration is None or duration <= 0):
            raise VideoGenerationError(
                QT_TRANSLATE_NOOP(
                    "CoreErrors",
                    "Could not determine the audio duration for the video export.",
                ),
            )

        if is_preview:
            size = self.PREVIEW_VIDEO_SIZE
            output_fps = self.PREVIEW_FPS
            bitrate = self.PREVIEW_VIDEO_BITRATE
            audio_bitrate = self.PREVIEW_AUDIO_BITRATE
            preset = self.PREVIEW_ENCODING_PRESET
            do_scale = True
        else:
            audio_bitrate = "192k"
            preset = encoding_preset if encoding_preset else "medium"
            if is_video:
                probed = self._probe_video_stream(ffmpeg_path, media_file_path)
                size = video_size or probed.get("size") or self.DEFAULT_VIDEO_SIZE
                output_fps = (
                    fps
                    if fps is not None
                    else (probed.get("fps") or self.DEFAULT_FPS)
                )
                do_scale = video_size is not None
                if video_bitrate:
                    bitrate = video_bitrate
                else:
                    bitrate = self._estimate_video_bitrate(size, output_fps)
            else:
                size = video_size or self.DEFAULT_VIDEO_SIZE
                output_fps = fps if fps is not None else self.DEFAULT_FPS
                do_scale = True
                bitrate = video_bitrate or self._estimate_video_bitrate(
                    size, output_fps
                )

        logger.info(
            "FFmpeg export settings: size=%s fps=%s bitrate=%s preset=%s "
            "scale=%s ass=%s",
            size,
            output_fps,
            bitrate,
            preset,
            do_scale,
            burn_ass,
        )

        encode_end = (
            self.PROGRESS_ASS_END if burn_ass else self.PROGRESS_ENCODE_END_NO_ASS
        )
        status = (
            EncodeStatus.GENERATING_PREVIEW
            if is_preview
            else EncodeStatus.ENCODING_BASE
        )
        self._report_progress(
            progress_callback, self.PROGRESS_ENCODE_START, status
        )

        cmd = self._build_ffmpeg_video_command(
            ffmpeg_path,
            media_file_path,
            output_path,
            is_video=is_video,
            duration=duration,
            size=size,
            fps=int(output_fps),
            video_bitrate=bitrate,
            audio_bitrate=audio_bitrate,
            encoding_preset=preset,
            ass_file_path=ass_file_path if burn_ass else None,
            scale=do_scale if is_video else True,
            audio_file_path=audio_file_path,
        )
        logger.info("One-pass FFmpeg video encode (no MoviePy)")
        logger.debug("Running FFmpeg command: %s", " ".join(cmd))

        self._run_ffmpeg_with_progress(
            cmd,
            duration=duration,
            progress_callback=progress_callback,
            progress_start=self.PROGRESS_ENCODE_START,
            progress_end=encode_end,
            status=status,
            output_path=output_path,
            ffmpeg_path=ffmpeg_path,
        )
        self._report_progress(progress_callback, 1.0, EncodeStatus.VIDEO_DONE)

    @staticmethod
    def _estimate_video_bitrate(size: tuple[int, int], fps: float) -> str:
        width, height = size
        pixels = width * height
        estimated = int((pixels * 0.1 * max(1.0, float(fps))) / 1000)
        return f"{max(2000, min(8000, estimated))}k"

    def _find_ffprobe_executable(self, ffmpeg_path: str) -> Optional[str]:
        """Resolve ffprobe next to ffmpeg, then PATH."""
        ffmpeg_file = Path(ffmpeg_path)
        if ffmpeg_file.is_file():
            sibling = ffmpeg_file.with_name(
                "ffprobe.exe" if sys.platform == "win32" else "ffprobe"
            )
            if sibling.exists():
                return str(sibling)

        project_root = Path(__file__).parent.parent.parent
        bundled = project_root / "ffmpeg" / (
            "ffprobe.exe" if sys.platform == "win32" else "ffprobe"
        )
        if bundled.exists():
            return str(bundled)

        try:
            result = subprocess.run(
                ["ffprobe", "-version"],
                capture_output=True,
                timeout=5,
                check=False,
                **hidden_subprocess_kwargs(),
            )
            if result.returncode == 0:
                return "ffprobe"
        except (subprocess.TimeoutExpired, FileNotFoundError, OSError):
            pass
        return None

    def _probe_video_stream(
        self, ffmpeg_path: str, media_file_path: str
    ) -> dict:
        """Best-effort ``{size: (w,h), fps: float}`` via ffprobe."""
        ffprobe = self._find_ffprobe_executable(ffmpeg_path)
        if not ffprobe:
            return {}
        try:
            result = subprocess.run(
                [
                    ffprobe,
                    "-v",
                    "error",
                    "-select_streams",
                    "v:0",
                    "-show_entries",
                    "stream=width,height,r_frame_rate",
                    "-of",
                    "csv=p=0",
                    str(Path(media_file_path).absolute()),
                ],
                capture_output=True,
                text=True,
                timeout=15,
                check=False,
                **hidden_subprocess_kwargs(),
            )
        except (subprocess.TimeoutExpired, FileNotFoundError, OSError) as e:
            logger.debug("ffprobe failed: %s", e)
            return {}

        if result.returncode != 0 or not result.stdout.strip():
            return {}

        # Expected: "1920,1080,30/1"
        parts = result.stdout.strip().split(",")
        out: dict = {}
        try:
            if len(parts) >= 2 and parts[0] and parts[1]:
                out["size"] = (int(parts[0]), int(parts[1]))
            if len(parts) >= 3 and parts[2]:
                rate = parts[2]
                if "/" in rate:
                    num, den = rate.split("/", 1)
                    den_f = float(den) if float(den) else 1.0
                    out["fps"] = float(num) / den_f
                else:
                    out["fps"] = float(rate)
        except (ValueError, ZeroDivisionError) as e:
            logger.debug("Could not parse ffprobe output %r: %s", result.stdout, e)
            return {}
        return out

    def _build_ffmpeg_video_command(
        self,
        ffmpeg_path: str,
        media_file_path: str,
        output_path: str,
        *,
        is_video: bool,
        duration: Optional[float],
        size: tuple[int, int],
        fps: int,
        video_bitrate: str,
        audio_bitrate: str,
        encoding_preset: str,
        ass_file_path: Optional[str],
        scale: bool,
        audio_file_path: Optional[str] = None,
    ) -> list[str]:
        """Build one-pass FFmpeg argv for export/preview encode.

        ``audio_file_path`` replaces the media's own audio (video sources keep
        their picture; audio-only sources are replaced entirely).
        """
        width, height = size
        media_abs = str(Path(media_file_path).absolute())
        audio_abs = str(Path(audio_file_path).absolute()) if audio_file_path else None
        output_abs = str(Path(output_path).absolute())

        vf_parts: list[str] = []
        if is_video and scale:
            vf_parts.append(f"scale={width}:{height}")
        if ass_file_path:
            vf_parts.append(self._ass_vf_filter(ass_file_path))

        encode_tail = [
            "-c:v",
            "libx264",
            "-preset",
            encoding_preset,
            "-b:v",
            video_bitrate,
            "-pix_fmt",
            "yuv420p",
            "-r",
            str(fps),
            "-c:a",
            "aac",
            "-b:a",
            audio_bitrate,
            "-strict",
            "-2",
            "-aac_coder",
            "twoloop",
            "-flags",
            "+global_header",
            "-threads",
            "4",
            "-y",
            "-progress",
            "pipe:1",
            "-nostats",
            output_abs,
        ]

        common_head = [
            ffmpeg_path,
            "-loglevel",
            "error",
            "-hide_banner",
            "-err_detect",
            "ignore_err",
            "-fflags",
            "+genpts+igndts",
        ]

        if is_video:
            cmd = [*common_head, "-i", media_abs]
            if audio_abs:
                cmd.extend(["-i", audio_abs, "-map", "0:v:0", "-map", "1:a:0"])
            if vf_parts:
                cmd.extend(["-vf", ",".join(vf_parts)])
            cmd.extend(encode_tail)
            return cmd

        if duration is None or duration <= 0:
            raise VideoGenerationError(
                QT_TRANSLATE_NOOP(
                    "CoreErrors",
                    "Could not determine the audio duration for the video export.",
                ),
            )
        color_src = (
            f"color=c=black:s={width}x{height}:r={fps}:d={duration:.3f}"
        )
        cmd = [
            *common_head,
            "-f",
            "lavfi",
            "-i",
            color_src,
            "-i",
            audio_abs or media_abs,
        ]
        if vf_parts:
            cmd.extend(["-vf", ",".join(vf_parts)])
        cmd.extend(["-shortest", *encode_tail])
        return cmd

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
                **hidden_subprocess_kwargs(),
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
                    **hidden_subprocess_kwargs(),
                )
                return result.returncode == 0
            except (subprocess.TimeoutExpired, FileNotFoundError, OSError):
                return False
        return False

    def _ass_vf_filter(self, ass_file_path: str) -> str:
        """Build FFmpeg ``ass=`` filter using PlayRes 1920x1080.

        Paths use forward slashes; colons are escaped so they are not treated
        as filter-parameter separators (critical on Windows).
        """
        ass_abs = str(Path(ass_file_path).absolute()).replace("\\", "/")
        ass_escaped = ass_abs.replace(":", "\\:")
        vf = f"ass='{ass_escaped}':original_size={self.ASS_PLAYRES}"
        fonts = fonts_dir()
        if fonts.is_dir():
            fonts_escaped = str(fonts.absolute()).replace("\\", "/").replace(":", "\\:")
            vf += f":fontsdir='{fonts_escaped}'"
        return vf

    def _build_fast_preview_command(
        self,
        ffmpeg_path: str,
        media_file_path: str,
        ass_file_path: str,
        output_path: str,
        *,
        is_video: bool,
        duration: Optional[float],
    ) -> list[str]:
        """Build one-pass FFmpeg argv for preview (scale/color + ASS burn-in)."""
        width, height = self.PREVIEW_VIDEO_SIZE
        media_abs = str(Path(media_file_path).absolute())
        output_abs = str(Path(output_path).absolute())
        ass_filter = self._ass_vf_filter(ass_file_path)

        encode_tail = [
            "-c:v",
            "libx264",
            "-preset",
            self.PREVIEW_ENCODING_PRESET,
            "-b:v",
            self.PREVIEW_VIDEO_BITRATE,
            "-pix_fmt",
            "yuv420p",
            "-r",
            str(self.PREVIEW_FPS),
            "-c:a",
            "aac",
            "-b:a",
            self.PREVIEW_AUDIO_BITRATE,
            "-strict",
            "-2",
            "-aac_coder",
            "twoloop",
            "-flags",
            "+global_header",
            "-threads",
            "4",
            "-y",
            "-progress",
            "pipe:1",
            "-nostats",
            output_abs,
        ]

        common_head = [
            ffmpeg_path,
            "-loglevel",
            "error",
            "-hide_banner",
            "-err_detect",
            "ignore_err",
            "-fflags",
            "+genpts+igndts",
        ]

        if is_video:
            vf = f"scale={width}:{height},{ass_filter}"
            return [
                *common_head,
                "-i",
                media_abs,
                "-vf",
                vf,
                *encode_tail,
            ]

        if duration is None or duration <= 0:
            raise VideoGenerationError(
                QT_TRANSLATE_NOOP(
                    "CoreErrors",
                    "Could not determine the audio duration for the preview.",
                ),
            )
        color_src = (
            f"color=c=black:s={width}x{height}:r={self.PREVIEW_FPS}"
            f":d={duration:.3f}"
        )
        return [
            *common_head,
            "-f",
            "lavfi",
            "-i",
            color_src,
            "-i",
            media_abs,
            "-vf",
            ass_filter,
            "-shortest",
            *encode_tail,
        ]

    def _generate_fast_preview(
        self,
        media_file_path: str,
        output_path: str,
        ass_file_path: str,
        progress_callback: Optional[Callable[[float, str], None]] = None,
    ) -> None:
        """Generate preview.mp4 in one FFmpeg pass (no MoviePy re-encode)."""
        media_file = Path(media_file_path)
        if not media_file.exists():
            raise VideoGenerationError(
                QT_TRANSLATE_NOOP("CoreErrors", "Media file not found: {path}"),
                path=media_file_path,
            )

        ass_file = Path(ass_file_path)
        if not ass_file.exists():
            raise VideoGenerationError(
                QT_TRANSLATE_NOOP("CoreErrors", "ASS subtitle file not found: {path}"),
                path=ass_file_path,
            )

        if not self._check_ffmpeg_available():
            raise VideoGenerationError(
                QT_TRANSLATE_NOOP(
                    "CoreErrors",
                    "FFmpeg is not available. Please install FFmpeg to generate the preview.\n"
                    "Download from: https://ffmpeg.org/download.html",
                ),
            )

        ffmpeg_path = self._find_ffmpeg_executable()
        if not ffmpeg_path:
            raise VideoGenerationError(
                QT_TRANSLATE_NOOP("CoreErrors", "Could not find the FFmpeg executable"),
            )

        Path(output_path).parent.mkdir(parents=True, exist_ok=True)

        self._report_progress(
            progress_callback, self.PROGRESS_LOAD, EncodeStatus.PREPARING_PREVIEW
        )

        from src.core.media import get_media_duration

        duration = get_media_duration(media_file_path)
        is_video = self._is_video_file(media_file_path)
        if not is_video and (duration is None or duration <= 0):
            raise VideoGenerationError(
                QT_TRANSLATE_NOOP(
                    "CoreErrors",
                    "Could not determine the audio duration for the preview.",
                ),
            )

        cmd = self._build_fast_preview_command(
            ffmpeg_path,
            media_file_path,
            ass_file_path,
            output_path,
            is_video=is_video,
            duration=duration,
        )
        logger.info("Fast preview: one-pass FFmpeg (scale/color + ASS), no MoviePy")
        logger.debug("Running FFmpeg command: %s", " ".join(cmd))

        self._report_progress(
            progress_callback,
            self.PROGRESS_ENCODE_START,
            EncodeStatus.GENERATING_PREVIEW,
        )
        self._run_ffmpeg_with_progress(
            cmd,
            duration=duration,
            progress_callback=progress_callback,
            progress_start=self.PROGRESS_ENCODE_START,
            progress_end=self.PROGRESS_ASS_END,
            status=EncodeStatus.GENERATING_PREVIEW,
            output_path=output_path,
            ffmpeg_path=ffmpeg_path,
        )
        self._report_progress(
            progress_callback, 1.0, EncodeStatus.VIDEO_DONE
        )

    def _run_ffmpeg_with_progress(
        self,
        cmd: list[str],
        *,
        duration: Optional[float],
        progress_callback: Optional[Callable[[float, str], None]],
        progress_start: float,
        progress_end: float,
        status: str,
        output_path: str,
        ffmpeg_path: str,
    ) -> None:
        """Run FFmpeg with ``-progress pipe:1`` and map out_time into [start, end]."""
        self._raise_if_cancelled()
        process: Optional[subprocess.Popen] = None
        try:
            process = subprocess.Popen(
                cmd,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                universal_newlines=True,
                bufsize=1,
                **hidden_subprocess_kwargs(),
            )
            with self._ffmpeg_lock:
                self._ffmpeg_process = process

            stderr_queue: queue.Queue[Optional[str]] = queue.Queue()
            stderr_lines: list[str] = []
            progress_queue: queue.Queue[Optional[int]] = queue.Queue()

            def read_stderr():
                """Read stderr in a separate thread and filter non-critical warnings."""
                try:
                    for line in process.stderr:
                        line_lower = line.lower()
                        line_stripped = line.strip()
                        if not line_stripped:
                            continue
                        if line_lower.startswith("[aac @") or line_lower.startswith(
                            "[h264 @"
                        ):
                            continue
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
                        if is_info_message:
                            continue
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
                            if not (
                                "[aac @" in line_lower or "[h264 @" in line_lower
                            ):
                                stderr_queue.put(line)
                except Exception as e:
                    logger.warning(f"Error reading stderr: {e}")
                finally:
                    stderr_queue.put(None)

            def read_stdout_progress():
                """Parse ``-progress pipe:1`` key=value lines from stdout."""
                try:
                    for line in process.stdout:
                        line = line.strip()
                        if line.startswith("out_time_ms="):
                            try:
                                progress_queue.put(int(line.split("=", 1)[1]))
                            except ValueError:
                                pass
                        elif line == "progress=end":
                            progress_queue.put(None)
                except Exception as e:
                    logger.warning(f"Error reading FFmpeg progress: {e}")
                finally:
                    progress_queue.put(None)

            stderr_thread = threading.Thread(target=read_stderr, daemon=True)
            stderr_thread.start()
            stdout_thread = threading.Thread(target=read_stdout_progress, daemon=True)
            stdout_thread.start()

            last_progress_time = 0.0
            last_progress_value = progress_start
            video_duration = duration

            burn_started_at = time.time()
            estimated_burn_secs = max(5.0, float(video_duration or 60.0) * 0.25)

            while True:
                if self._cancel_event.is_set():
                    self._terminate_ffmpeg_process()
                    break
                progress_updated = False
                try:
                    item = progress_queue.get(timeout=0.4)
                    if item is None:
                        if process.poll() is not None:
                            break
                        continue
                    out_time_ms = item
                    if video_duration and video_duration > 0:
                        elapsed_time = out_time_ms / 1_000_000.0
                        local = min(1.0, elapsed_time / video_duration)
                        last_progress_value = self._lerp_progress(
                            local, progress_start, progress_end
                        )
                        progress_updated = True
                except queue.Empty:
                    if process.poll() is not None:
                        break

                try:
                    while True:
                        err_line = stderr_queue.get_nowait()
                        if err_line is None:
                            break
                        stderr_lines.append(err_line.strip())
                except queue.Empty:
                    pass

                current_time = time.time()
                if progress_updated or (current_time - last_progress_time > 1.0):
                    if not progress_updated:
                        elapsed = current_time - burn_started_at
                        local = min(0.95, 1.0 - math.exp(-elapsed / estimated_burn_secs))
                        last_progress_value = self._lerp_progress(
                            local, progress_start, progress_end
                        )
                    self._report_progress(
                        progress_callback,
                        last_progress_value,
                        status,
                    )
                    last_progress_time = current_time

            stderr_thread.join(timeout=1.0)
            stdout_thread.join(timeout=1.0)
            while True:
                try:
                    output = stderr_queue.get_nowait()
                    if output is None:
                        break
                    if output:
                        stderr_lines.append(output.strip())
                except queue.Empty:
                    break

            return_code = process.wait()
            self._raise_if_cancelled()

            output_file = Path(output_path)
            if not output_file.is_absolute():
                output_file = output_file.absolute()
            if not output_file.exists():
                raise VideoGenerationError(
                    QT_TRANSLATE_NOOP(
                        "CoreErrors",
                        "FFmpeg finished but the output file was not created: {path}\n"
                        "Return code: {code}",
                    ),
                    path=output_path,
                    code=return_code,
                )

            if output_file.stat().st_size == 0:
                raise VideoGenerationError(
                    QT_TRANSLATE_NOOP(
                        "CoreErrors",
                        "FFmpeg finished but the output file is empty: {path}\n"
                        "Return code: {code}",
                    ),
                    path=output_path,
                    code=return_code,
                )

            if return_code != 0:
                critical_errors = []
                for line in stderr_lines:
                    line_lower = line.lower()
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
                    is_h264_warning = "[h264 @" in line_lower and any(
                        warning in line_lower
                        for warning in [
                            "invalid nal unit size",
                            "missing picture in access unit",
                            "packet corrupt",
                            "partial file",
                        ]
                    )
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
                    is_decoder_message = (
                        line_lower.startswith("[aac @")
                        or line_lower.startswith("[h264 @")
                        or is_aac_warning
                        or is_h264_warning
                    )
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

                if not critical_errors:
                    error_output = (
                        "FFmpeg process failed. The video file may be corrupted or "
                        "in an unsupported format. Please check the input video file."
                    )
                else:
                    error_output = "\n".join(critical_errors[-10:])

                raise VideoGenerationError(
                    QT_TRANSLATE_NOOP(
                        "CoreErrors",
                        "FFmpeg failed with return code {code}.\n"
                        "{output}",
                    ),
                    code=return_code,
                    output=error_output,
                )

            self._report_progress(progress_callback, progress_end, status)
            logger.debug(
                "FFmpeg finished: %s (%s bytes)",
                output_path,
                output_file.stat().st_size,
            )

        except VideoGenerationCancelled:
            raise
        except VideoGenerationError:
            raise
        except subprocess.TimeoutExpired:
            raise VideoGenerationError(
                QT_TRANSLATE_NOOP("CoreErrors", "The FFmpeg process timed out"),
            )
        except FileNotFoundError:
            raise VideoGenerationError(
                QT_TRANSLATE_NOOP("CoreErrors", "FFmpeg executable not found at: {path}"),
                path=ffmpeg_path,
            )
        except Exception as e:
            logger.exception("Error running FFmpeg")
            raise VideoGenerationError(
                QT_TRANSLATE_NOOP("CoreErrors", "Failed to run FFmpeg: {error}"),
                error=e,
            ) from e
        finally:
            with self._ffmpeg_lock:
                if self._ffmpeg_process is process:
                    self._ffmpeg_process = None

    def insert_subtitles_with_ffmpeg(
        self,
        video_path: str,
        ass_file_path: str,
        output_path: str,
        progress_callback: Optional[Callable[[float, str], None]] = None,
        progress_start: float = 0.70,
        progress_end: float = 0.99,
    ) -> None:
        """Insert ASS subtitles into video using FFmpeg.

        Args:
            video_path: Path to input video file
            ass_file_path: Path to ASS subtitle file
            output_path: Path for output video with subtitles
            progress_callback: Optional callback function(progress: float, status: str)
            progress_start: Absolute progress at burn start (default 0.70)
            progress_end: Absolute progress when burn finishes (default 0.99)

        Raises:
            VideoGenerationError: If FFmpeg is not available or insertion fails
        """
        # Check FFmpeg availability
        if not self._check_ffmpeg_available():
            raise VideoGenerationError(
                QT_TRANSLATE_NOOP(
                    "CoreErrors",
                    "FFmpeg is not available. Please install FFmpeg to insert subtitles.\n"
                    "Download from: https://ffmpeg.org/download.html",
                ),
            )

        # Validate input files
        video_file = Path(video_path)
        ass_file = Path(ass_file_path)

        if not video_file.exists():
            raise VideoGenerationError(
                QT_TRANSLATE_NOOP("CoreErrors", "Video file not found: {path}"),
                path=video_path,
            )

        if not ass_file.exists():
            raise VideoGenerationError(
                QT_TRANSLATE_NOOP("CoreErrors", "ASS subtitle file not found: {path}"),
                path=ass_file_path,
            )

        # Get FFmpeg executable path
        ffmpeg_path = self._find_ffmpeg_executable()
        if not ffmpeg_path:
            raise VideoGenerationError(
                QT_TRANSLATE_NOOP("CoreErrors", "Could not find the FFmpeg executable"),
            )

        # Prepare output directory
        output_file = Path(output_path)
        output_file.parent.mkdir(parents=True, exist_ok=True)

        progress_start = max(0.0, min(1.0, float(progress_start)))
        progress_end = max(progress_start, min(1.0, float(progress_end)))
        self._report_progress(
            progress_callback, progress_start, EncodeStatus.BURNING_ASS
        )

        # Build FFmpeg command (same flags as before; ASS filter via helper)
        video_abs = str(video_file.absolute())
        output_abs = str(output_file.absolute())
        filter_str = self._ass_vf_filter(str(ass_file))

        cmd = [
            ffmpeg_path,
            "-loglevel",
            "error",
            "-hide_banner",
            "-err_detect",
            "ignore_err",
            "-fflags",
            "+genpts+igndts",
            "-i",
            video_abs,
            "-vf",
            filter_str,
            "-c:v",
            "libx264",
            "-c:a",
            "aac",
            "-b:a",
            "192k",
            "-strict",
            "-2",
            "-aac_coder",
            "twoloop",
            "-flags",
            "+global_header",
            "-y",
            "-progress",
            "pipe:1",
            "-nostats",
            output_abs,
        ]

        logger.debug(f"Running FFmpeg command: {' '.join(cmd)}")

        duration = None
        try:
            from src.core.media import get_media_duration

            duration = get_media_duration(video_path)
        except Exception:
            pass

        self._run_ffmpeg_with_progress(
            cmd,
            duration=duration,
            progress_callback=progress_callback,
            progress_start=progress_start,
            progress_end=progress_end,
            status=EncodeStatus.BURNING_ASS,
            output_path=output_abs,
            ffmpeg_path=ffmpeg_path,
        )
        self._report_progress(
            progress_callback, progress_end, EncodeStatus.ASS_INSERTED
        )
        logger.info(f"✓ Subtitles inserted successfully: {output_path}")

    def extract_audio(
        self,
        media_file_path: str,
        output_path: str,
        progress_callback: Optional[Callable[[float, str], None]] = None,
        audio_bitrate: str = "192k",
    ) -> None:
        """Extract audio from media to M4A/AAC via one FFmpeg pass (no video).

        Args:
            media_file_path: Source audio or video file
            output_path: Destination path (typically ``.m4a``)
            progress_callback: Optional progress callback ``(0..1, status)``
            audio_bitrate: AAC bitrate (default ``192k``)

        Raises:
            VideoGenerationError: If FFmpeg is missing or extraction fails
        """
        media_file = Path(media_file_path)
        if not media_file.exists():
            raise VideoGenerationError(
                QT_TRANSLATE_NOOP("CoreErrors", "Media file not found: {path}"),
                path=media_file_path,
            )

        if not self._check_ffmpeg_available():
            raise VideoGenerationError(
                QT_TRANSLATE_NOOP(
                    "CoreErrors",
                    "FFmpeg is not available. Please install FFmpeg to export audio.\n"
                    "Download from: https://ffmpeg.org/download.html",
                ),
            )

        ffmpeg_path = self._find_ffmpeg_executable()
        if not ffmpeg_path:
            raise VideoGenerationError(
                QT_TRANSLATE_NOOP("CoreErrors", "Could not find the FFmpeg executable"),
            )

        output_file = Path(output_path)
        output_file.parent.mkdir(parents=True, exist_ok=True)

        from src.core.media import get_media_duration

        duration = get_media_duration(media_file_path)

        media_abs = str(media_file.absolute())
        output_abs = str(output_file.absolute())
        cmd = [
            ffmpeg_path,
            "-loglevel",
            "error",
            "-hide_banner",
            "-i",
            media_abs,
            "-vn",
            "-c:a",
            "aac",
            "-b:a",
            audio_bitrate,
            "-strict",
            "-2",
            "-aac_coder",
            "twoloop",
            "-y",
            "-progress",
            "pipe:1",
            "-nostats",
            output_abs,
        ]
        logger.info("Extracting audio with FFmpeg: %s -> %s", media_abs, output_abs)
        self._report_progress(progress_callback, 0.05, EncodeStatus.EXTRACTING_AUDIO)
        self._run_ffmpeg_with_progress(
            cmd,
            duration=duration,
            progress_callback=progress_callback,
            progress_start=0.05,
            progress_end=0.99,
            status=EncodeStatus.EXTRACTING_AUDIO,
            output_path=output_abs,
            ffmpeg_path=ffmpeg_path,
        )
        self._report_progress(progress_callback, 1.0, EncodeStatus.AUDIO_DONE)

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

    @staticmethod
    def _lerp_progress(local: float, start: float, end: float) -> float:
        """Map local progress in ``[0, 1]`` into absolute ``[start, end]``."""
        local = max(0.0, min(1.0, float(local)))
        return float(start) + local * (float(end) - float(start))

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
                callback(max(0.0, min(1.0, float(progress))), status)
            except Exception as e:
                logger.warning(f"Error in progress callback: {e}")
