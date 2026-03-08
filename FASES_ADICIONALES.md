# Fases Adicionales - EasyKaraoke

---

## Tabla de contenidos

1. [Sincronización automática de letra](#1-sincronización-automática-de-letra)
2. [Fast Preview (preview rápido con subtítulos)](#2-fast-preview-preview-rápido-con-subtítulos)
3. [Soporte para build de macOS](#3-soporte-para-build-de-macos)
4. [Opciones de exportación ampliadas](#4-opciones-de-exportación-ampliadas)
5. [Plan de limpieza del proyecto](#5-plan-de-limpieza-del-proyecto)

---

## 1. Sincronización automática de letra

### Contexto

- **Motor:** Whisper (`openai-whisper`), con `word_timestamps=True`.
- **Entrada del usuario:** letra ya escrita en bloques (`LyricBlock`) + archivo de audio (recomendado: solo vocales, p. ej. desde UVR).
- **Salida:** `LyricBlock.start_time`, `end_time` y `word_timings` rellenos automáticamente.
- **El .ass no se toca a mano:** se actualiza el `LyricsModel` y el `SubtitleGenerator` existente genera el .ass.
- Whisper se eligió porque los forced aligners (aeneas, Gentle, MFA) no funcionan bien con voz cantada, y las herramientas académicas de música (lyrics-aligner, lyrics-sync) son proyectos sin mantenimiento (~50 stars, inglés-only). Whisper tiene 99+ idiomas, comunidad masiva, y es el motor del proyecto de karaoke más establecido (python-lyrics-transcriber).

### Paso a paso de desarrollo

#### Paso 1: Instalar y probar Whisper de forma aislada

- **Instalación** (en entorno virtual recomendado):
  ```bash
  pip install openai-whisper
  ```
  Con eso se instala también **PyTorch (`torch`)**, que es la dependencia necesaria: Whisper es una red neuronal y usa PyTorch para ejecutar el modelo. Sin `torch`, Whisper no puede cargar ni correr. No hace falta `pip install torch` por separado salvo que quieras una versión concreta de PyTorch (p. ej. con soporte GPU/CUDA).
- Escribir un script suelto que transcriba un audio de prueba (canción con solo vocales) usando:

```python
import whisper

model = whisper.load_model("base")  # o "small", "medium"
result = model.transcribe("audio.wav", word_timestamps=True)

for segment in result["segments"]:
    for word_info in segment["words"]:
        print(f"{word_info['word']}  {word_info['start']:.2f} - {word_info['end']:.2f}")
```

- Verificar que los timestamps por palabra son razonables con el audio de prueba.
- Probar con distintos modelos (`base`, `small`, `medium`) para evaluar precisión vs velocidad.

#### Paso 2: Crear `src/core/auto_sync.py` — lógica de transcripción

- Crear el módulo con una función principal:

```python
def sync_lyrics_to_audio(
    lyrics_model: LyricsModel,
    audio_path: str,
    language: Optional[str] = None,
    model_name: str = "base"
) -> None:
```

- Dentro: cargar modelo Whisper, transcribir con `word_timestamps=True` y `language` si se proporciona.
- Extraer la lista plana de palabras con timestamps: `List[dict]` donde cada dict tiene `word`, `start`, `end`.

#### Paso 3: Lógica de matching — asignar transcripción a bloques (Fase 1: bloques)

- Tomar los bloques del `LyricsModel` (en orden) y la lista de palabras de Whisper (en orden).
- Para cada bloque, extraer sus palabras con `block.get_words()`.
- Recorrer la lista de palabras de Whisper secuencialmente, asignando palabras al bloque actual por **orden** y opcionalmente validando con **similitud de texto** (fuzzy matching con `difflib.SequenceMatcher` o similar).
- Al terminar de asignar las palabras de un bloque, el `start_time` del bloque = `start` de la primera palabra asignada; el `end_time` = `end` de la última palabra asignada.
- Avanzar al siguiente bloque y seguir consumiendo palabras de Whisper.
- Gestionar discrepancias: si Whisper devuelve más/menos palabras que el bloque, usar heurísticas (saltar palabras extra de Whisper, dejar bloque sin asignar si no hay match).

#### Paso 4: Lógica de matching — asignar palabras dentro de cada bloque (Fase 2: palabras)

- Para cada bloque ya posicionado (con `start_time`/`end_time`), crear `WordTiming` para cada palabra:

```python
block.word_timings = [
    WordTiming(word=w["word"], start_time=w["start"], end_time=w["end"])
    for w in palabras_asignadas_al_bloque
]
```

- Si la cantidad de palabras de Whisper no coincide con `block.get_words()`, ajustar: distribuir proporcionalmente, o dejar `word_timings` vacío en ese bloque para que el usuario lo haga manualmente.
- Validar con `block.validate_word_timings()` que ya existe en el modelo.

#### Paso 5: Integrar en la UI

- En `control_panel.py` o `lyrics_editor.py`: añadir botón **"Auto-sync"**.
- Al hacer clic:
  1. Verificar que hay bloques con texto y que hay audio cargado en el proyecto.
  2. Mostrar diálogo de progreso (Whisper puede tardar).
  3. Ejecutar `sync_lyrics_to_audio()` en un **QThread** o worker para no bloquear la UI.
  4. Al terminar: actualizar `LyricsModel` en `MainWindow`, refrescar timeline y vista previa.
  5. Opcionalmente: mostrar mensaje "Sincronización completada. Puedes refinar con sincronización manual."

#### Paso 6: Preferencias

- En `preferences_dialog.py`, añadir:
  - **Idioma del audio** (combobox con idiomas soportados por Whisper, o "auto" por defecto).
  - **Modelo Whisper** (`base`, `small`, `medium`; por defecto `base` para velocidad).
- Guardar en config y leerlo en `auto_sync.py`.

#### Paso 7: Dependencias y empaquetado

- Añadir `openai-whisper` y `torch` a `requirements.txt` (o un `requirements-autosync.txt` opcional).
- Documentar la descarga de modelos Whisper (se descargan automáticamente la primera vez).
- En PyInstaller: evaluar si incluir modelos en el build o dejar que se descarguen en runtime. Documentar.

**Implementado:** `requirements.txt` incluye openai-whisper y torch; existe `requirements-autosync.txt` opcional. README documenta la descarga automática de modelos. PyInstaller: `easykaraoke.spec` tiene hiddenimports de whisper/torch; los modelos no se empaquetan y se descargan en runtime (ver README sección "Auto-sync (Whisper) y PyInstaller").

#### Paso 8: Tests

- Test unitario: dado un `LyricsModel` con bloques de texto y una lista fake de palabras con timestamps (sin llamar a Whisper), verificar que la lógica de matching asigna `start_time`/`end_time` y `word_timings` correctamente.
- Test de integración (opcional, desactivado por defecto): con audio real y modelo `tiny`, verificar que los bloques reciben tiempos en orden creciente.

---

## 2. Fast Preview (preview rápido con subtítulos)

### Contexto

- El preview actual (`PreviewGenerationWorker` en `main_window.py`) genera un `preview.mp4` completo: toma el vídeo/audio fuente, le quema los subtítulos con FFmpeg, y guarda el resultado. Esto es lento porque re-renderiza todo el vídeo cada vez que se cambia algo.
- Los subtítulos ya se renderizan vía `.ass` + FFmpeg (`use_ffmpeg_subtitles=True`). El `.ass` se genera en milisegundos con `SubtitleGenerator`.
- La idea: tener un **vídeo negro estático** (sin contenido, solo fondo negro) de la misma duración que el audio/vídeo principal. Para previsualizar, solo se regenera el `.ass` (instantáneo) y se reproduce el vídeo negro con los subtítulos superpuestos. El vídeo negro se genera **una sola vez** por proyecto.

### Paso a paso de desarrollo

#### Paso 1: Generar vídeo negro estático

- Al cargar un proyecto o archivo de media, generar (si no existe) un `fast_preview_base.mp4` en el directorio del proyecto:

```python
# Con FFmpeg: vídeo negro de duración X, resolución del proyecto, sin audio
ffmpeg -f lavfi -i color=c=black:s=1920x1080:d={duration} -f lavfi -i anullsrc=r=44100 -shortest -c:v libx264 -preset ultrafast -crf 28 -c:a aac fast_preview_base.mp4
```

- Alternativa más rápida: generar el vídeo negro con el audio del proyecto ya incluido (así el fast preview tiene sonido):

```python
ffmpeg -f lavfi -i color=c=black:s=1920x1080:d={duration} -i {audio_source} -shortest -c:v libx264 -preset ultrafast -crf 28 -c:a copy fast_preview_base.mp4
```

- Este archivo se genera una sola vez y se reutiliza. Solo se regenera si cambia el archivo de media (distinta duración).

#### Paso 2: Generar fast preview con subtítulos

- Crear función `generate_fast_preview()` (en `video_generator.py` o en un módulo aparte):
  1. Regenerar el `.ass` con `SubtitleGenerator` (milisegundos).
  2. Usar FFmpeg para superponer el `.ass` sobre `fast_preview_base.mp4`:

```python
ffmpeg -i fast_preview_base.mp4 -vf "ass=subtitles.ass" -c:v libx264 -preset ultrafast -crf 28 -c:a copy fast_preview.mp4
```

- Esto es **mucho más rápido** que el preview actual porque:
  - El vídeo base es negro (trivial de decodificar, sin movimiento).
  - `ultrafast` preset + CRF alto = encoding rápido.
  - No hay que decodificar/recodificar el vídeo fuente original (que puede ser pesado).

#### Paso 3: Integrar en la UI

- En `control_panel.py`: añadir botón **"Fast Preview"** junto al botón "Generate Preview" existente.
- Al hacer clic:
  1. Verificar que existe `fast_preview_base.mp4` (si no, generarlo primero — una sola vez).
  2. Regenerar `.ass`.
  3. Ejecutar `generate_fast_preview()` en QThread.
  4. Al terminar: cargar `fast_preview.mp4` en el `VideoPreview` widget.
- El botón "Generate Preview" existente sigue disponible para el preview completo (con vídeo fuente real).

#### Paso 4: Regeneración automática del vídeo base

- Detectar cuándo cambia el archivo de media del proyecto (distinta duración o distinto archivo).
- Si cambia: regenerar `fast_preview_base.mp4`.
- Si solo cambian los subtítulos/estilos/timings: solo regenerar el `.ass` y el fast preview (paso 2).

#### Paso 5: Optimización adicional (opcional)

- Si el fast preview aún no es lo suficientemente rápido, considerar alternativa sin generar archivo:
  - Usar `QMediaPlayer` para reproducir `fast_preview_base.mp4` y renderizar los subtítulos directamente en un QWidget usando el `.ass` parseado y un timer sincronizado con el playback.
  - Esto eliminaría completamente el paso de FFmpeg y sería instantáneo, pero es más complejo de implementar.

---

## 3. Soporte para build de macOS

### Contexto

- PyInstaller soporta bundles `.app` en macOS.
- FFmpeg: incluir binarios para macOS (arm64 y/o x86_64) equivalente a `download_ffmpeg.py` para Windows/Linux.
- Code signing y notarization son opcionales; requieren Apple Developer ID.

### Paso a paso de desarrollo

#### Paso 1: FFmpeg para macOS

- En `build_tools/download_ffmpeg.py`, añadir rama `platform.system() == "Darwin"`.
- Descargar FFmpeg estático para macOS para la arquitectura actual (`arm64` / `x86_64`).
- Colocar `ffmpeg` y `ffprobe` en `ffmpeg/` (sin `.exe`) y hacerlos ejecutables (`chmod +x`).

#### Paso 2: PyInstaller spec para macOS

- En `easykaraoke.spec`, asegurar que `datas` y `binaries` incluyan FFmpeg para macOS (rutas sin `.exe`).
- Configurar para generar bundle `.app`: `--onedir --windowed --name EasyKaraoke`.
- Verificar que el spec produce `dist/EasyKaraoke.app`.

#### Paso 3: Info.plist e icono

- Generar `Info.plist` con `CFBundleIdentifier`, `CFBundleName`, etc. (PyInstaller puede hacerlo con `--osx-bundle-identifier`).
- Proporcionar icono `.icns` y referenciarlo en el spec.

#### Paso 4: Script de build

- Crear `build_tools/build_macos.sh` que:
  1. Verifique que se ejecuta en macOS.
  2. Ejecute `python build.py`.
  3. Opcionalmente cree `.dmg` con `hdiutil`.
- Documentar requisitos: Xcode Command Line Tools, Python 3.12+.

#### Paso 5: Integrar en `build.py`

- Detectar `platform.system() == "Darwin"`:
  - Llamar a la descarga de FFmpeg para Mac.
  - No invocar Inno Setup (solo Windows).
  - Opcionalmente crear `.dmg` o indicar que se ejecute `build_macos.sh`.

#### Paso 6 (opcional): CI y code signing

- GitHub Actions: añadir job para macOS que ejecute el build y suba `.app` o `.dmg`.
- Documentar `codesign` y `xcrun notarytool` para distribución firmada.

### Decisiones pendientes

- [ ] ¿Solo `.app` o también `.dmg`?
- [ ] ¿Firma y notarización en el repo o solo documentación?

---

## 4. Opciones de exportación ampliadas

### Contexto

- Actualmente el diálogo de exportación (`ExportVideoDialog`) genera vídeo con subtítulos quemados.
- Se quiere permitir elegir combinaciones: solo vídeo, solo subtítulos, solo audio, vídeo + ASS aparte, etc.
- Clases relevantes: `ExportVideoDialog`, `VideoGenerator.generate_video`, `SubtitleGenerator.generate_ass_file`.

| Opción | Salidas |
|--------|---------|
| Solo vídeo (sin subs) | `.mp4` |
| Vídeo + subtítulos aparte | `.mp4` + `.ass` |
| Vídeo con subs + subs aparte | `.mp4` (con subs quemados) + `.ass` |
| Vídeo sin fondo | `.mp4` con fondo negro + subtítulos |
| Solo audio | `.mp3` o `.wav` |
| Solo subtítulos | `.ass` (y opcional `.srt`) |

### Paso a paso de desarrollo

#### Paso 1: Modelo de perfil de exportación

- Crear dataclass (p. ej. en `src/models/` o en el mismo módulo de exportación):

```python
@dataclass
class ExportProfile:
    include_video: bool = True
    burn_subtitles: bool = True
    export_subtitles_separately: bool = False
    export_audio_only: bool = False
    export_subtitles_only: bool = False
```

- Definir perfiles predefinidos como constantes (p. ej. `PROFILE_VIDEO_WITH_SUBS`, `PROFILE_SUBS_ONLY`, etc.).

#### Paso 2: Modificar UI de `ExportVideoDialog`

- Añadir sección "Qué exportar" con combobox o radio buttons para elegir perfil.
- Según el perfil elegido, habilitar/deshabilitar opciones (p. ej. si es "Solo subtítulos", deshabilitar opciones de vídeo).
- Ruta de salida: si se exportan varios archivos, usar mismo nombre base con extensiones distintas en la misma carpeta.

#### Paso 3: Modificar lógica de exportación

- En el worker de exportación, según el `ExportProfile`:
  - Si `export_subtitles_only`: solo llamar a `SubtitleGenerator.generate_ass_file()` y guardar.
  - Si `export_audio_only`: extraer audio con FFmpeg y guardar como `.mp3`/`.wav`.
  - Si `include_video`: llamar a `VideoGenerator.generate_video()` con/sin subtítulos según `burn_subtitles`.
  - Si `export_subtitles_separately`: además del vídeo, guardar el `.ass` aparte.
- Reutilizar los generadores existentes; no duplicar lógica.

#### Paso 4: Barra de progreso unificada

- Si se exportan varios archivos (vídeo + ASS), reflejar pasos en una sola barra de progreso.

#### Paso 5: Tests

- Verificar que "Solo subtítulos" no llame a generación de vídeo.
- Verificar que "Vídeo + ASS aparte" genere dos archivos.

### Decisiones pendientes

- [ ] Lista final de perfiles a mostrar.
- [ ] "Vídeo sin fondo": solo fondo negro vs alpha.
- [ ] Formatos de audio: solo MP3/WAV o más.

---

## 5. Plan de limpieza del proyecto

### Contexto

Candidatos de código muerto ya identificados:
- `ThemeManager.get_stylesheet_snippet(widget_type)` en `src/utils/theme.py`: definido pero no usado.
- Ruta MoviePy TextClip (`_create_text_clip_for_block`): existe como fallback pero el flujo principal usa FFmpeg (`insert_subtitles_with_ffmpeg`).
- Posibles funciones auxiliares de coordenadas en `timeline_widget.py` sin uso.
- Imports no usados en varios archivos.

### Paso a paso de desarrollo

#### Paso 1: Auditoría con herramientas estáticas

- Ejecutar `ruff check` sobre todo el proyecto.
- Corregir imports no usados y warnings de código muerto.

#### Paso 2: Buscar funciones no llamadas

- Revisar cada `def` en los módulos principales y verificar que está llamado en algún sitio.
- Foco en: `src/utils/theme.py`, `src/core/video_generator.py`, `src/ui/components/timeline_widget/`.

#### Paso 3: Decidir sobre MoviePy TextClip fallback

- Si se confirma que siempre se usa FFmpeg para subtítulos: eliminar `_create_text_clip_for_block` y la ruta de MoviePy TextClip, o marcarla como `# deprecated`.
- Si se quiere mantener fallback: documentar cuándo se usa y dejar explícito.

#### Paso 4: Eliminar `get_stylesheet_snippet`

- Si no hay planes de uso: eliminar el método de `ThemeManager`.
- Si se quiere usar: integrarlo en algún flujo de estilos dinámicos.

#### Paso 5: Revisar config y `project.json`

- Listar todos los campos de configuración y de `project.json`.
- Verificar que cada uno se lee y se usa; eliminar o documentar los que no se usen.

#### Paso 6: Limpiar código comentado

- Eliminar bloques de código comentado que ya no sean necesarios.
- Eliminar duplicación de lógica entre diálogos o componentes.

### Checklist

- [ ] `ruff check` limpio (imports, código muerto).
- [ ] `ThemeManager.get_stylesheet_snippet`: eliminado o usado.
- [ ] `video_generator`: decidir sobre fallback MoviePy.
- [ ] `timeline_widget`: eliminar helpers de coordenadas no usados.
- [ ] Campos de `config` y `project.json`: documentados o eliminados.

---

## Dependencias entre fases

- Todas las fases son **independientes** y pueden desarrollarse en paralelo.
- **Fast Preview** puede beneficiarse de tener el auto-sync listo (para probar rápidamente los resultados de sincronización), pero no depende de él.
- **Limpieza** es recomendable hacerla antes para no arrastrar código muerto a las nuevas features.

## Decisiones tomadas

- **Sync automático:** Whisper (`openai-whisper`). Whisper transcribe todo el audio en una sola pasada con timestamps por palabra → matching con bloques del usuario (por orden + similitud) → actualizar `LyricsModel` → `.ass` generado por `SubtitleGenerator` existente.
