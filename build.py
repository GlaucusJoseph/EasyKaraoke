#!/usr/bin/env python3
"""
Build script for EasyKaraoke application.

This script automates the process of building distributable packages
for Windows and Linux using PyInstaller.

Recommended (instalable): from repo root run ``./publish.sh`` (wraps this script).

Usage:
    python build.py                   # Build for current platform
    python build.py --clean           # Clean build artifacts before building
    python build.py --clean --installer   # Windows: also run Inno Setup
    python build.py --help            # Show help

Requirements:
    - PyInstaller installed: pip install pyinstaller
    - All project dependencies installed (see requirements.txt)

Author: EasyKaraoke Team
License: MIT
"""

import argparse
import importlib.util
import platform
import shutil
import subprocess
import sys
from pathlib import Path


class Colors:
    """ANSI color codes for terminal output."""

    HEADER = "\033[95m"
    OKBLUE = "\033[94m"
    OKCYAN = "\033[96m"
    OKGREEN = "\033[92m"
    WARNING = "\033[93m"
    FAIL = "\033[91m"
    ENDC = "\033[0m"
    BOLD = "\033[1m"
    UNDERLINE = "\033[4m"


def print_header(message):
    """Print a colored header message."""
    print(f"\n{Colors.HEADER}{Colors.BOLD}{'=' * 60}{Colors.ENDC}")
    print(f"{Colors.HEADER}{Colors.BOLD}{message.center(60)}{Colors.ENDC}")
    print(f"{Colors.HEADER}{Colors.BOLD}{'=' * 60}{Colors.ENDC}\n")


def print_success(message):
    """Print a success message."""
    print(f"{Colors.OKGREEN}✓ {message}{Colors.ENDC}")


def print_error(message):
    """Print an error message."""
    print(f"{Colors.FAIL}✗ {message}{Colors.ENDC}")


def print_warning(message):
    """Print a warning message."""
    print(f"{Colors.WARNING}⚠ {message}{Colors.ENDC}")


def print_info(message):
    """Print an info message."""
    print(f"{Colors.OKCYAN}ℹ {message}{Colors.ENDC}")


def check_dependencies():
    """Check if all required dependencies are installed."""
    print_header("Checking Dependencies")

    dependencies = [
        "PyQt6",
        "moviepy",
        "librosa",
        "numpy",
        "scipy",
        "soundfile",
        "pydub",
        "packaging",
        "pyqtgraph",
    ]
    missing = []

    for dep in dependencies:
        try:
            __import__(dep)
            print_success(f"{dep} installed")
        except ImportError:
            print_error(f"{dep} not found")
            missing.append(dep)

    # Auto-sync (required for full product / PyInstaller hiddenimports)
    for dep in ("whisper", "torch"):
        try:
            __import__(dep)
            print_success(f"{dep} installed")
        except ImportError:
            print_error(f"{dep} not found")
            missing.append(dep)

    # Check PyInstaller
    if importlib.util.find_spec("PyInstaller") is None:
        print_error("PyInstaller not found")
        missing.append("pyinstaller")
    else:
        print_success("PyInstaller installed")

    if missing:
        print_error(f"\nMissing dependencies: {', '.join(missing)}")
        print_info("Install them with: pip install " + " ".join(missing))
        return False

    print_success("\nAll dependencies are installed!")
    return True


def clean_build_artifacts():
    """Remove previous build artifacts."""
    print_header("Cleaning Build Artifacts")

    dirs_to_remove = ["build", "dist"]
    files_to_remove = ["*.pyc", "__pycache__"]

    for dir_name in dirs_to_remove:
        if Path(dir_name).exists():
            shutil.rmtree(dir_name)
            print_success(f"Removed {dir_name}/")

    # Remove __pycache__ directories recursively
    for pycache in Path(".").rglob("__pycache__"):
        shutil.rmtree(pycache)
        print_success(f"Removed {pycache}")

    print_success("Build artifacts cleaned!")


def check_ffmpeg():
    """Check if FFmpeg is available or bundled."""
    print_header("Checking FFmpeg")

    # Check if FFmpeg is bundled
    ffmpeg_dir = Path("ffmpeg")
    if ffmpeg_dir.exists():
        print_success("FFmpeg directory found - will be included in build")
        return True

    # Check if FFmpeg is in system PATH
    try:
        result = subprocess.run(["ffmpeg", "-version"], capture_output=True, timeout=5)
        if result.returncode == 0:
            print_success("FFmpeg found in system PATH")
            print_warning("Consider bundling FFmpeg for distribution")
            return True
    except (subprocess.TimeoutExpired, FileNotFoundError):
        pass

    print_warning("FFmpeg not found - video export may not work")
    print_info("Download FFmpeg from: https://ffmpeg.org/download.html")
    print_info("Place ffmpeg.exe/ffmpeg in the 'ffmpeg/' directory to bundle it")
    return False


def compile_translations():
    """Compile translation files (.ts to .qm)."""
    print_header("Compiling Translations")

    translations_dir = Path("resources") / "translations"
    if not translations_dir.exists():
        print_warning("No translations directory found")
        return

    # Check if lrelease is available
    lrelease_commands = ["lrelease-qt6", "lrelease", "pyside6-lrelease"]
    lrelease = None

    for cmd in lrelease_commands:
        try:
            subprocess.run([cmd, "-version"], capture_output=True, timeout=5)
            lrelease = cmd
            break
        except (subprocess.TimeoutExpired, FileNotFoundError):
            continue

    if not lrelease:
        print_warning("lrelease not found - using existing .qm files")
        print_info("Install Qt tools to compile translations")
        return

    # Find and compile .ts files
    ts_files = list(translations_dir.glob("*.ts"))
    if not ts_files:
        print_warning("No .ts files found")
        return

    for ts_file in ts_files:
        qm_file = ts_file.with_suffix(".qm")
        try:
            subprocess.run([lrelease, str(ts_file), "-qm", str(qm_file)], check=True)
            print_success(f"Compiled {ts_file.name} -> {qm_file.name}")
        except subprocess.CalledProcessError:
            print_error(f"Failed to compile {ts_file.name}")


def build_with_pyinstaller():
    """Run PyInstaller to build the executable."""
    print_header("Building with PyInstaller")

    spec_file = Path("easykaraoke.spec")
    if not spec_file.exists():
        print_error(f"Spec file not found: {spec_file}")
        return False

    try:
        print_info(f"Running: pyinstaller {spec_file}")
        subprocess.run(["pyinstaller", str(spec_file)], check=True)
        print_success("PyInstaller build completed!")
        return True
    except subprocess.CalledProcessError as e:
        print_error(f"PyInstaller build failed: {e}")
        return False


def create_windows_installer():
    """Create Windows installer using Inno Setup (if available)."""
    print_header("Creating Windows Installer")

    if platform.system() != "Windows":
        print_warning("Inno Setup only available on Windows")
        return False

    inno_script = Path("build_tools") / "installer_windows.iss"
    if not inno_script.exists():
        print_warning(f"Inno Setup script not found: {inno_script}")
        print_info("Executable is available in dist/ directory")
        return False

    # Try to find Inno Setup compiler
    iscc_paths = [
        Path(r"C:\Program Files (x86)\Inno Setup 6\ISCC.exe"),
        Path(r"C:\Program Files\Inno Setup 6\ISCC.exe"),
    ]

    iscc = None
    for path in iscc_paths:
        if path.exists():
            iscc = path
            break

    if not iscc:
        print_warning("Inno Setup not found")
        print_info("Download from: https://jrsoftware.org/isinfo.php")
        print_info("Executable is available in dist/ directory")
        return False

    try:
        print_info(f"Running: {iscc} {inno_script}")
        subprocess.run([str(iscc), str(inno_script)], check=True)
        print_success("Windows installer created!")
        return True
    except subprocess.CalledProcessError as e:
        print_error(f"Installer creation failed: {e}")
        return False


def show_build_summary():
    """Show summary of build output."""
    print_header("Build Summary")

    dist_dir = Path("dist")
    if not dist_dir.exists():
        print_error("No dist/ directory found")
        return

    print_info(f"Build output directory: {dist_dir.absolute()}")
    print_info("\nGenerated files:")

    for item in dist_dir.iterdir():
        size = ""
        if item.is_file():
            size_mb = item.stat().st_size / (1024 * 1024)
            size = f" ({size_mb:.1f} MB)"
        print_success(f"  • {item.name}{size}")

    print_info("\n📦 Distribution package is ready!")
    print_info(f"📂 Location: {dist_dir.absolute()}")


def main():
    """Main build script entry point."""
    parser = argparse.ArgumentParser(
        description="Build EasyKaraoke distributable packages"
    )
    parser.add_argument(
        "--clean", action="store_true", help="Clean build artifacts before building"
    )
    parser.add_argument(
        "--no-deps-check", action="store_true", help="Skip dependency checking"
    )
    parser.add_argument(
        "--installer", action="store_true", help="Create installer (Windows only)"
    )

    args = parser.parse_args()

    print_header("EasyKaraoke Build Script")
    print_info(f"Platform: {platform.system()} {platform.machine()}")
    print_info(f"Python: {sys.version.split()[0]}")

    # Step 1: Check dependencies
    if not args.no_deps_check:
        if not check_dependencies():
            print_error("\n❌ Build aborted due to missing dependencies")
            sys.exit(1)

    # Step 2: Clean if requested
    if args.clean:
        clean_build_artifacts()

    # Step 3: Check FFmpeg
    check_ffmpeg()

    # Step 4: Compile translations
    compile_translations()

    # Step 5: Build with PyInstaller
    if not build_with_pyinstaller():
        print_error("\n❌ Build failed")
        sys.exit(1)

    # Step 6: Create installer (if requested and on Windows)
    if args.installer:
        if not create_windows_installer():
            print_error("\n❌ Instalador no generado: instala Inno Setup 6")
            print_info("Descarga: https://jrsoftware.org/isinfo.php")
            sys.exit(1)

    # Step 7: Show summary
    show_build_summary()

    print_success("\n✓ Build completed successfully!")


if __name__ == "__main__":
    main()
