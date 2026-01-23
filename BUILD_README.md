# 📦 EasyKaraoke - Build & Distribution Guide

Complete guide for building distributable packages of EasyKaraoke for Windows and Linux.

## 🎯 Quick Start

```bash
# 1. Check if everything is ready
python build_tools/pre_build_check.py

# 2. Download FFmpeg (optional but recommended)
python build_tools/download_ffmpeg.py

# 3. Build the application
python build.py --clean

# 4. (Windows only) Create installer
python build.py --clean --installer
```

## 📁 What Was Created

The following files and directories have been created for packaging:

### Core Build Files
- **`easykaraoke.spec`** - PyInstaller configuration
- **`build.py`** - Automated build script with checks
- **`.gitignore`** - Updated to exclude build artifacts

### Build Tools Directory (`build_tools/`)
- **`pre_build_check.py`** - Verify everything is ready before building
- **`download_ffmpeg.py`** - Automatically download FFmpeg binaries
- **`installer_windows.iss`** - Inno Setup script for Windows installer
- **`create_deb.sh`** - Script to create .deb package for Linux
- **`README_PACKAGING.md`** - Detailed packaging documentation
- **`create_icons.md`** - Guide for creating application icons
- **`hooks/`** - PyInstaller hooks for moviepy and librosa

### Documentation
- **`INSTALLATION.md`** - End-user installation instructions
- **`BUILD_README.md`** - This file

## 🚀 Step-by-Step Build Process

### Step 1: Preparation

1. **Install dependencies:**
   ```bash
   pip install -r requirements.txt
   ```

2. **Create application icons** (see `build_tools/create_icons.md`):
   - `resources/icons/app_icon.ico` (Windows)
   - `resources/icons/app_icon.png` (Linux)

3. **Download FFmpeg** (optional but recommended):
   ```bash
   python build_tools/download_ffmpeg.py
   ```

4. **Run pre-build check:**
   ```bash
   python build_tools/pre_build_check.py
   ```

### Step 2: Build

#### Option A: Simple Build
```bash
python build.py --clean
```

This creates a distributable folder in `dist/EasyKaraoke/`

#### Option B: Build with Installer (Windows)
```bash
python build.py --clean --installer
```

This creates both the folder AND a Windows installer.

#### Option C: Manual PyInstaller
```bash
pyinstaller easykaraoke.spec
```

### Step 3: Create Installers

#### Windows Installer (Inno Setup)
1. Install Inno Setup from https://jrsoftware.org/isinfo.php
2. Run:
   ```bash
   python build.py --clean --installer
   ```
   OR manually:
   ```bash
   "C:\Program Files (x86)\Inno Setup 6\ISCC.exe" build_tools\installer_windows.iss
   ```

Output: `dist/EasyKaraoke_Setup_1.0.0.exe`

#### Linux Package (.deb)
1. First build with PyInstaller:
   ```bash
   python build.py --clean
   ```

2. Create .deb package:
   ```bash
   chmod +x build_tools/create_deb.sh
   ./build_tools/create_deb.sh
   ```

Output: `dist/easykaraoke_1.0.0_amd64.deb`

## 📊 Build Output

After building, you'll find:

```
dist/
├── EasyKaraoke/                      # Distributable folder
│   ├── EasyKaraoke.exe              # Main executable (Windows)
│   ├── EasyKaraoke                  # Main executable (Linux)
│   ├── resources/                   # Application resources
│   │   ├── translations/*.qm        # Compiled translations
│   │   └── styles/*.qss            # Stylesheets
│   ├── ffmpeg/                      # FFmpeg binaries (if bundled)
│   └── [various .dll/.so files]    # Dependencies
│
├── EasyKaraoke_Setup_1.0.0.exe      # Windows installer
└── easykaraoke_1.0.0_amd64.deb      # Linux package
```

## 🧪 Testing

Before distributing, test on a clean system:

### Windows Testing
1. Install on a VM or clean PC without Python
2. Test installation process
3. Test all features:
   - Load audio/video files
   - Parse and edit lyrics
   - Manual synchronization
   - Style customization
   - Video export

### Linux Testing
1. Install on a clean Ubuntu/Debian system
2. Test installation:
   ```bash
   sudo dpkg -i dist/easykaraoke_1.0.0_amd64.deb
   sudo apt-get install -f
   ```
3. Run and test all features

## 🔧 Customization

### Change Version Number
Update version in:
- `build.py` (line 45: `APP_VERSION`)
- `build_tools/installer_windows.iss` (line 10: `MyAppVersion`)
- `build_tools/create_deb.sh` (line 16: `APP_VERSION`)

### Modify Build Configuration
Edit `easykaraoke.spec`:
- Add/remove hidden imports
- Include/exclude files
- Change compression settings
- Modify executable options

### Customize Windows Installer
Edit `build_tools/installer_windows.iss`:
- Change app name/publisher
- Modify install directory
- Add/remove shortcuts
- Customize installer appearance

### Customize Linux Package
Edit `build_tools/create_deb.sh`:
- Change package metadata
- Modify dependencies
- Customize desktop entry

## 🐛 Troubleshooting

### Common Issues

#### "Module not found" during build
**Solution**: Add module to `hiddenimports` in `easykaraoke.spec`

#### Large executable size
**Solution**: Add unused modules to `excludes` in `easykaraoke.spec`

#### Missing resources in executable
**Solution**: Add files to `datas` list in `easykaraoke.spec`

#### Windows Defender blocks executable
**Solution**: Normal for unsigned executables. Consider code signing for production.

#### "VLC not found" error on Linux
**Solution**: Install VLC: `sudo apt install vlc`

### Debug Build

For debugging, build without compression:
```bash
pyinstaller easykaraoke.spec --debug=all
```

Run with console window:
```bash
# Edit easykaraoke.spec and change:
console=True  # instead of False
```

## 📋 Pre-Release Checklist

Before distributing:

- [ ] Update version numbers in all files
- [ ] Update CHANGELOG.md
- [ ] Icons created and look good
- [ ] FFmpeg bundled or documented
- [ ] Translations compiled
- [ ] Build successful on Windows
- [ ] Build successful on Linux
- [ ] Tested on clean Windows system
- [ ] Tested on clean Linux system
- [ ] All features work
- [ ] Video export works
- [ ] Installation instructions updated
- [ ] Create GitHub release
- [ ] Upload installers to release

## 📚 Additional Resources

- **Packaging Details**: See `build_tools/README_PACKAGING.md`
- **Icon Creation**: See `build_tools/create_icons.md`
- **User Installation**: See `INSTALLATION.md`
- **PyInstaller Docs**: https://pyinstaller.org/
- **Inno Setup Docs**: https://jrsoftware.org/ishelp/

## 🆘 Getting Help

If you encounter issues:

1. Check `build_tools/README_PACKAGING.md` for detailed troubleshooting
2. Run `python build_tools/pre_build_check.py` to diagnose problems
3. Check PyInstaller documentation
4. Open an issue on GitHub with:
   - Your OS and Python version
   - Complete error message
   - Output of pre_build_check.py

## 📝 Notes

- **Code Signing**: For production, consider signing executables (Windows: SignTool, Linux: GPG)
- **Auto-Updates**: Not implemented yet (future feature)
- **macOS**: Coming in future release
- **Portable Version**: The `dist/EasyKaraoke/` folder IS portable - just zip it!

---

**Happy building! 🎉**

For questions or issues, see the main README.md or open an issue on GitHub.
