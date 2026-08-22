# Plan de Arquitectura y Evolución — EasyKaraoke

Documento maestro que unifica el roadmap de [FASES_ADICIONALES.md](FASES_ADICIONALES.md), las lecciones de [GUIA_DESARROLLO.md](GUIA_DESARROLLO.md) y el plan de refactor de la capa UI.

**Propósito:** indicar qué falta, qué mejorar, en qué orden hacerlo, y hacia qué arquitectura converger.

**Documentos relacionados:**

| Documento | Rol a partir de ahora |
|-----------|----------------------|
| **PLAN_ARQUITECTURA.md** (este) | Fuente de verdad para evolución, deuda técnica y refactor |
| [GUIA_DESARROLLO.md](GUIA_DESARROLLO.md) | Referencia histórica: setup, fases 1–17 ya completadas, troubleshooting |
| [FASES_ADICIONALES.md](FASES_ADICIONALES.md) | Referencia de diseño de features; el estado y prioridades viven aquí |
| [README.md](README.md) | Usuario final y desarrollo rápido |

---

## Tabla de contenidos

1. [Estado actual del proyecto](#1-estado-actual-del-proyecto)
2. [Problemas y oportunidades](#2-problemas-y-oportunidades)
3. [Arquitectura objetivo](#3-arquitectura-objetivo)
4. [Inventario de módulos UI grandes](#4-inventario-de-módulos-ui-grandes)
5. [Roadmap por fases](#5-roadmap-por-fases)
6. [Fase A — Fundamentos de calidad](#6-fase-a--fundamentos-de-calidad)
7. [Fase B — Refactor de la capa UI](#7-fase-b--refactor-de-la-capa-ui)
8. [Fase C — Features pendientes](#8-fase-c--features-pendientes)
9. [Fase D — Calidad avanzada y distribución](#9-fase-d--calidad-avanzada-y-distribución)
10. [Criterios de éxito](#10-criterios-de-éxito)
11. [Decisiones abiertas](#11-decisiones-abiertas)

---

## 1. Estado actual del proyecto

### Lo que ya funciona

| Área | Estado | Ubicación principal |
|------|--------|---------------------|
| Gestión de proyectos (`project.json`) | ✅ Completo | `src/core/project_manager.py` |
| Modelo de letras (bloques, grupos, word timings) | ✅ Completo | `src/models/lyrics.py` |
| Parser de letras | ✅ Completo | `src/core/parser.py` |
| Sincronización manual (línea + palabra) | ✅ Completo | `timeline_widget`, `manual_sync_dialog`, `word_sync_dialog` |
| Auto-sync con Whisper | ✅ Completo | `src/core/auto_sync.py` |
| Generación ASS + export/preview con FFmpeg | ✅ Completo | `subtitle_generator.py`, `video_generator.py` |
| Sistema de estilos (global → grupo → bloque) | ✅ Completo | `LyricsModel`, `style_panel` |
| i18n (es/en) | ✅ Parcial | `resources/translations/` |
| Empaquetado Windows + Linux | ✅ Completo | `build.py`, `easykaraoke.spec` |
| Tests unitarios (core) | ✅ Parcial | `tests/` (~1.000 LOC, 5 módulos) |

### Lo que falta o está incompleto

| Área | Estado | Origen |
|------|--------|--------|
| Fast Preview (preview rápido con vídeo negro) | ❌ Pendiente | FASES_ADICIONALES §2 |
| Build macOS (.app / .dmg) | ❌ Pendiente | FASES_ADICIONALES §3 |
| Exportación ampliada (solo ASS, solo audio, perfiles) | ❌ Pendiente | FASES_ADICIONALES §4 |
| Limpieza de código muerto | ❌ Pendiente | FASES_ADICIONALES §5 |
| CI/CD (GitHub Actions) | ❌ Pendiente | — |
| Refactor UI (módulos >500 líneas) | ❌ Pendiente | Este documento |
| Capa `services/` y `workers/` separada | ❌ Pendiente | Este documento |
| Tests de UI / integración | ❌ Pendiente | — |
| i18n fr/de (mencionados en código, sin `.ts`) | ❌ Pendiente | GUIA_DESARROLLO Fase 16 |
| Preview en tiempo real sin re-encode (render ASS en QWidget) | 💡 Opcional | FASES_ADICIONALES §2 paso 5 |

### Desalineación documentación ↔ código

Actualizar cuando se toque cada área:

- **GUIA_DESARROLLO.md** describe auto-sync con Librosa/VAD/Vosk; el motor real es **Whisper** (`auto_sync.py`).
- **GUIA_DESARROLLO.md** lista rutas antiguas (`menu_bar.py` suelto); la estructura real usa subcarpetas por componente.
- **GUIA_DESARROLLO.md** “Próximos pasos inmediatos” apunta a Fase 1 (ya superada).
- `vosk` aparece en `requirements-lock.txt` pero no se usa en el código.

---

## 2. Problemas y oportunidades

### Problemas actuales

1. **Monolitos UI** — Varios archivos superan 1.500–2.500 líneas. Mezclan pintado, estado, lógica de negocio y señales Qt.
2. **`main_window.py` como orquestador pesado** — Define workers (`PreviewGenerationWorker`, `AutoSyncWorker`) y conecta todos los subsistemas (~1.390 líneas).
3. **Sin red de seguridad automatizada** — No hay CI; `ruff` está en requirements pero no se ejecuta de forma sistemática.
4. **Cobertura de tests desigual** — Core bien cubierto; UI, video y workers sin tests.
5. **Dependencias pesadas** — PyQt6 + torch + MoviePy complican empaquetado y arranque en frío.
6. **Ruta MoviePy TextClip** — Fallback en `video_generator.py` que el flujo principal ya no usa (FFmpeg ASS).

### Oportunidades (inspiración externa)

De proyectos similares (p. ej. subvid.app) conviene adoptar:

- **Controllers delgados** — La UI solo emite eventos; un controller decide qué servicio llamar.
- **Workers aislados** — Toda tarea larga fuera de widgets y de `main_window`.
- **Módulos pequeños** — Objetivo: **< 400 líneas** por archivo; máximo tolerable **~ 600**.
- **Factory/wiring centralizado** — Un solo lugar donde se ensamblan dependencias (equivalente a `app.ts`).

---

## 3. Arquitectura objetivo

### Principios

1. **Separación estricta de capas** — UI no importa Whisper, MoviePy ni FFmpeg directamente.
2. **Una responsabilidad por módulo** — Si un archivo hace pintado + playback + drag, se divide.
3. **Estado en el modelo** — `LyricsModel` y `ProjectManager` son la fuente de verdad; la UI solo refleja y propaga cambios.
4. **Workers para I/O pesado** — Transcripción, waveform, preview, export: siempre en `QThread`.
5. **Testabilidad** — Toda lógica que no sea pintado Qt debe vivir en `core/` o `services/` y ser testeable sin GUI.

### Diagrama de capas

```
┌─────────────────────────────────────────────────────────────┐
│  ui/                                                         │
│  main_window.py (layout + wiring mínimo)                     │
│  controllers/  ← conectan señales UI ↔ servicios             │
│  components/   ← widgets pequeños, sin lógica de negocio     │
│  dialogs/      ← formularios; delegan en controllers         │
└──────────────────────────┬──────────────────────────────────┘
                           │ señales / llamadas
┌──────────────────────────▼──────────────────────────────────┐
│  services/  (NUEVO)                                          │
│  ProjectService, SyncService, PreviewService, ExportService  │
└──────────────────────────┬──────────────────────────────────┘
                           │
┌──────────────────────────▼──────────────────────────────────┐
│  workers/  (NUEVO)                                           │
│  AutoSyncWorker, PreviewWorker, WaveformWorker, ExportWorker │
└──────────────────────────┬──────────────────────────────────┘
                           │
┌──────────────────────────▼──────────────────────────────────┐
│  core/ + models/                                             │
│  auto_sync, video_generator, subtitle_generator, lyrics, ...   │
└─────────────────────────────────────────────────────────────┘
```

### Estructura de carpetas objetivo

```
src/
├── main.py
├── models/
│   └── lyrics.py
├── core/                          # Lógica pura, sin PyQt
│   ├── auto_sync.py
│   ├── parser.py
│   ├── project_manager.py
│   ├── subtitle_generator.py
│   └── video_generator.py
├── services/                      # NUEVO — orquestación app-level
│   ├── __init__.py
│   ├── project_service.py
│   ├── sync_service.py
│   ├── preview_service.py
│   └── export_service.py
├── workers/                       # NUEVO — todos los QThread
│   ├── __init__.py
│   ├── auto_sync_worker.py
│   ├── preview_worker.py
│   ├── waveform_worker.py
│   └── export_worker.py
├── ui/
│   ├── main_window.py             # ~200–350 líneas
│   ├── app_wiring.py              # NUEVO — ensambla controllers + services
│   ├── controllers/
│   │   ├── main_controller.py
│   │   ├── timeline_controller.py
│   │   ├── style_controller.py
│   │   └── export_controller.py
│   ├── components/
│   │   ├── control_panel/
│   │   ├── lyrics_editor/
│   │   ├── timeline_widget/       # dividido (ver §4)
│   │   ├── style_panel/           # dividido (ver §4)
│   │   ├── video_preview/         # dividido (ver §4)
│   │   ├── menu_bar/
│   │   └── speed_control/
│   └── dialogs/
└── utils/
    ├── config.py
    ├── theme.py
    └── translator.py
```

### Patrón Controller (PyQt)

Cada controller:

- Recibe referencias a widgets y servicios en el constructor.
- Conecta `widget.signal → handler` en `setup_connections()`.
- Los handlers llaman a `services/` o lanzan `workers/`.
- Emite señales hacia `MainWindow` solo para cambios de layout/estado global.

Ejemplo de flujo Auto-sync:

```
ControlPanel.auto_sync_clicked
  → MainController.on_auto_sync()
    → SyncService.validate_preconditions()
    → AutoSyncWorker.start()
      → core.auto_sync.sync_lyrics_to_audio()
    → MainController.on_sync_finished()
      → ProjectService.save_state()
      → timeline.refresh(), preview.refresh()
```

---

## 4. Inventario de módulos UI grandes

Límite objetivo: **≤ 400 líneas** por archivo. Refactor obligatorio si supera **600**.

| Archivo | Líneas actuales | Problema | División propuesta |
|---------|----------------:|----------|-------------------|
| `style_panel/style_panel.py` | 2.508 | UI de grupo + bloque + previews + lógica de estilos | Ver §7.2 |
| `timeline_widget/timeline_widget.py` | 2.289 | Waveform + playback + drag + pintado + teclado | Ver §7.3 |
| `dialogs/manual_sync_dialog.py` | 2.228 | Diálogo completo de sync manual | Ver §7.4 |
| `video_preview/video_preview.py` | 1.661 | Player + controles + estado preview | Ver §7.5 |
| `main_window.py` | 1.390 | Layout + workers + wiring de todo | Ver §7.1 |
| `core/video_generator.py` | 1.728 | Preview + export + FFmpeg + fallback MoviePy | Mover a `core/video/` (§7.6) |
| `dialogs/export_video_dialog.py` | 955 | UI + lógica de perfiles mezclada | §8.3 + `export_controller` |
| `dialogs/word_sync_dialog.py` | 635 | Aceptable tras Fase B; revisar | Opcional |

---

## 5. Roadmap por fases

Orden recomendado: **calidad → refactor → features → distribución avanzada**.

```
Fase A (fundamentos)     ──► 1–2 semanas
        │
        ▼
Fase B (refactor UI)     ──► 3–6 semanas (incremental, un módulo por PR)
        │
        ├──► Fase C (features) puede empezar en paralelo tras B.1
        │
        ▼
Fase D (CI avanzado, macOS, tests integración)
```

| Fase | Nombre | Prioridad | Depende de |
|------|--------|-----------|------------|
| **A** | Fundamentos de calidad | 🔴 Alta | — |
| **B** | Refactor capa UI | 🔴 Alta | A.1 (ruff en CI) |
| **C** | Features pendientes | 🟡 Media | B parcial (no bloqueante) |
| **D** | Calidad avanzada y macOS | 🟢 Baja-media | A, B |

---

## 6. Fase A — Fundamentos de calidad

**Objetivo:** establecer disciplina antes de tocar features o dividir módulos.

### A.1 — Linting y formato

- [ ] Crear `pyproject.toml` con configuración de `ruff` (reglas: imports, unused, pyupgrade).
- [ ] Ejecutar `ruff check src tests` y corregir warnings existentes.
- [ ] Añadir `ruff format` o acordar estilo manual consistente.

### A.2 — CI mínima (GitHub Actions)

- [ ] Workflow `.github/workflows/ci.yml`:
  - `pip install -r requirements.txt`
  - `ruff check src tests`
  - `pytest tests/ -q`
- [ ] Ejecutar en push/PR a `main`.

### A.3 — Sincronizar documentación

- [ ] Añadir nota al inicio de `GUIA_DESARROLLO.md`: “histórico; ver PLAN_ARQUITECTURA.md”.
- [ ] Actualizar sección de auto-sync en GUIA: Whisper, no Vosk/Librosa-VAD.
- [ ] Eliminar o marcar `vosk` como no usado en `requirements.txt` / lock.
- [ ] Actualizar diagrama de estructura de carpetas en GUIA (§ Estructura del Proyecto).

### A.4 — Auditoría de código muerto (FASES_ADICIONALES §5)

- [ ] `ThemeManager.get_stylesheet_snippet` — eliminar o usar.
- [ ] `_create_text_clip_for_block` en `video_generator.py` — eliminar o documentar como deprecated.
- [ ] Helpers no usados en `timeline_widget.py`.
- [ ] Revisar campos de `config.py` y `project.json` sin uso.

**Entregable Fase A:** CI verde, `ruff` limpio, docs alineados con Whisper.

---

## 7. Fase B — Refactor de la capa UI

**Regla de oro:** un módulo por PR; tests existentes deben seguir pasando; probar manualmente el flujo afectado.

### B.0 — Crear esqueleto `services/` y `workers/`

**Paso a paso:**

1. Crear `src/workers/` y mover `PreviewGenerationWorker` y `AutoSyncWorker` desde `main_window.py`.
2. Crear `src/services/sync_service.py` con validaciones (hay audio, hay bloques, idioma/modelo desde config).
3. Crear `src/ui/app_wiring.py` que instancia servicios, workers y controllers.
4. Reducir `main_window.py` a: layout, creación de widgets, llamada a `app_wiring.setup(main_window)`.

**Criterio de done:** `main_window.py` < 500 líneas; workers en `src/workers/`.

---

### B.1 — `main_window.py` → controller delgado

| Paso | Acción |
|------|--------|
| 1 | Extraer `MainController` con métodos: `on_project_opened`, `on_auto_sync`, `on_generate_preview`, `on_export`. |
| 2 | Mover conexiones de señales de `MainWindow.__init__` a `MainController.setup_connections()`. |
| 3 | Estado compartido (proyecto actual, flags de cancelación) vive en `ProjectService`, no en `MainWindow`. |
| 4 | `MainWindow` solo expone getters de widgets para el controller. |

**Archivos resultantes:**

```
ui/controllers/main_controller.py   (~250–400 líneas)
ui/main_window.py                   (~200–350 líneas)
```

---

### B.2 — `style_panel/` (2.508 → ~6 archivos)

```
style_panel/
├── __init__.py
├── style_panel.py              # Contenedor: layout + tabs/secciones (~150 líneas)
├── group_style_section.py      # Panel superior de grupos (~350 líneas)
├── block_style_section.py      # Panel inferior de bloque (~350 líneas)
├── style_controls.py           # Widgets reutilizables: color, fuente, tamaño (~300 líneas)
├── effect_controls.py          # Fade, slide, posición (~250 líneas)
└── style_preview_widget.py     # Mini preview del estilo (~200 líneas)
```

| Paso | Acción |
|------|--------|
| 1 | Identificar métodos por sección (grupo vs bloque vs efectos). |
| 2 | Extraer widgets internos a clases propias con señales `style_changed`. |
| 3 | `StyleController` recibe cambios y actualiza `LyricsModel` vía `ProjectService`. |
| 4 | Tests: reutilizar `test_style_utils.py`; añadir tests de resolución de estilos si hace falta. |

---

### B.3 — `timeline_widget/` (2.289 → ~7 archivos)

```
timeline_widget/
├── __init__.py
├── timeline_widget.py          # QWidget contenedor (~200 líneas)
├── timeline_view.py            # QGraphicsView / área de scroll (~250 líneas)
├── block_item.py               # Item gráfico por bloque (~300 líneas)
├── waveform_layer.py           # Carga y pintado de waveform (~350 líneas)
├── playback_cursor.py          # Cursor de tiempo / sincronización (~200 líneas)
├── drag_controller.py          # Drag, snap, teclado nudge (~350 líneas)
└── timeline_constants.py       # Colores, alturas, zoom (~50 líneas)
```

| Paso | Acción |
|------|--------|
| 1 | Extraer `WaveformWorker` (si está inline) a `workers/waveform_worker.py`. |
| 2 | Separar pintado (`paintEvent`) de lógica de datos (`LyricsModel` → posiciones). |
| 3 | `TimelineController` conecta selección de bloque ↔ `StylePanel` ↔ `LyricsEditor`. |
| 4 | Eliminar helpers de coordenadas muertos (Fase A.4). |

---

### B.4 — `manual_sync_dialog.py` (2.228 → ~4 archivos)

```
dialogs/manual_sync/
├── __init__.py
├── manual_sync_dialog.py       # Shell del diálogo (~200 líneas)
├── sync_session_controller.py  # Estado de sesión, bloque actual, avance (~400 líneas)
├── sync_timeline_embed.py      # Timeline reducida embebida (~400 líneas)
└── sync_instructions.py        # UI de ayuda / atajos (~150 líneas)
```

Reutilizar componentes de `timeline_widget/` donde sea posible en lugar de duplicar lógica de drag/playback.

---

### B.5 — `video_preview/` (1.661 → ~4 archivos)

```
video_preview/
├── __init__.py
├── video_preview.py            # Contenedor (~150 líneas)
├── media_player_widget.py      # QMediaPlayer + QVideoWidget (~350 líneas)
├── preview_controls.py         # Play/pause, seek, speed (~250 líneas)
└── preview_state.py            # Estado: ruta actual, loading, error (~200 líneas)
```

---

### B.6 — `core/video_generator.py` (1.728 → subpaquete)

No es UI, pero bloquea mantenibilidad del preview/export.

```
core/video/
├── __init__.py                 # Re-exporta API pública
├── generator.py                # Orquestador (~300 líneas)
├── ffmpeg_subtitles.py         # Burn-in ASS (~400 líneas)
├── fast_preview.py             # NUEVO — Fase C.1 (~250 líneas)
└── encoding_profiles.py        # Presets preview vs export (~150 líneas)
```

Eliminar o aislar fallback MoviePy TextClip en módulo `legacy_moviepy.py` marcado deprecated.

---

## 8. Fase C — Features pendientes

Features de FASES_ADICIONALES.md, con estado y pasos actualizados.

### C.0 — Auto-sync Whisper ✅ HECHO

Implementado en `src/core/auto_sync.py`. Pasos 1–8 de FASES_ADICIONALES §1 completados.

Mejoras opcionales futuras:

- [ ] Barra de progreso con % por fase (transcribir / matching / palabras).
- [ ] Cancelación limpia del worker Whisper.
- [ ] Test de integración opcional con modelo `tiny` (marcado `@pytest.mark.slow`).

---

### C.1 — Fast Preview ❌ PENDIENTE

**Contexto:** el preview actual re-encodea el vídeo fuente cada vez. Fast Preview usa un vídeo negro base + `.ass` regenerado (mucho más rápido).

**Prerrequisito recomendado:** `core/video/fast_preview.py` (Fase B.6).

| Paso | Acción | Archivo |
|------|--------|---------|
| 1 | Función `ensure_fast_preview_base(project_dir, media_path, duration, resolution)` — genera `fast_preview_base.mp4` una vez vía FFmpeg | `core/video/fast_preview.py` |
| 2 | Función `generate_fast_preview(base_path, ass_path, output_path)` — superpone ASS sobre base negra | `core/video/fast_preview.py` |
| 3 | `PreviewService.generate_fast()` — orquesta pasos 1–2 | `services/preview_service.py` |
| 4 | Botón **Fast Preview** en `ControlPanel` | `control_panel.py` |
| 5 | Worker `FastPreviewWorker` | `workers/preview_worker.py` |
| 6 | Invalidar `fast_preview_base.mp4` si cambia media o duración | `ProjectService` |
| 7 | (Opcional) Render ASS en QWidget sin FFmpeg — instantáneo pero más complejo | `video_preview/` |

**Criterio de done:** Fast Preview perceptiblemente más rápido que preview completo en proyecto de 3+ min.

---

### C.2 — Exportación ampliada ❌ PENDIENTE

**Prerrequisito recomendado:** `ExportController` + `ExportService` (Fase B).

| Paso | Acción |
|------|--------|
| 1 | Crear `ExportProfile` dataclass en `src/models/export_profile.py` |
| 2 | Perfiles: solo vídeo, vídeo+ASS, vídeo con subs quemados+ASS, solo audio, solo subtítulos |
| 3 | UI en `ExportVideoDialog`: selector de perfil |
| 4 | `ExportService.export(profile)` — delega en `SubtitleGenerator` / `VideoGenerator` / FFmpeg |
| 5 | Barra de progreso unificada para export multi-archivo |
| 6 | Tests: `test_export_profiles.py` — verificar que “solo subtítulos” no invoca video |

**Decisiones pendientes:** ver [§11](#11-decisiones-abiertas).

---

### C.3 — Build macOS ❌ PENDIENTE

| Paso | Acción |
|------|--------|
| 1 | Rama Darwin en `build_tools/download_ffmpeg.py` (arm64 + x86_64) |
| 2 | Ajustar `easykaraoke.spec` para bundle `.app` |
| 3 | Icono `.icns` + `Info.plist` / `--osx-bundle-identifier` |
| 4 | Script `build_tools/build_macos.sh` (+ `.dmg` opcional con `hdiutil`) |
| 5 | Integrar en `build.py` cuando `platform.system() == "Darwin"` |
| 6 | (Opcional) Job macOS en GitHub Actions |

---

### C.4 — Limpieza continua

Integrar en cada PR de Fase B/C:

- [ ] Sin imports no usados (`ruff`).
- [ ] Sin código comentado obsoleto.
- [ ] Docstrings en funciones públicas de `services/` y `core/`.

---

## 9. Fase D — Calidad avanzada y distribución

### D.1 — Ampliar tests

| Área | Tipo de test | Prioridad |
|------|--------------|-----------|
| `services/sync_service.py` | Unit | Alta |
| `services/export_service.py` | Unit | Alta |
| `core/video/fast_preview.py` | Unit con FFmpeg mockeado | Media |
| Controllers | Unit con `QApplication` fixture | Media |
| Flujo proyecto → sync → export | Integración | Baja |

### D.2 — Tipado

- [ ] Añadir `pyproject.toml` con configuración `mypy` (modo gradual: `core/`, `services/`, `models/` estrictos primero).
- [ ] Tipar señales y slots en controllers nuevos.

### D.3 — i18n completo

- [ ] Completar cadenas sin traducir en UI refactorizada.
- [ ] Decidir si se implementan fr/de o se eliminan del selector.

### D.4 — Performance

- [ ] Perfil de arranque (import torch bajo demanda solo al auto-sync).
- [ ] Cache de waveform en disco por proyecto.
- [ ] Revisar si MoviePy puede limitarse a rutas que aún lo necesiten.

---

## 10. Criterios de éxito

### Arquitectura

- [ ] Ningún archivo en `src/ui/` supera **600 líneas** (objetivo **400**).
- [ ] `main_window.py` < **350 líneas**.
- [ ] Cero imports de `whisper`, `moviepy`, `torch` dentro de `src/ui/`.
- [ ] Todos los `QThread` viven en `src/workers/`.

### Calidad

- [ ] CI verde en cada PR (ruff + pytest).
- [ ] ≥ **120** tests unitarios (subir desde ~86).
- [ ] Documentación de auto-sync coherente en README, GUIA y este plan.

### Producto

- [ ] Fast Preview operativo.
- [ ] Al menos **3 perfiles** de exportación nuevos.
- [ ] (Opcional) Build macOS documentado y reproducible.

---

## 11. Decisiones abiertas

Registrar aquí la decisión cuando se tome.

| # | Pregunta | Opciones | Estado |
|---|----------|----------|--------|
| 1 | ¿Eliminar fallback MoviePy TextClip? | Eliminar / Mantener en `legacy_moviepy.py` | ⬜ Pendiente |
| 2 | ¿Fast Preview con o sin audio en base negra? | Con audio del proyecto / Sin audio | ⬜ Pendiente |
| 3 | ¿Preview instantáneo en QWidget (sin FFmpeg)? | Sí, Fase C.1 paso 7 / No, solo fast encode | ⬜ Pendiente |
| 4 | macOS: ¿solo `.app` o también `.dmg`? | .app / .app + .dmg | ⬜ Pendiente |
| 5 | macOS: ¿code signing en CI? | Solo docs / CI con secrets | ⬜ Pendiente |
| 6 | Export: ¿formato SRT además de ASS? | Sí / No | ⬜ Pendiente |
| 7 | Export “vídeo sin fondo”: ¿negro o alpha? | Negro / Alpha (más complejo) | ⬜ Pendiente |
| 8 | ¿Deprecar `GUIA_DESARROLLO.md` progresivamente? | Mantener histórico / Dividir en docs/ | ⬜ Pendiente |

---

## Apéndice — Checklist rápido por sesión de trabajo

Antes de empezar un bloque de refactor:

1. ¿Qué módulo toco? → Uno solo.
2. ¿Hay test que cubra la lógica que muevo? → Si no, escribir test primero en `core/` o `services/`.
3. ¿La UI sigue igual para el usuario? → Verificar manualmente el flujo.
4. ¿`pytest` y `ruff` pasan? → Obligatorio antes de merge.
5. ¿Actualizo este documento? → Marcar checklist de la fase correspondiente.

---

## Historial

| Fecha | Cambio |
|-------|--------|
| 2026-07-05 | Creación del documento; unifica FASES_ADICIONALES + GUIA + plan refactor UI |

---

**Próximo paso recomendado:** Fase A (CI + ruff + alinear docs) y luego B.0 (extraer workers de `main_window.py`).
