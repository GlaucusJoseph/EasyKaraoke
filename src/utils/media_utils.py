"""Media utilities using FFprobe for media file analysis.

This module provides utilities for detecting media types, getting duration,
resolution, and other metadata using FFprobe instead of MoviePy.
"""

from __future__ import annotations

import json
import subprocess
from pathlib import Path
from typing import Optional, Tuple

# Configure logging


class MediaUtilsError(Exception):
    """Exception raised when media utilities operations fail."""

    pass


def get_ffprobe_path() -> Optional[str]:
    """Obtener ruta a ffprobe.

    Returns:
        Ruta a ffprobe o None si no se encuentra
    """
    # Primero intentar ffprobe en el PATH con timeout ultra agresivo
    try:
        # Use shell=False and muy timeout agresivo para evitar bloqueos
        subprocess.run(
            ["ffprobe", "-version"],
            capture_output=True,
            timeout=0.5,  # Medio segundo solamente
            check=True,
            shell=False,
        )
        return "ffprobe"
    except Exception:
        # Captura TODAS las excepciones para evitar bloqueos
        pass

    # Intentar en directorio ffmpeg del proyecto
    ffmpeg_dir = Path("ffmpeg")
    if ffmpeg_dir.exists():
        if Path(ffmpeg_dir / "ffprobe.exe").exists():
            return str(ffmpeg_dir / "ffprobe.exe")
        elif Path(ffmpeg_dir / "ffprobe").exists():
            return str(ffmpeg_dir / "ffprobe")

    return None


def get_media_info_fast(file_path: str) -> dict:
    """Obtener información del archivo con timeout súper agresivo.

    Args:
        file_path: Ruta al archivo de media

    Returns:
        Diccionario con información del archivo (formato JSON de FFprobe)

    Raises:
        MediaUtilsError: Si FFprobe no está disponible o falla
    """
    ffprobe = get_ffprobe_path()
    if not ffprobe:
        raise MediaUtilsError("FFprobe not available")

    if not Path(file_path).exists():
        raise MediaUtilsError(f"File not found: {file_path}")

    cmd = [
        ffprobe,
        "-v",
        "quiet",
        "-print_format",
        "json",
        "-show_format",
        file_path,  # Only show format, not streams for speed
    ]

    try:
        result = subprocess.run(
            cmd, capture_output=True, text=True, check=True, timeout=2
        )
        return json.loads(result.stdout)
    except subprocess.TimeoutExpired:
        raise MediaUtilsError("FFprobe timeout (fast)")
    except (subprocess.CalledProcessError, json.JSONDecodeError):
        raise MediaUtilsError("FFprobe failed (fast)")


def get_media_info(file_path: str) -> dict:
    """Obtener información completa del archivo usando FFprobe.

    Args:
        file_path: Ruta al archivo de media

    Returns:
        Diccionario con información del archivo (formato JSON de FFprobe)

    Raises:
        MediaUtilsError: Si FFprobe no está disponible o falla
    """
    ffprobe = get_ffprobe_path()
    if not ffprobe:
        raise MediaUtilsError(
            "FFprobe is not available. Please install FFmpeg or place it in the 'ffmpeg/' directory."
        )

    if not Path(file_path).exists():
        raise MediaUtilsError(f"File not found: {file_path}")

    cmd = [
        ffprobe,
        "-v",
        "quiet",
        "-print_format",
        "json",
        "-show_format",
        "-show_streams",
        file_path,
    ]

    try:
        result = subprocess.run(
            cmd, capture_output=True, text=True, check=True, timeout=1
        )
        return json.loads(result.stdout)
    except subprocess.TimeoutExpired:
        raise MediaUtilsError(f"FFprobe timeout while analyzing: {file_path}")
    except subprocess.CalledProcessError as e:
        raise MediaUtilsError(f"FFprobe failed: {e.stderr}")
    except json.JSONDecodeError as e:
        raise MediaUtilsError(f"Failed to parse FFprobe output: {e}")


def is_video_file(file_path: str) -> bool:
    """Detectar si el archivo es video.

    Args:
        file_path: Ruta al archivo

    Returns:
        True si el archivo contiene video, False si es solo audio o no es media
    """
    try:
        info = get_media_info(file_path)
        for stream in info.get("streams", []):
            if stream.get("codec_type") == "video":
                return True
        return False
    except MediaUtilsError:
        # Si falla, intentar por extensión
        video_extensions = {".mp4", ".avi", ".mkv", ".mov", ".webm", ".flv", ".wmv"}
        return Path(file_path).suffix.lower() in video_extensions


def is_audio_file(file_path: str) -> bool:
    """Detectar si el archivo es solo audio (sin video).

    Args:
        file_path: Ruta al archivo

    Returns:
        True si el archivo es solo audio, False si tiene video o no es media
    """
    try:
        info = get_media_info(file_path)
        has_video = False
        has_audio = False

        for stream in info.get("streams", []):
            codec_type = stream.get("codec_type")
            if codec_type == "video":
                has_video = True
            elif codec_type == "audio":
                has_audio = True

        return has_audio and not has_video
    except MediaUtilsError:
        # Si falla, intentar por extensión
        audio_extensions = {".mp3", ".wav", ".flac", ".aac", ".ogg", ".m4a", ".wma"}
        return Path(file_path).suffix.lower() in audio_extensions


def get_duration_fast(file_path: str) -> float:
    """Obtener duración en segundos con timeout agresivo.

    Args:
        file_path: Ruta al archivo

    Returns:
        Duración en segundos, o 0.0 si no se puede obtener
    """
    try:
        info = get_media_info_fast(file_path)
        duration = info.get("format", {}).get("duration")
        if duration:
            return float(duration)
    except MediaUtilsError:
        pass  # Fail silently with fast version

    return 0.0


def get_duration(file_path: str) -> float:
    """Obtener duración en segundos.

    Args:
        file_path: Ruta al archivo

    Returns:
        Duración en segundos, o 0.0 si no se puede obtener
    """
    try:
        # Use fast version by default to prevent blocking
        info = get_media_info_fast(file_path)
        duration = info.get("format", {}).get("duration")
        if duration:
            return float(duration)
    except MediaUtilsError:
        pass  # Fail silently to prevent blocking

    return 0.0


def get_video_resolution(file_path: str) -> Optional[Tuple[int, int]]:
    """Obtener resolución del video (width, height).

    Args:
        file_path: Ruta al archivo

    Returns:
        Tupla (width, height) en píxeles, o None si no es video o no se puede obtener
    """
    try:
        # Use regular version since we need stream info, but fail fast
        info = get_media_info(file_path)
        for stream in info.get("streams", []):
            if stream.get("codec_type") == "video":
                width = stream.get("width")
                height = stream.get("height")
                if width and height:
                    return (int(width), int(height))
    except MediaUtilsError:
        pass  # Fail silently to prevent blocking

    return None


def get_audio_codec(file_path: str) -> Optional[str]:
    """Obtener codec de audio.

    Args:
        file_path: Ruta al archivo

    Returns:
        Nombre del codec de audio, o None si no se puede obtener
    """
    try:
        info = get_media_info(file_path)
        for stream in info.get("streams", []):
            if stream.get("codec_type") == "audio":
                return stream.get("codec_name")
    except MediaUtilsError:
        pass  # Fail silently to prevent blocking

    return None


def get_video_codec(file_path: str) -> Optional[str]:
    """Obtener codec de video.

    Args:
        file_path: Ruta al archivo

    Returns:
        Nombre del codec de video, o None si no es video o no se puede obtener
    """
    try:
        info = get_media_info(file_path)
        for stream in info.get("streams", []):
            if stream.get("codec_type") == "video":
                return stream.get("codec_name")
    except MediaUtilsError:
        pass  # Fail silently to prevent blocking

    return None


def get_bitrate(file_path: str) -> Optional[int]:
    """Obtener bitrate en bits por segundo.

    Args:
        file_path: Ruta al archivo

    Returns:
        Bitrate en bps, o None si no se puede obtener
    """
    try:
        info = get_media_info(file_path)
        bitrate_str = info.get("format", {}).get("bit_rate")
        if bitrate_str:
            return int(bitrate_str)
    except MediaUtilsError:
        pass  # Fail silently to prevent blocking

    return None
