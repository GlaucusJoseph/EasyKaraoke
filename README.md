# 🎤 EasyKaraoke

Software de escritorio para crear videos de karaoke con sincronización manual, efectos de texto personalizables, y preview en tiempo real.

## ✨ Características

- 🎵 Soporte para archivos de audio y video
- 📝 Editor de letras con bloques
- 🎬 Generación de videos karaoke con subtítulos ASS
- 🎚️ Reproducción en múltiples velocidades
- 🖱️ Sincronización manual de timings con timeline interactiva
- 🎨 Efectos de texto (fade, slide, highlight, colores, posiciones)
- 👁️ Preview en tiempo real antes de exportar

## 🚀 Desarrollo

### Requisitos
- Python 3.12+
- FFmpeg (opcional, se descarga automáticamente)

### Instalación desde Código
```bash
bash run.sh --setup  # Configura entorno
bash run.sh          # Ejecuta aplicación
bash run.sh --reload # Con hot reload
```

**Opciones:** `--setup`, `--shell`, `--reload`

## 📦 Instalación para Usuarios

### Windows
1. Descarga `EasyKaraoke_Setup_X.X.X.exe` desde [Releases](https://github.com/yourusername/easykaraoke/releases)
2. Ejecuta el instalador
3. FFmpeg incluido automáticamente

**Requisitos:** Windows 10+ (64-bit), 4GB RAM mínimo

**Troubleshooting:**
- "Windows protected your PC": Click "More info" → "Run anyway"
- No inicia: Instala [Visual C++ Redistributable](https://aka.ms/vs/17/release/vc_redist.x64.exe)

### Linux (Ubuntu/Debian)
```bash
sudo apt install vlc ffmpeg
sudo dpkg -i easykaraoke_X.X.X_amd64.deb
sudo apt-get install -f  # Si hay dependencias faltantes
```

**Requisitos:** Ubuntu 20.04+ / Debian 11+, 4GB RAM mínimo

**Ubicaciones:**
- Instalación: `/usr/share/easykaraoke/`
- Proyectos: `~/Documents/EasyKaraoke/`
- Config: `~/.config/easykaraoke/`

### Actualización
- **Windows:** Ejecuta el nuevo instalador (actualiza automáticamente)
- **Linux:** `sudo dpkg -i easykaraoke_X.X.X_amd64.deb`

### Desinstalación
- **Windows:** Settings → Apps → EasyKaraoke → Uninstall
- **Linux:** `sudo apt remove easykaraoke` (o `purge` para eliminar config)

## 🔨 Compilar y Empaquetar

**Objetivo:** Generar siempre un **archivo instalable** (no solo el .exe para abrir el programa).

### Build instalable (recomendado)
```bash
python build_tools/pre_build_check.py  # Verificar dependencias (opcional)
python build_tools/download_ffmpeg.py  # Una vez: FFmpeg va en el instalable
chmod +x build_installable.sh          # Solo la primera vez en Linux
./build_installable.sh
```

**Resultado:**
- **Windows** → `dist/EasyKaraoke_Setup_X.X.X.exe` (instalador)
- **Linux** → `dist/easykaraoke_X.X.X_amd64.deb`

Si ejecutas `download_ffmpeg.py` una vez, FFmpeg queda en `ffmpeg/` y todos los builds lo incluirán; el usuario final lo tendrá instalado con el programa.

### Personalización
- **Versión:** Actualizar en `build.py`, `build_tools/installer_windows.iss`, `build_tools/create_deb.sh`
- **Configuración:** Editar `easykaraoke.spec` (imports, archivos, compresión)

### Troubleshooting Build
- **"Module not found":** Agregar a `hiddenimports` en `easykaraoke.spec`
- **Ejecutable grande:** Agregar módulos no usados a `excludes` en `easykaraoke.spec`
- **Recursos faltantes:** Agregar a `datas` en `easykaraoke.spec`
- **Windows Defender bloquea:** Normal para ejecutables sin firma

## 🛠️ Stack Tecnológico

- **Python 3.12+**: Lenguaje principal
- **PyQt6**: Framework de UI
- **MoviePy**: Procesamiento de video
- **FFmpeg**: Inserción de subtítulos ASS
- **Librosa**: Análisis de audio y waveforms
- **PyQtGraph**: Visualización de waveforms
- **NumPy/SciPy**: Cálculos matemáticos

## 📖 Documentación

- **[GUIA_DESARROLLO.md](GUIA_DESARROLLO.md)**: Guía completa de desarrollo

## 📝 Licencia

MIT License — código abierto. Cualquiera puede usar, modificar y distribuir el software, también con fines comerciales. Ver [LICENSE](LICENSE).

## 💝 Donaciones

Si el proyecto te resulta útil y quieres apoyarlo, las donaciones son bienvenidas. (Enlace o método a definir.)

Para consultas sobre licencia comercial o adquisición del proyecto en el futuro: contactar al autor.

## 🤝 Contribuciones

Bienvenidas. Abre un issue o pull request.

---

**Desarrollado con ❤️ para la comunidad de karaoke**
