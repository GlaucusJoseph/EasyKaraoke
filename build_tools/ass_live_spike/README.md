# ASS live spike (plan 0.2) — harness aislado

**Candidata:** A — `libasslite` + `libasslite-bundle` (libass).  
**No** se integra en `MainWindow` / `VideoPreview`.

## Instalación (una vez)

Desde la raíz del repo, con el venv del proyecto (Python 3.13):

```bash
venv/Scripts/pip.exe install -r build_tools/ass_live_spike/requirements-spike.txt
```

## Comandos exactos

### 1) Fixtures ASS (+ vídeo negro opcional)

```bash
venv/Scripts/python.exe build_tools/ass_live_spike/make_fixtures.py --with-video
```

Salida en `build_tools/ass_live_spike/out/` (`subtitles.ass`, `sample_black.mp4` si hay FFmpeg).

### 2) Smoke headless (T0.2.a — sin GUI)

```bash
venv/Scripts/python.exe build_tools/ass_live_spike/smoke_headless.py
```

Esperado: `T0.2.a PASS`, PPMs en `out/`, línea `reload_ass rebuild+render_ms=…`.  
Si falta libasslite: sale `SKIP` con código 0 (documentado).

### 3) Humo visual GUI

```bash
venv/Scripts/python.exe build_tools/ass_live_spike/harness_gui.py
```

Canvas **software** (QLabel opaco). No usa `QVideoWidget`: en Windows el HWND
nativo tapa overlays hermanos (por eso el 1er humo se veía negro con `layers=7`).

Checklist (copiar resultado al plan):

```
[ ] Play → fill karaoke \kf visible (texto abajo sobre fondo azul oscuro)
[ ] Seek adelante/atrás → subtítulo correcto
[ ] Botón "Reload ASS (recolor)" → texto pasa a rosa, sin encode FFmpeg
[ ] Latencia percibida reload: ___ s (o ms del status)
[ ] OS / GPU / backend: ___
[ ] ¿Bastante rápido para edición diaria? Sí / No
```

## Notas técnicas

- PlayRes ASS = 1920×1080; display del spike = 854×480 (`storage_size` / `frame_size`).
- Recarga ASS = **nuevo** `AssRenderer(bytes)` (no API in-place); latencia medida en smoke/GUI.
- Composición de capas: `ass_compose.py` — alpha libass **invertido**
  (`opacity = 255 - (color & 0xFF)`); bitmap = máscara × color `0xRRGGBBAA`.
- Packaging spike (0.3): ver [PACKAGING_SPIKE.md](PACKAGING_SPIKE.md).
- Si el overlay se veía todo negro en un humo anterior: era compose y/o
  `QVideoWidget` HWND (ya corregidos). Re-ejecutar GUI si hace falta.
