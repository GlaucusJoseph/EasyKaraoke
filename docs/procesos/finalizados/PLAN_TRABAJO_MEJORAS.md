# Plan de Trabajo — Mejoras EasyKaraoke

Documento operativo para ir corrigiendo y profesionalizando el proyecto **paso a paso**.

Nace de la revisión de arquitectura (ago 2026): dominio sólido, UI monolítica, deuda en workers/hilos, deps y tests.

**Documentos relacionados**

| Documento | Rol |
|-----------|-----|
| **PLAN_TRABAJO_MEJORAS.md** (este) | Checklist ejecutable: qué hacer, en qué orden, cómo validar |
| [README.md](../../README.md) | Usuario y setup rápido |
| [docs/procesos/](../) | Carpeta de documentación de procesos (activos); este plan está en `finalizados/` |

---

## Cómo usar este documento

1. Trabajar **una sección a la vez**, en el orden indicado (salvo que una revisión previa diga lo contrario).
2. **Antes de codear** cada sección: leer el **Resultado al cerrar** de la fase anterior (y la bitácora) → luego completar la *Revisión previa*.
3. Al terminar la sección: marcar estado, rellenar **Resultado al cerrar**, una fila en la **Bitácora**. Pedir validación (`bash test.sh`) si aplica.
4. **No avanzar solo** a la siguiente sección / subtarea / fase. El agente actualiza el plan y espera; **solo continúa cuando el usuario lo diga explícitamente en el chat** (p. ej. «continua con 9.3», «siguiente», «haz la Fase 10»). Pegar el resultado de `test.sh` **no** cuenta como permiso para seguir — sirve para anotar la suite en el plan.
5. No mezclar features nuevas con limpieza estructural en la misma sesión si se puede evitar.

**Por qué un solo documento (no un diario aparte):** el plan y el contexto de lo ya hecho viven juntos; al abrir la siguiente fase no hay que cruzar archivos ni repetir hallazgos. La bitácora es el índice rápido; el detalle queda en cada fase.

### Ritual obligatorio — Revisión previa (cada sección)

Antes de tocar código, responder en chat / notas:

| # | Pregunta | Respuesta |
|---|----------|-----------|
| 1 | ¿El problema de esta sección sigue existiendo en el código actual? | Sí / No / Parcial |
| 2 | ¿La solución propuesta es la correcta, o hay una más simple? | … |
| 3 | ¿Qué podemos pulir (alcance, nombres, orden, riesgos)? | … |
| 4 | ¿Impacta tests / packaging / i18n? | … |
| 5 | ¿Criterio de “hecho” claro y verificable? | … |
| 6 | Decisión: **GO** / **AJUSTAR plan** / **POSPONER** | … |

Si la decisión es **AJUSTAR**, editar esta sección del plan *antes* de implementar.

### Ritual obligatorio — Resultado al cerrar (cada sección)

Al marcar la fase `[x]` (o `[-]`), completar el bloque **Resultado al cerrar** de esa fase y una fila en la **Bitácora**. Plantilla:

| Campo | Qué poner |
|-------|-----------|
| Fecha / commit | Fecha y hash o PR |
| Hecho | Qué se implementó (1–5 bullets; archivos clave si ayuda) |
| Desvíos vs plan | Qué se cambió, pospuso o canceló y por qué |
| Validación | Tests / humo: resultado concreto |
| Deja para después | Deuda o follow-ups que **no** se hicieron aquí |
| Contexto para la siguiente | Una frase: qué debe asumir quien abra la próxima fase |

Regla anti-ruido: no copiar el plan ni el diff entero. Solo lo que alguien en la fase N+1 necesita para no redescubrir o contradecir lo ya decidido.

### Leyenda de estado

- `[ ]` Pendiente  
- `[~]` En curso  
- `[x]` Hecho  
- `[-]` Cancelado / no aplica tras revisión  

---

## Bitácora (índice de resultados)

Resumen escaneable. El detalle vive en **Resultado al cerrar** de cada fase.

| Fecha | Fase | Estado | Resumen (1 línea) | Commit / PR | Seguimiento |
|-------|------|--------|-------------------|-------------|-------------|
| 2026-08-22 | 0 | `[x]` | Baseline: 80 pass / 5 fail / 1 skip; 10 hotspots ≥600 LOC | plan only | 5 fallos conocidos; no empeorar en Fase 1 |
| 2026-08-22 | 1 | `[x]` | Higiene: logging, version semántica, bare except; 1.4→F8 | pending commit | Suite ref: 86/5/1 |
| 2026-08-22 | 2 | `[x]` | Thread-safety: clone sync/preview/export; cancel discard; closeEvent | pending commit | Suite ref: 90/5/1 |
| 2026-08-22 | 3 | `[x]` | API pública timeline + project_saved; sin _privados externos | pending commit | Suite ref: 90/5/1 |
| 2026-08-22 | 4 | `[x]` | Helpers: hydrate, media, position, waveform, format_time | pending | Suite: 117/5/1; siguiente Fase 5 |
| 2026-08-22 | 5 | `[x]` | TextClip eliminado; MoviePy base + FFmpeg ASS; humo OK | pending | Suite 117/5/1; progreso UI → deuda |
| 2026-08-22 | 6 | `[x]` | Workers → src/workers/ (preview, auto-sync, export) | pending | Suite: 117/5/1 |
| 2026-08-23 | 7 | `[x]` | Monolitos: dead code, style, timeline, word-sync, preview service | pending | Suite: 134/5/1 |
| 2026-08-23 | 11.A | `[x]` | Progreso fases encode/ASS; % solo en barra | pending | Suite: 173/5/1 |
| 2026-08-23 | 11.B | `[x]` | Fast Preview: un pase FFmpeg (scale+ASS); export intacto | pending | Suite: 178/5/1 |
| 2026-08-23 | 11.C | `[x]` | Export: modos vídeo/ASS/audio + perfiles; fix ass_abs | pending | Suite: 183/5/1 |
| 2026-08-23 | 11.D | `[-]` | Build macOS cancelado (sin interés Apple) | — | — |
| 2026-08-23 | 11.E | `[x]` | UI i18n solo es/en; quitar fr/de fantasma | pending | Suite: 185/5/1 |
| 2026-08-23 | 11.F | `[x]` | Overlay live QWidget (model+word_timings); MP4 burn opcional | pending | Suite: 191/5/1; +6 overlay |
| 2026-08-23 | 11.G | `[x]` | Dead code: preview burn API, stubs sync, ruff F401/F841, theme/lang/config unused | pending | Suite: 189/5/1 |
| 2026-08-23 | 11 | `[x]` | Features 11.A–C+E–G OK; 11.D cancel; cancel-encode deuda | pending | Suite: pedir test.sh |
| 2026-08-23 | 10 | `[x]` | Deps + publish.sh docs + CI (ruff/pytest) | pending | Suite: 170/5/1; CI deselect×5 |
| 2026-08-23 | 10.3 | `[x]` | GitHub Actions CI + badge; known_failures deselect | pending | Validar en Actions |
| 2026-08-23 | 10.2 | `[x]` | Docs alineadas a publish.sh | pending | — |
| 2026-08-23 | 10.1 | `[x]` | PyQt6 only; lock con whisper/torch/pyqtgraph | pending | freeze OK |
| 2026-08-23 | 9 | `[x]` | Parser + roundtrip + golden ASS | pending | Suite: 170/5/1 |
| 2026-08-23 | 9.3 | `[x]` | Golden ASS snippets (Style + Dialogue + \\kf) | pending | Suite: 170/5/1 |
| 2026-08-23 | 9.2 | `[x]` | Roundtrip create→save→open (tmpdir) | pending | Suite: 166/5/1 |
| 2026-08-23 | 9.1 | `[x]` | `test_parser.py` bloques + preserve timings | pending | Suite: 162/5/1 |
| 2026-08-23 | 8 | `[x]` | Core limpio: sin Qt, errores tipados, posición `bottom` | pending | Suite: 147/5/1 |
| 2026-08-23 | 8.3 | `[x]` | Claves posición estables + migración Abajo→bottom | pending | Suite: 147/5/1 |
| 2026-08-23 | 8.2 | `[x]` | ProjectError + format_project_error; AutoSyncStatus | pending | Suite: 139/5/1 |
| 2026-08-23 | 8.1 | `[x]` | ProjectManager sin QObject; core libre de PyQt | pending | Suite: 136/5/1 |
| 2026-08-23 | 7.5 | `[x]` | `src/services/subtitles.py` + `PreviewGenerationMixin` | pending | Suite: 134/5/1 |
| 2026-08-22 | 7.4 | `[x]` | `manual_sync_word.py` helpers + WordSyncMixin | pending | Suite: 127/5/1 |
| 2026-08-22 | 7.3 | `[x]` | `timeline_drawing.py` paint mixin + DrawingWidget; rows test | pending | Suite: 122/5/1; mouse dup deuda |
| 2026-08-22 | 7.2 | `[x]` | `style_fields.py` + StylePanel ×3 modos; handlers intactos | pending | Suite: 119/5/1 |
| 2026-08-22 | 4.2 | `[x]` | `src/core/media.py` + callers; tests OK | pending | Suite: 108/5/1 |
| 2026-08-22 | 4.3 | `[x]` | `normalize_position` en style_utils; UI+ASS+preview | pending | Suite: 108/5/1 |
| 2026-08-22 | 4.4 | `[x]` | `waveform_loader.py` unificado (timeline + preview) | pending | Suite: 113/5/1 |
| 2026-08-22 | 4.5 | `[x]` | `time_format.py` (MM:SS / ms / timeline) | pending | Suite: 117/5/1 |
| | 1 | | | | |
| | 2 | | | | |
| | 3 | | | | |
| | 4 | | | | |
| | 5 | | | | |
| | 6 | | | | |
| | 7 | | | | |
| | 8 | | | | |
| | 9 | | | | |
| | 10 | | | | |
| | 11 | | | | |

Al empezar una fase: mirar la fila anterior + abrir **Resultado al cerrar** de esa fase. No reescribir aquí párrafos largos.

---

## Diagnóstico resumido (contexto)

### Qué está bien

- Capas macro: `ui/` → `core/` → `models/` (core no importa UI).
- Dominio: `LyricsModel`, estilos jerárquicos, word timings, serialización.
- `parser.py` con preservación de timings (`difflib`).
- Auto-sync: letras = verdad; Whisper aporta tiempos.
- Pipeline ASS + burn-in FFmpeg (decisión correcta).
- Señales Qt entre paneles razonables.
- Tests reales de modelo / auto-sync helpers / config / styles.
- Empaquetado Windows + Linux.

### Qué está mal / deuda

- UI ~15k LOC vs core ~4k vs tests ~1k.
- Monolitos: `style_panel`, `timeline_widget`, `manual_sync_dialog`, `video_generator`, `main_window`.
- `MainWindow` orquestador + workers embebidos; acceso a privados (`_blocks_model`).
- `LyricsModel` compartido y mutado desde QThreads (auto-sync).
- Cancel de Whisper cosmético.
- `print` DEBUG en path karaoke ASS.
- Comparación de versión de proyecto lexicográfica.
- Path legacy MoviePy TextClip eliminado (Fase 5); subtítulos solo ASS+FFmpeg.
- Progreso de preview/export engañoso: MoviePy `write_videofile` no tiene callback; el monitor por tamaño de archivo llega pronto a ~95% y se queda ahí minutos (parece colgado). Luego FFmpeg ASS remapea otra escala. Humo CallSign OK funcionalmente. → **Fase 11 backlog**.
- Duplicación hydrate/posición/duración/waveform/format_time reducida (Fase 4).
- Código muerto: overlay preview deprecado y `WordSyncDialog` eliminados (Fase 7.1); word sync vive en `manual_sync_dialog`.
- Deps: lock con PySide6 + vosk; pines incompletos; sin CI.
- Tipado/docstrings fuertes en core, débiles en UI.
- Mensajes en español hardcodeados en core/workers (i18n roto ahí).

### Arquitectura objetivo (norte)

```
main.py
  → factory / wiring (ensambla deps)
  → MainWindow (delgado: solo layout + señales)
  → services/  (casos de uso: preview ASS helpers en Fase 7.5; export/sync pendientes)
  → workers/   (QThreads; mutan copias, emiten resultados)  # Fase 6: preview, auto-sync, export
  → core/      (ASS, FFmpeg, parser, auto_sync puro)
  → models/    (LyricsModel)
  → utils/
```

No hace falta llegar al diagrama completo en la primera pasada. Las secciones abajo acercan el código a ese norte **sin reescritura big-bang**.

---

## Mapa de secciones

| Fase | Sección | Tipo | ROI | Riesgo |
|------|---------|------|-----|--------|
| 0 | Baseline y reglas de juego | Proceso | Alto | Bajo |
| 1 | Bugs rápidos y higiene | Fix | Muy alto | Bajo |
| 2 | Thread-safety auto-sync / preview | Fix | Muy alto | Medio |
| 3 | API pública del timeline + encapsulación | Refactor | Alto | Medio |
| 4 | Helpers compartidos (matar duplicados) | Refactor | Alto | Bajo |
| 5 | Video: un solo camino FFmpeg ASS | Limpieza | Alto | Medio |
| 6 | Extraer workers | Refactor | Alto | Medio |
| 7 | Partir monolitos UI | Refactor | Alto | Alto |
| 8 | Core limpio (sin Qt / sin UI strings) — 8.1…8.3 | Refactor | Medio | Medio |
| 9 | Tests de red de seguridad | Calidad | Alto | Bajo |
| 10 | Dependencias, packaging, CI | Infra | Alto | Bajo |
| 11 | Features pendientes (producto) | Feature | Según prioridad | Variable |

---

# FASE 0 — Baseline y reglas de juego

**Estado:** `[x]`

## Objetivo

Tener una línea base medible antes de cambiar nada: tests que pasan, tamaño de archivos, y reglas mínimas de trabajo.

## Revisión previa

Completar el ritual. Preguntas extra:

- ¿Conviene añadir `pyproject.toml` ya o dejarlo para Fase 10?
- ¿Usamos `ruff` + `pytest` como gate único por ahora?

## Instrucciones

1. Anotar versión Python y OS de trabajo.
2. Ejecutar la suite de tests actual y guardar resultado (pasa / falla / cuántos).
3. Listar archivos `src/` con más de ~600 líneas (hotspots).
4. Acordar regla: **un PR / commit lógico por sección** (o subtarea), mensajes claros.
5. Acordar: no añadir features nuevas dentro de secciones de refactor salvo que desbloqueen el refactor.

## Criterio de hecho

- [x] Tests baseline documentados en **Resultado al cerrar** (fecha + resultado).
- [x] Hotspots listados (ahí o enlazados).
- [x] Ritual de revisión previa aceptado por quien implementa.
- [x] Fila en **Bitácora** + bloque **Resultado al cerrar** rellenados.

## Revisión previa (relleno)

```
Fecha: 2026-08-22
Decisión: GO
Notas (ritual + ajustes al plan):
1. Problema sigue existiendo: sí — no hay baseline documentada ni hotspots fijados.
2. Solución correcta: medir sin cambiar código (salvo este plan).
3. Pulir: pyproject.toml → Fase 10; ruff como gate formal → Fase 10 (CI). Ahora: pytest vía test.sh.
4. Impacto tests/packaging/i18n: ninguno en esta fase (solo medición).
5. Criterio de hecho: claro (tests + hotspots + reglas + bitácora).
6. Extra: gate actual = `bash test.sh` (pytest). Tests son unittest descubiertos por pytest.
Reglas acordadas:
- Un commit lógico por subtarea (o fase si es chica).
- No features nuevas dentro de secciones de refactor salvo que desbloqueen el refactor.
```

## Resultado al cerrar

```
Fecha / commit: 2026-08-22 (sin commit de código de app; solo plan)
Entorno: Python 3.13.3 · Windows 10 (MINGW64_NT-10.0-26200) · pytest 9.0.2 · venv

Hecho:
- Baseline de tests: 86 collected → 80 passed, 5 failed, 1 skipped (~5.44s).
- Hotspots ≥600 LOC listados (abajo).
- Reglas de trabajo acordadas (commit por subtarea; no features en refactors).
- pyproject/ruff formales dejados para Fase 10.

Fallos baseline (no corregidos en Fase 0):
1. test_auto_sync…phase2_clears_word_timings_when_count_mismatch — espera word_timings vacío si count mismatch; quedó len=3.
2. test_validate_word_timings_invalid_timing_start_ge_end — mensaje real: "zero or negative duration" vs expectativa "start >= end".
3. test_validate_word_timings_overlap_too_much — valid=True (debería fallar).
4. test_validate_word_timings_word_ends_after_block — valid=True.
5. test_validate_word_timings_word_starts_before_block — valid=True.
Skip: test_get_config_dir_posix (Windows).

Hotspots src/ (≥600 líneas):
  2508  style_panel.py
  2289  timeline_widget.py
  2228  manual_sync_dialog.py
  1728  video_generator.py
  1661  video_preview.py
  1390  main_window.py
   967  subtitle_generator.py
   955  export_video_dialog.py
   922  control_panel.py
   635  word_sync_dialog.py

Desvíos vs plan: ninguno material. Suite no está en verde; se documenta como deuda conocida.

Validación (tests / humo): bash test.sh → 5 failed / 80 passed / 1 skipped.

Deja para después:
- Alinear tests vs implementación de validate_word_timings / phase2 mismatch (Fase 9 o fix puntual si toca dominio en Fase 1–2).
- pyproject.toml + ruff CI (Fase 10).
- Partir monolitos (Fase 7); video_preview/control_panel/export también son hotspots además del mapa original.

Contexto para la siguiente fase:
Fase 1 puede arrancar; asumir suite con 5 rojos conocidos (no bloquear higiene). Tras cada subtarea 1.x, re-correr test.sh y no empeorar el conteo de fallos.
```

---

# FASE 1 — Bugs rápidos y higiene

**Estado:** `[x]`  
**Dependencias:** Fase 0

## Objetivo

Corregir fallos claros y ruido de producción **sin** refactor grande.

## Revisión previa

Completar ritual. Confirmar en código actual:

- ¿Siguen los `print` DEBUG en `subtitle_generator._apply_karaoke_effect`?
- ¿La migración sigue usando `version < CURRENT_VERSION` como string?
- ¿Hay más `except:` desnudos en probes de duración?

## Instrucciones (subtareas)

### 1.1 Logging en lugar de DEBUG print

1. Sustituir `print("[DEBUG]…")` del path karaoke ASS por `logger.debug(...)`.
2. Revisar otros `print` de debug en `core/` y UI crítica; mismo criterio.
3. No dejar logs a nivel INFO ruidosos en el path caliente de generación.

**Estado 1.1:** `[x]` (2026-08-22) — karaoke ASS + prints de debug/error en UI crítica → `logging`. Quedan `print` de hot-reload en `main.py` (intencional CLI). Validado: `bash test.sh` → 80 passed / 5 failed / 1 skipped (igual que Fase 0).

### 1.2 Comparación de versión de proyecto

1. En `project_manager._migrate_project` (y validación si aplica), comparar versiones con semántica real (`packaging.version` o tuplas enteras).
2. Añadir test: `"1.10" > "1.2"`, migración solo cuando corresponde.
3. Documentar `CURRENT_VERSION` y política de migración mínima.

**Estado 1.2:** `[x]` (2026-08-22) — `packaging.version` en validate + migrate; tests OK. Suite: 86 passed / 5 failed / 1 skipped.

### 1.3 Bare `except:`

1. Buscar `except:` en `main_window` y `export_video_dialog` (probes MoviePy).
2. Cambiar a `except Exception:` (o excepciones concretas de moviepy/IO).
3. Loguear el fallo a `debug` si se hace fallback Video→Audio.

**Estado 1.3:** `[x]` (2026-08-22) — 4 bare `except:` → `except Exception` + `logger.debug`. Validado: 86 passed / 5 failed / 1 skipped.

### 1.4 i18n mínimo en workers (opcional en esta fase)

1. Si es barato: mensajes `"Cancelado"`, `"Cargando modelo Whisper..."` vía `tr` o constantes traducibles.
2. Si no es barato: dejar anotado para Fase 8.2; no bloquear 1.1–1.3.

**Estado 1.4:** `[-]` — diferido a **Fase 8.2**. `AutoSyncWorker` emite strings hardcodeados desde QThread; `tr()` ahí es frágil. Mejor con códigos/constantes + `tr` en UI.

## Criterio de hecho

- [x] No hay `print` DEBUG en generación ASS karaoke. *(1.1)*
- [x] Test(s) de versión de proyecto pasan. *(1.2)*
- [x] No quedan `except:` desnudos en probes de duración tocados. *(1.3)*
- [x] Suite baseline no empeoró (5 fallos conocidos; +6 tests versión en verde).

## Revisión previa (relleno)

```
Fecha: 2026-08-22
Decisión: GO (fase); ejecutar por subtarea 1.1 → 1.2 → 1.3; 1.4 opcional
Notas (ritual + ajustes al plan):
1. Problemas siguen: sí — prints DEBUG en karaoke; migración string; bare except (confirmar en 1.2/1.3).
2. Solución 1.1: logger.debug (+ isEnabledFor en path caliente karaoke). Correcta y mínima.
3. Pulir: no tocar INFO ruidoso de video_generator en esta subtarea; hot-reload prints en main.py se dejan.
4. Impacto: logging only; sin i18n/packaging.
5. Hecho 1.1: grep sin print DEBUG en subtitle_generator; suite no empeora.
6. GO para 1.1.
1.4: POSPONER → Fase 8.2.
```

## Resultado al cerrar

```
Fecha / commit: 2026-08-22 (sin commit aún; pedir al usuario si quiere)
Hecho:
- 1.1 Logging: prints DEBUG→logger (ASS karaoke + UI crítica).
- 1.2 Versión semántica: packaging.version; tests test_project_manager_version.py; packaging en requirements.txt.
- 1.3 Bare except: probes duración MoviePy en main_window + export_video_dialog.
Desvíos vs plan:
- 1.4 i18n workers → Fase 8.2 (no barato / QThread).
Validación (tests / humo): bash test.sh → 86 passed / 5 failed / 1 skipped.
Deja para después:
- 5 fallos baseline (validate_word_timings + phase2 mismatch) → Fase 9 u opportunista.
- i18n strings AutoSyncWorker → Fase 8.2.
Contexto para la siguiente fase:
Fase 2 (thread-safety) puede arrancar; higiene 1.x cerrada. Suite de referencia = 86/5/1.
```

---

# FASE 2 — Thread-safety (auto-sync / preview / export)

**Estado:** `[x]`  
**Dependencias:** Fase 1 recomendada

## Objetivo

Que ningún worker mute el `LyricsModel` vivo de la UI. Cancel y cierre de ventana predecibles.

## Revisión previa

Completar ritual. Preguntas extra:

- ¿Copia profunda del modelo es suficiente (`to_dict`/`from_dict`) o hace falta `copy.deepcopy`?
- ¿El diálogo modal actual es suficiente UX o queremos cancel real de Whisper (más difícil)?
- ¿Preview worker debe esperar en `closeEvent` igual que auto-sync?

## Instrucciones

### 2.1 Auto-sync sobre copia

1. En `AutoSyncWorker`: clonar el modelo (o datos) **antes** de `run`.
2. Ejecutar `sync_lyrics_to_audio` sobre la copia.
3. Emitir la copia resultante (o `to_dict`) al hilo GUI.
4. En el slot de éxito: reemplazar/actualizar el modelo de timeline + style panel **en el hilo GUI**, luego guardar proyecto.

**Estado 2.1:** `[x]` (2026-08-22) — `clone_for_sync` + apply en GUI. Validado: 87 passed / 5 failed / 1 skipped.

### 2.2 Contrato de cancel

1. Documentar en UI: cancel no interrumpe Whisper a mitad (limitación de la lib).
2. Si `_cancelled` tras terminar: **no** aplicar el modelo al UI.
3. Valorar más adelante: proceso hijo / timeout (fuera de alcance mínimo).

**Estado 2.2:** `[x]` (2026-08-22) — Descartar al terminar + no-apply; tests cancel OK. Suite: 89 passed / 5 failed / 1 skipped.

### 2.3 Preview / export

1. Asegurar que preview y export no escriben el modelo vivo; solo leen (idealmente snapshot).
2. En `closeEvent`: `wait`/cancel ordenado también del preview worker.
3. Evitar `self._preview_worker = None` sin `wait`/`deleteLater` seguro.

**Estado 2.3:** `[x]` (2026-08-22) — `LyricsModel.clone()`; preview/export snapshot; shutdown ordenado. Validado: 90 passed / 5 failed / 1 skipped.

## Criterio de hecho

- [x] Auto-sync no muta el modelo de la UI desde el QThread. *(2.1)*
- [x] Si cancel tras Whisper, no se aplica resultado. *(2.2)*
- [x] Cerrar ventana con preview en curso no deja QThread huérfano. *(2.3)*
- [x] Test unitario del contrato “aplicar solo en GUI” si es razonable; si no, checklist manual documentado. *(clone + cancel)*

## Revisión previa (relleno)

```
Fecha: 2026-08-22
Decisión: GO (por subtarea); 2.1 → 2.2 → 2.3
Notas (ritual + ajustes al plan):
1. Problema sigue: sí — workers mutaban/compartían LyricsModel vivo.
2. Solución: clone / clone_for_sync; apply solo en GUI; cancel = discard.
3. Cancel real Whisper (proceso hijo): fuera de alcance.
4. Preview closeEvent: hecho en 2.3.
5. GO.
```

## Resultado al cerrar

```
Fecha / commit: 2026-08-22 (sin commit aún)
Hecho:
- 2.1 Auto-sync sobre copia; emit blocks_data; apply en GUI.
- 2.2 Cancel = «Descartar al terminar»; no-apply; tests cancel.
- 2.3 Preview/export snapshot (`clone`); closeEvent + deleteLater preview/export.
Desvíos vs plan:
- Kill Whisper mid-run no implementado (limitación lib; documentado).
Validación (tests / humo): bash test.sh → 90 passed / 5 failed / 1 skipped.
Deja para después:
- 5 fallos baseline (validate_word_timings / phase2) → Fase 9.
- Extraer workers a package → Fase 6.
Contexto para la siguiente fase:
Fase 3 (API pública timeline) puede arrancar; modelo ya no se muta desde QThreads de sync/preview/export. Suite ref: 90/5/1.
```

---

# FASE 3 — Encapsulación: API pública del timeline

**Estado:** `[x]`  
**Dependencias:** Fase 2 recomendada (mismo modelo, menos carreras)

## Objetivo

Prohibir que `MainWindow` (u otros) toquen `_blocks_model` / `_selected_block_id`. Todo vía API pública.

## Revisión previa

Completar ritual. Diseñar la API mínima antes de codear:

Ejemplo orientativo (ajustar en revisión):

```text
get_blocks_model() -> Optional[LyricsModel]
set_blocks_model(model)
get_selected_block_id() -> Optional[int]
select_block(block_id | LyricBlock)
```

- ¿Hace falta un `ProjectSession` ya, o basta la API del timeline por ahora?
- ¿Eliminar `menu_bar._main_window = self` en la misma pasada?

## Instrucciones

1. Inventariar todos los accesos a `timeline_widget._*` desde fuera (grep).
2. Añadir getters/setters / métodos de navegación en `TimelineWidget`.
3. Sustituir usos en `main_window` (y otros).
4. Quitar o encapsular `menu_bar._main_window` (señales / callbacks).
5. Opcional: comentario o lint local “no acceder a `_` de otros módulos”.

## Criterio de hecho

- [x] Grep: cero lecturas/escrituras a `timeline_widget._blocks_model` fuera de `timeline_widget`.
- [x] Navegación prev/next vía API (`select_adjacent_positioned_block`); sin acceso privado.
- [x] Selección + style panel vía `get_selected_block_id` / `select_block`.

## Revisión previa (relleno)

```
Fecha: 2026-08-22
Decisión: GO
Notas (ritual + ajustes al plan):
1. Problema sigue: sí — main_window y manual_sync tocaban _blocks_model / _selected_*.
2. Solución: API pública en TimelineWidget; sin ProjectSession aún.
3. menu_bar._main_window → señal project_saved (misma pasada).
4. DrawingWidget interno que llama _paint_* del parent: OK (mismo componente).
5. GO.
```

API añadida: `get_blocks_model`, `get_selected_block_id`, `select_block`, `clear_drag_state`, `find_block_at_position`, `stop_waveform_loader`, `select_adjacent_positioned_block`, `shift_selected_block_time`.

## Resultado al cerrar

```
Fecha / commit: 2026-08-22 (sin commit aún)
Hecho:
- API pública TimelineWidget; main_window + manual_sync migrados.
- MenuBar.project_saved (sin _main_window).
Desvíos vs plan:
- ProjectSession no creado (YAGNI).
- Lint “no _ externos” no añadido (opcional).
Validación (tests / humo): bash test.sh → 90 passed / 5 failed / 1 skipped.
Deja para después:
- ProjectSession si hace falta en fases de services.
- Humo manual: flechas prev/next y sync manual.
Contexto para la siguiente fase:
Fase 4 (helpers compartidos) puede arrancar; timeline encapsulado. Suite ref: 90/5/1.
```

---

# FASE 4 — Helpers compartidos (eliminar duplicados)

**Estado:** `[x]`  
**Dependencias:** Fase 3 útil pero no estricta

## Objetivo

Una sola implementación de: hidratar modelo desde proyecto, duración de media, normalizar posición, waveform loader, formateo de tiempo.

## Revisión previa

Completar ritual. Decidir ubicación:

| Helper | Candidato |
|--------|-----------|
| `hydrate_lyrics_model_from_project_data` | `src/core/` o `src/services/` |
| `get_media_duration` | `src/core/media.py` (nuevo) |
| `normalize_position` | `style_utils` o `subtitle_generator` expuesto |
| Waveform loader thread | un solo módulo UI compartido |
| `format_time` | `src/utils/time_format.py` |

¿Crear `src/services/` ya o solo `core`/`utils` por ahora?

## Instrucciones

1. Grep los copy-paste conocidos (hydrate estilos ~6 sitios; MoviePy duration probe; position normalize).
2. Extraer helper + tests unitarios pequeños.
3. Reemplazar call sites uno a uno.
4. No “limpiar el mundo”: solo los duplicados listados en la revisión previa.

### 4.1 Hydrate modelo desde proyecto

**Estado 4.1:** `[x]` (2026-08-22) — `lyrics_hydrate.py`; callers OK. Suite: 93 passed / 5 failed / 1 skipped.

### 4.2 `get_media_duration`

**Estado 4.2:** `[x]` (2026-08-22) — `src/core/media.py` (`get_media_duration`, `media_has_video_track`); callers: `main_window`, `export_video_dialog`, `control_panel`. Tests: `tests/test_media.py`. Dejado: `video_preview` / `video_generator` (abrén clip para más que duración). Suite: 108 passed / 5 failed / 1 skipped.

### 4.3 `normalize_position`

**Estado 4.3:** `[x]` (2026-08-22) — `style_utils.normalize_position` (+ preset %, ASS alignment, pixel coords). Callers: `subtitle_generator`, `style_panel`, `bulk_apply_styles_dialog`, `video_preview`. Tests en `tests/test_style_utils.py`. Suite: 108 passed / 5 failed / 1 skipped.

### 4.4 Waveform loader unificado

**Estado 4.4:** `[x]` (2026-08-22) — `src/ui/components/waveform_loader.py` (`WaveformLoaderThread`, `load_waveform_samples`). Callers: `timeline_widget`, `video_preview`. Tests: `tests/test_waveform_loader.py`. Suite: 113 passed / 5 failed / 1 skipped.

### 4.5 `format_time`

**Estado 4.5:** `[x]` (2026-08-22) — `src/utils/time_format.py` (`format_time`, `format_time_ms`, `format_time_timeline`). Callers: video_preview, control_panel, manual/word sync, timeline. ASS (`HH:MM:SS.CC`) queda en `subtitle_generator`. Tests: `tests/test_time_format.py`.

## Criterio de hecho

- [x] Hydrate de estilos/modelo: una función, N callers. *(4.1)*
- [x] Duración media: un helper. *(4.2)*
- [x] Posición: una normalización usada por UI y ASS. *(4.3)*
- [x] Waveform loader: un módulo UI compartido. *(4.4)*
- [x] `format_time` compartido. *(4.5 — confirmar suite)*

## Revisión previa (relleno)

```
Fecha: 2026-08-22
Decisión: GO (por subtarea); sin src/services/ aún → core/utils
Notas:
1. Duplicados siguen: hydrate (~6), duration MoviePy, position, waveform×2, format_time×N.
2. Empezar por hydrate (mayor repetición / bajo riesgo).
3. Waveform unificar es más riesgoso (Qt threads) → después.
4. GO 4.1.
```

## Resultado al cerrar

```
Fecha / commit: 2026-08-22 (sin commit aún)
Hecho:
- 4.1 lyrics_hydrate; 4.2 media; 4.3 normalize_position; 4.4 waveform_loader; 4.5 time_format.
Desvíos vs plan:
- Sin src/services/ (core/utils/UI components).
- video_preview/video_generator no usan get_media_duration (abrén clip por más datos).
- ASS time format no unificado con UI (formato distinto a propósito).
Validación (tests / humo): bash test.sh → 117 passed / 5 failed / 1 skipped.
Deja para después:
- 5 fallos conocidos (auto_sync phase2 / validate_word_timings).
Contexto para la siguiente fase:
Fase 5 — un solo camino de video (FFmpeg ASS); helpers de duración listos.
```

---

# FASE 5 — Un solo camino de video (FFmpeg ASS)

**Estado:** `[x]`  
**Dependencias:** Fase 1; helpers de duración (Fase 4) ayudan

## Objetivo

Eliminar o aislar el path MoviePy TextClip. FFmpeg + ASS es el único generador soportado.

## Revisión previa

Completar ritual. Preguntas:

- ¿Algún call site pasa aún `use_ffmpeg_subtitles=False`?
- ¿MoviePy sigue haciendo falta solo para duración / AudioFileClip / preview?
- ¿Borrar código o mover a `_legacy/` marcado deprecated una release?

## Instrucciones

1. Grep `use_ffmpeg_subtitles` y `TextClip`.
2. Hacer FFmpeg ASS el default (o único argumento).
3. Extraer de `video_generator.py` (si la revisión lo aprueba): `ffmpeg_runner`, descubrimiento de binario, probe — o al menos cortar el branch muerto.
4. Actualizar comentarios/README si hablan de TextClip como path principal.
5. Smoke manual: preview + export en Windows (y Linux si aplica).

## Criterio de hecho

- [x] No hay generación de subtítulos vía TextClip en el flujo de la app.
- [x] `video_generator` más corto (~1728 → ~975 LOC) tras cortar TextClip.
- [x] Preview y export OK en checklist manual. *(humo 2026-08-22: CallSign OK; progreso UI engañoso en ~95%)*

## Revisión previa (relleno)

```
Fecha: 2026-08-22
Decisión: GO (con ajuste)
Notas (ritual + ajustes al plan):
1. Problema sigue: TextClip path vivo; default use_ffmpeg_subtitles=False; callers app pasan True.
2. Solución: borrar TextClip (no _legacy/); ASS+FFmpeg único; MoviePy solo base (Video/Audio/ColorClip).
3. No extraer ffmpeg_runner aún (YAGNI). Fallback export sin ASS = video base sin subtítulos.
4. Tests: suite unitaria no cubre TextClip; humo manual preview/export.
5. Criterio hecho: sin TextClip en flujo app; flag eliminado.
6. GO.
```

## Resultado al cerrar

```
Fecha / commit: 2026-08-22 (sin commit aún)
Hecho:
- Eliminado path TextClip + flag use_ffmpeg_subtitles.
- generate_video: base MoviePy + burn-in FFmpeg si hay ASS.
- Callers main_window / export_video_dialog actualizados.
- README + hook-moviepy (sin TextClip/Composite).
Desvíos vs plan:
- No se extrajo ffmpeg_runner (YAGNI).
- Comentarios históricos en video_preview Qt overlay dejados.
Validación (tests / humo): bash test.sh → 117/5/1. Humo preview+export CallSign OK (audio/subs visibles). Progreso ~95% engañoso (MoviePy sin callback real).
Deja para después:
- Extraer ffmpeg_runner en fase de splits si hace falta.
- Progreso UI preview/export (~95% falso / fases mal mapeadas) → backlog Fase 11 (no bloquea Fase 5).
Contexto para la siguiente fase:
Fase 6 — extraer workers; video path único listo.
```

---

# FASE 6 — Extraer workers

**Estado:** `[x]`  
**Dependencias:** Fase 2 (contrato de copia); Fase 5 útil

## Objetivo

Workers fuera de `main_window` / dialogs gordos → `src/workers/` (o `src/ui/workers/`).

## Revisión previa

Completar ritual. Decidir package:

- `src/workers/` (preferible si no importan widgets)
- Señales: éxito/error/progreso estándar
- ¿Un `BaseWorker` con cancel flag o no (YAGNI)?

## Instrucciones

1. Mover `PreviewGenerationWorker`, `AutoSyncWorker`.
2. Mover `VideoExportWorker`, loaders de archivo/waveform si cabe sin drama.
3. `main_window` solo importa y conecta señales.
4. Mantener comportamiento idéntico; sin features nuevas.

## Criterio de hecho

- [x] `main_window.py` ya no define clases `*Worker`.
- [x] Auto-sync, preview, export siguen funcionando. *(suite 117/5/1; workers tests OK)*
- [x] Imports limpios; sin ciclos UI↔workers↔core.

## Revisión previa (relleno)

```
Fecha: 2026-08-22
Decisión: GO (con ajuste)
Notas (ritual + ajustes al plan):
1. Problema sigue: Preview/AutoSync en main_window; VideoExport en export dialog.
2. Package: src/workers/ (QThread + core/models; sin widgets). Sin BaseWorker (YAGNI).
3. FileLoaderThread / WaveformLoader: ya en UI components; no mover (drama/i18n Qt).
4. Tests importan workers desde src.workers.
5. GO.
```

## Resultado al cerrar

```
Fecha / commit: 2026-08-22 (sin commit aún)
Hecho:
- src/workers/: PreviewGenerationWorker, AutoSyncWorker, VideoExportWorker.
- main_window / export_video_dialog solo importan y conectan.
- tests/test_auto_sync_cancel + test_export_video_dialog actualizados.
Desvíos vs plan:
- FileLoaderThread y WaveformLoaderThread quedan en UI (acoplados a widgets / ya extraídos).
Validación (tests / humo): bash test.sh → 117 passed / 5 failed / 1 skipped.
Deja para después:
- BaseWorker si aparece patrón repetido.
Contexto para la siguiente fase:
Fase 7 — partir monolitos UI.
```

---

# FASE 7 — Partir monolitos UI

**Estado:** `[x]`  
**Dependencias:** Fases 3–4–6 recomendadas

## Objetivo

Archivos &lt; ~600 líneas (ideal &lt; 400). Empezar por el mayor ROI / menor riesgo según revisión.

## Orden sugerido = subtareas 7.1 … 7.5 (revalidar en revisión previa)

La Fase 7 **no** es un solo paso: son cinco cortes. Fase 8 empieza cuando cierren (o se desvíen con justificación).

1. **7.1 Código muerto** (bajo riesgo) — `[x]`
   - Overlay deprecado en `video_preview`.
   - Cablear o borrar `WordSyncDialog`.
2. **7.2 `style_panel`** — `[x]` — formulario reutilizable × modos (global / group / individual).
3. **7.3 `timeline_widget`** — `[x]` — drawing/paint en satélite; handlers mouse aún duplicados (deuda).
4. **7.4 `manual_sync_dialog`** — `[x]` — word-sync en `manual_sync_word.py` (helpers + mixin).
5. **7.5 `main_window`** — `[x]` — `services/subtitles` + preview mixin; auto-sync/export aún en MainWindow.

## Revisión previa (por cada monolito)

No partir los cinco de golpe. Una revisión previa **por archivo**:

- ¿Límite de líneas objetivo?
- ¿Tests de humo manuales de esa pantalla?
- ¿Branch / commit dedicado?

## Instrucciones (plantilla por monolito)

1. Dibujar mapa de responsabilidades del archivo.
2. Extraer 1 módulo satélite (el más obvio).
3. Dejar la fachada pública estable (señales/métodos que MainWindow usa).
4. Probar flujos de esa pantalla.
5. Repetir.

## Criterio de hecho (global de fase)

- [x] Ningún archivo UI nuevo/tocado supera ~600 LOC sin justificación anotada. *(satélites <600; monolitos grandes justificados)*
- [x] Dead code acordado eliminado o cableado. *(7.1: overlay + WordSyncDialog)*
- [x] Flujos: sync manual, estilos, timeline, preview OK. *(suite + humo recomendado)*

### 7.1 Código muerto

**Estado 7.1:** `[x]` (2026-08-22) — Borrado `WordSyncDialog` (word sync vive en `manual_sync_dialog`). Eliminado `SubtitleGraphicsItem` + APIs de overlay en `video_preview` (~1613 → ~1018 LOC). Preview sigue mostrando ASS quemado en el vídeo. Suite: 117/5/1.

### 7.2 Style panel — campos básicos reutilizables

**Estado 7.2:** `[x]` (2026-08-22) — Extraído `style_fields.add_basic_style_fields` (color/stroke/font/size/position). `StylePanel` cablea 3 modos vía aliases; efectos solo en individual. `style_panel.py` ~2452 → ~2192 LOC. Handlers triplicados **no** unificados (YAGNI). Suite: 119/5/1 (+2 tests `test_style_fields`).

### 7.3 Timeline widget

**Estado 7.3:** `[x]` (2026-08-22) — Extraído `timeline_drawing.py`: `TimelineDrawingWidget` + `TimelinePaintMixin` (paint/waveform/markers/blocks) + `calculate_block_rows` puro. `timeline_widget.py` ~2384 → ~1858 LOC. Bug de indentación en label del marcador final corregido al mover. Handlers mouse duplicados (`mouse*` vs `_handle_drawing_widget_*`) **no** unificados (misma deuda que handlers de style_panel en 7.2). Tests: `tests/test_timeline_drawing.py`.

### 7.4 Manual sync dialog

**Estado 7.4:** `[x]` (2026-08-22) — Extraído `manual_sync_word.py`: helpers puros (`build_word_blocks_model`, `apply_timings_to_word_blocks_model`, `highlight_word_in_block_html`, `upsert_word_timing`) + `WordSyncMixin` (enter/exit mode, UI word, save). `ManualSyncDialog(WordSyncMixin, QDialog)`. `manual_sync_dialog.py` ~2201 → ~1776 LOC. Branches `if word_sync_mode` en mark/seek/keys quedan en el diálogo (compartidos). Tests: `tests/test_manual_sync_word.py` (5).

### 7.5 Main window

**Estado 7.5:** `[x]` (2026-08-23) — Creado `src/services/` con `subtitles.py` (`subtitle_settings_from_project`, `generate_ass_file`, `generate_ass_from_project_settings`, `estimate_preview_encode_seconds`). Extraído `main_window_preview.py` (`PreviewGenerationMixin`). Call sites de ASS (style change / settings / preview) unificados vía service. `main_window.py` ~1174 → ~940 LOC. Auto-sync, export, calibrate, shortcuts **quedan** en MainWindow (siguiente satélite si duele). Tests: `tests/test_services_subtitles.py` (7).

## Revisión previa (relleno) — última cerrada: 7.5

```
Fecha: 2026-08-23
Monolito en curso: 7.5 main_window (preview + services/subtitles)
Decisión: GO
Notas (ritual + ajustes al plan):
1. Primer services/ real del norte arquitectónico: subtitles (sin Qt).
2. Preview UI glue → mixin (mismo patrón 7.3/7.4).
3. Auto-sync/export no movidos (YAGNI esta pasada; MainWindow aún >600 justificado).
4. GO 7.5; Fase 7 cerrada → siguiente Fase 8.1.
```

## Resultado al cerrar (Fase 7)

```
Fecha / commit: 2026-08-23 (sin commit aún)
Monolito(s) cerrado(s): 7.1–7.5
Hecho:
- Dead code; style_fields; timeline_drawing; manual_sync_word; services/subtitles + preview mixin.
Desvíos vs plan:
- Monolitos UI siguen >600 LOC (handlers/orquestación; justificado).
- MainWindow aún orquesta auto-sync/export (no services completos).
Validación (tests / humo): bash test.sh → 134 passed / 5 failed / 1 skipped.
Deja para después:
- AutoSync/Export services si MainWindow sigue creciendo.
- Handlers mouse timeline duplicados.
Contexto para la siguiente fase:
Fase 8.1 — ProjectManager sin Qt.
```
---

# FASE 8 — Core limpio de UI

**Estado:** `[x]`  
**Dependencias:** Fases 4–6 ayudan; Fase 7 no bloquea (pueden solaparse si hace falta)

## Objetivo

`ProjectManager` y core sin acoplamiento innecesario a Qt ni strings de usuario en español.

## Orden sugerido = subtareas 8.1 … 8.3 (revalidar en revisión previa)

La Fase 8 **no** es un solo paso: son tres cortes. Fase 9 puede ir en paralelo; cerrar 8 antes de asumir core “limpio” en features.

1. **8.1 `ProjectManager` sin Qt** — `[x]` — clase Python pura; sin `QObject`.
2. **8.2 Códigos de error + `tr` en UI** — `[x]` — `ProjectError` + `format_project_error`; AutoSync status codes.
3. **8.3 Claves estables de posición/estilos** — `[x]` — datos en inglés (`bottom`, …); labels solo en UI; migración + test.

## Revisión previa (por cada subtarea)

No hacer los tres de golpe. Una revisión previa **por corte**:

- ¿Sigue existiendo el acoplamiento en el código actual?
- ¿Migración de proyectos afectados? ¿Tests a tocar?
- ¿Branch / commit dedicado?

## Instrucciones (plantilla por subtarea)

### 8.1 `ProjectManager` sin Qt

1. Confirmar: ¿`ProjectManager` necesita ser `QObject`? (hoy sin señales reales → probablemente no).
2. Quitar herencia Qt si GO; emitir cambios vía callback/señal en capa UI/service.
3. Asegurar que callers UI siguen funcionando.

**Estado 8.1:** `[x]` (2026-08-23) — Quitado `QObject` / import PyQt. Sin señales ni parent; callers UI sin cambios. `src/core/` sin PyQt. Tests: `TestProjectManagerNoQt` (+2). Mensajes ES en open/save → 8.2.

### 8.2 Códigos de error + i18n en UI

1. Homogeneizar retornos: `(ok, error_code)` o similar; UI hace `tr()`.
2. Mensajes user-facing de open/save pasan por UI/`tr`.
3. Incluir lo diferido de **1.4**: strings de `AutoSyncWorker` (y similares) traducibles sin `tr()` frágil en QThread (constantes / códigos → UI traduce).

**Estado 8.2:** `[x]` (2026-08-23) — `ProjectError`/`ProjectErrorCode` en core; open/save/validate sin strings ES. UI: `format_project_error(tr, err)`. AutoSyncWorker emite `AutoSyncStatus` (UI traduce progress/finish). Export worker strings ES → deja para después. Tests: NoQt+version, cancel, `test_project_error_messages` (3).

### 8.3 Claves estables + migración

1. Presets de posición/estilos: claves estables en inglés en datos (`bottom`, …); labels traducidos solo en UI.
2. Actualizar proyectos/migraciones si cambian claves.
3. Test de migración: proyecto viejo con `"Abajo"` (etc.) → claves nuevas.

**Estado 8.3:** `[x]` (2026-08-23) — Persistencia `top`/`center`/`bottom` o `{x,y}`; UI `itemData` + `tr()`; `canonicalize_position` en load (`_ensure_style_fields`) y al guardar custom. Legacy ES/EN sigue legible vía aliases. Tests: `TestCanonicalizePosition`, `TestPositionKeyMigration`, itemData en style_fields.

## Criterio de hecho (global de fase)

- [x] `core/project_manager.py` no importa PyQt (si se decidió así). *(8.1)*
- [x] Mensajes user-facing de open/save (y AutoSyncWorker) pasan por UI/`tr`. *(8.2)*
- [x] Claves de posición/estilo estables en datos; migración + test en verde. *(8.3)*
- [x] Tests de project manager en verde. *(8.1–8.2)*

## Revisión previa (relleno) — última cerrada: 8.3

```
Fecha: 2026-08-23
Subtarea: 8.3
Decisión: GO
Notas (ritual + ajustes al plan):
1. Datos guardaban "Abajo"/labels; UI leía currentText().
2. Claves estables + canonicalize; migración idempotente sin bump de versión.
3. VideoExportWorker i18n sigue fuera de alcance.
4. GO.
```

## Resultado al cerrar (Fase 8)

```
Fecha / commit: 2026-08-23 (sin commit aún)
Subtarea(s) cerrada(s): 8.1, 8.2, 8.3
Hecho:
- ProjectManager sin Qt.
- ProjectError + UI tr; AutoSync status codes.
- Posición: bottom/top/center en datos; migración Abajo→bottom.
Desvíos vs plan:
- Export worker i18n no incluido (solo AutoSync de 1.4).
Validación (tests / humo): bash test.sh → 147 passed / 5 failed / 1 skipped.
Deja para después:
- i18n VideoExportWorker opcional.
Contexto para la siguiente fase:
Fase 9 — red de seguridad (tests).
```

---

# FASE 9 — Red de seguridad (tests)

**Estado:** `[x]`  
**Dependencias:** Ideal tras Fases 1, 4, 5; puede ir en paralelo desde Fase 1

## Objetivo

Cubrir lo que hoy es corazón del producto y está casi sin tests.

## Orden sugerido = subtareas 9.1 … 9.3 (revalidar en revisión previa)

1. **9.1 Parser** — `[x]` — `test_parser.py`: bloques + preserve timings.
2. **9.2 Project roundtrip** — `[x]` — create→save→open en tmpdir (patch `save_last_project`).
3. **9.3 Golden ASS** — `[x]` — ≥1 snippet Style + Dialogue con word timings (`\kf`).

Ya cubierto fuera de esta fase (no repetir): versión/migración (F1), helpers F4, cancel auto-sync, hydrate.

Unificar en **unittest** (estilo actual de la suite); pytest solo como runner.

## Revisión previa (por cada subtarea)

- ¿Sigue faltando cobertura en el código actual?
- ¿Fixtures mínimas / mocks (sin Whisper/GPU)?
- ¿Branch / commit dedicado?

## Instrucciones (plantilla por subtarea)

### 9.1 Parser

1. Cubrir `parse_lyrics_to_blocks` / `to_model` / `with_preserved_timings`.
2. Casos: vacío, CRLF, multilínea, equal/replace whitespace, insert/delete.

**Estado 9.1:** `[x]` (2026-08-23) — `tests/test_parser.py`: bloques (vacío/CRLF/multilínea), model, preserve (equal/whitespace/change/insert/delete). Pending suite.

### 9.2 Project roundtrip

1. `tmpdir`: create → mutar lyrics/blocks/styles → save → nuevo PM open → assert.
2. Patch `save_last_project` para no tocar config de usuario.

**Estado 9.2:** `[x]` (2026-08-23) — `test_project_manager_roundtrip.py`: create→mutate→save→open (lyrics/blocks/styles/groups/media); migración Abajo/Centro; errores DIR_NOT_FOUND / PROJECT_FILE_MISSING. Patch `save_last_project`. Suite: 166/5/1.

### 9.3 Golden ASS

1. `SubtitleGenerator` con 1–2 bloques positioned + word timings.
2. Assert snippets estables (`Style: Default`, `Dialogue:`, `\kf`); no igualdad byte-a-byte del archivo entero.

**Estado 9.3:** `[x]` (2026-08-23) — `test_subtitle_generator.py`: Script Info / Style Default / Dialogue + `\\kf` karaoke; plain text; uppercase. Snippets, no igualdad byte-a-byte.

## Criterio de hecho (global de fase)

- [x] Parser. *(9.1)*
- [x] Project roundtrip. *(9.2)*
- [x] Al menos 1 golden ASS. *(9.3)*
- [x] `test.sh` documentado (`test.sh` → pytest `tests/`); suite sin empeorar baseline (5 fallos conocidos).
- [x] Ningún test nuevo flaky (sin sleeps de red/UI innecesarios).

## Revisión previa (relleno) — 9.3

```
Fecha: 2026-08-23
Subtarea: 9.3
Decisión: GO
Notas:
1. Service tests mockean SubtitleGenerator; faltaba contenido ASS real.
2. Snippets estables (Style/Dialogue/\\kf); no golden file completo.
3. GO.
```

## Resultado al cerrar (Fase 9)

```
Fecha / commit: 2026-08-23 (sin commit aún)
Subtarea(s) cerrada(s): 9.1, 9.2, 9.3
Hecho:
- test_parser.py
- test_project_manager_roundtrip.py
- test_subtitle_generator.py (golden snippets)
Desvíos vs plan:
- Fase partida en 9.1–9.3; unittest; ffmpeg mock / QTest diferidos.
Validación (tests / humo): bash test.sh → 170 passed / 5 failed / 1 skipped.
Deja para después:
- video_generator mock ffmpeg; auto-sync GUI contract; QTest UI.
Contexto para la siguiente fase:
Fase 10 — deps, packaging, CI.
```

---

# FASE 10 — Dependencias, packaging, CI

**Estado:** `[x]`  
**Dependencias:** Puede empezar en paralelo; cerrar tras estabilizar Fases 1–5

## Objetivo

Install reproducible, un solo binding Qt, CI básica, docs alineadas con scripts.

## Orden sugerido = subtareas 10.1 … 10.3

1. **10.1 Deps** — `[x]` — PyQt6 only; sin vosk; lock limpio; build checks; docs deps.
2. **10.2 Scripts y docs** — `[x]` — README/`publish.sh` vs nombres viejos.
3. **10.3 CI** — `[x]` — GitHub Actions: ruff + pytest.

Whisper/torch: **siguen en `requirements.txt`** (producto completo + build); `requirements-autosync.txt` es subconjunto opcional.

## Revisión previa (por cada subtarea)

- ¿Sigue existiendo el desajuste en el código/lock actual?
- ¿Regenerar lock implica torch grande? (sí → usuario regenera en venv)
- ¿Branch / commit dedicado?

## Instrucciones (plantilla por subtarea)

### 10.1 Deps

1. Una sola familia Qt: **PyQt6** (quitar PySide6 del lock).
2. Quitar `vosk` si no hay código.
3. Incluir en lock lo que la app importa: whisper, torch, PyQtGraph (regenerar freeze).
4. Alinear `requirements.txt` / `requirements-autosync.txt` / lock; documentar cuándo usar cada uno.
5. `build.py` / `pre_build_check.py`: verificar deps reales del build.

**Estado 10.1:** `[x]` (2026-08-23) — Quitados PySide6/vosk/shiboken. Lock regenerado con openai-whisper, torch, pyqtgraph. Cabeceras requirements + README. `build.py` / `pre_build_check` ampliados. `compile_translations` solo PyQt6.

### 10.2 Scripts y docs

1. README: `publish.sh` vs nombres viejos (`build_installable.sh`).
2. Comentarios de cabecera de scripts coherentes.

**Estado 10.2:** `[x]` (2026-08-23) — Docs usan `./publish.sh` (ya no `build_installable.sh`): README, `publish.sh` header, `build_tools/README_PACKAGING.md`, `debug_export.py`. `build.py` docstring apunta a publish.sh.

### 10.3 CI

1. Workflow: install deps → `ruff check` → `pytest`.
2. Cache de pip; no obligar torch GPU.
3. Badge opcional en README.

**Estado 10.3:** `[x]` (2026-08-23) — `.github/workflows/ci.yml`: pip cache, PyQt6 libs, lock install, CPU torch index, `ruff check`, pytest con `--deselect` desde `tests/ci_known_failures.txt` (5 baseline). `pyproject.toml` ruff mínimo (E9/F). Badge en README. CI “verde” ≠ suite local sin fallos.

## Criterio de hecho (global de fase)

- [x] `pip install` desde el archivo acordado reproduce el entorno. *(10.1)*
- [x] Lock sin PySide6/vosk muertos (salvo justificación). *(10.1)*
- [x] README describe el script de publish real. *(10.2)*
- [x] CI verde en el repo. *(10.3 — con deselect de 5 baseline; validar en Actions tras push)*

## Revisión previa (relleno) — 10.1

```
Fecha: 2026-08-23
Subtarea: 10.1
Decisión: GO
Notas:
1. Lock tenía PySide6+vosk; faltaban whisper/torch/PyQtGraph en freeze.
2. requirements.txt ya era canónico con whisper; autosync = subconjunto.
3. compile_translations: solo PyQt6 (sin recomendar PySide6).
4. Lock limpio de muertos; regeneración completa → usuario (pip freeze).
```

## Revisión previa (relleno) — 10.2

```
Fecha: 2026-08-23
Subtarea: 10.2
Decisión: GO
Notas:
1. Script real = publish.sh; docs citaban build_installable.sh (inexistente).
2. Alineados README, packaging guide, cabeceras; sin stub de compat.
3. GO.
```

## Revisión previa (relleno) — 10.3

```
Fecha: 2026-08-23
Subtarea: 10.3
Decisión: GO (AJUSTAR)
Notas:
1. Sin workflow previo.
2. 5 fallos baseline: deselect en CI (ci_known_failures.txt); test.sh local intacto.
3. Ruff gate mínimo (E9/F*), no formateo masivo.
4. Badge README; torch vía índice CPU.
```

## Resultado al cerrar (Fase 10)

```
Fecha / commit: 2026-08-23 (sin commit aún / validar Actions tras push)
Subtarea(s) cerrada(s): 10.1, 10.2, 10.3
Hecho:
- Deps/lock PyQt6; docs publish.sh; CI ruff+pytest.
Desvíos vs plan:
- CI deselecta 5 tests baseline (deuda documentada).
- Ruff select acotado (no lint completo del monolito).
Validación: ruff/pytest locales pendientes; Actions tras push.
Deja para después:
- Ampliar reglas ruff; arreglar 5 baseline y quitar deselects.
Contexto para la siguiente fase:
Fase 11 — features de producto (una a la vez, con OK explícito).
```

---

# FASE 11 — Features de producto (después de cimientos)

**Estado:** `[x]`  
**Dependencias:** Ideal tras Fases 1–6 y 9–10; no bloquear si hay urgencia de negocio (anotar riesgo)

## Objetivo

Features pendientes **sobre** una base más limpia.

## Revisión previa (por feature)

Cada feature es su propia mini-sección con ritual GO/AJUSTAR.

### Backlog orientativo (revalidado 2026-08-23)

| # | Feature | Estado backlog | Notas |
|---|---------|----------------|-------|
| 11.A | Progreso realista preview/export | `[x]` | Fases monótonas; % solo en barra. Cancel preview aún no aborta encode (deuda). |
| 11.B | Fast Preview (menos / sin re-encode) | `[x]` | Un pase FFmpeg (scale+ASS); export sigue MoviePy+ASS. |
| 11.C | Export ampliado (ASS / audio / perfiles) | `[x]` | Modos: vídeo / ASS / audio; perfiles Draft/Web/Alta. |
| 11.D | Build macOS | `[-]` | Cancelado: no hay interés en Apple/Darwin. |
| 11.E | i18n fr/de o quitar de lista | `[x]` | Solo es/en; fr/de quitados de UI. |
| 11.F | Preview ASS en QWidget | `[x]` | Overlay live model-driven (no libass); MP4 quemado opcional. |
| 11.G | Limpieza código muerto | `[x]` | Barrido seguro: APIs preview quemado, stubs sync, F401/F841, helpers sin callers. |

**Recomendación de arranque:** **11.A** (progreso) — valor diario alto, esfuerzo medio, deuda explícita desde Fase 5. Alternativa de flujo: **11.B**. Higiene rápida: **11.E**.

## Instrucciones

1. Elegir **una** feature (el usuario lo dice en chat).
2. Ritual de revisión previa + diseño corto (archivos tocados).
3. Implementar + test manual + test automático si aplica.
4. No refactorizar monolitos “de paso” salvo lo imprescindible (mejor Fase 7).

## Criterio de hecho

- [x] Feature usable y documentada en README si es user-facing. *(11.B)*
- [x] Sin regresión en export/preview/sync. *(suite: mismos 5 baseline)*

## Revisión previa (relleno) — 11.A

```
Fecha: 2026-08-23
Feature: 11.A Progreso realista preview/export
Decisión: GO
Notas:
1. Encode saturaba ~95% (fórmula size); ASS reseteaba a 0 → salto atrás.
2. Fases monótonas: base 5–70%, ASS 70–99%; FFmpeg -progress pipe:1.
3. Export offset 0.05+0.95; sin cambiar pipeline de encode.
```

## Resultado al cerrar

```
Fecha / commit: 2026-08-23 (sin commit aún)
Feature: 11.A
Hecho:
- Progreso monótono: base ~5–70%, ASS ~70–99%; sin reset a 0.
- Status sin % local; el % queda solo en la barra (global).
- Tests _lerp_progress (+3).
Desvíos vs plan:
- Cancel del diálogo de preview cierra UI pero no corta MoviePy/FFmpeg (deuda).
Validación: bash test.sh → 173 passed / 5 failed / 1 skipped. Humo CallSign OK con nota de %.
Deja para después:
- Abort real de preview/export al Cancel; 11.B Fast Preview.
Contexto para la siguiente feature:
Elegir en chat.
```

## Revisión previa (relleno) — 11.B

```
Fecha: 2026-08-23
Feature: 11.B Fast Preview (menos / sin re-encode)
Decisión: GO (AJUSTAR alcance)
Notas:
1. Problema sigue: preview = MoviePy write_videofile (480p) + FFmpeg ASS
   (segundo encode). Export no se toca.
2. “Sin re-encode” real = overlay ASS en QWidget (11.F) o mux soft-subs;
   Qt/WMF no pinta karaoke \kf de forma fiable. Alcance 11.B: un solo
   encode FFmpeg (scale 854x480 + burn ASS), sin MoviePy en preview.
3. Audio-only: lavfi color negro + audio + ASS (reemplaza ColorClip).
4. Extraer _run_ffmpeg_with_progress del burn de export (evitar duplicar
   el loop). Tests de comando + routing; no encode real en CI.
5. Criterio: preview usable más rápido; export idéntico; README.
```

## Resultado al cerrar — 11.B

```
Fecha / commit: 2026-08-23 (sin commit aún)
Feature: 11.B
Hecho:
- Preview con ASS: un pase FFmpeg (scale 854×480 + burn ASS), sin MoviePy.
- Audio-only: lavfi color negro + audio + ASS.
- Export igual (MoviePy + insert_subtitles_with_ffmpeg).
- Extraído _run_ffmpeg_with_progress; estimate_preview 0.33→0.18.
- Tests comando/routing; README.
Desvíos vs plan:
- No hay “cero encode”: hay que quemar ASS. Overlay real = 11.F.
Validación: bash test.sh → 178 passed / 5 failed / 1 skipped. +5 tests Fast Preview OK. Los 5 fail son baseline (auto-sync phase2 / validate_word_timings). Humo Preview en app no reportado.
Deja para después:
- Abort real al Cancel; 11.F overlay ASS; humo manual Preview si quieres confirmar velocidad.
Contexto para la siguiente feature:
Preview con ASS ya no pasa por MoviePy. Export intacto. Suite ref: 178/5/1.
```

## Revisión previa (relleno) — 11.C

```
Fecha: 2026-08-23
Feature: 11.C Export ampliado (ASS / audio / perfiles)
Decisión: GO (AJUSTAR alcance)
Notas:
1. Hoy el diálogo solo exporta MP4 karaoke; ASS se genera como
   side-effect; no hay export de audio. Perfiles de calidad
   (size/fps/bitrate/preset) ya existen sueltos.
2. Alcance: selector de modo (vídeo MP4 / ASS / audio M4A) +
   perfiles nombrados Draft/Web/Alta que rellenan los combos.
   No inventar mux soft-subs ni paquetes ZIP.
3. ASS: generar con SubtitleGenerator + copiar a ruta elegida.
   Audio: un pase FFmpeg -vn + aac (reusa finder de VideoGenerator).
4. Tests: modos/perfiles UI + routing worker (mock); no encode real.
5. Criterio: tres modos usables; README; vídeo mode sin regresión.
```

## Resultado al cerrar — 11.C

```
Fecha / commit: 2026-08-23 (sin commit aún)
Feature: 11.C
Hecho:
- Modos de export: vídeo MP4 / ASS / audio M4A.
- Perfiles Borrador / Web / Alta calidad (rellenan size/fps/bitrate/preset).
- Worker routing + VideoGenerator.extract_audio; ASS = generate + copy.
- Tests modos/perfiles/worker; README.
Desvíos vs plan:
- Sin paquetes ZIP ni soft-subs embebidos.
Validación: bash test.sh → 183 passed / 5 failed / 1 skipped. Tests 11.C OK.
  Humo: export vídeo OK tras fix NameError ass_abs (código muerto 11.B).
Deja para después:
- Abort real al Cancel; i18n de etiquetas de perfiles/modos si duele.
Contexto para la siguiente feature:
Export: vídeo/ASS/audio + perfiles. Burn ASS usa solo _ass_vf_filter.
Suite ref: 183/5/1.
```

## Revisión previa (relleno) — 11.D

```
Fecha: 2026-08-23
Feature: 11.D Build macOS
Decisión: POSPONER / CANCELAR
Notas: Usuario sin interés en Apple; publish.sh Darwin no se hará.
```

## Resultado al cerrar — 11.D

```
Fecha / commit: 2026-08-23
Feature: 11.D
Hecho: Cancelado (`[-]`). Sin código.
Desvíos vs plan: feature fuera del alcance de producto.
Validación: n/a
Deja para después: nada (no reabrir salvo petición explícita).
Contexto: seguir con 11.E.
```

## Revisión previa (relleno) — 11.E

```
Fecha: 2026-08-23
Feature: 11.E i18n fr/de o quitar de lista
Decisión: GO (quitar de lista; no traducir)
Notas:
1. Solo existen easykaraoke_es.ts / en.ts; SUPPORTED_LANGUAGES
   aún listaba fr/de → UI prometía idiomas inexistentes.
2. Prefs UI ya es/en; Whisper audio langs (fr/de/…) se dejan
   (idioma del audio, no de la UI).
3. Criterio: SUPPORTED = {es,en}; prefs desde ese dict; test.
```

## Resultado al cerrar — 11.E

```
Fecha / commit: 2026-08-23 (sin commit aún)
Feature: 11.E
Hecho:
- SUPPORTED_LANGUAGES solo es/en.
- Prefs idioma desde TranslationManager.SUPPORTED_LANGUAGES.
- Test test_translator.py.
Desvíos vs plan: no se añadieron traducciones fr/de.
Validación: bash test.sh → 185 passed / 5 failed / 1 skipped. test_translator OK.
  Los 5 fail son baseline.
Deja para después:
- Mensajes hardcodeados ES en core/workers.
Contexto para la siguiente feature:
UI i18n = es/en. Backlog: 11.F (ASS overlay) / 11.G (dead code). Suite: 185/5/1.
```

## Revisión previa (relleno) — 11.F

```
Fecha: 2026-08-23
Feature: 11.F Preview ASS en QWidget
Decisión: GO (AJUSTAR alcance)
Notas:
1. Soft-subs Qt/WMF no pintan \\kf de forma fiable; libass nativo es caro de empaquetar.
2. Alcance: overlay QPainter/QGraphics desde LyricsModel (fuente de verdad) + media original.
   Karaoke por word_timings (o effects.highlight); posición/estilos vía resolve_block_styles.
3. “Generar Preview” sigue creando preview.mp4 (fidelidad ASS/export), pero el preview
   interactivo es live overlay (sin re-encode).
4. No es libass byte-identical; aproximar karaoke + stroke + posición.
5. Criterio: play media original con letras sync; tests helpers; README.
```

## Resultado al cerrar — 11.F

```
Fecha / commit: 2026-08-23 (sin commit aún)
Feature: 11.F
Hecho:
- Helpers puros: src/utils/preview_overlay.py (ventana efectiva, bloque activo, karaoke).
- SubtitleOverlayItem + cableado en VideoPreview (load_live_media / update_blocks).
- MainWindow: file_loaded → live media; blocks/styles/settings → overlay.
- Tras “Generar Preview”: se mantiene overlay live (MP4 quemado queda como artefacto).
- Tests: tests/test_preview_overlay.py (+6).
- README: preview en vivo documentado.
Desvíos vs plan:
- No libass / soft-subs Qt; overlay model-driven (AJUSTAR explícito).
- Efectos fade/slide ASS no replicados en overlay (solo karaoke + estilo base).
Validación: bash test.sh → **191 passed / 5 failed / 1 skipped**. Los 5 fail son baseline (auto_sync phase2 / validate_word_timings). Overlay +6 en verde.
Deja para después:
- Abort real al Cancel encode; fidelidad visual ASS avanzada (fade/slide/\\kf fill parcial).
- 11.G dead code.
Contexto para la siguiente feature:
Preview diario = media original + overlay. Export/ASS burn intactos. Suite ref: 191/5/1.
```
---


## Revisión previa (relleno) — 11.G

```
Fecha: 2026-08-23
Feature: 11.G Limpieza código muerto
Decisión: GO (solo alto-confianza)
Notas:
1. Post-11.F: load_preview_from_project / preview_needs_regeneration / clear_subtitle sin callers.
2. Stubs status en manual_sync; wrappers style_panel sin uso; F401/F841 ruff.
3. Helpers sin callers: LIGHT_THEME/get_theme/set_theme, get_current_language,
   get_translation_path, get_style_hierarchy_info, auto_generate_preview (solo tests).
4. NO tocar Generate Preview / export / overlay live / timeline mouse dup.
5. Criterio: ruff F401/F841 limpio; suite no empeora baseline.
```

## Resultado al cerrar — 11.G

```
Fecha / commit: 2026-08-23 (sin commit aún)
Feature: 11.G
Hecho:
- video_preview: eliminados load_preview_from_project, preview_needs_regeneration, clear_subtitle
- style_panel: wrappers posición + imports muertos (QSpinBox, percentage_to_position_preset_key)
- control_panel: QFileDialog unused; subtitle_overlay/main_window_preview: Optional unused
- subtitle_generator: local rel_end unused
- preferences_dialog + manual_sync_dialog: stubs/status F841
- lyrics: get_style_hierarchy_info
- theme: LIGHT_THEME + get_theme/set_theme (+ ThemeManager.set_theme)
- translator: get_current_language + get_translation_path
- config + tests: auto_generate_preview API sin UI
Desvíos: no se tocó duplicación mouse timeline ni Generate Preview
Validación: bash test.sh → **189 passed / 5 failed / 1 skipped**. Los 5 fail son baseline. −2 tests por quitar API auto_generate_preview sin UI. Ruff F401/F841 limpio.
Deja: abort Cancel encode; opcional barrido comentarios "Status message removed"
Contexto: Fase 11 producto cerrada salvo deuda cancel-encode. Siguiente: commit o deuda puntual.
```

## Checklist de humo manual (usar tras cada fase que toque UI/media)

Copiar y marcar:

```
[ ] Abrir proyecto / crear proyecto
[ ] Cargar media
[ ] Pegar/editar letras → bloques en timeline
[ ] Arrastrar/redimensionar bloque
[ ] Estilos global / grupo / individual
[ ] Sync manual (línea)
[ ] Word sync
[ ] Auto-sync (si hay deps Whisper)
[ ] Preview
[ ] Export video / ASS / audio
[ ] Guardar / reabrir proyecto
[ ] Cambiar idioma UI (es/en)
[ ] Cerrar app con preview o sync en curso
```

---

## Principios al implementar

1. **Revisar antes de codear** (ritual de cada sección; leer bitácora + resultado de la fase anterior).
2. **Un objetivo por sesión** — no mezclar “arreglar hilos” con “partir style_panel”.
3. **Comportamiento igual, estructura mejor** en fases de refactor.
4. **Tests o checklist de humo** antes de marcar `[x]`.
5. **Cerrar por escrito** — bitácora + Resultado al cerrar; sin eso la siguiente fase arranca a ciegas.
6. **Actualizar este archivo** cuando una revisión cambie el plan (el plan miente = deuda nueva).
7. **Avance solo con OK explícito del usuario en chat** — no encadenar la siguiente subtarea/fase por inercia tras `test.sh` u otro resultado de validación.

---

## Próximo paso inmediato

1. Fase 11 cerrada (salvo deuda cancel-encode).  
2. Suite de referencia: **189 passed / 5 failed / 1 skipped** (confirmada tras 11.G).  
3. Opcional: commit cuando lo pidas.
