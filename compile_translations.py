"""Script to compile Qt translation files (.ts) to binary format (.qm)."""

import subprocess
import sys
from pathlib import Path
from shutil import which
from typing import Optional


def find_lrelease(project_root: Path) -> Optional[Path]:
    """Find an lrelease-compatible executable."""
    command_names = (
        "pyside6-lrelease",
        "lrelease-qt6",
        "lrelease",
    )

    # Check commands available in PATH first.
    for command_name in command_names:
        command_path = which(command_name)
        if command_path:
            return Path(command_path)

    # Check the project's virtual environment directly. This also works
    # when the script is started without activating the virtual environment.
    venv_bin = project_root / ("Scripts" if sys.platform == "win32" else "bin")
    for command_name in command_names:
        suffixes = (".exe", "") if sys.platform == "win32" else ("",)
        for suffix in suffixes:
            command_path = venv_bin / f"{command_name}{suffix}"
            if command_path.exists():
                return command_path

    # Check locations bundled inside PySide6/PyQt6 as a final fallback.
    for package_name in ("PySide6", "PyQt6"):
        try:
            package_path = Path(__import__(package_name).__file__).parent
        except (ImportError, TypeError):
            continue

        bundled_paths = (
            package_path / "lrelease.exe",
            package_path / "lrelease",
            package_path / "Qt" / "bin" / "lrelease.exe",
            package_path / "Qt" / "bin" / "lrelease",
            package_path / "Qt6" / "bin" / "lrelease.exe",
            package_path / "Qt6" / "bin" / "lrelease",
        )
        for bundled_path in bundled_paths:
            if bundled_path.exists():
                return bundled_path

    return None


def compile_translations():
    """Compile all .ts files in the translations directory to .qm files."""
    # Get translations directory
    project_root = Path(__file__).parent
    translations_dir = project_root / "resources" / "translations"

    if not translations_dir.exists():
        print(f"[ERROR] Translations directory not found: {translations_dir}")
        return False

    # Find all .ts files
    ts_files = list(translations_dir.glob("*.ts"))

    if not ts_files:
        print(f"[ERROR] No .ts files found in {translations_dir}")
        return False

    print(f"[INFO] Found {len(ts_files)} translation file(s)")

    lrelease = find_lrelease(project_root)
    if lrelease:
        print(f"[INFO] Using translation compiler: {lrelease}")
    else:
        print("[ERROR] Could not find an lrelease-compatible executable")
        print("[INFO] Install PySide6-Essentials or add Qt's lrelease to PATH")
        return False

    success_count = 0
    failed_files = []

    for ts_file in ts_files:
        qm_file = ts_file.with_suffix(".qm")
        print(f"\n[INFO] Compiling: {ts_file.name} -> {qm_file.name}")

        result = subprocess.run(
            [str(lrelease), str(ts_file), "-qm", str(qm_file)],
            capture_output=True,
            text=True,
            check=False,
        )

        if result.returncode == 0:
            print(f"   [SUCCESS] {qm_file.name}")
            success_count += 1
        else:
            error_output = result.stderr.strip() or result.stdout.strip()
            print(f"   [FAILED] {error_output}")
            failed_files.append(ts_file.name)

    # Summary
    print("\n" + "=" * 50)
    print(f"[SUMMARY] Successfully compiled: {success_count}/{len(ts_files)} files")

    if failed_files:
        print(f"[ERROR] Failed to compile: {', '.join(failed_files)}")
        return False

    return success_count == len(ts_files)


if __name__ == "__main__":
    success = compile_translations()
    sys.exit(0 if success else 1)
