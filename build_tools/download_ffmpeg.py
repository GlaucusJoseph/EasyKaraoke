#!/usr/bin/env python3
"""
Script to download FFmpeg binaries for bundling with EasyKaraoke.

This script automatically downloads the appropriate FFmpeg binaries
for the current platform and places them in the ffmpeg/ directory
for inclusion in the distribution package.

Usage:
    python build_tools/download_ffmpeg.py

Author: EasyKaraoke Team
License: MIT
"""

import os
import platform
import shutil
import sys
import urllib.request
import zipfile
from pathlib import Path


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


def extract_zip(zip_path, extract_to):
    """Extract a ZIP file."""
    print(f"Extracting: {zip_path}")
    try:
        with zipfile.ZipFile(zip_path, "r") as zip_ref:
            zip_ref.extractall(extract_to)
        print("✓ Extraction complete!")
        return True
    except Exception as e:
        print(f"✗ Extraction failed: {e}")
        return False


def download_ffmpeg_windows():
    """Download FFmpeg for Windows."""
    print_header("Downloading FFmpeg for Windows")

    # FFmpeg Windows build from gyan.dev (widely used, pre-built essentials)
    ffmpeg_url = "https://www.gyan.dev/ffmpeg/builds/ffmpeg-release-essentials.zip"

    temp_dir = Path("temp_ffmpeg")
    temp_dir.mkdir(exist_ok=True)

    zip_path = temp_dir / "ffmpeg.zip"

    # Download
    if not download_file(ffmpeg_url, zip_path):
        return False

    # Extract
    if not extract_zip(zip_path, temp_dir):
        return False

    # Find ffmpeg.exe and ffprobe.exe in extracted files
    ffmpeg_exe = None
    ffprobe_exe = None

    for root, _dirs, files in os.walk(temp_dir):
        if "ffmpeg.exe" in files:
            ffmpeg_exe = Path(root) / "ffmpeg.exe"
        if "ffprobe.exe" in files:
            ffprobe_exe = Path(root) / "ffprobe.exe"

    if not ffmpeg_exe or not ffprobe_exe:
        print("✗ Could not find ffmpeg.exe or ffprobe.exe in downloaded archive")
        return False

    # Create ffmpeg directory and copy binaries
    ffmpeg_dir = Path("ffmpeg")
    ffmpeg_dir.mkdir(exist_ok=True)

    print(f"Copying {ffmpeg_exe} to {ffmpeg_dir}")
    shutil.copy2(ffmpeg_exe, ffmpeg_dir / "ffmpeg.exe")

    print(f"Copying {ffprobe_exe} to {ffmpeg_dir}")
    shutil.copy2(ffprobe_exe, ffmpeg_dir / "ffprobe.exe")

    # Cleanup
    print("Cleaning up temporary files...")
    shutil.rmtree(temp_dir)

    print("✓ FFmpeg binaries ready for Windows!")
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
