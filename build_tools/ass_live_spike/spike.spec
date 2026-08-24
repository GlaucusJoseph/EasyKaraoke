# -*- mode: python ; coding: utf-8 -*-
"""Minimal one-folder PyInstaller build for ASS live spike (plan 0.3).

Does NOT build the full EasyKaraoke app — only the isolated harness GUI.

Usage (from repo root):
    venv/Scripts/pyinstaller.exe build_tools/ass_live_spike/spike.spec --noconfirm --clean

Output:
    dist/ass_live_spike/AssLiveSpike.exe
"""

from pathlib import Path

from PyInstaller.utils.hooks import collect_all

block_cipher = None
spike_dir = Path(SPECPATH).resolve()
repo_root = spike_dir.parents[1]

datas = []
binaries = []
hiddenimports = [
    "libasslite",
    "libasslite_bundle",
    "PyQt6.QtMultimedia",
    # SubtitleGenerator path used by make_fixtures / harness
    "src",
    "src.core",
    "src.core.subtitle_generator",
    "src.models",
    "src.models.lyrics",
    "src.utils",
    "src.utils.style_utils",
    "build_tools.ass_live_spike",
    "build_tools.ass_live_spike.ass_compose",
    "build_tools.ass_live_spike.make_fixtures",
]

for pkg in ("libasslite", "libasslite_bundle"):
    pkg_datas, pkg_binaries, pkg_hidden = collect_all(pkg)
    datas += pkg_datas
    binaries += pkg_binaries
    hiddenimports += pkg_hidden

# Ensure repo root is on path so build_tools.ass_live_spike imports resolve.
a = Analysis(
    [str(spike_dir / "harness_gui.py")],
    pathex=[str(repo_root)],
    binaries=binaries,
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[
        "matplotlib",
        "tkinter",
        "torch",
        "whisper",
        "moviepy",
        "librosa",
        "pandas",
        "IPython",
        "jupyter",
    ],
    win_no_prefer_redirects=False,
    win_private_assemblies=False,
    cipher=block_cipher,
    noarchive=False,
)

pyz = PYZ(a.pure, a.zipped_data, cipher=block_cipher)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="AssLiveSpike",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=True,  # keep console for spike diagnostics
    disable_windowed_traceback=False,
)

coll = COLLECT(
    exe,
    a.binaries,
    a.zipfiles,
    a.datas,
    strip=False,
    upx=False,
    name="ass_live_spike",
)
