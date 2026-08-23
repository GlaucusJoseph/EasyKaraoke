"""Script to compile Qt translation files (.ts) to binary format (.qm)."""

import subprocess
import sys
from pathlib import Path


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

    # Try to use lrelease (from Qt tools)
    success_count = 0
    failed_files = []

    for ts_file in ts_files:
        qm_file = ts_file.with_suffix(".qm")
        print(f"\n[INFO] Compiling: {ts_file.name} -> {qm_file.name}")

        try:
            # Try lrelease command (from Qt tools)
            result = subprocess.run(
                ["lrelease", str(ts_file), "-qm", str(qm_file)],
                capture_output=True,
                text=True,
                check=False,
            )

            if result.returncode == 0:
                print(f"   [SUCCESS] {qm_file.name}")
                success_count += 1
            else:
                print(f"   [FAILED] {result.stderr}")
                failed_files.append(ts_file.name)

        except FileNotFoundError:
            print("   [WARNING] lrelease not found in PATH")
            print("   [INFO] Trying PyQt6 bundled lrelease...")

            lrelease_found = False
            try:
                import PyQt6

                pyqt6_path = Path(PyQt6.__file__).parent
                possible_paths = [
                    pyqt6_path / "Qt6" / "bin" / "lrelease.exe",  # Windows
                    pyqt6_path / "Qt6" / "bin" / "lrelease",  # Linux/Mac
                    pyqt6_path / "Qt" / "bin" / "lrelease.exe",
                    pyqt6_path / "Qt" / "bin" / "lrelease",
                ]

                for lrelease_path in possible_paths:
                    if lrelease_path.exists():
                        result = subprocess.run(
                            [str(lrelease_path), str(ts_file), "-qm", str(qm_file)],
                            capture_output=True,
                            text=True,
                            check=False,
                        )

                        if result.returncode == 0:
                            print(f"   [SUCCESS] {qm_file.name} (using PyQt6)")
                            success_count += 1
                            lrelease_found = True
                            break
            except ImportError:
                pass
            except Exception as e:
                print(f"   [WARNING] PyQt6 error: {e}")

            if not lrelease_found:
                print("   [ERROR] Could not find lrelease")
                failed_files.append(ts_file.name)

    # Summary
    print("\n" + "=" * 50)
    print(f"[SUMMARY] Successfully compiled: {success_count}/{len(ts_files)} files")

    if failed_files:
        print(f"[ERROR] Failed to compile: {', '.join(failed_files)}")
        print("\n[INSTALLATION OPTIONS]")
        print("=" * 50)
        print("Option 1: Ensure PyQt6 is installed (project Qt binding)")
        print("  pip install PyQt6")
        print("  Then re-run; lrelease is usually under PyQt6/Qt6/bin/")
        print("\nOption 2: Install Qt tools and add lrelease to PATH")
        print("  https://www.qt.io/download-open-source")
        return False

    return success_count == len(ts_files)


if __name__ == "__main__":
    success = compile_translations()
    sys.exit(0 if success else 1)
