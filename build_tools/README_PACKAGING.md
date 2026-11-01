# EasyKaraoke Packaging Guide

This directory contains scripts and configuration files for packaging and distributing EasyKaraoke.

## 📋 Prerequisites

### All Platforms
- Python 3.13 or higher
- All project dependencies installed: `pip install -r requirements.txt`
- PyInstaller installed: `pip install pyinstaller`

### Windows
- **Inno Setup 6.3+**: https://jrsoftware.org/isinfo.php
- The dev `venv` active: its installed package versions are exactly what the end user gets
- PyInstaller is **not** used on Windows (see "Windows Installer" below)
- FFmpeg and `uv` are downloaded automatically by the build script if missing

### Linux
- **dpkg-deb** (usually pre-installed on Debian/Ubuntu)
- **FFmpeg** (optional but recommended): `sudo apt install ffmpeg`
- Make scripts executable: `chmod +x build_tools/*.sh`

## 🚀 Quick Start

### Build instalable (recomendado)

Generamos **siempre un archivo instalable**, no solo el ejecutable suelto:

```bash
# Desde la raíz del proyecto (Windows: Git Bash; Linux: bash)
chmod +x publish.sh   # solo la primera vez en Linux
./publish.sh
```

- **Windows** → `dist/EasyKaraokeInstaller.exe`
- **Linux** → `dist/easykaraoke_1.0.0_amd64.deb`

### Build manual (avanzado)

```bash
# Windows: python build_tools/build_windows_installer.py
# Linux:   python build.py --clean && ./build_tools/create_deb.sh
```

## 📦 Build Process

### 1. Preparation

Before building, ensure you have:
- [ ] All dependencies installed
- [ ] Translations compiled (`.ts` → `.qm`)
- [ ] Icons created (see Icons section below)
- [ ] FFmpeg binaries (optional): `python build_tools/download_ffmpeg.py` — una vez; queda en `ffmpeg/` y todos los builds lo incluyen para el usuario final

### 2. Building the Executable

The `build.py` script automates the entire build process:

```bash
python build.py --clean
```

This will:
1. Check all dependencies
2. Clean previous build artifacts
3. Check for FFmpeg
4. Compile translations
5. Run PyInstaller
6. Create distribution package in `dist/`

### 3. Creating Installers

#### Windows Installer (Inno Setup)

```bash
python build_tools/build_windows_installer.py --notes "Qué cambió"   # or: ./publish.sh
```

The version comes from `src/__init__.py` (`__version__`, `MAJOR.MINOR.PATCH`);
it is the only place to bump it for Windows.

Outputs:

| File | Size | For |
|---|---|---|
| `dist/EasyKaraokeInstaller.exe` | ~65 MB | first install, or repair (incremental over an existing install) |
| `dist/EasyKaraokeUpdate-<ver>.exe` | ~17 MB | manual update of an existing install (no FFmpeg) |
| `dist/release/v<ver>/` | | everything to upload to the GitHub release `v<ver>` (both installers, `EasyKaraoke-<ver>-app.zip`, `EasyKaraoke-<ver>-ffmpeg.zip`, `latest.json`) |

The Windows installer is **light** and does not use PyInstaller. It ships the
app source (`src/`, `resources/`), FFmpeg and a small launcher; everything
heavy is downloaded **during installation** (after a notice listing every
download, `build_tools/installer/aviso_descargas.txt`). The app runs
unmodified, exactly like `python src/main.py` in the dev venv.

What the build script does:
1. Ensures `ffmpeg/` and compiled translations
2. Downloads the pinned `uv` (`UV_VERSION` in the script)
3. Writes `build/installer/requirements-runtime.txt` from `pip freeze` of the
   active venv (dev tools excluded) — the user gets the same versions
4. Compiles the launcher `EasyKaraoke.exe` (`installer/launcher/*.cs`, with
   the `csc.exe` that ships with Windows)
5. Stages the update components (`app`, `ffmpeg`), hashes their contents and
   writes `build/installer/version.json` (installed with the app)
6. Compiles `installer_windows.iss` twice: full, and `/DPATCH`
7. Zips the components and writes `latest.json` into `dist/release/v<ver>/`

What the installer does on the user's PC:
- Default folder `C:\EasyKaraoke` (user can choose another on a first install;
  it must be writable without admin rights — no elevation is ever requested).
  When EasyKaraoke is already installed the folder page is hidden.
- Refuses to run while EasyKaraoke is open (`AppMutex`, held by
  `src/utils/app_mutex.py`)
- Runs `installer/setup_runtime.cmd` with `uv`: Python 3.13 →
  `runtime\python`, packages → `runtime\venv` (PyTorch from the CUDA 12.8
  index), models → `models\` (`installer/prefetch_models.py`).
  **Incremental:** Python/venv are kept if present; packages are synced only
  when `requirements-runtime.txt` differs from `runtime\requirements-runtime.txt`
  (saved after the last good sync); models are fetched only when
  `prefetch_models.py` differs from `models\.prefetched_with.py`.
- Replaces `src\` and `resources\` whole (no stale files between versions;
  settings live in `%APPDATA%`)
- Checks for ~19 GB free only on a first install
- On failure: Retry (resumes from the download cache) or Cancel
- Uninstall removes everything, including `runtime\` and `models\`

The patch (`EasyKaraokeUpdate-<ver>.exe`) is the same script without FFmpeg.
It finds the existing install from the uninstall registry key and refuses to
run if there is none, or if the installed FFmpeg is not the build this
version expects (then the full installer is the way: it keeps the runtime and
models).

Installed layout:

```
C:\EasyKaraoke\
├── EasyKaraoke.exe   # launcher + updater: sets PATH (ffmpeg), HF_HOME, TORCH_HOME, ...
├── version.json      # installed version + component hashes, update URL
├── src\, resources\  # app source, as in the repo
├── ffmpeg\
├── runtime\          # downloaded: Python + venv (+ uv.exe for updates)
├── models\           # downloaded: Hugging Face, torch hub, separation models
└── update\           # updater state/log; staging while an update runs
```

If a model id changes in `src/`, update `installer/prefetch_models.py` too
(it lists the source constants it mirrors). That change alone makes existing
installs fetch models again on their next update.

#### Automatic updates (launcher)

On start, `EasyKaraoke.exe` (at most every 12 h, never while the app is open)
downloads `latest.json` from the **latest** GitHub release
(`UPDATE_URL` in `build_windows_installer.py`). If the version is newer it
offers *Actualizar ahora / Más tarde / Omitir esta versión* with the notes and
the download size, then:

1. Downloads only the components whose content hash differs from
   `version.json` (`app` ≈ 5 MB; `ffmpeg` ≈ 70 MB only when FFmpeg changed)
   and verifies their SHA-256
2. Runs the new `setup\setup_runtime.cmd` from the `app` zip, so packages and
   models catch up first (skipped when unchanged)
3. Swaps folders whole (`src\`, `resources\`, docs, the launcher itself via
   `EasyKaraoke.exe.old`), rolling back on failure, and rewrites `version.json`
4. Starts the app; any failure only shows a notice and opens the current
   version. Log: `update\update.log`

Publishing a release: bump `__version__`, build, create the GitHub release
`v<ver>` and upload **every** file in `dist/release/v<ver>/`. The repo must be
public (or host the files elsewhere and set `EASYKARAOKE_UPDATE_URL` /
`EASYKARAOKE_ASSET_BASE_URL` when building).

Environment variables for the launcher: `EASYKARAOKE_NO_UPDATE=1` disables
the check; `EASYKARAOKE_UPDATE_URL=<url or local path>` forces a check against
another manifest (local paths also work for the component `url`s);
`EASYKARAOKE_UPDATE_ASSUME_YES=1` accepts the prompt (testing).

Installs made with 1.0.0 (launcher without updater) update once with the
patch or the full installer; from then on the launcher updates itself.

#### Linux Package (.deb)

```bash
# First, build with PyInstaller
python build.py --clean

# Then create .deb package
chmod +x build_tools/create_deb.sh
./build_tools/create_deb.sh
```

Output: `dist/easykaraoke_1.0.0_amd64.deb`

Install with:
```bash
sudo dpkg -i dist/easykaraoke_1.0.0_amd64.deb
sudo apt-get install -f  # Install dependencies if needed
```

## 🎨 Icons

Create application icons and place them in `resources/icons/`:

### Required Icons

1. **Windows Icon** (`app_icon.ico`)
   - Size: 256x256 (multi-resolution .ico file)
   - Format: ICO (includes 16x16, 32x32, 48x48, 256x256)

2. **Linux Icon** (`app_icon.png`)
   - Size: 512x512
   - Format: PNG with transparency

### Creating Icons

You can create icons from a source image using:
- **ImageMagick**: `convert source.png -resize 256x256 app_icon.ico`
- **Online tools**: https://convertico.com/
- **Design tools**: GIMP, Inkscape, Adobe Illustrator

## 📁 Directory Structure After Build

```
EasyKaraoke/
├── dist/
│   ├── EasyKaraoke/              # PyInstaller output (Linux)
│   │   ├── EasyKaraoke.exe       # Main executable (Windows)
│   │   ├── EasyKaraoke           # Main executable (Linux)
│   │   ├── resources/            # Application resources
│   │   └── ...                   # Dependencies
│   ├── EasyKaraokeInstaller.exe  # Windows installer
│   └── easykaraoke_1.0.0_amd64.deb  # Linux package
├── build/                        # PyInstaller cache + installer/ staging (Windows)
└── build_tools/                  # Build scripts and configs
```

## 🔧 Customization

### PyInstaller Configuration

Edit `easykaraoke.spec` to customize:
- Hidden imports
- Data files to include
- Excluded modules
- Compression options

### Windows Installer

Edit `build_tools/installer_windows.iss` to customize:
- App name and version
- Install directory
- Icons and shortcuts
- License and README display

### Linux Package

Edit `build_tools/create_deb.sh` to customize:
- Package metadata
- Dependencies
- Desktop entry
- Installation scripts

## 🐛 Troubleshooting

### PyInstaller Issues

**Problem**: Module not found error
**Solution**: Add module to `hiddenimports` in `easykaraoke.spec`

**Problem**: Missing resource files
**Solution**: Add files to `datas` list in `easykaraoke.spec`

**Problem**: Large executable size
**Solution**: Add unused modules to `excludes` in `easykaraoke.spec`

### Windows Issues

**Problem**: Installer download fails with "untrusted mount point (os error 448)"
**Solution**: Keep `RedirectionGuard=no` in `installer_windows.iss` (Inno 6.7+
blocks the junctions `uv` creates for Python)

**Problem**: Antivirus flags executable
**Solution**: Add code signing certificate (optional but recommended)

**Problem**: DLL not found errors
**Solution**: Ensure all dependencies are in `requirements.txt` and installed

### Linux Issues

**Problem**: VLC not found
**Solution**: Install VLC: `sudo apt install vlc`

**Problem**: Permission denied
**Solution**: Make scripts executable: `chmod +x build_tools/*.sh`

## 📊 Size Optimization

To reduce the size of the executable:

1. **Exclude unused modules** in `easykaraoke.spec`:
   ```python
   excludes=['matplotlib', 'tkinter', 'PIL']
   ```

2. **Use UPX compression** (enabled by default):
   ```python
   upx=True
   ```

3. **Remove debug symbols**:
   ```python
   strip=True  # Linux only
   ```

## 🧪 Testing

After building, test the package on a clean system without Python installed:

### Windows
1. Create a Windows VM or use a clean machine
2. Install the `.exe` installer
3. Run EasyKaraoke from Start Menu
4. Test all features

### Linux
1. Create a Linux VM or use a clean machine
2. Install the `.deb` package
3. Run `easykaraoke` from terminal or app menu
4. Test all features

## 📝 Release Checklist

- [ ] Update version number in:
  - [ ] `src/__init__.py` (Windows installers + updater read it from here)
  - [ ] `create_deb.sh`
- [ ] Update CHANGELOG.md
- [ ] Test on clean Windows machine
- [ ] Test on clean Linux machine
- [ ] Create GitHub release
- [ ] Upload **every** file in `dist/release/v<ver>/` as release assets
      (`latest.json` is what installed launchers poll)
- [ ] Mark it as the latest release (launchers read `releases/latest`)
- [ ] Update documentation

## 🩺 Project export diagnostics

Ad-hoc check that a saved project has media + positioned lyrics ready for export:

```bash
python build_tools/debug_export.py path/to/proyecto.json
```

## 🔗 Useful Links

- [PyInstaller Documentation](https://pyinstaller.org/)
- [Inno Setup Documentation](https://jrsoftware.org/ishelp/)
- [Debian Packaging Guide](https://www.debian.org/doc/manuals/maint-guide/)
- [FFmpeg Downloads](https://ffmpeg.org/download.html)

## 📧 Support

If you encounter issues with packaging, please:
1. Check this README
2. Check the main project README
3. Open an issue on GitHub with:
   - Your OS and version
   - Python version
   - Build command used
   - Complete error message
