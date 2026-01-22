# Solución de Problemas: Video sin Subtítulos

## Problema: El video se genera pero no tiene subtítulos

### Causa Más Común

Los bloques de letra **NO están sincronizados** con el audio. Los bloques necesitan tener timings definidos (start_time y end_time) para aparecer en el video.

### Cómo Verificar

#### Método 1: En el Diálogo de Exportación

Cuando abres el diálogo de exportación (File → Export Video), verás información sobre tu proyecto:

- **✓ Verde "X bloques listos para exportar"**: Los subtítulos aparecerán en el video
- **⚠ Rojo "SIN BLOQUES SINCRONIZADOS"**: El video NO tendrá subtítulos

#### Método 2: Ejecutar Script de Diagnóstico

```bash
python debug_export.py "ruta/a/tu/proyecto.json"
```

Este script te dirá exactamente:
- Cuántos bloques hay
- Cuántos están sincronizados
- Si hay algún problema con los archivos

### Solución: Sincronizar los Bloques

#### Opción 1: Sincronización Manual (Recomendado)

1. Asegúrate de tener:
   - ✓ Proyecto abierto
   - ✓ Archivo de audio/video cargado
   - ✓ Letra parseada en bloques

2. Haz clic en **"Configuración Manual"** en el Panel de Control

3. El diálogo de sincronización te guiará:
   - Reproduce el audio
   - Para cada bloque de letra, presiona **ESPACIO** o **Enter** cuando escuches esa línea
   - Los timings se guardan automáticamente

4. Una vez sincronizado, cierra el diálogo

5. Ahora puedes exportar con **"Exportar Video"**

#### Opción 2: Sincronización con Archivos LRC

Si tienes un archivo LRC con timings:

1. Carga el archivo LRC en el editor de letras
2. Los timings se importarán automáticamente
3. Guarda el proyecto
4. Exporta el video

### Verificar que Funcionó

Después de sincronizar:

1. Ve a File → Export Video
2. Deberías ver en verde: "✓ X bloques listos para exportar"
3. También verás la lista de los primeros bloques con sus timings
4. Ahora sí puedes exportar con subtítulos

### Información Adicional en los Logs

Cuando exportas, el sistema genera logs detallados. Busca en la consola:

```
INFO - Total blocks in model: X, Positioned blocks: Y
```

- Si `Positioned blocks: 0` → No hay subtítulos
- Si `Positioned blocks: > 0` → Debería haber subtítulos

También verás:
```
INFO - Block 1: 'texto...' [0.50s - 3.20s] duration=2.70s
INFO - ✓ Text clip created for block 1
```

Si ves estos mensajes, los subtítulos se están creando correctamente.

### Otros Problemas Posibles

#### 1. Los bloques tienen start_time pero no end_time

**Síntoma**: Algunos bloques no aparecen

**Solución**: Asegúrate de que todos los bloques tengan tanto `start_time` como `end_time` válidos

#### 2. Los timings están fuera del rango del video

**Síntoma**: Subtítulos no aparecen en ciertas partes

**Ejemplo**: Video dura 3 minutos, pero un bloque tiene start_time=250s (más de 4 minutos)

**Solución**: Revisa y corrige los timings en la sincronización manual

#### 3. Estilos con colores invisibles

**Síntoma**: Los subtítulos existen pero no se ven

**Ejemplo**: Color de texto blanco (#FFFFFF) sobre fondo blanco

**Solución**:
1. Ve al Panel de Estilos
2. Cambia el color a uno que contraste (ej: amarillo #FFFF00)
3. Guarda y vuelve a exportar

#### 4. Tamaño de fuente muy pequeño

**Síntoma**: Los subtítulos son difíciles de ver

**Solución**:
1. Panel de Estilos → Font Size
2. Aumenta a 60-80 para videos HD
3. Exporta nuevamente

### Comando de Verificación Rápida

Para verificar rápidamente si tu proyecto tiene bloques sincronizados:

```python
from src.core.project_manager import ProjectManager
from src.models import LyricsModel

pm = ProjectManager()
pm.open_project("ruta/a/proyecto.json")
data = pm.get_project_data()

model = LyricsModel()
model.from_dict_list(data.get("blocks", []))

print(f"Bloques sincronizados: {len(model.get_positioned_blocks())}")
```

### Necesitas Ayuda Adicional?

Si después de seguir estos pasos sigues sin ver subtítulos:

1. Ejecuta el script de diagnóstico: `python debug_export.py proyecto.json`
2. Revisa los logs de la consola durante la exportación
3. Verifica que MoviePy esté instalado correctamente: `pip show moviepy`
4. Intenta con un proyecto de prueba simple:
   - 1 archivo de audio corto (30 segundos)
   - 3-4 bloques de letra
   - Sincroniza manualmente
   - Exporta

## Checklist de Verificación Pre-Exportación

Antes de exportar, verifica que tengas:

- [ ] Proyecto abierto (.json)
- [ ] Archivo de media cargado (audio o video)
- [ ] Letra parseada en bloques (aparecen en el editor)
- [ ] **Bloques sincronizados** (usaste "Configuración Manual")
- [ ] Estilos configurados (al menos color y tamaño)
- [ ] El diálogo de exportación muestra "✓ X bloques listos"

Si todos están marcados, ¡deberías obtener un video con subtítulos perfectos! 🎤✨
