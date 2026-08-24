# Revisión post-plan — EasyKaraoke

**Fecha:** 2026-08-23  
**Contexto:** Tras cerrar el ciclo [PLAN_TRABAJO_MEJORAS.md](PLAN_TRABAJO_MEJORAS.md) (fases 0–11). **Estado:** finalizado (carpeta `docs/procesos/finalizados/`).  
**Propósito:** Foto fresca del estado real del código y, si aplica, un **nuevo ciclo** con la misma lógica operativa (revisión previa → GO → implementar → resultado al cerrar).

---

## Cómo usar este documento

Misma disciplina que el plan anterior:

1. Una sección / subtarea a la vez.
2. **Antes de codear:** ritual de revisión previa (tabla abajo).
3. Al cerrar: rellenar **Resultado al cerrar** + fila en **Bitácora**.
4. El agente **no avanza solo**; solo continúa cuando el usuario lo diga en el chat.
5. No mezclar features nuevas con limpieza estructural en la misma sesión.

### Ritual — Revisión previa

| # | Pregunta | Respuesta |
|---|----------|-----------|
| 1 | ¿El problema de esta sección sigue existiendo? | Sí / No / Parcial |
| 2 | ¿La solución propuesta es la correcta, o hay una más simple? | … |
| 3 | ¿Qué pulir (alcance, nombres, riesgos)? | … |
| 4 | ¿Impacta tests / packaging / i18n? | … |
| 5 | ¿Criterio de “hecho” verificable? | … |
| 6 | Decisión: **GO** / **AJUSTAR** / **POSPONER** | … |

### Leyenda

- `[ ]` Pendiente · `[~]` En curso · `[x]` Hecho · `[-]` Cancelado

---

## Bitácora (ciclo 2)

| Fecha | Fase | Estado | Resumen (1 línea) | Commit / PR | Seguimiento |
|-------|------|--------|-------------------|-------------|-------------|
| 2026-08-23 | R0 | `[x]` | Revisión post-plan escrita; plan movido a `docs/procesos/` | — | Esperar GO del usuario para 12.x |
| 2026-08-23 | 12.1 | `[x]` | Tests alineados a contrato Whisper-friendly; ci_known_failures vacío | `5aa5783` | Suite 194/0/1 |
| 2026-08-23 | 12.2 | `[x]` | Cancel encode real: terminate/kill FFmpeg + best-effort MoviePy | `ca1b7b6` | Suite 198/0/1 |
| 2026-08-23 | 12.3 | `[x]` | Status codes preview/export + tr() UI; EncodeStatus en core | `919e0eb` | Suite 202/0/1 |
| 2026-08-23 | 13.1 | `[x]` | services.preview orquesta ASS+worker; UI solo señales | `3759785` | Suite 206/0/1 |
| 2026-08-23 | 13.2 | `[x]` | FileLoader/WaveformLoader → src/workers | `86a8ac5` | Suite 206/0/1 |
| 2026-08-23 | 13.3 | `[x]` | MainWindow.refresh_project_state(); main.py sin privado | `51dc5d1` | Suite 206/0/1 |
| 2026-08-23 | 14.1 | `[x]` | Timeline: un solo path mouse (drawing widget) | `aee5764` | Suite 206/0/1 |
| 2026-08-23 | 14.2 | `[x]` | StylePanel UI por modo (global/group/individual) | `aa8b492` | Suite 210/0/1 |
| 2026-08-23 | 14.3 | `[x]` | Regla techo UI ≤800 LOC nuevos + cursor rule | `265edcf` | Docs |
| 2026-08-23 | 15.1 | `[x]` | Ruff: añadir I (isort); F401 limpios; UP/E501 diferidos | `6174543` | Suite 210/0/1 |
| 2026-08-23 | 15.2 | `[x]` | Tests cancel: workers → request_cancel (+ VG 12.2) | `0357c30` | Suite 213/0/1 |
| 2026-08-23 | 15.3 | `[x]` | debug_export → build_tools/; stub soundwave vacío | `70a63af` | Suite 213/0/1 |
| 2026-08-23 | 15.4 | `[x]` | Export un pase FFmpeg; sin MoviePy en encode | `02231fa` | Suite 217/0/1 |
| | 12 | | | | |
| | 13 | | | | |
| | 14 | | | | |
| | 15 | | | | |

---

## 1. Veredicto

El ciclo 0–11 **funcionó**: el repo es otra vez una app en capas (core sin Qt, workers con clones, pipeline ASS/FFmpeg, errores tipados, CI con lock). El producto es fuerte (Fast Preview, export multi-modo, overlay live, auto-sync con contrato de cancel=descartar).

La arquitectura **no está “terminada”**: la UI sigue siendo ~63 % del LOC de `src/`, nueve archivos superan 600 líneas, `services/` es delgado (solo subtítulos), y **Cancel de preview/export no mata FFmpeg/MoviePy**. Tiene sentido un **segundo ciclo corto** (fases 12–15), no un rewrite.

| Dimensión | Score (estimado) |
|-----------|------------------|
| Arquitectura interna | **7 / 10** (antes del plan ~4–5; tras plan ~7–7.5; estable) |
| Producto / features | **8 / 10** |
| Calidad / tests / CI | **7.5 / 10** (CI verde ≠ suite local 100 % verde) |
| Mantenibilidad UI | **5.5 / 10** (mejora vs monolitos originales; aún duele) |

---

## 2. Qué está bien ahora

| Área | Evidencia |
|------|-----------|
| Dirección de capas | `core/` no importa UI. `workers` → core/models; `services` → core; UI → todos |
| Dominio sin Qt | `ProjectManager` plano; `ProjectError` + mensajes en UI |
| Thread-safety sync | `clone_for_sync()`; cancel = no aplicar; apply en hilo GUI |
| Preview/export clones | Workers/dialogs clonan el modelo |
| Path de vídeo | Sin TextClip; preview **y export** FFmpeg un pase |
| Deps / CI | Solo PyQt6; lock con whisper/torch; Actions: ruff + pytest |
| Red de tests | ~22 archivos `test_*.py`; parser, roundtrip, golden ASS, overlay, cancel |
| Higiene básica | Sin `except:` desnudos; sin PySide/vosk en código; sin DEBUG `print` en core |
| Encapsulación timeline | API pública; sin `_blocks_model` externo |

**LOC aproximado por paquete:** ui ~13.6k · core ~3.3k · tests ~2.4k · utils ~0.9k · models ~0.5k · workers ~0.5k · services ~0.1k

---

## 3. Hotspots actuales (≥600 LOC)

| ~LOC | Archivo |
|-----:|---------|
| 1949 | `src/ui/components/style_panel/style_panel.py` |
| 1735 | `src/ui/dialogs/manual_sync_dialog.py` |
| 1529 | `src/ui/components/timeline_widget/timeline_widget.py` |
| 1226 | `src/core/video_generator.py` |
| 1103 | `src/ui/components/video_preview/video_preview.py` |
| 986 | `src/ui/main_window.py` |
| 946 | `src/ui/dialogs/export_video_dialog.py` |
| 901 | `src/core/subtitle_generator.py` |
| 765 | `src/ui/components/control_panel/control_panel.py` |

Comparado con baseline Fase 0: bajaron, pero **siguen siendo monolitos**.

---

## 4. Deuda priorizada

### P0 — Correctness / UX

1. **Cancel encode cosmético** — `_cancelled` deja de emitir progreso; no hay `process.terminate()` en FFmpeg ni interrupt fiable de MoviePy.  
   - `src/workers/preview_worker.py` (`cancel`)  
   - `src/workers/video_export_worker.py`  
   - `src/core/video_generator.py` (`_run_ffmpeg_with_progress`)

2. **5 tests baseline desalineados** — `validate_word_timings` se relajó para ruido Whisper; los tests aún esperan fallos estrictos. CI los deselecta (`tests/ci_known_failures.txt`). Local: `bash test.sh` sigue en rojo en esos 5.

### P1 — Arquitectura vs norte

3. **`services/` incompleto** — Solo `subtitles.py`. Preview / export / auto-sync orquestados desde UI + workers → core.  
4. **`MainWindow` orquestador** (~986 LOC) — Preview en mixin; sync/export/calibrate/shortcuts siguen ahí.  
5. **Loaders fuera de `workers/`** — `FileLoaderThread`, `WaveformLoaderThread` aún en UI.

### P2 — Acoplamiento / duplicación

6. **Mouse handlers duplicados** en timeline (deuda Fase 7.3).  
7. **Privados cruzados** — p. ej. `main.py` → `window._update_project_state()`; retranslate via `_retranslate_ui` en hijos.  
8. **Español hardcodeado** en preview/export workers (auto-sync ya usa status codes).  
9. **Export dual-stack** — ~~MoviePy + FFmpeg ASS~~ → **cerrado en 15.4** (un pase FFmpeg). MoviePy queda solo en probes de media/UI.

### P3 — Higiene

10. Ruff mínimo (E9/F…) — deuda de estilo invisible en CI.  
11. `debug_export.py` en raíz (diagnóstico ad-hoc).  
12. Tests UI casi nulos (dialogs gordos, preview widget, control panel).  
13. Tipado débil en UI (~17 % returns) — aceptable si es consciente.

### Seguridad

- Subprocess con argv (sin `shell=True`); escape ASS en filtro — OK para app de escritorio local.

---

## 5. Match con arquitectura objetivo

| Pieza objetivo | Estado |
|----------------|--------|
| `main` wiring limpio | Parcial (usa API privada de MainWindow) |
| MainWindow delgado | **No** |
| `services/` casos de uso | **Parcial** (solo ASS) |
| `workers/` + clones | **Mayormente** (faltan loaders) |
| `core/` puro | **Sí** |
| `models/` / `utils/` | **Sí** |

---

## 6. Mapa del ciclo 2 (propuesto)

| Fase | Tema | Tipo | ROI | Riesgo |
|------|------|------|-----|--------|
| 12 | Cerrar deuda de correctness | Fix | Muy alto | Medio |
| 13 | Completar diagrama (services + workers) | Refactor | Alto | Medio |
| 14 | Reducir monolitos (sin big-bang) | Refactor | Alto | Alto |
| 15 | Barra de calidad | Infra / higiene | Medio | Bajo |

**No reabrir** salvo petición: macOS, idiomas nuevos, tipar toda la UI, rewrite ASS.

---

# FASE 12 — Cerrar deuda de correctness

**Estado:** `[x]`  
**Dependencias:** Ninguna (puede arrancar ya)

## Objetivo

Suite local alineada con el contrato real; Cancel que aborte encode; mensajes de workers traducibles.

## Subtareas

### 12.1 Tests baseline / contrato word timings — `[x]`

1. Decidir: **actualizar tests** al contrato actual (Whisper-friendly) **o** endurecer validación otra vez.  
2. Preferencia sugerida: alinear tests + docs del método; quitar entradas de `ci_known_failures.txt`.  
3. Criterio: `bash test.sh` → 0 failed (salvo skip POSIX en Windows).

**Resultado 12.1:** tests alineados al contrato relajado; phase2 espera interpolación; `ci_known_failures.txt` sin nodeids; README/CI step sin “5 baseline”.

### 12.2 Cancel-encode real — `[x]`

1. Token/flag de cancel hasta `VideoGenerator._run_ffmpeg_with_progress` → `terminate()`/`kill()`.  
2. Best-effort interrupt MoviePy si aplica.  
3. Workers: wait + borrar parciales (ya hay algo).  
4. Test unitario sin encode real (mock Popen / flag).

### 12.3 Status codes preview/export — `[x]`

1. Patrón como `AutoSyncStatus`.  
2. UI mapea con `tr()`.  
3. Quitar strings ES hardcodeados en esos workers.

**Resultado 12.3:** `EncodeStatus`/`PreviewStatus`/`ExportStatus`; workers sin ES user-facing; UI `job_status_messages` + `tr()`.

## Criterio de hecho (fase)

- [x] Sin deselect necesarios en CI por los 5 baseline (o lista vacía documentada). *(12.1)*  
- [x] Cancel preview/export mata el proceso de encode (verificado en humo o test). *(12.2)*  
- [x] Mensajes user-facing de esos workers pasan por i18n. *(12.3)*

## Revisión previa / Resultado al cerrar

```
Revisión previa 12.1 (2026-08-23):
1. Problema sigue: sí — 5 tests vs contrato Whisper-friendly.
2. Solución: alinear tests (no re-endurecer validación).
3. Alcance: test_lyrics (4), test_auto_sync phase2, ci_known_failures, README/CI label.
4. Impacto: tests + CI deselect; sin packaging/i18n.
5. Hecho: bash test.sh → 0 failed.
6. GO.

Resultado al cerrar 12.1:
Fecha / commit: 2026-08-23 (hash en bitácora tras commit)
Hecho:
- validate tests aceptan overlaps/bordes; mensaje "zero or negative duration".
- phase2: test_phase2_interpolates_when_count_mismatch.
- ci_known_failures.txt vacío de nodeids; README sin “5 fallos baseline”.
Desvíos: ninguno.
Validación: source venv && bash test.sh → 194 passed / 1 skipped.
Deja para después: 12.2 cancel-encode; 12.3 status codes.
Contexto siguiente: suite local alineada; cancel encode sigue cosmético.

Revisión previa 12.2 (2026-08-23):
1. Problema sigue: sí — cancel solo seteaba flag.
2. Solución: Event + terminate/kill del Popen; workers llaman request_cancel().
3. MoviePy: best-effort (check antes/después de write); sin kill mid-write fiable.
4. Impacto: tests unitarios mock; sin i18n (12.3).
5. Hecho: cancel mata FFmpeg (test); suite verde.
6. GO.

Resultado al cerrar 12.2:
Fecha / commit: 2026-08-23 (hash en bitácora tras commit)
Hecho:
- VideoGenerationCancelled; request_cancel / _terminate_ffmpeg_process.
- _run_ffmpeg_with_progress observa cancel y termina proceso.
- Preview/export workers propagan cancel al generator.
- tests/test_video_generator_cancel.py (4).
Desvíos: MoviePy mid-write no se interrumpe de forma fiable (documentado).
Validación: source venv && bash test.sh → 198 passed / 1 skipped.
Deja para después: 12.3 status codes; humo manual Cancel preview/export.
Contexto siguiente: encode abortable vía FFmpeg; mensajes ES hardcodeados siguen → 12.3.

Revisión previa 12.3 (2026-08-23):
1. Problema sigue: sí — ES hardcodeado en preview/export workers (+ progress VG).
2. Solución: códigos estables (EncodeStatus en core; Preview/ExportStatus en workers); UI tr().
3. Alcance: workers + VG progress + job_status_messages; sin TS/.qm nuevos.
4. Impacto: tests de mapping; i18n labels EN source (tr).
5. Hecho: sin ES user-facing en esos workers; suite verde.
6. GO.

Resultado al cerrar 12.3:
Fecha / commit: 2026-08-23 (hash en bitácora)
Hecho:
- EncodeStatus en core; PreviewStatus/ExportStatus en workers.
- VideoGenerator emite códigos de progreso.
- UI traduce vía job_status_messages.
- tests/test_job_status_messages.py.
Desvíos: ninguno material.
Validación: source venv && bash test.sh → 202 passed / 1 skipped.
Deja para después: Fase 13 services/workers loaders; humo Cancel + i18n es/en.
Contexto siguiente: Fase 12 cerrada en correctness; arrancar 13.1 si GO.
```

---

# FASE 13 — Completar el diagrama objetivo

**Estado:** `[x]`  
**Dependencias:** 12 recomendada (no bloquea)

## Objetivo

MainWindow más delgado; casos de uso en `services/`; loaders en `workers/`.

### 13.1 Services de casos de uso — `[x]`

- `services/preview.py`, `services/export.py`, `services/auto_sync.py` (nombres a validar en ritual).  
- Workers solo ejecutan jobs; UI llama al service.

### 13.2 Loaders → `src/workers/` — `[x]`

- `FileLoaderThread`, `WaveformLoaderThread`.

### 13.3 API pública MainWindow — `[x]`

- p. ej. `refresh_project_state()`; `main.py` deja de llamar `_update_project_state`.

## Criterio de hecho

- [x] Al menos un flujo (preview o export) orquestado vía service. *(13.1 preview)*  
- [x] Loaders importables desde `src.workers`. *(13.2)*  
- [x] Grep: `main.py` sin `._update_project_state`. *(13.3)*

## Revisión previa / Resultado al cerrar

```
Revisión previa 13.1 (2026-08-23):
1. Problema sigue: sí — preview orquesta ASS+worker en UI.
2. Solución: services/preview.py (prepare/build); UI mantiene señales Qt.
3. Alcance: solo preview (cumple criterio); export/auto_sync thin después.
4. Impacto: test_services_preview; sin i18n.
5. Hecho: preview vía service; suite verde.
6. GO.

Resultado al cerrar 13.1:
Fecha / commit: 2026-08-23 (hash en bitácora)
Hecho:
- services/preview.py: PreviewJob, prepare/create/build_preview_worker.
- MainWindow preview mixin usa build_preview_worker.
- tests/test_services_preview.py.
Desvíos: export/auto_sync services no en esta subtarea (criterio = ≥1 flujo).
Validación: source venv && bash test.sh → 206 passed / 1 skipped.
Deja para después: 13.2 loaders→workers; 13.3 API pública MainWindow; export service.
Contexto siguiente: preview ya pasa por services/; loaders UI siguen fuera de workers/.

Revisión previa 13.2 (2026-08-23):
1. Problema sigue: sí — FileLoaderThread y WaveformLoaderThread en UI.
2. Solución: mover a src/workers/; actualizar imports; shim waveform deprecado.
3. Alcance: move + exports; sin cambios de comportamiento.
4. Impacto: test_waveform_loader apunta a workers.
5. Hecho: importables desde src.workers.
6. GO.

Resultado al cerrar 13.2:
Fecha / commit: 2026-08-23 (hash en bitácora)
Hecho:
- workers/file_loader.py, workers/waveform_loader.py.
- Imports UI/tests actualizados; shim UI waveform.
- Export en workers.__init__.
Validación: bash test.sh → 206 passed / 1 skipped.
Deja para después: 13.3 API pública MainWindow.
Contexto siguiente: loaders en workers/; main.py aún usa API privada MainWindow.

Revisión previa 13.3 (2026-08-23):
1. Problema sigue: sí — main.py llama window._update_project_state.
2. Solución: API pública refresh_project_state(); actualizar call sites.
3. Alcance: rename + main.py; sin features.
4. Impacto: mínimo; suite existente.
5. Hecho: grep main.py sin ._update_project_state.
6. GO.

Resultado al cerrar 13.3 / Fase 13:
Fecha / commit: 2026-08-23 (hash en bitácora)
Hecho: refresh_project_state público; main.py actualizado.
Validación: bash test.sh → 206 passed / 1 skipped.
Fase 13 criterios: service preview [x], loaders workers [x], main sin privado [x].
Contexto siguiente: Fase 13 cerrada; listo para 14.x monolitos.

Revisión previa 14.1 (2026-08-23):
1. Duplicación existe: sí — parent mouse* muerto vs drawing handlers vivos.
2. Solución: eliminar mouse*/wheelEvent del parent; documentar path único.
3. Riesgo bajo (path muerto).
4. Impacto: LOC timeline baja; smoke seek/drag/zoom.
5. Hecho: un solo path documentado.
6. GO.

Resultado al cerrar 14.1:
Fecha / commit: 2026-08-23 (hash en bitácora)
Hecho: eliminados mousePress/Move/Release/wheel del TimelineWidget parent (~330 LOC).
Path vivo: TimelineDrawingWidget → _handle_drawing_widget_*.
Validación: bash test.sh → 206 passed / 1 skipped (+ humo manual recomendado).
Deja para después: 14.2 partir style_panel; 14.3 techo LOC.
Contexto siguiente: mouse unificado; style_panel sigue monolito.
```

---

# FASE 14 — Reducir monolitos (incremental)

**Estado:** `[x]`  
**Dependencias:** 13 ayuda

## Objetivo

Bajar presión de los peores archivos **sin** reescritura total.

### 14.1 Unificar mouse timeline — `[x]`

Eliminar path duplicado parent vs drawing widget.

### 14.2 Partir style_panel por modo — `[x]`

Módulos global/group/individual; handlers pueden quedar al principio.

### 14.3 Regla de techo — `[x]`

Ningún archivo UI **nuevo** >800 LOC sin plan de extracción. Meta intermedia: los 3 peores &lt; ~1200.

## Regla de techo UI (canónica)

| Regla | Detalle |
|-------|---------|
| Techo para **archivos UI nuevos** | ≤ **800 LOC**, salvo plan de extracción en el mismo PR/cambio |
| Hotspots legacy | Pueden seguir grandes; no son licencia para crear monolitos nuevos |
| Meta intermedia | Tres peores UI hacia **&lt; ~1200 LOC** en subtareas dedicadas (no drive-by) |
| Agente / PRs | `.cursor/rules/ui-loc-ceiling.mdc` (`src/ui/**/*.py`) |

**Baseline post-14.2 (UI top 3):** style_panel ~1949 · manual_sync_dialog ~1735 · timeline_widget ~1529 — aún por encima de la meta intermedia.

## Criterio de hecho

- [x] Timeline: un solo camino de mouse documentado. *(14.1)*  
- [x] style_panel LOC baja de forma medible o partido en ≥2 módulos. *(14.2)*  
- [x] Regla de techo anotada y respetada en PRs siguientes. *(14.3 — anotada; cumplimiento = reviews posteriores)*

## Revisión previa / Resultado al cerrar

```
Revisión previa 14.1 (2026-08-23):
1. Duplicación existe: sí — parent mouse* muerto vs drawing handlers vivos.
2. Solución: eliminar mouse*/wheelEvent del parent; documentar path único.
3. Riesgo bajo (path muerto).
4. Impacto: LOC timeline baja; smoke seek/drag/zoom.
5. Hecho: un solo path documentado.
6. GO.

Resultado al cerrar 14.1:
Fecha / commit: 2026-08-23 (hash en bitácora)
Hecho: eliminados mousePress/Move/Release/wheel del TimelineWidget parent (~330 LOC).
Path vivo: TimelineDrawingWidget → _handle_drawing_widget_*.
Validación: bash test.sh → 206 passed / 1 skipped (+ humo manual recomendado).
Deja para después: 14.2 partir style_panel; 14.3 techo LOC.
Contexto siguiente: mouse unificado; style_panel sigue monolito.

Revisión previa 14.2 (2026-08-23):
1. Problema sigue: sí — style_panel.py ~2157 LOC monolito.
2. Solución: builders mode_global/mode_group/mode_individual; handlers quedan.
3. Alcance: solo construcción UI + smoke tests; sin unificar handlers.
4. Impacto: tests/test_style_panel_modes.py; sin i18n/packaging.
5. Hecho: LOC medible ↓ y ≥2 módulos por modo.
6. GO.

Resultado al cerrar 14.2:
Fecha / commit: 2026-08-23 `aa8b492`
Hecho:
- mode_global.py, mode_group.py, mode_individual.py.
- style_panel.py 2157 → 1949 LOC; cablea builders + señales.
- tests/test_style_panel_modes.py (4).
Desvíos: handlers triplicados siguen en style_panel (previsto).
Validación: bash test.sh → 210 passed / 1 skipped.
Deja para después: 14.3 regla de techo; unificar handlers (YAGNI).
Contexto siguiente: style_panel partido por modo; falta anotar techo LOC.

Revisión previa 14.3 (2026-08-23):
1. Problema sigue: sí — no había techo escrito post-plan.
2. Solución: sección canónica en este doc + regla Cursor; no forzar <1200 ahora.
3. Alcance: docs + .cursor/rules; sin refactor extra.
4. Impacto: proceso/agente; suite sin cambios de código.
5. Hecho: regla anotada; meta <1200 queda como seguimiento.
6. GO.

Resultado al cerrar 14.3 / Fase 14:
Fecha / commit: 2026-08-23 (hash en bitácora)
Hecho: Regla de techo UI documentada; ui-loc-ceiling.mdc; hotspots LOC actualizados.
Validación: docs-only (suite previa verde).
Fase 14 criterios: mouse [x], style_panel módulos [x], techo anotado [x].
Contexto siguiente: Fase 15 barra de calidad (ruff / cancel tests / higiene).
```

---

# FASE 15 — Barra de calidad

**Estado:** `[x]`  
**Dependencias:** Puede ir en paralelo desde 12

### 15.1 Ampliar ruff gradualmente — `[x]`

Subconjuntos I/UP/E501 cuando no rompa el tree.

### 15.2 Tests de cancel encode — `[x]`

Cubrir el contrato de 12.2.

### 15.3 Higiene de repo — `[x]`

- Relocar o borrar `debug_export.py`.  
- Barrido carpetas vacías / stubs.

### 15.4 (Opcional) Export solo FFmpeg — `[x]`

Decisión de producto: eliminar MoviePy del path de export. Alto ROI en tamaño de `video_generator`; alto riesgo — ritual GO obligatorio.

## Criterio de hecho

- [x] Ruff más estricto en CI sin ruido masivo. *(15.1 — I; UP/E501 pendientes)*  
- [x] Test(s) de cancel. *(15.2 + test_video_generator_cancel de 12.2)*  
- [x] Sin `debug_export.py` suelto en raíz (o documentado en `docs/` / `build_tools/`). *(15.3 → `build_tools/debug_export.py`)*  
- [x] Export vídeo sin MoviePy encode (un pase FFmpeg). *(15.4)*

## Revisión previa / Resultado al cerrar

```
Revisión previa 15.1 (2026-08-23):
1. Problema sigue: sí — select mínimo; F401 ya roto en tree.
2. Solución: añadir I + limpiar F401; NO UP masivo (311) ni E501 (41) en este paso.
3. Alcance: pyproject + autofix isort + 3 F401.
4. Impacto: CI ruff más estricto, sin flood.
5. Hecho: ruff check . limpio con I en select.
6. GO.

Resultado al cerrar 15.1:
Fecha / commit: 2026-08-23 `6174543`
Hecho: select += I; F401 (build/control_panel/file_loader); isort autofix 8 archivos.
Desvíos: UP (Optional→|, etc.) y E501 diferidos (ruido).
Validación: ruff check . OK; bash test.sh → 210 passed / 1 skipped.
Deja para después: 15.2 cancel tests; 15.3 higiene; UP/E501.
Contexto siguiente: ruff I en CI; verificar cobertura cancel 12.2.

Revisión previa 15.2 (2026-08-23):
1. Problema parcial: VG cancel ya testeado en 12.2; workers no afirmaban request_cancel.
2. Solución: test_encode_cancel_workers + endurecer export cancel assert.
3. Alcance: tests only.
4. Impacto: +3 tests; sin código prod.
5. Hecho: preview/export cancel → request_cancel verificado.
6. GO.

Resultado al cerrar 15.2:
Fecha / commit: 2026-08-23 `0357c30`
Hecho: tests/test_encode_cancel_workers.py; export test_worker_cancellation aserta request_cancel.
Validación: bash test.sh → 213 passed / 1 skipped.
Deja para después: 15.3 higiene debug_export; 15.4 opcional GO producto.
Contexto siguiente: contrato cancel cubierto en VG + workers.

Revisión previa 15.3 (2026-08-23):
1. Problema sigue: sí — debug_export.py en raíz; stub soundwave_widget vacío.
2. Solución: mover a build_tools/ + doc; borrar stub vacío local.
3. Alcance: relocate + README_PACKAGING; sin features.
4. Impacto: docs/tooling; suite sin cambios.
5. Hecho: raíz sin debug_export; documentado en build_tools.
6. GO.

Resultado al cerrar 15.3:
Fecha / commit: 2026-08-23 `70a63af`
Hecho: build_tools/debug_export.py; nota en README_PACKAGING; rmdir soundwave_widget vacío.
Validación: bash test.sh → 213 passed / 1 skipped; ruff OK.
Contexto siguiente: 15.4 Export solo FFmpeg requiere GO de producto.

Revisión previa 15.4 (2026-08-23):
1. Problema sigue: sí — export = MoviePy write + FFmpeg ASS.
2. Solución: un pase FFmpeg (como preview); sacar MoviePy de video_generator.
3. Alcance: encode path; MoviePy queda en media.py / video_preview probes.
4. Impacto: tests de command builder + routing; README stack; humo export recomendado.
5. Hecho: generate_video export sin MoviePy; suite verde.
6. GO (usuario: «Ok entonces avanza»).

Resultado al cerrar 15.4 / Fase 15:
Fecha / commit: 2026-08-23 `02231fa`
Hecho:
- _generate_ffmpeg_video + _build_ffmpeg_video_command; ffprobe size/fps.
- VideoGenerator sin imports MoviePy; insert_subtitles duración vía get_media_duration.
- Tests export command/routing; README actualizado.
Desvíos: MoviePy aún en requirements (probes); no unificado _build_fast_preview con export builder.
Validación: bash test.sh → 217 passed / 1 skipped.
Fase 15 completa (incl. opcional 15.4).
Contexto siguiente: ciclo 2 cerrado; follow-ups UP/E501, probes sin MoviePy, humo export.
```

---

## Checklist de humo (tras fases que toquen media/UI)

```
[ ] Abrir / crear proyecto
[ ] Cargar media + letras → timeline
[ ] Estilos + sync manual / word / auto-sync
[ ] Preview live + preview MP4
[ ] Cancel preview a mitad (¿se corta el encode?)
[ ] Export vídeo / ASS / audio + Cancel export
[ ] Guardar / reabrir
[ ] Idioma es/en
[ ] Cerrar app con worker en curso
```

---

## Principios (ciclo 2)

1. Revisar antes de codear.  
2. Un objetivo por sesión.  
3. En refactor: mismo comportamiento, mejor estructura.  
4. Tests o humo antes de marcar `[x]`.  
5. Actualizar **este** archivo + bitácora; el plan viejo queda como histórico cerrado.  
6. No avanzar de subtarea sin OK explícito del usuario en el chat.

---

## Próximo paso inmediato

1. **Ciclo 2 (fases 12–15) cerrado**, incluido 15.4.
2. Follow-ups menores (no bloquean): Ruff UP/E501; probes sin MoviePy; meta UI &lt;1200 LOC; humo manual export/preview/cancel.
3. Plan activo (aparte): [PLAN_PREVIEW_WYSIWYG.md](../PLAN_PREVIEW_WYSIWYG.md) — ASS en vivo (rápido + WYSIWYG) + proporciones; burn MP4 opcional; gate spike packaging.
4. Sin push hasta que el usuario lo pida.
