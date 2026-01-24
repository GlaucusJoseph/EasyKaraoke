# Plan de Acción: Implementación de Arquitectura Canvas Base

## Decisión Arquitectónica

**Arquitectura Decidida: Canvas Base con Composición de Componentes**

**Stack Tecnológico:**
- **PySide6** (Qt for Python): Framework de UI
- **QOpenGLWidget**: Preview acelerado por GPU
- **OpenGL + FreeType**: Renderizado de texto y componentes
- **FFmpeg**: Export final rápido y preciso

**Decisión Fundamental:** La aplicación usará un **canvas base con proporciones 16:9** (por defecto 1920x1080, pero puede ser cualquier resolución manteniendo estas proporciones) donde todos los componentes (video, audio, textos) se compondrán. Esto garantiza que el preview y el export sean **idénticos**, ya que ambos usan el mismo motor de renderizado (OpenGL) y la misma lógica de composición.

---

## Resumen Ejecutivo

Este documento describe el plan de implementación para reestructurar EasyKaraoke y adoptar una arquitectura de **canvas base** donde:

1. **Canvas Base 16:9**: Fondo con proporciones 16:9 (por defecto 1920x1080) donde se compone todo
2. **Componente Video/Audio**: Se inserta dentro del canvas
   - Si es video: se renderiza como componente dentro del canvas
   - Si es audio: el canvas dura la duración del audio
3. **Componentes de Texto**: Se renderizan sobre todo el canvas
4. **Preview = Export**: Ambos usan el mismo motor de renderizado

Esta arquitectura garantiza:
- ✅ Lógica clara y consistente
- ✅ Preview idéntico al export (píxel perfecto)
- ✅ Mayor flexibilidad para futuras mejoras
- ✅ Mejor arquitectura y mantenibilidad

---

## Objetivos

1. **Crear sistema de Canvas Renderer** que maneje composición completa
2. **Reestructurar Preview** para usar canvas completo en lugar de overlay
3. **Reestructurar Export** para usar el mismo canvas renderer
4. **Garantizar compatibilidad visual** entre preview y export
5. **Mantener todas las funcionalidades existentes** (efectos, estilos, posicionamiento)

---

## Estado Actual

### Arquitectura Actual (Estado Real del Proyecto)

**⚠️ IMPORTANTE: El proyecto está en estado inicial. Los componentes mencionados en este plan NO existen aún.**

```
┌─────────────────────────────────────────┐
│  ESTADO ACTUAL DEL PROYECTO             │
├─────────────────────────────────────────┤
│  ✅ Estructura básica del proyecto      │
│  ✅ PySide6 configurado                  │
│  ✅ ProjectManager implementado          │
│  ✅ LyricsModel implementado             │
│                                          │
│  ❌ VideoPreview: Solo placeholder      │
│  ❌ ExportVideoDialog: Solo placeholder │
│  ❌ OpenGLPreviewWidget: NO EXISTE     │
│  ❌ OpenGLTextRenderer: NO EXISTE       │
│  ❌ FFmpegVideoGenerator: NO EXISTE     │
│  ❌ CanvasRenderer: NO EXISTE           │
│  ❌ VideoComponentRenderer: NO EXISTE    │
│                                          │
│  📝 TODO debe crearse desde cero        │
└─────────────────────────────────────────┘
```

### Componentes Existentes (Verificados)

**✅ Implementados:**
- `src/core/project_manager.py` - Gestión de proyectos
- `src/models/lyrics.py` - Modelo de letras (LyricsModel)
- `src/ui/main_window.py` - Ventana principal
- `src/ui/components/video_preview/video_preview.py` - **Placeholder** (solo muestra texto)
- `src/ui/dialogs/export_video_dialog.py` - **Placeholder** (solo muestra texto)
- `src/utils/media_utils.py` - Utilidades para media (get_duration, etc.)

**❌ NO Existen (Deben Crearse):**
- `src/core/opengl_renderer.py` - OpenGLTextRenderer
- `src/core/canvas_renderer.py` - CanvasRenderer
- `src/core/video_component_renderer.py` - VideoComponentRenderer
- `src/core/ffmpeg_video_generator.py` - FFmpegVideoGenerator
- `src/ui/components/video_preview/opengl_preview.py` - OpenGLPreviewWidget

### Implicaciones para el Plan

**Cambio Fundamental:** Este plan debe ser de **CREACIÓN** completa, no de **MODIFICACIÓN**.

- ❌ **NO** hay código existente que modificar
- ✅ **SÍ** hay que crear todos los componentes desde cero
- ✅ **SÍ** hay que implementar la arquitectura completa
- ✅ **SÍ** hay que reemplazar los placeholders con implementaciones reales

---

## Arquitectura Propuesta

### Stack Tecnológico

**Tecnologías Core:**
- **PySide6** (Qt for Python): Framework completo de UI
- **QOpenGLWidget**: Widget Qt para renderizado OpenGL acelerado por GPU
- **OpenGL + FreeType**: Renderizado de texto y componentes
- **FFmpeg**: Motor de procesamiento de video para export final

```
┌─────────────────────────────────────────────────────────┐
│                    EasyKaraoke App                       │
│              (PySide6 - Qt for Python)                   │
├─────────────────────────────────────────────────────────┤
│  CANVAS BASE 16:9 (1920x1080 por defecto)               │
│  ├── Fondo (negro o color configurable)                 │
│  ├── Componente Video/Audio (si existe)                 │
│  │   └─> Video: Renderizado como textura OpenGL         │
│  │   └─> Audio: Canvas dura duración del audio          │
│  └── Componentes de Texto                               │
│      └─> Renderizados sobre todo el canvas               │
├─────────────────────────────────────────────────────────┤
│  PREVIEW: QOpenGLWidget                                  │
│  ├── CanvasRenderer renderiza frame completo           │
│  ├── Actualización en tiempo real (30-60 FPS)          │
│  └── Sincronización con audio playback                  │
├─────────────────────────────────────────────────────────┤
│  EXPORT: FFmpeg                                          │
│  ├── CanvasRenderer renderiza frames (mismo motor)     │
│  ├── Combinación con video/audio base                   │
│  └── Encoding optimizado (libx264, aac)                 │
└─────────────────────────────────────────────────────────┘
```

### Componentes a Crear

**⚠️ NOTA: Todos los componentes deben crearse desde cero. No hay código existente que modificar.**

**Componentes Core (Crear):**

1. **OpenGL Text Renderer** (`src/core/opengl_renderer.py`):
   - **CREAR**: Renderizador de texto usando OpenGL + FreeType
   - **CREAR**: Soporte para efectos (fade, slide, highlight)
   - **CREAR**: Renderizado de texto con estilos (color, fuente, tamaño, posición)
   - **BASE**: Para todos los demás componentes de renderizado

2. **Canvas Renderer** (`src/core/canvas_renderer.py`):
   - **CREAR**: Sistema de composición de canvas completo
   - **CREAR**: Manejo de componentes (video, audio, textos)
   - **CREAR**: Renderizado frame por frame con OpenGL
   - **USA**: `OpenGLTextRenderer` para renderizado de texto

3. **Video Component Renderer** (`src/core/video_component_renderer.py`):
   - **CREAR**: Renderizado de video como componente dentro del canvas
   - **CREAR**: Extracción de frames de video usando FFmpeg
   - **CREAR**: Conversión a arrays numpy RGBA
   - **CREAR**: Cache LRU para optimización

4. **FFmpeg Video Generator** (`src/core/ffmpeg_video_generator.py`):
   - **CREAR**: Generador de video usando FFmpeg
   - **CREAR**: Renderizado de frames del canvas completo
   - **CREAR**: Combinación con video/audio usando FFmpeg
   - **CREAR**: Encoding optimizado (libx264, aac)

**Componentes UI (Crear/Reemplazar):**

5. **OpenGL Preview Widget** (`src/ui/components/video_preview/opengl_preview.py`):
   - **CREAR**: Widget QOpenGLWidget para preview
   - **CREAR**: Renderizado de canvas completo en `paintGL()`
   - **CREAR**: Renderizado asíncrono con QThread (CRÍTICO)
   - **CREAR**: Sincronización con audio playback

6. **Video Preview** (`src/ui/components/video_preview/video_preview.py`):
   - **REEMPLAZAR**: Placeholder actual con implementación completa
   - **CREAR**: Integración con OpenGLPreviewWidget
   - **CREAR**: Lógica de audio playback y controles
   - **CREAR**: Gestión de video/audio components

7. **Export Video Dialog** (`src/ui/dialogs/export_video_dialog.py`):
   - **REEMPLAZAR**: Placeholder actual con implementación completa
   - **CREAR**: Integración con FFmpegVideoGenerator
   - **CREAR**: UI para configuración de export
   - **CREAR**: Progress bar y cancelación

### Principio de Compatibilidad Visual

**Garantía Fundamental:** Tanto el preview (QOpenGLWidget) como el export (FFmpeg con frames OpenGL) usan **exactamente el mismo `CanvasRenderer`**:
- Mismo canvas base con proporciones 16:9 (por defecto 1920x1080, pero puede adaptarse)
- Misma lógica de composición
- Mismo OpenGLTextRenderer para textos
- Mismo renderizado de video como componente
- Mismos efectos y estilos

Esto garantiza que el preview y el export sean **idénticos** (píxel perfecto).

---

### Compatibilidad con UI Existente

**⚠️ CRÍTICO: El nuevo sistema de canvas debe mantener compatibilidad total con la UI existente.**

El proyecto ya tiene una UI funcional con múltiples componentes que se integran con `VideoPreview` y `ExportVideoDialog`. **NO debemos romper estas integraciones.**

#### Componentes de UI que NO Necesitan Cambios

Los siguientes componentes funcionan correctamente y **NO requieren modificaciones**:

1. **MainWindow** (`src/ui/main_window.py`):
   - ✅ Conecta señales entre componentes
   - ✅ Maneja exportación de video
   - ✅ Maneja sincronización manual
   - ✅ Maneja cambios de estilos
   - **NO necesita cambios** - solo usa la interfaz pública de `VideoPreview` y `ExportVideoDialog`

2. **LyricsEditor** (`src/ui/components/lyrics_editor/lyrics_editor.py`):
   - ✅ Emite señal `blocks_parsed` con `LyricsModel`
   - **NO necesita cambios** - el nuevo `VideoPreview` debe aceptar `update_blocks(LyricsModel)`

3. **TimelineWidget** (`src/ui/components/timeline_widget/timeline_widget.py`):
   - ✅ Emite señal `seek_requested(float)` para hacer seek
   - ✅ Recibe señales `duration_changed(float)` y `position_changed(float)` del preview
   - **NO necesita cambios** - el nuevo `VideoPreview` debe mantener estas señales

4. **ControlPanel** (`src/ui/components/control_panel/control_panel.py`):
   - ✅ Emite señal `file_loaded(str)` cuando se carga un archivo
   - ✅ Emite señal `playback_speed_changed(float)` para cambiar velocidad
   - ✅ Emite señal `export_video_requested()` para exportar
   - **NO necesita cambios** - el nuevo `VideoPreview` debe mantener estas integraciones

5. **StylePanel** (`src/ui/components/style_panel/style_panel.py`):
   - ✅ Emite señal `style_changed(int)` cuando cambia un estilo
   - ✅ Recibe `LyricsModel` para mostrar estilos
   - **NO necesita cambios** - los estilos se aplican a través de `LyricsModel`

6. **MenuBar** (`src/ui/components/menu_bar/menu_bar.py`):
   - ✅ Emite señal `export_video_requested()` para exportar
   - **NO necesita cambios**

#### Interfaces que DEBEN Mantenerse

**VideoPreview debe mantener estas interfaces públicas:**

```python
class VideoPreview(QWidget):
    # Señales que DEBEN mantenerse
    position_changed = Signal(float)  # Emitida cuando cambia posición de playback
    duration_changed = Signal(float)  # Emitida cuando se carga archivo y se conoce duración

    # Métodos públicos que DEBEN mantenerse
    def load_file(self, file_path: str) -> None:
        """Cargar archivo de video/audio. DEBE mantenerse."""
        pass

    def update_blocks(self, blocks_model: LyricsModel) -> None:
        """Actualizar modelo de letras. DEBE mantenerse."""
        pass

    def set_playback_speed(self, speed: float) -> None:
        """Cambiar velocidad de reproducción. DEBE mantenerse."""
        pass

    def set_position(self, position: float) -> None:
        """Hacer seek a posición específica. DEBE mantenerse."""
        pass

    def play(self) -> None:
        """Iniciar reproducción. DEBE mantenerse."""
        pass

    def pause(self) -> None:
        """Pausar reproducción. DEBE mantenerse."""
        pass

    def stop(self) -> None:
        """Detener reproducción. DEBE mantenerse."""
        pass

    def set_project_state(self, has_project: bool) -> None:
        """Actualizar estado del proyecto. DEBE mantenerse."""
        pass

    # Propiedades que DEBEN mantenerse (usadas por MainWindow)
    @property
    def current_file_path(self) -> Optional[str]:
        """Ruta del archivo actual. DEBE mantenerse."""
        return None

    @property
    def media_player(self) -> Optional[QMediaPlayer]:
        """Media player interno. DEBE mantenerse (usado por MainWindow para detectar estado)."""
        return None
```

**ExportVideoDialog debe mantener esta interfaz:**

```python
class ExportVideoDialog(QDialog):
    def __init__(self, parent=None, project_manager=None, lyrics_model=None):
        """Constructor. DEBE aceptar estos parámetros."""
        super().__init__(parent)
        # ...

    def exec(self) -> int:
        """Mostrar diálogo. DEBE mantenerse."""
        return super().exec()
```

#### Integración Interna (Implementación)

**Internamente, el nuevo sistema funciona así:**

1. **VideoPreview internamente:**
   ```python
   class VideoPreview(QWidget):
       def __init__(self):
           # Crear CanvasRenderer
           self.canvas_renderer = CanvasRenderer()

           # Crear OpenGLPreviewWidget
           self.opengl_widget = OpenGLPreviewWidget()
           self.opengl_widget.set_canvas_renderer(self.canvas_renderer)

           # Crear QMediaPlayer para audio (solo audio, no video output)
           self.media_player = QMediaPlayer()

       def load_file(self, file_path: str):
           # Configurar CanvasRenderer con video/audio
           if es_video(file_path):
               self.canvas_renderer.set_video_component(file_path)
           else:
               self.canvas_renderer.set_audio_component(file_path)

           # Configurar media player para audio playback
           self.media_player.setSource(QUrl.fromLocalFile(file_path))

           # Emitir duración cuando esté disponible
           self.duration_changed.emit(self.canvas_renderer.get_duration())

       def update_blocks(self, blocks_model: LyricsModel):
           # Pasar modelo a CanvasRenderer
           self.canvas_renderer.set_lyrics_model(blocks_model)
           # Actualizar OpenGL widget
           self.opengl_widget.update()

       def set_position(self, position: float):
           # Actualizar posición en media player
           self.media_player.setPosition(int(position * 1000))
           # Actualizar tiempo en OpenGL widget
           self.opengl_widget.update_time(position)

       # ... resto de métodos mantienen la misma interfaz pública
   ```

2. **ExportVideoDialog internamente:**
   ```python
   class ExportVideoDialog(QDialog):
       def __init__(self, parent=None, project_manager=None, lyrics_model=None):
           # Crear CanvasRenderer (mismo que preview)
           self.canvas_renderer = CanvasRenderer()
           self.canvas_renderer.set_lyrics_model(lyrics_model)

           # Crear FFmpegVideoGenerator
           self.video_generator = FFmpegVideoGenerator(
               canvas_renderer=self.canvas_renderer,
               # ... otros parámetros
           )

       def _on_export_clicked(self):
           # Usar FFmpegVideoGenerator para exportar
           self.video_generator.generate_video(...)
   ```

#### Resumen de Compatibilidad

✅ **NO se requieren cambios** en:
- `MainWindow`
- `LyricsEditor`
- `TimelineWidget`
- `ControlPanel`
- `StylePanel`
- `MenuBar`
- `ProjectManager`
- `LyricsModel`

✅ **SÍ se requieren cambios** (solo implementación interna):
- `VideoPreview` - Reemplazar placeholder, mantener interfaz pública
- `ExportVideoDialog` - Reemplazar placeholder, mantener interfaz pública

✅ **Nuevos componentes** (no afectan UI existente):
- `OpenGLTextRenderer`
- `CanvasRenderer`
- `VideoComponentRenderer`
- `FFmpegVideoGenerator`
- `OpenGLPreviewWidget`

**Principio:** La UI existente usa las **interfaces públicas** de `VideoPreview` y `ExportVideoDialog`. Mientras estas interfaces se mantengan, el resto de la aplicación seguirá funcionando sin cambios.

---

## Fases de Implementación

### Fase 1: Preparación y Análisis (1 día)

#### 1.1 Crear Branch de Desarrollo

**Tareas:**
- [ ] Crear branch: `git checkout -b feature/canvas-base-architecture`
- [ ] Verificar que todas las dependencias estén instaladas
- [ ] Revisar código actual para entender dependencias

**Comandos:**
```bash
git checkout -b feature/canvas-base-architecture
git push -u origin feature/canvas-base-architecture
```

#### 1.2 Verificar Estado Real del Proyecto

**Tareas:**
- [x] Verificar qué componentes existen realmente
- [x] Identificar placeholders que deben reemplazarse
- [x] Documentar dependencias necesarias
- [x] Identificar puntos de integración con código existente

**Estado Verificado:**

**✅ Componentes Existentes (Funcionales):**
- `src/core/project_manager.py` - Gestión de proyectos ✅
- `src/models/lyrics.py` - LyricsModel ✅
- `src/ui/main_window.py` - Ventana principal ✅
- `src/utils/media_utils.py` - Utilidades de media ✅

**⚠️ Placeholders que Deben Reemplazarse:**
- `src/ui/components/video_preview/video_preview.py` - Solo placeholder, debe implementarse completamente
- `src/ui/dialogs/export_video_dialog.py` - Solo placeholder, debe implementarse completamente

**❌ Componentes que NO Existen (Deben Crearse):**
- `src/core/opengl_renderer.py` - OpenGLTextRenderer
- `src/core/canvas_renderer.py` - CanvasRenderer
- `src/core/video_component_renderer.py` - VideoComponentRenderer
- `src/core/ffmpeg_video_generator.py` - FFmpegVideoGenerator
- `src/ui/components/video_preview/opengl_preview.py` - OpenGLPreviewWidget

**Puntos de Integración con Código Existente:**

1. **MainWindow** (`src/ui/main_window.py`):
   - Usa `VideoPreview` (actualmente placeholder)
   - Necesita integrarse con el nuevo `VideoPreview` completo

2. **LyricsModel** (`src/models/lyrics.py`):
   - Fuente de datos para renderizado de texto
   - Ya implementado, solo necesita integrarse

3. **ProjectManager** (`src/core/project_manager.py`):
   - Gestión de proyectos y archivos
   - Ya implementado, solo necesita integrarse

4. **MediaUtils** (`src/utils/media_utils.py`):
   - Funciones como `get_duration()`, `get_video_resolution()`
   - Ya implementado, puede usarse directamente

**Flujo Objetivo (A Implementar):**

**Preview (Tiempo Real):**
1. `VideoPreview` detecta cambio de posición de playback
2. Calcula tiempo actual en segundos
3. Llama a `OpenGLPreviewWidget.update_time(current_time)`
4. `OpenGLPreviewWidget` usa `CanvasRenderer` para renderizar frame completo
5. `CanvasRenderer` compone: fondo + video/audio + textos
6. Frame se dibuja en widget OpenGL
7. Widget se repinta automáticamente

**Exportación (Frame por Frame):**
1. `FFmpegVideoGenerator.generate_video()` inicia proceso
2. Calcula total de frames: `total_frames = int(duration * fps)`
3. Para cada frame:
   - Calcula tiempo: `current_time = frame_num / fps`
   - `CanvasRenderer.render_frame()` renderiza frame completo
   - Guarda frame como PNG
4. `_combine_with_ffmpeg()` combina frames con video/audio usando FFmpeg
5. FFmpeg genera video final

**Características Objetivo:**

- **Renderizado Consistente**: Preview y export usan exactamente el mismo `CanvasRenderer`
- **FreeType para Fuentes**: `OpenGLTextRenderer` usa FreeType (mismo que FFmpeg)
- **Efectos Soportados**: Fade in/out, slide (left/right/up/down), highlight
- **Composición Multi-bloque**: Soporta múltiples bloques superpuestos con alpha blending
- **Sincronización Temporal**: Preview en tiempo real (~30 FPS), export frame por frame

---

### Fase 0: Crear OpenGL Text Renderer (3-4 días) ⚠️ NUEVA FASE

**⚠️ IMPORTANTE: Esta fase debe ejecutarse ANTES de la Fase 2, ya que `CanvasRenderer` depende de `OpenGLTextRenderer`.**

#### 0.1 Crear `src/core/opengl_renderer.py`

**Responsabilidades:**
- Renderizar texto usando OpenGL + FreeType
- Soporte para efectos (fade, slide, highlight)
- Renderizado de texto con estilos (color, fuente, tamaño, posición)
- Generar arrays numpy RGBA para composición

**Tareas:**
- [ ] Crear archivo `src/core/opengl_renderer.py`
- [ ] Implementar clase `OpenGLTextRenderer`
- [ ] Integrar FreeType para renderizado de fuentes
- [ ] Implementar renderizado básico de texto
- [ ] Implementar efectos (fade, slide, highlight)
- [ ] Implementar soporte para stroke (borde de texto)
- [ ] Agregar tests básicos (opcional)

**Dependencias:**
- PyOpenGL (ya en requirements.txt)
- FreeType (debe instalarse o incluirse)

**Archivos a crear:**
- `src/core/opengl_renderer.py`

**Archivos a modificar:**
- `src/core/__init__.py` (exportar `OpenGLTextRenderer`, `OpenGLRendererError`)

---

### Fase 2: Crear Canvas Renderer (3-4 días)

#### 2.1 Crear `src/core/canvas_renderer.py`

**Responsabilidades:**
- Manejar composición completa del canvas
- Gestionar componentes (video, audio, textos)
- Renderizar frame completo usando OpenGL
- Aplicar efectos y estilos

**Estructura Base:**
```python
"""Canvas renderer for composing video components.

This module provides the CanvasRenderer class that handles the complete
composition of a 1920x1080 canvas with video/audio components and text overlays.
"""

from __future__ import annotations

import logging
from typing import TYPE_CHECKING, Optional, Tuple, List
import numpy as np

from src.core.opengl_renderer import OpenGLTextRenderer, OpenGLRendererError

if TYPE_CHECKING:
    from src.models import LyricsModel

logger = logging.getLogger(__name__)


class CanvasRendererError(Exception):
    """Exception raised when canvas rendering fails."""
    pass


class CanvasComponent:
    """Base class for canvas components."""

    def __init__(self, start_time: float = 0.0, end_time: float = 0.0):
        self.start_time = start_time
        self.end_time = end_time

    def is_active(self, current_time: float) -> bool:
        """Check if component is active at given time."""
        return self.start_time <= current_time <= self.end_time


class VideoComponent(CanvasComponent):
    """Video component to be rendered in canvas."""

    def __init__(self, video_path: str, start_time: float = 0.0,
                 end_time: float = 0.0, position: Tuple[int, int] = (0, 0),
                 size: Optional[Tuple[int, int]] = None):
        super().__init__(start_time, end_time)
        self.video_path = video_path
        self.position = position  # (x, y) top-left corner
        self.size = size  # (width, height) or None for full canvas


class AudioComponent(CanvasComponent):
    """Audio component (affects canvas duration)."""

    def __init__(self, audio_path: str, duration: float):
        super().__init__(0.0, duration)
        self.audio_path = audio_path
        self.duration = duration


class CanvasRenderer:
    """Renderer for complete canvas composition.

    This class handles the composition of a canvas with 16:9 aspect ratio
    (default 1920x1080, but can be any resolution maintaining 16:9 proportions)
    with video/audio components and text overlays. It uses OpenGL for
    rendering to ensure compatibility with the preview widget.
    """

    # Aspect ratio 16:9
    DEFAULT_WIDTH = 1920
    DEFAULT_HEIGHT = 1080
    ASPECT_RATIO = 16.0 / 9.0
    DEFAULT_BACKGROUND_COLOR = (0, 0, 0)  # Black

    def __init__(self, width: int = DEFAULT_WIDTH, height: int = DEFAULT_HEIGHT,
                 background_color: Tuple[int, int, int] = DEFAULT_BACKGROUND_COLOR):
        """Initialize canvas renderer.

        Args:
            width: Canvas width in pixels
            height: Canvas height in pixels
            background_color: Background color RGB (0-255)
        """
        self.width = width
        self.height = height
        self.background_color = background_color

        # Initialize OpenGL text renderer
        try:
            self.text_renderer = OpenGLTextRenderer(width, height)
        except OpenGLRendererError as e:
            raise CanvasRendererError(f"Failed to initialize text renderer: {e}") from e

        # Components
        self.video_component: Optional[VideoComponent] = None
        self.audio_component: Optional[AudioComponent] = None
        self.lyrics_model: Optional[LyricsModel] = None

        logger.info(f"CanvasRenderer initialized: {width}x{height}")

    def set_video_component(self, video_path: str, position: Tuple[int, int] = (0, 0),
                           size: Optional[Tuple[int, int]] = None):
        """Set video component.

        Args:
            video_path: Path to video file
            position: Position (x, y) in canvas
            size: Size (width, height) or None for full canvas
        """
        # TODO: Get video duration from file
        from src.utils.media_utils import get_duration
        duration = get_duration(video_path)

        self.video_component = VideoComponent(
            video_path=video_path,
            start_time=0.0,
            end_time=duration,
            position=position,
            size=size
        )
        logger.info(f"Video component set: {video_path} at {position}")

    def set_audio_component(self, audio_path: str):
        """Set audio component (determines canvas duration).

        Args:
            audio_path: Path to audio file
        """
        from src.utils.media_utils import get_duration
        duration = get_duration(audio_path)

        self.audio_component = AudioComponent(audio_path, duration)
        logger.info(f"Audio component set: {audio_path}, duration: {duration}s")

    def set_lyrics_model(self, lyrics_model: Optional[LyricsModel]):
        """Set lyrics model for text rendering.

        Args:
            lyrics_model: LyricsModel or None to clear
        """
        self.lyrics_model = lyrics_model
        logger.debug("Lyrics model set")

    def get_duration(self) -> float:
        """Get canvas duration in seconds.

        Returns:
            Duration in seconds (from video or audio component)
        """
        if self.video_component:
            return self.video_component.end_time
        elif self.audio_component:
            return self.audio_component.duration
        else:
            return 0.0

    def render_frame(self, current_time: float) -> np.ndarray:
        """Render complete canvas frame at given time.

        This is the main method that composes the complete canvas:
        1. Render background
        2. Render video component (if active)
        3. Render all active text blocks

        Args:
            current_time: Current time in seconds

        Returns:
            Array numpy RGBA (height, width, 4) with values 0-255
        """
        # Initialize frame with background color
        frame = np.zeros((self.height, self.width, 4), dtype=np.uint8)
        frame[:, :, 0] = self.background_color[0]  # R
        frame[:, :, 1] = self.background_color[1]  # G
        frame[:, :, 2] = self.background_color[2]  # B
        frame[:, :, 3] = 255  # Alpha (opaque)

        # Render video component if active
        if self.video_component and self.video_component.is_active(current_time):
            video_frame = self._render_video_component(current_time)
            if video_frame is not None:
                frame = self._composite_frames(frame, video_frame,
                                             self.video_component.position)

        # Render all active text blocks
        if self.lyrics_model:
            active_blocks = self._get_active_blocks(current_time)
            for block in active_blocks:
                text_frame = self._render_text_block(block, current_time)
                if text_frame is not None:
                    frame = self._composite_frames(frame, text_frame)

        return frame

    def _render_video_component(self, current_time: float) -> Optional[np.ndarray]:
        """Render video component at given time.

        Args:
            current_time: Current time in seconds

        Returns:
            Array numpy RGBA or None if error
        """
        # TODO: Implement video frame extraction using FFmpeg
        # This will be implemented in Phase 3
        return None

    def _render_text_block(self, block, current_time: float) -> Optional[np.ndarray]:
        """Render a text block at given time.

        Args:
            block: LyricBlock to render
            current_time: Current time in seconds

        Returns:
            Array numpy RGBA or None if error
        """
        if not self.lyrics_model:
            return None

        # Get block styles
        styles = self.lyrics_model.resolve_block_styles(block)

        # Calculate block progress (0.0-1.0)
        block_duration = max(block.duration(), 0.001)
        block_progress = (current_time - block.start_time) / block_duration
        block_progress = max(0.0, min(1.0, block_progress))

        # Extract style parameters
        font_family = styles.get("font_family", "Arial")
        font_size = styles.get("font_size", 48)
        text_color = self._parse_color(styles.get("text_color", "#FFFFFF"))
        position = self._calculate_position(styles.get("position", "Abajo"))
        stroke_color = (0, 0, 0)
        stroke_width = 2
        effects_config = styles.get("effects", {})

        # Calculate effects
        effects = self._calculate_effects(effects_config, block_progress, block_duration)

        # Render text using OpenGL renderer
        try:
            frame = self.text_renderer.render_text(
                text=block.text,
                font_family=font_family,
                font_size=font_size,
                color=text_color,
                position=position,
                stroke_color=stroke_color,
                stroke_width=stroke_width,
                effects=effects,
            )
            return frame
        except Exception as e:
            logger.error(f"Error rendering text block: {e}", exc_info=True)
            return None

    def _get_active_blocks(self, current_time: float) -> List:
        """Get active blocks at given time.

        Args:
            current_time: Current time in seconds

        Returns:
            List of active LyricBlocks
        """
        if not self.lyrics_model:
            return []

        active = []
        for block in self.lyrics_model.get_blocks():
            if block.start_time <= current_time <= block.end_time:
                active.append(block)
        return active

    def _composite_frames(self, base_frame: np.ndarray, overlay_frame: np.ndarray,
                         position: Tuple[int, int] = (0, 0)) -> np.ndarray:
        """Composite overlay frame over base frame.

        Args:
            base_frame: Base frame (modified in-place)
            overlay_frame: Overlay frame to composite
            position: Position (x, y) for overlay (default: top-left)

        Returns:
            Composited frame
        """
        if overlay_frame is None or overlay_frame.size == 0:
            return base_frame

        overlay_height, overlay_width = overlay_frame.shape[:2]
        x, y = position

        # Calculate valid region
        x_start = max(0, x)
        y_start = max(0, y)
        x_end = min(self.width, x + overlay_width)
        y_end = min(self.height, y + overlay_height)

        if x_start >= x_end or y_start >= y_end:
            return base_frame  # Overlay is outside canvas

        # Calculate offsets in overlay
        overlay_x_start = x_start - x
        overlay_y_start = y_start - y
        overlay_x_end = overlay_x_start + (x_end - x_start)
        overlay_y_end = overlay_y_start + (y_end - y_start)

        # Extract regions
        base_region = base_frame[y_start:y_end, x_start:x_end]
        overlay_region = overlay_frame[overlay_y_start:overlay_y_end,
                                      overlay_x_start:overlay_x_end]

        # Alpha compositing
        overlay_alpha = overlay_region[:, :, 3].astype(np.float32) / 255.0
        base_alpha = base_region[:, :, 3].astype(np.float32) / 255.0

        combined_alpha = overlay_alpha + base_alpha * (1 - overlay_alpha)

        # Composite RGB channels
        for i in range(3):
            overlay_channel = overlay_region[:, :, i].astype(np.float32)
            base_channel = base_region[:, :, i].astype(np.float32)
            combined_channel = overlay_channel * overlay_alpha + base_channel * (1 - overlay_alpha)
            base_region[:, :, i] = np.clip(combined_channel, 0, 255).astype(np.uint8)

        # Update alpha
        base_region[:, :, 3] = np.clip(combined_alpha * 255, 0, 255).astype(np.uint8)

        return base_frame

    def _parse_color(self, color_str: str) -> Tuple[int, int, int]:
        """Parse color from hex string.

        Args:
            color_str: Color in format "#RRGGBB" or "#RGB"

        Returns:
            RGB tuple (0-255)
        """
        color_str = color_str.strip().lstrip("#")
        if len(color_str) == 6:
            r = int(color_str[0:2], 16)
            g = int(color_str[2:4], 16)
            b = int(color_str[4:6], 16)
        elif len(color_str) == 3:
            r = int(color_str[0] * 2, 16)
            g = int(color_str[1] * 2, 16)
            b = int(color_str[2] * 2, 16)
        else:
            r, g, b = 255, 255, 255
        return (r, g, b)

    def _calculate_position(self, position_config) -> Tuple[int, int]:
        """Calculate position (x, y) from configuration.

        Args:
            position_config: Position config (string, dict, or percentage)

        Returns:
            Tuple (x, y) in pixels
        """
        if isinstance(position_config, dict):
            x_percent = max(0, min(100, position_config.get("x", 50)))
            y_percent = max(0, min(100, position_config.get("y", 50)))
            x = int((x_percent / 100.0) * self.width)
            y = int((y_percent / 100.0) * self.height)
            return (x, y)
        elif isinstance(position_config, str):
            position_lower = position_config.lower()
            if position_lower in ("centro", "center"):
                return (self.width // 2, self.height // 2)
            elif position_lower in ("arriba", "top"):
                margin = max(20, int(self.height * 0.05))
                return (self.width // 2, margin)
            elif position_lower in ("abajo", "bottom"):
                margin = max(50, int(self.height * 0.08))
                return (self.width // 2, self.height - margin)
            else:
                return (self.width // 2, self.height // 2)
        else:
            return (self.width // 2, self.height // 2)

    def _calculate_effects(self, effects_config: dict, block_progress: float,
                          block_duration: float) -> dict:
        """Calculate effects based on time and block progress.

        Args:
            effects_config: Effects configuration
            block_progress: Block progress (0.0-1.0)
            block_duration: Block duration in seconds

        Returns:
            Dictionary with calculated effects
        """
        effects = {}

        # Fade in/out
        fade_in_duration = effects_config.get("fade_in", 0.0)
        fade_out_duration = effects_config.get("fade_out", 0.0)

        if fade_in_duration > 0 or fade_out_duration > 0:
            fade_progress = 1.0

            if fade_in_duration > 0 and block_progress < (fade_in_duration / block_duration):
                fade_progress = block_progress / (fade_in_duration / block_duration)

            fade_out_start = 1.0 - (fade_out_duration / block_duration)
            if fade_out_duration > 0 and block_progress > fade_out_start:
                fade_progress = (1.0 - block_progress) / (fade_out_duration / block_duration)

            effects["fade_progress"] = max(0.0, min(1.0, fade_progress))

        # Slide effect
        slide_type = effects_config.get("slide")
        if slide_type:
            effects["slide"] = slide_type
            effects["slide_progress"] = block_progress

        # Highlight effect
        highlight_config = effects_config.get("highlight")
        if highlight_config:
            effects["highlight"] = highlight_config
            highlight_start = highlight_config.get("start_time", 0.0)
            highlight_end = highlight_config.get("end_time", 1.0)

            if block_progress < highlight_start:
                effects["highlight_progress"] = 0.0
            elif block_progress > highlight_end:
                effects["highlight_progress"] = 1.0
            else:
                highlight_range = highlight_end - highlight_start
                if highlight_range > 0:
                    effects["highlight_progress"] = (block_progress - highlight_start) / highlight_range
                else:
                    effects["highlight_progress"] = 0.0

        return effects

    def cleanup(self):
        """Clean up resources."""
        if self.text_renderer:
            self.text_renderer.cleanup()
        logger.debug("CanvasRenderer cleaned up")
```

**Tareas:**
- [x] Crear archivo `src/core/canvas_renderer.py`
- [x] Implementar clase `CanvasRenderer`
- [x] Implementar métodos de composición
- [x] Integrar con `OpenGLTextRenderer`
- [ ] Agregar tests básicos (opcional, puede hacerse después)

**Archivos creados:**
- `src/core/canvas_renderer.py` ✅

**Archivos modificados:**
- `src/core/__init__.py` ✅ (exporta `CanvasRenderer`, `CanvasRendererError`, `CanvasComponent`, `VideoComponent`, `AudioComponent`)

---

### Fase 3: Implementar Renderizado de Video como Componente (2-3 días)

#### 3.1 Crear `src/core/video_component_renderer.py`

**Responsabilidades:**
- Extraer frames de video usando FFmpeg
- Convertir frames a arrays numpy
- Manejar sincronización temporal
- Optimizar para renderizado en tiempo real

**Estructura:**
```python
"""Video component renderer for canvas.

This module handles extraction and rendering of video frames
as components within the canvas.
"""

from __future__ import annotations

import logging
import subprocess
import tempfile
from pathlib import Path
from typing import Optional, Tuple
import numpy as np
from PIL import Image

from src.utils.media_utils import get_duration, get_video_resolution

logger = logging.getLogger(__name__)


class VideoComponentRenderer:
    """Renderer for video components in canvas."""

    def __init__(self, video_path: str):
        """Initialize video component renderer.

        Args:
            video_path: Path to video file
        """
        self.video_path = video_path
        self.duration = get_duration(video_path)
        self.resolution = get_video_resolution(video_path) or (1920, 1080)
        logger.info(f"VideoComponentRenderer initialized: {video_path}")

    def extract_frame(self, time: float, output_size: Optional[Tuple[int, int]] = None) -> Optional[np.ndarray]:
        """Extract frame at given time using FFmpeg.

        Args:
            time: Time in seconds
            output_size: Output size (width, height) or None for original

        Returns:
            Array numpy RGBA or None if error
        """
        # Use FFmpeg to extract frame
        # This will be implemented using subprocess
        # TODO: Implement frame extraction
        pass
```

**Tareas:**
- [x] Crear archivo `src/core/video_component_renderer.py`
- [x] Implementar extracción de frames con FFmpeg
- [x] Implementar conversión a arrays numpy
- [x] Integrar con `CanvasRenderer`
- [x] Optimizar para renderizado en tiempo real (cache LRU implementado)

**Archivos creados:**
- `src/core/video_component_renderer.py` ✅

**Archivos modificados:**
- `src/core/canvas_renderer.py` ✅ (integra `VideoComponentRenderer` en `_render_video_component()`)
- `src/core/__init__.py` ✅ (exporta `VideoComponentRenderer` y `VideoComponentRendererError`)

**Características implementadas:**
- Extracción de frames usando FFmpeg con subprocess
- Conversión de frames PNG a arrays numpy RGBA
- Cache LRU (Least Recently Used) para optimizar renderizado en tiempo real
- Manejo de errores robusto con timeouts y limpieza de recursos
- Soporte para redimensionamiento de frames según tamaño del componente

---

### Fase 4: Crear OpenGL Preview Widget (3-4 días)

#### 4.1 Crear `src/ui/components/video_preview/opengl_preview.py`

**Cambios Principales:**
- **CREAR**: Widget QOpenGLWidget desde cero
- **CREAR**: Integración con `CanvasRenderer`
- **CREAR**: Renderizado de canvas completo en `paintGL()`
- **CRÍTICO**: Implementar renderizado asíncrono para no bloquear UI

**Modificaciones:**
```python
# ANTES (solo texto):
def paintGL(self):
    # Renderizar solo texto como overlay
    composite_frame = np.zeros((video_height, video_width, 4), dtype=np.uint8)
    for block in active_blocks:
        block_frame = self._render_block_to_frame(block, self.current_time)
        self._composite_frames(composite_frame, block_frame)
    self._draw_frame_to_opengl(composite_frame)

# DESPUÉS (canvas completo):
def paintGL(self):
    # Renderizar canvas completo
    if self.canvas_renderer:
        frame = self.canvas_renderer.render_frame(self.current_time)
        self._draw_frame_to_opengl(frame)
```

**Tareas:**
- [ ] Crear archivo `src/ui/components/video_preview/opengl_preview.py`
- [ ] Implementar clase `OpenGLPreviewWidget` (QOpenGLWidget)
- [ ] Integrar con `CanvasRenderer`
- [ ] Implementar métodos de inicialización (`initializeGL()`, `resizeGL()`, `paintGL()`)
- [ ] Implementar método `update_time()` para actualizar tiempo de renderizado
- [ ] **Implementar renderizado asíncrono con QThread** (CRÍTICO - ver sección 4.2)
- [ ] Implementar throttling de actualizaciones (máximo 60 FPS)
- [ ] Implementar frame skipping si render es lento
- [ ] Probar renderizado de canvas completo (requiere ejecución de la aplicación)
- [ ] Verificar que UI no se bloquea durante renderizado

**Archivos a crear:**
- `src/ui/components/video_preview/opengl_preview.py`

**Archivos a modificar:**
- `src/ui/components/video_preview/__init__.py` (exportar `OpenGLPreviewWidget`)

#### 4.2 Implementar Renderizado Asíncrono (CRÍTICO)

**Objetivo:** El renderizado del canvas NO debe bloquear el thread principal de la UI.

**Estrategia Recomendada:**

```python
class CanvasRenderThread(QThread):
    """Thread para renderizar frames del canvas sin bloquear UI."""

    frame_ready = pyqtSignal(np.ndarray, float)  # frame, timestamp

    def __init__(self, canvas_renderer, parent=None):
        super().__init__(parent)
        self.canvas_renderer = canvas_renderer
        self.current_time = 0.0
        self._running = True
        self._lock = QMutex()

    def update_time(self, time: float):
        """Actualizar tiempo objetivo para renderizado."""
        with QMutexLocker(self._lock):
            self.current_time = time

    def stop(self):
        """Detener thread."""
        self._running = False
        self.wait()

    def run(self):
        """Loop principal de renderizado."""
        last_render_time = 0.0
        target_fps = 30.0  # Limitar a 30 FPS
        frame_time = 1.0 / target_fps

        while self._running:
            start_time = time.time()

            with QMutexLocker(self._lock):
                render_time = self.current_time

            # Renderizar frame
            try:
                frame = self.canvas_renderer.render_frame(render_time)
                if frame is not None:
                    self.frame_ready.emit(frame, render_time)
            except Exception as e:
                logger.error(f"Error rendering frame: {e}")

            # Throttling: esperar si renderizamos muy rápido
            elapsed = time.time() - start_time
            sleep_time = max(0, frame_time - elapsed)
            if sleep_time > 0:
                self.msleep(int(sleep_time * 1000))
```

**Integración en OpenGLPreviewWidget:**

```python
class OpenGLPreviewWidget(QOpenGLWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.canvas_renderer = None
        self.render_thread = None
        self.pending_frame = None
        self.pending_time = 0.0

    def set_canvas_renderer(self, renderer):
        """Configurar canvas renderer y iniciar thread de renderizado."""
        self.canvas_renderer = renderer
        if renderer:
            self.render_thread = CanvasRenderThread(renderer, self)
            self.render_thread.frame_ready.connect(self._on_frame_ready)
            self.render_thread.start()

    def update_time(self, current_time: float):
        """Actualizar tiempo - no bloquea, solo actualiza objetivo."""
        if self.render_thread:
            self.render_thread.update_time(current_time)

    def _on_frame_ready(self, frame: np.ndarray, timestamp: float):
        """Callback cuando frame está listo - se ejecuta en thread principal."""
        self.pending_frame = frame
        self.pending_time = timestamp
        self.update()  # Solicitar repaint (no bloquea)

    def paintGL(self):
        """Dibujar frame pendiente - debe ser rápido."""
        if self.pending_frame is not None:
            self._draw_frame_to_opengl(self.pending_frame)
            # No limpiar pending_frame aquí - se actualiza en _on_frame_ready

    def cleanup(self):
        """Limpiar recursos."""
        if self.render_thread:
            self.render_thread.stop()
            self.render_thread = None
```

**Consideraciones:**
- El thread de renderizado debe tener su propio contexto OpenGL o compartir el del widget correctamente
- Usar `makeCurrent()` y `doneCurrent()` apropiadamente
- Manejar casos donde el render es más lento que el target FPS (frame skipping automático)
- Limpiar thread al destruir widget

---

### Fase 5: Reemplazar Video Preview (1-2 días)

#### 5.1 Reemplazar `src/ui/components/video_preview/video_preview.py`

**⚠️ CRÍTICO: Mantener Compatibilidad con UI Existente**

Esta fase debe **mantener exactamente la misma interfaz pública** que el placeholder actual para que el resto de la UI siga funcionando sin cambios.

**Cambios Principales:**
- **REEMPLAZAR**: Placeholder actual con implementación completa
- **CREAR**: Integración con `OpenGLPreviewWidget`
- **CREAR**: Configurar `CanvasRenderer` con video/audio
- **CREAR**: Lógica de audio playback y controles
- **MANTENER**: Todas las señales y métodos públicos existentes

**Interfaz Pública que DEBE Mantenerse:**

```python
class VideoPreview(QWidget):
    # Señales (DEBEN mantenerse)
    position_changed = Signal(float)
    duration_changed = Signal(float)

    # Métodos públicos (DEBEN mantenerse)
    def load_file(self, file_path: str) -> None: ...
    def update_blocks(self, blocks_model: LyricsModel) -> None: ...
    def set_playback_speed(self, speed: float) -> None: ...
    def set_position(self, position: float) -> None: ...
    def play(self) -> None: ...
    def pause(self) -> None: ...
    def stop(self) -> None: ...
    def set_project_state(self, has_project: bool) -> None: ...

    # Propiedades (DEBEN mantenerse)
    @property
    def current_file_path(self) -> Optional[str]: ...
    @property
    def media_player(self) -> Optional[QMediaPlayer]: ...
```

**Implementación Interna (Nueva):**

```python
class VideoPreview(QWidget):
    def __init__(self):
        # Crear CanvasRenderer
        self.canvas_renderer = CanvasRenderer()

        # Crear OpenGLPreviewWidget
        self.opengl_widget = OpenGLPreviewWidget()
        self.opengl_widget.set_canvas_renderer(self.canvas_renderer)

        # Crear QMediaPlayer para audio playback
        self.media_player = QMediaPlayer()
        self.media_player.positionChanged.connect(self._on_position_changed)
        self.media_player.durationChanged.connect(self._on_duration_changed)

        # Layout
        layout = QVBoxLayout()
        layout.addWidget(self.opengl_widget)
        self.setLayout(layout)

    def load_file(self, file_path: str):
        """Mantener esta interfaz exactamente."""
        self.current_file_path = file_path

        # Configurar CanvasRenderer
        if es_video(file_path):
            self.canvas_renderer.set_video_component(file_path)
        else:
            self.canvas_renderer.set_audio_component(file_path)

        # Configurar media player
        self.media_player.setSource(QUrl.fromLocalFile(file_path))

    def update_blocks(self, blocks_model: LyricsModel):
        """Mantener esta interfaz exactamente."""
        self.canvas_renderer.set_lyrics_model(blocks_model)
        self.opengl_widget.update()

    # ... resto de métodos mantienen la misma interfaz
```

**Tareas:**
- [ ] Reemplazar placeholder con implementación completa
- [ ] **MANTENER** todas las señales públicas (`position_changed`, `duration_changed`)
- [ ] **MANTENER** todos los métodos públicos (`load_file`, `update_blocks`, `set_playback_speed`, `set_position`, `play`, `pause`, `stop`, `set_project_state`)
- [ ] **MANTENER** todas las propiedades públicas (`current_file_path`, `media_player`)
- [ ] Crear `CanvasRenderer` interno
- [ ] Crear `OpenGLPreviewWidget` interno
- [ ] Integrar `QMediaPlayer` para audio playback (sin video output)
- [ ] Conectar señales de `QMediaPlayer` a `OpenGLPreviewWidget.update_time()`
- [ ] Implementar método `_setup_video_preview()` para usar canvas completo
- [ ] Implementar método `_setup_audio_preview()` para usar canvas completo
- [ ] Probar que todas las integraciones con `MainWindow` siguen funcionando
- [ ] Probar preview con video y audio (requiere ejecución de la aplicación)

**Archivos a modificar:**
- `src/ui/components/video_preview/video_preview.py` (reemplazar placeholder completo, mantener interfaz pública)

**Verificación de Compatibilidad:**
- [ ] Verificar que `MainWindow` puede llamar a todos los métodos sin errores
- [ ] Verificar que todas las señales se emiten correctamente
- [ ] Verificar que `TimelineWidget` recibe `position_changed` y `duration_changed`
- [ ] Verificar que `ControlPanel` puede cargar archivos y cambiar velocidad
- [ ] Verificar que `LyricsEditor` puede actualizar bloques

---

### Fase 6: Crear FFmpeg Video Generator y Reemplazar Export Dialog (2-3 días)

#### 6.1 Crear `src/core/ffmpeg_video_generator.py`

**Cambios Principales:**
- **CREAR**: Clase `FFmpegVideoGenerator` desde cero
- **CREAR**: Integración con `CanvasRenderer`
- **CREAR**: Renderizado de frames del canvas completo
- **CREAR**: Lógica de combinación con FFmpeg

#### 6.2 Reemplazar `src/ui/dialogs/export_video_dialog.py`

**⚠️ CRÍTICO: Mantener Compatibilidad con UI Existente**

Esta fase debe **mantener la misma interfaz pública** que el placeholder actual.

**Interfaz Pública que DEBE Mantenerse:**

```python
class ExportVideoDialog(QDialog):
    def __init__(self, parent=None, project_manager=None, lyrics_model=None):
        """Constructor debe aceptar estos parámetros."""
        super().__init__(parent)
        # ...

    def exec(self) -> int:
        """Mostrar diálogo. DEBE mantenerse."""
        return super().exec()
```

**Implementación Interna (Nueva):**

```python
class ExportVideoDialog(QDialog):
    def __init__(self, parent=None, project_manager=None, lyrics_model=None):
        super().__init__(parent)

        # Crear CanvasRenderer (mismo que preview)
        self.canvas_renderer = CanvasRenderer()
        self.canvas_renderer.set_lyrics_model(lyrics_model)

        # Crear FFmpegVideoGenerator
        self.video_generator = FFmpegVideoGenerator(
            canvas_renderer=self.canvas_renderer,
            # ... otros parámetros
        )

        # UI para configuración de export
        self._setup_ui()

    def _on_export_clicked(self):
        """Iniciar exportación."""
        # Usar FFmpegVideoGenerator para exportar
        self.video_generator.generate_video(...)
```

**Modificaciones:**
```python
# ANTES:
def _render_frame(self, active_blocks, current_time, video_size):
    # Renderizar solo texto
    frame = np.zeros((height, width, 4), dtype=np.uint8)
    for block in active_blocks:
        # Renderizar texto del bloque
        pass
    return frame

# DESPUÉS:
def _render_frame(self, current_time):
    # Renderizar canvas completo usando CanvasRenderer
    return self.canvas_renderer.render_frame(current_time)
```

**Tareas Fase 6.1 (FFmpegVideoGenerator):**
- [ ] Crear archivo `src/core/ffmpeg_video_generator.py`
- [ ] Implementar clase `FFmpegVideoGenerator`
- [ ] Integrar con `CanvasRenderer`
- [ ] Implementar método `generate_video()`
- [ ] Implementar método `_render_frames()` que usa `CanvasRenderer`
- [ ] Implementar método `_combine_with_ffmpeg()` para combinar frames
- [ ] Configurar `CanvasRenderer` con video/audio
- [ ] Probar export con canvas completo
- [ ] Verificar que export = preview

**Tareas Fase 6.2 (ExportVideoDialog):**
- [ ] Reemplazar placeholder con implementación completa
- [ ] **MANTENER** interfaz pública del constructor (`parent`, `project_manager`, `lyrics_model`)
- [ ] **MANTENER** método `exec()` para mostrar diálogo
- [ ] Crear UI para configuración de export (resolución, calidad, formato, etc.)
- [ ] Integrar con `FFmpegVideoGenerator`
- [ ] Crear `CanvasRenderer` interno (mismo que preview)
- [ ] Implementar progress bar para mostrar progreso de export
- [ ] Implementar cancelación de export
- [ ] Probar que `MainWindow._on_export_video_requested()` sigue funcionando

**Archivos a crear:**
- `src/core/ffmpeg_video_generator.py`

**Archivos a modificar:**
- `src/core/__init__.py` (exportar `FFmpegVideoGenerator`)
- `src/ui/dialogs/export_video_dialog.py` (reemplazar placeholder completo, mantener interfaz pública)

**Verificación de Compatibilidad:**
- [ ] Verificar que `MainWindow._on_export_video_requested()` puede crear y mostrar el diálogo
- [ ] Verificar que el diálogo acepta los parámetros correctos
- [ ] Verificar que el export funciona correctamente

---

### Fase 7: Testing y Validación (2-3 días)

#### 7.1 Testing Funcional

**Tareas:**
- [ ] Probar preview con video
- [ ] Probar preview con audio
- [ ] Probar preview con textos
- [ ] Probar export con video
- [ ] Probar export con audio
- [ ] Verificar que preview = export (comparar frames)

#### 7.2 Testing de Compatibilidad Visual

**Tareas:**
- [ ] Comparar frames de preview y export
- [ ] Verificar que sean idénticos (píxel perfecto)
- [ ] Probar con diferentes resoluciones
- [ ] Probar con diferentes efectos
- [ ] Probar con diferentes estilos

#### 7.3 Testing de Performance

**Tareas:**
- [ ] Medir FPS del preview
- [ ] Medir tiempo de export
- [ ] Optimizar si es necesario
- [ ] Verificar uso de memoria

---

### Fase 8: Limpieza y Documentación (1 día)

#### 8.1 Limpieza de Código

**Tareas:**
- [ ] Eliminar código obsoleto
- [ ] Limpiar imports no usados
- [ ] Refactorizar si es necesario
- [ ] Actualizar comentarios

#### 8.2 Documentación

**Tareas:**
- [ ] Actualizar `GUIA_DESARROLLO.md`
- [ ] Documentar nueva arquitectura
- [ ] Agregar ejemplos de uso
- [ ] Actualizar README si es necesario

---

## Estimación de Tiempo Total

| Fase | Descripción | Tiempo Estimado |
|------|-------------|-----------------|
| Fase 0 | Crear OpenGL Text Renderer | 3-4 días |
| Fase 1 | Preparación y Análisis | 1 día |
| Fase 2 | Crear Canvas Renderer | 3-4 días |
| Fase 3 | Renderizado de Video | 2-3 días |
| Fase 4 | Crear OpenGL Preview + Async Rendering | 3-4 días |
| Fase 5 | Reemplazar Video Preview | 1-2 días |
| Fase 6 | Crear FFmpeg Generator | 2-3 días |
| Fase 7 | Testing y Validación | 2-3 días |
| Fase 8 | Limpieza y Documentación | 1 día |
| **TOTAL** | | **18-26 días** |

---

## Riesgos y Mitigaciones

### Riesgo 1: Performance del Preview (CRÍTICO)

**Riesgo:** Renderizar canvas completo puede ser más lento que overlay y bloquear la aplicación.

**Mitigación (PRIORITARIA):**
- **Renderizado asíncrono**: Usar QThread para renderizado fuera del thread principal
- **Cache agresivo**: Cache LRU para frames de video y texto renderizado
- **Throttling de actualizaciones**: Limitar actualizaciones a 30-60 FPS máximo
- **Resolución adaptativa**: Preview puede usar resolución más baja (720p) que export (1080p)
- **Lazy rendering**: Solo renderizar cuando el widget es visible
- **Debouncing**: Evitar múltiples renders simultáneos
- **Texturas OpenGL**: Usar texturas OpenGL directamente en lugar de arrays numpy cuando sea posible
- **Frame skipping**: Si el render es muy lento, saltar frames intermedios en preview

### Riesgo 2: Compatibilidad Visual

**Riesgo:** Preview y export pueden diferir.

**Mitigación:**
- Usar exactamente el mismo `CanvasRenderer` en ambos
- Verificar frames con tests automatizados
- Comparar píxel por píxel en testing

### Riesgo 3: Complejidad de Implementación

**Riesgo:** Implementación puede ser más compleja de lo esperado.

**Mitigación:**
- Implementar por fases
- Testing continuo
- Revisar código frecuentemente

---

## Criterios de Éxito

✅ **Preview muestra canvas completo** (fondo + video/audio + textos)

✅ **Export genera video idéntico al preview** (píxel perfecto)

✅ **Performance aceptable** (preview a 30+ FPS, export en tiempo razonable)

✅ **Todas las funcionalidades existentes funcionan** (efectos, estilos, posicionamiento)

✅ **Código limpio y mantenible** (documentado, testeado, refactorizado)

---

## Próximos Pasos

1. **Revisar este plan** y hacer ajustes si es necesario
2. **Crear branch de desarrollo**: `feature/canvas-base-architecture`
3. **Comenzar con Fase 1**: Preparación y Análisis
4. **Implementar por fases**: Seguir el plan paso a paso
5. **Testing continuo**: Probar cada fase antes de continuar

---

## Optimizaciones de Performance para Preview

### Principio Fundamental: Preview NO debe bloquear la aplicación

**Estrategias de Implementación:**

1. **Renderizado Asíncrono con QThread**
   - El renderizado del canvas debe ejecutarse en un thread separado
   - Usar signals/slots para comunicar entre threads
   - El thread principal solo actualiza la UI cuando hay un frame listo

2. **Cache Inteligente**
   - **Video frames**: Cache LRU con límite de memoria (ej: 100-200 MB)
   - **Texto renderizado**: Cache de bloques de texto ya renderizados
   - **Invalidación**: Limpiar cache cuando cambian estilos o efectos

3. **Throttling y Frame Skipping**
   - Limitar actualizaciones a máximo 60 FPS (o 30 FPS si es necesario)
   - Si el render tarda más de 16ms (60 FPS), saltar el siguiente frame
   - Usar QTimer para controlar frecuencia de actualización

4. **Resolución Adaptativa**
   - Preview puede renderizar a 720p o 480p para mejor performance
   - Export siempre usa resolución completa (1080p o la configurada)
   - Escalar el preview renderizado al tamaño del widget

5. **Lazy Loading y Rendering**
   - Solo renderizar cuando el widget es visible
   - Pausar renderizado cuando la ventana está minimizada
   - Cargar frames de video solo cuando se necesitan (no precargar todo)

6. **Optimizaciones de OpenGL**
   - Usar VBOs (Vertex Buffer Objects) para geometría reutilizable
   - Usar texturas OpenGL directamente en lugar de convertir arrays numpy
   - Minimizar cambios de estado OpenGL (shaders, texturas, etc.)
   - Usar framebuffers para composición cuando sea posible

7. **Procesamiento de Video Optimizado**
   - Usar FFmpeg con hardware acceleration cuando esté disponible
   - Extraer frames en chunks (no uno por uno)
   - Pre-cargar frames cercanos al tiempo actual (prefetch)

## Tecnologías Adicionales para Mejor Performance

### Opciones a Considerar:

1. **QThreadOpenGLWidget (qthreadopenglwidget)**
   - Biblioteca que proporciona QThreadOpenGLWidget
   - Renderizado en thread separado automáticamente
   - Similar API a QOpenGLWidget pero no bloquea UI
   - **Recomendación**: Evaluar si vale la pena la dependencia adicional

2. **FFmpeg Hardware Acceleration**
   - Usar `-hwaccel auto` o específico (cuda, videotoolbox, etc.)
   - Acelera extracción de frames de video significativamente
   - **Recomendación**: Implementar con fallback a software

3. **NumPy Optimizations**
   - Usar operaciones vectorizadas en lugar de loops
   - Considerar usar `numba` para JIT compilation de funciones críticas
   - **Recomendación**: Solo si hay cuellos de botella medidos

4. **OpenGL ES 2.0/3.0**
   - Usar versiones más modernas de OpenGL si están disponibles
   - Mejor soporte de shaders y texturas
   - **Recomendación**: Ya se usa implícitamente con QOpenGLWidget

5. **Memory Mapping para Video**
   - Usar mmap para acceso eficiente a frames de video grandes
   - **Recomendación**: Solo si hay problemas de memoria

### Prioridad de Implementación:

1. **ALTA**: Renderizado asíncrono (QThread) - **CRÍTICO para no bloquear UI**
2. **ALTA**: Cache LRU para frames de video - **CRÍTICO para performance**
3. **MEDIA**: Throttling y frame skipping - **IMPORTANTE para fluidez**
4. **MEDIA**: Resolución adaptativa para preview - **IMPORTANTE para performance**
5. **BAJA**: Otras optimizaciones según necesidad medida

## Notas Adicionales

- ⚠️ **ESTADO REAL**: El proyecto está en estado inicial. Todos los componentes deben crearse desde cero.
- ⚠️ **FASE 0 OBLIGATORIA**: `OpenGLTextRenderer` debe crearse PRIMERO (Fase 0) antes de `CanvasRenderer` (Fase 2).
- Si hay problemas con el renderizado de video, se puede usar una implementación simplificada inicialmente
- El testing es crítico para garantizar que preview = export
- Se recomienda hacer commits frecuentes por fase
- **IMPORTANTE**: El preview debe ser performante y NO bloquear la aplicación - esto es prioritario
- El canvas base usa proporciones 16:9, no necesariamente 1920x1080 exacto
- Los placeholders actuales (`VideoPreview`, `ExportVideoDialog`) deben reemplazarse completamente

---

## Instrucciones Específicas para el Asistente de IA

### Sobre Agregar Instrucciones Permanentes

**Pregunta:** ¿Si agrego instrucciones específicas en este MD sin hacer quote, las obedecerías?

**Respuesta:**

**NO automáticamente** - Si agregas instrucciones en este archivo sin hacer `@PLAN_CANVAS_BASE.md` o quote explícito, **NO las veré automáticamente** en conversaciones futuras. Solo veo el contenido cuando:
1. Haces quote explícito del archivo (`@PLAN_CANVAS_BASE.md`)
2. El archivo está abierto en tu editor
3. Lo mencionas específicamente en tu mensaje

**Opciones Recomendadas:**

1. **Archivo `.cursorrules` o similar** (MEJOR OPCIÓN)
   - Cursor puede leer automáticamente archivos como `.cursorrules`, `.cursor/instructions.md`, o similares
   - Las instrucciones se aplican automáticamente a todas las conversaciones
   - **Recomendación**: Crear `INSTRUCCIONES_IA.md` o `.cursorrules` en la raíz del proyecto

2. **Memoria de Cursor** (BUENA OPCIÓN)
   - Usar la función de "memoria" de Cursor para guardar preferencias
   - Se aplica automáticamente en futuras conversaciones
   - **Recomendación**: Guardar instrucciones importantes como memorias

3. **Archivo separado con quote** (OPCIÓN VÁLIDA)
   - Crear `INSTRUCCIONES_IA.md` y hacer `@INSTRUCCIONES_IA.md` cuando las necesites
   - Tienes control explícito sobre cuándo aplicarlas
   - **Recomendación**: Si prefieres control manual

4. **En este MD con quote** (FUNCIONA PERO MENOS IDEAL)
   - Puedes agregar instrucciones aquí y hacer `@PLAN_CANVAS_BASE.md` cuando las necesites
   - Requiere quote explícito cada vez
   - **Recomendación**: Solo si las instrucciones están muy relacionadas con este plan

**Mi Recomendación:**
- Crear `INSTRUCCIONES_IA.md` en la raíz del proyecto con tus preferencias
- O usar la función de memoria de Cursor para instrucciones importantes
- Este archivo (`PLAN_CANVAS_BASE.md`) es mejor para documentación técnica del plan, no para instrucciones generales

**Ejemplo de `INSTRUCCIONES_IA.md`:**
```markdown
# Instrucciones para el Asistente de IA

## Preferencias Generales
- Siempre priorizar performance del preview
- No bloquear la UI bajo ninguna circunstancia
- Usar proporciones 16:9 para canvas, no necesariamente 1920x1080
- Partir de base limpia (componentes obsoletos eliminados)

## Estilo de Código
- Preferir código asíncrono para operaciones pesadas
- Usar QThread para renderizado
- Implementar cache agresivo para frames de video

## Testing
- Verificar que UI no se bloquea durante renderizado
- Medir FPS del preview (objetivo: 30+ FPS)
- Comparar preview vs export (deben ser idénticos)
```
