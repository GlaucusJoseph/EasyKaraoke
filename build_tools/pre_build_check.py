#!/usr/bin/env python3
"""
Pre-build check script for EasyKaraoke.

This script verifies that everything is ready for building a distributable
package. It checks dependencies, resources, and configuration.

Usage:
    python build_tools/pre_build_check.py

Author: Joseph Ortega (GlaucusJoseph)
License: GPL-3.0-or-later
"""

import sys
from pathlib import Path


class Colors:
    """ANSI color codes."""

    GREEN = "\033[92m"
    RED = "\033[91m"
    YELLOW = "\033[93m"
    BLUE = "\033[94m"
    BOLD = "\033[1m"
    ENDC = "\033[0m"


def print_section(title):
    """Print a section header."""
    print(f"\n{Colors.BOLD}{Colors.BLUE}{'─' * 60}{Colors.ENDC}")
    print(f"{Colors.BOLD}{Colors.BLUE}{title}{Colors.ENDC}")
    print(f"{Colors.BOLD}{Colors.BLUE}{'─' * 60}{Colors.ENDC}")


def check_item(condition, name, fix_hint=None):
    """Check an item and print result."""
    if condition:
        print(f"{Colors.GREEN}✓{Colors.ENDC} {name}")
        return True
    else:
        print(f"{Colors.RED}✗{Colors.ENDC} {name}")
        if fix_hint:
            print(f"  {Colors.YELLOW}Fix: {fix_hint}{Colors.ENDC}")
        return False


def check_dependencies():
    """Check if required dependencies are installed."""
    print_section("Checking Dependencies")

    all_ok = True

    # Core dependencies (import name → install hint)
    deps = {
        "PyQt6": "pip install PyQt6",
        "moviepy": "pip install moviepy",
        "librosa": "pip install librosa",
        "numpy": "pip install numpy",
        "scipy": "pip install scipy",
        "soundfile": "pip install soundfile",
        "pydub": "pip install pydub",
        "packaging": "pip install packaging",
        "pyqtgraph": "pip install PyQtGraph",
        "whisperx": "pip install whisperx",
        "torch": "pip install torch",
        "PyInstaller": "pip install pyinstaller",
    }

    for dep, install_cmd in deps.items():
        try:
            __import__(dep)
            check_item(True, f"{dep} installed")
        except ImportError:
            check_item(False, f"{dep} installed", install_cmd)
            all_ok = False

    return all_ok


def check_project_structure():
    """Check if project structure is correct."""
    print_section("Checking Project Structure")

    all_ok = True

    required_files = [
        ("src/main.py", "Create main entry point"),
        ("easykaraoke.spec", "Run: pyinstaller --name EasyKaraoke src/main.py"),
        ("requirements.txt", "Create requirements.txt with dependencies"),
    ]

    for file_path, fix_hint in required_files:
        exists = Path(file_path).exists()
        all_ok &= check_item(
            exists, f"{file_path} exists", fix_hint if not exists else None
        )

    return all_ok


def check_resources():
    """Check if resources are present."""
    print_section("Checking Resources")

    all_ok = True

    # Check translations
    translations_dir = Path("resources/translations")
    qm_files = list(translations_dir.glob("*.qm")) if translations_dir.exists() else []
    all_ok &= check_item(
        len(qm_files) > 0,
        f"Compiled translations ({len(qm_files)} .qm files)",
        "Run: python compile_translations.py",
    )

    # Check styles
    styles_file = Path("resources/styles/main.qss")
    all_ok &= check_item(
        styles_file.exists(), "Style sheet exists", "Create resources/styles/main.qss"
    )

    # Check icons (optional but recommended)
    icon_ico = Path("resources/icons/app_icon.ico")
    icon_png = Path("resources/icons/app_icon.png")

    has_icon = icon_ico.exists() or icon_png.exists()
    check_item(
        has_icon,
        "Application icon exists",
        "See build_tools/create_icons.md for instructions",
    )

    return all_ok


def check_ffmpeg():
    """Check FFmpeg availability."""
    print_section("Checking FFmpeg")

    import subprocess

    # Check bundled FFmpeg
    ffmpeg_dir = Path("ffmpeg")
    if sys.platform == "win32":
        bundled = (ffmpeg_dir / "ffmpeg.exe").exists() and (
            ffmpeg_dir / "ffprobe.exe"
        ).exists()
    else:
        bundled = (ffmpeg_dir / "ffmpeg").exists() and (ffmpeg_dir / "ffprobe").exists()

    if bundled:
        check_item(True, "FFmpeg bundled (will be included in build)")
        return True

    # Check system FFmpeg
    try:
        result = subprocess.run(["ffmpeg", "-version"], capture_output=True, timeout=5)
        if result.returncode == 0:
            check_item(True, "FFmpeg in system PATH")
            print(
                f"  {Colors.YELLOW}Note: Consider bundling FFmpeg for distribution{Colors.ENDC}"
            )
            print(
                f"  {Colors.YELLOW}Run: python build_tools/download_ffmpeg.py{Colors.ENDC}"
            )
            return True
    except (subprocess.TimeoutExpired, FileNotFoundError):
        pass

    check_item(False, "FFmpeg available", "Run: python build_tools/download_ffmpeg.py")
    return False


def check_build_tools():
    """Check if build tools are available."""
    print_section("Checking Build Tools")

    # PyInstaller is already checked in dependencies
    check_item(True, "PyInstaller (checked in dependencies)")

    # Inno Setup (Windows only, optional)
    if sys.platform == "win32":
        inno_paths = [
            Path(r"C:\Program Files (x86)\Inno Setup 6\ISCC.exe"),
            Path(r"C:\Program Files\Inno Setup 6\ISCC.exe"),
        ]
        inno_found = any(p.exists() for p in inno_paths)
        check_item(
            inno_found,
            "Inno Setup (Windows installer)",
            "Download from: https://jrsoftware.org/isinfo.php (optional)",
        )

    return True


def check_git_ignore():
    """Check if .gitignore is configured properly."""
    print_section("Checking Git Configuration")

    gitignore = Path(".gitignore")
    if gitignore.exists():
        content = gitignore.read_text()
        has_build = "build/" in content and "dist/" in content
        check_item(
            has_build,
            ".gitignore includes build artifacts",
            "Add build/ and dist/ to .gitignore",
        )
    else:
        check_item(False, ".gitignore exists", "Create .gitignore")

    return True


def print_summary(checks_passed):
    """Print summary of checks."""
    print_section("Summary")

    if all(checks_passed):
        print(f"{Colors.GREEN}{Colors.BOLD}✓ All checks passed!{Colors.ENDC}")
        print(f"\n{Colors.GREEN}You're ready to build!{Colors.ENDC}")
        print(f"{Colors.BLUE}Run: python build.py --clean{Colors.ENDC}")
        return True
    else:
        print(f"{Colors.RED}{Colors.BOLD}✗ Some checks failed{Colors.ENDC}")
        print(
            f"\n{Colors.YELLOW}Please fix the issues above before building.{Colors.ENDC}"
        )
        return False


def main():
    """Main function."""
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    print(
        f"\n{Colors.BOLD}{Colors.BLUE}╔═══════════════════════════════════════════════════════╗{Colors.ENDC}"
    )
    print(
        f"{Colors.BOLD}{Colors.BLUE}║      EasyKaraoke Pre-Build Check                     ║{Colors.ENDC}"
    )
    print(
        f"{Colors.BOLD}{Colors.BLUE}╚═══════════════════════════════════════════════════════╝{Colors.ENDC}"
    )

    checks_passed = [
        check_dependencies(),
        check_project_structure(),
        check_resources(),
        check_ffmpeg(),
        check_build_tools(),
        check_git_ignore(),
    ]

    success = print_summary(checks_passed)

    return 0 if success else 1


if __name__ == "__main__":
    sys.exit(main())
