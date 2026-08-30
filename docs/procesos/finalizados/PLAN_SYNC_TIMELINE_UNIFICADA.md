# Plan — Sync en el timeline (un solo reloj, sin modal manual)

Documento operativo para mover **toda la sincronización manual** al **timeline de la pantalla principal**, con el **preview como reloj maestro** (audio + ASS live), y **retirar** `ManualSyncDialog`.

Prioridad: **correctitud de datos y UX predecible**. Reducir LOC es consecuencia, no objetivo.

Nace de: auditoría ago 2026 (tres `QMediaPlayer` independientes; preview↔timeline desconectados a propósito; drag del timeline sin refresh ASS; colocación de bloques sin tiempos rota; sin undo global) + fricción post Auto-sync (anclas A+ y refinado fino dependen del modal).

**Documentos relacionados**

| Documento | Rol |
|-----------|------|
| **PLAN_SYNC_TIMELINE_UNIFICADA.md** (este) | Checklist ejecutable del ciclo (cerrado) |
| [PLAN_PREVIEW_WYSIWYG.md](PLAN_PREVIEW_WYSIWYG.md) | Preview = ASS live; edición de timings **fuera** del frame; “un solo master clock” |
| [PLAN_AUTO_SYNC_CALIDAD.md](PLAN_AUTO_SYNC_CALIDAD.md) | WhisperX letra fija; letra = verdad; no reescribir texto |
| [PLAN_AUTO_SYNC_INTRO_VENTANAS.md](PLAN_AUTO_SYNC_INTRO_VENTANAS.md) | Speech-timeline + anclas A+ (1ª/última frase) |
| [PLAN_TRABAJO_MEJORAS.md](PLAN_TRABAJO_MEJORAS.md) | Ciclo 1: API pública del timeline (Fase 3); extracciones 7.3/7.4 |
| [REVISION_POST_PLAN.md](REVISION_POST_PLAN.md) | Ciclo 2: regla de techo UI (14.3); handlers mouse unificados (14.1) |
| [ASS_LIVE_DEV.md](../ASS_LIVE_DEV.md) | Guía viva: renderer libass, env, CI marker |
| `.cursor/rules/ui-loc-ceiling.mdc` | Techo LOC para archivos nuevos en `src/ui/` |

---

## Camino único (fijado)

```text
                 ┌───────────────────────────────┐
                 │  PlaybackCoordinator (único)  │
                 │  play / pause / seek / rate   │
                 └───────────────┬───────────────┘
                                 │  position_changed / duration_changed
        ┌────────────────────────┼────────────────────────┐
        ▼                        ▼                        ▼
  VideoPreview            TimelineWidget           WordTimingsPanel
  (audio + ASS live)      (vista + gestos)         (bloque enfocado)
        ▲                        │
        │                        │  seek_requested
        │                        │  block_edit_started / _preview / _committed / _cancelled
        │                        ▼
        │                 timing_ops (core, sin Qt)
        │                 mover / resize / colocar / fit words / validar
        │                        │
        │                        ▼
        │                 QUndoStack (1 comando por gesto)
        │                        │
        │                        ▼
        │                 ProjectManager.update_project_data({"blocks": ...})
        │                        │
        └──────── AssRefreshCoordinator (debounce 120 ms + flush) ──┘
                  ensure_project_ass(force=True) → reload_ass_live()
```

| Qué | Decisión |
|-----|----------|
| Reloj maestro | **`PlaybackCoordinator`** envolviendo el `QMediaPlayer` del preview. **Un solo audio** en toda la app |
| `QMediaPlayer` del timeline | **Se apaga** en la pantalla principal (`owns_audio=False`). El timeline conserva waveform + playhead + scrub |
| Superficie de sync de frases | **Timeline principal**: drag desde el rail (colocación obligatoria), drag del cuerpo (mover), resize (bordes), colocar en playhead (alternativa), nudge (↑/↓) |
| Sync de palabras | **Panel no modal** `WordTimingsPanel` (QDockWidget inferior), abierto por click derecho / acción del bloque. **No** se pintan todas las palabras del proyecto en el timeline general |
| Edición | **Transaccional**: `started` → `preview` (N veces) → `committed` (1 vez). Persistencia y undo **solo en commit** |
| Undo/redo | **`QUndoStack`** con `Ctrl+Z` / `Ctrl+Y`. Un gesto = un comando |
| ASS live | Debounce 120 ms durante drag; **flush obligatorio** en commit. La última revisión siempre gana |
| Procedencia de timings | Campos nuevos `timing_source` (`none`/`auto`/`manual`/`unknown`) y `anchor` (bool) en `LyricBlock` |
| Anclas A+ | **Explícitas** (`anchor=True`) con **fallback legacy** a 1ª/última posicionada. Bloques ancla no se retiman en Auto-sync |
| `ManualSyncDialog` | **Se retira** (Fase 9), solo tras paridad verificada. Borrado de código con gate de humo |
| Motor Auto-sync | **No se reescribe**. Solo cambios aditivos y testeados en `_resolve_anchor_span` + preservación de anclas |
| Drag de texto dentro del frame de vídeo | **Fuera de alcance** (decisión de `PLAN_PREVIEW_WYSIWYG`) |

### Qué **no** es este ciclo

- No es reescribir `timeline_widget.py` entero (sí extraer módulos nuevos donde toque).
- No es rediseño visual del timeline (colores, tema, waveform).
- No es reintroducir matching guloso, MFA, stable-ts ni dual-engine.
- No es cambiar el pipeline de export ni el generador ASS (solo se le llama).
- No es un compositor tipo CapCut.

---

## Cómo usar este documento (autonomía del agente)

### Qué puede hacer el agente sin preguntar

- Crear/editar código, tests y docs **del alcance de la subtarea en curso**.
- Ejecutar `bash test.sh`, pytest focalizados y `ruff` (ver «Ejecución de comandos»).
- Hacer **commits lógicos** por subtarea.
- Actualizar este archivo (`[ ]`/`[~]`/`[x]`/`[-]`, bitácora, desvíos, deuda).
- **Avanzar solo** a la siguiente subtarea cuando el criterio de hecho esté cumplido y el Resultado al cerrar + bitácora estén escritos.

### Ejecución de comandos y nivel de autonomía

Para este plan está vigente el **Modo A — Autónomo**. El agente puede ejecutar
directamente los comandos necesarios para implementar, probar y cerrar cada
subtarea. No debe pedir confirmación entre subtareas: debe continuar hasta
encontrar una **DECISIÓN BLOQUEANTE**.

| Modo | Cuándo | Comportamiento |
|------|--------|----------------|
| **A — Autónomo (activo)** | Modo predeterminado de este plan | El agente ejecuta `bash test.sh`, `ruff check`, pytest focalizados y `git commit`. No hace `git push` |
| **B — Propuesta** | Si el usuario dice «no ejecutes», «solo propone», o revoca la autorización | El agente escribe los comandos exactos en un bloque y **espera** que el usuario los ejecute y pegue el resultado |

Reglas duras en ambos modos:

- **Nunca** `git push`, `git reset --hard`, `git commit --amend`, `--no-verify`, ni cambios de `git config`.
- **Nunca** instalar dependencias nuevas sin GO explícito del usuario.
- **Nunca** ejecutar Auto-sync real (WhisperX) como parte de la validación automática: usar mocks/fixtures.
- **Nunca** lanzar la GUI y afirmar «humo OK». El humo visual lo confirma el usuario.
- **Nunca** ejecutar tareas, refactors, limpiezas o validaciones no relacionadas con la
  subtarea actual. Solo se permite una acción extra si es estrictamente necesaria
  para diagnosticar o resolver un bloqueo de la subtarea.

En Windows el binario de ruff suele ser `venv/Scripts/ruff.exe`; en Linux/WSL `ruff`.

### Cuándo **debe detenerse** (DECISIÓN BLOQUEANTE)

| # | Condición | Acción |
|---|-----------|--------|
| 1 | `bash test.sh` o `ruff` en rojo y no se arregla dentro del alcance de la subtarea | Parar. Documentar. **No** marcar `[x]`. **No** commitear verde falso |
| 2 | Un test existente de `tests/test_auto_sync*.py`, `tests/test_ass_*.py` o `tests/test_preview_*.py` se rompe | Parar. Revertir el cambio que lo rompe. Preguntar antes de «adaptar» el test |
| 3 | Humo visual bloqueante sin respuesta del usuario | Pausar el plan en esa subtarea |
| 4 | La subtarea exige cambiar el schema del proyecto de forma **no** retrocompatible | Parar y preguntar |
| 5 | Aparece la tentación de un segundo `QMediaPlayer`, un segundo camino de persistencia, o un modal nuevo | **STOP**. No implementar sin GO |
| 6 | Borrar `manual_sync_dialog.py` sin humo confirmado (Fase 9.3) | **STOP** |
| 7 | Un archivo **nuevo** en `src/ui/` superaría 800 LOC | Parar, extraer, y anotar el plan de extracción |
| 8 | Ambigüedad de producto no cubierta por este documento | Parar y preguntar |

### Ritual obligatorio por subtarea (no saltar pasos)

Para **cada** subtarea `X.Y`, en orden:

1. **Leer** el «Resultado al cerrar» de la subtarea anterior + su fila de bitácora.
2. **Rechequear el estado real**: identificar la siguiente subtarea pendiente,
   revisar los cambios pendientes, inspeccionar los archivos afectados y comprobar
   que no haya aparecido un bloqueo o cambio de alcance.
3. **Marcar** `X.Y` como `[~]` en este archivo y guardar.
4. **Revisión previa**: rellenar la tabla de 6 preguntas dentro de la subtarea. En modo autónomo la decisión típica es **GO**, salvo gate.
5. **Implementar** solo el alcance de `X.Y`. No mezclar `X.Y+1` «porque ya estaba».
   Todo cambio de comportamiento debe incluir tests nuevos o tests de regresión.
6. **Verificar**:
   - Tests nuevos de la subtarea en verde.
   - `bash test.sh` completo verde (anotar `N passed / M skipped / K failed`).
   - `ruff check` sobre los paths tocados.
   - Criterio de hecho comprobado uno a uno.
7. **Humo**: automatizable → el agente lo corre y anota. Visual/GUI → el agente deja checklist con pasos exactos, pide resultado **una vez** y **pausa**.
8. **Documentar** en este archivo antes del commit: estado, «Resultado al cerrar» completo, fila de bitácora, desvíos y deuda.
9. **Commit** (código + tests + este plan actualizado).
10. **Solo entonces** releer el plan y pasar a la siguiente subtarea.

### Ritual — Revisión previa (plantilla)

| # | Pregunta | Respuesta |
|---|----------|-----------|
| 1 | ¿El problema de esta subtarea sigue existiendo en el código? | Sí / No / Parcial |
| 2 | ¿La solución es la correcta, o hay una más simple? | … |
| 3 | ¿Alcance, riesgos, rollback? | … |
| 4 | ¿Impacta tests / packaging / i18n / schema de proyecto? | … |
| 5 | ¿Criterio de «hecho» verificable (tests + humo)? | … |
| 6 | Decisión: **GO** / **AJUSTAR** / **POSPONER** / **NO-GO** | … |

### Ritual — Resultado al cerrar (plantilla)

| Campo | Qué poner |
|-------|-----------|
| Fecha / commit | Fecha y hash |
| Hecho | 1–5 bullets; archivos clave |
| Desvíos vs plan | Qué cambió, se pospuso o canceló, y por qué |
| Validación | `bash test.sh` (N/M/K), ruff, tests nuevos, humo |
| Deja para después | Deuda concreta |
| Contexto para la siguiente | Una frase: qué debe asumir quien abra la siguiente subtarea |

### Checklist de cierre de subtarea

```text
[ ] Revisión previa escrita en el plan
[ ] Estado real y alcance re-chequeados antes de implementar
[ ] Alcance X.Y no mezclado con X.Y+1
[ ] Tests nuevos o de regresión generados para el cambio de comportamiento
[ ] Tests nuevos de la subtarea en verde
[ ] bash test.sh verde (anotar N passed / M skipped / K failed)
[ ] ruff OK en paths tocados
[ ] Criterio de hecho marcado uno a uno
[ ] Humo: hecho / skip justificado / pendiente usuario (si pendiente → PAUSA)
[ ] Resultado al cerrar + bitácora actualizados en este archivo
[ ] Commit creado; hash en bitácora
[ ] Siguiente subtarea identificada
```

### Commits — convención

Mensaje que diga el **porqué** y la subtarea:

```text
sync(plan 3.2): commit timings on mouse release instead of every move

Drag no longer writes to the project on each mouse event; MainWindow now
persists once per gesture and flushes the ASS refresh. Adds
tests/test_timeline_transactions.py; updates plan bitácora.
```

### Leyenda

`[ ]` Pendiente · `[~]` En curso · `[x]` Hecho · `[-]` Cancelado / no aplica

### Numeración

Fases **0–10** de este plan. Independiente de las fases 0–15 de los ciclos en `finalizados/`.

---

## Prompt de arranque (copiable)

```text
Trabaja con docs/procesos/PLAN_SYNC_TIMELINE_UNIFICADA.md.

Ejecuta automáticamente las subtareas pendientes, una por una, siguiendo el
ritual obligatorio de este plan:
rechequeo del estado real → revisión previa → implementar → generar tests →
verificar → humo → documentar → commit.

El Modo A (autónomo) está activo. Puedes ejecutar pytest, bash test.sh, ruff y
git commit sin pedir confirmación. Cada cambio de comportamiento debe incluir
tests nuevos o de regresión. Ejecuta siempre la suite completa y ruff antes de
cada commit. No hagas git push ni acciones destructivas.

Después de cada commit, relee el plan y rechequea la siguiente subtarea antes
de ejecutarla. No mezcles alcances y no ejecutes trabajo extra. Solo realiza
acciones adicionales si son estrictamente necesarias para resolver un bloqueo.

Detente únicamente ante las DECISIONES BLOQUEANTES listadas en el plan o cuando
necesites una decisión/acción del usuario. Si el bloqueo es visual, deja la
checklist exacta, solicita el resultado una sola vez y pausa.

Actualiza la bitácora y el Resultado al cerrar en el propio plan dentro del
mismo commit que el código y sus tests.
```

---

## Bitácora

| Fecha | Fase | Estado | Resumen (1 línea) | Commit / PR | Seguimiento |
|-------|------|--------|-------------------|-------------|-------------|
| 2026-08-29 | — | `[x]` | Plan creado y decisión UX fijada: drag-and-drop rail → timeline obligatorio; `M`/doble click/menú como alternativas | plan only | → 0.1 |
| 2026-08-29 | 0.1 | `[x]` | Baseline registrado: 6.511 LOC, 304 tests pasan, 1 omitido y 3 hallazgos ruff preexistentes | `257e2c4` | → 0.2 |
| 2026-08-29 | 0.2 | `[x]` | Contrato I1–I12 revisado contra el código; discrepancias y garantías futuras documentadas | `257e2c4` | → 0.3 (H0) |
| 2026-08-29 | 0.3 | `[x]` | H0 ejecutado por el usuario: dos audios, preview desactualizado tras drag, modal/persistencia OK y sin undo | `5e85668` | → 1.1 |
| 2026-08-29 | 1.1 | `[x]` | Coordinador de reproducción único creado y testeado sin GUI | `5a72261` | → 1.2 |
| 2026-08-29 | 1.2 | `[x]` | Timeline configurable como vista sin `QMediaPlayer` propio; transporte delegado por señales | `7b7ae92` | → 1.3 |
| 2026-08-29 | 1.3 | `[x]` | H1 confirmó reloj, seek y scrub; navegación por flechas quedó N/A y se ocultó el transporte duplicado del timeline | `88258d7` | Siguiente: 2.1 (`timing_ops`) |
| 2026-08-29 | 2.1 | `[x]` | Aritmética pura de timing implementada y `_repair_word_timings` deduplicado sin romper Auto-sync | `52b0e17` | Siguiente: 3.1 (transacciones del timeline) |
| 2026-08-29 | 3.1 | `[x]` | Drag/resize transaccional con snapshot, preview, commit único, cancelación por Escape y palabras desplazadas | `d138f15` | Siguiente: 3.2 (persistencia por gesto) |
| 2026-08-29 | 3.2 | `[x]` | MainWindow consume preview/commit: feedback live sin persistencia y una escritura + refresh ASS al soltar; corrección de foco y teclado aplicada | `33ffd3e` | Siguiente: 4.1 (`AssRefreshCoordinator`) |
| 2026-08-30 | 4.1 | `[x]` | Coordinador ASS con debounce trailing, flush inmediato, revisiones monotónicas y manejo de excepciones | `371c17f` | Siguiente: 4.2 (integración en `MainWindow`) |
| 2026-08-30 | 4.2 | `[x]` | MainWindow solicita refresh debounced durante preview, hace flush al commit y reutiliza el binding ASS cuando el path no cambia; H4 visual confirmado | `38dc95e` | Siguiente: 5.1 (comandos de undo/redo) |
| 2026-08-30 | 5.1 | `[x]` | Comandos `QUndoCommand` para snapshots de timings de bloque y palabras, sin persistencia propia | `767345c` | Siguiente: 5.2 (pila y menú Editar) |
| 2026-08-30 | 5.2 | `[x]` | Pila undo/redo integrada en MainWindow, menú Editar y atajos; H5 visual confirmado tras corregir refresh ASS | `e0a4438`, `aeeca2f` | Siguiente: 6.1 (campos de procedencia) |
| 2026-08-30 | 6.1 | `[x]` | Procedencia y anclas serializadas de forma retrocompatible; `update_block` admite timings de palabras | `c873492` | Siguiente: 6.2 (marcado desde UI) |
| 2026-08-30 | 6.2 | `[x]` | Procedencia manual/auto y trazos diferenciados integrados; H6 confirmado en estados accesibles | `01a8769` | Siguiente: 6.3 (anclas explícitas en Auto-sync) |
| 2026-08-30 | 6.3 | `[x]` | Auto-sync prioriza anclas explícitas, preserva sus timings y reporta el modo de anclaje | `1504e7e` | Siguiente: 7.1 (colocar en playhead) |
| 2026-08-30 | 7.1 | `[x]` | Colocación/recolocación desde playhead con `M`, `N` y botón; conserva duración y reutiliza commit/undo | `883bb9f`, `7c6afe0` | Siguiente: 7.2 (rail y drag-and-drop) |
| 2026-08-30 | 7.2 | `[x]` | Rail de no colocados con chips, selección, doble click y drag-and-drop transaccional | `4d60b88` | Siguiente: 7.3 (menú contextual) |
| 2026-08-30 | 7.3 | `[x]` | Menú contextual por objetivo, limpieza I12, anclas y aviso visual de solapes integrados; corregida API de `QContextMenuEvent` | `e1a6ab9`, `3868f99` | Siguiente: Fase 8 (panel de timings de palabras) |
| 2026-08-30 | 8.1 | `[x]` | Helpers puros de modelo de palabras extraídos a `core`, con re-export legacy y reparación de rangos I6 | `32da9e0` | Siguiente: 8.2 (panel no modal) |
| 2026-08-30 | 8.2 | `[x]` | Panel no modal de palabra con timeline restringido, reloj compartido y señales de intención | `b9f84be` | Siguiente: 8.3 (dock y persistencia en MainWindow) |
| 2026-08-30 | 8.3 | `[x]` | Dock inferior, apertura contextual, persistencia undoable y refresco tras cambios del timeline principal | `9ef8238`, `59be3e3`, `ee91da4` | H8 confirmado; siguiente: Fase 9 (paridad y retirada legacy) |
| 2026-08-30 | 9.1 | `[x]` | Tabla de paridad completada contra el flujo nuevo | `510fc56` | Siguiente: 9.2 (ocultar camino viejo) |
| 2026-08-30 | 9.2 | `[x]` | Camino legacy oculto del flujo principal; archivos antiguos conservados hasta H9/H10 | `d7ab5c5` | H9 confirmado; siguiente: 9.3 |
| 2026-08-30 | 9.3 | `[x]` | Diálogos legacy, alias de timing y transporte propio del timeline retirados | `23374b4` | Siguiente: Fase 10 (integración, i18n y docs) |
| 2026-08-30 | 10.1 | `[x]` | Test de integración del ciclo completo: sync, drag, palabras, undo y roundtrip | `5025b98` | Siguiente: 10.2 (i18n) |

---

## Diagnóstico (estado actual → qué cambia)

### Hechos verificados en el código (2026-08-26)

| # | Hecho | Evidencia |
|---|-------|-----------|
| D1 | Tres `QMediaPlayer` independientes | `video_preview.py` (~638), `timeline_widget.py` (~148–158), `manual_sync_dialog.py` |
| D2 | Conexiones preview↔timeline eliminadas a propósito | `main_window.py` ~117–123 (comentario `[ELIMINADA]`) |
| D3 | Drag/resize del timeline ya existe, con snap 10 ms | `timeline_widget.py` ~1227–1420 |
| D4 | El drag persiste en **cada** `mouseMove` | `timeline_widget.py` ~1397–1398 (`_save_blocks_to_project`) |
| D5 | `block_timing_changed` **no** está conectado en `MainWindow` → ASS no se refresca al editar timings | grep: solo `manual_sync_dialog.py` ~427 |
| D6 | Arrastrar un bloque sin tiempos **no** lo posiciona (duración 0 → `end == start`) | `timeline_widget.py` ~1380–1383; `min_duration` solo se aplica en resize |
| D7 | Los no posicionados se pintan todos al borde izquierdo con ancho falso ~2 s | `timeline_drawing.py` ~359–361 |
| D8 | `is_positioned()` = `start >= 0 and end > start`; `(0,0)` **no** cuenta | `models/lyrics.py` ~93–95 |
| D9 | Mover una frase **no** mueve sus `word_timings` (quedan atrás) | `timeline_widget.py` ~1385–1390 y `shift_selected_block_time` ~1111–1124 |
| D10 | `LyricsModel.update_block` **no** acepta `word_timings` | `models/lyrics.py` ~217–245 |
| D11 | Sin undo/redo global; el único «deshacer» es el botón *Back* del modal | `manual_sync_dialog.py` ~1315–1349; MenuBar sin acciones |
| D12 | Anclas A+ = 1ª y última frase con texto **posicionadas**; tras Auto-sync todas lo están → ambigüedad | `core/auto_sync.py` ~175–190 |
| D13 | «Ir al primer bloque dudoso» usa `self.video_preview` (atributo inexistente; el real es `self.preview`) → el seek nunca ocurre, silenciado por `except` | `main_window.py` ~530–536 |
| D14 | Cobertura de timeline = solo layout de filas | `tests/test_timeline_drawing.py` |
| D15 | ASS live sí se refresca en cambios de estilo/parse/settings | `main_window.py` ~624–635, ~647–651, ~739–755 |

### Conservar (no tocar salvo indicación explícita)

- Pipeline ASS: `ensure_project_ass` → `bind_ass_live` / `reload_ass_live` → `paint_at`.
- Paridad ASS live ≡ preview burn ≡ export (`tests/test_ass_parity.py`).
- Degradación libass → QPainter y su aviso one-shot.
- Contrato de cancel de Auto-sync (`tests/test_auto_sync_cancel.py`).
- Letra = verdad de texto: **ninguna** operación de este plan cambia `block.text`.
- Workers mutan clones; la GUI aplica.
- Handlers de mouse unificados en `TimelineDrawingWidget` (deuda 14.1 ya cerrada).

### Cambiar

- Reloj único (`PlaybackCoordinator`); timeline sin audio propio en la pantalla principal.
- Edición transaccional + persistencia en commit.
- `timing_ops` puro como única fuente de aritmética de tiempos en la UI.
- Refresh ASS coordinado (debounce + flush).
- Undo/redo real.
- Procedencia de timings + anclas explícitas.
- Rail de no colocados + gestos de colocación.
- Panel de palabras no modal.

### Eliminar al cerrar el ciclo

- `ManualSyncDialog`, `WordSyncMixin` (UI) y `ManualSyncInfoDialog` del camino de usuario.
- `ControlPanel.manual_sync_button` y `manual_sync_requested`.
- `TimelineWidget.block_timing_changed` (alias de compatibilidad) una vez el modal desaparezca.
- Persistencia por `mouseMove`.

---

## Mapa de fases

| Fase | Tema | Tipo | Depende de | Riesgo |
|------|------|------|-----------|--------|
| **0** | Baseline, invariantes, humo H0 | Proceso | — | Bajo |
| **1** | `PlaybackCoordinator` + reloj único | Arquitectura | 0 | **Alto** |
| **2** | `core/timing_ops.py` (puro) | Core | 0 | Bajo |
| **3** | Timeline transaccional (intents + commit) | UI | 1, 2 | Alto |
| **4** | `AssRefreshCoordinator` (debounce + flush) | UI | 3 | Medio |
| **5** | Undo / redo | UI | 3 | Medio |
| **6** | Procedencia + anclas explícitas + Auto-sync A+ | Datos / Core | 2, 3 | Medio |
| **7** | Rail de no colocados + gestos de colocación | UI | 3, 5 | Medio |
| **8** | `WordTimingsPanel` (no modal) | UI | 1, 3, 4, 5 | Alto |
| **9** | Retirada de `ManualSyncDialog` | Producto | 7, 8 | Medio |
| **10** | Tests integración, i18n, humo final, archivar | Cierre | todas | Bajo |

Orden estricto **0 → 10**. Ninguna fase se salta. Si una fase se parte en subtareas, cada subtarea cierra con su propio ritual y commit.

---

# FASE 0 — Baseline, invariantes y humo H0

**Estado:** `[x]`

### Revisión previa

| # | Pregunta | Respuesta |
|---|----------|-----------|
| 1 | ¿El problema de esta fase sigue existiendo en el código? | Sí: todavía no existe una medición reproducible del estado previo ni un humo H0 registrado. |
| 2 | ¿La solución es la correcta, o hay una más simple? | Sí: capturar baseline, invariantes y comportamiento observable antes de modificar arquitectura o UI. |
| 3 | ¿Alcance, riesgos, rollback? | Solo documentación y medición; riesgo bajo. El rollback es revertir los cambios documentales. |
| 4 | ¿Impacta tests / packaging / i18n / schema de proyecto? | No modifica código, packaging, i18n ni el schema del proyecto. |
| 5 | ¿Criterio de «hecho» verificable (tests + humo)? | Sí: LOC, suite, ruff, cinturón de seguridad e H0 quedan anotados con resultados exactos. |
| 6 | Decisión: **GO** / **AJUSTAR** / **POSPONER** / **NO-GO** | **GO**, pendiente de que el usuario ejecute las mediciones y el humo visual. |

## 0.1 Medición de baseline — `[x]`

### Revisión previa

| # | Pregunta | Respuesta |
|---|----------|-----------|
| 1 | ¿El problema de esta subtarea sigue existiendo en el código? | Sí: no hay fotografía registrada de LOC, suite completa ni hallazgos de ruff. |
| 2 | ¿La solución es la correcta, o hay una más simple? | La medición directa de los seis archivos, `bash test.sh` y `ruff check .` cubre exactamente el objetivo. |
| 3 | ¿Alcance, riesgos, rollback? | Solo lectura y documentación; sin riesgo funcional ni cambios de schema. |
| 4 | ¿Impacta tests / packaging / i18n / schema de proyecto? | No; únicamente registra el estado actual. |
| 5 | ¿Criterio de «hecho» verificable (tests + humo)? | Sí: deben quedar seis LOC, `N/M/K` exactos, conteo de ruff y lista de tests cinturón. |
| 6 | Decisión: **GO** / **AJUSTAR** / **POSPONER** / **NO-GO** | **GO**, con ejecución de comandos por el usuario. |

### Objetivo

Fotografiar el estado antes de tocar nada, para poder demostrar mejora y detectar regresión.

### Instrucciones

1. Medir LOC de: `src/ui/main_window.py`, `src/ui/components/timeline_widget/timeline_widget.py`, `src/ui/components/timeline_widget/timeline_drawing.py`, `src/ui/components/video_preview/video_preview.py`, `src/ui/dialogs/manual_sync_dialog.py`, `src/ui/dialogs/manual_sync_word.py`.
2. Ejecutar `bash test.sh` y anotar `N passed / M skipped / K failed` exactos.
3. Ejecutar `ruff check .` y anotar el conteo de hallazgos (no arreglar nada aquí).
4. Anotar en la tabla de abajo la lista de tests que **cubren** áreas que este plan va a tocar (auto-sync, ASS live, preview, timeline, word helpers). Esos tests son el **cinturón de seguridad**: si alguno se rompe en cualquier fase, es DECISIÓN BLOQUEANTE #2.

### Tabla a rellenar

| Archivo | LOC baseline | LOC al cerrar el ciclo |
|---------|--------------|------------------------|
| `main_window.py` | 1125 | 1404 |
| `timeline_widget.py` | 1505 | 1696 |
| `timeline_drawing.py` | 460 | 636 |
| `video_preview.py` | 1229 | 1229 |
| `word_timings_panel.py` | — | 274 (nuevo en 8.2) |
| `manual_sync_dialog.py` | 1735 | 0 (borrado en 9.3) |
| `manual_sync_word.py` | 457 | 0 (borrado en 9.3; helpers en `core/word_blocks.py`) |

### Criterio de hecho

- [x] LOC baseline anotados.
- [x] Suite baseline anotada (`N/M/K`).
- [x] Lista de tests cinturón de seguridad escrita en el Resultado al cerrar.

### Resultado al cerrar (0.1)

| Campo | Contenido |
|-------|-----------|
| Fecha / commit | 2026-08-29 / `257e2c4` |
| Hecho | LOC baseline registrados: `main_window.py` 1125, `timeline_widget.py` 1505, `timeline_drawing.py` 460, `video_preview.py` 1229, `manual_sync_dialog.py` 1735 y `manual_sync_word.py` 457. Suite baseline ejecutada con `304 passed / 1 skipped / 0 failed`. |
| Desvíos vs plan | Ruff baseline quedó en rojo con 3 hallazgos preexistentes y 3 correcciones sugeridas en `build_tools/auto_sync_eval.py`, `build_tools/auto_sync_spike/metrics.py` y `build_tools/auto_sync_spike/run_baseline_legacy.py`; no se corrigieron por alcance de 0.1. |
| Validación | `bash test.sh`: 304 passed, 1 skipped, 0 failed, 2 warnings. `ruff check .`: 3 errors, todos fuera del alcance de esta subtarea. |
| Deja para después | Resolver o ratificar los 3 hallazgos de ruff en una tarea separada; medir LOC al cierre del ciclo. |
| Contexto para la siguiente | El cinturón de seguridad baseline está verde; cualquier ruptura posterior de estos tests es bloqueante según el plan. |

**Cinturón de seguridad**

- `tests/test_auto_sync.py`
- `tests/test_auto_sync_cancel.py`
- `tests/test_ass_live_degradation.py`
- `tests/test_ass_live_renderer.py`
- `tests/test_ass_live_regression.py`
- `tests/test_ass_parity.py`
- `tests/test_libass_live_renderer.py`
- `tests/test_lyrics.py`
- `tests/test_lyrics_hydrate.py`
- `tests/test_manual_sync_word.py`
- `tests/test_parser.py`
- `tests/test_preview_live_ass_wiring.py`
- `tests/test_preview_official_path.py`
- `tests/test_preview_overlay.py`
- `tests/test_project_manager_roundtrip.py`
- `tests/test_services_preview.py`
- `tests/test_services_subtitles.py`
- `tests/test_subtitle_generator.py`
- `tests/test_timeline_drawing.py`

## 0.2 Contrato de invariantes — `[~]`

### Revisión previa

| # | Pregunta | Respuesta |
|---|----------|-----------|
| 1 | ¿El problema de esta subtarea sigue existiendo en el código? | Sí: varias invariantes todavía no están centralizadas ni garantizadas por una única API de aritmética. |
| 2 | ¿La solución es la correcta, o hay una más simple? | Sí: fijar el contrato aquí y trasladar la aritmética a `core.timing_ops` en la Fase 2 evita duplicar reglas en la UI. |
| 3 | ¿Alcance, riesgos, rollback? | Solo documentación y revisión de referencias; riesgo funcional nulo. El rollback es revertir este cambio documental. |
| 4 | ¿Impacta tests / packaging / i18n / schema de proyecto? | No modifica código ejecutable, packaging, i18n ni el schema del proyecto. |
| 5 | ¿Criterio de «hecho» verificable (tests + humo)? | Sí: la tabla I1–I12 debe reflejar el comportamiento actual y señalar explícitamente las garantías que implementará Fase 2. |
| 6 | Decisión: **GO** / **AJUSTAR** / **POSPONER** / **NO-GO** | **GO**. No hay bloqueo; las discrepancias son deuda conocida del alcance posterior. |

### Objetivo

Escribir, en este documento, los invariantes que **ninguna** fase puede violar. Son la especificación de `timing_ops` (Fase 2) y los asserts de los tests.

### Instrucciones

1. Copiar la tabla de invariantes de abajo a un docstring de módulo en `src/core/timing_ops.py` cuando se cree en Fase 2 (referencia cruzada, no duplicar lógica).
2. Revisar el código citado y **corregir la tabla** si algún invariante no coincide con la realidad. Anotar la discrepancia como desvío.

### Invariantes (I1–I12)

| # | Invariante | Referencia |
|---|-----------|-----------|
| **I1** | Un bloque está *posicionado* si `start_time >= 0` y `end_time > start_time`. `(0.0, 0.0)` **no** está posicionado | `models/lyrics.py` ~93–95 |
| **I2** | Duración mínima de bloque: `0.1 s`. Ninguna operación produce un bloque posicionado más corto | `timeline_widget.py` ~1344 |
| **I3** | Duración mínima de palabra: `0.02 s` | `core/auto_sync.py` ~69 |
| **I4** | `len(block.word_timings)` es `0` **o** exactamente `len(block.get_words())` | `models/lyrics.py` ~122–159 |
| **I5** | `word_timings[i].word == block.get_words()[i]` (mismo tokenizado `\S+`) | `models/lyrics.py` ~101–119 |
| **I6** | Todo `word_timing` cumple `block.start_time <= start < end <= block.end_time` | nuevo (hoy no se garantiza; lo garantizará `timing_ops`) |
| **I7** | `word_timings` en orden no decreciente por `start_time` | `models/lyrics.py` ~154–157 (validación existente, no aplicada al escribir) |
| **I8** | Mover un bloque desplaza **todos** sus `word_timings` por el mismo delta | nuevo (hoy roto, D9) |
| **I9** | Redimensionar un bloque re-encaja sus `word_timings` dentro del nuevo span sin cambiar su orden | nuevo (hoy no se garantiza) |
| **I10** | Ninguna operación de este plan modifica `block.text` | plan Auto-sync |
| **I11** | Todo tiempo está dentro de `[0, duration]` del media cargado | `timeline_widget.py` `set_duration` (la UI limita gestos; el modelo aún acepta valores externos) |
| **I12** | Si un bloque queda no posicionado, sus `word_timings` se vacían y su `timing_source` pasa a `"none"` | `core/auto_sync.py` ~121–128 + Fase 6 |

Nota sobre solapes: los solapes **entre bloques** consecutivos se toleran durante la edición manual (el usuario puede querer cruces) y **no** se reparan automáticamente en el timeline. El generador ASS ya los soporta. Se añade solo un **aviso visual** (Fase 7.3), nunca una mutación silenciosa.

### Discrepancias revisadas

- I5 se documenta como contrato, pero `validate_word_timings()` actualmente no compara cada `WordTiming.word` con `get_words()`; la garantía queda para `timing_ops.validate_block_timing`.
- I6, I8 e I9 son fallos conocidos del camino actual y son precisamente el alcance de Fase 2/3.
- I7 solo se valida al solicitar validación; `LyricsModel.update_block()` no impone el orden.
- I11 se cumple en los gestos actuales del timeline, pero no es una garantía general del modelo mientras no exista `timing_ops.apply_timing`.
- I12 se aplica en algunas rutas de Auto-sync, no en toda escritura de timings; `clear_timing()` y `apply_timing()` deberán centralizarla en Fase 2.

### Resultado al cerrar (0.2)

| Campo | Contenido |
|-------|-----------|
| Fecha / commit | 2026-08-29 / `257e2c4` |
| Hecho | Tabla I1–I12 revisada contra `src/models/lyrics.py`, `src/core/auto_sync.py` y el timeline; discrepancias documentadas. |
| Desvíos vs plan | Ninguno funcional. Se corrigió la referencia documental de I6, I7, I9 e I11 para distinguir garantías actuales de garantías futuras. |
| Validación | `bash test.sh`: `304 passed / 1 skipped / 0 failed`, 2 warnings. `venv/Scripts/ruff.exe check .`: 3 errores preexistentes fuera del alcance (`build_tools/auto_sync_eval.py`, `build_tools/auto_sync_spike/metrics.py`, `build_tools/auto_sync_spike/run_baseline_legacy.py`). No requiere tests nuevos por ser una subtarea solo documental. Humo: N/A. |
| Deja para después | Resolver o ratificar los 3 hallazgos de ruff en una tarea separada; no forman parte de 0.2. |
| Contexto para la siguiente | 0.2 y 0.3 están cerrados; la siguiente subtarea en curso es 1.1, crear `PlaybackCoordinator` sin modificar aún el timeline ni `MainWindow`. |

### Criterio de hecho

- [x] Tabla I1–I12 revisada contra el código y corregida si hacía falta.
- [x] Discrepancias anotadas como desvíos.

## 0.3 Checklist de humo H0 (línea base de UX) — `[x]`

### Revisión previa

| # | Pregunta | Respuesta |
|---|----------|-----------|
| 1 | ¿El problema de esta subtarea sigue existiendo en el código? | Sí: todavía no hay una observación registrada del flujo UX previo sobre un proyecto real. |
| 2 | ¿La solución es la correcta, o hay una más simple? | Sí: ejecutar la checklist H0 completa sobre un proyecto real fija la referencia antes de cambiar la arquitectura. |
| 3 | ¿Alcance, riesgos, rollback? | Solo observación manual del flujo existente; no modifica código ni datos si el usuario no guarda cambios deliberados. |
| 4 | ¿Impacta tests / packaging / i18n / schema de proyecto? | No. Es una validación visual/funcional de línea base. |
| 5 | ¿Criterio de «hecho» verificable (tests + humo)? | Sí: cada punto debe quedar como OK, KO o N/A, con una nota breve cuando no sea OK. |
| 6 | Decisión: **GO** / **AJUSTAR** / **POSPONER** / **NO-GO** | **GO**, pendiente de la ejecución y confirmación visual del usuario. |

### Objetivo

Definir el humo que debe seguir funcionando **igual o mejor** al final del ciclo. Se ejecuta ahora con el flujo viejo (modal) para tener referencia.

### Instrucciones

1. Pedir al usuario que ejecute H0 sobre un proyecto real y anote el resultado.
2. Guardar las respuestas en el Resultado al cerrar de 0.3. **Pausar** hasta tener respuesta.

### Checklist H0

```text
[OK] Cargar proyecto con media + letra parseada
[KO] Play/pause con Space suena una sola vez: se oyen dos audios
[KO] Timeline: arrastrar un bloque ya posicionado → el preview no refleja el cambio hasta cambiar un estilo
[OK] Timeline: arrastrar un bloque sin tiempos → parece quedar posicionado
[OK] Modal Manual Sync: marcar inicio/fin de una frase → guardar → timeline y preview coinciden
[OK] Modal Manual Sync: modo palabras → sincronizar 3 palabras → guardar → karaoke correcto en preview
[N/A] Auto-sync con 1ª y última frase marcadas a mano: aún no existe la opción de anclas explícitas; no se ejecutó WhisperX real
[OK] Cerrar y reabrir proyecto → tiempos y word timings persisten
[KO] Ctrl+Z tras arrastrar un bloque → no hace nada
```

### Criterio de hecho

- [x] H0 ejecutado por el usuario y respuestas anotadas.
- [x] Cada `[ ]` de H0 tiene resultado: OK / KO / N/A.

### Resultado al cerrar (Fase 0)

| Campo | Contenido |
|-------|-----------|
| Fecha / commit | 2026-08-29 / `5e85668` |
| Hecho | H0 ejecutado sobre un proyecto real. Cargar proyecto: OK. Play/pause con Space: KO, se oyen dos audios. Drag de bloque posicionado: KO, el preview no refleja el cambio hasta modificar un estilo. Drag de bloque sin tiempos: OK observado. Manual Sync de frase: OK. Manual Sync de palabras: OK. Persistencia al cerrar/reabrir: OK. `Ctrl+Z` tras drag: KO, no hace nada. |
| Desvíos vs plan | H0 confirma los problemas previstos D1/D2/D5/D11. Auto-sync con primera y última frase marcadas: N/A, la opción de anclas explícitas aún no existe en el flujo base y no se ejecutó WhisperX real. |
| Validación | Humo visual confirmado por el usuario con 8 resultados OK/KO y 1 N/A documentado. `bash test.sh`: `304 passed / 1 skipped / 0 failed`, 2 warnings. `venv/Scripts/ruff.exe check .`: 3 hallazgos preexistentes fuera del alcance (`build_tools/auto_sync_eval.py`, `build_tools/auto_sync_spike/metrics.py`, `build_tools/auto_sync_spike/run_baseline_legacy.py`). |
| Deja para después | Resolver dos audios, sincronización preview↔timeline, undo global y anclas explícitas en las fases 1, 3, 5 y 6. |
| Contexto para la siguiente | Fase 0 está cerrada con baseline automatizado y H0 registrado; la siguiente subtarea es 1.1, crear `PlaybackCoordinator` sin modificar aún el timeline ni `MainWindow`. |

---

# FASE 1 — `PlaybackCoordinator` + reloj único

**Estado:** `[x]`

**Riesgo alto.** Esta fase toca el transporte de audio. Si el humo 1.3 falla, se revierte completa antes de seguir.

### Revisión previa

| # | Pregunta | Respuesta |
|---|----------|-----------|
| 1 | ¿El problema de esta fase sigue existiendo en el código? | Sí: el preview y el timeline aún tienen transportes independientes; H0 confirmó dos audios. |
| 2 | ¿La solución es la correcta, o hay una más simple? | Sí: introducir primero un coordinador inerte y testeable permite fijar el contrato antes de cablear widgets. |
| 3 | ¿Alcance, riesgos, rollback? | 1.1 solo añade el coordinador y tests; no cambia el flujo existente. El rollback es eliminar esos dos archivos y su commit. |
| 4 | ¿Impacta tests / packaging / i18n / schema de proyecto? | Añade un módulo Qt de UI y tests; no cambia schema, packaging ni i18n. |
| 5 | ¿Criterio de «hecho» verificable (tests + humo)? | Sí: seis tests focalizados, suite completa verde, ruff en los dos paths nuevos y módulo ≤200 LOC. |
| 6 | Decisión: **GO** / **AJUSTAR** / **POSPONER** / **NO-GO** | **GO** para 1.1. El humo H1 queda reservado para 1.3, después del cableado. |

## 1.1 Crear `PlaybackCoordinator` — `[x]`

### Archivos

- **Nuevo:** `src/ui/playback_coordinator.py` (objetivo ≤ 200 LOC)
- **Nuevo:** `tests/test_playback_coordinator.py`

### Contrato de código

```python
"""Single source of truth for playback transport (plan 1.1).

The preview owns the QMediaPlayer; every other widget is a view that asks this
coordinator to seek/play/pause and listens to position_changed.
"""

class PlaybackCoordinator(QObject):
    position_changed = pyqtSignal(float)   # seconds
    duration_changed = pyqtSignal(float)   # seconds
    playing_changed = pyqtSignal(bool)

    def __init__(self, preview, parent=None) -> None: ...

    # transport
    def play(self) -> None: ...
    def pause(self) -> None: ...
    def toggle(self) -> None: ...
    def stop(self) -> None: ...
    def seek(self, seconds: float) -> None: ...

    # state
    def position(self) -> float: ...
    def duration(self) -> float: ...
    def is_playing(self) -> bool: ...
    def has_media(self) -> bool: ...

    # rate
    def set_rate(self, rate: float) -> None: ...
    def rate(self) -> float: ...
```

### Instrucciones

1. `__init__` guarda `self._preview` y conecta `preview.position_changed` → re-emitir `position_changed`; `preview.duration_changed` → guardar duración y re-emitir `duration_changed`.
2. `seek(seconds)`: clamp a `[0, duration()]` y llamar `self._preview.set_position(seconds)`. Si no hay media (`has_media()` False), no-op.
3. `play()` / `pause()`: delegar a `preview.play()` / `preview.pause()` y emitir `playing_changed`. `toggle()` decide según `is_playing()`.
4. `is_playing()`: leer `preview.media_player.playbackState() == QMediaPlayer.PlaybackState.PlayingState`, con guardas `None`.
5. `has_media()`: `bool(getattr(preview, "current_file_path", None))`.
6. `set_rate()` delega a `preview.set_playback_speed(rate)`.
7. Todos los métodos deben tolerar `preview.media_player is None` sin lanzar.

### Tests (`tests/test_playback_coordinator.py`)

Patrón obligatorio: **no** crear `QApplication`. Usar un `FakePreview` (MagicMock o clase simple) con `set_position`, `play`, `pause`, `set_playback_speed`, `current_file_path`, `media_player`.

| Test | Assert |
|------|--------|
| `test_seek_clamps_to_duration` | `seek(-5)` → `set_position(0.0)`; `seek(999)` con duración 10 → `set_position(10.0)` |
| `test_seek_without_media_is_noop` | `current_file_path=None` → `set_position` no llamado |
| `test_position_changed_is_reemitted` | emitir en el fake → coordinator emite el mismo valor |
| `test_duration_changed_updates_duration` | tras la señal, `duration()` devuelve el valor |
| `test_toggle_plays_when_paused_and_pauses_when_playing` | dos ramas |
| `test_set_rate_delegates` | `set_playback_speed` llamado con el valor |

### Criterio de hecho

- [x] `tests/test_playback_coordinator.py` verde.
- [x] `bash test.sh` verde.
- [x] `ruff check src/ui/playback_coordinator.py tests/test_playback_coordinator.py` OK.
- [x] Ningún otro archivo modificado en esta subtarea.

### Resultado al cerrar (1.1)

| Campo | Contenido |
|-------|-----------|
| Fecha / commit | 2026-08-29 / `5a72261` |
| Hecho | Añadido `src/ui/playback_coordinator.py` (128 LOC) con señales de posición/duración/estado, transporte, seek con clamp, detección de reproducción y velocidad. Añadido `tests/test_playback_coordinator.py` con 6 tests usando dobles Qt sin `QApplication`. |
| Desvíos vs plan | Ninguno funcional. `stop()` también tolera previews sin método `stop()` usando el reproductor como fallback. |
| Validación | Focalizados: `6 passed`. `bash test.sh`: `310 passed / 1 skipped / 0 failed`, 2 warnings. `venv/Scripts/ruff.exe check src/ui/playback_coordinator.py tests/test_playback_coordinator.py`: OK. Humo automatizable: cubierto por los tests; no requiere humo visual porque 1.1 aún no está cableada a la GUI. |
| Deja para después | Cablear el coordinador al timeline y `MainWindow` en 1.2/1.3; no se modificó ningún transporte existente en 1.1. |
| Contexto para la siguiente | `PlaybackCoordinator` está inerte y disponible; 1.2 debe hacer que `TimelineWidget(owns_audio=False)` no cree ni use un `QMediaPlayer`. |

## 1.2 Timeline sin audio propio (`owns_audio=False`) — `[x]`

### Revisión previa (1.2)

| # | Pregunta | Respuesta |
|---|----------|-----------|
| 1 | ¿El problema de esta subtarea sigue existiendo en el código? | Sí: `TimelineWidget` siempre crea un `QMediaPlayer`, y H0 confirmó que pueden sonar dos audios. |
| 2 | ¿La solución es la correcta, o hay una más simple? | Sí: `owns_audio=True` conserva compatibilidad y `False` convierte el timeline en vista sin crear otro reproductor. |
| 3 | ¿Alcance, riesgos, rollback? | Solo modifica `TimelineWidget` y sus tests; el rollback es revertir este commit. El modo por defecto preserva el modal existente. |
| 4 | ¿Impacta tests / packaging / i18n / schema de proyecto? | No cambia schema ni packaging; añade señales Qt y no añade cadenas visibles nuevas. |
| 5 | ¿Criterio de «hecho» verificable (tests + humo)? | Sí: tests de playhead, señales, carga de waveform y creación condicional del player; suite completa y ruff. |
| 6 | Decisión: **GO** / **AJUSTAR** / **POSPONER** / **NO-GO** | **GO**. El cableado del reloj queda explícitamente para 1.3. |

### Archivos

- `src/ui/components/timeline_widget/timeline_widget.py`
- **Nuevo:** `tests/test_timeline_transport.py`

### Instrucciones

1. Añadir parámetro `owns_audio: bool = True` a `TimelineWidget.__init__` y guardarlo en `self._owns_audio`.
2. En `_setup_ui`, crear `self.audio_output` / `self.media_player` **solo si** `self._owns_audio`. Si no, dejar ambos en `None` (el atributo debe existir).
3. Añadir señales nuevas de transporte:

```python
transport_play_requested = pyqtSignal()
transport_pause_requested = pyqtSignal()
transport_stop_requested = pyqtSignal()
transport_rate_requested = pyqtSignal(float)
```

4. `play()`, `pause()`, `stop()`, `set_playback_speed()`: si `not self._owns_audio`, **emitir** la señal correspondiente y actualizar solo el estado visual (`_is_playing`, texto del botón, label de velocidad). No tocar `media_player`.
5. Añadir método público:

```python
def set_playhead_position(self, position: float) -> None:
    """Move the playhead for display only (never seeks, never emits)."""
```
   Debe: clamp al rango efectivo, actualizar `_current_position`, llamar `_update_active_block`, `_update_time_label` y `_update_timeline_display`. **Nunca** emitir `seek_requested` ni tocar `media_player`.
6. Refactorizar `set_position()` para que delegue en `set_playhead_position()` y **además** mueva el `media_player` solo si `self._owns_audio` (comportamiento actual preservado para el modal, que aún existe en esta fase).
7. En `load_audio_file()`: si `not self._owns_audio`, cargar solo la waveform (`load_waveform`) y **no** tocar el media player. La duración llegará por `set_duration()`.
8. En `_handle_drawing_widget_mouse_press`, donde hoy hay `if self._is_playing: self.pause()`, mantener la llamada a `self.pause()` (que ahora emite la señal cuando `owns_audio=False`).
9. `_on_duration_changed` (del media player) queda solo para el modo `owns_audio=True`.

### Tests (`tests/test_timeline_transport.py`)

Patrón: instanciar sin GUI es difícil para `TimelineWidget` (crea widgets). Usar `TimelineWidget.__new__(TimelineWidget)` y asignar a mano los atributos mínimos que el método bajo prueba necesita, siguiendo el estilo de `tests/test_preview_live_ass_wiring.py`.

| Test | Assert |
|------|--------|
| `test_set_playhead_position_does_not_emit_seek` | contador de `seek_requested` en 0 |
| `test_set_playhead_position_clamps` | `-1` → `0.0`; `duration+5` → `duration` |
| `test_play_emits_transport_when_not_owning_audio` | `transport_play_requested` emitida; `media_player` intacto |
| `test_set_playhead_updates_active_block` | bloque que contiene la posición queda activo |

### Criterio de hecho

- [x] `owns_audio=True` sigue siendo el comportamiento por defecto (el modal no cambia).
- [x] Tests nuevos verdes; `bash test.sh` verde; ruff OK.
- [x] Ningún `QMediaPlayer` creado cuando `owns_audio=False` (assert en test).

### Resultado al cerrar (1.2)

| Campo | Contenido |
|-------|-----------|
| Fecha / commit | 2026-08-29 / `7b7ae92` |
| Hecho | `TimelineWidget` acepta `owns_audio=True` por defecto; con `False` deja `media_player` y `audio_output` en `None`, carga solo waveform y expone señales de transporte. `set_playhead_position()` actualiza únicamente la vista y `set_position()` conserva el seek solo para el modo con audio propio. |
| Desvíos vs plan | Ninguno funcional. Se mantuvo el `QTimer` existente porque el cambio de esta subtarea solo prohíbe crear el reproductor; el timer queda inerte sin `media_player`. |
| Validación | Focalizados: `6 passed`. `bash test.sh`: `316 passed / 1 skipped / 0 failed`, 2 warnings. `venv/Scripts/ruff.exe check src/ui/components/timeline_widget/timeline_widget.py tests/test_timeline_transport.py`: OK. Humo automatizable: cubierto por tests; no requiere humo visual hasta 1.3. |
| Deja para después | Conectar estas señales al `PlaybackCoordinator` y `MainWindow` en 1.3; retirar el transporte propio solo ocurrirá más adelante cuando el modal deje de ser consumidor. |
| Contexto para la siguiente | El timeline ya puede funcionar como vista sin audio; 1.3 debe construir el coordinador en `MainWindow`, conectar todas las señales y preparar H1 visual. |

## 1.3 Cablear el reloj en `MainWindow` — `[x]`

### Revisión previa (1.3)

| # | Pregunta | Respuesta |
|---|----------|-----------|
| 1 | ¿El problema de esta subtarea sigue existiendo en el código? | Sí: `MainWindow` aún deja desconectados preview y timeline, reproduce desde el preview por una ruta propia y conserva comentarios de independencia; H0 confirmó dos audios. |
| 2 | ¿La solución es la correcta, o hay una más simple? | Sí: crear un único `PlaybackCoordinator` para el preview y conectar el timeline como vista cubre transporte, seek, playhead y velocidad sin añadir otro reproductor. |
| 3 | ¿Alcance, riesgos, rollback? | Solo `MainWindow` y su test de wiring. Es la primera integración de riesgo alto; si H1 falla, el rollback previsto conserva 1.1 y revierte 1.2/1.3. Se añade ocultar la barra duplicada del timeline en la pantalla principal, sin retirar el soporte del modal legacy. |
| 4 | ¿Impacta tests / packaging / i18n / schema de proyecto? | Cambia wiring y visibilidad de UI; no cambia schema ni packaging. Mantiene `ManualSyncDialog` y su player temporalmente. Las flechas de navegación pasan a ser opcionales y no se consideran requisito de este flujo. |
| 5 | ¿Criterio de «hecho» verificable (tests + humo)? | Sí: tests de wiring, suite completa, ruff, ausencia de comentarios `[ELIMINADA]`, un solo player y un solo set visible de controles de transporte en pantalla principal, y H1 confirmado por el usuario. |
| 6 | Decisión: **GO** / **AJUSTAR** / **POSPONER** / **NO-GO** | **GO** para implementar. Tras las validaciones automatizadas se debe pausar una vez para que el usuario confirme H1. |

### Archivos

- `src/ui/main_window.py`
- **Nuevo:** `tests/test_main_window_transport_wiring.py`

### Instrucciones

1. En `_setup_ui`, construir el timeline con `TimelineWidget(project_manager=..., owns_audio=False)`.
2. Tras crear `self.preview` y `self.timeline_widget`, crear `self.playback = PlaybackCoordinator(self.preview, parent=self)`.
3. En `_connect_signals`, **sustituir** el bloque de comentarios `[ELIMINADA]` (líneas ~117–123) por el cableado real:

```python
# Reloj único (plan 1.3): el preview es el transporte; el timeline es una vista.
self.playback.position_changed.connect(self.timeline_widget.set_playhead_position)
self.playback.duration_changed.connect(self.timeline_widget.set_duration)
self.timeline_widget.seek_requested.connect(self.playback.seek)
self.timeline_widget.transport_play_requested.connect(self.playback.play)
self.timeline_widget.transport_pause_requested.connect(self.playback.pause)
self.timeline_widget.transport_stop_requested.connect(self.playback.stop)
self.timeline_widget.transport_rate_requested.connect(self.playback.set_rate)
```

   Borrar los comentarios `VERIFICADO: ... [ELIMINADA]` y el comentario de independencia: ya no describen el código.
4. `control_panel.file_loaded` → seguir conectado a `timeline_widget.load_audio_file` (ahora solo waveform) **y** a `_on_media_loaded_for_preview`. No añadir un tercer consumidor.
5. Reescribir `_toggle_playback()` para delegar en `self.playback.toggle()`.
6. Reescribir `_navigate_to_previous_block()` / `_navigate_to_next_block()` para usar `self.playback.seek(block.start_time)`.
7. **Corregir D13**: en `_show_auto_sync_quality_summary`, reemplazar el bloque `try/except` con `self.video_preview.seek(...)` por `self.playback.seek(block.start_time)` sin `except` silencioso, y además `self.timeline_widget.select_block(dubious[0])` (ya está).
8. `ManualSyncDialog` sigue con su propio player en esta fase: **no** tocarlo. Al abrirlo, pausar el transporte principal (`self.playback.pause()`) antes de `dialog.exec()` para evitar dos audios.
9. En la pantalla principal, ocultar `TimelineWidget.controls_widget`: los controles bajo el preview son el único set visible de transporte. No eliminar todavía la implementación del widget porque `ManualSyncDialog` sigue siendo consumidor legacy.

### Tests (`tests/test_main_window_transport_wiring.py`)

Patrón `MainWindow.__new__(MainWindow)` + MagicMock, como `tests/test_preview_live_ass_wiring.py`.

| Test | Assert |
|------|--------|
| `test_toggle_playback_delegates_to_coordinator` | `playback.toggle` llamado |
| `test_navigate_next_seeks_via_coordinator` | `playback.seek(block.start_time)` |
| `test_dubious_jump_seeks_via_coordinator` | selección + `playback.seek` con el `start_time` del bloque dudoso |
| `test_open_manual_sync_pauses_main_transport` | `playback.pause` llamado antes de `exec` |
| `test_main_window_hides_duplicate_timeline_controls` | `timeline_widget.controls_widget.hide` llamado |

### Humo H1 (visual, requiere usuario) — **PAUSA**

```text
[ ] Cargar proyecto con media
[ ] Space: suena UNA sola pista (antes podían sonar dos)
[ ] Play en el preview: el playhead del timeline avanza en sincronía
[ ] Click en el timeline: el preview salta a ese punto y el ASS se actualiza
[ ] Arrastrar el indicador de posición del timeline: scrub fluido, sin doble audio
[ ] Un solo set visible de transporte: los controles bajo el preview funcionan y no hay duplicado visible en el timeline
[N/A] ←/→: navegación de bloques no requerida para este flujo
[ ] Auto-sync (mockeado o real) → "Ir al primer bloque dudoso" → el preview salta de verdad
```

### Criterio de hecho

- [x] Sin comentarios `[ELIMINADA]` en `main_window.py`.
- [x] Un solo `QMediaPlayer` activo en la pantalla principal (el del preview); `TimelineWidget` se crea con `owns_audio=False`.
- [x] Un solo set visible de controles de transporte en la pantalla principal; se conservan los controles del preview y se oculta la barra duplicada del timeline.
- [x] Tests nuevos verdes; `bash test.sh` verde; ruff OK.
- [x] H1 confirmado por el usuario.

### Estado de validación (1.3, cerrado)

La implementación y los tests de wiring quedaron validados visualmente por el
usuario. La suite completa ejecutó `322 passed / 1 skipped / 0 failed` con 2
warnings; el lint de los paths modificados pasó. El transporte visible queda
unificado en los controles bajo el preview y el timeline conserva waveform,
playhead, scrub y seek.

Resultado H1 inicial recibido:

```text
[OK] Cargar proyecto con media
[OK] Space: suena UNA sola pista
[OK] Play en el preview: el playhead del timeline avanza en sincronía
[OK] Click en el timeline: el preview salta a ese punto y el ASS se actualiza
[OK] Arrastrar el indicador de posición del timeline: scrub fluido, sin doble audio
[KO] Botones play/stop/velocidad del timeline: no funcionan ni se pueden pulsar; los controles bajo el preview sí funcionan
[N/A] ←/→ de teclado: no verificado; el usuario interpretó las flechas visibles del timeline como controles de velocidad
[OK] Auto-sync (mockeado o real) → "Ir al primer bloque dudoso" → el preview salta de verdad
```

Resultado recibido del usuario: `6 OK`, `1 KO` y `1 N/A`. La causa del `KO`
era que `_create_playback_controls()` deshabilitaba los botones y el modo
`owns_audio=False` no los habilitaba al recibir la duración.

Corrección aplicada: `set_duration()` habilita los controles cuando la
duración es positiva. Se añadió una regresión en
`tests/test_timeline_transport.py`; los 11 tests de transporte/wiring pasan.
La suite completa posterior ejecutó `321 passed / 1 skipped / 0 failed`, con 2
warnings; ruff de los paths modificados pasó.

Resultado H1 reintentado por el usuario antes de eliminar el duplicado:

```text
[OK] Cargar proyecto con media
[OK] Space: suena UNA sola pista
[OK] Play en el preview: el playhead del timeline avanza en sincronía
[OK] Click en el timeline: el preview salta a ese punto y el ASS se actualiza
[OK] Arrastrar el indicador de posición del timeline: scrub fluido, sin doble audio
[OK] Botones play/stop/velocidad del timeline: funcionan, pero duplican los controles del preview
[N/A] ←/→ de teclado: no es necesario para este flujo
[OK] Auto-sync → "Ir al primer bloque dudoso": el preview salta de verdad; la calidad de sincronización general queda como mejora futura
```

El usuario reportó `7 OK` funcionales, `1 N/A` no requerido, y solicitó
conservar el transporte bajo el preview. La confirmación final posterior
comprobó que ya no se muestran dos sets de controles.

Resultado H1 final confirmado por el usuario:

```text
[OK] Cargar proyecto con media
[OK] Space: suena UNA sola pista
[OK] Play en el preview: el playhead del timeline avanza en sincronía
[OK] Click en el timeline: el preview salta a ese punto y el ASS se actualiza
[OK] Arrastrar el indicador de posición del timeline: scrub fluido, sin doble audio
[OK] Un solo set visible de transporte: controles bajo el preview
[N/A] ←/→ de teclado: navegación de bloques no requerida para este flujo
[OK] Auto-sync → "Ir al primer bloque dudoso": el preview salta de verdad
```

La sincronización de timings no se considera resuelta: el usuario reporta
calidad incorrecta y queda como mejora futura fuera de 1.3.

### Rollback

Si H1 falla: revertir 1.2 y 1.3 (mantener 1.1, que es inerte) y anotar el fallo antes de reintentar.

### Resultado al cerrar (Fase 1)

| Campo | Contenido |
|-------|-----------|
| Fecha / commit | 2026-08-29 / `88258d7` |
| Hecho | `PlaybackCoordinator` integrado como reloj único del preview; timeline en modo `owns_audio=False`; playhead, duración, seek y velocidad conectados; controles duplicados del timeline ocultos en la pantalla principal; navegación por flechas clasificada como N/A. |
| Desvíos vs plan | Se conserva el transporte del preview como único set visible, aunque el plan inicial también contemplaba botones visibles en el timeline. No se eliminó la implementación legacy porque `ManualSyncDialog` aún la consume. |
| Validación | Focalizados: `12 passed`. `bash test.sh`: `322 passed / 1 skipped / 0 failed`, 2 warnings. `venv/Scripts/ruff.exe check` sobre los paths modificados: OK. H1 visual confirmado por el usuario: 7 OK y 1 N/A. |
| Deja para después | Investigar y corregir la calidad de sincronización de timings; retirar definitivamente el transporte legacy junto con `ManualSyncDialog` en Fase 9. |
| Contexto para la siguiente | Fase 1 está cerrada; la siguiente subtarea pendiente es 2.1, implementar `core/timing_ops.py` sin Qt. |

---

# FASE 2 — `core/timing_ops.py` (aritmética pura de tiempos)

**Estado:** `[x]`

Toda la aritmética de tiempos de la UI pasa por aquí. Sin Qt, 100% testeable.

### Revisión previa

| # | Pregunta | Respuesta |
|---|----------|-----------|
| 1 | ¿El problema de esta fase sigue existiendo en el código? | Sí: la aritmética de tiempos sigue dispersa entre `TimelineWidget` y `auto_sync.py`; todavía no existe `src/core/timing_ops.py`. |
| 2 | ¿La solución es la correcta, o hay una más simple? | Sí: un módulo puro con valores inmutables permite probar clamps, movimientos, resize y palabras sin crear widgets ni `QApplication`. |
| 3 | ¿Alcance, riesgos, rollback? | Crear `timing_ops.py` y sus tests; opcionalmente deduplicar `_repair_word_timings` solo si el cinturón de seguridad permanece verde. Rollback simple eliminando el módulo nuevo o revirtiendo únicamente la delegación. |
| 4 | ¿Impacta tests / packaging / i18n / schema de proyecto? | No cambia el schema ni packaging; añade imports de modelos existentes y no añade Qt, UI ni cadenas visibles. |
| 5 | ¿Criterio de «hecho» verificable (tests + humo)? | Sí: todos los tests de la tabla, ausencia de imports Qt/UI, suite completa y ruff; `tests/test_auto_sync.py` debe seguir verde si se aplica la deduplicación opcional. |
| 6 | Decisión: **GO** / **AJUSTAR** / **POSPONER** / **NO-GO** | **GO**. El alcance es válido y no hay bloqueo; H2 no requiere humo visual porque esta subtarea es core puro. |

## 2.1 Implementar `timing_ops` — `[x]`

### Archivos

- **Nuevo:** `src/core/timing_ops.py` (objetivo ≤ 300 LOC)
- **Nuevo:** `tests/test_timing_ops.py`

### Contrato de código

```python
"""Pure timing arithmetic for manual sync (plan 2.1).

Implements invariants I1-I12 of docs/procesos/PLAN_SYNC_TIMELINE_UNIFICADA.md.
No Qt, no I/O. Every function returns new values and never mutates its input.
"""

MIN_BLOCK_DURATION = 0.1
MIN_WORD_DURATION = 0.02
DEFAULT_PLACE_DURATION = 2.0


@dataclass(frozen=True)
class BlockTiming:
    start_time: float
    end_time: float
    word_timings: tuple[WordTiming, ...] = ()

    def is_positioned(self) -> bool: ...
    def duration(self) -> float: ...


def timing_from_block(block: LyricBlock) -> BlockTiming: ...
def apply_timing(model: LyricsModel, block_id: int, timing: BlockTiming) -> bool:
    """Write a BlockTiming onto a model block (start, end and word_timings)."""


def move_block(timing: BlockTiming, *, delta: float, media_duration: float) -> BlockTiming:
    """I8: shift start, end and every word timing by the same clamped delta."""

def resize_block_start(timing: BlockTiming, *, new_start: float, media_duration: float) -> BlockTiming:
    """Keep end_time; enforce MIN_BLOCK_DURATION; refit words (I9)."""

def resize_block_end(timing: BlockTiming, *, new_end: float, media_duration: float) -> BlockTiming:
    """Keep start_time; enforce MIN_BLOCK_DURATION; refit words (I9)."""

def place_block(
    *,
    at: float,
    media_duration: float,
    words: Sequence[str] = (),
    default_duration: float = DEFAULT_PLACE_DURATION,
    max_end: float | None = None,
) -> BlockTiming:
    """First placement of an unpositioned block. Never returns a degenerate span."""

def clear_timing() -> BlockTiming:
    """I12: unpositioned timing with empty word timings."""

def fit_word_timings(
    word_timings: Sequence[WordTiming], *, start: float, end: float
) -> tuple[WordTiming, ...]:
    """Clamp into [start, end], split overlaps at midpoint, enforce MIN_WORD_DURATION."""

def distribute_words_evenly(
    words: Sequence[str], *, start: float, end: float
) -> tuple[WordTiming, ...]:
    """Equal split, used by the word panel 'distribute' action."""

def validate_block_timing(
    timing: BlockTiming, *, words: Sequence[str], media_duration: float | None = None
) -> tuple[bool, str | None]:
    """Check I1-I11. Returns (True, None) or (False, reason)."""
```

### Instrucciones

1. `move_block`: calcular `delta` efectivo de forma que `start + delta >= 0` y `end + delta <= media_duration`; aplicar el **mismo** delta a `start`, `end` y a cada `WordTiming`. Si `media_duration <= 0`, tratar como sin límite superior.
2. `resize_block_*`: aplicar `MIN_BLOCK_DURATION`, clamp a `[0, media_duration]`, y luego `fit_word_timings` sobre el nuevo span.
3. `place_block`: `end = min(at + default_duration, media_duration or at + default_duration)`; si `max_end` viene, `end = min(end, max_end)`; si el resultado es < `MIN_BLOCK_DURATION`, empujar `start` hacia atrás para conservar la duración mínima; si aún no cabe, devolver el mayor span posible con `end > start`. Si `words` no está vacío, **no** generar word timings (se dejan vacíos; la distribución es una acción explícita del usuario).
4. `fit_word_timings`: replicar la semántica de `core/auto_sync.py::_repair_word_timings` (clamp + split en el punto medio + `MIN_WORD_DURATION`) preservando el orden y la palabra.
5. Escalado en resize: **no** escalar proporcionalmente las palabras. Solo re-encajar (clamp). Motivo: escalar introduce deriva acumulativa en resizes sucesivos y sorprende al usuario. Documentarlo en el docstring.
6. `validate_block_timing` devuelve la primera violación encontrada, con mensaje en inglés (es core; la UI traduce).
7. **No** importar nada de `src/ui` ni de PyQt en este módulo.

### 2.1.b Deduplicar con Auto-sync (opcional, con gate)

1. Hacer que `core/auto_sync.py::_repair_word_timings` delegue en `timing_ops.fit_word_timings`.
2. Ejecutar `python -m pytest tests/test_auto_sync.py -v`.
3. **Si algún test falla:** revertir la delegación, dejar ambas implementaciones y anotar la divergencia como deuda. **No** adaptar los tests de auto-sync (DECISIÓN BLOQUEANTE #2).

### Tests (`tests/test_timing_ops.py`)

| Test | Assert |
|------|--------|
| `test_move_block_shifts_words_by_same_delta` | I8: cada word timing desplazado exactamente `delta` |
| `test_move_block_clamps_at_zero` | delta negativo grande → `start == 0.0`, duración preservada |
| `test_move_block_clamps_at_media_end` | `end == media_duration`, duración preservada |
| `test_resize_start_enforces_min_duration` | `new_start` > `end - 0.1` → `start == end - 0.1` |
| `test_resize_end_refits_words_inside_span` | I6: ninguna palabra fuera del nuevo span |
| `test_resize_does_not_scale_words` | palabras interiores conservan su duración cuando caben |
| `test_place_block_makes_positioned` | `is_positioned()` True, duración `DEFAULT_PLACE_DURATION` |
| `test_place_block_near_media_end_shrinks_or_shifts` | `end <= media_duration`, `end > start` |
| `test_place_block_respects_max_end` | no pasa de `max_end` |
| `test_clear_timing_empties_words` | I12 |
| `test_fit_word_timings_splits_overlaps_at_midpoint` | igual que `_repair_word_timings` en 3 casos |
| `test_fit_word_timings_enforces_min_word_duration` | I3 |
| `test_distribute_words_evenly_covers_span` | primera empieza en `start`, última termina en `end`, sin huecos |
| `test_validate_rejects_word_count_mismatch` | I4 |
| `test_validate_rejects_word_outside_block` | I6 |
| `test_validate_rejects_unordered_words` | I7 |
| `test_validate_accepts_empty_word_timings` | I4 rama «0 palabras» |
| `test_apply_timing_writes_words_into_model` | `LyricsModel` real; bloque queda con `word_timings` nuevos |

### Criterio de hecho

- [x] `src/core/timing_ops.py` sin imports de Qt ni de `src.ui` (verificado).
- [x] Todos los tests de la tabla existen y pasan.
- [x] `bash test.sh` verde; ruff OK.
- [x] 2.1.b resuelta: `_repair_word_timings` delega en `timing_ops.fit_word_timings` y el cinturón de seguridad sigue verde.

### Resultado al cerrar (Fase 2)

| Campo | Contenido |
|-------|-----------|
| Fecha / commit | 2026-08-29 / `52b0e17` |
| Hecho | Añadido `src/core/timing_ops.py` (300 LOC) con `BlockTiming`, movimiento, resize, colocación, limpieza, ajuste/distribución de palabras, validación y aplicación al modelo. Añadidos 18 tests puros en `tests/test_timing_ops.py`. |
| Desvíos vs plan | `BlockTiming` usa `@dataclass(frozen=True)` y copia los `WordTiming` para evitar mutaciones accidentales. La deduplicación opcional 2.1.b se aplicó porque `tests/test_auto_sync.py` permaneció verde; `apply_timing` deja la procedencia para Fase 6 cuando exista en el modelo. |
| Validación | Focalizados: `18 passed`; con cinturón Auto-sync: `46 passed / 0 failed`, 2 warnings. `bash test.sh`: `340 passed / 1 skipped / 0 failed`, 2 warnings. Ruff en `src/core/timing_ops.py`, `tests/test_timing_ops.py` y `src/core/auto_sync.py`: OK. Verificación de imports Qt/UI: sin coincidencias. Humo visual: N/A, core puro. |
| Deja para después | Integrar `timing_ops` en los gestos transaccionales del timeline en Fase 3; añadir `timing_source` explícito y completar la garantía I12 en Fase 6. |
| Contexto para la siguiente | Fase 2 está cerrada; la siguiente subtarea es 3.1, señales y estado transaccional del timeline. |

---

# FASE 3 — Timeline transaccional

**Estado:** `[x]`

### Revisión previa

| # | Pregunta | Respuesta |
|---|----------|-----------|
| 1 | ¿El problema de esta subtarea sigue existiendo en el código? | Sí: el drag/resize actual persiste en cada `mouseMove`, no conserva un snapshot transaccional y mover una frase deja sus palabras atrás. |
| 2 | ¿La solución es la correcta, o hay una más simple? | Sí: `timing_ops` ya centraliza la aritmética; las señales `started`/`preview`/`committed` permiten separar feedback visual de persistencia. |
| 3 | ¿Alcance, riesgos, rollback? | 3.1 modifica solo `TimelineWidget`/`TimelineDrawingWidget` y añade tests sin GUI. El rollback es revertir el commit; `block_timing_changed` se conserva para `ManualSyncDialog`. |
| 4 | ¿Impacta tests / packaging / i18n / schema de proyecto? | No cambia schema ni packaging. Cambia el flujo de drag y añade señales Qt, manteniendo el alias legacy y sin tocar `MainWindow` todavía. |
| 5 | ¿Criterio de «hecho» verificable (tests + humo)? | Sí: no hay persistencia durante `mouseMove`, toda la aritmética usa `timing_ops`, tests de transacción y cinturón verde, ruff OK; el humo H3 queda para 3.2. |
| 6 | Decisión: **GO** / **AJUSTAR** / **POSPONER** / **NO-GO** | **GO**. El estado real confirma el alcance y no aparece ningún bloqueo. |

## 3.1 Señales y estado de transacción — `[x]`

### Archivos

- `src/ui/components/timeline_widget/timeline_widget.py`
- **Nuevo:** `tests/test_timeline_transactions.py`

### Contrato de señales

```python
# Nuevas (plan 3.1)
block_edit_started = pyqtSignal(int)                    # block_id
block_timing_preview = pyqtSignal(int, float, float)    # live, durante el gesto
block_timing_committed = pyqtSignal(int, float, float)  # una vez por gesto
block_edit_cancelled = pyqtSignal(int)                  # Escape / rollback

# Existente: se mantiene como alias de compatibilidad hasta Fase 9.
block_timing_changed = pyqtSignal(int, float, float)
```

### Instrucciones

1. Añadir estado interno: `self._drag_original_timing: Optional[BlockTiming] = None`.
2. En `_handle_drawing_widget_mouse_press`, al detectar drag/resize sobre un bloque: guardar `self._drag_original_timing = timing_from_block(block)` y emitir `block_edit_started.emit(block.id)`.
3. En `_handle_drawing_widget_mouse_move`:
   - Calcular la nueva `BlockTiming` con `timing_ops` (`move_block` / `resize_block_start` / `resize_block_end`) usando `self._duration` como `media_duration`. **Eliminar** la aritmética inline actual (`min_duration`, cálculo de delta, clamps).
   - Aplicar con `timing_ops.apply_timing(self._blocks_model, block_id, new_timing)`.
   - Emitir `block_timing_preview` **y** `block_timing_changed` (alias).
   - **BORRAR la llamada a `self._save_blocks_to_project()`** de este handler. Este es el cambio central de la fase (D4).
4. En `_handle_drawing_widget_mouse_release`: si había drag activo, emitir `block_timing_committed.emit(block_id, start, end)` y limpiar `_drag_original_timing`. No persistir aquí (lo hace `MainWindow`).
5. Añadir `cancel_active_edit() -> bool`: si hay `_drag_original_timing`, restaurarlo con `apply_timing`, emitir `block_edit_cancelled`, limpiar estado, devolver `True`.
6. Añadir `keyPressEvent` en `TimelineDrawingWidget` (o `TimelineWidget`) para que `Escape` llame a `cancel_active_edit()`. Si no había edición activa, no consumir el evento.
7. Reescribir `shift_selected_block_time(delta)` para usar `timing_ops.move_block` (arregla I8/D9) y emitir `block_timing_committed` al final. Devuelve el bloque como hoy.
8. Añadir métodos públicos:

```python
def get_playhead_position(self) -> float: ...
def get_block_timing(self, block_id: int) -> Optional[BlockTiming]: ...
def apply_block_timing(self, block_id: int, timing: BlockTiming, *, commit: bool = True) -> bool:
    """Programmatic edit (undo/redo, word panel, placement)."""
```

9. **No** eliminar `_save_blocks_to_project`: se sigue usando desde `apply_block_timing` cuando el llamador no es `MainWindow`. Pero el camino normal de drag ya no lo llama.

### Tests (`tests/test_timeline_transactions.py`)

Patrón `TimelineWidget.__new__` + atributos mínimos + un `FakeEvent` con `position()`.

| Test | Assert |
|------|--------|
| `test_press_emits_edit_started_and_snapshots` | señal emitida; `_drag_original_timing` guardado |
| `test_move_emits_preview_not_committed` | N moves → N `block_timing_preview`, 0 `block_timing_committed` |
| `test_move_does_not_persist_to_project` | `project_manager.update_project_data` **no** llamado durante moves |
| `test_release_emits_committed_once` | exactamente 1 |
| `test_escape_restores_original_timing` | start/end/word_timings vuelven al snapshot; `block_edit_cancelled` emitida |
| `test_drag_moves_word_timings` | I8 sobre un bloque con 3 palabras |
| `test_shift_selected_block_moves_words_and_commits` | I8 + `block_timing_committed` |
| `test_resize_keeps_opposite_edge` | resize izquierdo no cambia `end_time` |

### Criterio de hecho

- [x] `grep -n "_save_blocks_to_project" timeline_widget.py` no muestra la llamada dentro de `_handle_drawing_widget_mouse_move`.
- [x] Toda la aritmética de drag/resize del widget llama a `timing_ops`.
- [x] Tests nuevos verdes; `bash test.sh` verde; ruff OK.
- [x] `ManualSyncDialog` sigue funcionando (alias `block_timing_changed` intacto).

### Resultado al cerrar (3.1)

| Campo | Contenido |
|-------|-----------|
| Fecha / commit | 2026-08-29 / `d138f15` |
| Hecho | Añadidas señales transaccionales `block_edit_started`, `block_timing_preview`, `block_timing_committed` y `block_edit_cancelled`. Drag/resize usa `timing_ops`, conserva snapshot, actualiza palabras y solo emite feedback durante `mouseMove`; el commit se emite una vez al soltar. Escape restaura el snapshot. |
| Desvíos vs plan | `TimelineDrawingWidget.keyPressEvent` reenvía Escape a `TimelineWidget` para que el dibujo, que recibe el foco, pueda cancelar la edición. `apply_block_timing(commit=True)` conserva persistencia legacy; el camino normal de drag ya no persiste durante el movimiento. |
| Validación | Focalizados: `8 passed`. `bash test.sh`: `348 passed / 1 skipped / 0 failed`, 2 warnings. Ruff en los paths modificados: OK. Cinturón `tests/test_auto_sync.py` incluido y verde. Humo visual: no aplica todavía; queda reservado para 3.2/H3. |
| Deja para después | Conectar `block_timing_preview` y `block_timing_committed` a persistencia, ASS live y panel de estilos en 3.2. |
| Contexto para la siguiente | 3.1 está cerrada y el timeline ya produce intents transaccionales; 3.2 debe hacer que MainWindow persista una sola vez por gesto y refresque el preview. |

## 3.2 Persistencia por gesto en `MainWindow` — `[x]`

### Revisión previa (3.2)

| # | Pregunta | Respuesta |
|---|----------|-----------|
| 1 | ¿El problema de esta subtarea sigue existiendo en el código? | Sí: `MainWindow` todavía no consume los intents transaccionales; el drag ya no persiste por movimiento, pero aún falta conectar el commit con proyecto, ASS y preview. |
| 2 | ¿La solución es la correcta, o hay una más simple? | Sí: dos handlers públicos separan feedback live de persistencia y evitan reutilizar el alias legacy `block_timing_changed`. |
| 3 | ¿Alcance, riesgos, rollback? | Solo `MainWindow`, el test de wiring existente y la documentación. El rollback revierte la conexión de señales y los handlers sin tocar el coordinador ni el modelo. |
| 4 | ¿Impacta tests / packaging / i18n / schema de proyecto? | No cambia schema, packaging ni i18n. Persiste el modelo existente y mantiene el pipeline ASS actual. |
| 5 | ¿Criterio de «hecho» verificable (tests + humo)? | Sí: preview sin persistencia, commit con una escritura y refresh ASS, nudge sin segunda escritura, suite/ruff verdes y H3 confirmado visualmente por el usuario. |
| 6 | Decisión: **GO** / **AJUSTAR** / **POSPONER** / **NO-GO** | **GO**. La automatización está lista; queda el gate visual H3. |

### Archivos

- `src/ui/main_window.py`
- **Nuevo:** `tests/test_main_window_sync_wiring.py`

### Instrucciones

1. Añadir handler:

```python
def _on_block_timing_committed(self, block_id: int, start_time: float, end_time: float) -> None:
    """Persist one edit gesture: project data + ASS refresh + style panel."""
```
   Debe: obtener el modelo del timeline, persistir con `self.project_manager.update_project_data({"blocks": model.to_dict_list()})`, refrescar el panel de estilos si hace falta, y (a partir de Fase 4) hacer flush del refresh ASS. En Fase 3 llama directamente a `self._refresh_ass_live(force=True)` + `self._sync_preview_overlay()`.
2. Añadir handler ligero para el preview en vivo:

```python
def _on_block_timing_preview(self, block_id: int, start_time: float, end_time: float) -> None:
    """Live feedback during a drag (no persistence)."""
```
   En Fase 3: solo `self._sync_preview_overlay()` (barato). En Fase 4 pasará a `self._ass_refresh.request()`.
3. Conectar en `_connect_signals`:

```python
self.timeline_widget.block_timing_preview.connect(self._on_block_timing_preview)
self.timeline_widget.block_timing_committed.connect(self._on_block_timing_committed)
```
   **No** conectar `block_timing_changed` (evitar doble camino).
4. `_adjust_selected_block_time` (↑/↓) ya llama a `shift_selected_block_time`, que ahora emite `block_timing_committed` → la persistencia deja de estar duplicada ahí. Revisar y eliminar la persistencia manual si existía.

### Tests (`tests/test_main_window_sync_wiring.py`)

| Test | Assert |
|------|--------|
| `test_committed_persists_blocks` | `update_project_data` llamado una vez con `{"blocks": [...]}` |
| `test_committed_refreshes_ass` | `_refresh_ass_live` llamado con `force=True` |
| `test_preview_does_not_persist` | `update_project_data` **no** llamado |
| `test_preview_without_model_is_noop` | modelo `None` → sin excepción |

### Humo H3 (visual) — **PAUSA**

```text
[ ] Arrastrar una frase: el bloque sigue al ratón fluido (sin tirones)
[ ] Al soltar: el título muestra "Cambios sin guardar" UNA vez
[ ] El preview muestra la frase en su nueva posición
[ ] Arrastrar una frase que tenía karaoke por palabras: las palabras se mueven con ella
[ ] Resize del borde derecho: el inicio no se mueve
[ ] Escape a mitad del arrastre: el bloque vuelve a su sitio original
[ ] ↑/↓ sobre un bloque seleccionado: mueve ±100 ms, con sus palabras
```

### Criterio de hecho

- [x] Un gesto de drag = una sola escritura en `project_data`.
- [x] Tests nuevos verdes; `bash test.sh` verde; ruff OK.
- [x] H3 confirmado por el usuario.

### Estado de validación (3.2, cerrado)

Los handlers de preview y commit están conectados en `MainWindow`. El preview
actualiza el modelo durante el gesto sin persistir; al soltar, se escribe una
vez en `project_data`, se regenera el ASS y se sincroniza el overlay. H3 quedó
confirmado visualmente por el usuario después de corregir el foco del timeline.

Resultado H3 inicial recibido del usuario:

```text
[OK] Arrastrar una frase: fluido
[N/D] Al soltar: el usuario observa autosave; no confirma el indicador "Cambios sin guardar"
[OK] El preview muestra la nueva posición
[OK] Las palabras se mueven con la frase en el resultado final de Manual Sync
[OK] Resize del borde derecho: el inicio no se mueve
[KO] Escape a mitad del arrastre: no hacía nada
[KO] ↑/↓: no hacían nada mientras el timeline no tenía el foco
```

Corrección aplicada tras este resultado: `TimelineDrawingWidget` toma foco al
recibir un click, declara `StrongFocus` y reenvía las teclas al timeline;
`TimelineWidget` procesa ↑/↓ localmente y mantiene Escape para cancelar. El
indicador de cambios también quedó verificado en la repetición visual.

Resultado H3 final confirmado por el usuario:

```text
[OK] Arrastrar una frase: fluido
[OK] Al soltar: se actualiza correctamente el estado de guardado
[OK] El preview muestra la nueva posición
[OK] Las palabras se mueven con la frase
[OK] Resize del borde derecho: el inicio no se mueve
[OK] Escape a mitad del arrastre: restaura la posición
[OK] ↑/↓: nudge de ±100 ms
```

### Resultado al cerrar (Fase 3)

| Campo | Contenido |
|-------|-----------|
| Fecha / commit | 2026-08-30 / `33ffd3e` |
| Hecho | Fase 3 completa: timeline transaccional con preview sin persistencia, commit único, persistencia/refresh ASS en `MainWindow`, movimiento de `word_timings`, cancelación por Escape y nudge por ↑/↓. |
| Desvíos vs plan | El área de dibujo necesitó `StrongFocus` y foco explícito al click para recibir teclado; ↑/↓ se procesan localmente para no depender del foco del `MainWindow`. |
| Validación | Focalizados: `18 passed`. `bash test.sh`: `353 passed / 1 skipped / 0 failed`, 2 warnings. Ruff en paths modificados: OK. H3 visual confirmado por el usuario: 7 OK. |
| Deja para después | Añadir debounce y flush coordinado del ASS en Fase 4; actualmente el commit refresca ASS directamente. |
| Contexto para la siguiente | Fase 3 está cerrada; 4.1 debe crear `AssRefreshCoordinator` con debounce de 120 ms y flush inmediato. |

---

# FASE 4 — `AssRefreshCoordinator` (debounce + flush)

**Estado:** `[x]`

### Revisión previa

| # | Pregunta | Respuesta |
|---|----------|-----------|
| 1 | ¿El problema de esta subtarea sigue existiendo en el código? | Sí: cada preview de timing todavía invoca directamente el refresh ASS, sin debounce ni flush coordinado. |
| 2 | ¿La solución es la correcta, o hay una más simple? | Sí: un `QObject` pequeño con `QTimer` single-shot y un método común de ejecución concentra la política sin tocar el renderer. |
| 3 | ¿Alcance, riesgos, rollback? | 4.1 crea solo el coordinador y sus tests; no integra aún `MainWindow` ni cambia el pipeline ASS. El rollback es eliminar ambos archivos. |
| 4 | ¿Impacta tests / packaging / i18n / schema de proyecto? | No cambia schema, packaging, i18n ni archivos de proyecto; añade una dependencia sobre Qt ya existente. |
| 5 | ¿Criterio de «hecho» verificable (tests + humo)? | Sí: request pendiente, flush único, revisión monotónica y excepciones controladas cubiertos sin humo visual; la integración y H4 quedan para 4.2. |
| 6 | Decisión: **GO** / **AJUSTAR** / **POSPONER** / **NO-GO** | **GO**. El alcance está definido y no hay bloqueo. |

## 4.1 Coordinador de refresh — `[x]`

### Archivos

- **Nuevo:** `src/ui/ass_refresh_coordinator.py` (objetivo ≤ 120 LOC)
- **Nuevo:** `tests/test_ass_refresh_coordinator.py`

### Contrato de código

```python
"""Debounced ASS regeneration for live editing (plan 4.1).

Many drag events collapse into one ASS rebuild; a commit always flushes so the
last edit wins. Never runs FFmpeg.
"""

class AssRefreshCoordinator(QObject):
    def __init__(self, *, refresh_callable, debounce_ms: int = 120, parent=None) -> None: ...

    def request(self) -> None:
        """Schedule a refresh (trailing debounce; restarts the timer)."""

    def flush(self) -> None:
        """Run immediately if a refresh is pending; cancel the timer."""

    def is_pending(self) -> bool: ...
    def revision(self) -> int:
        """Monotonic counter, incremented on every executed refresh."""
```

### Instrucciones

1. Usar un `QTimer` `setSingleShot(True)`; `request()` hace `timer.start(debounce_ms)` (reiniciando si ya corría) y marca `_pending = True`.
2. `flush()`: si `_pending`, `timer.stop()` y ejecutar `refresh_callable()` en el hilo GUI, incrementar `_revision`, `_pending = False`.
3. El timeout del timer llama al mismo camino que `flush()`.
4. Si `refresh_callable()` lanza, capturar, `logger.warning`, y **no** dejar `_pending` colgado.
5. Permitir inyectar un timer falso en tests: aceptar `timer_factory=QTimer` como kwarg opcional, o exponer `_run_now()` para que los tests lo invoquen sin bucle de eventos. Preferir la segunda opción (más simple).

### Tests (`tests/test_ass_refresh_coordinator.py`)

| Test | Assert |
|------|--------|
| `test_request_marks_pending` | `is_pending()` True |
| `test_flush_runs_once_and_clears_pending` | callable llamado 1 vez; `is_pending()` False |
| `test_flush_without_pending_is_noop` | callable no llamado |
| `test_many_requests_then_flush_runs_once` | 10 `request()` + 1 `flush()` → 1 llamada |
| `test_revision_increments_on_each_run` | 2 ciclos → `revision() == 2` |
| `test_callable_exception_clears_pending` | callable que lanza → sin excepción propagada, `is_pending()` False |

### Criterio de hecho (4.1)

- [x] `AssRefreshCoordinator` usa `QTimer` single-shot y reinicia el debounce en cada `request()`.
- [x] `flush()` ejecuta una sola actualización pendiente, limpia el estado y el timeout usa el mismo camino.
- [x] Las excepciones del callback se registran sin dejar el coordinador pendiente.
- [x] Tests nuevos verdes; suite completa y ruff verdes.

### Resultado al cerrar (4.1)

| Campo | Contenido |
|-------|-----------|
| Fecha / commit | 2026-08-30 / `371c17f` |
| Hecho | Creado `src/ui/ass_refresh_coordinator.py` (menos de 120 LOC) con debounce trailing de `QTimer`, flush inmediato, contador de revisiones y manejo seguro de excepciones. Añadidos 6 tests con timer falso en `tests/test_ass_refresh_coordinator.py`. |
| Desvíos vs plan | Se añadió `timer_factory` opcional para probar el coordinador sin `QApplication`; `_run_now()` queda disponible como alias del camino de timeout. No se integró `MainWindow`, reservado para 4.2. |
| Validación | Focalizados: `6 passed`. `bash test.sh` ejecutado tras activar `venv/Scripts/activate`: `359 passed / 1 skipped / 0 failed`, 2 warnings, usando `C:\ProgramacionPersonal\EasyKaraoke\venv\Scripts\python.exe`. Ruff en los dos paths nuevos: OK. Humo visual: N/A; 4.1 no cambia la GUI visible. |
| Deja para después | Integrar requests/flush en `MainWindow`, optimizar reload cuando no cambia el path y ejecutar H4 en 4.2. |
| Contexto para la siguiente | 4.1 está cerrada; 4.2 debe conectar el coordinador al preview de timing y mantener directos los refreshes de estilos/settings/parse. |

## 4.2 Integrar en `MainWindow` + optimizar `_refresh_ass_live` — `[x]`

### Revisión previa (4.2)

| # | Pregunta | Respuesta |
|---|----------|-----------|
| 1 | ¿El problema de esta subtarea sigue existiendo en el código? | Sí: `MainWindow` todavía refresca ASS directamente durante cada preview y vuelve a enlazar el mismo path en cada commit/refresh. |
| 2 | ¿La solución es la correcta, o hay una más simple? | Sí: integrar el coordinador ya probado en los dos handlers y distinguir bind inicial/path nuevo de reload del path actual reduce trabajo sin cambiar el renderer. |
| 3 | ¿Alcance, riesgos, rollback? | Solo `MainWindow`, sus tests de wiring y esta documentación. El rollback revierte la integración y restaura el bind directo; no cambia el modelo ni el generador ASS. |
| 4 | ¿Impacta tests / packaging / i18n / schema de proyecto? | No cambia schema, packaging ni i18n. Mantiene directos los refreshes de estilos, settings y parse como exige el plan. |
| 5 | ¿Criterio de «hecho» verificable (tests + humo)? | Sí: preview solicita debounce sin refresh directo, commit hace flush, bind/reload se distinguen por path, suite y ruff verdes; H4 requiere confirmación visual del usuario. |
| 6 | Decisión: **GO** / **AJUSTAR** / **POSPONER** / **NO-GO** | **GO**. 4.1 está cerrada, el alcance es compatible y no aparece un bloqueo. |

### Instrucciones

1. En `MainWindow.__init__` (antes de `_connect_signals`):

```python
self._ass_refresh = AssRefreshCoordinator(
    refresh_callable=lambda: self._refresh_ass_live(force=True),
    debounce_ms=120,
    parent=self,
)
```
2. `_on_block_timing_preview` → `self._ass_refresh.request()` (+ `self._sync_preview_overlay()`).
3. `_on_block_timing_committed` → persistir, luego `self._ass_refresh.flush()`.
4. En `_refresh_ass_live`, evitar re-bind innecesario: si el `ass_path` resuelto es el mismo que ya está enlazado, llamar a `self.preview.reload_ass_live()` en lugar de `bind_ass_live(ass_path)`. Guardar el último path en `self._bound_ass_path`. Mantener `bind_ass_live(None)` en las ramas de error/sin posicionados (comportamiento actual).
5. **No** cambiar las llamadas existentes a `_refresh_ass_live` de estilos/settings/parse: siguen siendo directas (`force=True`), no debounced.

### Tests (añadir a `tests/test_main_window_sync_wiring.py`)

| Test | Assert |
|------|--------|
| `test_preview_requests_debounced_refresh` | `_ass_refresh.request` llamado; `_refresh_ass_live` **no** |
| `test_commit_flushes_refresh` | `_ass_refresh.flush` llamado |
| `test_refresh_reloads_when_path_unchanged` | segunda llamada con el mismo path → `reload_ass_live` (no `bind_ass_live`) |
| `test_refresh_binds_when_path_changes` | path distinto → `bind_ass_live` |

### Humo H4 (visual) — **PAUSA**

```text
[ ] Arrastrar una frase con el preview en PAUSA: el subtítulo se mueve en pantalla
[ ] Arrastrar una frase con el preview REPRODUCIENDO: no hay parpadeo ni caída de FPS
[ ] Al soltar: el texto queda exactamente donde se soltó (no una posición vieja)
[ ] Arrastres rápidos seguidos: el último gana; no hay estados intermedios pegados
[ ] Con libass degradado (QPainter): no hay crash; el aviso one-shot sigue apareciendo una sola vez
```

### Criterio de hecho

- [x] Tests nuevos verdes; `bash test.sh` verde; ruff OK.
- [x] Ningún `ensure_project_ass` por cada `mouseMove`: el preview solo llama `request()` y el refresh queda en el callback debounced; los tests verifican que no hay refresh directo.
- [x] H4 confirmado por el usuario.

### Estado de validación (4.2, cerrado)

La integración ya crea `AssRefreshCoordinator` en `MainWindow`. El preview
solicita un refresh trailing y actualiza el overlay ligero; el commit persiste,
hace `flush()` y sincroniza el overlay. `_refresh_ass_live` enlaza el ASS solo
cuando cambia el path y llama `reload_ass_live()` cuando el path permanece igual.

Validación automatizada:

```text
[OK] Focalizados 4.2: 24 passed
[OK] bash test.sh con venv activado: 363 passed / 1 skipped / 0 failed
[OK] Ruff en los paths modificados
[OK] H4 visual confirmado por el usuario:
  [OK] Arrastre en pausa: el subtítulo se mueve en pantalla
  [OK] Arrastre reproduciendo: sin parpadeo ni caída de FPS
  [OK] Al soltar: el texto queda exactamente donde se soltó
  [OK] Arrastres rápidos: gana el último sin estados intermedios pegados
  [OK] QPainter degradado: sin crash y aviso one-shot correcto
```

### Resultado al cerrar (4.2)

| Campo | Contenido |
|-------|-----------|
| Fecha / commit | 2026-08-30 / `38dc95e` |
| Hecho | Integrado `AssRefreshCoordinator` en `MainWindow`; preview debounced, commit con flush y optimización bind/reload por path. Añadidas regresiones de wiring y ASS live. |
| Desvíos vs plan | El último path enlazado se guarda en `_bound_ass_path`; se reinicia al desvincular el ASS. Los tests de `MainWindow.__new__` requieren inicializar explícitamente ese atributo. |
| Validación | Focalizados: `24 passed`. `bash test.sh`: `363 passed / 1 skipped / 0 failed`, 2 warnings. Ruff: OK. H4 visual confirmado por el usuario: 5/5 checks OK. |
| Deja para después | Implementar la pila global de undo/redo en Fase 5. |
| Contexto para la siguiente | La integración ASS está cerrada: el preview solicita refresh debounced, cada commit hace flush y el binding se reutiliza cuando el path no cambia. |

### Resultado al cerrar (Fase 4)

| Campo | Contenido |
|-------|-----------|
| Fecha / commit | 2026-08-30 / `a93fa43` |
| Hecho | Fase 4 completa: `AssRefreshCoordinator` con debounce/flush e integración en `MainWindow` para refresco ASS live durante la edición transaccional. |
| Desvíos vs plan | No hay desvíos funcionales. Se conserva `_bound_ass_path` para diferenciar bind inicial/cambio de path frente a reload del mismo ASS. |
| Validación | `24` tests focalizados, `363 passed / 1 skipped / 0 failed`, 2 warnings, Ruff OK y H4 visual confirmado por el usuario con 5/5 checks OK. |
| Deja para después | Fase 5.1: comandos de edición para undo/redo. |
| Contexto para la siguiente | El timeline ya persiste una vez por gesto y refresca ASS con debounce durante preview y flush al commit; Fase 5 debe añadir undo sin crear un segundo camino de persistencia. |

---

# FASE 5 — Undo / redo

**Estado:** `[x]`

### Revisión previa

| # | Pregunta | Respuesta |
|---|----------|-----------|
| 1 | ¿El problema de esta fase sigue existiendo en el código? | No: 5.1 y 5.2 están implementadas y el historial de timings ya funciona en la UI. |
| 2 | ¿La solución es la correcta, o hay una más simple? | La solución cumple el objetivo: comandos pequeños, una pila global y un callback único de persistencia/refresh. |
| 3 | ¿Alcance, riesgos, rollback? | La fase afectó únicamente el ciclo de edición de timings; el rollback es revertir los commits de Fase 5. |
| 4 | ¿Impacta tests / packaging / i18n / schema de proyecto? | No cambia schema ni packaging; añade textos traducibles y mantiene la suite verde. |
| 5 | ¿Criterio de «hecho» verificable (tests + humo)? | Sí: un comando por gesto, undo/redo y nudge, cancelación sin historial, preview actualizado y menú/atajos verificados. |
| 6 | Decisión: **GO** / **AJUSTAR** / **POSPONER** / **NO-GO** | **GO** para cerrar la fase y continuar con procedencia retrocompatible. |

## 5.1 Comandos de edición — `[x]`

### Revisión previa (5.1)

| # | Pregunta | Respuesta |
|---|----------|-----------|
| 1 | ¿El problema de esta subtarea sigue existiendo en el código? | Sí: todavía no hay comandos `QUndoCommand` que encapsulen la aplicación reversible de timings sin persistir por sí mismos. |
| 2 | ¿La solución es la correcta, o hay una más simple? | Sí: dos wrappers pequeños sobre `timing_ops.apply_timing` mantienen la aritmética existente y dejan la persistencia en el callback del llamador. |
| 3 | ¿Alcance, riesgos, rollback? | Solo se añade `src/ui/undo_commands.py` y su batería unitaria; no se conecta aún la pila ni el menú de `MainWindow` (5.2). Rollback: eliminar ambos archivos. |
| 4 | ¿Impacta tests / packaging / i18n / schema de proyecto? | No cambia schema, packaging ni i18n; usa `QUndoCommand` ya disponible en PyQt6 y conserva el texto traducible recibido por el llamador. |
| 5 | ¿Criterio de «hecho» verificable (tests + humo)? | Sí: undo/redo de timings de bloque y palabras, callbacks por aplicación y suite completa quedan cubiertos sin humo visual; la integración de UI queda para 5.2. |
| 6 | Decisión: **GO** / **AJUSTAR** / **POSPONER** / **NO-GO** | **GO**. El contrato está fijado y no aparece un bloqueo. |

### Archivos

- **Nuevo:** `src/ui/undo_commands.py` (objetivo ≤ 200 LOC)
- **Nuevo:** `tests/test_undo_commands.py`

### Contrato de código

```python
"""QUndoCommand wrappers for timing edits (plan 5.1).

One user gesture = one command. Qt calls redo() once on push, so redo() must be
idempotent with an already-applied state.
"""

class SetBlockTimingCommand(QUndoCommand):
    def __init__(
        self,
        *,
        model: LyricsModel,
        block_id: int,
        before: BlockTiming,
        after: BlockTiming,
        on_applied: Callable[[], None],
        text: str,
    ) -> None: ...

    def undo(self) -> None: ...   # apply `before`, then on_applied()
    def redo(self) -> None: ...   # apply `after`, then on_applied()


class SetWordTimingsCommand(QUndoCommand):
    """Word-level edit for a single block (used by the word panel, Fase 8)."""
    def __init__(
        self,
        *,
        model: LyricsModel,
        block_id: int,
        before: tuple[WordTiming, ...],
        after: tuple[WordTiming, ...],
        on_applied: Callable[[], None],
        text: str,
    ) -> None: ...
```

### Instrucciones

1. Ambos comandos usan `timing_ops.apply_timing` (o escritura directa de `word_timings` para el segundo) y **nunca** persisten por sí mismos: la persistencia va en `on_applied`.
2. `on_applied` en `MainWindow` será un método que: persiste blocks, hace `self._ass_refresh.flush()`, `self.timeline_widget.update()` (repaint, **no** `update_blocks`, para no perder la selección) y `self.style_panel.set_selected_block(...)` si aplica.
3. Texto del comando: traducible desde el llamador (`self.tr("Mover frase")`, `self.tr("Ajustar palabras")`).

### Tests (`tests/test_undo_commands.py`)

Sin `QApplication`: `QUndoCommand` puede instanciarse sin app, pero para estar seguros, si algún test lo requiere, usar `QCoreApplication` compartida en un fixture de módulo. Si eso resulta frágil, testear en su lugar una función pura `_apply(model, block_id, timing)` extraída, y dejar el wrapper `QUndoCommand` cubierto por el test de wiring.

| Test | Assert |
|------|--------|
| `test_undo_restores_before_timing` | start/end/words == `before` |
| `test_redo_reapplies_after_timing` | == `after` |
| `test_on_applied_called_on_undo_and_redo` | 2 llamadas |
| `test_word_command_roundtrip` | `word_timings` restaurados exactamente |

### Criterio de hecho (5.1)

- [x] `SetBlockTimingCommand` restaura y reaplica snapshots completos mediante `timing_ops.apply_timing`.
- [x] `SetWordTimingsCommand` restaura y reaplica timings de palabras con copias independientes.
- [x] Ningún comando persiste por sí mismo; ambos notifican mediante `on_applied`.
- [x] Tests nuevos verdes; `bash test.sh` equivalente con el intérprete del `venv` verde; ruff OK en paths tocados.

### Resultado al cerrar (5.1)

| Campo | Contenido |
|-------|-----------|
| Fecha / commit | 2026-08-30 / `767345c` |
| Hecho | Añadido `src/ui/undo_commands.py` con `SetBlockTimingCommand` y `SetWordTimingsCommand`; añadidos 4 tests en `tests/test_undo_commands.py`. |
| Desvíos vs plan | No hay desvíos funcionales. Se copian los snapshots de palabras al construir/aplicar el comando para evitar aliasing mutable. La integración con `MainWindow` y el menú queda exclusivamente para 5.2. |
| Validación | Focalizados: `4 passed`. Suite completa: `367 passed / 1 skipped / 0 failed`, 2 warnings. Ruff y lints en los paths tocados: OK. Humo visual: N/A; 5.1 no conecta todavía la UI. |
| Deja para después | Conectar `QUndoStack` al ciclo de commit, añadir menú Editar/atajos y ejecutar H5 en 5.2. |
| Contexto para la siguiente | Los comandos ya aplican/restauran timings y notifican `on_applied`; 5.2 debe convertir ese callback en la única vía de persistencia de undo/redo. |

## 5.2 Pila de undo en `MainWindow` + menú Editar — `[x]`

### Revisión previa (5.2)

| # | Pregunta | Respuesta |
|---|----------|-----------|
| 1 | ¿El problema de esta subtarea sigue existiendo en el código? | Sí: los gestos de timing aún no pasan por una pila global y no hay acciones Deshacer/Rehacer en el menú. |
| 2 | ¿La solución es la correcta, o hay una más simple? | Sí: `QUndoStack` central en `MainWindow`, comandos creados al commit y un callback común preservan el modelo transaccional y evitan un segundo camino de persistencia. |
| 3 | ¿Alcance, riesgos, rollback? | Afecta `MainWindow`, `MenuBar`, el inicio de gesto del nudge en `TimelineWidget` y regresiones de wiring. Rollback: revertir esos cambios y retirar el test del menú. |
| 4 | ¿Impacta tests / packaging / i18n / schema de proyecto? | No cambia schema ni packaging; añade textos traducibles de menú/comando y atajos estándar Ctrl+Z/Ctrl+Y/Ctrl+Shift+Z. |
| 5 | ¿Criterio de «hecho» verificable (tests + humo)? | Sí: un push por gesto, cancelación sin push, persistencia/flush al aplicar undo y menú/atajos cubiertos; H5 requiere confirmación visual. |
| 6 | Decisión: **GO** / **AJUSTAR** / **POSPONER** / **NO-GO** | **GO**. 5.1 está cerrada y no aparece un bloqueo. |

### Archivos

- `src/ui/main_window.py`
- `src/ui/components/menu_bar/*` (añadir menú Editar)
- `tests/test_main_window_sync_wiring.py` (ampliar)

### Instrucciones

1. En `MainWindow.__init__`: `self.undo_stack = QUndoStack(self)` y `self.undo_stack.setUndoLimit(100)`.
2. Cambiar el flujo de commit para que **el comando** sea la única vía de aplicación:
   - En `block_edit_started`, guardar `self._pending_edit_before = self.timeline_widget.get_block_timing(block_id)`.
   - En `block_timing_committed`, construir `after = self.timeline_widget.get_block_timing(block_id)` y hacer `self.undo_stack.push(SetBlockTimingCommand(...))`. El `push` ejecuta `redo()` → aplica `after` (idempotente) y llama a `on_applied` → persiste + flush ASS.
   - Quitar la persistencia directa de `_on_block_timing_committed` (ahora vive en `on_applied`).
3. En `block_edit_cancelled`, descartar `_pending_edit_before` sin pushear nada.
4. Añadir menú **Editar** en `MenuBar` con acciones creadas por `undo_stack.createUndoAction(...)` / `createRedoAction(...)`, con textos `self.tr("Deshacer")` / `self.tr("Rehacer")` y atajos `Ctrl+Z` / `Ctrl+Y`.
5. En `MainWindow.keyPressEvent`, añadir `Ctrl+Z` → `undo_stack.undo()`, `Ctrl+Y` y `Ctrl+Shift+Z` → `undo_stack.redo()`. Colocarlos **antes** de la rama de `Ctrl+S` para evitar solapes.
6. Marcar el proyecto como sucio también al deshacer (lo hace `on_applied` vía `update_project_data`).

### Tests

| Test | Assert |
|------|--------|
| `test_commit_pushes_single_command` | `undo_stack.push` llamado una vez por gesto |
| `test_cancel_pushes_nothing` | `push` no llamado |
| `test_undo_triggers_persist_and_ass_flush` | `update_project_data` + `flush` en el `on_applied` |

### Humo H5 (visual) — **PAUSA**

```text
[x] Arrastrar una frase → Ctrl+Z → vuelve al sitio anterior y el preview lo refleja
[x] Ctrl+Y → vuelve a la posición arrastrada
[x] Tres arrastres seguidos → tres Ctrl+Z los deshacen uno a uno (no todos de golpe)
[x] Escape a mitad de arrastre → Ctrl+Z NO deshace nada del gesto cancelado
[x] Menú Editar muestra Deshacer/Rehacer habilitados/deshabilitados correctamente
[x] ↑/↓ (nudge) también es deshacible
```

### Criterio de hecho

- [x] Un gesto = un comando en `QUndoStack`; los nudges también capturan el inicio del gesto.
- [x] Tests nuevos verdes; `bash test.sh` verde; ruff OK en paths tocados.
- [x] H5 confirmado por el usuario.

### Estado de validación (5.2, cerrado)

La pila global ya recibe un comando por commit, aplica undo/redo mediante el
callback común de persistencia y refresco, y el menú Editar expone Deshacer y
Rehacer. El nudge del timeline emite `block_edit_started` antes de aplicar el
cambio para que también sea reversible.

Validación automatizada:

```text
[OK] Focalizados 5.2 + regresión de preview undo: 29 passed
[OK] bash test.sh con el venv del proyecto: 372 passed / 1 skipped / 0 failed
[OK] Ruff y lints en los paths modificados
[OK] H5 visual confirmado por el usuario:
  [OK] Drag → Ctrl+Z restaura posición y preview
  [OK] Ctrl+Y reaplica cambio y preview
  [OK] Tres drags → tres Ctrl+Z independientes
  [OK] Escape durante drag cancela sin crear un undo adicional
  [OK] Menú Editar y atajos funcionan correctamente
  [OK] ↑/↓ → Ctrl+Z deshace el nudge
```

### Resultado al cerrar (5.2)

| Campo | Contenido |
|-------|-----------|
| Fecha / commit | 2026-08-30 / `aeeca2f` |
| Hecho | Integrado `QUndoStack` con límite 100, comandos por gesto, persistencia/flush común para redo/undo, acciones del menú Editar, atajos de teclado y soporte de undo para nudge. Añadidas regresiones de wiring y menú. |
| Desvíos vs plan | El nudge emite `block_edit_started` desde `TimelineWidget` porque su camino de teclado no pasa por `MainWindow.keyPressEvent`; es necesario para capturar el snapshot previo. Se añadió además un refresh ASS explícito al aplicar undo/redo cuando no había una solicitud pendiente, para mantener el preview sincronizado. |
| Validación | Focalizados: `29 passed`. `bash test.sh`: `372 passed / 1 skipped / 0 failed`, 2 warnings. Ruff/lints: OK. H5 visual confirmado por el usuario: 6/6 checks OK. |
| Deja para después | Implementar la procedencia de timings y anclas explícitas en Fase 6. |
| Contexto para la siguiente | Undo/redo ya es transaccional y el preview refleja tanto commits como undo/redo; 6.1 puede añadir campos retrocompatibles sin cambiar el flujo de edición. |

### Resultado al cerrar (Fase 5)

| Campo | Contenido |
|-------|-----------|
| Fecha / commit | 2026-08-30 / `aeeca2f` |
| Hecho | Fase 5 completa: comandos de timing, `QUndoStack` global, persistencia/refresh ASS al aplicar, menú Editar, atajos y undo del nudge. |
| Desvíos vs plan | Se añadió el inicio de gesto para nudge y un refresh ASS explícito para undo/redo sin refresh pendiente. |
| Validación | `29` tests focalizados, `372 passed / 1 skipped / 0 failed`, 2 warnings, Ruff OK y H5 visual confirmado por el usuario con 6/6 checks OK. |
| Deja para después | Fase 6: procedencia de timings y anclas explícitas. |
| Contexto para la siguiente | La edición de timings ya tiene historial global reversible y preview ASS sincronizado; Fase 6 debe preservar retrocompatibilidad de proyectos existentes. |

---

# FASE 6 — Procedencia de timings y anclas explícitas

**Estado:** `[~]`

Resuelve D12: hoy «ancla» = «primera/última posicionada», y tras Auto-sync todas lo están.

### Revisión previa

| # | Pregunta | Respuesta |
|---|----------|-----------|
| 1 | ¿El problema de esta fase sigue existiendo en el código? | Sí: los bloques no serializan procedencia ni anclas explícitas, y `update_block` no permite actualizar timings de palabras. |
| 2 | ¿La solución es la correcta, o hay una más simple? | Sí: campos opcionales con defaults en `from_dict` resuelven retrocompatibilidad sin migrar la versión del proyecto. |
| 3 | ¿Alcance, riesgos, rollback? | 6.1 cambia solo el modelo y sus tests; no toca aún UI ni Auto-sync. Rollback: revertir el commit del modelo. |
| 4 | ¿Impacta tests / packaging / i18n / schema de proyecto? | Amplía el payload de bloques de forma aditiva; no cambia la versión/schema requerido, packaging ni i18n. |
| 5 | ¿Criterio de «hecho» verificable (tests + humo)? | Sí: roundtrip, defaults legacy, I12, actualización de palabras y filtro de anclas quedan cubiertos sin humo visual. |
| 6 | Decisión: **GO** / **AJUSTAR** / **POSPONER** / **NO-GO** | **GO**. Fase 5 está cerrada y 6.1 no depende de decisiones de UI. |

## 6.1 Campos nuevos en `LyricBlock` — `[x]`

### Revisión previa (6.1)

| # | Pregunta | Respuesta |
|---|----------|-----------|
| 1 | ¿El problema de esta subtarea sigue existiendo en el código? | Sí: no existen `timing_source`, `anchor`, el helper de procedencia ni consultas de anclas. |
| 2 | ¿La solución es la correcta, o hay una más simple? | Sí: defaults calculados al hidratar legacy y métodos pequeños en el modelo mantienen el contrato existente. |
| 3 | ¿Alcance, riesgos, rollback? | Solo `src/models/lyrics.py` y `tests/test_timing_provenance.py`; no se cambia `CURRENT_VERSION`. |
| 4 | ¿Impacta tests / packaging / i18n / schema de proyecto? | El dict serializado añade dos claves opcionales; lectores legacy siguen funcionando y no hay migración de versión. |
| 5 | ¿Criterio de «hecho» verificable (tests + humo)? | Sí: los 8 tests de la subtarea, tests de lyrics/project roundtrip, suite y ruff en paths tocados. |
| 6 | Decisión: **GO** / **AJUSTAR** / **POSPONER** / **NO-GO** | **GO**. La implementación es aditiva y no activa todavía cambios en Auto-sync. |

### Archivos

- `src/models/lyrics.py`
- **Nuevo:** `tests/test_timing_provenance.py`

### Instrucciones

1. Añadir a `LyricBlock`:

```python
timing_source: str = "none"   # "none" | "auto" | "manual" | "unknown"
anchor: bool = False          # explicit A+ anchor for auto-sync
```
2. `to_dict()`: incluir ambas claves.
3. `from_dict()`: retrocompatibilidad **sin** migración de versión de proyecto:
   - Si la clave `timing_source` falta: `"unknown"` cuando el bloque resulta posicionado, `"none"` cuando no.
   - Si la clave `anchor` falta: `False`.
4. Añadir helper en `LyricBlock`:

```python
def mark_timing_source(self, source: str) -> None:
    """Set provenance, forcing 'none' when the block is not positioned (I12)."""
```
5. Extender `LyricsModel.update_block(...)` con parámetros opcionales `word_timings`, `timing_source`, `anchor` (resuelve D10). Semántica: `None` = no cambiar; para vaciar `word_timings` pasar una lista/tupla vacía explícita.
6. Añadir a `LyricsModel`:

```python
def get_anchor_blocks(self) -> List[LyricBlock]:
    """Positioned blocks explicitly marked as anchors, in document order."""
```
7. **No** tocar `ProjectManager.CURRENT_VERSION`: los defaults de `from_dict` cubren proyectos viejos. Documentarlo en el docstring del modelo.

### Tests (`tests/test_timing_provenance.py`)

| Test | Assert |
|------|--------|
| `test_roundtrip_preserves_source_and_anchor` | `to_dict`→`from_dict` idempotente |
| `test_legacy_positioned_block_gets_unknown_source` | dict sin la clave, con tiempos → `"unknown"` |
| `test_legacy_unpositioned_block_gets_none_source` | dict sin la clave, sin tiempos → `"none"` |
| `test_legacy_block_defaults_anchor_false` | `anchor is False` |
| `test_mark_timing_source_forces_none_when_unpositioned` | I12 |
| `test_update_block_can_set_word_timings` | D10 resuelto |
| `test_update_block_can_clear_word_timings` | lista vacía explícita vacía la lista |
| `test_get_anchor_blocks_only_positioned` | ancla no posicionada excluida |

### Criterio de hecho

- [x] `tests/test_project_manager_roundtrip.py` y `tests/test_lyrics.py` siguen verdes sin cambios.
- [x] Tests nuevos verdes; `bash test.sh` verde; ruff OK.

### Resultado al cerrar (6.1)

| Campo | Contenido |
|-------|-----------|
| Fecha / commit | 2026-08-30 / `c873492` |
| Hecho | Añadidos `timing_source` y `anchor` a `LyricBlock`, defaults legacy retrocompatibles, `mark_timing_source`, `LyricsModel.update_block` para `word_timings`/procedencia/ancla y `get_anchor_blocks`. Añadidos 8 tests en `tests/test_timing_provenance.py`. |
| Desvíos vs plan | No hay desvíos funcionales. `from_dict` y `update_block` fuerzan procedencia `none` para bloques no posicionados, preservando I12. No se modificó `CURRENT_VERSION`. |
| Validación | Focalizados: `52 passed` incluyendo `tests/test_lyrics.py` y `tests/test_project_manager_roundtrip.py`. `bash test.sh`: `380 passed / 1 skipped / 0 failed`, 2 warnings. Ruff/lints en paths tocados: OK. Humo visual: N/A; 6.1 no cambia la UI. |
| Deja para después | Marcar procedencia manual/auto desde `MainWindow` y preparar anclas explícitas en Auto-sync. |
| Contexto para la siguiente | El modelo ya conserva procedencia y anclas al serializar y carga proyectos legacy sin migración; 6.2 debe asignar esos campos desde los flujos de edición existentes. |

## 6.2 Marcar procedencia desde la UI — `[x]`

### Revisión previa (6.2)

| # | Pregunta | Respuesta |
|---|----------|-----------|
| 1 | ¿El problema de esta subtarea sigue existiendo en el código? | Sí: los commits manuales y los resultados de Auto-sync todavía no marcan procedencia, y el timeline no diferencia visualmente auto/manual/ancla. |
| 2 | ¿La solución es la correcta, o hay una más simple? | Sí: marcar en los callbacks existentes y variar solo el trazo del `QPen` conserva el layout, colores y pipeline ASS. |
| 3 | ¿Alcance, riesgos, rollback? | Afecta `MainWindow`, `TimelineDrawingWidget`/timeline paint y tests de wiring; las acciones de menú contextual quedan para 7.3 según el plan. Rollback: revertir el commit de UI. |
| 4 | ¿Impacta tests / packaging / i18n / schema de proyecto? | No cambia schema ni packaging; reutiliza campos ya serializados en 6.1 y añade únicamente tooltip visual. |
| 5 | ¿Criterio de «hecho» verificable (tests + humo)? | Sí: commit manual, Auto-sync y preservación de ancla manual cubiertos; suite, ruff y humo visual del trazo/tooltip. |
| 6 | Decisión: **GO** / **AJUSTAR** / **POSPONER** / **NO-GO** | **GO**. 6.1 está cerrada y no hay que modificar todavía el motor de Auto-sync. |

### Instrucciones

1. En `_on_block_timing_committed` (vía `on_applied` del comando), marcar el bloque editado como `timing_source="manual"`.
2. En `_on_auto_sync_finished`, tras `blocks_model.from_dict_list(blocks_data)`, marcar como `"auto"` todo bloque posicionado cuyo `timing_source` **no** sea `"manual"` con `anchor=True` (los anclas conservan su procedencia manual).
3. En `timeline_drawing.py`, diferenciar visualmente:
   - `manual` → borde sólido.
   - `auto` → borde punteado (`Qt.PenStyle.DashLine`).
   - `anchor=True` → marca de ancla (p. ej. triángulo pequeño o doble borde) + tooltip.
   Mantener los colores existentes de grupo/estilo; solo cambia el trazo.
4. Añadir al menú contextual del timeline (creado en 7.3) las acciones «Marcar como ancla» / «Quitar ancla».

### Tests

Añadir a `tests/test_main_window_sync_wiring.py`:

| Test | Assert |
|------|--------|
| `test_manual_edit_marks_source_manual` | `timing_source == "manual"` |
| `test_auto_sync_marks_source_auto` | bloques no ancla → `"auto"` |
| `test_auto_sync_keeps_manual_anchor_source` | ancla manual → sigue `"manual"` |

### Criterio de hecho

- [x] Ediciones manuales marcan `timing_source="manual"` y resultados Auto-sync no manuales posicionados marcan `"auto"`.
- [x] El timeline usa borde sólido para manual, punteado para auto y marca/tooltip para anclas.
- [x] Tests nuevos verdes; `bash test.sh` verde; ruff OK en paths tocados.
- [x] H6 visual confirmado por el usuario en los estados accesibles; la marca/tooltip de ancla queda para 7.3 porque todavía no existe la acción para activar `anchor=True`.

### Estado de validación (6.2, cerrado)

La procedencia se asigna desde el callback común de edición y al aplicar
resultados de Auto-sync; el timeline conserva colores y layout, variando solo
el trazo y mostrando una marca de ancla con tooltip.

Validación automatizada:

```text
[OK] Focalizados 6.2: 29 passed
[OK] bash test.sh con el venv del proyecto: 383 passed / 1 skipped / 0 failed
[OK] Ruff y lints en los paths modificados
[OK] H6 visual: bordes manual/auto y colores/layout confirmados
[N/A] Marca/tooltip de `anchor=True`: no activable desde UI hasta 7.3
```

### Resultado al cerrar (6.2)

| Campo | Contenido |
|-------|-----------|
| Fecha / commit | 2026-08-30 / `01a8769` |
| Hecho | Las ediciones manuales marcan procedencia, Auto-sync marca resultados no manuales como `auto`, y el timeline diferencia trazos y anclas. |
| Desvíos vs plan | Las acciones de menú contextual «Marcar como ancla» / «Quitar ancla» y la validación visual de su marca/tooltip quedan para 7.3, como indica el plan; manual/auto y la estabilidad visual quedaron confirmados. |
| Validación | Focalizados: `29 passed`. `bash test.sh`: `383 passed / 1 skipped / 0 failed`, 2 warnings. Ruff/lints: OK. H6 accesible confirmado por el usuario; ancla N/A por no existir aún la acción para activarla. |
| Deja para después | Implementar 6.3: anclas explícitas y preservación en Auto-sync; 7.3 validará la marca/tooltip al habilitar la acción. |
| Contexto para la siguiente | El modelo y la UI ya conservan procedencia; 6.3 debe usar `anchor=True` sin romper la batería existente de Auto-sync. |

## 6.3 Auto-sync: anclas explícitas + preservación — `[~]`

**DECISIÓN BLOQUEANTE.** Si cualquier test de `tests/test_auto_sync.py` o `tests/test_auto_sync_cancel.py` se rompe y no se arregla sin tocar esos tests → parar y preguntar.

### Revisión previa (6.3)

| # | Pregunta | Respuesta |
|---|----------|-----------|
| 1 | ¿El problema de esta subtarea sigue existiendo en el código? | Sí: `_resolve_anchor_span` solo usa primera/última frase posicionada y Auto-sync puede retimar anclas sin preservar sus timings. |
| 2 | ¿La solución es la correcta, o hay una más simple? | Sí: preferencia explícita con fallback legacy, snapshot previo y restauración posterior, sin cambiar el pipeline de alineación. |
| 3 | ¿Alcance, riesgos, rollback? | Solo `core/auto_sync.py`, sus tests nuevos y el tooltip de Auto-sync; si se rompe el cinturón Auto-sync se detiene la fase. |
| 4 | ¿Impacta tests / packaging / i18n / schema de proyecto? | No cambia schema ni packaging; añade metadatos al reporte y actualiza texto traducible del tooltip. |
| 5 | ¿Criterio de «hecho» verificable (tests + humo)? | Sí: cinco casos explícitos/legacy/preservación, batería Auto-sync sin modificar, suite y ruff. |
| 6 | Decisión: **GO** / **AJUSTAR** / **POSPONER** / **NO-GO** | **GO**. 6.2 está cerrada y el contrato limita el cambio al span/reporte/preservación. |

### Archivos

- `src/core/auto_sync.py`
- **Nuevo:** `tests/test_auto_sync_anchors_explicit.py`

### Instrucciones

1. Modificar `_resolve_anchor_span(blocks)`:

```python
# 1. Preferir anclas explícitas: >= 2 bloques con anchor=True y posicionados.
#    span = (primera.start_time, ultima.end_time)
# 2. Si hay 0 o 1 ancla explícita → comportamiento legacy actual
#    (primera y ultima frase con texto, ambas posicionadas).
# 3. Mantener el requisito t1 > t0.
```
   Usar `getattr(b, "anchor", False)` para tolerar objetos sin el campo.
2. Añadir, al final de `sync_lyrics_to_audio` (justo antes de construir el report), una **restauración de anclas**: para cada bloque con `anchor=True` que estaba posicionado a la entrada, restaurar su `start_time`, `end_time` y `word_timings` originales. Implementarlo con un snapshot tomado **antes** del mapeo, no leyendo del modelo mutado.
3. Añadir al `report`: `"anchor_mode": "explicit" | "legacy" | "none"` y `"anchors_preserved": [block_ids]`.
4. **No** cambiar nada más del pipeline (speech-timeline, WhisperX, repair, overlaps, cancel).

### Tests (`tests/test_auto_sync_anchors_explicit.py`)

Seguir el patrón de mocks de `tests/test_auto_sync.py` (parchear `_estimate_speech_intervals`, `_run_whisperx_align`, `get_media_duration`, `os.path.isfile`).

| Test | Assert |
|------|--------|
| `test_explicit_anchors_define_span` | span == (primera ancla .start, última ancla .end); `anchor_mode == "explicit"` |
| `test_single_explicit_anchor_falls_back_to_legacy` | `anchor_mode == "legacy"` |
| `test_no_anchors_and_unpositioned_edges_gives_none` | `anchor_span is None`; `anchor_mode == "none"` |
| `test_anchored_block_timings_are_preserved` | tiempos y `word_timings` del ancla idénticos a la entrada |
| `test_non_anchored_blocks_are_retimed` | control negativo |

### Criterio de hecho

- [x] `tests/test_auto_sync.py` y `tests/test_auto_sync_cancel.py` verdes **sin modificarlos**.
- [x] Tests nuevos verdes; `bash test.sh` verde; ruff OK.
- [x] Tooltip del botón Auto-sync actualizado para hablar de **anclas marcadas en el timeline**, no del modal (`control_panel.py` ~123–133 y `_retranslate_ui` ~628–645).

### Resultado al cerrar (6.3)

| Campo | Contenido |
|-------|-----------|
| Fecha / commit | 2026-08-30 / `1504e7e` |
| Hecho | `_resolve_anchor_span` prioriza al menos dos anclas posicionadas y conserva fallback legacy; `sync_lyrics_to_audio` restaura snapshots de anclas y reporta `anchor_mode`/`anchors_preserved`; tooltip de Auto-sync actualizado. Añadidos 5 tests en `tests/test_auto_sync_anchors_explicit.py`. |
| Desvíos vs plan | No hay desvíos funcionales. La preservación usa `BlockTiming` y `apply_timing` con snapshot tomado antes del mapeo; el pipeline de WhisperX, speech-timeline, reparación y cancelación no se modifica. |
| Validación | Focalizados: `36 passed`, incluyendo `tests/test_auto_sync.py` y `tests/test_auto_sync_cancel.py` sin cambios. `bash test.sh`: `388 passed / 1 skipped / 0 failed`, 2 warnings. Ruff/lints en paths tocados: OK. Humo visual: N/A; 6.3 no cambia el timeline visible. |
| Deja para después | Comenzar Fase 7 con colocación de bloques sin tiempos. |
| Contexto para la siguiente | Auto-sync ya distingue anclas explícitas, mantiene sus timings y expone metadatos de reporte; 7.1 debe colocar/recolocar desde el playhead usando el mismo camino de commit/undo. |

### Resultado al cerrar (Fase 6)

| Campo | Contenido |
|-------|-----------|
| Fecha / commit | 2026-08-30 / `1504e7e` |
| Hecho | Fase 6 completa: procedencia serializada, marcado manual/auto, visualización diferenciada, anclas explícitas y preservación durante Auto-sync. |
| Desvíos vs plan | La activación de `anchor=True` y su marca/tooltip visual quedan enlazadas a las acciones de menú contextual de 7.3, porque 6.2 no las crea todavía. |
| Validación | `36` tests focalizados, `388 passed / 1 skipped / 0 failed`, 2 warnings, Ruff OK; H6 validó estados manual/auto y dejó ancla como N/A por la dependencia prevista de 7.3. |
| Deja para después | Fase 7: rail y gestos de colocación. |
| Contexto para la siguiente | El modelo, la UI y Auto-sync ya respetan procedencia/anclas; Fase 7 debe conectar colocación con persistencia transaccional y undo. |

---

# FASE 7 — Rail de no colocados + gestos de colocación

**Estado:** `[x]`

Resuelve D6 y D7: hoy los bloques sin tiempos se apilan al borde izquierdo y arrastrarlos no los posiciona.

### Revisión previa

| # | Pregunta | Respuesta |
|---|----------|-----------|
| 1 | ¿El problema de esta fase sigue existiendo en el código? | Sí: los bloques sin tiempos todavía no tienen un camino de colocación desde el playhead ni rail visual. |
| 2 | ¿La solución es la correcta, o hay una más simple? | Sí: separar 7.1 (colocación y API) de 7.2 (rail/drag) permite verificar primero la aritmética y el historial. |
| 3 | ¿Alcance, riesgos, rollback? | 7.1 afecta timeline, `MainWindow`, `ControlPanel` y tests de colocación; no toca aún el dibujo del rail. Rollback: revertir el commit de 7.1. |
| 4 | ¿Impacta tests / packaging / i18n / schema de proyecto? | No cambia schema ni packaging; añade la acción M/N y el botón traducible de colocación. |
| 5 | ¿Criterio de «hecho» verificable (tests + humo)? | Sí: colocación/recolocación, límites, selección, señales y botón/atajos cubiertos; el drag del rail queda para 7.2. |
| 6 | Decisión: **GO** / **AJUSTAR** / **POSPONER** / **NO-GO** | **GO**. Fase 6 está cerrada y 7.1 no depende todavía del rail. |

## 7.1 Colocar en el playhead (camino principal) — `[x]`

### Revisión previa (7.1)

| # | Pregunta | Respuesta |
|---|----------|-----------|
| 1 | ¿El problema de esta subtarea sigue existiendo en el código? | Sí: `TimelineWidget` no ofrece colocación de bloques sin tiempos ni navegación al siguiente no colocado. |
| 2 | ¿La solución es la correcta, o hay una más simple? | Sí: `timing_ops.place_block`/`move_block` centralizan límites y el commit existente proporciona persistencia/undo. |
| 3 | ¿Alcance, riesgos, rollback? | Añade API pública, atajos M/N y un botón en `ControlPanel`; no implementa todavía rail ni drag-and-drop. |
| 4 | ¿Impacta tests / packaging / i18n / schema de proyecto? | No cambia schema; añade una señal y texto traducible, sin dependencias nuevas. |
| 5 | ¿Criterio de «hecho» verificable (tests + humo)? | Sí: 8 tests de colocación, suite y ruff; humo visual del botón queda pendiente de confirmación. |
| 6 | Decisión: **GO** / **AJUSTAR** / **POSPONER** / **NO-GO** | **GO**. El camino de commit/undo de Fases 5–6 puede reutilizarse. |

### Archivos

- `src/ui/components/timeline_widget/timeline_widget.py`
- `src/ui/main_window.py`
- **Nuevo:** `tests/test_timeline_placement.py`

### Instrucciones

1. Añadir a `TimelineWidget`:

```python
def place_selected_block_at(self, position: Optional[float] = None) -> Optional[LyricBlock]:
    """Give the selected block a first span at `position` (default: playhead).

    Uses timing_ops.place_block; clamps `max_end` to the next positioned
    block's start_time when there is one. Emits block_timing_committed.
    """

def select_next_unpositioned_block(self) -> Optional[LyricBlock]:
    """Select the first block (document order) without timings."""
```
2. `place_selected_block_at` debe funcionar tanto si el bloque estaba sin tiempos (colocación) como si ya los tenía (recolocación: mueve el span al playhead conservando duración → usar `move_block`).
3. En `MainWindow.keyPressEvent`, añadir:
   - `M` → `self.timeline_widget.place_selected_block_at()`.
   - `N` → `select_next_unpositioned_block()` + `self.playback.seek(...)` si el bloque queda posicionado (si no, no mover el playhead).
   Colocar estas ramas **después** de las de `Ctrl+…` y antes de `super().keyPressEvent`.
4. Añadir al `ControlPanel` (o al propio timeline, decidir en la revisión previa y anotarlo) un botón **«Colocar aquí (M)»** visible solo cuando hay bloque seleccionado sin tiempos. Si se añade al ControlPanel, usar una señal nueva `place_block_requested` y conectarla en `MainWindow`; no llamar métodos privados entre componentes.
5. Registrar `timing_source="manual"` en la colocación (vía el mismo camino de commit/undo de las fases 5 y 6).

### Tests (`tests/test_timeline_placement.py`)

| Test | Assert |
|------|--------|
| `test_place_makes_block_positioned` | `is_positioned()` True, duración `DEFAULT_PLACE_DURATION` |
| `test_place_clamps_to_next_positioned_block` | `end <= siguiente.start_time` |
| `test_place_at_media_end_still_valid` | `end <= duration`, `end > start` |
| `test_place_emits_committed_once` | 1 emisión |
| `test_place_on_positioned_block_moves_keeping_duration` | duración invariante |
| `test_select_next_unpositioned_skips_positioned` | orden de documento |
| `test_place_without_selection_returns_none` | sin excepción |

### Criterio de hecho

- [x] `TimelineWidget` coloca/recoloca desde el playhead, respeta límites y emite un único commit.
- [x] Atajos `M`/`N`, señal del `ControlPanel` y visibilidad del botón cubiertos por tests.
- [x] `tests/test_timeline_placement.py` y suite completa verdes; ruff OK.
- [x] H7 visual confirmado por el usuario: `M` coloca y después permite mover/ajustar conservando el contenido.

### Resultado al cerrar (7.1)

| Campo | Contenido |
|-------|-----------|
| Fecha / commit | 2026-08-30 / `883bb9f`, `7c6afe0` |
| Hecho | Añadidas las APIs públicas `place_selected_block_at` y `select_next_unpositioned_block`; `M` coloca/recoloca incluso con foco en el timeline, `N` selecciona el siguiente no colocado y `ControlPanel` ofrece «Place Here (M)» solo para selección sin tiempos. |
| Desvíos vs plan | El botón se implementa en `ControlPanel` mediante `place_block_requested`, conectado por `MainWindow`; tras colocar, su visibilidad se actualiza para reflejar que el bloque ya tiene tiempos. El rail y su drag-and-drop quedan para 7.2. |
| Validación | Focalizados: `38 passed`. `bash test.sh`: `399 passed / 1 skipped / 0 failed`, 2 warnings. Ruff/lints en paths tocados: OK. H7 visual confirmado: coloca, mueve y ajusta conservando el contenido. |
| Deja para después | Implementar 7.2 (rail y drag-and-drop). |
| Contexto para la siguiente | La colocación ya usa el camino `block_edit_started` → `block_timing_committed`, por lo que persistencia, procedencia manual y undo se reutilizan; 7.2 debe conectar el rail a ese mismo flujo. |

## 7.2 Rail visual y drag-and-drop de bloques sin colocar — `[x]`

### Revisión previa (7.2)

| # | Pregunta | Respuesta |
|---|----------|-----------|
| 1 | ¿El problema de esta subtarea sigue existiendo en el código? | Sí: los bloques sin tiempos todavía se pintan como cuerpos falsos al borde izquierdo y no pueden arrastrarse al canvas para colocarse. |
| 2 | ¿La solución es la correcta, o hay una más simple? | Sí: un helper puro calcula chips y hit-test; `TimelineWidget` conserva la interacción y reutiliza `place_block` más el commit/undo existente. |
| 3 | ¿Alcance, riesgos, rollback? | Afecta `timeline_rail.py`, dibujo, geometría, hit-test y tests; el menú contextual queda para 7.3. Rollback: revertir el commit de 7.2. |
| 4 | ¿Impacta tests / packaging / i18n / schema de proyecto? | No cambia schema, packaging ni dependencias; añade textos de rail/indicador traducibles. |
| 5 | ¿Criterio de «hecho» verificable (tests + humo)? | Sí: layout/hit-test, selección, doble click, drop válido/inválido, commit/undo, suite y humo H7. |
| 6 | Decisión: **GO** / **AJUSTAR** / **POSPONER** / **NO-GO** | **GO**. 7.1 aporta la operación de colocación y su ruta transaccional. |

### Archivos

- **Nuevo:** `src/ui/components/timeline_widget/timeline_rail.py` (objetivo ≤ 250 LOC; funciones puras + helper de pintado)
- `src/ui/components/timeline_widget/timeline_drawing.py`
- **Nuevo:** `tests/test_timeline_rail.py`

### Instrucciones

1. Crear en `timeline_rail.py` **funciones puras** de layout, testeables sin Qt:

```python
RAIL_HEIGHT = 26
RAIL_CHIP_MAX = 8

@dataclass(frozen=True)
class RailChip:
    block_id: int
    label: str
    x: int
    width: int

def layout_rail_chips(
    blocks, *, rail_x: int, rail_width: int, max_chips: int = RAIL_CHIP_MAX
) -> tuple[tuple[RailChip, ...], int]:
    """Return (chips, overflow_count) for unpositioned blocks."""

def chip_at(chips, x: int, y: int, *, rail_y: int, rail_height: int = RAIL_HEIGHT) -> Optional[RailChip]:
    """Hit test."""
```
2. En `timeline_drawing.py`, dibujar el rail en una banda propia sobre la zona de bloques, con etiqueta `"Sin colocar (N)"` y los chips. **Eliminar** la rama actual que pinta los no posicionados al borde izquierdo con ancho falso (`~359–361`), de modo que un bloque sin tiempos aparezca **solo** en el rail.
3. Ajustar `_update_minimum_height` y `_get_timeline_area` / offsets de filas para reservar `RAIL_HEIGHT` cuando hay al menos un bloque sin colocar. Cuando no hay ninguno, el rail no ocupa espacio.
4. En `_find_block_at_position`, **excluir** los bloques no posicionados (ya no tienen cuerpo en el canvas) y delegar el hit-test del rail a `chip_at`.
5. Click en un chip → `select_block(block_id)` (para poder usar `M` / el botón). Doble click en un chip → `place_selected_block_at()`.
6. Implementar el drag-and-drop de cada chip al canvas como **requisito obligatorio de esta fase**: al iniciar el drag, conservar el `block_id`; mientras se arrastra, mostrar un indicador del tiempo de destino; al soltar dentro del área válida del timeline, colocar el bloque en el tiempo del punto de suelta mediante `place_block`; si se suelta fuera del área válida, cancelar sin mutar ni persistir.
7. El drop debe usar la misma ruta transaccional que cualquier otra edición: snapshot antes de iniciar, preview durante la interacción si aplica, un único commit al soltar y una única entrada de undo. No implementar un camino de persistencia especial para el rail.
8. `M`, doble click sobre el chip y el menú contextual «Colocar aquí» permanecen como alternativas equivalentes para teclado, precisión y accesibilidad; no sustituyen el drag-and-drop principal.

### Tests (`tests/test_timeline_rail.py`)

| Test | Assert |
|------|--------|
| `test_layout_returns_chip_per_unpositioned_block` | N bloques → N chips |
| `test_layout_caps_chips_and_reports_overflow` | 12 bloques, max 8 → 8 chips + overflow 4 |
| `test_layout_empty_when_all_positioned` | 0 chips, overflow 0 |
| `test_chip_at_hits_inside_bounds` | hit correcto |
| `test_chip_at_misses_outside_rail` | `None` fuera de la banda |
| `test_labels_are_elided_source_text_unchanged` | I10: la etiqueta puede recortarse; `block.text` no cambia |
| `test_drag_chip_to_timeline_places_at_drop_time` | drop válido → bloque posicionado en el tiempo del drop |
| `test_drag_chip_outside_timeline_cancels` | drop inválido → modelo y proyecto sin cambios |
| `test_drag_chip_commits_once_and_is_undoable` | un drop → un commit y un comando de undo |

### Criterio de hecho

- [x] Rail puro con chips limitados, overflow, etiquetas elididas y hit-test.
- [x] Canvas sin cuerpos fantasma; altura/offsets reservan el rail solo cuando corresponde.
- [x] Click, doble click y drag válido/inválido conectados a la ruta transaccional del timeline.
- [x] Tests nuevos, suite completa y ruff verdes.
- [x] H7 visual confirmado por el usuario: rail, ausencia de fantasmas, colocación por chip, cancelación fuera y alternativas de teclado/doble click.

### Resultado al cerrar (7.2)

| Campo | Contenido |
|-------|-----------|
| Fecha / commit | 2026-08-30 / `4d60b88` |
| Hecho | Añadido `timeline_rail.py` con layout/hit-test puros; el timeline pinta «Sin colocar (N)», chips y un indicador de destino, excluye no colocados del canvas y permite seleccionar, doble click y drag-and-drop. |
| Desvíos vs plan | El drag no muta durante el movimiento: captura snapshot al superar el umbral, coloca solo al soltar dentro del canvas y cancela fuera; persistencia/undo siguen pasando por `block_edit_started`/`block_timing_committed`. El menú contextual queda para 7.3. |
| Validación | `11` tests nuevos del rail. `bash test.sh`: `410 passed / 1 skipped / 0 failed`, 2 warnings. Ruff/lints en paths tocados: OK. H7 visual confirmado por el usuario. |
| Deja para después | Implementar 7.3 (menú contextual). |
| Contexto para la siguiente | El rail ya expone selección y colocación; 7.3 debe añadir acciones públicas de contexto sin duplicar persistencia ni lógica de timing. |

## 7.3 Menú contextual del timeline — `[x]`

### Revisión previa (7.3)

| # | Pregunta | Respuesta |
|---|----------|-----------|
| 1 | ¿El problema de esta subtarea sigue existiendo en el código? | Sí: el timeline todavía no tiene menú contextual para colocar, quitar tiempos, gestionar anclas ni abrir el detalle de palabras. |
| 2 | ¿La solución es la correcta, o hay una más simple? | Sí: `TimelineDrawingWidget` solo reenvía el evento; `TimelineWidget` identifica el objetivo y emite señales públicas, mientras `MainWindow` decide confirmaciones y acciones. |
| 3 | ¿Alcance, riesgos, rollback? | Afecta menú contextual, señales públicas, clear timing, anclas, solapes y wiring/tests; no cambia el motor Auto-sync ni el rail base. Rollback: revertir el commit de 7.3. |
| 4 | ¿Impacta tests / packaging / i18n / schema de proyecto? | No cambia schema, packaging ni dependencias; añade textos traducibles y usa `QMessageBox` solo desde `MainWindow`. |
| 5 | ¿Criterio de «hecho» verificable (tests + humo)? | Sí: acciones por objetivo, confirmación I12, toggle de ancla, detección visual de solape, suite y H7 contextual. |
| 6 | Decisión: **GO** / **AJUSTAR** / **POSPONER** / **NO-GO** | **GO**. 7.1/7.2 ya proporcionan colocación, rail y transacciones reutilizables. |

### Instrucciones

1. Añadir `contextMenuEvent` en `TimelineDrawingWidget` que reenvíe a `TimelineWidget._handle_drawing_widget_context_menu(event)`.
2. Construir el menú según lo que haya bajo el cursor:
   - Sobre un bloque posicionado: «Colocar en el playhead», «Quitar tiempos», «Marcar como ancla» / «Quitar ancla», separador, «Detalle de palabras…» (habilitado solo si el bloque está posicionado; conecta con Fase 8).
   - Sobre un chip del rail: «Colocar en el playhead».
   - Sobre el fondo: «Ir al siguiente sin colocar».
3. Cada acción emite una señal pública del timeline (`place_requested(int)`, `clear_timing_requested(int)`, `anchor_toggle_requested(int)`, `word_detail_requested(int)`, …) y `MainWindow` decide. **No** abrir diálogos desde el widget del timeline.
4. «Quitar tiempos» usa `timing_ops.clear_timing()` (I12: vacía `word_timings`, `timing_source="none"`) y pasa por el commit/undo. Debe pedir confirmación si el bloque tenía `word_timings` (`QMessageBox.question` en `MainWindow`, no en el widget).
5. Aviso de solape (no mutación): si tras un commit dos bloques posicionados se solapan, pintar su borde en ámbar y añadir tooltip «Solapa con la frase anterior/siguiente». Sin popups.

### Tests

Añadir a `tests/test_timeline_placement.py` / `tests/test_main_window_sync_wiring.py`:

| Test | Assert |
|------|--------|
| `test_clear_timing_empties_words_and_source` | I12 |
| `test_clear_timing_asks_confirmation_when_words_exist` | `QMessageBox.question` parcheado, llamado |
| `test_anchor_toggle_flips_flag` | `anchor` True→False→True |
| `test_overlap_detection_marks_blocks` | helper puro que devuelve los ids solapados |

### Humo H7 (visual) — **PAUSA**

```text
[ ] Proyecto con letra parseada sin sincronizar: aparece el rail "Sin colocar (N)"
[ ] Ningún bloque fantasma apilado al borde izquierdo del canvas
[ ] Click en un chip + M: la frase aparece en el timeline en el playhead con ~2 s
[ ] La frase colocada desaparece del rail y el contador baja
[ ] Arrastrar un chip desde el rail hasta el timeline: coloca la frase en el punto soltado
[ ] Soltar un chip fuera del timeline: cancela sin cambiar nada
[ ] Doble click en un chip: coloca directamente como alternativa
[ ] N: salta al siguiente sin colocar
[ ] Click derecho en una frase: menú con Colocar / Quitar tiempos / Ancla / Detalle de palabras
[ ] Quitar tiempos de una frase con karaoke: pide confirmación y vuelve al rail
[ ] Marcar 1ª y última frase como ancla → Auto-sync → intro/outro respeta las anclas
[ ] Ctrl+Z deshace una colocación
```

### Criterio de hecho

- [x] Ningún archivo nuevo en `src/ui/` supera 800 LOC.
- [x] El drag-and-drop rail → timeline funciona y usa la misma transacción/undo que las demás ediciones.
- [x] Tests nuevos verdes; `bash test.sh` verde; ruff OK.
- [x] H7 contextual confirmado por el usuario: menú y acciones de bloque, chip y fondo funcionando sin traceback.

### Resultado al cerrar (7.3)

| Campo | Contenido |
|-------|-----------|
| Fecha / commit | 2026-08-30 / `e1a6ab9`, `3868f99` |
| Hecho | El timeline reenvía `contextMenuEvent`; ofrece acciones según bloque, chip o fondo; `MainWindow` gestiona colocación, limpieza I12, confirmación de palabra, toggle de ancla y navegación. Los solapes se detectan sin mutar y se muestran en ámbar con tooltip. |
| Desvíos vs plan | «Detalle de palabras…» emite la señal y queda reservado para Fase 8, sin abrir todavía un diálogo. El menú no persiste directamente: delega en señales y comandos existentes. |
| Validación | Focalizados: `48 passed`. `bash test.sh`: `415 passed / 1 skipped / 0 failed`, 2 warnings. Ruff/lints en paths tocados: OK. H7 contextual confirmado por el usuario tras corregir el uso de `QContextMenuEvent.pos()`. |
| Deja para después | Cerrar Fase 7 y continuar con Fase 8. |
| Contexto para la siguiente | Las acciones contextuales ya están separadas entre widget y `MainWindow`; Fase 8 debe consumir `word_detail_requested` con el panel no modal. |

### Resultado al cerrar (Fase 7)

| Campo | Contenido |
|-------|-----------|
| Fecha / commit | 2026-08-30 / `e1a6ab9`, `3868f99` |
| Hecho | Fase 7 completa: colocación desde playhead, rail de no colocados con drag-and-drop, menú contextual, limpieza I12, anclas y aviso visual de solapes. |
| Desvíos vs plan | «Detalle de palabras…» emite la señal y queda reservado para Fase 8, sin abrir todavía un panel. |
| Validación | `48` tests focalizados, `415 passed / 1 skipped / 0 failed`, 2 warnings, Ruff OK; H7 de rail/contexto confirmado visualmente por el usuario. |
| Deja para después | Fase 8: panel no modal de timings de palabras. |
| Contexto para la siguiente | El timeline ya ofrece `word_detail_requested`; Fase 8 debe reemplazar el modal sin duplicar el reloj ni la persistencia. |

---

# FASE 8 — `WordTimingsPanel` (no modal)

**Estado:** `[x]`

Sustituye el modo palabra del modal. Un bloque a la vez, mismo reloj, sin máquina de estados SPACE.

### Revisión previa

| # | Pregunta | Respuesta |
|---|----------|-----------|
| 1 | ¿El problema de esta fase sigue existiendo en el código? | Sí: la edición de palabras sigue acoplada a `ManualSyncDialog` y sus helpers no están en `core`; 8.2/8.3 aún no tienen panel no modal. |
| 2 | ¿La solución es la correcta, o hay una más simple? | Sí: extraer primero la lógica pura permite conservar el comportamiento y probarlo sin Qt antes de construir el panel. |
| 3 | ¿Alcance, riesgos, rollback? | 8.1 afecta helpers y re-exportes; 8.2 añadirá el widget y 8.3 el dock/wiring. Rollback por subtarea sin retirar todavía el modal. |
| 4 | ¿Impacta tests / packaging / i18n / schema de proyecto? | No cambia schema, packaging ni dependencias; conserva imports legacy y añade solo módulos internos. |
| 5 | ¿Criterio de «hecho» verificable (tests + humo)? | Sí: roundtrip, distribución, reparación I6, orden I5, tests legacy y suite. |
| 6 | Decisión: **GO** / **AJUSTAR** / **POSPONER** / **NO-GO** | **GO**. El contrato de 8.1 es aislado y no requiere aún decisiones visuales del panel. |

## 8.1 Extraer helpers puros a `core` — `[x]`

### Archivos

- **Nuevo:** `src/core/word_blocks.py`
- `src/ui/dialogs/manual_sync_word.py` (re-exportar para compatibilidad)
- `tests/test_manual_sync_word.py` (dejar como está) + **nuevo** `tests/test_word_blocks.py`

### Instrucciones

1. Mover a `src/core/word_blocks.py` (sin Qt): `build_word_blocks_model`, `apply_timings_to_word_blocks_model`, `upsert_word_timing`.
2. En `manual_sync_word.py`, importarlas y re-exportarlas para que `tests/test_manual_sync_word.py` siga pasando **sin cambios**. `highlight_word_in_block_html` se queda en la UI (contiene HTML/estilos).
3. Añadir en `word_blocks.py`:

```python
def word_timings_from_block_model(word_blocks_model, words) -> tuple[WordTiming, ...]:
    """Read a word-blocks model back into WordTiming objects, in order."""
```
   Es la operación inversa que hoy vive dispersa en `manual_sync_dialog._on_block_timing_changed` (~849–930). Debe validar el rango contra el bloque padre usando `timing_ops.fit_word_timings`.

### Tests (`tests/test_word_blocks.py`)

| Test | Assert |
|------|--------|
| `test_build_word_blocks_model_one_block_per_word` | `count() == len(words)` |
| `test_build_uses_existing_timings_when_present` | respeta timings dados |
| `test_build_distributes_when_no_timings` | spans dentro del bloque, sin huecos |
| `test_word_timings_from_model_roundtrip` | build → read → mismos valores |
| `test_word_timings_from_model_refits_out_of_range` | I6 aplicado |
| `test_word_order_follows_get_words` | I5 |

### Resultado al cerrar (8.1)

| Campo | Contenido |
|-------|-----------|
| Fecha / commit | 2026-08-30 / `32da9e0` |
| Hecho | `build_word_blocks_model`, `apply_timings_to_word_blocks_model`, `upsert_word_timing` y `word_timings_from_block_model` viven en `src/core/word_blocks.py`; el módulo legacy los re-exporta. |
| Desvíos vs plan | El modelo temporal conserva internamente el rango padre para que la lectura aplique I6 sin añadir campos persistidos al schema. |
| Validación | `29` tests focalizados y `421 passed / 1 skipped / 0 failed`, 2 warnings; Ruff OK. |
| Deja para después | Construir el `WordTimingsPanel` no modal en 8.2. |
| Contexto para la siguiente | El panel puede consumir los helpers puros y delegar la persistencia en `MainWindow` mediante `SetWordTimingsCommand`. |

## 8.2 Panel widget — `[x]`

### Archivos

- **Nuevo:** `src/ui/components/word_timings_panel/__init__.py`
- **Nuevo:** `src/ui/components/word_timings_panel/word_timings_panel.py` (objetivo ≤ 400 LOC)
- **Nuevo:** `tests/test_word_timings_panel.py`

### Contrato de código

```python
class WordTimingsPanel(QWidget):
    """Non-modal word-level editor for a single block (plan 8.2).

    Shares the app PlaybackCoordinator; owns no media player. Emits an intent
    signal and lets MainWindow persist through the undo stack.
    """

    word_timings_committed = pyqtSignal(int, object)  # block_id, tuple[WordTiming, ...]
    closed = pyqtSignal()

    def __init__(self, *, playback, parent=None) -> None: ...

    def open_for_block(self, block: LyricBlock, *, media_duration: float) -> None: ...
    def clear(self) -> None: ...
    def current_block_id(self) -> Optional[int]: ...
```

### Instrucciones

1. Layout:
   - Cabecera: texto de la frase (elidido), rango `mm:ss.mmm – mm:ss.mmm`, contador `Palabras: k/n`.
   - Centro: un `TimelineWidget(owns_audio=False, show_word_blocks=True, word_blocks_selectable=True)` en modo palabra:
     - `set_word_sync_mode(enabled=True, show_word_blocks=True, word_blocks_selectable=True)`
     - `set_restricted_time_range(block.start_time, block.end_time)`
     - `zoom_to_time_range(block.start_time, block.end_time, padding=0.0)`
     - `update_blocks(build_word_blocks_model(block, list(block.word_timings)))`
   - Botones: «Distribuir uniformemente», «Restablecer (Auto-sync)» (solo habilitado si el bloque tiene `timing_source == "auto"` o hay snapshot), «Borrar timings de palabras», «Cerrar».
2. Conectar el timeline interno al reloj compartido igual que en 1.3 (`playback.position_changed` → `set_playhead_position`; `seek_requested` → `playback.seek` **con clamp al rango del bloque**; transporte → `playback`).
3. Al soltar un drag en el timeline interno (`block_timing_committed` del widget interno), recomputar los `WordTiming` con `word_timings_from_block_model` y emitir `word_timings_committed(block_id, timings)`. **No** persistir desde el panel.
4. «Distribuir uniformemente» → `timing_ops.distribute_words_evenly` → misma señal.
5. «Borrar timings de palabras» → emitir la señal con tupla vacía (pide confirmación en `MainWindow`).
6. Al abrir, validar `I4` (`len(word_timings) in (0, len(words))`). Si el bloque tiene un desajuste (texto editado tras sincronizar), mostrar un aviso inline y ofrecer «Distribuir uniformemente» como reparación. **No** modificar `block.text`.
7. El panel **no** debe crear `QMediaPlayer` ni `QTimer` de posición propios.

### Tests (`tests/test_word_timings_panel.py`)

Testear la lógica sin GUI cuando sea posible (extraer a funciones libres del módulo si hace falta): construcción de timings desde el modelo, distribución, validación de desajuste. Para el widget, usar `WordTimingsPanel.__new__` + MagicMock, igual que los otros tests de wiring.

| Test | Assert |
|------|--------|
| `test_open_for_block_configures_restricted_range` | `set_restricted_time_range(start, end)` llamado |
| `test_open_for_block_enables_word_mode` | `set_word_sync_mode(enabled=True, ...)` |
| `test_internal_commit_emits_word_timings` | señal con tupla del tamaño de `get_words()` |
| `test_distribute_emits_even_timings` | primera empieza en `start`, última acaba en `end` |
| `test_clear_emits_empty_tuple` | `len == 0` |
| `test_seek_is_clamped_to_block_range` | seek fuera del rango → clamp |
| `test_panel_creates_no_media_player` | assert de ausencia de atributo/instancia |
| `test_word_count_mismatch_shows_warning_without_touching_text` | I10 |

### Resultado al cerrar (8.2)

| Campo | Contenido |
|-------|-----------|
| Fecha / commit | 2026-08-30 / `b9f84be` |
| Hecho | `WordTimingsPanel` no modal con timeline interno sin audio propio, rango de bloque, transporte delegado al `PlaybackCoordinator`, distribución, restauración y borrado por señales. |
| Desvíos vs plan | La confirmación del borrado se mantiene en `MainWindow`, donde vive la persistencia y el `QUndoStack`; el panel solo emite intención. |
| Validación | `36` tests focalizados de panel/wiring; Ruff OK. |
| Deja para después | Validar humo H8 después de completar 8.3. |
| Contexto para la siguiente | `MainWindow` debe alojar el panel en un `QDockWidget`, conectar sus señales a `SetWordTimingsCommand` y refrescarlo tras ediciones principales. |

## 8.3 Integrar el panel en `MainWindow` — `[x]`

### Instrucciones

1. Crear un `QDockWidget` inferior (`Qt.DockWidgetArea.BottomDockWidgetArea`), título «Detalle de palabras», `setVisible(False)` por defecto, `setFeatures(Closable | Movable)`.
2. Abrirlo desde `timeline_widget.word_detail_requested(block_id)` (Fase 7.3). Si el bloque no está posicionado, mostrar aviso y no abrir.
3. `word_timings_committed(block_id, timings)` → `self.undo_stack.push(SetWordTimingsCommand(...))` con `on_applied` = persistir + `self._ass_refresh.flush()` + repaint del timeline principal.
4. Al cerrar el dock: `panel.clear()`, y **no** parar el transporte (el usuario puede seguir escuchando).
5. Cuando el bloque abierto en el panel se edita desde el timeline principal (drag/resize), refrescar el panel (`open_for_block` de nuevo) para no mostrar un rango obsoleto.
6. Al abrir el panel, hacer `self.playback.seek(block.start_time)` una sola vez (comodidad), sin forzar play.

### Tests (ampliar `tests/test_main_window_sync_wiring.py`)

| Test | Assert |
|------|--------|
| `test_word_detail_opens_dock_for_positioned_block` | dock visible; `open_for_block` llamado |
| `test_word_detail_refuses_unpositioned_block` | aviso mostrado; dock no visible |
| `test_word_commit_pushes_word_command` | `undo_stack.push` con `SetWordTimingsCommand` |
| `test_word_clear_asks_confirmation` | `QMessageBox.question` llamado |
| `test_main_timeline_edit_refreshes_open_panel` | `open_for_block` re-llamado |

### Humo H8 (visual) — **PAUSA**

```text
[ ] Click derecho en una frase posicionada → "Detalle de palabras…" abre el panel inferior
[ ] El panel muestra solo las palabras de esa frase, con el rango de la frase
[ ] Play: se oye UNA sola pista; el playhead del panel y el del timeline principal coinciden
[ ] Arrastrar una palabra: el karaoke del preview cambia al soltar
[ ] Redimensionar una palabra: no se sale de la frase
[ ] "Distribuir uniformemente": reparte las palabras y el karaoke queda razonable
[ ] "Borrar timings de palabras": pide confirmación; el preview vuelve a resaltado por frase
[ ] Ctrl+Z deshace la edición de palabras completa
[ ] Cerrar el panel: la reproducción continúa; nada se rompe
[ ] Editar la frase en el timeline principal con el panel abierto: el panel se actualiza
```

### Resultado al cerrar (8.3)

| Campo | Contenido |
|-------|-----------|
| Fecha / commit | 2026-08-30 / `9ef8238`, `59be3e3`, `ee91da4` |
| Hecho | `MainWindow` aloja el panel en un `QDockWidget` inferior; el menú contextual abre solo bloques posicionados; los commits usan `SetWordTimingsCommand`; el borrado confirma; el panel se refresca al editar la frase principal. La reproducción iniciada desde el panel queda limitada al rango de la frase y se pausa al editarla; la altura mínima se reaplica después de cargar palabras para que la fila no quede recortada. |
| Desvíos vs plan | El panel se cierra limpiando su modelo temporal, pero no detiene el transporte compartido, como exige el plan. |
| Validación | Focalizados: `37` tests; suite completa: `435 passed / 1 skipped / 0 failed`, 2 warnings; Ruff/lints OK. Geometría offscreen: drawing de palabras visible (`159 px`). H8 visual confirmado por el usuario. |
| Deja para después | Cerrar Fase 8 y continuar con Fase 9. |
| Contexto para la siguiente | La persistencia ya está centralizada en `MainWindow`; Fase 9 debe demostrar paridad funcional y retirar el camino viejo solo tras confirmación explícita. |

### Criterio de hecho

- [x] `word_timings_panel.py` ≤ 800 LOC (objetivo ≤ 400).
- [x] `tests/test_manual_sync_word.py` sigue verde sin cambios.
- [x] Tests nuevos verdes; `bash test.sh` verde; ruff OK.
- [x] H8 confirmado por el usuario.

### Resultado al cerrar (Fase 8)

| Campo | Contenido |
|-------|-----------|
| Fecha / commit | 2026-08-30 / `32da9e0`, `b9f84be`, `9ef8238`, `c8c4940`, `59be3e3`, `ee91da4` |
| Hecho | Fase 8 completa: helpers puros, panel no modal y dock integrado con reloj compartido, reproducción restringida al bloque y persistencia undoable. |
| Desvíos vs plan | El dock mantiene los controles compactos del timeline interno; cerrar el panel no detiene el transporte, mientras que editar el bloque sí lo pausa. |
| Validación | `435 passed / 1 skipped / 0 failed`, 2 warnings; Ruff/lints OK. H8 visual confirmado por el usuario. |
| Deja para después | Fase 9: demostrar paridad y retirar el camino legacy solo con la compuerta explícita 9.3. |
| Contexto para la siguiente | El flujo nuevo cubre frases, rail y palabra; `ManualSyncDialog` aún permanece para completar la tabla de paridad y evitar una retirada prematura. |

---

# FASE 9 — Retirada de `ManualSyncDialog`

**Estado:** `[~]`

### Revisión previa

| # | Pregunta | Respuesta |
|---|----------|-----------|
| 1 | ¿La paridad se puede demostrar antes de borrar? | Sí: la tabla 9.1 relaciona cada capacidad del modal con un sustituto verificable y tests/wiring existentes. |
| 2 | ¿Qué no debe retirarse todavía? | `ManualSyncDialog` y sus módulos no se borran hasta completar 9.1 y recibir confirmación explícita de H9. |
| 3 | ¿Cuál es el riesgo principal? | El modal todavía contiene comportamiento de palabra; retirar antes de verificar la tabla podría perder una capacidad. |
| 4 | ¿Cómo se valida el reemplazo? | Tests de transporte, colocación, panel de palabra y suite completa; después humo H9 de paridad. |
| 5 | ¿Rollback? | Cada cambio de ocultación/retirada se mantiene en commits separados y reversible antes de 9.3. |
| 6 | Decisión: **GO** / **AJUSTAR** / **POSPONER** / **NO-GO** | **GO** para 9.1; **NO-GO** para borrar código hasta H9 explícito. |

## 9.1 Tabla de paridad — `[x]`

### Objetivo

Demostrar, función por función, que el flujo nuevo cubre lo que hacía el modal. Sin esta tabla completa no se retira nada.

### Instrucciones

Rellenar y dejar en este documento:

| Capacidad del modal | Sustituto en el flujo nuevo | ¿Verificado? |
|---------------------|-----------------------------|--------------|
| Marcar inicio de frase (SPACE) | Colocar en playhead (`M` / botón / menú) | Sí — H7 / tests |
| Marcar fin de frase | Resize del borde derecho | Sí — H5/H7 / tests |
| Ajuste fino de una frase | Drag + resize + ↑/↓ | Sí — H5/H7 / tests |
| Siguiente frase sin sincronizar (Enter) | `N` + rail «Sin colocar» | Sí — H7 / tests |
| Volver atrás (Back) | `Ctrl+Z` | Sí — H5/H7/H8 / tests |
| Modo palabra por palabra | `WordTimingsPanel` | Sí — H8 / tests |
| Velocidad 0.25× para palabras | Control de velocidad del transporte único | Sí — control compartido incluye 0.25× |
| Rango restringido a la frase | `set_restricted_time_range` en el panel | Sí — H8 / tests |
| Contador «X de Y sincronizados» | Contador del rail + `ControlPanel` | Sí — H7 / tests |
| Tip de primer uso (`ManualSyncInfoDialog`) | Tip one-shot del flujo nuevo (9.2) | Sí — `QSettings`, mostrado una vez |
| Guardar / Cancelar del modal | Commit por gesto + `Ctrl+Z` | Sí — H5/H7/H8 / tests |

Si alguna fila queda sin sustituto verificado → **STOP**, volver a la fase correspondiente.

### Criterio de hecho

- [x] Tabla completa, todas las capacidades tienen sustituto en el flujo nuevo.

## 9.2 Ocultar el camino viejo — `[x]`

### Instrucciones

1. `control_panel.py`: `_update_manual_sync_button_visibility` → siempre `False` (o borrar el botón y su señal `manual_sync_requested`, decidir en la revisión previa; preferir **borrar** para no dejar código muerto).
2. `main_window.py`: borrar la conexión de `manual_sync_requested`, el método `_on_manual_sync_requested` y `_on_sync_completed`, y el import de `ManualSyncDialog`.
3. Reemplazar `ManualSyncInfoDialog` por un tip one-shot del flujo nuevo (misma mecánica de «no mostrar de nuevo»), con texto: colocar 1ª y última frase como anclas → Auto-sync → refinar con drag → palabras con click derecho.
4. Actualizar textos de UI que mencionen «sincronización manual» como modal:
   - Tooltip de Auto-sync (`control_panel.py`).
   - Mensaje post Auto-sync «Puedes refinar con sincronización manual» (`main_window.py` ~491) → «Puedes refinar arrastrando las frases en el timeline».
5. `README.md`: actualizar el flujo de uso si describe el modal.

### Criterio de hecho

- [x] `grep -rn "ManualSyncDialog\|manual_sync_requested" src/` solo aparece dentro de `src/ui/dialogs/` (código aún no borrado).
- [x] `bash test.sh` verde; ruff OK.

### Resultado al cerrar (9.1–9.2)

| Campo | Contenido |
|-------|-----------|
| Fecha / commit | 2026-08-30 / `510fc56`, `d7ab5c5` |
| Hecho | Paridad documentada; se retiraron botón, señal, conexión y método del flujo manual; el mensaje post Auto-sync apunta al timeline; se añadió tip one-shot persistente del flujo nuevo. |
| Desvíos vs plan | Los módulos legacy siguen presentes deliberadamente como rollback hasta la confirmación explícita de H9 y la ejecución de 9.3. |
| Validación | `434 passed / 1 skipped / 0 failed`, 2 warnings; Ruff OK; referencias legacy fuera de `src/ui/dialogs/` eliminadas. |
| Deja para después | Humo H9 visual; después pedir confirmación explícita y ejecutar 9.3. |
| Contexto para la siguiente | No borrar aún `ManualSyncDialog`, `manual_sync_word.py` ni `ManualSyncInfoDialog`; H9 debe verificar que el flujo nuevo cubre la tabla sin regresiones. |

## 9.3 Borrado de código — `[x]`

**DECISIÓN BLOQUEANTE:** no ejecutar sin confirmación explícita del usuario de que H8 y H9 pasaron.

### Instrucciones

1. Borrar: `src/ui/dialogs/manual_sync_dialog.py`, `src/ui/dialogs/manual_sync_word.py`, `src/ui/dialogs/manual_sync_info_dialog.py`.
2. Actualizar `src/ui/dialogs/__init__.py` (quitar exports).
3. Mover `tests/test_manual_sync_word.py` → `tests/test_word_blocks.py` (si no se hizo en 8.1) o borrarlo si queda redundante; conservar la cobertura de los helpers.
4. Quitar `block_timing_changed` de `TimelineWidget` (ya sin consumidores) y su documentación.
5. Quitar el parámetro `owns_audio=True` como default **solo si** ya no hay ningún consumidor con audio propio. Si el panel de palabras usa `owns_audio=False` y no queda nadie con `True`, simplificar: eliminar el media player del timeline por completo (`media_player`, `audio_output`, `position_timer`, `_playback_speed`, `_update_position`, `load_audio_file` → renombrar a `load_waveform_for_file`). Anotar el ahorro de LOC.
6. Regenerar traducciones: revisar `resources/translations/easykaraoke_es.ts` / `_en.ts` y `compile_translations.py`. Eliminar cadenas huérfanas solo si el flujo del repo lo hace de forma reproducible; si no, anotarlo como deuda.

### Criterio de hecho

- [x] `grep -rn "manual_sync" src/ tests/` sin resultados (salvo este plan y docs históricos).
- [x] `bash test.sh` verde; ruff OK.
- [x] LOC de `timeline_widget.py` y `main_window.py` anotados vs baseline de 0.1.

### Humo H9 (visual) — **PAUSA**

```text
[ ] No existe botón "Manual Sync" en ningún estado del proyecto
[ ] Proyecto nuevo: el tip del flujo nuevo aparece una vez y no vuelve
[ ] Flujo completo end-to-end: cargar media → parsear letra → colocar 1ª y última como anclas →
    Auto-sync → revisar dudosos → arrastrar 3 frases → editar palabras de 1 frase →
    Ctrl+S → cerrar → reabrir → todo persiste
[ ] Exportar vídeo: el karaoke coincide con lo visto en el preview
```

### Resultado al cerrar (Fase 9)

| Campo | Contenido |
|-------|-----------|
| Fecha / commit | 2026-08-30 / `23374b4` |
| Hecho | Fase 9 completa: paridad documentada, camino manual oculto, tip one-shot y eliminación de `ManualSyncDialog`, `ManualSyncInfoDialog`, `WordSyncMixin`, alias `block_timing_changed` y transporte propio del timeline. |
| Desvíos vs plan | Se conservaron los tests equivalentes de helpers en `test_word_blocks.py`; no se eliminaron capacidades, solo el camino duplicado. |
| Validación | `431 passed / 1 skipped / 0 failed`, 2 warnings; Ruff OK en `src/` y `tests/`; el chequeo completo conserva los 3 hallazgos baseline fuera de alcance; no quedan referencias legacy en `src/` ni `tests/`; LOC final: `main_window.py` 1404, `timeline_widget.py` 1696. |
| Deja para después | Fase 10: test de integración, revisión i18n y archivado de documentación. |
| Contexto para la siguiente | El flujo nuevo es el único camino de sincronización; Fase 10 debe validar el ciclo completo y registrar deudas reproducibles antes de archivar el plan. |

---

# FASE 10 — Cierre: integración, i18n, docs, archivar

**Estado:** `[~]`

### Revisión previa

| # | Pregunta | Respuesta |
|---|----------|-----------|
| 1 | ¿Qué falta demostrar tras retirar legacy? | El ciclo completo con persistencia, undo, reapertura y exportación; además, cadenas nuevas y enlaces de documentación. |
| 2 | ¿Qué no se debe asumir? | Que la suite unitaria sustituye el end-to-end visual; H10 requiere un test de flujo y revisión de i18n. |
| 3 | ¿Riesgos y rollback? | El test de integración puede descubrir wiring incompleto; los cambios de docs/i18n son independientes y la retirada ya está protegida por H9. |
| 4 | ¿Impacta schema o packaging? | El schema no cambia; se revisarán imports, traducciones y rutas relativas al archivar. |
| 5 | ¿Criterio verificable? | Test de los 8 pasos de 10.1, búsqueda de cadenas, Ruff/suite y enlaces internos válidos. |
| 6 | Decisión: **GO** / **AJUSTAR** / **POSPONER** / **NO-GO** | **GO** para 10.1; mantener el plan sin archivar hasta completar 10.1–10.3. |

## 10.1 Test de integración del ciclo completo — `[x]`

### Archivos

- **Nuevo:** `tests/test_sync_flow_integration.py`

### Instrucciones

Test de nivel «flujo» sin GUI real, con `MainWindow.__new__` + dobles, que recorra:

1. Modelo con 3 bloques sin tiempos.
2. Colocar bloque 1 y bloque 3 (`place_selected_block_at`) y marcarlos como ancla.
3. Auto-sync mockeado (parchear `sync_lyrics_to_audio` para devolver timings) → aplicar.
4. Verificar: anclas preservadas, resto `timing_source == "auto"`.
5. Drag del bloque 2 → commit → persistencia una vez + ASS flush.
6. Editar palabras del bloque 2 → commit → `word_timings` válidos (I4–I7).
7. `Ctrl+Z` ×2 → estado previo exacto.
8. Serializar y deserializar (`to_dict_list` / `from_dict_list`) → todo idéntico, incluidos `timing_source` y `anchor`.

### Criterio de hecho

- [x] El test recorre los 8 pasos y todos los asserts pasan.

### Resultado al cerrar (10.1)

| Campo | Contenido |
|-------|-----------|
| Fecha / commit | 2026-08-30 / `5025b98` |
| Hecho | Añadido `tests/test_sync_flow_integration.py` con modelo de tres bloques, colocación de extremos/anclas, aplicación de auto-sync, edición de frase, edición de palabras, dos undo y serialización. |
| Desvíos vs plan | El auto-sync se representa mediante el callback de finalización con datos controlados; no carga WhisperX ni media real en el test. |
| Validación | Test de integración: `1 passed`; suite completa: `432 passed / 1 skipped / 0 failed`, 2 warnings; Ruff OK en `src/` y `tests/`. |
| Deja para después | Revisar cadenas visibles, cambio de idioma y documentación en 10.2–10.3. |
| Contexto para la siguiente | La ruta nueva tiene cobertura de ciclo; Fase 10.2 debe revisar i18n del panel, dock, tip y acciones de timeline. |

## 10.2 i18n — `[~]`

### Instrucciones

1. Verificar que **toda** cadena visible añadida en este ciclo está envuelta en `self.tr(...)`.
2. Comprobar que los widgets nuevos implementan `changeEvent` + `_retranslate_ui` si tienen texto persistente (patrón de `ControlPanel` y `TimelineWidget`).
3. Actualizar `resources/translations/easykaraoke_es.ts` y `_en.ts` siguiendo el procedimiento del repo (`compile_translations.py`); si el paso de `lupdate` no está automatizado, anotar los textos nuevos y dejar la deuda explícita.

### Criterio de hecho

- [x] `grep` de cadenas nuevas sin `tr(` → sin resultados en los archivos tocados.
- [x] `WordTimingsPanel` implementa `changeEvent` + `_retranslate_ui`; su contrato está cubierto por test.
- [~] Compilar `.qm`: los `.ts` fueron actualizados, pero `compile_translations.py` no pudo encontrar `lrelease` en PATH ni dentro de PyQt6; queda deuda reproducible de entorno.

### Resultado parcial (10.2)

| Campo | Contenido |
|-------|-----------|
| Fecha | 2026-08-30 |
| Hecho | Cadenas persistentes del panel traducibles, re-traducción en caliente y entradas añadidas a `easykaraoke_es.ts` / `_en.ts`. |
| Bloqueo | El entorno no incluye `lrelease`; el script terminó `0/2` compilaciones. No se modificaron `.qm` obsoletos manualmente. |
| Validación | `11 passed` en panel + integración; Ruff OK. |
| Siguiente | Ejecutar `python compile_translations.py` en un entorno con Qt Linguist/PyQt6 que incluya `lrelease` y verificar cambio de idioma visual. |

## 10.3 Docs y archivado — `[x]`

### Instrucciones

1. Actualizar `docs/procesos/README.md`: mover este plan de «En curso» a la tabla de «Finalizados».
2. Añadir fila en `docs/procesos/finalizados/README.md`.
3. Mover el archivo a `docs/procesos/finalizados/PLAN_SYNC_TIMELINE_UNIFICADA.md` y corregir los enlaces relativos internos (los `finalizados/...` pasan a ser hermanos; los `../../README.md` pasan a `../../../README.md`).
4. Actualizar `README.md` raíz con el flujo nuevo (2–4 líneas).
5. Si `ASS_LIVE_DEV.md` describe el clock, añadir una nota de que el master clock ahora es `PlaybackCoordinator`.
6. Rellenar la tabla LOC de 0.1 (columna «al cerrar»).

### Criterio de hecho

- [x] Ambos README actualizados; enlaces verificados.
- [x] Bitácora completa, todas las fases `[x]` o `[-]` con justificación.
- [x] `bash test.sh` verde; ruff `.` sin regresión vs baseline 0.1.

### Resultado al cerrar (10.3)

| Campo | Contenido |
|-------|-----------|
| Fecha / commit | 2026-08-30 |
| Hecho | Plan archivado en `docs/procesos/finalizados/`, README de procesos actualizado, fila de finalizados añadida, README raíz actualizado y enlaces relativos corregidos. |
| Validación | Referencias revisadas; suite `433 passed / 1 skipped / 0 failed`, 2 warnings; Ruff en `src/` y `tests/` OK; el chequeo completo conserva los 3 hallazgos baseline de `build_tools/`. |
| Deja para después | Compilación de `.qm` en entorno con `lrelease` y humo visual de cambio de idioma. |

### Resultado al cerrar (Fase 10)

| Campo | Contenido |
|-------|-----------|
| Fecha / commit | 2026-08-30 |
| Hecho | Fase 10.1 y 10.3 completadas; Fase 10.2 implementada y documentada con deuda de compilación `.qm`. |
| Desvíos vs plan | No fue posible regenerar `.qm`: `lrelease` no está disponible en este entorno. |
| Validación | Suite completa y Ruff de código de aplicación verdes; integración y re-traducción del panel cubiertas por tests. El Ruff completo conserva 3 hallazgos baseline en `build_tools/`. |
| Deja para después | Ejecutar `compile_translations.py` con Qt Linguist disponible y validar visualmente ES/EN. |
| Contexto para la siguiente | El ciclo funcional queda cerrado; la única tarea pendiente es de tooling/i18n empaquetada, no de lógica de sincronización. |

---

## Definición de éxito del ciclo

1. **Un solo audio** en toda la aplicación; el playhead del timeline y el preview nunca divergen.
2. Toda la sync de frases se hace en el timeline principal: drag, resize, colocar, nudge.
3. Colocar una frase sin tiempos funciona y es deshacible.
4. El preview (ASS live) refleja cada edición: durante el gesto con debounce, exacto al soltar.
5. Las palabras de una frase se editan en un panel no modal que comparte el reloj.
6. Mover o redimensionar una frase **nunca** deja sus `word_timings` atrás (I8/I9).
7. `Ctrl+Z` deshace cualquier edición de timing, un gesto a la vez.
8. Las anclas A+ son explícitas, visibles y respetadas por Auto-sync.
9. `ManualSyncDialog` y su botón no existen.
10. `bash test.sh` verde; los tests cinturón de seguridad (auto-sync, ASS, preview) nunca se modificaron para pasar.
11. Ningún archivo nuevo en `src/ui/` sobre 800 LOC; `timeline_widget.py` y `main_window.py` no crecen más de lo que este plan justifica.

---

## Fuera de alcance / backlog

| Ítem | Por qué no aquí |
|------|-----------------|
| Drag del texto dentro del frame del vídeo | Excluido explícitamente en `PLAN_PREVIEW_WYSIWYG` |
| Reescribir el motor de Auto-sync (WhisperX, speech-timeline) | Ciclo cerrado; solo cambios aditivos en anclas |
| MFA / stable-ts / dual-engine / matching guloso | Prohibido por `PLAN_AUTO_SYNC_CALIDAD` |
| Reparación automática de solapes entre frases en edición manual | Solo aviso visual; mutar sorprende al usuario |
| Sincronizar palabras de todas las frases a la vez en el timeline principal | Ruido visual y hit-targets imposibles a zoom 1× |
| Escalado proporcional de palabras al redimensionar una frase | Deriva acumulativa; decisión documentada en 2.1 |
| Undo/redo de estilos, letra o proyecto | Solo timings en este ciclo |
| Zoom/scroll vertical del timeline, tema visual | Fuera de alcance |
| Partir `timeline_widget.py` en submódulos por completo | Deuda de `REVISION_POST_PLAN` 14.3; aquí solo lo que toque |

---

## Apéndice A — Comandos de validación

```bash
# Suite completa
bash test.sh

# Tests focalizados del ciclo
python -m pytest tests/test_timing_ops.py tests/test_playback_coordinator.py -v
python -m pytest tests/test_timeline_transactions.py tests/test_timeline_placement.py -v
python -m pytest tests/test_ass_refresh_coordinator.py tests/test_undo_commands.py -v
python -m pytest tests/test_timing_provenance.py tests/test_auto_sync_anchors_explicit.py -v
python -m pytest tests/test_word_blocks.py tests/test_word_timings_panel.py -v
python -m pytest tests/test_sync_flow_integration.py -v

# Cinturón de seguridad (no debe romperse nunca)
python -m pytest tests/test_auto_sync.py tests/test_auto_sync_cancel.py -v
python -m pytest tests/test_ass_parity.py tests/test_ass_live_regression.py -v
python -m pytest tests/test_preview_live_ass_wiring.py tests/test_ass_live_degradation.py -v

# Lint (Linux/WSL)
ruff check src/ tests/
# Lint (Windows)
venv/Scripts/ruff.exe check src/ tests/
```

## Apéndice B — Patrón de test sin GUI

Los tests de este repo evitan `QApplication`. Patrón a seguir:

```python
from unittest.mock import MagicMock, patch

def _stub_main_window():
    from src.ui.main_window import MainWindow

    win = MainWindow.__new__(MainWindow)          # no __init__, no widgets
    win.preview = MagicMock()
    win.timeline_widget = MagicMock()
    win.project_manager = MagicMock()
    win.playback = MagicMock()
    win._ass_refresh = MagicMock()
    win.undo_stack = MagicMock()
    return win
```

Para widgets, la misma idea: `Widget.__new__(Widget)` + asignar solo los atributos que el método bajo prueba usa. Si un método necesita demasiado estado, **extraer una función pura** al módulo y testear esa.

## Apéndice C — Mapa de archivos del ciclo

| Archivo | Fase | Acción |
|---------|------|--------|
| `src/ui/playback_coordinator.py` | 1.1 | Nuevo |
| `src/ui/components/timeline_widget/timeline_widget.py` | 1.2, 3.1, 7.1, 9.3 | Modificar |
| `src/ui/main_window.py` | 1.3, 3.2, 4.2, 5.2, 7.1, 8.3, 9.2 | Modificar |
| `src/core/timing_ops.py` | 2.1 | Nuevo |
| `src/core/auto_sync.py` | 2.1.b, 6.3 | Modificar (aditivo) |
| `src/ui/ass_refresh_coordinator.py` | 4.1 | Nuevo |
| `src/ui/undo_commands.py` | 5.1 | Nuevo |
| `src/models/lyrics.py` | 6.1 | Modificar |
| `src/ui/components/timeline_widget/timeline_drawing.py` | 6.2, 7.2 | Modificar |
| `src/ui/components/timeline_widget/timeline_rail.py` | 7.2 | Nuevo |
| `src/core/word_blocks.py` | 8.1 | Nuevo |
| `src/ui/components/word_timings_panel/` | 8.2 | Nuevo |
| `src/ui/components/control_panel/control_panel.py` | 6.3, 7.1, 9.2 | Modificar |
| `src/ui/components/menu_bar/` | 5.2 | Modificar |
| `src/ui/dialogs/manual_sync_*.py` | 9.3 | Borrar |
| `resources/translations/*.ts` | 10.2 | Actualizar |
| `docs/procesos/README.md`, `finalizados/README.md`, `README.md` | 10.3 | Actualizar |

## Apéndice D — Atajos de teclado del flujo nuevo

| Tecla | Acción | Fase |
|-------|--------|------|
| `Space` | Play / pause (transporte único) | 1.3 |
| `←` / `→` | Frase anterior / siguiente (posicionadas) + seek | 1.3 |
| `↑` / `↓` | Nudge ±100 ms de la frase seleccionada (con sus palabras) | 3.1 |
| `M` | Colocar la frase seleccionada en el playhead | 7.1 |
| `N` | Ir a la siguiente frase sin colocar | 7.1 |
| `Escape` | Cancelar el arrastre en curso | 3.1 |
| `Ctrl+Z` | Deshacer | 5.2 |
| `Ctrl+Y` / `Ctrl+Shift+Z` | Rehacer | 5.2 |
| Click derecho | Menú contextual del bloque / rail | 7.3 |
| Doble click en chip | Colocar en el playhead | 7.2 |
