# Plan: Sistema FFmpeg + ASS Subtítulos (Reemplazo Completo)

## 🎯 Objetivo Principal

**Reemplazar completamente** el sistema lento de CanvasRenderer+FreeType por un sistema de **subtítulos ASS + FFmpeg hardcoding** para lograr:

- ⚡ **Preview en 5-15 segundos** (vs 30+ segundos actuales)
- 🎬 **Export final igual de rápido** usando misma lógica
- 📏 **Dimensiones exactas 1920x1080** siempre mantenidas
- 🎨 **Efectos avanzados de subtítulos** (colores, posición, animaciones)

## 🚫 Lo Que Se Elimina Completamente

### Componentes Obsoletos (ELIMINAR)
```
src/core/canvas_renderer.py          # ❌ Todo el renderizado CPU frame-a-frame
src/core/opengl_renderer.py          # ❌ FreeType + OpenGL para texto
src/core/preview_generator.py        # ❌ Basado en CanvasRenderer lento
```

### Dependencias que Se Eliminan
- **FreeType** - Ya no se necesita renderizado de fonts per-frame
- **OpenGL para texto** - ASS maneja renderizado de texto
- **PIL/Pillow para texto** - FFmpeg maneja todo
- **Renderizado frame-a-frame** - FFmpeg procesa todo de una vez

## ✅ Lo Que Se Mantiene/Adapta

### Componentes Core (MANTENER)
```
src/models/lyrics.py                  # ✅ LyricsModel, LyricBlock (sin cambios)
src/core/video_component_renderer.py # ✅ Para video base (sin texto)
src/core/ffmpeg_video_generator.py   # ✅ Base class (modificar para ASS)
```

### UI Components (MODIFICAR)
```
src/ui/components/preview_panel.py    # 🔄 Adaptar para nuevo sistema
src/ui/dialogs/export_video_dialog.py # 🔄 Usar nuevo generador
src/ui/main_window.py                 # 🔄 Referencias menores
```

## 🏗️ Nueva Arquitectura

### Flujo Nuevo vs Anterior

**❌ Flujo Anterior (LENTO)**
```
Media File → CanvasRenderer → OpenGLTextRenderer → FreeType →
Frame RGBA → PIL Save → FFmpeg Encode → Video Final
  ↑ BOTTLENECK: Renderizado texto per-frame en CPU
```

**✅ Flujo Nuevo (RÁPIDO)**
```
Media File → ASS Subtitles File → FFmpeg Direct Hardcoding → Video Final
  ↑ FAST: FFmpeg maneja todo con GPU/optimizaciones nativas
```

### Componentes Principales Nuevos

#### 1. `ASS_SubtitleGenerator`
**Archivo**: `src/core/ass_subtitle_generator.py`

```python
class ASS_SubtitleGenerator:
    """Convierte LyricsModel a formato ASS con efectos avanzados."""

    def generate_ass_file(
        self,
        lyrics_model: LyricsModel,
        output_path: str,
        canvas_size: Tuple[int, int] = (1920, 1080)
    ) -> str:
        """Genera archivo .ass desde LyricsModel con soporte palabra-por-palabra."""

    def generate_word_level_ass(
        self,
        lyrics_model: LyricsModel,
        output_path: str,
        word_timings: Dict[str, List[Tuple[float, float]]],
        canvas_size: Tuple[int, int] = (1920, 1080)
    ) -> str:
        """Genera ASS con timing individual para cada palabra."""
```

**Funcionalidades**:
- ✅ Convierte `LyricBlock` → ASS `Dialogue` events
- ✅ Mapea estilos de proyecto → ASS `V4+ Styles`
- ✅ Convierte efectos → ASS tags (`\c`, `\pos`, `\move`, `\fade`, etc.)
- ✅ Maneja grupos de estilos → Multiple ASS styles
- ✅ Posicionamiento exacto en 1920x1080

#### 2. `FFmpeg_ASS_VideoGenerator`
**Archivo**: `src/core/ffmpeg_ass_video_generator.py`

```python
class FFmpeg_ASS_VideoGenerator:
    """Genera video usando FFmpeg + ASS subtítulos hardcodeados."""

    def generate_video(
        self,
        media_file: str,
        ass_file: str,
        output_path: str,
        *,
        resolution: Tuple[int, int] = (1920, 1080),
        fps: float = 30.0,
        quality_preset: str = "medium"  # "ultrafast" para preview
    ) -> bool:
```

**Comandos FFmpeg**:
```bash
# Preview (rápido, baja calidad)
ffmpeg -i input.mp4 -vf "scale=1920:1080,subtitles=subs.ass:force_style='Outline=0,Shadow=0'" \
       -r 15 -preset ultrafast -crf 30 -b:v 500k preview.mp4

# Export final (alta calidad, mismo comando con diferentes parámetros)
ffmpeg -i input.mp4 -vf "scale=1920:1080,subtitles=subs.ass" \
       -r 30 -preset medium -crf 18 -b:v 5000k final.mp4
```

#### 3. `PreviewGenerator_ASS` (NUEVO)
**Archivo**: `src/core/preview_generator_ass.py`

```python
class PreviewGenerator_ASS:
    """Preview generator usando ASS subtítulos (reemplazo de PreviewGenerator)."""

    # Configuración optimizada para preview
    PREVIEW_CONFIG = {
        "fps": 15,
        "preset": "ultrafast",
        "crf": 30,
        "bitrate": "500k",
        "audio_bitrate": "64k"
    }

    # Configuración para export final
    EXPORT_CONFIG = {
        "fps": 30,
        "preset": "medium",
        "crf": 18,
        "bitrate": "5000k",
        "audio_bitrate": "256k"
    }
```

## 🎨 Mapeo de Efectos: LyricsModel → ASS

### Estilos Básicos

| LyricsModel Style | ASS Equivalent | Ejemplo ASS |
|-------------------|----------------|-------------|
| `text_color: "#FF0000"` | `PrimaryColour` | `&H0000FF` |
| `font_family: "Arial"` | `Fontname` | `Arial` |
| `font_size: 48` | `Fontsize` | `48` |
| `position: "Abajo"` | `Alignment` | `2` (bottom center) |
| `stroke_width: 2` | `Outline` | `2` |
| `stroke_color: "#000000"` | `OutlineColour` | `&H000000` |

### Efectos Avanzados

| LyricsModel Effect | ASS Tag | Ejemplo ASS |
|--------------------|---------|-------------|
| `fade_in: 0.5` | `\fade` | `\fade(255,0,255,0,0,500,2500)` |
| `slide: "left"` | `\move` | `\move(100,100,200,100)` |
| `highlight: {...}` | `\c` + `\t` | `\c&HFF0000&\t(0,1000,\c&HFFFFFF&)` |
| `position: {"x": 50, "y": 20}` | `\pos` | `\pos(960,216)` |

### Ejemplo de Conversión

**LyricBlock (Python)**:
```python
block = LyricBlock(
    text="Hello World",
    start_time=1.0,
    end_time=4.0,
    styles={
        "text_color": "#FF0000",
        "font_size": 60,
        "position": {"x": 50, "y": 80},
        "effects": {
            "fade_in": 0.5,
            "slide": "left",
            "slide_distance_px": 100
        }
    }
)
```

**ASS Output**:
```ass
[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Default,Arial,60,&H0000FF,&H0000FF,&H0,&H0,0,0,0,0,100,100,0,0,1,2,0,2,10,10,10,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
Dialogue: 0,0:00:01.00,0:00:04.00,Default,,0,0,0,,{\fade(255,0,255,0,0,500,3500)\move(860,864,960,864)}Hello World
```

## 🔄 Sistema de Sincronización Automática ASS

### Auto-Sync Manager
**Archivo**: `src/core/ass_sync_manager.py`

```python
class ASS_SyncManager:
    """Gestiona la sincronización automática entre LyricsModel y archivos ASS."""

    def __init__(self):
        self.ass_file_cache: Dict[str, str] = {}
        self.last_model_hash: Optional[str] = None
        self.observers: List[callable] = []

    def register_model_observer(self, lyrics_model: LyricsModel):
        """Registra observador para cambios en el modelo."""
        lyrics_model.add_change_listener(self._on_model_changed)

    def _on_model_changed(self, change_type: str, data: dict):
        """Callback cuando cambia el modelo de letras."""
        if change_type in ["style_changed", "text_changed", "timing_changed", "word_timing_changed"]:
            self.mark_ass_dirty()
            self.regenerate_ass_if_needed()

    def regenerate_ass_if_needed(self) -> bool:
        """Regenera ASS solo si hay cambios."""
        current_hash = self.calculate_model_hash()
        if current_hash != self.last_model_hash:
            self.force_regenerate_ass()
            self.last_model_hash = current_hash
            return True
        return False
```

**Funcionalidades**:
- ✅ **Auto-detección de cambios** en estilos, texto, timing
- ✅ **Regeneración inteligente** solo cuando es necesario
- ✅ **Cache de archivos ASS** para evitar regeneraciones innecesarias
- ✅ **Notifications** a preview/export cuando ASS cambia
- ✅ **Debouncing** para evitar regeneraciones excesivas durante edición

## 🎤 Sistema de Timing Palabra-por-Palabra

### Extended LyricBlock Model
**Modificaciones a**: `src/models/lyrics.py`

```python
@dataclass
class WordTiming:
    """Timing individual para una palabra."""
    word: str
    start_time: float  # Segundos desde inicio del bloque
    end_time: float    # Segundos desde inicio del bloque
    effects: Dict[str, Any] = field(default_factory=dict)

@dataclass
class LyricBlock:
    """Bloque de letra extendido con timing palabra-por-palabra."""
    text: str
    start_time: float
    end_time: float
    styles: Dict[str, Any] = field(default_factory=dict)

    # NUEVO: Timing palabra por palabra
    word_timings: List[WordTiming] = field(default_factory=list)
    enable_word_effects: bool = False

    def get_word_at_time(self, time: float) -> Optional[WordTiming]:
        """Obtiene la palabra activa en un tiempo específico."""
        for word_timing in self.word_timings:
            word_start = self.start_time + word_timing.start_time
            word_end = self.start_time + word_timing.end_time
            if word_start <= time <= word_end:
                return word_timing
        return None

    def split_into_word_blocks(self) -> List['LyricBlock']:
        """Divide el bloque en sub-bloques por palabra (para ASS)."""
        if not self.word_timings:
            return [self]

        word_blocks = []
        for word_timing in self.word_timings:
            word_block = LyricBlock(
                text=word_timing.word,
                start_time=self.start_time + word_timing.start_time,
                end_time=self.start_time + word_timing.end_time,
                styles={**self.styles, **word_timing.effects}
            )
            word_blocks.append(word_block)
        return word_blocks
```

### ASS Karaoke Effects
**Funcionalidades extendidas en**: `src/core/ass_subtitle_generator.py`

```python
class ASS_KaraokeGenerator:
    """Generador especializado para efectos karaoke palabra-por-palabra."""

    def generate_karaoke_ass(
        self,
        lyric_block: LyricBlock,
        karaoke_style: str = "highlight"
    ) -> str:
        """Genera ASS con efectos karaoke por palabra."""

        if not lyric_block.word_timings:
            return self.generate_basic_ass(lyric_block)

        karaoke_lines = []

        if karaoke_style == "highlight":
            # Highlight palabra por palabra
            line = self._generate_highlight_karaoke(lyric_block)
        elif karaoke_style == "fill":
            # Fill progresivo palabra por palabra
            line = self._generate_fill_karaoke(lyric_block)
        elif karaoke_style == "outline":
            # Outline parpadeante palabra por palabra
            line = self._generate_outline_karaoke(lyric_block)
        elif karaoke_style == "typewriter":
            # Aparición secuencial palabra por palabra
            line = self._generate_typewriter_karaoke(lyric_block)
        else:
            line = self._generate_custom_karaoke(lyric_block, karaoke_style)

        return line

    def _generate_highlight_karaoke(self, block: LyricBlock) -> str:
        """Genera karaoke con highlight de palabras."""
        # Ejemplo: {\k25}Hello {\k30}beautiful {\k35}world
        karaoke_tags = []
        full_text_parts = []

        for word_timing in block.word_timings:
            duration_centiseconds = int((word_timing.end_time - word_timing.start_time) * 100)
            karaoke_tags.append(f"\\k{duration_centiseconds}")
            full_text_parts.append(word_timing.word)

        # Combinar tags con texto
        karaoke_text = ""
        for i, (tag, word) in enumerate(zip(karaoke_tags, full_text_parts)):
            karaoke_text += f"{{{tag}}}{word}"
            if i < len(full_text_parts) - 1:
                karaoke_text += " "

        return f"Dialogue: 0,{format_time(block.start_time)},{format_time(block.end_time)},Default,,0,0,0,,{karaoke_text}"
```

### Ejemplo de Conversión Palabra-por-Palabra

**LyricBlock con word timing**:
```python
block = LyricBlock(
    text="Hello beautiful world",
    start_time=1.0,
    end_time=4.0,
    enable_word_effects=True,
    word_timings=[
        WordTiming("Hello", 0.0, 0.8, {"highlight_color": "#FF0000"}),
        WordTiming("beautiful", 0.8, 2.2, {"highlight_color": "#00FF00"}),
        WordTiming("world", 2.2, 3.0, {"highlight_color": "#0000FF"})
    ],
    styles={
        "font_size": 60,
        "karaoke_style": "highlight"
    }
)
```

**ASS Output con karaoke**:
```ass
[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
Dialogue: 0,0:00:01.00,0:00:04.00,Default,,0,0,0,,{\k80}Hello {\k140}beautiful {\k80}world
```

**ASS Output alternativo (multiple lines para efectos complejos)**:
```ass
# Línea base (siempre visible)
Dialogue: 0,0:00:01.00,0:00:04.00,BaseStyle,,0,0,0,,Hello beautiful world

# Highlights individuales por palabra
Dialogue: 1,0:00:01.00,0:00:01.80,HighlightRed,,0,0,0,,Hello
Dialogue: 1,0:00:01.80,0:00:03.20,HighlightGreen,,0,0,0,,{\pos(120,540)}beautiful
Dialogue: 1,0:00:03.20,0:00:04.00,HighlightBlue,,0,0,0,,{\pos(280,540)}world
```

## 🎨 Efectos Avanzados Palabra-por-Palabra

### Efectos Soportados

| Efecto | Descripción | ASS Implementation |
|--------|-------------|--------------------|
| **highlight** | Color highlight palabra activa | `\k` tags + color changes |
| **fill** | Relleno progresivo palabra | `\kf` tags |
| **outline** | Outline parpadeante | `\ko` tags |
| **typewriter** | Aparición secuencial | Multiple `Dialogue` lines con timing |
| **bounce** | Rebote en palabra activa | `\move` + `\k` combination |
| **glow** | Brillo en palabra activa | `\blur` + `\1a` alpha changes |
| **zoom** | Zoom in palabra activa | `\fscx`/`\fscy` + `\k` |

### Sistema de Configuración de Efectos

```python
class WordEffectConfig:
    """Configuración de efectos a nivel de palabra."""

    EFFECT_PRESETS = {
        "karaoke_classic": {
            "type": "highlight",
            "active_color": "#FFFF00",
            "inactive_color": "#FFFFFF",
            "transition_duration": 0.1
        },
        "karaoke_fill": {
            "type": "fill",
            "fill_color": "#FF6600",
            "base_color": "#FFFFFF"
        },
        "typewriter": {
            "type": "typewriter",
            "appear_effect": "fade_in",
            "appear_duration": 0.2
        },
        "bouncy_karaoke": {
            "type": "bounce",
            "bounce_height": 20,
            "bounce_duration": 0.3,
            "highlight_color": "#FF0066"
        }
    }
```

## 📂 Estructura de Archivos Nuevos

```
src/
├── core/
│   ├── ass_subtitle_generator.py      # 🆕 Convierte LyricsModel → ASS
│   ├── ass_sync_manager.py            # 🆕 Sincronización automática ASS
│   ├── ffmpeg_ass_video_generator.py  # 🆕 FFmpeg + ASS hardcoding
│   ├── preview_generator_ass.py       # 🆕 Preview usando ASS (reemplaza preview_generator.py)
│   ├── video_component_renderer.py    # ✅ Sin cambios (video base sin texto)
│   ├── canvas_renderer.py             # ❌ ELIMINAR (lento)
│   ├── opengl_renderer.py             # ❌ ELIMINAR (FreeType lento)
│   └── preview_generator.py           # ❌ ELIMINAR (basado en CanvasRenderer)
├── models/
│   └── lyrics.py                      # 🔄 EXTENDER con WordTiming y word-level effects
├── ui/
│   ├── components/
│   │   ├── preview_panel.py           # 🔄 Adaptar para PreviewGenerator_ASS
│   │   └── word_timing_editor.py      # 🆕 Editor para timing palabra-por-palabra
│   └── dialogs/
│       └── export_video_dialog.py     # 🔄 Usar FFmpeg_ASS_VideoGenerator
└── utils/
    ├── ass_utils.py                    # 🆕 Utilidades para formato ASS
    ├── word_timing_utils.py            # 🆕 Utilidades para timing de palabras
    └── media_utils.py                  # ✅ Sin cambios
```

## 🔧 Implementación por Fases

### Fase 1: Core ASS System + Sync Manager (Prioritario)
**Objetivo**: Crear el núcleo del sistema ASS con sincronización automática

**Archivos a crear**:
1. `src/core/ass_subtitle_generator.py` - Lógica principal ASS + karaoke
2. `src/core/ass_sync_manager.py` - Sincronización automática
3. `src/core/ffmpeg_ass_video_generator.py` - FFmpeg integration
4. `src/utils/ass_utils.py` - Helpers para ASS format
5. `src/models/lyrics.py` - EXTENDER con WordTiming support

**Testing**:
```bash
# Test básico: generar ASS file
python -c "
from src.core.ass_subtitle_generator import ASS_SubtitleGenerator
gen = ASS_SubtitleGenerator()
gen.generate_ass_file(lyrics_model, 'test.ass')
"

# Test FFmpeg: generar video con ASS
python -c "
from src.core.ffmpeg_ass_video_generator import FFmpeg_ASS_VideoGenerator
gen = FFmpeg_ASS_VideoGenerator()
gen.generate_video('input.mp4', 'subs.ass', 'output.mp4')
"
```

### Fase 2: Preview System Integration
**Objetivo**: Reemplazar PreviewPanel para usar nuevo sistema

**Modificaciones**:
1. `src/core/preview_generator_ass.py` - Nuevo preview generator
2. `src/ui/components/preview_panel.py` - Integrar PreviewGenerator_ASS

**Expected results**:
- Preview generation: 5-15 segundos (vs 30+ actuales)
- Misma calidad visual que export final
- UI responsiva durante generación

### Fase 3: Export System Integration
**Objetivo**: Reemplazar ExportVideoDialog para usar nuevo sistema

**Modificaciones**:
1. `src/ui/dialogs/export_video_dialog.py` - Usar FFmpeg_ASS_VideoGenerator
2. Mantener misma interfaz pública (sin breaking changes)

**Expected results**:
- Export: 2-10x más rápido que sistema actual
- Calidad idéntica al preview (mismo pipeline)
- Misma funcionalidad en UI

### Fase 4: Word-Level Timing & Effects
**Objetivo**: Implementar sistema completo de timing palabra-por-palabra

**Componentes nuevos**:
1. `src/ui/components/word_timing_editor.py` - Editor visual para timing por palabra
2. `src/utils/word_timing_utils.py` - Utilidades para sincronización de palabras
3. Extender `ASS_SubtitleGenerator` con efectos karaoke avanzados
4. Sistema de auto-detección de palabras en texto

**Funcionalidades**:
- ✅ **Timeline editor** para ajustar timing de palabras individuales
- ✅ **Auto-sync** regeneración ASS cuando cambian word timings
- ✅ **Efectos karaoke** (highlight, fill, bounce, typewriter)
- ✅ **Import/export** de archivos de timing (LRC, SRT)
- ✅ **Preview en tiempo real** de efectos palabra-por-palabra

### Fase 5: Cleanup y Optimización
**Objetivo**: Eliminar componentes obsoletos y optimizar

**Eliminaciones**:
1. `src/core/canvas_renderer.py` ❌
2. `src/core/opengl_renderer.py` ❌
3. `src/core/preview_generator.py` ❌
4. Referencias a FreeType/OpenGL en requirements
5. Imports obsoletos en todos los archivos

**Optimizaciones**:
- GPU acceleration si disponible (`-hwaccel nvenc`)
- Caching inteligente de ASS files por hash de contenido
- Parallel processing para múltiples exports
- Debouncing para regeneración ASS durante edición rápida

## ⚙️ Configuraciones FFmpeg Específicas

### Preview (Velocidad Máxima)
```bash
ffmpeg -i input.mp4 \
  -vf "scale=1920:1080:flags=fast_bilinear,subtitles=subs.ass:force_style='Outline=0,Shadow=0'" \
  -r 15 \
  -c:v libx264 -preset ultrafast -crf 30 \
  -b:v 500k -maxrate 750k -bufsize 1500k \
  -c:a aac -b:a 64k -ar 22050 \
  -movflags +faststart \
  preview.mp4
```

### Export Final (Calidad Alta)
```bash
ffmpeg -i input.mp4 \
  -vf "scale=1920:1080:flags=lanczos,subtitles=subs.ass" \
  -r 30 \
  -c:v libx264 -preset medium -crf 18 \
  -b:v 5000k -maxrate 8000k -bufsize 10000k \
  -c:a aac -b:a 256k -ar 48000 \
  -movflags +faststart \
  output.mp4
```

### GPU Acceleration (Opcional)
```bash
# NVIDIA
ffmpeg -hwaccel nvdec -i input.mp4 \
  -vf "scale_npp=1920:1080,hwdownload,subtitles=subs.ass,hwupload" \
  -c:v h264_nvenc -preset fast -crf 20 \
  output.mp4

# AMD
ffmpeg -hwaccel vaapi -i input.mp4 \
  -vf "scale_vaapi=1920:1080,hwdownload,subtitles=subs.ass,hwupload" \
  -c:v h264_vaapi \
  output.mp4
```

## 🎯 ASS Tags Soportados (Comprehensive)

### Básicos
- `\c&Hcolor&` - Color de texto
- `\1c&Hcolor&` - Color primario
- `\3c&Hcolor&` - Outline color
- `\4c&Hcolor&` - Shadow color
- `\pos(x,y)` - Posición absoluta
- `\an1-9` - Alignment (1=bottom-left, 5=center, etc)

### Efectos de Tiempo
- `\fade(a1,a2,a3,a4,t1,t2,t3,t4)` - Fade in/out complejo
- `\fad(in,out)` - Fade simple
- `\t(t1,t2,\transform)` - Transformación gradual
- `\move(x1,y1,x2,y2,t1,t2)` - Movimiento con timing

### Efectos de Karaoke
- `\k<duration>` - Karaoke highlighting
- `\kf<duration>` - Karaoke fill
- `\ko<duration>` - Karaoke outline

### Transformaciones
- `\frx<angle>` - Rotación X
- `\fry<angle>` - Rotación Y
- `\frz<angle>` - Rotación Z
- `\fscx<scale>` - Scale X
- `\fscy<scale>` - Scale Y

## 📊 Performance Expected

### Benchmarks Objetivo

| Operación | Sistema Actual | Sistema ASS | Mejora |
|-----------|----------------|-------------|--------|
| **Preview 3min song** | 30-45s | 5-10s | **5x faster** |
| **Export 3min song** | 5-15min | 1-3min | **5x faster** |
| **RAM usage** | 2-4 GB | 200-500 MB | **8x less** |
| **CPU usage** | 80-100% | 20-40% | **3x less** |

### Factores de Velocidad
1. **No frame-a-frame rendering** - FFmpeg procesa en batch
2. **GPU acceleration** - Hardware video encoding
3. **No Python overhead** - FFmpeg nativo C++
4. **Efficient subtitle rendering** - libass optimizada
5. **No temporary PNG files** - Pipeline directo

## 🔧 Consideraciones de Implementación

### Compatibilidad con Estilos Existentes
```python
def migrate_canvas_styles_to_ass(canvas_styles: dict) -> dict:
    """Migra estilos del CanvasRenderer al formato ASS."""
    ass_style = {}

    # Color mapping
    if "text_color" in canvas_styles:
        color_hex = canvas_styles["text_color"].lstrip("#")
        # Convertir #RRGGBB a &HBBGGRR (ASS format)
        r, g, b = color_hex[0:2], color_hex[2:4], color_hex[4:6]
        ass_style["PrimaryColour"] = f"&H{b}{g}{r}"

    # Position mapping
    if "position" in canvas_styles:
        pos = canvas_styles["position"]
        if pos == "Abajo":
            ass_style["Alignment"] = 2  # Bottom center
        elif pos == "Centro":
            ass_style["Alignment"] = 5  # Middle center
        elif pos == "Arriba":
            ass_style["Alignment"] = 8  # Top center
        elif isinstance(pos, dict):
            # Custom position - convertir a \pos tag
            x = int(pos.get("x", 50) / 100.0 * 1920)
            y = int(pos.get("y", 80) / 100.0 * 1080)
            ass_style["_custom_pos"] = f"\\pos({x},{y})"

    return ass_style
```

### Manejo de Errores
```python
class ASS_GenerationError(Exception):
    """Errores específicos de generación ASS."""
    ERROR_INVALID_LYRICS_MODEL = "INVALID_LYRICS_MODEL"
    ERROR_ASS_WRITE_FAILED = "ASS_WRITE_FAILED"
    ERROR_FFMPEG_FAILED = "FFMPEG_FAILED"
    ERROR_INVALID_EFFECTS = "INVALID_EFFECTS"

def safe_generate_ass(lyrics_model: LyricsModel) -> Optional[str]:
    """Genera ASS con manejo robusto de errores."""
    try:
        return generator.generate_ass_file(lyrics_model, output_path)
    except ASS_GenerationError as e:
        logger.error("ASS generation failed: %s", e)
        return None
    except Exception as e:
        logger.exception("Unexpected error in ASS generation")
        return None
```

### Testing Strategy
```python
# Unit tests para cada componente
class TestASS_SubtitleGenerator(unittest.TestCase):
    def test_basic_conversion(self):
        """Test conversión básica LyricBlock → ASS."""

    def test_effects_mapping(self):
        """Test mapeo de efectos específicos."""

    def test_group_styles(self):
        """Test manejo de estilos de grupo."""

class TestFFmpeg_ASS_VideoGenerator(unittest.TestCase):
    def test_preview_generation(self):
        """Test generación de preview rápido."""

    def test_export_generation(self):
        """Test generación de export final."""

    def test_error_handling(self):
        """Test manejo de errores FFmpeg."""
```

## 🚀 Migration Path (Roadmap)

### Step 1: Core ASS + Sync System (Semana 1)
- ✅ Implementar ASS system básico completo
- ✅ Implementar ASS_SyncManager con auto-regeneración
- ✅ Testing independiente sin tocar UI
- ✅ Validar performance benchmarks
- ✅ Sistema actual sigue funcionando

### Step 2: Preview Integration (Semana 2)
- 🔄 Modificar PreviewPanel para usar ASS system
- 🔄 Toggle "Usar ASS preview" vs "Clásico"
- 🔄 Integrar auto-sync en preview
- 🔄 Testing comparativo side-by-side
- ✅ Feedback y refinamiento

### Step 3: Export Integration (Semana 3)
- 🔄 Modificar ExportVideoDialog para ASS system
- 🔄 Mantener interfaz pública identical
- 🔄 Testing de export quality
- ✅ Performance validation

### Step 4: Word-Level Timing System (Semana 4)
- 🆕 Implementar WordTiming en models/lyrics.py
- 🆕 Crear word_timing_editor.py UI component
- 🆕 Extender ASS_SubtitleGenerator con karaoke effects
- 🆕 Testing de efectos palabra-por-palabra
- ✅ Integración completa con sync manager

### Step 5: Full Migration (Semana 5)
- ❌ Eliminar CanvasRenderer, OpenGLRenderer
- ❌ Cleanup imports y dependencies
- ❌ Remove FreeType/OpenGL dependencies
- ✅ Sistema 100% ASS-based

### Step 6: Advanced Optimization (Semana 6)
- ⚡ GPU acceleration integration
- ⚡ ASS caching inteligente con hashing
- ⚡ Batch processing para múltiples exports
- ⚡ Memory usage optimization
- ⚡ Debouncing para edición word-timing

## 🎯 Success Criteria

### Performance Goals (MUST ACHIEVE)
- [ ] **Preview generation**: ≤15 segundos para 5min song
- [ ] **Export generation**: ≤5min para 5min song (vs 15min actual)
- [ ] **Memory usage**: ≤500MB durante generation
- [ ] **CPU usage**: ≤50% average durante generation

### Quality Goals (MUST MAINTAIN)
- [ ] **Visual output identical** to current system
- [ ] **All text effects** working (fade, slide, color, position)
- [ ] **All group/individual styles** preserved
- [ ] **1920x1080 exact dimensions** maintained

### Compatibility Goals (MUST PRESERVE)
- [ ] **Existing projects** load without changes
- [ ] **UI interface** unchanged for users
- [ ] **Export settings** all working (resolution, FPS, etc.)
- [ ] **Keyboard shortcuts** still functional

---

## 📋 Implementation Checklist

### Core Components
- [ ] `ASS_SubtitleGenerator` - Basic conversion LyricsModel → ASS
- [ ] `ASS_SubtitleGenerator` - Advanced effects mapping
- [ ] `ASS_SubtitleGenerator` - Group styles support
- [ ] `ASS_SubtitleGenerator` - Word-level karaoke effects
- [ ] `ASS_SyncManager` - Auto-sync system con change detection
- [ ] `ASS_SyncManager` - Cache management y debouncing
- [ ] `FFmpeg_ASS_VideoGenerator` - Preview generation
- [ ] `FFmpeg_ASS_VideoGenerator` - Export generation
- [ ] `PreviewGenerator_ASS` - Integration class

### Word-Level Timing System
- [ ] `WordTiming` model extension en lyrics.py
- [ ] `LyricBlock.word_timings` support
- [ ] `word_timing_editor.py` - UI component para edición
- [ ] `word_timing_utils.py` - Auto-detection y sync utilities
- [ ] Karaoke effects: highlight, fill, bounce, typewriter
- [ ] Import/export LRC/SRT con word timing

### UI Integration
- [ ] `PreviewPanel` modifications con auto-sync
- [ ] `ExportVideoDialog` modifications
- [ ] Word timing editor integration
- [ ] Real-time preview de word effects
- [ ] Error handling UI
- [ ] Progress reporting UI

### Auto-Sync Integration
- [ ] Model change listeners en LyricsModel
- [ ] Hash-based change detection
- [ ] ASS file regeneration triggers
- [ ] Preview/Export notification system
- [ ] Debouncing para edición rápida

### Testing & Validation
- [ ] Unit tests para ASS generation
- [ ] Unit tests para word-level timing
- [ ] Unit tests para ASS_SyncManager
- [ ] Integration tests preview/export
- [ ] Performance benchmarks (con y sin word timing)
- [ ] Visual regression tests
- [ ] Karaoke effects testing

### Cleanup & Documentation
- [ ] Remove obsolete components
- [ ] Update requirements.txt
- [ ] Update documentation
- [ ] Word-timing user guide
- [ ] Migration guide for developers

---

**🎬 READY TO IMPLEMENT: El sistema más rápido y eficiente para EasyKaraoke!**
