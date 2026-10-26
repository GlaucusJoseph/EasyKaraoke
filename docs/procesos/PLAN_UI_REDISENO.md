# Plan — Rediseño de UI/UX (layout de editor de vídeo)

Decisiones del usuario (2026-10-25): **layout de editor de vídeo**, **interfaz
completa en español e inglés** (seleccionable en Preferencias), **rediseño
completo** en esta ronda.

## Diagnóstico (capturas del estado previo)

| Área | Problema |
|------|----------|
| Jerarquía | 7 botones grises idénticos apilados (Auto-sync = Calibrate Positions); sin acción primaria visible |
| Layout | Rejilla fija 50/20/30 + 60/40; hueco muerto bajo los botones; letra, estilo y archivos visibles a la vez |
| Timeline | Etiquetas `#id` y tiempos `00:00:000` superpuestos; regla de tiempo cruza la forma de onda; marcadores amarillos sin explicar; reproducción activa en verde neón |
| Transporte | Dos reproductores (principal y panel de palabras) |
| Panel de palabras | Dock de media pantalla, 6 botones del mismo peso, `00:00 / 00:00` roto |
| Letra | Texto suelto; "Save Lyrics" + diálogo de confirmación + diálogo de éxito; no se ve qué frase suena |
| Idioma | UI en inglés con cadenas en español sin traducir ("Detalle de palabras", "Vocales:", diálogos de letra) y viceversa |
| Restos | "Open a project to begin" con proyecto abierto; "Auto-sync (WhisperX)" en Preferencias |
| Estilos | 76 `setStyleSheet` inline con colores sueltos que ignoran el tema |

## Diseño objetivo

```
┌ Barra: [Proyecto · Guardado]  ↶ ↷        [✦ Auto-sync] [◉ Vista previa] [⇪ Exportar] ┐
├──────────────────────────────────────────────┬──────────────────────────────┤
│                                              │ [Letra] [Estilo] [Proyecto]  │
│              VÍDEO (ASS en vivo)             │                              │
│                                              │   inspector (una pestaña)    │
│  ⏮  ▶  ⏭   0.25x ▾      01:12.4 / 04:02      │                              │
├──────────────────────────────────────────────┴──────────────────────────────┤
│ 0:00    0:30    1:00    1:30 …   regla legible                               │
│ ▁▂▅▇▅▂ forma de onda   [Utakata hojicha][Sarumane no…] ⚠2  ⚑ ancla           │
│ ── palabras de la frase seleccionada (sin segundo reproductor) ──            │
└──────────────────────────────────────────────────────────────────────────────┘
```

Todo redimensionable con `QSplitter`. Un solo reproductor.

## Fases

| Fase | Contenido | Estado |
|------|-----------|--------|
| U0 | Script de capturas `build_tools/ui_snapshot.py` (arranque real: QSS + traducciones + proyecto) | `[x]` |
| U1 | Sistema visual: tokens de tema, QSS nuevo, roles de botón, iconos SVG | `[x]` |
| U2 | Layout: barra superior con acciones primarias, splitters, inspector con pestañas | `[x]` |
| U3 | Timeline legible: regla adaptativa, texto en bloques, dudosas visibles, colores de estado | `[x]` |
| U4 | Panel de palabras integrado bajo la timeline, sin transporte duplicado, botones compactos | `[x]` |
| U5 | Letra: aplicar sin diálogos redundantes (Ctrl+Enter), frase actual resaltada | `[x]` |
| U6 | i18n completo es/en: todas las cadenas con `tr()`, `.ts` completos, `.qm` compilados | `[x]` |
| U7 | Restos y bugs visibles; verificación con capturas y suite completa | `[x]` |

## Reglas

- Las señales públicas de los componentes (`ControlPanel`, `TimelineWidget`,
  `LyricsEditor`, `StylePanel`, `WordTimingsPanel`) se conservan: los tests y
  el cableado de `MainWindow` dependen de ellas.
- Techo de UI (`.cursor/rules/ui-loc-ceiling.mdc`): módulos nuevos ≤ 800 LOC;
  extraer en vez de engordar `main_window.py`.
- Colores solo desde `src/utils/theme.py`; ningún `setStyleSheet` con colores
  literales nuevos.
- Cada fase: tests verdes + capturas revisadas + commit.

## Bitácora

| Fecha | Fase | Estado | Nota |
|-------|------|--------|------|
| 2026-10-25 | — | Plan creado | Diagnóstico con capturas del estado previo |
| 2026-10-25 | U0–U5 | `[x]` | Layout de editor, tokens + QSS plantilla, iconos SVG, timeline legible, panel de palabras sin 2º reproductor, letra con Ctrl+Enter y frase actual seguida |
| 2026-10-25 | U6 | `[x]` | ~400 cadenas en es/en; `build_tools/i18n_check.py` + `tests/test_i18n_coverage.py` evitan regresiones |
| 2026-10-25 | U7 | `[x]` | Preferencias sin WhisperX y calidad deshabilitada con `karaoke`; sin modales de éxito al crear/abrir; tests aislados de `config.json` real |
