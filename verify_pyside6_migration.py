#!/usr/bin/env python3
"""Script to verify PySide6 migration.

This script checks that all PyQt6 imports have been replaced with PySide6
and that pyqtSignal has been replaced with Signal.
"""

import re
from pathlib import Path


def check_file(file_path: Path) -> list[str]:
    """Check a single file for PyQt6 references.

    Returns:
        List of error messages (empty if no errors)
    """
    errors = []
    try:
        content = file_path.read_text(encoding="utf-8")
    except Exception as e:
        return [f"Could not read file: {e}"]

    # Files with intentional PyQt6 fallbacks (during migration)
    intentional_fallbacks = [
        "src/ui/components/video_preview/opengl_preview.py",
    ]
    
    # Check if this file has an intentional fallback
    is_intentional = False
    for fallback_path in intentional_fallbacks:
        if str(file_path).replace("\\", "/").endswith(fallback_path):
            is_intentional = True
            break
    
    # For intentional fallbacks, only check that PySide6 is tried first
    if is_intentional:
        # Verify that PySide6 is imported first (in try block)
        if not re.search(r"from PySide6|import PySide6", content):
            errors.append(f"Intentional fallback file should try PySide6 first: {file_path}")
        # Allow PyQt6 in except blocks for these files
        return errors

    lines = content.split("\n")
    
    for i, line in enumerate(lines, 1):
        stripped = line.strip()
        
        # Skip comments
        if stripped.startswith("#"):
            continue
        
        # Check for PyQt6 imports
        if re.search(r"from PyQt6\b|import PyQt6\b", line):
            errors.append(f"Found PyQt6 import on line {i} in {file_path}")
        
        # Check for pyqtSignal
        if re.search(r"\bpyqtSignal\b", line):
            errors.append(f"Found pyqtSignal on line {i} in {file_path}")
        
        # Check for pyqtSlot
        if re.search(r"\bpyqtSlot\b", line):
            errors.append(f"Found pyqtSlot on line {i} in {file_path}")

    return errors


def main():
    """Main verification function."""
    print("🔍 Verificando migración de PyQt6 a PySide6...\n")

    # Find all Python files in src/
    src_dir = Path("src")
    if not src_dir.exists():
        print("❌ Directorio src/ no encontrado")
        return 1

    python_files = list(src_dir.rglob("*.py"))
    test_files = list(Path("tests").rglob("*.py")) if Path("tests").exists() else []

    all_files = python_files + test_files

    total_errors = 0
    files_with_errors = []

    for file_path in all_files:
        errors = check_file(file_path)
        if errors:
            total_errors += len(errors)
            files_with_errors.append((file_path, errors))

    # Print results
    if total_errors == 0:
        print("✅ Todos los archivos están migrados correctamente a PySide6!")
        print(f"   Verificados {len(all_files)} archivos")
        return 0
    else:
        print(f"❌ Se encontraron {total_errors} error(es) en {len(files_with_errors)} archivo(s):\n")
        for file_path, errors in files_with_errors:
            print(f"📄 {file_path}:")
            for error in errors:
                print(f"   - {error}")
            print()
        return 1


if __name__ == "__main__":
    exit(main())
