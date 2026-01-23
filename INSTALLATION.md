# EasyKaraoke Installation Guide

This guide covers installation for end users on Windows and Linux.

## 📥 Download

Download the latest release from:
- **GitHub Releases**: https://github.com/yourusername/easykaraoke/releases
- Choose the appropriate installer for your operating system

## 💻 Windows Installation

### System Requirements
- **OS**: Windows 10 or later (64-bit)
- **RAM**: 4 GB minimum, 8 GB recommended
- **Disk Space**: 500 MB for application + space for projects
- **Optional**: FFmpeg (bundled with installer)

### Installation Steps

1. **Download the Installer**
   - Download `EasyKaraoke_Setup_1.0.0.exe` from releases

2. **Run the Installer**
   - Double-click the downloaded `.exe` file
   - If Windows Defender SmartScreen appears, click "More info" → "Run anyway"

3. **Follow Installation Wizard**
   - Choose installation directory (default: `C:\Program Files\EasyKaraoke`)
   - Select whether to create desktop shortcut
   - Click "Install"

4. **Launch EasyKaraoke**
   - From Start Menu: Search for "EasyKaraoke"
   - From Desktop: Double-click the EasyKaraoke icon (if created)

### Troubleshooting Windows

**Issue**: "Windows protected your PC" message
- **Solution**: Click "More info" → "Run anyway". This is normal for new applications without expensive code signing certificates.

**Issue**: Application won't start
- **Solution**: Install Visual C++ Redistributable from Microsoft: https://aka.ms/vs/17/release/vc_redist.x64.exe

**Issue**: Video export fails
- **Solution**: FFmpeg is bundled with the installer. If issues persist, manually download FFmpeg from https://ffmpeg.org/download.html

## 🐧 Linux Installation

### System Requirements
- **OS**: Ubuntu 20.04+, Debian 11+, or equivalent
- **Architecture**: 64-bit (amd64)
- **RAM**: 4 GB minimum, 8 GB recommended
- **Disk Space**: 500 MB for application + space for projects
- **Dependencies**: VLC, FFmpeg

### Installation Steps (Ubuntu/Debian)

1. **Download the Package**
   - Download `easykaraoke_1.0.0_amd64.deb` from releases

2. **Install Dependencies**
   ```bash
   sudo apt update
   sudo apt install vlc ffmpeg
   ```

3. **Install the Package**
   ```bash
   cd ~/Downloads
   sudo dpkg -i easykaraoke_1.0.0_amd64.deb
   sudo apt-get install -f  # Install any missing dependencies
   ```

4. **Launch EasyKaraoke**
   - From Applications Menu: Search for "EasyKaraoke"
   - From Terminal: Run `easykaraoke`

### Alternative: AppImage (Coming Soon)

AppImage provides a universal Linux binary that doesn't require installation:

1. Download `EasyKaraoke-1.0.0.AppImage`
2. Make it executable: `chmod +x EasyKaraoke-1.0.0.AppImage`
3. Run it: `./EasyKaraoke-1.0.0.AppImage`

### Troubleshooting Linux

**Issue**: `easykaraoke: command not found`
- **Solution**: Reinstall the package or add `/usr/bin` to your PATH

**Issue**: VLC not found error
- **Solution**: Install VLC: `sudo apt install vlc`

**Issue**: FFmpeg not found
- **Solution**: Install FFmpeg: `sudo apt install ffmpeg`

**Issue**: Permission denied
- **Solution**: Ensure you have write permissions in your home directory

## 🍎 macOS Installation (Coming Soon)

macOS support is planned for a future release. In the meantime, you can run EasyKaraoke from source:

1. Install Python 3.8+: `brew install python@3.11`
2. Install dependencies: `brew install ffmpeg vlc`
3. Clone the repository and run from source (see Development Guide)

## 🔧 First-Time Setup

After installation:

1. **Launch EasyKaraoke**
2. **Check FFmpeg** (Optional)
   - The app will notify you if FFmpeg is missing
   - Most installations include FFmpeg automatically

3. **Create Your First Project**
   - Click "File" → "New Project"
   - Load an audio or video file
   - Start creating karaoke videos!

## 📁 File Locations

### Windows
- **Installation**: `C:\Program Files\EasyKaraoke\`
- **Projects**: `C:\Users\YourName\Documents\EasyKaraoke\`
- **Settings**: `C:\Users\YourName\AppData\Local\EasyKaraoke\`

### Linux
- **Installation**: `/usr/share/easykaraoke/`
- **Projects**: `~/Documents/EasyKaraoke/`
- **Settings**: `~/.config/easykaraoke/`

## 🔄 Updating

### Windows
- Download and run the new installer
- It will automatically upgrade the existing installation

### Linux
- Download the new `.deb` package
- Install over the existing version: `sudo dpkg -i easykaraoke_1.x.x_amd64.deb`

## 🗑️ Uninstallation

### Windows
1. Open "Settings" → "Apps"
2. Find "EasyKaraoke" in the list
3. Click "Uninstall"

OR

1. Open "Control Panel" → "Programs and Features"
2. Find "EasyKaraoke"
3. Click "Uninstall"

### Linux
```bash
sudo apt remove easykaraoke
```

To also remove configuration files:
```bash
sudo apt purge easykaraoke
```

## 🆘 Getting Help

If you encounter issues:

1. **Check Documentation**: See the User Guide (Help → User Guide in app)
2. **Check FAQ**: https://github.com/yourusername/easykaraoke/wiki/FAQ
3. **Report Issues**: https://github.com/yourusername/easykaraoke/issues
4. **Community**: Join our Discord/Forum (link in README)

## 📋 System Compatibility

### Tested On
- ✅ Windows 10 (64-bit)
- ✅ Windows 11 (64-bit)
- ✅ Ubuntu 22.04 LTS
- ✅ Ubuntu 20.04 LTS
- ✅ Debian 11
- ✅ Linux Mint 21

### Known Issues
- Some antivirus software may flag the application (false positive)
- High DPI displays may show UI scaling issues (adjustable in settings)
- Very large video files (>4GB) may require additional RAM

## 🔐 Security

EasyKaraoke:
- Does NOT require internet connection
- Does NOT collect any user data
- Does NOT send telemetry
- Is fully open source (you can review the code)
- Requires only standard file system permissions

## 📜 License

EasyKaraoke is released under the MIT License.
See LICENSE file for details.

---

**Enjoy creating karaoke videos! 🎤🎵**
