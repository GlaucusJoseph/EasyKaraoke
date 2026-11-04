# Idea — Efectos sobre el video de fondo

Estado: **implementado solo en el export** (2026-11-04). Propuesta original
del 2026-11-01.

Decisiones tomadas:

- **Vista previa:** opción a). Los efectos solo se ven en el video exportado
  y el diálogo lo indica en el tooltip del grupo "Fondo". El `preview.mp4` ya
  no se usa: `PreviewWorker` no se instancia en ningún lado.
- **Por export, no por proyecto:** se recuerda la última elección, igual que
  el resto de opciones de export (claves `bg_*` en `EXPORT_DEFAULT_KEYS`).
- **Controles:** todos son combos, también espejo y color, así se guardan
  como string igual que las demás opciones.
- **Sin presets** por ahora.

## Objetivo

Al exportar un karaoke sobre el video original de la canción, poder aplicarle
efectos al fondo (oscurecer, desenfocar, voltear, zoom, blanco y negro). Así el
resultado se distingue del video original y no es una resubida tal cual.

Además se lee mejor: un fondo más oscuro o desenfocado le da contraste a la
letra.

Esto **no** es una protección de copyright. Content ID detecta sobre todo el
audio, y que la imagen esté transformada no cambia eso. El fin es estético y de
criterio propio. El canal no monetiza y la empresa acepta este tipo de videos.

## Efectos propuestos

Todos son filtros estándar de FFmpeg, ya incluidos en el binario que se
distribuye. Corren en la cadena `-vf` **antes** del `ass=`, así la letra queda
nítida y sin efectos.

| Efecto | Opciones en UI | Filtro FFmpeg |
|---|---|---|
| Oscurecer | No / Leve 20% / Medio 40% / Fuerte 60% | `colorchannelmixer=rr=K:gg=K:bb=K` (K = 1 − nivel). Equivale a una capa negra con opacidad. |
| Desenfoque | No / Leve / Fuerte | `gblur=sigma=S`, con S escalado según la altura de salida para que se vea igual en 720p y 1080p |
| Voltear | Casilla "Espejo horizontal" | `hflip` |
| Color | Original / Blanco y negro | `hue=s=0` |
| Zoom | No / 110% / 120% | `crop=trunc(iw/Z/2)*2:trunc(ih/Z/2)*2` antes del `scale` (recorte centrado, dimensiones pares para yuv420p) |

Orden en la cadena:

```
crop (zoom) → scale → hflip → gblur → hue → colorchannelmixer → ass=
```

- El zoom va antes del `scale` porque recorta el cuadro. Si hay zoom, siempre
  se reescala al tamaño de salida, aunque la resolución elegida sea "Original".
  En ese caso el tamaño sale de `_probe_video_stream`.
- El desenfoque va después del `scale`, así trabaja sobre menos píxeles cuando
  se exporta a menor resolución.
- Si el medio es solo audio, el fondo es `color=black` y los efectos no aplican.

Más adelante se podrían sumar `vignette`, un tinte de color, un `hue` animado o
una imagen o video de fondo propio en vez del original.

## Dónde se conectaría en el código

1. **Modelo de efectos** (nuevo, p. ej. `src/core/background_effects.py`): una
   dataclass `BackgroundEffects(dim, blur, flip, grayscale, zoom)` con métodos
   que devuelven los filtros. Sin dependencias de Qt, fácil de testear.
2. **`VideoGenerator`** ([video_generator.py](../../src/core/video_generator.py)):
   - `generate_video` y `_generate_ffmpeg_video` reciben
     `background_effects: BackgroundEffects | None`.
   - `_build_ffmpeg_video_command` arma `vf_parts` hoy como `scale` → `ass`. Se
     inserta `crop` antes y los filtros de aspecto entre `scale` y `ass`. Solo
     cuando `is_video`.
3. **`VideoExportWorker`** ([video_export_worker.py](../../src/workers/video_export_worker.py)):
   nuevo parámetro que se pasa en `_export_video` y en
   `_export_video_with_separate_ass`. El modo "video limpio + ASS" también lleva
   los efectos, porque solo afectan al fondo.
4. **Diálogo de export** ([export_video_dialog.py](../../src/ui/dialogs/export_video_dialog.py)):
   un grupo "Fondo" con los combos y casillas. Se deshabilita en modo ASS y con
   medios solo audio.
5. **Recordar la última elección**: agregar las claves a `EXPORT_DEFAULT_KEYS`
   en [config.py](../../src/utils/config.py) y a `_option_combos()`. Las
   casillas necesitan guardarse como string o adaptar el guardado.
6. **Traducciones**: cadenas nuevas en `resources/translations/easykaraoke_es.ts`
   / `_en.ts`.

## Decisiones abiertas

- **¿Se ve en la vista previa?** La vista previa en vivo dibuja el ASS con
  libass sobre el reproductor. Los efectos del fondo no aparecerían ahí sin
  trabajo extra. Opciones:
  - a) Solo en el export (lo más simple). Se indica en el diálogo.
  - b) Aplicarlos en el `preview.mp4` generado por FFmpeg
    (`_build_fast_preview_command`). Barato, pero no es en vivo.
  - c) Simularlos en el widget de video (opacidad / efecto Qt). Aproximado y
    con más código.
- **¿Por export o por proyecto?** Si se guardan en el proyecto, cada canción
  recuerda su look y la vista previa podría leerlos. Si son solo del diálogo,
  se recuerda la última elección, igual que el resto de opciones de export.
- **¿Presets?** Por ejemplo "Karaoke clásico" (oscuro 40% + desenfoque leve) o
  "Espejo" (voltear + zoom 110% + oscuro 20%), además de los controles sueltos.

## Costo y riesgos

- **Rendimiento**: `gblur` a 1080p con sigma alto suma tiempo de encode,
  moderado frente a x264. El resto es despreciable.
- **Calidad**: el desenfoque y el oscurecido reducen detalle, así que x264
  necesita menos bitrate para el fondo. Es neutro o positivo.
- **Riesgo bajo**: si no hay efectos activos, el comando de FFmpeg queda
  idéntico al actual.

## Pruebas

- Unit: la dataclass genera los filtros esperados y el orden es correcto.
- `_build_ffmpeg_video_command`: con y sin efectos, con y sin `scale`, con zoom
  y resolución "Original", y con medio solo audio (que ignora los efectos).
- Diálogo: los controles se deshabilitan en modo ASS y la elección se recuerda.
- Manual: exportar un clip corto con cada efecto y revisar que la letra no se
  ve afectada.
