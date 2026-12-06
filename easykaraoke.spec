# -*- mode: python ; coding: utf-8 -*-
"""
PyInstaller spec file for EasyKaraoke application.

This file configures how PyInstaller should build the executable for EasyKaraoke.
It includes all necessary resources, data files, and dependencies.

Live ASS preview (plan 5.3): bundles ``libasslite`` + ``libasslite_bundle``
(DLLs ~5 MiB) via ``collect_all``.

Usage:
    pyinstaller easykaraoke.spec

Author: Joseph Ortega (GlaucusJoseph)
License: GPL-3.0-or-later
"""

import sys
from pathlib import Path

from PyInstaller.utils.hooks import collect_all

block_cipher = None

# Project root directory
project_root = Path.cwd()

# Collect data files (translations, styles, third-party notices, etc.)
datas = [
    (str(project_root / 'resources' / 'translations' / '*.qm'), 'resources/translations'),
    (str(project_root / 'resources' / 'styles' / '*.qss'), 'resources/styles'),
    (str(project_root / 'resources' / 'fonts' / '*.ttf'), 'resources/fonts'),
    (str(project_root / 'resources' / 'licenses' / '*.txt'), 'resources/licenses'),
    (str(project_root / 'resources' / '__init__.py'), 'resources'),
    (str(project_root / 'resources' / 'styles' / '__init__.py'), 'resources/styles'),
    (str(project_root / 'resources' / 'translations' / '__init__.py'), 'resources/translations'),
    (str(project_root / 'THIRD_PARTY_NOTICES.md'), '.'),
]

binaries = []

# Hidden imports that PyInstaller might miss
# Note: WhisperX align models (wav2vec2 per language) are NOT bundled; they
# download at first Auto-sync use to keep the installer size down. See README.
hiddenimports = [
    'PyQt6',
    'PyQt6.QtCore',
    'PyQt6.QtGui',
    'PyQt6.QtWidgets',
    'PyQt6.QtMultimedia',
    'PyQt6.QtMultimediaWidgets',
    'moviepy',
    'moviepy.video.io.VideoFileClip',
    'moviepy.video.VideoClip',
    'moviepy.audio.AudioClip',
    'moviepy.video.compositing.CompositeVideoClip',
    'moviepy.video.fx',
    'librosa',
    'soundfile',
    'scipy',
    'scipy.signal',
    'numpy',
    'pydub',
    'PyQtGraph',
    # Auto-sync (WhisperX)
    'whisperx',
    'whisperx.alignment',
    'whisperx.audio',
    'torch',
    'torchaudio',
    # Live ASS preview (plan 2.1 / 5.3)
    'libasslite',
    'libasslite_bundle',
    'src.services.ass_live_renderer',
    'src.services.libass_live_renderer',
]

# Live ASS (libass) — collect_all pattern (~5 MiB DLLs).
# No LIBASSLITE_LIBRARY needed when the bundle ships native-manifest.json.
for pkg in ('libasslite', 'libasslite_bundle'):
    try:
        pkg_datas, pkg_binaries, pkg_hidden = collect_all(pkg)
    except Exception as exc:  # noqa: BLE001 — degrade build notes if wheel missing
        print(f'WARNING: collect_all({pkg!r}) failed: {exc}')
        continue
    datas += pkg_datas
    binaries += pkg_binaries
    hiddenimports += pkg_hidden

# Add FFmpeg binaries if they exist in the project
ffmpeg_dir = project_root / 'ffmpeg'
if ffmpeg_dir.exists():
    if sys.platform == 'win32':
        ffmpeg_binaries = [
            (str(ffmpeg_dir / 'ffmpeg.exe'), 'ffmpeg'),
            (str(ffmpeg_dir / 'ffprobe.exe'), 'ffmpeg'),
        ]
    else:  # Linux/Mac
        ffmpeg_binaries = [
            (str(ffmpeg_dir / 'ffmpeg'), 'ffmpeg'),
            (str(ffmpeg_dir / 'ffprobe'), 'ffmpeg'),
        ]
    # Only add existing files
    for src, dest in ffmpeg_binaries:
        if Path(src).exists():
            datas.append((src, dest))

a = Analysis(
    [str(project_root / 'src' / 'main.py')],
    pathex=[str(project_root)],
    binaries=binaries,
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[str(project_root / 'build_tools' / 'hooks')],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[
        'matplotlib',  # Exclude matplotlib if not needed
        'tkinter',     # Exclude tkinter (not used in PyQt6 apps)
        'PIL',         # Exclude Pillow if not needed
        'pandas',      # Exclude pandas if not used
        'jupyter',     # Exclude jupyter
        'IPython',     # Exclude IPython
        'sphinx',      # Exclude sphinx
    ],
    win_no_prefer_redirects=False,
    win_private_assemblies=False,
    cipher=block_cipher,
    noarchive=False,
)

pyz = PYZ(a.pure, a.zipped_data, cipher=block_cipher)

# Create executable
exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name='EasyKaraoke',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    console=False,  # No console window for GUI app
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon=str(project_root / 'resources' / 'icons' / 'app_icon.ico') if (project_root / 'resources' / 'icons' / 'app_icon.ico').exists() else None,
)

# Collect files into distribution directory
coll = COLLECT(
    exe,
    a.binaries,
    a.zipfiles,
    a.datas,
    strip=False,
    upx=True,
    upx_exclude=[],
    name='EasyKaraoke',
)
