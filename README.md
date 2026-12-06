# 🎤 EasyKaraoke

[![CI](https://github.com/GlaucusJoseph/EasyKaraoke/actions/workflows/ci.yml/badge.svg)](https://github.com/GlaucusJoseph/EasyKaraoke/actions/workflows/ci.yml)

Software de escritorio para crear videos de karaoke con sincronización manual, efectos de texto personalizables, y preview en tiempo real.

## ✨ Características

- 🎵 Soporte para archivos de audio y video
- 📝 Editor de letras con bloques
- 🎬 Generación de videos karaoke con subtítulos ASS
- 📦 Export ampliado: vídeo MP4, subtítulos ASS o solo audio (M4A), con perfiles de calidad
- 🎚️ Reproducción en múltiples velocidades
- 🖱️ Sincronización unificada en el timeline principal: colocar, arrastrar, redimensionar y deshacer
- 🕒 `PlaybackCoordinator` mantiene un solo reloj compartido por preview, timeline y edición de palabras
- ✍️ Panel no modal para sincronizar palabras de cada frase
- 🤖 **Auto-sync (Karaoke híbrido)**: alinea **tu letra** al audio palabra y sílaba, sin anclas, y marca lo dudoso (no inventa texto)
- 🎨 Efectos de texto (fade, slide, highlight, colores, posiciones)
- 👁️ Preview en vivo con **ASS soft-subs** (libass; mismo archivo que el export). Si libass no está disponible, overlay aproximado + opción Generate Preview. El MP4 quemado sigue siendo opcional.

## 🚀 Desarrollo

### Requisitos
- Python 3.13+
- FFmpeg (opcional, se descarga automáticamente)
- **Auto-sync:** `whisperx==3.8.6` y `torch` (en `requirements.txt`). Camino: **letra del usuario = verdad de texto**; ASR solo aporta intervalos de voz; el alineador CTC fija tiempos.
  - **Motores de alineación:**
    - `karaoke` / Karaoke híbrido (**predeterminado**): tres opiniones CTC sobre la canción entera, sin anclas — modelo de karaoke japonés en romaji ([NextFire MMS-300m](https://huggingface.co/NextFire/mms-300m-ForcedAligner-karaoke-ja-Latn)) sobre la mezcla y sobre la voz, y un modelo de kana japonés sobre la voz. Las palabras en que no hay mayoría quedan marcadas como dudosas (**F8** salta a la siguiente; "Aceptar palabra" la confirma). Sílabas `\kf` por mora, finales legato y notas sostenidas según la actividad vocal. Si no hay stem de voz, lo separa de la mezcla (`audio-separator`, MelBand-Roformer) y lo guarda en `files-used/autosync_stems`. Anclas manuales opcionales: congelan su frase y el resto se realinea respetándolas. Benchmark y detalles: [PLAN_AUTO_SYNC_HIBRIDO.md](docs/procesos/PLAN_AUTO_SYNC_HIBRIDO.md). Recomendado torch con CUDA.
    - `phoneme_ipa` / fonemas IPA (reserva): alineador acústico wav2vec2-espeak con 392 clases fonéticas IPA, G2P real (`phonemizer` + binario de sistema `espeak-ng`) y silabificación real para tags `\kf` de karaoke en ASS. Exige stem de voz aislado (`StemRole.VOCALS`) y ofrece la mayor velocidad y precisión fonética. En Windows requiere instalar eSpeak-NG (ej. `winget install eSpeak-NG.eSpeak-NG`). Permitido para uso personal no distribuido (GPL-3.0-or-later).
    - `grapheme` (estándar / reserva para mezclas): alineador clásico wav2vec2 CTC. Robusto en mezclas de audio generales sin stem de voz separado. En este motor, `auto` equivale a Español.
    - `mms_fa` / fonético (reserva multilingüe): alineador multilingüe MMS con detección automática de escritura (romaji latino, kana, etc.) por sonido sin forzar español. Conservado como alternativa de reserva.
  - **Cambio de motor y reversibilidad:** Seleccionable en tiempo de ejecución desde **Menú → Preferencias → Motor de alineación**, permitiendo alternar o volver atrás en cualquier momento sin alterar datos ni archivos de proyecto. Si se solicita sincronización con `phoneme_ipa` sin stem de voz, la aplicación avisa interactivamente ofreciendo continuar con `grapheme`.
  - **Pistas de audio y stems:** Se admiten pistas de mezcla, voz (`vocals`) y música (`music`), priorizando la pista de vocales si su coherencia temporal (duración y desfase) es válida respecto al reloj de la mezcla. Opcional: anclas dura (1ª y última frase) y detección de actividad vocal como prior. Modos de calidad (`fast` / `balanced` / `max`). El report expone confianza CTC y diagnóstico completo.

### Instalación desde Código
```bash
bash run.sh --setup  # Configura entorno
bash run.sh          # Ejecuta aplicación
bash run.sh --reload # Con hot reload
```

**Opciones:** `--setup`, `--shell`, `--reload`

**Tests:** `bash test.sh` (pytest). CI (GitHub Actions) corre `ruff` + pytest; `tests/ci_known_failures.txt` puede deselectar fallos temporales si hace falta.

**Procesos / revisiones:** [docs/procesos/](docs/procesos/) — [finalizados](docs/procesos/finalizados/) (ningún plan operativo abierto).

**Archivos de dependencias**
| Archivo | Uso |
|---------|-----|
| `requirements.txt` | Desarrollo normal (lista canónica, sin pines rígidos) |
| `requirements-lock.txt` | Entorno reproducible / CI (`pip install -r requirements-lock.txt`) |

Qt del proyecto: **PyQt6 únicamente** (no PySide6). `vosk` no se usa.

### Traducciones

Los textos del código se escriben **en inglés** y el resto de idiomas son catálogos de Qt en `resources/translations/` (`easykaraoke_<código>.ts` → `.qm`). El idioma se cambia en Preferencias sin reiniciar.

- **Interfaz:** todo texto visible pasa por `self.tr("...")` (o `QCoreApplication.translate("Contexto", "...")` fuera de un widget, y en mixins). Los textos que cambian según el estado se reconstruyen desde ese estado en el `changeEvent` de `LanguageChange`, nunca comparando el texto que se muestra.
- **Errores del núcleo** (`src/core`, sin Qt): se lanzan con una plantilla `QT_TRANSLATE_NOOP("CoreErrors", "... {param}")` y parámetros con nombre (ver `src/core/user_errors.py`). La interfaz los traduce al mostrarlos.
- **Actualizar catálogos** después de cambiar textos:
  ```bash
  venv/Scripts/pylupdate6 src --no-obsolete --ts resources/translations/easykaraoke_es.ts
  venv/Scripts/pylupdate6 src --no-obsolete --ts resources/translations/easykaraoke_en.ts
  venv/Scripts/python compile_translations.py
  ```
  Luego traduce las entradas nuevas (Qt Linguist o editando el `.ts`). `tests/test_i18n_coverage.py` falla si falta alguna o si un texto no se puede traducir.
- **Agregar un idioma:** crea `easykaraoke_<código>.ts` con `pylupdate6`, tradúcelo (incluida la entrada `LanguageName` → nombre del idioma en ese idioma, p. ej. "Français") y compílalo. Aparece solo en Preferencias.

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
chmod +x publish.sh                    # Solo la primera vez en Linux
./publish.sh
```

**Resultado:**
- **Windows** → `dist/EasyKaraoke_Setup_X.X.X.exe` (instalador)
- **Linux** → `dist/easykaraoke_X.X.X_amd64.deb`

Si ejecutas `download_ffmpeg.py` una vez, FFmpeg queda en `ffmpeg/` y todos los builds lo incluirán; el usuario final lo tendrá instalado con el programa.

### Personalización
- **Versión:** Actualizar en `build.py`, `build_tools/installer_windows.iss`, `build_tools/create_deb.sh`
- **Configuración:** Editar `easykaraoke.spec` (imports, archivos, compresión)

### Auto-sync (WhisperX) y PyInstaller
- **Librerías:** `whisperx` y `torch` vía `hiddenimports` en `easykaraoke.spec`.
- **Modelos de alineación (wav2vec2 por idioma):** No se empaquetan. Se **descargan en runtime** la primera vez (caché torch hub, p. ej. `~/.cache/torch/hub/checkpoints/`). El instalable no incluye pesos grandes.
- **Nota de tamaño:** WhisperX arrastra un árbol pesado (torchaudio, transformers, …). CI usa `requirements-lock.txt` **sin** pinear whisperx (los tests mockean Auto-sync). Instala `requirements.txt` para usar Auto-sync en local/build (`whisperx==3.8.6`).
- **Audio:** preferí pista de **vocales** si el proyecto la tiene y el desfase es fiable; si no, archivo principal (reloj de la mezcla). La letra del usuario es la verdad de texto. Camino feliz = CTC global + anclas; ventanas = degradación marcada.
### Preview ASS en vivo y PyInstaller
- **Preview oficial:** soft-subs ASS (libass) regenerados al editar — mismo archivo conceptual que el export. **Generate Preview** (MP4 quemado) es opcional.
- **Nativos:** `libasslite` + `libasslite_bundle` se empaquetan con `collect_all` en `easykaraoke.spec` (~+5 MiB DLLs). Si faltan en runtime, la UI degrada a overlay aproximado + aviso (sin crash).
- **Licencias de terceros:** ver [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).
- Detalle de desarrollo: [docs/procesos/ASS_LIVE_DEV.md](docs/procesos/ASS_LIVE_DEV.md).

### Troubleshooting Build
- **"Module not found":** Agregar a `hiddenimports` en `easykaraoke.spec`
- **Ejecutable grande:** Agregar módulos no usados a `excludes` en `easykaraoke.spec`
- **Recursos faltantes:** Agregar a `datas` en `easykaraoke.spec`
- **Windows Defender bloquea:** Normal para ejecutables sin firma

## 🛠️ Stack Tecnológico

- **Python 3.13+**: Lenguaje principal
- **PyQt6**: Framework de UI
- **MoviePy**: Probes de duración / pista de vídeo (helpers de media; no path de encode)
- **Libass (libasslite)**: Preview oficial = soft-subs ASS en vivo (mismo ASS que export)
- **FFmpeg**: Export / Generate Preview opcional (escala/color + burn ASS)
- **Librosa**: Análisis de audio y waveforms
- **PyQtGraph**: Visualización de waveforms
- **NumPy/SciPy**: Cálculos matemáticos
- **WhisperX + PyTorch**: Auto-sync (speech-timeline + forced alignment de tu letra)

## 📖 Documentación

- **[GUIA_DESARROLLO.md](GUIA_DESARROLLO.md)**: Guía completa de desarrollo

## 📝 Licencia

Copyright (C) 2026 Joseph Ortega (GlaucusJoseph)

EasyKaraoke es software libre: puedes redistribuirlo y/o modificarlo bajo los términos de la **GNU General Public License** publicada por la Free Software Foundation, versión 3 o (a tu elección) cualquier versión posterior (**GPL-3.0-or-later**). Ver [LICENSE](LICENSE).

En la práctica: cualquiera puede usarlo (también con fines comerciales), modificarlo y redistribuirlo, pero quien distribuya el programa o una versión modificada debe entregar también su código fuente bajo la misma licencia.

Se distribuye SIN NINGUNA GARANTÍA; ni siquiera la garantía implícita de COMERCIABILIDAD o IDONEIDAD PARA UN PROPÓSITO PARTICULAR.

Avisos de bibliotecas nativas del preview ASS (libass y deps): [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).

## 💝 Donaciones

Si el proyecto te resulta útil y quieres apoyarlo, las donaciones son bienvenidas. (Enlace o método a definir.)

Para consultas sobre licencia comercial o adquisición del proyecto en el futuro: contactar al autor.

## 🤝 Contribuciones

Bienvenidas. Abre un issue o pull request.

---

**Desarrollado con ❤️ para la comunidad de karaoke**
