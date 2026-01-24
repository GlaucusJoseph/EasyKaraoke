# Plan de Desarrollo: Sistema de Preview con Subtítulos

## 📋 Análisis del Proyecto Actual

### Estado Actual
- **Preview en tiempo real**: Usa `QGraphicsView` y `QGraphicsTextItem` para renderizar subtítulos sobre el video/audio durante la reproducción
- **Generación de video**: Usa `MoviePy` para crear `TextClip` y combinarlos con el video base usando `CompositeVideoClip`
- **Estilos**: Se aplican directamente en los `TextClip` de MoviePy durante la generación
- **Sincronización**: Los bloques tienen `start_time` y `end_time` definidos

### Problemas Identificados
1. El preview en tiempo real puede tener problemas de sincronización
2. Los subtítulos se renderizan en Qt, lo que puede diferir del resultado final de MoviePy
3. No hay un archivo de subtítulos intermedio que se pueda editar

---

## 🎯 Objetivos del Nuevo Sistema

1. **Preview basado en video generado**: En lugar de renderizado en tiempo real, generar un video preview
2. **Archivo de subtítulos**: Generar un archivo de subtítulos (ASS) cuando se editen estilos
3. **Inserción de subtítulos**: Tanto el preview como el video final tendrán subtítulos insertados usando FFmpeg
4. **Reutilización de código**: El generador de videos se usará para ambos (preview y final) con parámetros distintos

---

## 🔧 Tecnologías Recomendadas

### Tecnologías Actuales (Mantener)
- **MoviePy**: Para generación de video base (mantener)
- **PyQt6**: Para la UI (mantener)
- **FFmpeg**: Para inserción de subtítulos (nuevo uso)

### Tecnologías Nuevas (Agregar)
- **pysrt** o **pyass**: Para generación de archivos de subtítulos
  - **Recomendación**: Usar formato **ASS (Advanced SubStation Alpha)**
    - ✅ Soporta estilos complejos (colores, fuentes, posiciones)
    - ✅ Soporta animaciones (fade, slide, etc.)
    - ✅ Ampliamente soportado por FFmpeg
    - ✅ Se puede editar manualmente
    - ✅ Mejor que SRT para karaoke con estilos

### Alternativa: Generación Manual de ASS
Si las librerías no funcionan bien, podemos generar el archivo ASS manualmente (formato de texto plano bien documentado).

---

## 📐 Arquitectura Propuesta

### Flujo de Trabajo

```
1. Usuario edita estilos
   ↓
2. Se genera archivo ASS con subtítulos y estilos
   ↓
3. Se genera video preview (usando VideoGenerator con parámetros de preview)
   ↓
4. FFmpeg inserta subtítulos ASS en el video preview
   ↓
5. VideoPreview muestra el video generado (o mensaje si no existe)
```

### Para Exportación Final

```
1. Usuario hace clic en "Exportar Video"
   ↓
2. Se usa el mismo archivo ASS generado
   ↓
3. Se genera video final (usando VideoGenerator con parámetros de exportación)
   ↓
4. FFmpeg inserta subtítulos ASS en el video final
```

---

## 📝 Plan de Desarrollo Detallado

### Fase 1: Generador de Archivos ASS ⏳

**Objetivo**: Crear un módulo que genere archivos ASS con subtítulos y estilos.

**Tareas**:
- [ ] Crear `src/core/subtitle_generator.py`
- [ ] Implementar clase `SubtitleGenerator`
- [ ] Método `generate_ass_file()` que:
  - [ ] Crea sección `[Script Info]`
  - [ ] Crea sección `[V4+ Styles]` con estilos globales, de grupo e individuales
  - [ ] Crea sección `[Events]` con los bloques de subtítulos
  - [ ] Convierte timings de bloques a formato ASS (HH:MM:SS.CC)
  - [ ] Aplica estilos según jerarquía (global → group → individual)
  - [ ] Aplica efectos (fade, slide) usando códigos ASS
- [ ] Guardar archivo en carpeta del proyecto: `{project_dir}/subtitles.ass`
- [ ] Sobrescribir archivo cuando se regenere

**Testing**:
- [ ] Verificar que el archivo ASS se genera correctamente
- [ ] Verificar que los estilos se aplican según jerarquía
- [ ] Verificar que los timings son correctos
- [ ] Abrir archivo ASS en un editor de subtítulos (Aegisub) para validar formato

---

### Fase 2: Modificar VideoGenerator para Soporte de Preview ⏳

**Objetivo**: Hacer que `VideoGenerator.generate_video()` pueda generar tanto preview como video final.

**Tareas**:
- [ ] Agregar parámetro `is_preview: bool = False` a `generate_video()`
- [ ] Si `is_preview=True`:
  - [ ] Usar resolución más baja (ej: 720p en lugar de 1080p)
  - [ ] Usar calidad más baja (bitrate menor)
  - [ ] Usar preset más rápido de FFmpeg
  - [ ] Guardar en `{project_dir}/preview.mp4`
- [ ] Si `is_preview=False`:
  - [ ] Usar resolución y calidad normales
  - [ ] Guardar en ruta especificada por usuario
- [ ] Mantener compatibilidad con código existente

**Testing**:
- [ ] Generar preview y verificar que es más rápido
- [ ] Generar video final y verificar calidad
- [ ] Verificar que ambos videos tienen la misma duración

---

### Fase 3: Integración con FFmpeg para Inserción de Subtítulos ⏳

**Objetivo**: Usar FFmpeg para insertar subtítulos ASS en los videos generados.

**Tareas**:
- [ ] Crear función `insert_subtitles_with_ffmpeg()` en `src/core/video_generator.py` o nuevo módulo
- [ ] Verificar que FFmpeg está disponible en el sistema
- [ ] Usar comando FFmpeg:
  ```bash
  ffmpeg -i input.mp4 -vf "ass=subtitles.ass" output.mp4
  ```
- [ ] Manejar errores si FFmpeg no está disponible
- [ ] Integrar en flujo de generación:
  - [ ] Generar video base (sin subtítulos)
  - [ ] Insertar subtítulos ASS usando FFmpeg
  - [ ] Reemplazar video base con video con subtítulos

**Testing**:
- [ ] Verificar que FFmpeg inserta subtítulos correctamente
- [ ] Verificar que los estilos se aplican correctamente
- [ ] Verificar que las animaciones funcionan
- [ ] Probar con diferentes resoluciones

---

### Fase 4: Modificar VideoPreview para Mostrar Video Generado ⏳

**Objetivo**: Cambiar `VideoPreview` para que muestre el video preview generado en lugar de renderizado en tiempo real.

**Tareas**:
- [ ] Eliminar código de renderizado de subtítulos en tiempo real:
  - [ ] Eliminar `SubtitleGraphicsItem`
  - [ ] Eliminar `update_subtitle_display()`
  - [ ] Eliminar `apply_block_effects()`
- [ ] Modificar `load_file()` para:
  - [ ] Verificar si existe `{project_dir}/preview.mp4`
  - [ ] Si existe, cargar ese video
  - [ ] Si no existe, mostrar mensaje: "No hay preview disponible. Genera un preview editando estilos."
- [ ] Agregar señal `preview_needs_regeneration` cuando se detecta que no hay preview
- [ ] Mantener controles de reproducción (play, pause, seek)

**Testing**:
- [ ] Verificar que muestra video preview si existe
- [ ] Verificar que muestra mensaje si no existe
- [ ] Verificar que los controles de reproducción funcionan
- [ ] Verificar que el seek funciona correctamente

---

### Fase 5: Trigger de Generación de Preview ⏳

**Objetivo**: Generar preview automáticamente cuando se editen estilos.

**Tareas**:
- [ ] En `StylePanel`, cuando se emite `style_changed`:
  - [ ] Generar archivo ASS actualizado
  - [ ] Generar video preview (en thread de fondo)
  - [ ] Mostrar indicador de progreso
- [ ] En `MainWindow._on_style_changed()`:
  - [ ] Llamar a generador de ASS
  - [ ] Llamar a generador de preview
  - [ ] Actualizar `VideoPreview` cuando termine
- [ ] Agregar botón manual "Generar Preview" en `ControlPanel` o `StylePanel`

**Testing**:
- [ ] Verificar que se genera preview al cambiar estilos
- [ ] Verificar que se muestra progreso durante generación
- [ ] Verificar que el preview se actualiza cuando termina
- [ ] Verificar que no bloquea la UI durante generación

---

### Fase 6: Modificar Exportación Final ⏳

**Objetivo**: Usar el mismo sistema de subtítulos ASS para la exportación final.

**Tareas**:
- [ ] En `ExportVideoDialog._start_export()`:
  - [ ] Asegurar que existe archivo ASS (generarlo si no existe)
  - [ ] Generar video base usando `VideoGenerator.generate_video(is_preview=False)`
  - [ ] Insertar subtítulos ASS usando FFmpeg
  - [ ] Guardar video final
- [ ] Mostrar progreso durante ambos pasos (generación + inserción de subtítulos)

**Testing**:
- [ ] Verificar que el video final tiene subtítulos insertados
- [ ] Verificar que los estilos se aplican correctamente
- [ ] Verificar que las animaciones funcionan
- [ ] Comparar preview y video final (deben verse iguales)

---

### Fase 7: Limpieza y Optimización ⏳

**Objetivo**: Eliminar código obsoleto y optimizar el sistema.

**Tareas**:
- [ ] Eliminar código de renderizado de subtítulos en tiempo real de `VideoPreview`
- [ ] Eliminar `SubtitleGraphicsItem` y métodos relacionados
- [ ] Actualizar documentación
- [ ] Optimizar generación de ASS (cachear si no hay cambios)
- [ ] Agregar opción para deshabilitar generación automática de preview

**Testing**:
- [ ] Verificar que no hay código muerto
- [ ] Verificar que el rendimiento es aceptable
- [ ] Verificar que no hay regresiones

---

## 📦 Dependencias Nuevas

### Agregar a `requirements.txt`:
```
# Generación de subtítulos ASS
pyass>=1.0.0  # O generación manual si no funciona bien
```

### Verificar FFmpeg:
- FFmpeg debe estar disponible en el sistema
- Agregar verificación en `pre_build_check.py`
- Documentar requisito en `INSTALLATION.md`

---

## 🧪 Puntos de Testing

### Testing Unitario
- [ ] `SubtitleGenerator.generate_ass_file()` genera formato correcto
- [ ] Conversión de timings a formato ASS
- [ ] Aplicación de estilos según jerarquía
- [ ] Aplicación de efectos (fade, slide)

### Testing de Integración
- [ ] Generación de preview completa (ASS + video + inserción)
- [ ] Generación de video final completa
- [ ] Actualización de preview cuando cambian estilos
- [ ] Exportación de video final

### Testing de UI
- [ ] VideoPreview muestra video generado correctamente
- [ ] Mensaje cuando no hay preview disponible
- [ ] Indicador de progreso durante generación
- [ ] Botón "Generar Preview" funciona

### Testing de Rendimiento
- [ ] Generación de preview es rápida (< 30s para video de 3 min)
- [ ] Generación de video final es aceptable
- [ ] No hay bloqueo de UI durante generación

---

## 📚 Referencias

### Formato ASS
- [Documentación ASS](https://github.com/libass/libass/wiki/ASS-Specification)
- [Códigos de efectos ASS](https://github.com/libass/libass/wiki/ASS-Tags)

### FFmpeg Subtitles
- [FFmpeg Subtitles Filter](https://ffmpeg.org/ffmpeg-filters.html#subtitles-1)
- [FFmpeg ASS Support](https://trac.ffmpeg.org/wiki/HowToBurnSubtitlesIntoVideo)

### MoviePy
- [MoviePy Documentation](https://zulko.github.io/moviepy/)

---

## ✅ Checklist de Desarrollo

### Preparación
- [ ] Analizar formato ASS y códigos de efectos
- [ ] Verificar disponibilidad de FFmpeg en sistemas objetivo
- [ ] Decidir si usar librería pyass o generación manual

### Fase 1: Generador ASS
- [ ] Implementar `SubtitleGenerator`
- [ ] Generar archivo ASS básico
- [ ] Aplicar estilos
- [ ] Aplicar efectos
- [ ] Testing

### Fase 2: Modificar VideoGenerator
- [ ] Agregar parámetro `is_preview`
- [ ] Implementar lógica de preview
- [ ] Testing

### Fase 3: Integración FFmpeg
- [ ] Implementar inserción de subtítulos
- [ ] Manejar errores
- [ ] Testing

### Fase 4: Modificar VideoPreview
- [ ] Eliminar código de tiempo real
- [ ] Implementar carga de video generado
- [ ] Testing

### Fase 5: Trigger de Generación
- [ ] Conectar con StylePanel
- [ ] Implementar generación en background
- [ ] Testing

### Fase 6: Modificar Exportación
- [ ] Usar ASS en exportación
- [ ] Testing

### Fase 7: Limpieza
- [ ] Eliminar código obsoleto
- [ ] Optimización
- [ ] Documentación

---

## 🚨 Consideraciones Importantes

1. **FFmpeg como dependencia**: FFmpeg debe estar instalado en el sistema. Considerar:
   - Incluir FFmpeg en el instalador
   - Verificar disponibilidad al iniciar
   - Mostrar mensaje claro si no está disponible

2. **Rendimiento**: La generación de preview puede ser lenta. Considerar:
   - Generación en thread de fondo
   - Cachear preview si no hay cambios
   - Opción para deshabilitar generación automática

3. **Compatibilidad**: Mantener compatibilidad con proyectos existentes:
   - Migrar proyectos antiguos si es necesario
   - Mantener formato de proyecto compatible

4. **Formato ASS**: ASS es complejo. Considerar:
   - Empezar con funcionalidad básica
   - Agregar efectos gradualmente
   - Validar archivos generados con Aegisub

---

## 📝 Notas de Implementación

### Estructura de Archivo ASS

```
[Script Info]
Title: EasyKaraoke Subtitles
ScriptType: v4.00+

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Default,Arial,48,&H00FFFFFF,&H000000FF,&H00000000,&H80000000,0,0,0,0,100,100,0,0,1,2,0,2,10,10,10,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
Dialogue: 0,0:00:01.00,0:00:03.50,Default,,0,0,0,,Primera línea de subtítulo
```

### Códigos ASS para Efectos

- **Fade in/out**: `{\fad(500,500)}` (fade in 500ms, fade out 500ms)
- **Posición**: `{\pos(x,y)}` (posición absoluta)
- **Color**: `{\c&HBBGGRR&}` (color en formato BGR)
- **Animación**: `{\t(start,end,code)}` (animación entre tiempos)

---

## 🎯 Prioridades

1. **Alta**: Fase 1 (Generador ASS) - Base del sistema
2. **Alta**: Fase 2 (Modificar VideoGenerator) - Reutilización de código
3. **Alta**: Fase 3 (Integración FFmpeg) - Funcionalidad core
4. **Media**: Fase 4 (Modificar VideoPreview) - Cambio de UI
5. **Media**: Fase 5 (Trigger de Generación) - Automatización
6. **Baja**: Fase 6 (Modificar Exportación) - Ya funciona, solo optimizar
7. **Baja**: Fase 7 (Limpieza) - Mejoras finales

---

## 📞 Siguiente Paso

**Recomendación**: Empezar con la Fase 1 (Generador ASS) y hacer testing exhaustivo antes de continuar con las siguientes fases.
