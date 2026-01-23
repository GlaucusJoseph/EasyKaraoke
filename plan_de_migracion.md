# Plan de Migración: MoviePy → PySide6 + QOpenGLWidget + FFmpeg

## Decisión Arquitectónica

**Stack Tecnológico Decidido:**
- **PySide6** (Qt for Python): Framework de UI
- **QOpenGLWidget**: Preview acelerado por GPU
- **FFmpeg**: Export final rápido y preciso

**Decisión Fundamental:** Todos los sistemas de preview y generación de video serán **reconstruidos completamente** usando este stack. No se trata de una migración incremental, sino de una **reimplementación total** de los componentes afectados para garantizar compatibilidad visual exacta entre preview y render final.

---

## Resumen Ejecutivo

Este documento describe el plan de migración para eliminar la dependencia de **MoviePy** y reemplazar **completamente** los sistemas de preview y generación de video con una solución basada en:

- **PySide6** (Qt for Python): Framework de UI, reemplazando PyQt6
- **QOpenGLWidget**: Preview acelerado por GPU con renderizado OpenGL
- **FFmpeg**: Export final rápido y preciso usando filtros nativos

Esta migración garantizará que el preview y el render final usen **exactamente el mismo motor de renderizado** (OpenGL + FreeType), eliminando las incompatibilidades que existían entre MoviePy y QPainter, y asegurando que lo que el usuario ve en el preview es **exactamente** lo que obtendrá en el video final.

---

## Objetivos

1. **Eliminar completamente MoviePy** del proyecto
2. **Migrar de PyQt6 a PySide6** (mismo API, licencia LGPL más permisiva)
3. **Implementar preview usando QOpenGLWidget** para renderizado OpenGL
4. **Implementar generación de video usando FFmpeg directamente** (sin wrappers)
5. **Garantizar compatibilidad visual** entre preview y render final
6. **Mantener todas las funcionalidades existentes** (efectos, estilos, posicionamiento)

---

## Estado Actual

### Dependencias Actuales

- **PyQt6**: Framework de UI
- **MoviePy**: Generación de video y algunas utilidades
- **FFmpeg**: Usado internamente por MoviePy
- **librosa**: Análisis de audio
- **PyQtGraph**: Visualización de waveforms

### Uso Actual de MoviePy

MoviePy se utiliza actualmente en:

1. **`src/core/video_generator.py`**:
   - `TextClip`: Creación de clips de texto con estilos
   - `CompositeVideoClip`: Combinación de video base + overlays de texto
   - `VideoFileClip`: Carga de video base
   - `AudioFileClip`: Manejo de audio
   - `ColorClip`: Fondos de color (si aplica)
   - Efectos: `fadein()`, `fadeout()`, animaciones de posición

2. **`src/ui/components/video_preview/video_preview.py`**:
   - `VideoFileClip`: Detección de tipo de media (video vs audio)
   - `VideoFileClip.duration`: Obtención de duración
   - `TextClip`: Cálculo de tamaño de texto (para posicionamiento preciso)
   - `VideoFileClip.size`: Resolución de video

3. **`src/ui/components/control_panel/control_panel.py`**:
   - `VideoFileClip.duration`: Obtención de duración de archivos

### Funcionalidades que Dependen de MoviePy

- ✅ Generación de video final con overlays de texto
- ✅ Aplicación de estilos (color, fuente, tamaño, posición)
- ✅ Efectos visuales (fade in/out, slide, highlight)
- ✅ Detección de tipo de media
- ✅ Obtención de duración de archivos
- ✅ Cálculo de tamaño de texto para posicionamiento

---

## Arquitectura Propuesta

### Stack Tecnológico Decidido

**Tecnologías Core:**
- **PySide6** (Qt for Python): Framework completo de UI
- **QOpenGLWidget**: Widget Qt para renderizado OpenGL acelerado por GPU
- **FFmpeg**: Motor de procesamiento de video para export final

```
┌─────────────────────────────────────────────────────────┐
│                    EasyKaraoke App                       │
│              (PySide6 - Qt for Python)                   │
├─────────────────────────────────────────────────────────┤
│  PREVIEW: QOpenGLWidget                                  │
│  ├── Renderizado OpenGL acelerado por GPU                │
│  ├── FreeType para renderizado de texto                  │
│  ├── Shaders GLSL para efectos                          │
│  └── Frame Buffer Objects (FBO)                         │
├─────────────────────────────────────────────────────────┤
│  EXPORT: FFmpeg                                          │
│  ├── Renderizado frame por frame con OpenGL             │
│  ├── Combinación con video/audio base                    │
│  ├── Encoding optimizado (libx264, aac)                 │
│  └── Filtros nativos para composición                   │
└─────────────────────────────────────────────────────────┘
```

### Componentes a Reconstruir

**IMPORTANTE:** Todos estos componentes serán **reconstruidos completamente** desde cero usando el nuevo stack.

1. **OpenGL Renderer** (`src/core/opengl_renderer.py`):
   - **NUEVO**: Renderizado de texto usando OpenGL + FreeType
   - **NUEVO**: Aplicación de efectos (fade, slide, highlight) con shaders
   - **NUEVO**: Renderizado a texturas/FBOs para composición
   - **REEMPLAZA**: Lógica de renderizado de MoviePy y QPainter

2. **FFmpeg Video Generator** (`src/core/ffmpeg_video_generator.py`):
   - **NUEVO**: Generación de video usando FFmpeg directamente
   - **NUEVO**: Renderizado frame por frame con OpenGL (mismo motor que preview)
   - **NUEVO**: Combinación con FFmpeg para encoding final
   - **REEMPLAZA**: `video_generator.py` que usaba MoviePy

3. **OpenGL Preview Widget** (`src/ui/components/video_preview/opengl_preview.py`):
   - **NUEVO**: Widget QOpenGLWidget para preview en tiempo real
   - **NUEVO**: Usa el mismo OpenGL Renderer que el generador
   - **REEMPLAZA**: Sistema de preview actual basado en QPainter/QGraphics

4. **Media Utilities** (`src/utils/media_utils.py`):
   - **NUEVO**: Detección de tipo de media usando FFprobe
   - **NUEVO**: Obtención de duración y metadatos con FFprobe
   - **REEMPLAZA**: Funciones que usaban MoviePy para detección de media

### Principio de Compatibilidad Visual

**Garantía Fundamental:** Tanto el preview (QOpenGLWidget) como el export (FFmpeg con frames OpenGL) usan **exactamente el mismo motor de renderizado**:
- Mismo FreeType para renderizado de texto
- Mismas métricas de fuentes
- Mismos cálculos de posición
- Mismos efectos y shaders

Esto elimina completamente las incompatibilidades visuales que existían entre MoviePy y QPainter.

---

## Fases de Migración

### Fase 1: Preparación y Setup (1-2 días)

#### 1.1 Actualizar Dependencias

**Tareas:**
- [ ] Crear branch de migración: `git checkout -b migration/moviepy-to-opengl-ffmpeg`
- [ ] Actualizar `requirements.txt`:
  ```txt
  # Reemplazar PyQt6 con PySide6
  PySide6>=6.6.0

  # Agregar dependencias OpenGL
  PyOpenGL>=3.1.6
  PyOpenGL-accelerate>=3.1.6

  # Agregar bindings FFmpeg
  ffmpeg-python>=0.2.0  # Para scripting, opcional

  # Mantener existentes
  librosa
  numpy
  scipy
  # ... resto de dependencias
  ```
- [ ] Eliminar `moviepy` de `requirements.txt`
- [ ] Actualizar `build.py` y `easykaraoke.spec` para PySide6
- [ ] Verificar que FFmpeg esté disponible en el sistema

**Archivos a modificar:**
- `requirements.txt`
- `build.py`
- `easykaraoke.spec`
- `build_tools/pre_build_check.py`

#### 1.2 Crear Estructura de Módulos

**Tareas:**
- [ ] Crear `src/core/opengl_renderer.py` (clase base para renderizado OpenGL)
- [ ] Crear `src/core/ffmpeg_video_generator.py` (generador de video con FFmpeg)
- [ ] Crear `src/utils/media_utils.py` (utilidades de media usando FFprobe)
- [ ] Crear `src/ui/components/video_preview/opengl_preview.py` (widget OpenGL para preview)

**Estructura:**
```
src/
├── core/
│   ├── opengl_renderer.py          # Nuevo
│   ├── ffmpeg_video_generator.py    # Nuevo
│   └── video_generator.py           # Deprecar (mantener temporalmente)
├── utils/
│   └── media_utils.py               # Nuevo
└── ui/
    └── components/
        └── video_preview/
            ├── opengl_preview.py    # Nuevo
            └── video_preview.py     # Modificar
```

---

### Fase 2: Migración de PyQt6 a PySide6 (2-3 días)

#### 2.1 Reemplazar Imports

**Tareas:**
- [ ] Buscar y reemplazar todos los imports de PyQt6:
  ```python
  # Antes
  from PyQt6.QtCore import ...
  from PyQt6.QtGui import ...
  from PyQt6.QtWidgets import ...

  # Después
  from PySide6.QtCore import ...
  from PySide6.QtGui import ...
  from PySide6.QtWidgets import ...
  ```
- [ ] Reemplazar `pyqtSignal` con `Signal`
- [ ] Reemplazar `pyqtSlot` con `Slot` (si se usa)
- [ ] Actualizar referencias en documentación

**Script de migración:**
```bash
# Buscar archivos a migrar
find src/ -name "*.py" -exec grep -l "PyQt6" {} \;

# Reemplazar (usar con cuidado, revisar manualmente)
find src/ -name "*.py" -exec sed -i 's/PyQt6/PySide6/g' {} \;
find src/ -name "*.py" -exec sed -i 's/pyqtSignal/Signal/g' {} \;
find src/ -name "*.py" -exec sed -i 's/pyqtSlot/Slot/g' {} \;
```

**Archivos afectados:**
- `src/main.py`
- `src/ui/main_window.py`
- `src/ui/components/**/*.py`
- `src/ui/dialogs/*.py`
- `src/utils/translator.py`
- `src/core/project_manager.py`
- Todos los archivos que usen PyQt6

#### 2.2 Verificar Compatibilidad

**Tareas:**
- [ ] Ejecutar tests existentes
- [ ] Verificar que la UI funcione correctamente
- [ ] Probar todas las funcionalidades básicas
- [ ] Corregir cualquier incompatibilidad encontrada

---

### Fase 3: Implementar Utilidades de Media con FFprobe (1-2 días)

#### 3.1 Crear `src/utils/media_utils.py`

**Funcionalidades:**
- Detección de tipo de media (video vs audio)
- Obtención de duración
- Obtención de resolución de video
- Obtención de metadatos (codec, bitrate, etc.)

**Implementación:**
```python
import subprocess
import json
from pathlib import Path
from typing import Optional, Tuple

def get_media_info(file_path: str) -> dict:
    """Obtener información completa del archivo usando FFprobe."""
    cmd = [
        'ffprobe',
        '-v', 'quiet',
        '-print_format', 'json',
        '-show_format',
        '-show_streams',
        file_path
    ]
    result = subprocess.run(cmd, capture_output=True, text=True)
    return json.loads(result.stdout)

def is_video_file(file_path: str) -> bool:
    """Detectar si el archivo es video."""
    info = get_media_info(file_path)
    for stream in info.get('streams', []):
        if stream.get('codec_type') == 'video':
            return True
    return False

def get_duration(file_path: str) -> float:
    """Obtener duración en segundos."""
    info = get_media_info(file_path)
    duration = info.get('format', {}).get('duration')
    return float(duration) if duration else 0.0

def get_video_resolution(file_path: str) -> Optional[Tuple[int, int]]:
    """Obtener resolución del video (width, height)."""
    info = get_media_info(file_path)
    for stream in info.get('streams', []):
        if stream.get('codec_type') == 'video':
            width = stream.get('width')
            height = stream.get('height')
            if width and height:
                return (int(width), int(height))
    return None
```

#### 3.2 Reemplazar Uso de MoviePy en Utilidades

**Tareas:**
- [ ] Actualizar `src/ui/components/video_preview/video_preview.py`:
  - Reemplazar `VideoFileClip` para detección de tipo
  - Reemplazar `VideoFileClip.duration` con `get_duration()`
  - Reemplazar `VideoFileClip.size` con `get_video_resolution()`
- [ ] Actualizar `src/ui/components/control_panel/control_panel.py`:
  - Reemplazar uso de `VideoFileClip.duration`

**Archivos a modificar:**
- `src/ui/components/video_preview/video_preview.py` (método `_detect_media_type`)
- `src/ui/components/control_panel/control_panel.py` (método `_get_file_duration`)

---

### Fase 4: Implementar Renderer OpenGL (3-5 días)

#### 4.1 Crear `src/core/opengl_renderer.py`

**Responsabilidades:**
- Inicialización de contexto OpenGL
- Renderizado de texto con FreeType
- Aplicación de estilos (color, fuente, tamaño, stroke)
- Aplicación de efectos (fade, slide, highlight)
- Renderizado a texturas/FBOs para composición

**Estructura de la clase:**
```python
class OpenGLTextRenderer:
    """Renderer OpenGL para texto con estilos."""

    def __init__(self, width: int, height: int):
        """Inicializar renderer con resolución."""
        pass

    def render_text(
        self,
        text: str,
        font_family: str,
        font_size: int,
        color: Tuple[int, int, int],
        position: Tuple[int, int],
        stroke_color: Tuple[int, int, int] = (0, 0, 0),
        stroke_width: int = 2,
        effects: dict = None
    ) -> np.ndarray:
        """Renderizar texto a array numpy (RGBA)."""
        pass

    def apply_fade_effect(self, frame: np.ndarray, progress: float) -> np.ndarray:
        """Aplicar efecto fade in/out."""
        pass

    def apply_slide_effect(self, position: Tuple[int, int], slide_type: str, progress: float) -> Tuple[int, int]:
        """Calcular posición con efecto slide."""
        pass

    def apply_highlight_effect(self, color: Tuple[int, int, int], highlight_config: dict, progress: float) -> Tuple[int, int, int]:
        """Calcular color con efecto highlight."""
        pass
```

**Consideraciones:**
- Usar **FreeType** para renderizado de texto (mismo que FFmpeg)
- Usar **shaders GLSL** para efectos
- Renderizar a **Frame Buffer Objects (FBO)** para capturar frames
- Convertir FBO a arrays numpy para composición

#### 4.2 Integrar FreeType para Renderizado de Texto

**Opciones:**
1. **PyOpenGL + FreeType Python bindings** (`freetype-py`)
2. **FTGL** (wrapper C++ de FreeType para OpenGL)
3. **Pillow + OpenGL** (renderizar con Pillow, subir a textura OpenGL)

**Recomendación:** Usar `freetype-py` + PyOpenGL para máxima compatibilidad.

**Implementación básica:**
```python
import freetype
import numpy as np
from OpenGL import GL

class OpenGLTextRenderer:
    def __init__(self, width: int, height: int):
        self.width = width
        self.height = height
        self.face_cache = {}  # Cache de fuentes cargadas

    def _load_font(self, font_path: str, size: int):
        """Cargar fuente con FreeType."""
        if (font_path, size) not in self.face_cache:
            face = freetype.Face(font_path)
            face.set_char_size(size * 64)  # FreeType usa unidades de 1/64
            self.face_cache[(font_path, size)] = face
        return self.face_cache[(font_path, size)]

    def render_text(self, text: str, font_path: str, font_size: int, ...):
        """Renderizar texto usando FreeType."""
        face = self._load_font(font_path, font_size)
        # Renderizar glyphs y componer texto
        # Aplicar stroke, efectos, etc.
        # Retornar array numpy RGBA
        pass
```

---

### Fase 5: Implementar Preview con QOpenGLWidget (3-4 días)

#### 5.1 Crear `src/ui/components/video_preview/opengl_preview.py`

**Responsabilidades:**
- Widget QOpenGLWidget para preview en tiempo real
- Sincronización con audio playback
- Renderizado de texto usando OpenGLTextRenderer
- Actualización en tiempo real según posición de playback

**Estructura:**
```python
from PySide6.QtOpenGLWidgets import QOpenGLWidget
from PySide6.QtCore import QTimer
from src.core.opengl_renderer import OpenGLTextRenderer

class OpenGLPreviewWidget(QOpenGLWidget):
    """Widget OpenGL para preview de video con subtítulos."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.renderer = None
        self.current_time = 0.0
        self.lyrics_model = None
        self.update_timer = QTimer()

    def initializeGL(self):
        """Inicializar contexto OpenGL."""
        # Inicializar renderer
        self.renderer = OpenGLTextRenderer(1920, 1080)

    def paintGL(self):
        """Renderizar frame actual."""
        # Obtener bloque activo según current_time
        # Renderizar texto con estilos
        # Aplicar efectos según tiempo
        pass

    def update_time(self, time: float):
        """Actualizar tiempo de playback."""
        self.current_time = time
        self.update()  # Trigger repaint
```

#### 5.2 Reconstruir VideoPreview con QOpenGLWidget

**IMPORTANTE:** El componente `VideoPreview` será **reconstruido completamente** para usar QOpenGLWidget.

**Tareas:**
- [ ] **REEMPLAZAR** `QGraphicsView` + `QGraphicsScene` con `QOpenGLWidget`
- [ ] **REEMPLAZAR** sistema de renderizado QPainter con OpenGL
- [ ] **REEMPLAZAR** `SubtitleGraphicsItem` con renderizado OpenGL directo
- [ ] Mantener `QMediaPlayer` para audio playback
- [ ] Sincronizar renderizado OpenGL con posición de audio
- [ ] Mantener funcionalidades de control (play, pause, seek)

**Modificaciones en `video_preview.py`:**
- **Eliminar:** Todo el código relacionado con QGraphicsView/QGraphicsScene/QPainter
- **Agregar:** `OpenGLPreviewWidget` como componente principal
- **Mantener:** Lógica de audio playback y controles
- **Conectar:** Señales de tiempo con `update_time()` del widget OpenGL

**Resultado:** Preview completamente nuevo usando QOpenGLWidget, sin dependencias de QPainter.

---

### Fase 6: Implementar Generador de Video con FFmpeg (5-7 días)

#### 6.1 Crear `src/core/ffmpeg_video_generator.py`

**Estrategia Decidida: Renderizado Frame por Frame con OpenGL + FFmpeg**

Para garantizar **compatibilidad visual exacta** entre preview y export, se usará el **mismo motor de renderizado OpenGL** que el preview:

1. **Renderizar cada frame con OpenGL** (usando el mismo `OpenGLTextRenderer` que el preview)
2. **Guardar frames como imágenes** (PNG o formato sin pérdida)
3. **Usar FFmpeg para combinar** frames renderizados con video/audio base
4. **Encoding final optimizado** con FFmpeg (libx264, aac)

**Ventajas de este enfoque:**
- ✅ **100% compatibilidad visual** (mismo motor que preview)
- ✅ **Mismo FreeType** para renderizado de texto
- ✅ **Mismos efectos y shaders** que el preview
- ✅ **Control total** sobre cada frame
- ✅ **FFmpeg solo para composición y encoding** (rápido y eficiente)

**Nota:** Aunque FFmpeg tiene filtro `drawtext`, no se usará para garantizar que el renderizado sea idéntico al preview OpenGL.

#### 6.2 Implementar Renderizado Frame por Frame con OpenGL

**Estructura:**
```python
import subprocess
from pathlib import Path
from typing import Optional, Callable
import numpy as np
from PIL import Image
from src.core.opengl_renderer import OpenGLTextRenderer

class FFmpegVideoGenerator:
    """Generador de video usando OpenGL para renderizado + FFmpeg para composición."""

    def __init__(self, lyrics_model):
        self.lyrics_model = lyrics_model
        # Usar el MISMO renderer que el preview
        self.renderer = OpenGLTextRenderer(1920, 1080)

    def generate_video(
        self,
        media_file_path: str,
        output_path: str,
        video_size: tuple = (1920, 1080),
        fps: int = 30,
        progress_callback: Optional[Callable] = None
    ):
        """Generar video renderizando frames con OpenGL y combinando con FFmpeg."""
        # 1. Detectar tipo de media (video o audio)
        # 2. Calcular duración total
        # 3. Renderizar cada frame con OpenGL (mismo motor que preview)
        # 4. Guardar frames en directorio temporal
        # 5. Usar FFmpeg para combinar frames con video/audio base
        # 6. Encoding final con FFmpeg
        pass

    def _render_frames(self, duration: float, fps: int, temp_dir: Path, progress_callback: Callable):
        """Renderizar todos los frames usando OpenGL (mismo motor que preview)."""
        total_frames = int(duration * fps)

        for frame_num in range(total_frames):
            current_time = frame_num / fps

            # Obtener bloques activos en este tiempo
            active_blocks = self._get_active_blocks(current_time)

            # Renderizar frame con OpenGL (EXACTAMENTE como en preview)
            frame = self.renderer.render_frame(
                active_blocks=active_blocks,
                current_time=current_time,
                video_size=(1920, 1080)
            )

            # Guardar frame como imagen
            frame_path = temp_dir / f"frame_{frame_num:06d}.png"
            Image.fromarray(frame).save(frame_path)

            # Reportar progreso
            progress = frame_num / total_frames
            progress_callback(progress * 0.8, f"Renderizando frames... {progress*100:.1f}%")

    def _combine_with_ffmpeg(self, media_file_path: str, frames_dir: Path, output_path: str, fps: int, progress_callback: Callable):
        """Combinar frames renderizados con video/audio usando FFmpeg."""
        # Construir comando FFmpeg
        cmd = [
            'ffmpeg',
            '-y',  # Sobrescribir output
            '-r', str(fps),  # Frame rate
            '-i', str(frames_dir / 'frame_%06d.png'),  # Input frames
            '-i', media_file_path,  # Video/audio base
            '-c:v', 'libx264',
            '-preset', 'medium',
            '-crf', '23',
            '-c:a', 'aac',
            '-b:a', '192k',
            '-pix_fmt', 'yuv420p',
            output_path
        ]

        # Ejecutar con progress callback
        self._run_ffmpeg_with_progress(cmd, progress_callback)
```

**Flujo de generación:**
1. **Renderizar frames con OpenGL** (usando `OpenGLTextRenderer` - mismo que preview)
2. **Guardar frames como PNG** en directorio temporal
3. **FFmpeg combina frames + video/audio base** y hace encoding final
4. **Limpiar archivos temporales**

#### 6.3 Optimizaciones

**Multi-threading para renderizado:**
- Renderizar múltiples frames en paralelo
- Usar ThreadPoolExecutor para distribuir trabajo
- Mantener sincronización con progress callback

**Cache de frames:**
- Si el usuario regenera el mismo proyecto, reutilizar frames ya renderizados
- Invalidar cache si estilos o timings cambian

#### 6.4 Implementar Progress Callback

**Tareas:**
- [ ] Parsear salida de FFmpeg para extraer progreso
- [ ] FFmpeg muestra progreso en formato: `frame=  123 fps= 30 q=28.0 size=    1024kB time=00:00:04.10 bitrate=2048.0kbits/s`
- [ ] Extraer tiempo actual y calcular porcentaje
- [ ] Llamar a `progress_callback` con porcentaje

**Implementación:**
```python
def _run_ffmpeg_with_progress(self, cmd: list, duration: float, progress_callback: Callable):
    """Ejecutar FFmpeg y parsear progreso."""
    import re

    process = subprocess.Popen(
        cmd,
        stderr=subprocess.PIPE,
        stdout=subprocess.PIPE,
        universal_newlines=True,
        bufsize=1
    )

    for line in process.stderr:
        # Parsear línea de progreso
        if 'time=' in line:
            time_match = re.search(r'time=(\d+):(\d+):(\d+\.\d+)', line)
            if time_match:
                hours, minutes, seconds = time_match.groups()
                current_time = int(hours)*3600 + int(minutes)*60 + float(seconds)
                progress = min(current_time / duration, 1.0)
                # Progress callback para fase de encoding (80-100%)
                progress_callback(0.8 + progress * 0.2, f"Encoding... {progress*100:.1f}%")

    process.wait()
    if process.returncode != 0:
        raise VideoGenerationError(f"FFmpeg failed with return code {process.returncode}")
```

---

### Fase 7: Eliminar Dependencias de MoviePy (1-2 días)

#### 7.1 Eliminar Imports y Código

**Tareas:**
- [ ] Eliminar todos los imports de MoviePy
- [ ] Eliminar constantes `MOVIEPY_AVAILABLE`
- [ ] Eliminar código de fallback relacionado con MoviePy
- [ ] Eliminar métodos que usaban MoviePy (ej: `_get_moviepy_text_size`, `_calculate_position_moviepy_style`)

**Archivos a limpiar:**
- `src/core/video_generator.py` (deprecar o eliminar)
- `src/ui/components/video_preview/video_preview.py`
- `src/ui/components/control_panel/control_panel.py`

#### 7.2 Actualizar Build y Documentación

**Tareas:**
- [ ] Eliminar `moviepy` de `build.py`
- [ ] Eliminar `build_tools/hooks/hook-moviepy.py`
- [ ] Eliminar referencias a MoviePy en `easykaraoke.spec`
- [ ] Actualizar `GUIA_DESARROLLO.md` con nueva arquitectura
- [ ] Actualizar `README.md`
- [ ] Actualizar `INSTALLATION.md`

#### 7.3 Actualizar Tests

**Tareas:**
- [ ] Actualizar tests que usaban MoviePy
- [ ] Crear tests para nuevas funciones (media_utils, opengl_renderer, etc.)
- [ ] Verificar que todos los tests pasen

---

### Fase 8: Testing y Validación (2-3 días)

#### 8.1 Testing Funcional

**Tareas:**
- [ ] Probar generación de video con diferentes estilos
- [ ] Probar todos los efectos (fade, slide, highlight)
- [ ] Probar diferentes posiciones de texto
- [ ] Probar con diferentes formatos de entrada (video, audio)
- [ ] Verificar que preview y render final sean idénticos
- [ ] Probar con proyectos existentes (compatibilidad hacia atrás)

#### 8.2 Testing de Rendimiento

**Tareas:**
- [ ] Comparar velocidad de generación vs MoviePy
- [ ] Medir uso de memoria
- [ ] Verificar que preview sea fluido (60 FPS)
- [ ] Optimizar si es necesario

#### 8.3 Testing de Compatibilidad

**Tareas:**
- [ ] Probar en Windows
- [ ] Probar en Linux (si aplica)
- [ ] Verificar que FFmpeg esté disponible
- [ ] Verificar que fuentes se carguen correctamente
- [ ] Probar con diferentes resoluciones de video

---

### Fase 9: Documentación y Cleanup (1-2 días)

#### 9.1 Documentación

**Tareas:**
- [ ] Documentar nueva arquitectura
- [ ] Actualizar guías de desarrollo
- [ ] Crear ejemplos de uso
- [ ] Documentar requisitos de sistema (FFmpeg, OpenGL)

#### 9.2 Cleanup

**Tareas:**
- [ ] Eliminar código comentado
- [ ] Eliminar archivos obsoletos
- [ ] Limpiar imports no usados
- [ ] Revisar y optimizar código

---

## Consideraciones Técnicas

### Compatibilidad Visual Garantizada

**Principio Fundamental:**
- El preview (QOpenGLWidget) y el export (frames OpenGL + FFmpeg) usan **exactamente el mismo motor de renderizado**:
  - **Mismo OpenGLTextRenderer** para ambos
  - **Mismo FreeType** para renderizado de texto
  - **Mismas métricas de fuentes** y cálculos de tamaño
  - **Mismos shaders** para efectos visuales
  - **Misma lógica de posicionamiento**

**Resultado:** Preview y export son **visualmente idénticos** porque usan el mismo código de renderizado.

### Rendimiento

**Ventajas del nuevo stack:**
- **OpenGL acelerado por GPU** para preview en tiempo real (60 FPS)
- **Renderizado frame por frame** con OpenGL (mismo motor, garantiza compatibilidad)
- **FFmpeg solo para composición y encoding** (muy rápido, optimizado en C)
- **Sin overhead de Python** en el proceso de encoding (FFmpeg es nativo)

**Optimizaciones implementadas:**
- Cache de fuentes cargadas con FreeType
- Cache de texturas renderizadas en OpenGL
- Uso de FBOs (Frame Buffer Objects) para composición eficiente
- Multi-threading para renderizado de frames en paralelo
- FFmpeg con codecs optimizados (libx264, aac)

### Manejo de Fuentes

**Consideraciones:**
- **FreeType** se usa tanto en OpenGL (preview) como en renderizado de frames (export)
- Misma lógica de resolución de fuentes para ambos sistemas
- Rutas absolutas requeridas (mantener lógica existente)
- Cache de fuentes cargadas para mejor rendimiento
- Validación de existencia de fuentes antes de renderizar

### Efectos Visuales

**Implementación con OpenGL (mismo para preview y export):**
- **Fade in/out**: Shader OpenGL que modifica alpha channel según tiempo
- **Slide**: Animación de posición en shader o cálculo de posición dinámica
- **Highlight**: Shader que modifica color según tiempo y configuración
- **Stroke/Outline**: Renderizado con FreeType usando stroke width

**Ventaja:** Todos los efectos se implementan una sola vez en OpenGL y funcionan idénticamente en preview y export.

---

## Riesgos y Mitigaciones

### Riesgo 1: Complejidad de Implementación OpenGL

**Riesgo:** Implementar renderizado de texto con OpenGL + FreeType puede ser complejo.

**Mitigación:**
- Usar librerías probadas (freetype-py para bindings de FreeType)
- Implementar en fases incrementales (texto básico primero, luego efectos)
- Reutilizar código entre preview y export (mismo renderer)
- Documentar bien la implementación para mantenimiento futuro

### Riesgo 2: Rendimiento de Renderizado Frame por Frame

**Riesgo:** Renderizar todos los frames puede ser lento para videos largos.

**Mitigación:**
- Implementar multi-threading para renderizar frames en paralelo
- Optimizar renderizado OpenGL (usar VBOs, optimizar shaders)
- Cache de frames si el usuario regenera el mismo proyecto
- Mostrar progress callback detallado para que el usuario vea el progreso
- Considerar renderizado en chunks si el video es muy largo

### Riesgo 3: Compatibilidad de Fuentes

**Riesgo:** Diferentes sistemas pueden tener fuentes en diferentes ubicaciones.

**Mitigación:**
- Mantener lógica de resolución de fuentes existente (ya probada)
- Validar existencia de fuentes antes de renderizar
- Proporcionar mensajes de error claros si falta una fuente
- Probar en diferentes sistemas (Windows principalmente)

### Riesgo 4: Requisitos de Sistema (OpenGL, FFmpeg)

**Riesgo:** No todos los sistemas pueden tener OpenGL o FFmpeg disponible.

**Mitigación:**
- Verificar disponibilidad de OpenGL al iniciar (fallback si no está disponible)
- Incluir FFmpeg en el build o proporcionar instrucciones claras de instalación
- Documentar requisitos mínimos de sistema
- Proporcionar mensajes de error claros si falta algún componente

### Riesgo 5: Migración de Código Existente

**Riesgo:** Reconstruir componentes puede introducir bugs o perder funcionalidades.

**Mitigación:**
- Mantener código antiguo temporalmente (comentado o en branch separado)
- Implementar tests para validar funcionalidades críticas
- Testing exhaustivo antes de eliminar código antiguo
- Documentar cambios y decisiones de diseño

---

## Cronograma Estimado

| Fase | Duración | Dependencias |
|------|----------|--------------|
| Fase 1: Preparación | 1-2 días | - |
| Fase 2: Migración PyQt6→PySide6 | 2-3 días | Fase 1 |
| Fase 3: Utilidades Media | 1-2 días | Fase 2 |
| Fase 4: Renderer OpenGL | 3-5 días | Fase 3 |
| Fase 5: Preview OpenGL | 3-4 días | Fase 4 |
| Fase 6: Generador FFmpeg | 5-7 días | Fase 4 |
| Fase 7: Eliminar MoviePy | 1-2 días | Fases 5, 6 |
| Fase 8: Testing | 2-3 días | Fase 7 |
| Fase 9: Documentación | 1-2 días | Fase 8 |
| **TOTAL** | **19-30 días** | |

---

## Checklist de Migración

### Pre-migración
- [ ] Crear branch de migración
- [ ] Backup del código actual
- [ ] Documentar comportamiento actual (tests de referencia)

### Durante migración
- [ ] Fase 1: Setup completado
- [ ] Fase 2: PySide6 migrado
- [ ] Fase 3: Utilidades de media funcionando
- [ ] Fase 4: Renderer OpenGL implementado
- [ ] Fase 5: Preview OpenGL funcionando
- [ ] Fase 6: Generador FFmpeg funcionando
- [ ] Fase 7: MoviePy eliminado

### Post-migración
- [ ] Todos los tests pasan
- [ ] Preview y render final son idénticos
- [ ] Rendimiento es aceptable
- [ ] Documentación actualizada
- [ ] Código limpio y optimizado
- [ ] Merge a main branch

---

## Referencias y Recursos

### Documentación
- [PySide6 Documentation](https://doc.qt.io/qtforpython-6/)
- [FFmpeg Documentation](https://ffmpeg.org/documentation.html)
- [FFmpeg Filters](https://ffmpeg.org/ffmpeg-filters.html)
- [OpenGL Documentation](https://www.opengl.org/documentation/)
- [FreeType Documentation](https://www.freetype.org/freetype2/docs/documentation.html)

### Librerías Python
- [PySide6](https://pypi.org/project/PySide6/)
- [PyOpenGL](https://pypi.org/project/PyOpenGL/)
- [freetype-py](https://pypi.org/project/freetype-py/)
- [ffmpeg-python](https://pypi.org/project/ffmpeg-python/) (opcional, para scripting)

### Tutoriales
- [Qt OpenGL Widgets](https://doc.qt.io/qt-6/qopenglwidget.html)
- [FFmpeg drawtext filter](https://ffmpeg.org/ffmpeg-filters.html#drawtext)
- [OpenGL Text Rendering](https://learnopengl.com/In-Practice/Text-Rendering)

---

## Notas Finales

Este plan de migración es ambicioso pero factible. La clave del éxito está en:

1. **Implementar en fases incrementales** - Cada fase debe ser funcional antes de continuar
2. **Mantener compatibilidad temporal** - No eliminar MoviePy hasta que la nueva solución esté completa
3. **Testing continuo** - Probar cada fase antes de continuar
4. **Documentación** - Documentar decisiones y cambios importantes

La migración resultará en:
- ✅ **Eliminación completa de MoviePy** - Sin dependencias externas pesadas
- ✅ **Preview y render final visualmente idénticos** - Mismo motor OpenGL + FreeType
- ✅ **Mejor rendimiento** - OpenGL acelerado por GPU + FFmpeg nativo
- ✅ **Mayor control** - Control total sobre cada frame renderizado
- ✅ **Licencia más permisiva** - PySide6 LGPL vs PyQt6 GPL
- ✅ **Stack tecnológico unificado** - PySide6 + QOpenGLWidget + FFmpeg
- ✅ **Solución robusta** - Elimina incompatibilidades entre motores de renderizado diferentes

---

**Última actualización:** 2026-01-23
**Versión del plan:** 1.0
