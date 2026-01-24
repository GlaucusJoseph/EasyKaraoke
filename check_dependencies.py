#!/usr/bin/env python3
"""Script simple para verificar dependencias obsoletas sin emojis Unicode."""

import subprocess
import sys


def check_package_installed(package_name: str) -> bool:
    """Verifica si un paquete esta instalado."""
    try:
        result = subprocess.run(
            [sys.executable, "-m", "pip", "show", package_name],
            capture_output=True,
            text=True,
        )
        return result.returncode == 0
    except Exception:
        return False


def main():
    """Verifica dependencias y genera comandos."""
    print("CHECKING OBSOLETE DEPENDENCIES")
    print("=" * 50)

    # Paquetes obsoletos tras migracion ASS
    obsolete_packages = {
        "PyOpenGL": "OpenGL rendering replaced by FFmpeg native",
        "PyOpenGL-accelerate": "OpenGL acceleration no longer needed",
        "freetype-py": "Text rendering handled by ASS subtitles",
        "opencv-python": "Frame processing handled by FFmpeg directly",
        "python-vlc": "Playback handled by PySide6.QtMultimedia",
        "PyQtGraph": "Not used in current system",
    }

    # Verificar que paquetes estan instalados
    print("\nCURRENTLY INSTALLED PACKAGES:")
    installed_obsolete = []

    for package, reason in obsolete_packages.items():
        is_installed = check_package_installed(package)
        status = "INSTALLED" if is_installed else "NOT INSTALLED"
        print(f"  {package:<25} [{status}]")

        if is_installed:
            installed_obsolete.append(package)

    # Generar comandos si hay paquetes obsoletos
    if installed_obsolete:
        print(f"\nFOUND {len(installed_obsolete)} OBSOLETE PACKAGES")
        print("\nCOMMANDS TO UNINSTALL (execute manually):")
        print("-" * 50)

        # Comandos individuales
        for package in installed_obsolete:
            print(f"pip uninstall {package} -y")

        print("\n# Batch command (alternative):")
        print(f"pip uninstall {' '.join(installed_obsolete)} -y")

        print("\nWARNING: Check if these packages are used by other projects!")
        print("Only uninstall if you're sure they're not needed elsewhere.")

        print("\nESTIMATED SPACE TO FREE:")
        size_estimates = {
            "PyOpenGL": "~15 MB",
            "PyOpenGL-accelerate": "~5 MB",
            "opencv-python": "~200 MB",
            "python-vlc": "~2 MB",
            "PyQtGraph": "~10 MB",
            "freetype-py": "~1 MB",
        }

        total_mb = 0
        for package in installed_obsolete:
            size = size_estimates.get(package, "~? MB")
            print(f"  {package}: {size}")
            if "MB" in size and size != "~? MB":
                try:
                    mb_value = float(size.replace("~", "").replace(" MB", ""))
                    total_mb += mb_value
                except:
                    pass

        if total_mb > 0:
            print(f"\nTOTAL ESTIMATED: ~{total_mb:.0f} MB to be freed")

    else:
        print("\nEXCELLENT! No obsolete packages found.")
        print("Your system is already clean after ASS migration.")

    print("\nREMAINING REQUIRED DEPENDENCIES:")
    print("Install with: pip install -r requirements.txt")

    required_packages = [
        "PySide6>=6.6.0",
        "librosa>=0.10.0",
        "pydub>=0.25.0",
        "soundfile>=0.12.0",
        "ffmpeg-python>=0.2.0",
        "Pillow>=10.0.0",
        "numpy>=1.24.0",
        "scipy>=1.10.0",
    ]

    for package in required_packages:
        print(f"  {package}")


if __name__ == "__main__":
    main()
