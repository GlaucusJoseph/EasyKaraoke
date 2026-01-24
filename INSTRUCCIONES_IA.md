# Instrucciones para el Asistente de IA - EasyKaraoke

Este archivo contiene instrucciones y preferencias específicas para el desarrollo de EasyKaraoke. Estas instrucciones deben ser consideradas en todas las tareas de desarrollo.

---

## 🚨 Prioridades Críticas

### Sistema de Preview Generado (MÁXIMA PRIORIDAD)

- **PREVIEW GENERADO, NO TIEMPO REAL**: El preview se genera como archivo de video de baja calidad
- **NUNCA bloquear la UI** durante la generación del preview (usar QThread)
- **MISMA TECNOLOGÍA** que export final (CanvasRenderer + FFmpeg) para consistencia perfecta
- **CALIDAD OPTIMIZADA**: Baja resolución (640x360), FPS reducido (15), bitrate mínimo
- **TIEMPO OBJETIVO**: 5-15 segundos de generación para canciones de 3-5 minutos
- **WORKFLOW**: Editar → Generar Preview → Ver resultado → Export final

### Canvas Base

- El canvas base usa **proporciones 16:9**, NO necesariamente 1920x1080 exacto
- Por defecto: 1920x1080, pero puede adaptarse a cualquier resolución manteniendo 16:9
- El canvas debe ser flexible y escalable

### Base Limpia y Migración

- **ELIMINAR COMPONENTES OBSOLETOS**: opengl_preview.py y preview en tiempo real
- Se debe migrar gradualmente del sistema actual al nuevo preview generado
- **Mantener durante transición**: Ambos sistemas hasta validar el nuevo
- **Limpiar después**: Eliminar código legacy una vez validado el nuevo sistema
- Si encuentras código de preview en tiempo real, marcarlo como obsoleto

---

## 💻 Estilo de Código y Convenciones

### Python

- **Formateo**: Usar **Ruff** (ya configurado en el proyecto)
- **Línea máxima**: 88-120 caracteres (según configuración del proyecto)
- **Imports**: Organizar con `isort` (ya configurado)
- **Type hints**: Usar type hints cuando sea posible, especialmente en funciones públicas
- **Docstrings**: Usar docstrings en clases y funciones públicas (formato Google o NumPy)

### Estructura de Código

- **Separación de concerns**: UI separada de lógica de negocio
- **Path handling**: Usar `pathlib.Path` en lugar de strings para rutas
- **Logging**: Usar `print()` para logging y debug
- **Configuración**: Usar archivos JSON o `.env` para configs, no hardcodear valores

### Threading y Asincronía

- **Operaciones pesadas**: SIEMPRE usar `QThread` para no bloquear UI
- **Generación de preview**: En thread separado con progress callback
- **Export final**: En thread separado con progress callback
- **NO renderizado continuo**: El preview se genera una vez, no en tiempo real
- **Cache**: Cache de archivos temporales de preview (invalidar si cambian letras)

### Manejo de Archivos

- **Validación**: Verificar existencia y formato de archivos antes de usar
- **Temporales**: Limpiar archivos temporales después de usar
- **Backup**: Considerar backup antes de operaciones destructivas
- **Rutas**: Usar rutas relativas cuando sea posible

---

## 🏗️ Arquitectura y Decisiones Técnicas

### Stack Tecnológico

- **UI Framework**: PySide6 (Qt for Python)
- **Preview**: Generación con FFmpeg (mismo pipeline que export)
- **Reproducción Preview**: QMediaPlayer + QVideoWidget (archivos temporales)
- **Renderizado de Texto**: OpenGL + FreeType (para CanvasRenderer)
- **Procesamiento de Video**: FFmpeg (preview rápido y export final)
- **Export**: FFmpeg con encoding optimizado

### Canvas Renderer y Preview Generado

- Usar `CanvasRenderer` para composición completa del canvas
- **UN SOLO PIPELINE**: Preview y export usan exactamente el mismo CanvasRenderer
- **PreviewGenerator**: Hereda de FFmpegVideoGenerator con configuración optimizada
- **Consistencia perfecta**: Preview es idéntico al export, solo cambia la calidad
- El canvas renderiza: fondo + video/audio + textos (igual para preview y export)

### Modelo de Datos

- Usar `LyricsModel` como fuente de datos compartida
- Los estilos se resuelven mediante jerarquía: Global → Grupo → Individual
- Mantener compatibilidad con proyectos existentes cuando sea posible

---

## 🧪 Testing y Validación

### Testing de Performance

- **Verificar que UI no se bloquea** durante generación de preview
- **Medir tiempo de generación de preview** (objetivo: 5-15 segundos)
- **Medir tiempo de export final** y optimizar si es necesario
- **Verificar uso de disco** (archivos temporales de preview)
- **Validar limpieza** de archivos temporales

### Testing de Compatibilidad Visual

- **Comparar preview vs export** (deben ser idénticos, píxel perfecto)
- Probar con diferentes resoluciones
- Probar con diferentes efectos y estilos
- Verificar que proporciones 16:9 se mantienen correctamente

### Testing Funcional

- Probar preview con video
- Probar preview con audio
- Probar preview con textos
- Probar export con todos los casos anteriores
- Verificar que todas las funcionalidades existentes siguen funcionando

---

## 🎯 Optimizaciones Específicas

### Generación de Preview Optimizada

- **Parámetros FFmpeg optimizados**: preset ultrafast, CRF alto, bitrate bajo
- **Resolución reducida**: 640x360 vs 1920x1080 del export final
- **FPS reducido**: 15 FPS vs 30 FPS del export final
- **Cache inteligente**: Regenerar solo si cambian letras o estilos
- **Hardware acceleration**: Usar `-hwaccel auto` cuando esté disponible

### Renderizado de Texto

- **Mismo sistema para preview y export**: CanvasRenderer usa OpenGLTextRenderer
- **NO cache complejo**: El texto se renderiza durante generación, no tiempo real
- **Consistencia garantizada**: Mismo pipeline de texto en preview y export
- **FreeType integration**: Mantener calidad de renderizado de texto

### UI Responsiva

- **Botón "Generar Preview"**: Interfaz simple y clara para usuario
- **Progress bar**: Mostrar progreso durante generación de preview
- **Cancelación**: Permitir cancelar generación si tarda mucho
- **Estados claros**: Indicar si preview está actualizado o necesita regeneración
- **Feedback visual**: Mostrar cuándo el preview está listo para reproducir

---

## 📝 Convenciones del Proyecto

### Estructura de Archivos

- **Código fuente**: `src/`
- **Tests**: `tests/`
- **Recursos**: `resources/`
- **Documentación**: Archivos `.md` en la raíz

### Nombres y Organización

- **Clases**: PascalCase (ej: `CanvasRenderer`)
- **Funciones y variables**: snake_case (ej: `render_frame`)
- **Constantes**: UPPER_SNAKE_CASE (ej: `DEFAULT_WIDTH`)
- **Archivos**: snake_case (ej: `canvas_renderer.py`)

### Comentarios y Documentación

- **Comentarios en código**: Explicar "por qué", no "qué" (el código ya lo dice)
- **Docstrings**: Incluir en clases y funciones públicas
- **TODOs**: Marcar con `# TODO:` y descripción clara
- **Notas importantes**: Usar `# IMPORTANTE:` o `# CRÍTICO:` para advertencias

---

## ⚠️ Errores Comunes a Evitar

### Performance

- ❌ **NO** generar preview en el thread principal (usar QThread)
- ❌ **NO** bloquear UI durante generación de preview
- ❌ **NO** usar resolución completa para preview (usar 640x360)
- ❌ **NO** usar FPS alto para preview (usar 15 FPS, no 30)
- ❌ **NO** hacer operaciones síncronas con FFmpeg en el thread principal
- ❌ **NO** regenerar preview si no hay cambios (usar cache inteligente)

### Código

- ✅ **SÍ** usar `print()` para logging y debug
- ❌ **NO** hardcodear rutas o valores de configuración
- ❌ **NO** asumir que archivos existen sin validar
- ❌ **NO** olvidar limpiar recursos (threads, archivos temp, etc.)
- ❌ **NO** usar strings para rutas cuando `pathlib.Path` es mejor

### Arquitectura

- ❌ **NO** crear lógica de negocio en componentes UI
- ❌ **NO** duplicar lógica entre preview y export (usar mismo CanvasRenderer)
- ❌ **NO** crear diferentes pipelines para preview y export
- ✅ **SÍ** usar PreviewGenerator que hereda de FFmpegVideoGenerator
- ✅ **SÍ** mantener un solo sistema de renderizado (CanvasRenderer)
- ❌ **NO** olvidar mantener compatibilidad con proyectos existentes

---

## 🔧 Comandos y Herramientas

### Desarrollo

- **Linter**: Ruff (ya configurado)
- **Formateo**: Ruff (ya configurado)
- **Organización de imports**: isort (ya configurado)
- **Testing**: pytest (ya configurado)

### Terminal

- **NO ejecutar comandos de terminal automáticamente** - siempre preguntar al usuario primero
- El usuario ejecutará los comandos cuando sea necesario
- Solo proponer comandos, no ejecutarlos directamente

---

## 📚 Referencias Importantes

- **Plan Preview System**: `PLAN_PREVIEW_SYSTEM.md` - **NUEVO** sistema de preview generado
- **Plan Canvas Base**: `PLAN_CANVAS_BASE.md` - Arquitectura y plan de implementación base
- **Guía de Desarrollo**: `GUIA_DESARROLLO.md` - Documentación completa del proyecto
- **README**: `README.md` - Información general del proyecto

---

## 🔄 Actualización de Instrucciones

Este archivo puede ser actualizado según sea necesario. Si encuentras que alguna instrucción necesita ajuste o hay nuevas preferencias, actualiza este archivo.

**Última actualización**: 2026-01-24 - **Sistema de Preview Generado**

---

## 📌 Notas Finales

- **Prioridad #1: Sistema de Preview Generado** - migrar del preview tiempo real al generado
- **Un solo pipeline de renderizado** - CanvasRenderer para preview y export
- **Consistencia perfecta** - preview debe ser idéntico al export (solo calidad diferente)
- **Limpieza gradual** - eliminar componentes obsoletos de preview tiempo real
- **Mantener código limpio y mantenible** - documentar decisiones importantes
- **Testing continuo** - verificar que cambios no rompen funcionalidad existente

---

*Estas instrucciones están diseñadas para ayudar a mantener consistencia y calidad en el desarrollo de EasyKaraoke.*
