#!/usr/bin/env python3
"""
Script to download FFmpeg binaries for bundling with EasyKaraoke.

This script automatically downloads the appropriate FFmpeg binaries
for the current platform and places them in the ffmpeg/ directory
for inclusion in the distribution package.

Usage:
    python build_tools/download_ffmpeg.py

Author: Joseph Ortega (GlaucusJoseph)
License: GPL-3.0-or-later
"""

import hashlib
import platform
import shutil
import sys
import urllib.request
import zipfile
from pathlib import Path

# Pinned build (gyan.dev "essentials", official GitHub mirror). Bump the
# version and the hash together; the hash is of the downloaded zip.
FFMPEG_VERSION = "8.0.1"
FFMPEG_URL = (
    f"https://github.com/GyanD/codexffmpeg/releases/download/{FFMPEG_VERSION}/"
    f"ffmpeg-{FFMPEG_VERSION}-essentials_build.zip"
)
FFMPEG_SHA256 = "e2aaeaa0fdbc397d4794828086424d4aaa2102cef1fb6874f6ffd29c0b88b673"


def print_header(message):
    """Print a header message."""
    print(f"\n{'=' * 60}")
    print(f"{message.center(60)}")
    print(f"{'=' * 60}\n")


def download_file(url, destination):
    """Download a file with progress indication."""
    print(f"Downloading from: {url}")
    print(f"Destination: {destination}")

    def show_progress(block_num, block_size, total_size):
        downloaded = block_num * block_size
        percent = min(100, (downloaded / total_size) * 100)
        bar_length = 40
        filled = int(bar_length * downloaded / total_size)
        bar = "█" * filled + "░" * (bar_length - filled)
        print(f"\r[{bar}] {percent:.1f}%", end="", flush=True)

    try:
        urllib.request.urlretrieve(url, destination, show_progress)
        print("\n✓ Download complete!")
        return True
    except Exception as e:
        print(f"\n✗ Download failed: {e}")
        return False


def sha256_matches(path, expected):
    """True if the file's SHA-256 is ``expected``."""
    digest = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            digest.update(chunk)
    actual = digest.hexdigest()
    if actual != expected:
        print(f"✗ Checksum mismatch: expected {expected}, got {actual}")
        return False
    print("✓ Checksum verified")
    return True


def extract_binaries(zip_path, names, dest_dir):
    """Copy only ``names`` (by file name) out of the zip into ``dest_dir``."""
    dest_dir.mkdir(exist_ok=True)
    with zipfile.ZipFile(zip_path, "r") as zip_ref:
        members = {m.rsplit("/", 1)[-1]: m for m in zip_ref.namelist()}
        missing = [name for name in names if name not in members]
        if missing:
            print(f"✗ Not found in the archive: {', '.join(missing)}")
            return False
        for name in names:
            print(f"Extracting {members[name]} to {dest_dir}")
            with zip_ref.open(members[name]) as src, open(dest_dir / name, "wb") as dst:
                shutil.copyfileobj(src, dst)
    return True


def download_ffmpeg_windows():
    """Download FFmpeg for Windows."""
    print_header("Downloading FFmpeg for Windows")

    temp_dir = Path("temp_ffmpeg")
    temp_dir.mkdir(exist_ok=True)
    zip_path = temp_dir / "ffmpeg.zip"
    try:
        if not download_file(FFMPEG_URL, zip_path):
            return False
        # Never bundle a binary that is not the exact pinned build.
        if not sha256_matches(zip_path, FFMPEG_SHA256):
            return False
        if not extract_binaries(zip_path, ("ffmpeg.exe", "ffprobe.exe"), Path("ffmpeg")):
            return False
    finally:
        print("Cleaning up temporary files...")
        shutil.rmtree(temp_dir, ignore_errors=True)

    print(f"✓ FFmpeg {FFMPEG_VERSION} binaries ready for Windows!")
    return True


def download_ffmpeg_linux():
    """Instructions for FFmpeg on Linux."""
    print_header("FFmpeg for Linux")

    print("On Linux, it's recommended to install FFmpeg via package manager")
    print("rather than bundling it with the application.\n")

    print("Install FFmpeg:")
    print("  Ubuntu/Debian: sudo apt install ffmpeg")
    print("  Fedora:        sudo dnf install ffmpeg")
    print("  Arch:          sudo pacman -S ffmpeg")

    print("\nAlternatively, download static builds from:")
    print("  https://johnvansickle.com/ffmpeg/")

    print("\nTo bundle FFmpeg with your Linux package:")
    print("  1. Download static build from the link above")
    print("  2. Extract ffmpeg and ffprobe binaries")
    print("  3. Place them in the 'ffmpeg/' directory")

    return False


def main():
    """Main function."""
    print_header("FFmpeg Downloader for EasyKaraoke")

    system = platform.system()
    print(f"Detected OS: {system}")

    if system == "Windows":
        success = download_ffmpeg_windows()
    elif system == "Linux":
        success = download_ffmpeg_linux()
    elif system == "Darwin":  # macOS
        print("\nOn macOS, install FFmpeg using Homebrew:")
        print("  brew install ffmpeg")
        print("\nOr download from: https://ffmpeg.org/download.html")
        success = False
    else:
        print(f"Unsupported platform: {system}")
        success = False

    if success:
        print_header("FFmpeg Ready!")
        print("FFmpeg binaries are now in the 'ffmpeg/' directory")
        print("They will be included when you build the application")
        print("\nNext step: python build.py --clean")
    else:
        print_header("Manual Installation Required")
        print(
            "Please install FFmpeg manually and place binaries in 'ffmpeg/' directory"
        )
        print("\nFor Windows:")
        print("  1. Download from: https://ffmpeg.org/download.html")
        print("  2. Extract ffmpeg.exe and ffprobe.exe")
        print("  3. Place them in the 'ffmpeg/' directory")

    return 0 if success else 1


if __name__ == "__main__":
    sys.exit(main())
