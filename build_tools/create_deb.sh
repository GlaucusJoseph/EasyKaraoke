#!/bin/bash
# Script to create a .deb package for EasyKaraoke on Linux
#
# This script creates a Debian package that can be installed on
# Ubuntu, Debian, and other Debian-based Linux distributions.
#
# Usage:
#   ./build_tools/create_deb.sh
#
# Requirements:
#   - Build completed with PyInstaller (dist/EasyKaraoke/ exists)
#   - dpkg-deb installed (usually pre-installed on Debian/Ubuntu)

set -e  # Exit on error

# Configuration
APP_NAME="easykaraoke"
APP_VERSION="1.0.0"
# GitHub noreply address: valid for Debian, receives no mail, exposes no personal email.
MAINTAINER="Joseph Ortega (GlaucusJoseph) <22871110+GlaucusJoseph@users.noreply.github.com>"
DESCRIPTION="Easy-to-use karaoke video creator with automatic synchronization"
HOMEPAGE="https://github.com/yourusername/easykaraoke"

# Colors for output
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
BLUE='\033[0;34m'
NC='\033[0m' # No Color

echo -e "${BLUE}========================================${NC}"
echo -e "${BLUE}    EasyKaraoke .deb Package Creator   ${NC}"
echo -e "${BLUE}========================================${NC}\n"

# Check if dist/EasyKaraoke exists
if [ ! -d "dist/EasyKaraoke" ]; then
    echo -e "${RED}Error: dist/EasyKaraoke directory not found${NC}"
    echo -e "${YELLOW}Run 'python build.py' first to build the application${NC}"
    exit 1
fi

# Create package directory structure
PKG_DIR="${APP_NAME}_${APP_VERSION}"
echo -e "${GREEN}Creating package directory: ${PKG_DIR}${NC}"
rm -rf "$PKG_DIR"
mkdir -p "$PKG_DIR/DEBIAN"
mkdir -p "$PKG_DIR/usr/bin"
mkdir -p "$PKG_DIR/usr/share/applications"
mkdir -p "$PKG_DIR/usr/share/pixmaps"
mkdir -p "$PKG_DIR/usr/share/${APP_NAME}"
mkdir -p "$PKG_DIR/usr/share/doc/${APP_NAME}"

# Create DEBIAN/control file
echo -e "${GREEN}Creating control file${NC}"
cat > "$PKG_DIR/DEBIAN/control" << EOF
Package: ${APP_NAME}
Version: ${APP_VERSION}
Section: multimedia
Priority: optional
Architecture: amd64
Depends: libc6, libvlc5 | vlc
Maintainer: ${MAINTAINER}
Description: ${DESCRIPTION}
 EasyKaraoke is a desktop application for creating karaoke videos.
 It provides automatic synchronization of lyrics with audio/video,
 customizable text styles, and professional video export.
 .
 Features:
  - Automatic lyric synchronization
  - Manual timing adjustment
  - Customizable text styles and effects
  - Support for multiple audio/video formats
  - Professional karaoke video export
Homepage: ${HOMEPAGE}
EOF

# Create postinst script (runs after installation)
echo -e "${GREEN}Creating postinst script${NC}"
cat > "$PKG_DIR/DEBIAN/postinst" << 'EOF'
#!/bin/bash
set -e

# Update desktop database
if command -v update-desktop-database &> /dev/null; then
    update-desktop-database -q
fi

# Update icon cache
if command -v gtk-update-icon-cache &> /dev/null; then
    gtk-update-icon-cache -q /usr/share/pixmaps 2>/dev/null || true
fi

echo "EasyKaraoke installed successfully!"
echo "Run 'easykaraoke' from the terminal or find it in your applications menu."
exit 0
EOF
chmod 755 "$PKG_DIR/DEBIAN/postinst"

# Create prerm script (runs before uninstallation)
echo -e "${GREEN}Creating prerm script${NC}"
cat > "$PKG_DIR/DEBIAN/prerm" << 'EOF'
#!/bin/bash
set -e
exit 0
EOF
chmod 755 "$PKG_DIR/DEBIAN/prerm"

# Copy application files
echo -e "${GREEN}Copying application files${NC}"
cp -r dist/EasyKaraoke/* "$PKG_DIR/usr/share/${APP_NAME}/"

# Create launcher script
echo -e "${GREEN}Creating launcher script${NC}"
cat > "$PKG_DIR/usr/bin/${APP_NAME}" << EOF
#!/bin/bash
# Launcher script for EasyKaraoke

# Set library path for VLC and other dependencies
export LD_LIBRARY_PATH="/usr/share/${APP_NAME}:\$LD_LIBRARY_PATH"

# Run the application
cd "/usr/share/${APP_NAME}"
exec "./EasyKaraoke" "\$@"
EOF
chmod 755 "$PKG_DIR/usr/bin/${APP_NAME}"

# Create desktop entry
echo -e "${GREEN}Creating desktop entry${NC}"
cat > "$PKG_DIR/usr/share/applications/${APP_NAME}.desktop" << EOF
[Desktop Entry]
Version=1.0
Type=Application
Name=EasyKaraoke
Comment=Create karaoke videos with automatic synchronization
Exec=${APP_NAME}
Icon=${APP_NAME}
Terminal=false
Categories=AudioVideo;Audio;Video;
Keywords=karaoke;lyrics;synchronization;video;audio;
EOF

# Copy icon (if exists)
if [ -f "resources/icons/app_icon.png" ]; then
    echo -e "${GREEN}Copying application icon${NC}"
    cp resources/icons/app_icon.png "$PKG_DIR/usr/share/pixmaps/${APP_NAME}.png"
else
    echo -e "${YELLOW}Warning: No icon found at resources/icons/app_icon.png${NC}"
fi

# Copy documentation
echo -e "${GREEN}Copying documentation${NC}"
if [ -f "README.md" ]; then
    cp README.md "$PKG_DIR/usr/share/doc/${APP_NAME}/"
fi
if [ -f "LICENSE" ]; then
    cp LICENSE "$PKG_DIR/usr/share/doc/${APP_NAME}/"
fi

# Create copyright file
cat > "$PKG_DIR/usr/share/doc/${APP_NAME}/copyright" << EOF
Format: https://www.debian.org/doc/packaging-manuals/copyright-format/1.0/
Upstream-Name: ${APP_NAME}
Source: ${HOMEPAGE}

Files: *
Copyright: 2026 Joseph Ortega (GlaucusJoseph)
License: GPL-3+
 This program is free software: you can redistribute it and/or modify
 it under the terms of the GNU General Public License as published by
 the Free Software Foundation, either version 3 of the License, or
 (at your option) any later version.
 .
 This program is distributed in the hope that it will be useful,
 but WITHOUT ANY WARRANTY; without even the implied warranty of
 MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
 GNU General Public License for more details.
 .
 On Debian systems, the complete text of the GNU General Public
 License version 3 can be found in "/usr/share/common-licenses/GPL-3".
EOF

# Build the package
echo -e "${GREEN}Building .deb package${NC}"
dpkg-deb --build "$PKG_DIR"

# Move package to dist directory
mkdir -p dist
mv "${PKG_DIR}.deb" "dist/${APP_NAME}_${APP_VERSION}_amd64.deb"

# Cleanup
echo -e "${GREEN}Cleaning up${NC}"
rm -rf "$PKG_DIR"

echo -e "\n${GREEN}========================================${NC}"
echo -e "${GREEN}✓ Package created successfully!${NC}"
echo -e "${GREEN}========================================${NC}"
echo -e "\nPackage location: ${BLUE}dist/${APP_NAME}_${APP_VERSION}_amd64.deb${NC}"
echo -e "\nInstall with:"
echo -e "  ${YELLOW}sudo dpkg -i dist/${APP_NAME}_${APP_VERSION}_amd64.deb${NC}"
echo -e "  ${YELLOW}sudo apt-get install -f${NC}  # Install dependencies if needed"
echo -e "\nUninstall with:"
echo -e "  ${YELLOW}sudo apt-get remove ${APP_NAME}${NC}\n"
