# Plan de Acción: Implementación de Arquitectura Canvas Base

## Decisión Arquitectónica

**Arquitectura Decidida: Canvas Base con Composición de Componentes**

**Stack Tecnológico:**
- **PySide6** (Qt for Python): Framework de UI
- **QOpenGLWidget**: Preview acelerado por GPU
- **OpenGL + FreeType**: Renderizado de texto y componentes
- **FFmpeg**: Export final rápido y preciso

**Decisión Fundamental:** La aplicación usará un **canvas base fijo (1920x1080)** donde todos los componentes (video, audio, textos) se compondrán. Esto garantiza que el preview y el export sean **idénticos**, ya que ambos usan el mismo motor de renderizado (OpenGL) y la misma lógica de composición.

---

## Resumen Ejecutivo

Este documento describe el plan de implementación para reestructurar EasyKaraoke y adoptar una arquitectura de **canvas base** donde:

1. **Canvas Base 1920x1080**: Fondo fijo donde se compone todo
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

### Arquitectura Actual (Incorrecta)

```
┌─────────────────────────────────────────┐
│  PREVIEW ACTUAL                         │
├─────────────────────────────────────────┤
│  1. Video/Audio Original                │
│     └─> QVideoWidget (video)            │
│     └─> Waveform (audio)                │
│                                          │
│  2. Subtítulos como OVERLAY             │
│     └─> OpenGLPreviewWidget (transparente)│
│     └─> Renderiza SOLO texto            │
│     └─> Se superpone sobre video        │
│                                          │
│  ❌ NO hay canvas base fijo              │
│  ❌ NO se compone todo en un canvas      │
│  ❌ El video original se muestra tal cual│
└─────────────────────────────────────────┘
```

### Problemas Identificados

- ❌ El video/audio se muestra directamente, no como componente
- ❌ Los subtítulos son un overlay transparente sobre el video
- ❌ No hay un "canvas base" donde se componga todo
- ❌ El preview no refleja exactamente cómo será el video final exportado
- ❌ Preview y export pueden diferir visualmente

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
│  CANVAS BASE 1920x1080                                  │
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

### Componentes a Crear/Modificar

**NUEVOS Componentes:**

1. **Canvas Renderer** (`src/core/canvas_renderer.py`):
   - **NUEVO**: Sistema de composición de canvas completo
   - **NUEVO**: Manejo de componentes (video, audio, textos)
   - **NUEVO**: Renderizado frame por frame con OpenGL
   - **USA**: `OpenGLTextRenderer` para renderizado de texto

2. **Video Component Renderer** (`src/core/video_component_renderer.py`):
   - **NUEVO**: Renderizado de video como componente dentro del canvas
   - **NUEVO**: Extracción de frames de video usando FFmpeg
   - **NUEVO**: Conversión a texturas OpenGL

**MODIFICAR Componentes Existentes:**

3. **OpenGL Preview Widget** (`src/ui/components/video_preview/opengl_preview.py`):
   - **MODIFICAR**: Usar `CanvasRenderer` en lugar de solo texto
   - **MODIFICAR**: Renderizar canvas completo en `paintGL()`
   - **ELIMINAR**: Lógica de overlay transparente

4. **Video Preview** (`src/ui/components/video_preview/video_preview.py`):
   - **MODIFICAR**: Eliminar overlay transparente
   - **MODIFICAR**: Mostrar canvas completo
   - **MANTENER**: Lógica de audio playback y controles

5. **FFmpeg Video Generator** (`src/core/ffmpeg_video_generator.py`):
   - **MODIFICAR**: Usar `CanvasRenderer` (mismo que preview)
   - **MODIFICAR**: Renderizar frames del canvas completo
   - **MANTENER**: Lógica de combinación con FFmpeg

### Principio de Compatibilidad Visual

**Garantía Fundamental:** Tanto el preview (QOpenGLWidget) como el export (FFmpeg con frames OpenGL) usan **exactamente el mismo `CanvasRenderer`**:
- Mismo canvas base (1920x1080)
- Misma lógica de composición
- Mismo OpenGLTextRenderer para textos
- Mismo renderizado de video como componente
- Mismos efectos y estilos

Esto garantiza que el preview y el export sean **idénticos** (píxel perfecto).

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

#### 1.2 Documentar Dependencias Actuales

**Tareas:**
- [x] Listar todos los componentes que usan `OpenGLPreviewWidget`
- [x] Listar todos los componentes que usan `OpenGLTextRenderer`
- [x] Identificar puntos de integración
- [x] Documentar flujo actual de renderizado

**Archivos a revisar:**
- `src/ui/components/video_preview/opengl_preview.py`
- `src/ui/components/video_preview/video_preview.py`
- `src/core/opengl_renderer.py`
- `src/core/ffmpeg_video_generator.py`

**Componentes que usan `OpenGLPreviewWidget`:**

1. **`VideoPreview`** (`src/ui/components/video_preview/video_preview.py`)
   - **Uso**: Widget principal de preview que contiene `OpenGLPreviewWidget` como overlay transparente
   - **Integración**:
     - Crea instancia de `OpenGLPreviewWidget` en `_setup_video_preview()` (línea 252) y `_setup_audio_preview()` (línea 336)
     - Para video: `OpenGLPreviewWidget` se posiciona como overlay sobre `QVideoWidget`
     - Para audio: `OpenGLPreviewWidget` se muestra junto con waveform widget
   - **Señales conectadas**:
     - `update_blocks()` (línea 802): Actualiza el modelo de letras en `OpenGLPreviewWidget`
     - `_update_subtitle_display()` (línea 822): Actualiza tiempo de renderizado
     - `_on_position_changed()` (línea 592): Sincroniza tiempo con playback
   - **Usado en**: `MainWindow` (`src/ui/main_window.py`, línea 106)

**Componentes que usan `OpenGLTextRenderer`:**

1. **`OpenGLPreviewWidget`** (`src/ui/components/video_preview/opengl_preview.py`)
   - **Uso**: Renderiza subtítulos en tiempo real durante preview
   - **Integración**:
     - Crea instancia de `OpenGLTextRenderer` en `initializeGL()` (línea 106)
     - Usa `renderer.render_text()` en `_render_block_to_frame()` (línea 381)
     - Renderiza cada bloque activo y compone frames usando alpha blending
   - **Responsabilidades**:
     - Renderizar bloques activos según tiempo actual
     - Aplicar efectos (fade, slide, highlight)
     - Compositar múltiples bloques superpuestos
     - Dibujar frame final en contexto OpenGL del widget

2. **`FFmpegVideoGenerator`** (`src/core/ffmpeg_video_generator.py`)
   - **Uso**: Genera frames de video para exportación usando el mismo renderer que preview
   - **Integración**:
     - Crea instancia de `OpenGLTextRenderer` en `__init__()` (línea 88)
     - Usa `renderer.render_text()` en `_render_frame()` (línea 224) - TODO: implementación pendiente
     - Renderiza frames frame por frame y los guarda como imágenes PNG
     - Combina frames con video/audio usando FFmpeg
   - **Usado en**: `ExportVideoDialog` (`src/ui/dialogs/export_video_dialog.py`, línea 415)

**Puntos de Integración:**

1. **Preview de Video/Audio**:
   ```
   MainWindow
     └─> VideoPreview
           ├─> QVideoWidget (solo para video)
           └─> OpenGLPreviewWidget
                 └─> OpenGLTextRenderer
   ```
   - Flujo: `VideoPreview` actualiza tiempo → `OpenGLPreviewWidget` renderiza bloques activos → `OpenGLTextRenderer` genera frame → Se dibuja en widget OpenGL

2. **Exportación de Video**:
   ```
   ExportVideoDialog
     └─> FFmpegVideoGenerator
           └─> OpenGLTextRenderer
                 └─> Renderiza frames → Guarda PNGs → FFmpeg combina
   ```
   - Flujo: `FFmpegVideoGenerator` itera sobre tiempo → `OpenGLTextRenderer` renderiza cada frame → Guarda PNGs → FFmpeg combina con video/audio

3. **Modelo de Datos Compartido**:
   - Ambos flujos usan `LyricsModel` como fuente de datos
   - `VideoPreview.update_blocks()` pasa modelo a `OpenGLPreviewWidget`
   - `FFmpegVideoGenerator.__init__()` recibe modelo directamente

**Flujo Actual de Renderizado:**

**Preview (Tiempo Real):**
1. `VideoPreview` detecta cambio de posición de playback (`_on_position_changed()`)
2. Calcula tiempo actual en segundos
3. Llama a `OpenGLPreviewWidget.update_time(current_time)`
4. `OpenGLPreviewWidget.paintGL()` es invocado por Qt cuando necesita repintar
5. `_get_active_blocks()` obtiene bloques activos según tiempo
6. Para cada bloque activo:
   - `_render_block_to_frame()` llama a `OpenGLTextRenderer.render_text()`
   - Aplica efectos (fade, slide, highlight) según progreso del bloque
   - Obtiene estilos del modelo (`lyrics_model.resolve_block_styles()`)
7. Composita todos los frames de bloques usando alpha blending (`_composite_frames()`)
8. Dibuja frame compuesto en contexto OpenGL (`_draw_frame_to_opengl()`)
9. Widget se repinta automáticamente

**Exportación (Frame por Frame):**
1. `FFmpegVideoGenerator.generate_video()` inicia proceso
2. Calcula total de frames: `total_frames = int(duration * fps)`
3. Para cada frame (línea 203):
   - Calcula tiempo: `current_time = frame_num / fps`
   - `_get_active_blocks()` obtiene bloques activos
   - `_render_frame()` renderiza frame (TODO: implementación completa pendiente)
   - Guarda frame como PNG: `Image.fromarray(frame).save(frame_path)`
4. `_combine_with_ffmpeg()` combina frames con video/audio usando FFmpeg
5. FFmpeg genera video final con subtítulos superpuestos

**Características Clave del Flujo Actual:**

- **Renderizado Consistente**: Ambos flujos usan `OpenGLTextRenderer`, garantizando que preview y export sean visualmente idénticos
- **FreeType para Fuentes**: `OpenGLTextRenderer` usa FreeType (mismo que FFmpeg), asegurando compatibilidad de fuentes
- **Efectos Soportados**: Fade in/out, slide (left/right/up/down), highlight con interpolación de color
- **Composición Multi-bloque**: Soporta múltiples bloques superpuestos con alpha blending correcto
- **Sincronización Temporal**: Preview se actualiza en tiempo real (~30 FPS), export renderiza todos los frames

**Limitaciones Actuales:**

- `FFmpegVideoGenerator._render_frame()` está incompleto (línea 224-260)
- No hay renderizado de video base en canvas (solo texto)
- Efectos de slide "center" (zoom) no implementado (línea 708)
- Stroke rendering puede fallar si scipy no está disponible (fallback simple implementado)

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

    This class handles the composition of a fixed-size canvas (1920x1080)
    with video/audio components and text overlays. It uses OpenGL for
    rendering to ensure compatibility with the preview widget.
    """

    DEFAULT_WIDTH = 1920
    DEFAULT_HEIGHT = 1080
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

### Fase 4: Modificar OpenGL Preview Widget (2-3 días)

#### 4.1 Actualizar `src/ui/components/video_preview/opengl_preview.py`

**Cambios Principales:**
- Reemplazar lógica de solo texto con `CanvasRenderer`
- Renderizar canvas completo en `paintGL()`
- Eliminar lógica de overlay transparente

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
- [x] Modificar `OpenGLPreviewWidget` para usar `CanvasRenderer`
- [x] Eliminar lógica de overlay transparente (código antiguo completamente reemplazado)
- [x] Actualizar métodos de inicialización (ahora usa `CanvasRenderer`)
- [x] Actualizar métodos de actualización de tiempo (mantiene interfaz, usa `CanvasRenderer` internamente)
- [ ] Probar renderizado de canvas completo (requiere ejecución de la aplicación)

**Archivos modificados:**
- `src/ui/components/video_preview/opengl_preview.py` ✅ (reescrito completamente)
- `src/ui/components/video_preview/video_preview.py` ✅ (actualizado para usar `set_canvas_size()` y `set_video_path()`)

**Cambios principales:**
- Eliminada toda la lógica antigua de renderizado de texto individual
- Eliminados métodos: `_render_block_to_frame()`, `_composite_frames()`, `_calculate_effects()`, `_parse_color()`, `_calculate_position()`, `_get_active_blocks()`, `_draw_test_rectangle()`
- Reemplazado por uso directo de `CanvasRenderer.render_frame()`
- Nuevo método `set_video_path()` para configurar video en el canvas
- Método `set_canvas_size()` reemplaza `set_video_size()` (más semánticamente correcto)
- Código simplificado de ~690 líneas a ~350 líneas

---

### Fase 5: Modificar Video Preview (1-2 días)

#### 5.1 Actualizar `src/ui/components/video_preview/video_preview.py`

**Cambios Principales:**
- Eliminar overlay transparente
- Configurar `CanvasRenderer` con video/audio
- Mostrar canvas completo

**Modificaciones:**
```python
# ANTES:
# - QVideoWidget para video
# - OpenGLPreviewWidget como overlay transparente

# DESPUÉS:
# - Solo OpenGLPreviewWidget mostrando canvas completo
# - CanvasRenderer configurado con video/audio
```

**Tareas:**
- [x] Modificar `_setup_video_preview()` para usar canvas completo
- [x] Modificar `_setup_audio_preview()` para usar canvas completo
- [x] Configurar `CanvasRenderer` con video/audio components
- [x] Eliminar lógica de overlay (QVideoWidget y overlay completamente eliminados)
- [ ] Probar preview con video y audio (requiere ejecución de la aplicación)

**Archivos modificados:**
- `src/ui/components/video_preview/video_preview.py` ✅ (reescrito completamente)

**Cambios principales:**
- Eliminado `QVideoWidget` - ya no se necesita porque el video se renderiza en el canvas
- Eliminada toda la lógica de overlay (containers, posicionamiento manual, etc.)
- `_setup_video_preview()` ahora solo crea `OpenGLPreviewWidget` que renderiza el canvas completo
- `_setup_audio_preview()` simplificado - waveform es opcional, canvas es principal
- Media player ahora solo se usa para audio (no tiene video output)
- Código simplificado de ~835 líneas a ~650 líneas
- Eliminado código duplicado que existía en `_setup_audio_preview()`
- Eliminadas referencias a `_video_container`, `video_widget`, etc.

---

### Fase 6: Modificar FFmpeg Video Generator (2-3 días)

#### 6.1 Actualizar `src/core/ffmpeg_video_generator.py`

**Cambios Principales:**
- Usar `CanvasRenderer` en lugar de solo texto
- Renderizar frames del canvas completo
- Mantener lógica de combinación con FFmpeg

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

**Tareas:**
- [ ] Modificar `FFmpegVideoGenerator` para usar `CanvasRenderer`
- [ ] Actualizar método `_render_frames()`
- [ ] Configurar `CanvasRenderer` con video/audio
- [ ] Probar export con canvas completo
- [ ] Verificar que export = preview

**Archivos a modificar:**
- `src/core/ffmpeg_video_generator.py`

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
| Fase 1 | Preparación y Análisis | 1 día |
| Fase 2 | Crear Canvas Renderer | 3-4 días |
| Fase 3 | Renderizado de Video | 2-3 días |
| Fase 4 | Modificar OpenGL Preview | 2-3 días |
| Fase 5 | Modificar Video Preview | 1-2 días |
| Fase 6 | Modificar FFmpeg Generator | 2-3 días |
| Fase 7 | Testing y Validación | 2-3 días |
| Fase 8 | Limpieza y Documentación | 1 día |
| **TOTAL** | | **14-20 días** |

---

## Riesgos y Mitigaciones

### Riesgo 1: Performance del Preview

**Riesgo:** Renderizar canvas completo puede ser más lento que overlay.

**Mitigación:**
- Optimizar renderizado de video (usar texturas OpenGL)
- Cachear frames de video cuando sea posible
- Reducir resolución de preview si es necesario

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

## Notas Adicionales

- Este plan asume que `OpenGLTextRenderer` ya está implementado y funcionando
- Si hay problemas con el renderizado de video, se puede usar una implementación simplificada inicialmente
- El testing es crítico para garantizar que preview = export
- Se recomienda hacer commits frecuentes por fase
