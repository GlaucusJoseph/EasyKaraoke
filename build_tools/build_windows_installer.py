#!/usr/bin/env python3
"""
Build the Windows installers and the release files for the launcher's updater.

The installers are light: they ship the app source, FFmpeg and a small launcher
(EasyKaraoke.exe). During installation they download Python, the same package
versions as the dev venv and the Auto-sync models into the install folder
(see build_tools/installer/setup_runtime.cmd), skipping whatever an existing
install already has. The app runs unmodified, the same way as
``python src/main.py`` in the dev venv.

Outputs (version from src/__init__.py):
    dist/EasyKaraokeInstaller.exe            full installer (first install)
    dist/EasyKaraokeUpdate-<ver>.exe         patch for existing installs (no FFmpeg)
    dist/release/v<ver>/                     files to upload to the GitHub release:
        EasyKaraokeInstaller.exe, EasyKaraokeUpdate-<ver>.exe,
        EasyKaraoke-<ver>-app.zip, EasyKaraoke-<ver>-ffmpeg.zip, latest.json

The launcher reads latest.json from the *latest* GitHub release and downloads
only the component zips whose content hash differs from the installed ones.

Usage (from the repo root, with the dev venv active):
    python build_tools/build_windows_installer.py [--notes "..." | --notes-file F]

Requirements:
    - Inno Setup 6.3+ (https://jrsoftware.org/isinfo.php)
    - .NET Framework 4.5+ csc.exe (ships with Windows 10/11)
    - Internet (first run downloads uv and FFmpeg)

Author: Joseph Ortega (GlaucusJoseph)
License: GPL-3.0-or-later
"""

import argparse
import hashlib
import io
import json
import os
import re
import shutil
import subprocess
import sys
import urllib.request
import zipfile
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
STAGE_DIR = PROJECT_ROOT / "build" / "installer"
RELEASE_STAGE = PROJECT_ROOT / "build" / "release"
DIST_DIR = PROJECT_ROOT / "dist"
INSTALLER_DIR = PROJECT_ROOT / "build_tools" / "installer"
ISS_FILE = PROJECT_ROOT / "build_tools" / "installer_windows.iss"

UV_VERSION = "0.12.24"
UV_URL = (
    f"https://github.com/astral-sh/uv/releases/download/{UV_VERSION}/"
    "uv-x86_64-pc-windows-msvc.zip"
)
# SHA-256 of that zip (as published next to it in the release). Bump with
# UV_VERSION.
UV_SHA256 = "7c38608c8a18ee137d748a1773053b07ec8f3a30fab49aebaa6f4e4efeceb019"

# Where the updater looks for releases. latest.json must be an asset of the
# latest GitHub release; component URLs point at the versioned release so an
# old manifest never mixes files from a newer one. The repo (or wherever these
# are hosted) must be publicly downloadable.
GITHUB_REPO = "GlaucusJoseph/EasyKaraoke"
UPDATE_URL = os.environ.get(
    "EASYKARAOKE_UPDATE_URL",
    f"https://github.com/{GITHUB_REPO}/releases/latest/download/latest.json",
)
ASSET_BASE_URL = os.environ.get(
    "EASYKARAOKE_ASSET_BASE_URL",
    f"https://github.com/{GITHUB_REPO}/releases/download/v{{version}}/",
)

# Same filters as the [Files] section of installer_windows.iss.
APP_TREES = {
    "src": {"dirs": {"__pycache__"}, "suffixes": {".pyc"}},
    "resources": {"dirs": {"__pycache__"}, "suffixes": {".pyc", ".ts"}},
}
APP_DOCS = ("README.md", "LICENSE", "THIRD_PARTY_NOTICES.md")
SETUP_FILES = ("setup_runtime.cmd", "prefetch_models.py")

# Dev-only packages left out of the end-user runtime.
DEV_PACKAGES = {
    "pytest",
    "pluggy",
    "iniconfig",
    "ruff",
    "pyinstaller",
    "pyinstaller-hooks-contrib",
    "altgraph",
    "pefile",
    "pywin32-ctypes",
}

ISCC_PATHS = [
    Path(r"C:\Program Files (x86)\Inno Setup 6\ISCC.exe"),
    Path(r"C:\Program Files\Inno Setup 6\ISCC.exe"),
]
CSC_PATH = Path(r"C:\Windows\Microsoft.NET\Framework64\v4.0.30319\csc.exe")


def step(message):
    print(f"\n>>> {message}")


def read_version():
    text = (PROJECT_ROOT / "src" / "__init__.py").read_text(encoding="utf-8")
    match = re.search(r'^__version__\s*=\s*"([^"]+)"', text, re.MULTILINE)
    if not match:
        sys.exit("__version__ not found in src/__init__.py")
    version = match.group(1)
    if not re.fullmatch(r"\d+\.\d+\.\d+", version):
        sys.exit(f"Version must be MAJOR.MINOR.PATCH (got {version!r})")
    return version


def file_sha256(path):
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def tree_sha256(root):
    """Content hash of a folder: relative paths + file hashes, order-independent."""
    root = Path(root)
    digest = hashlib.sha256()
    for path in sorted(p for p in root.rglob("*") if p.is_file()):
        digest.update(path.relative_to(root).as_posix().encode("utf-8") + b"\0")
        digest.update(bytes.fromhex(file_sha256(path)))
    return digest.hexdigest()


def copy_tree_filtered(source, target, rules):
    def ignore(directory, names):
        skipped = []
        for name in names:
            full = Path(directory) / name
            if full.is_dir() and name in rules["dirs"]:
                skipped.append(name)
            elif full.is_file() and full.suffix in rules["suffixes"]:
                skipped.append(name)
        return skipped

    shutil.copytree(source, target, ignore=ignore)


def zip_folder(folder, target):
    folder = Path(folder)
    with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as archive:
        for path in sorted(p for p in folder.rglob("*") if p.is_file()):
            archive.write(path, path.relative_to(folder).as_posix())


def ensure_ffmpeg():
    step("FFmpeg")
    ffmpeg_dir = PROJECT_ROOT / "ffmpeg"
    if not all((ffmpeg_dir / name).exists() for name in ("ffmpeg.exe", "ffprobe.exe")):
        subprocess.run(
            [sys.executable, str(PROJECT_ROOT / "build_tools" / "download_ffmpeg.py")],
            cwd=PROJECT_ROOT,
            check=True,
        )
    print(f"OK: {ffmpeg_dir}")


def ensure_translations():
    step("Translations")
    # Uses the existing .qm files when lrelease is not available.
    subprocess.run(
        [sys.executable, str(PROJECT_ROOT / "compile_translations.py")],
        cwd=PROJECT_ROOT,
    )
    qm_files = list((PROJECT_ROOT / "resources" / "translations").glob("*.qm"))
    if not qm_files:
        sys.exit("No compiled translations (.qm) found")
    print(f"OK: {len(qm_files)} .qm files")


def ensure_uv():
    step(f"uv {UV_VERSION}")
    uv_exe = STAGE_DIR / "uv.exe"
    if uv_exe.exists():
        current = subprocess.run(
            [str(uv_exe), "--version"], capture_output=True, text=True
        ).stdout
        if f"uv {UV_VERSION} " in current:
            print(f"OK: {uv_exe}")
            return
    with urllib.request.urlopen(UV_URL) as response:
        payload = response.read()
    actual = hashlib.sha256(payload).hexdigest()
    if actual != UV_SHA256:
        sys.exit(f"uv download checksum mismatch: expected {UV_SHA256}, got {actual}")
    archive = zipfile.ZipFile(io.BytesIO(payload))
    uv_exe.write_bytes(archive.read("uv.exe"))
    print(f"Downloaded: {uv_exe}")


def write_runtime_requirements():
    """Pin the end-user runtime to exactly what the dev venv has installed."""
    step("Runtime requirements (from the active venv)")
    frozen = subprocess.run(
        [sys.executable, "-m", "pip", "freeze", "--exclude-editable"],
        capture_output=True,
        text=True,
        check=True,
    ).stdout.splitlines()
    pins = []
    for line in frozen:
        name = line.split("==", 1)[0].strip().lower().replace("_", "-")
        if "==" not in line or name in DEV_PACKAGES:
            continue
        pins.append(line.strip())
    if not any(pin.lower().startswith("torch==") for pin in pins):
        sys.exit("torch is not installed in the active venv; activate the dev venv first")

    target = STAGE_DIR / "requirements-runtime.txt"
    header = (
        "# Generated by build_tools/build_windows_installer.py from the dev venv.\n"
        "# Installed by the Windows installer with `uv pip sync`.\n"
    )
    target.write_text(header + "\n".join(pins) + "\n", encoding="utf-8")
    print(f"OK: {len(pins)} packages -> {target}")


def build_launcher():
    step("Launcher (EasyKaraoke.exe)")
    if not CSC_PATH.exists():
        sys.exit(f"csc.exe not found: {CSC_PATH}")
    source = INSTALLER_DIR / "launcher" / "EasyKaraokeLauncher.cs"
    output = STAGE_DIR / "EasyKaraoke.exe"
    command = [
        str(CSC_PATH),
        "/nologo",
        "/target:winexe",
        "/optimize+",
        f"/out:{output}",
        "/reference:System.Windows.Forms.dll",
        "/reference:System.Drawing.dll",
        "/reference:System.IO.Compression.dll",
        "/reference:System.IO.Compression.FileSystem.dll",
        "/reference:System.Web.Extensions.dll",
    ]
    icon = PROJECT_ROOT / "resources" / "icons" / "app_icon.ico"
    if icon.exists():
        command.append(f"/win32icon:{icon}")
    command.append(str(source))
    subprocess.run(command, check=True)
    print(f"OK: {output}")


def stage_components(version):
    """Lay out the update components exactly as they land in the install folder."""
    step("Update components")
    if RELEASE_STAGE.exists():
        shutil.rmtree(RELEASE_STAGE)

    app = RELEASE_STAGE / "app"
    for name, rules in APP_TREES.items():
        copy_tree_filtered(PROJECT_ROOT / name, app / name, rules)
    shutil.copy2(STAGE_DIR / "EasyKaraoke.exe", app / "EasyKaraoke.exe")
    for name in APP_DOCS:
        shutil.copy2(PROJECT_ROOT / name, app / name)
    # Run by the updater before swapping; never copied into the install folder.
    setup = app / "setup"
    setup.mkdir()
    for name in SETUP_FILES:
        shutil.copy2(INSTALLER_DIR / name, setup / name)
    shutil.copy2(STAGE_DIR / "requirements-runtime.txt", setup / "requirements-runtime.txt")

    ffmpeg = RELEASE_STAGE / "ffmpeg" / "ffmpeg"
    ffmpeg.mkdir(parents=True)
    for name in ("ffmpeg.exe", "ffprobe.exe"):
        shutil.copy2(PROJECT_ROOT / "ffmpeg" / name, ffmpeg / name)

    components = {
        "app": tree_sha256(app),
        "ffmpeg": tree_sha256(RELEASE_STAGE / "ffmpeg"),
    }
    installed = {"version": version, "update_url": UPDATE_URL, "components": components}
    (STAGE_DIR / "version.json").write_text(json.dumps(installed, indent=2), encoding="utf-8")
    for name, digest in components.items():
        print(f"OK: {name} {digest[:16]}...")
    return components


def compile_installers(version):
    step("Inno Setup")
    iscc = next((path for path in ISCC_PATHS if path.exists()), None)
    if iscc is None:
        sys.exit("Inno Setup 6 not found: https://jrsoftware.org/isinfo.php")
    defines = [f"/DMyAppVersion={version}"]
    subprocess.run([str(iscc), *defines, str(ISS_FILE)], check=True)
    print(f"OK: {DIST_DIR / 'EasyKaraokeInstaller.exe'}")

    ffmpeg_dir = PROJECT_ROOT / "ffmpeg"
    patch_defines = defines + [
        "/DPATCH",
        f"/DFfmpegSha256={file_sha256(ffmpeg_dir / 'ffmpeg.exe')}",
        f"/DFfprobeSha256={file_sha256(ffmpeg_dir / 'ffprobe.exe')}",
    ]
    subprocess.run([str(iscc), *patch_defines, str(ISS_FILE)], check=True)
    print(f"OK: {DIST_DIR / f'EasyKaraokeUpdate-{version}.exe'}")


def write_release(version, components, notes):
    step(f"Release files (v{version})")
    release = DIST_DIR / "release" / f"v{version}"
    if release.exists():
        shutil.rmtree(release)
    release.mkdir(parents=True)
    base = ASSET_BASE_URL.format(version=version)

    manifest = {"version": version, "notes": notes, "update_url": UPDATE_URL, "components": {}}
    for name, digest in components.items():
        zip_name = f"EasyKaraoke-{version}-{name}.zip"
        zip_path = release / zip_name
        zip_folder(RELEASE_STAGE / name, zip_path)
        manifest["components"][name] = {
            "sha256": digest,
            "url": base + zip_name,
            "zip_sha256": file_sha256(zip_path),
            "size": zip_path.stat().st_size,
        }
        print(f"OK: {zip_name} ({zip_path.stat().st_size / 1048576:.1f} MB)")

    (release / "latest.json").write_text(
        json.dumps(manifest, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    for installer in ("EasyKaraokeInstaller.exe", f"EasyKaraokeUpdate-{version}.exe"):
        shutil.copy2(DIST_DIR / installer, release / installer)
    print(f"OK: upload everything in {release} to the GitHub release v{version}")


def parse_args():
    parser = argparse.ArgumentParser(
        description="Build the Windows installers and the update release files."
    )
    notes = parser.add_mutually_exclusive_group()
    notes.add_argument("--notes", default="", help="Release notes shown by the updater")
    notes.add_argument("--notes-file", type=Path, help="File with the release notes")
    return parser.parse_args()


def main():
    args = parse_args()
    if sys.platform != "win32":
        sys.exit("The Windows installer can only be built on Windows")
    notes = args.notes_file.read_text(encoding="utf-8").strip() if args.notes_file else args.notes
    version = read_version()
    print(f"EasyKaraoke {version}")
    STAGE_DIR.mkdir(parents=True, exist_ok=True)
    ensure_ffmpeg()
    ensure_translations()
    ensure_uv()
    write_runtime_requirements()
    build_launcher()
    components = stage_components(version)
    compile_installers(version)
    write_release(version, components, notes)


if __name__ == "__main__":
    main()
