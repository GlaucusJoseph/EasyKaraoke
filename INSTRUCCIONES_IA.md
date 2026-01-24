# Instrucciones para el Asistente de IA - EasyKaraoke

Este archivo contiene instrucciones y preferencias específicas para el desarrollo de EasyKaraoke. Estas instrucciones deben ser consideradas en todas las tareas de desarrollo.

---

## 🚨 Prioridades Críticas

### Performance del Preview (MÁXIMA PRIORIDAD)

- **NUNCA bloquear la UI** durante el renderizado del preview
- El preview debe ser **performante y fluido** (objetivo: 30+ FPS)
- **SIEMPRE** usar renderizado asíncrono para operaciones pesadas
- Implementar **throttling y frame skipping** si es necesario
- El preview puede usar resolución más baja que el export (ej: 720p vs 1080p)

### Canvas Base

- El canvas base usa **proporciones 16:9**, NO necesariamente 1920x1080 exacto
- Por defecto: 1920x1080, pero puede adaptarse a cualquier resolución manteniendo 16:9
- El canvas debe ser flexible y escalable

### Base Limpia

- Se asume que se parte de una **base limpia** después de eliminar componentes obsoletos
- No asumir que existen componentes antiguos o código legacy
- Si encuentras código obsoleto, proponer su eliminación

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
- **Renderizado**: Renderizar en thread separado, comunicar con signals/slots
- **Cache**: Implementar cache agresivo para frames de video (LRU recomendado)
- **Throttling**: Limitar actualizaciones a máximo 60 FPS (o 30 FPS si es necesario)

### Manejo de Archivos

- **Validación**: Verificar existencia y formato de archivos antes de usar
- **Temporales**: Limpiar archivos temporales después de usar
- **Backup**: Considerar backup antes de operaciones destructivas
- **Rutas**: Usar rutas relativas cuando sea posible

---

## 🏗️ Arquitectura y Decisiones Técnicas

### Stack Tecnológico

- **UI Framework**: PySide6 (Qt for Python)
- **Preview**: QOpenGLWidget con OpenGL para renderizado acelerado
- **Renderizado de Texto**: OpenGL + FreeType
- **Procesamiento de Video**: FFmpeg
- **Export**: FFmpeg con encoding optimizado

### Canvas Renderer

- Usar `CanvasRenderer` para composición completa del canvas
- Preview y export deben usar **exactamente el mismo renderer** (píxel perfecto)
- El canvas renderiza: fondo + video/audio + textos
- Mantener compatibilidad visual entre preview y export

### Modelo de Datos

- Usar `LyricsModel` como fuente de datos compartida
- Los estilos se resuelven mediante jerarquía: Global → Grupo → Individual
- Mantener compatibilidad con proyectos existentes cuando sea posible

---

## 🧪 Testing y Validación

### Testing de Performance

- **Verificar que UI no se bloquea** durante renderizado
- **Medir FPS del preview** (objetivo: 30+ FPS)
- **Medir tiempo de export** y optimizar si es necesario
- **Verificar uso de memoria** (especialmente con cache de frames)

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

### Renderizado de Video

- **Cache LRU**: Implementar cache para frames de video extraídos
- **Hardware acceleration**: Usar FFmpeg con `-hwaccel auto` cuando esté disponible
- **Prefetch**: Pre-cargar frames cercanos al tiempo actual
- **Resolución adaptativa**: Preview puede usar resolución más baja que export

### Renderizado de Texto

- **Cache de texto renderizado**: Cachear bloques de texto ya renderizados
- **Invalidación inteligente**: Limpiar cache cuando cambian estilos o efectos
- **OpenGL texturas**: Usar texturas OpenGL directamente cuando sea posible

### UI Responsiva

- **Debouncing**: Limitar actualizaciones durante drag/scroll (ej: cada 50-100ms)
- **Lazy loading**: Solo renderizar cuando el widget es visible
- **Pausar renderizado**: Pausar cuando la ventana está minimizada
- **Progress bars**: Mostrar progress para operaciones largas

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

- ❌ **NO** renderizar en el thread principal
- ❌ **NO** bloquear UI con operaciones pesadas
- ❌ **NO** renderizar a resolución completa en preview si no es necesario
- ❌ **NO** cargar todo el video en memoria
- ❌ **NO** hacer operaciones síncronas con FFmpeg en el thread principal

### Código

- ✅ **SÍ** usar `print()` para logging y debug
- ❌ **NO** hardcodear rutas o valores de configuración
- ❌ **NO** asumir que archivos existen sin validar
- ❌ **NO** olvidar limpiar recursos (threads, archivos temp, etc.)
- ❌ **NO** usar strings para rutas cuando `pathlib.Path` es mejor

### Arquitectura

- ❌ **NO** crear lógica de negocio en componentes UI
- ❌ **NO** duplicar lógica entre preview y export
- ❌ **NO** asumir que preview y export son diferentes - deben ser idénticos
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

- **Plan Canvas Base**: `PLAN_CANVAS_BASE.md` - Arquitectura y plan de implementación
- **Guía de Desarrollo**: `GUIA_DESARROLLO.md` - Documentación completa del proyecto
- **README**: `README.md` - Información general del proyecto

---

## 🔄 Actualización de Instrucciones

Este archivo puede ser actualizado según sea necesario. Si encuentras que alguna instrucción necesita ajuste o hay nuevas preferencias, actualiza este archivo.

**Última actualización**: 2026-01-23

---

## 📌 Notas Finales

- **Siempre priorizar performance del preview** - es crítico para la experiencia del usuario
- **Mantener código limpio y mantenible** - documentar decisiones importantes
- **Testing continuo** - verificar que cambios no rompen funcionalidad existente
- **Comunicación clara** - explicar decisiones técnicas cuando sea relevante

---

*Estas instrucciones están diseñadas para ayudar a mantener consistencia y calidad en el desarrollo de EasyKaraoke.*
