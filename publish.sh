#!/usr/bin/env bash
# =============================================================================
# Build INSTALABLE only — Windows: .exe installer | Linux: .deb package
# =============================================================================
# Genera SIEMPRE un archivo instalable (no solo el .exe que abre el programa).
# El resultado depende de DÓNDE ejecutes el script:
#   - En WINDOWS → dist/EasyKaraoke_Setup_*.exe (requiere Inno Setup 6)
#   - En LINUX   → dist/easykaraoke_*_amd64.deb
# No se generan los dos a la vez: el .exe solo en Windows, el .deb solo en Linux.
#
# Uso:
#   chmod +x build_installable.sh   # solo la primera vez en Linux
#   ./build_installable.sh
#
# Requisitos:
#   - pip install -r requirements.txt
#   - (Recomendado) python build_tools/download_ffmpeg.py  → FFmpeg va en el instalable
#   - Windows: Inno Setup 6 instalado
#   - Linux: dpkg-deb (suele venir en Debian/Ubuntu)
# =============================================================================

set -e

cd "$(dirname "$0")"

case "$(uname -s)" in
  Linux*)
    echo ">>> Build instalable para Linux (.deb)"
    python3 build.py --clean
    chmod +x build_tools/create_deb.sh
    ./build_tools/create_deb.sh
    echo ""
    echo ">>> Listo: dist/easykaraoke_*.deb"
    ;;
  MINGW*|MSYS*|CYGWIN*)
    echo ">>> Build instalable para Windows (.exe instalador)"
    echo "    (Requiere Inno Setup 6: https://jrsoftware.org/isinfo.php)"
    python build.py --clean --installer
    if [ -n "$(ls dist/EasyKaraoke_Setup_*.exe 2>/dev/null)" ]; then
      echo ""
      echo ">>> Listo: dist/EasyKaraoke_Setup_*.exe"
    fi
    ;;
  *)
    echo "Plataforma no soportada: $(uname -s). Usa Windows (Git Bash) o Linux."
    exit 1
    ;;
esac
