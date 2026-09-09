# Plan — Corpus de proyectos reales + loop de mejora continua

Documento operativo. Cierra un trabajo pendiente identificado en conversación
(2026-09-08): el ciclo `PLAN_AUTO_SYNC_FONEMAS_IPA` (cerrado) dejó en el código
un bug latente de idioma→G2P que se manifestó en uso real, y demostró que no existe
todavía una infraestructura para capturar, versionar y analizar correcciones manuales
sobre proyectos reales para informar futuras mejoras de código.

Este ciclo tiene dos propósitos que se refuerzan mutuamente:

1. **Corregir el bug real observado** (`language="latin"` resuelto por detección de
   script pasado directo a espeak-ng → crash por idioma no soportado → degradación
   global de toda la canción), antes de que envenene el corpus.
2. **Construir la infraestructura mínima de mejora continua**: versionar proyectos
   reales con `.gitignore` selectivo de media, persistir el reporte de cada corrida
   de auto-sync junto al proyecto, y añadir tooling de análisis automático que
   compare "lo que hizo el motor" contra "lo que corrigió el usuario" para detectar
   patrones y oportunidades de mejora de código.

**Esto NO es fine-tuning del modelo acústico.** Es recopilación de evidencia empírica
de proyectos reales → análisis de patrones → mejoras de código en capas puras (Ring A:
G2P, resolución de idioma, silabificación, ventanas/anclas). `AUTO_TUNING_ENABLED`
sigue en `False` y no se reabre.

**Documentos relacionados**

| Documento | Rol |
|-----------|-----|
| **PLAN_CORPUS_MEJORA_CONTINUA.md** (este) | Checklist ejecutable (**cerrado / archivado**) |
| [PLAN_AUTO_SYNC_FONEMAS_IPA.md](PLAN_AUTO_SYNC_FONEMAS_IPA.md) | Ciclo previo (cerrado): motor fonético IPA productivo. **Base sobre la que opera este ciclo** |
| [PLAN_AUTO_SYNC_FONETICO_MULTILINGUE.md](PLAN_AUTO_SYNC_FONETICO_MULTILINGUE.md) | Ciclo previo (cerrado): script detection, stems de 1ª clase |
| [EVAL_GATES.md](../../../build_tools/auto_sync_spike/fixtures/EVAL_GATES.md) | Gates vigentes que este ciclo amplía con fixtures de proyectos reales |
| [README.md](../../../build_tools/auto_sync_spike/fixtures/README.md) | Tooling existente de eval/spike que se extiende |

---

## Decisiones tomadas (no se reabren en este ciclo)

| Qué | Decisión fijada |
|-----|-----------------|
| Motor de orden (global + anclas + `<star>` + invariantes) | **Intacto, no se reabre** |
| Auto-tuning / fine-tuning del modelo acústico | **Descartado** (`AUTO_TUNING_ENABLED = False`) |
| `grapheme` / `mms_fa` como reserva documentada | **Se mantienen**, tests intactos |
| Motor recomendado con stem de voz | **`phoneme_ipa`** (fijado en ciclo anterior) |
| Copyright letras / privacidad | **Uso personal, repo privado** — no es bloqueante |
| Carpeta `projects/` como workspace de proyectos reales | **Nueva, nunca usada antes** — diseño libre |
| Versioning de media (audio/video/WAV/MP4) | **Nunca**, siempre gitignorado |
| Sync report: alcance de persistencia | **Siempre**, en todo proyecto (no solo corpus curado) |

---

## Cómo usar este documento (autonomía del agente)

### Reglas de trabajo (respetalas siempre)

1. **Autonomía y comandos seguros:** ejecutá por tu cuenta los comandos seguros
   necesarios: tests focalizados, suite completa, ruff, scripts de eval/spike e
   inspecciones de Git (`status`, `diff`, `log`). Creá commits lógicos del trabajo
   realizado tras completar cada subtarea verificada. **NUNCA hagas push** salvo
   que te lo pida explícitamente.

2. **Comandos destructivos (STOP obligatorio):** pedime confirmación antes de:
   `git reset --hard`, `git clean`, `git push` (incluido force),
   `git rebase`/`git revert` sobre ramas publicadas, borrados masivos,
   instalación/desinstalación de paquetes en `requirements.txt` y descargas
   pesadas no previstas.

3. **Semáforo de tests en este entorno (Windows / venv):**
   ```
   venv/Scripts/python -m pytest tests/ -q
   ```
   `bash test.sh` usa el Python global del sistema (sin PyQt6/torch) y falla en
   colección: **NO lo uses como semáforo** y NO diagnostiques ese fallo.

4. **Ciclo de desarrollo estricto por subtarea:**
   (1) Escribí o actualizá el test primero (anillos unitarios/mocks) cuando el
       criterio sea verificable.
   (2) Implementá el código mínimo necesario.
   (3) Corré los tests focalizados de la tarea.
   (4) Corré la suite completa para descartar regresiones.
   (5) Corré `venv/Scripts/python -m ruff check .`.
   (6) Revisá tu propio `git diff` antes de commitear.
   (7) Creá el commit lógico con prefijo descriptivo (`fix(...)`, `feat(...)`, etc.).
   (8) Actualizá este documento (checkboxes `[x]`, bitácora y "Resultado al cerrar").

5. **Integridad del plan e invariantes:** leé y respetá estrictamente las secciones
   "Decisiones Bloqueantes" y "Fuera de alcance". Si un test preexistente se rompe:
   **PARÁ inmediatamente, revertí el cambio que lo rompió y consultame**. NUNCA
   "adaptes" ni relajes un test existente para que pase. Los datos display del
   usuario son sagrados: nunca los reescribas. Tests de CI puros y rápidos
   (sin GPU, sin descargas).

6. **Barrera de contexto (Checkpoint y STOP):** si la sesión se vuelve muy larga
   o estás por agotar la ventana: (a) asegurá que la última subtarea tenga tests
   verdes y commit hecho; (b) actualizá este archivo con estado preciso de qué
   quedó listo y qué sigue; (c) DETENETE con resumen + bloque de prompt listo
   para el chat siguiente.

### Cuándo **debe detenerse** (DECISIÓN BLOQUEANTE)

1. **Regresión de orden.** `nesting_count > 0`, `monotonicity_violations > 0` o
   ancla rota → **STOP y revertir**.
2. **Test existente en rojo.** Cualquier test del cinturón de seguridad en rojo →
   **parar, revertir, preguntar**. No adaptar tests.
3. **Auto-tuning del acústico.** Cualquier propuesta de reentrenar pesos del
   modelo → **STOP** (fuera de alcance por decisión explícita).
4. **Dual-engine.** Dos motores escribiendo tiempos simultáneamente → **STOP**.
5. **Reescribir texto display** → **STOP**.
6. **Distribución a terceros** de binarios con espeak-ng/phonemizer (GPL) →
   **STOP**: revisar licencia antes de avanzar.
7. Cualquier ítem marcado **DECISIÓN BLOQUEANTE** dentro de una fase.

### Leyenda

`[ ]` Pendiente · `[~]` En curso · `[x]` Hecho · `[-]` Cancelado

---

## Disciplina de testing (regla transversal — heredada)

```bash
# Semáforo oficial
venv/Scripts/python -m pytest tests/ -q

# Cinturón de seguridad mínimo (correrlo tras cada fase)
venv/Scripts/python -m pytest \
  tests/test_auto_sync.py \
  tests/test_auto_sync_cancel.py \
  tests/test_alignment_backend.py \
  tests/test_alignment_factory.py \
  tests/test_sync_invariants.py \
  tests/test_module_boundaries.py \
  tests/test_align_language.py \
  -q

# Lint
venv/Scripts/python -m ruff check .
```

---

## Arquitectura objetivo

| Módulo | Cambio en este ciclo | Anillo | ¿torch? |
|--------|---------------------|--------|---------|
| `src/core/alignment/g2p.py` | (1) `PhonemicUnitizer.unitize()` aísla fallos G2P por palabra → `<star>` en vez de excepción global. (2) `_LANGUAGE_MAP` cubre nombres de script que espeak-ng no acepta (`"latin"`, `"cjk"`, `"hangul"`, `"greek"`, `"arabic"`). | A (sin torch) | No |
| `src/core/auto_sync.py` | Ampliar el `except` de degradación a `grapheme` para cubrir también `phoneme_ipa` (kind=`"phoneme"` / model_id=`"wav2vec2_lv60_espeak_cv_ft"`). Agregar escritura de `sync_report` a `sync_reports/` al final de cada corrida. | B (contrato) | No |
| `src/ui/main_window.py` | Pasar ruta de destino del sync_report a `sync_lyrics_to_audio` (o escribirlo en el post-procesado del reporte, dentro del slot de resultado del hilo de sync). | UI | No |
| `src/core/project_manager.py` | No cambia el schema de `project.json`. Solo se asegura que la carpeta `sync_reports/` exista al crear/abrir un proyecto. | A | No |
| `.gitignore` (raíz) | Eliminar la línea `projects/`. | — | — |
| `projects/.gitignore` (nuevo) | Ignorar media (`*.mp4`, `*.wav`, etc.), cache y renders; versionar JSON y ASS. | — | — |
| `build_tools/auto_sync_spike/build_reference_from_ass.py` | Modo `--project-json` que lee `word_timings`, `timing_source`, `score` y `anchor` de `project.json` para generar referencia con datos de palabra reales. | — | No |
| `build_tools/corpus_analyze.py` (nuevo) | Itera `projects/*/sync_reports/*.json` + `project.json` corregido → métricas de corpus (bloques corregidos, delta de timing, correlación score↔corrección). | — | No |
| `tests/test_align_language.py` | Tests adicionales: `text_to_ipa("Utakata", "latin")` no reventa; aislamiento por palabra funciona. | A | No |
| `docs/procesos/README.md` | Agregar este plan a la sección "En curso". | — | — |

---

## Mapa de fases

| Fase | Sección | Tipo | Riesgo | Estado | Notas |
|------|---------|------|--------|--------|-------|
| 0 | Fix bug G2P: aislamiento por palabra + script→idioma + degradación `phoneme_ipa` | Fix crítico | Medio | `[x]` | Ring A puro; base para que el corpus no registre fallos del bug |
| 1 | Persistir `sync_report` en `projects/<song>/sync_reports/` | Feature infra | Bajo | `[x]` | Depende de Fase 0 (el report pasa limpio tras el fix) |
| 2 | Estructura `projects/` + `.gitignore` selectivo | Infra | Bajo | `[x]` | Independiente de Fase 0/1 en código; lógicamente posterior |
| 3 | Migración de proyectos existentes al nuevo schema | Migración | Bajo | `[x]` | Depende de Fase 2 |
| 4 | Extender `build_reference_from_ass.py` con datos word-level de `project.json` | Feature tooling | Bajo | `[x]` | Requiere corpus establecido (Fase 3) |
| 5 | Script de análisis automático del corpus (`corpus_analyze.py`) | Feature tooling | Bajo | `[x]` | Requiere sync_reports populados (Fase 1) y corpus (Fase 3) |
| 6 | Gates, docs y cierre | Calidad/Infra | Bajo | `[x]` | `EVAL_GATES.md`, `docs/procesos/README.md`, archivado |

Orden: **0 → 1 → 2 → 3 → 4 → 5 → 6**.

---

# FASE 0 — Fix bug G2P: aislamiento por palabra + script→idioma + degradación `phoneme_ipa`

**Estado:** `[x]`

## Contexto técnico (diagnóstico desde inspección del código)

El bug reportado en uso real con `OriginalSatireKaraoke` (letras en romaji japonés,
motor `phoneme_ipa`, `language="auto"`) tiene una cadena de causa raíz precisa:

1. **`src/core/auto_sync.py:130-134`** — `resolve_align_language_and_source()` con
   `align_engine="phoneme_ipa"` y `language="auto"` llama a `detect_script(text)` y
   devuelve el resultado (`"latin"` para texto romaji) **literalmente como código de
   idioma**. Esto es correcto para `mms_fa` (que usa el script como señal de
   routing, no lo pasa a espeak). Para `phoneme_ipa` es problemático.

2. **`src/core/alignment/g2p.py:110-144`** — `_LANGUAGE_MAP` / `normalize_g2p_language()`
   no tiene la clave `"latin"` (ni `"cjk"`, `"hangul"`, `"greek"`, `"arabic"`).
   Al recibir `"latin"`, devuelve el string `"latin"` sin cambios. Espeak-ng rechaza
   este identificador con `language "latin" is not supported`.

3. **`src/core/alignment/g2p.py:592-605`** — `text_to_ipa()` wrappea el error de
   espeak como `G2PUnavailableError` pero **no lo atrapa**. La excepción sube sin
   filtrar por toda la corrida.

4. **`src/core/alignment/g2p.py:650-690`** — `PhonemicUnitizer.unitize()` llama
   `text_to_ipa()` por cada palabra **sin try/except**. Una sola palabra mala
   (`"Utakata"`) aborta la construcción de tokens de **toda la canción** entera.

5. **`src/core/auto_sync.py:1563-1599`** — El `except Exception` de degradación
   a `grapheme` solo cubre `backend.kind == "romanized"` o
   `backend.model_id == "mms_fa"`. `phoneme_ipa` tiene
   `kind == "phoneme"` y `model_id == "wav2vec2_lv60_espeak_cv_ft"`: **ninguna
   condición coincide** → cae al `else: raise`. El fallo global de la canción entera
   no se degrada limpiamente.

El test `test_auto_with_phonetic_engine_does_not_force_spanish` en
`tests/test_align_language.py:82-102` aserta `lang == "latin"`: **no cambia**,
ese contrato es correcto a nivel de resolución de idioma. El fix opera **en la capa
de G2P**, no en la de resolución de idioma.

## Revisión previa

| # | Pregunta | Respuesta |
|---|----------|-----------|
| 1 | ¿El problema sigue existiendo? | Sí: confirmado en código y en uso real (`OriginalSatireKaraoke`) |
| 2 | ¿La solución es la correcta? | Sí: tres capas independientes de defensa, cada una Ring A puro |
| 3 | ¿Qué pulir? | La adición de scripts a `_LANGUAGE_MAP` debe ser cuidadosa: `"kana"` y `"cyrillic"` ya están; solo agregar los faltantes |
| 4 | ¿Impacta tests / packaging / i18n? | Solo `g2p.py`, `auto_sync.py` y tests. Sin cambios de packaging ni i18n |
| 5 | ¿Criterio de hecho verificable? | Tests nuevos en Ring A sin GPU |
| 6 | **GO** / **AJUSTAR** / **POSPONER** | **GO** |

## Objetivo

Tres cambios independientes y acotados, todos Ring A:

- **A** — Aislamiento por palabra en G2P: `PhonemicUnitizer.unitize()` nunca debe
  abortar la corrida completa por una sola palabra que falla en espeak. Una palabra
  con G2P fallido emite un token `<star>` y un warning, y la alineación global
  continúa con el resto del texto.

- **B** — Scripts en `_LANGUAGE_MAP`: los nombres de script devueltos por
  `detect_script()` que espeak-ng no acepta como idioma reciben un mapping seguro.
  Solo agregar los **faltantes** (los que hoy `normalize_g2p_language()` devuelve
  sin cambios, pasando el string crudo a espeak). `"kana"` y `"cyrillic"` ya están
  presentes en el mapa y funcionan; no tocarlos.

- **C** — Ampliar el catch de degradación para `phoneme_ipa`: la condición en
  `auto_sync.py:1564` pasa a cubrir también `kind == "phoneme"` (el kind del
  backend `PhonemeForcedAlignBackend`).

## Instrucciones

### Sub-cambio A — Aislamiento por palabra en `PhonemicUnitizer.unitize()`

Archivo: `src/core/alignment/g2p.py`

Dentro del loop de palabras en `unitize()` (aprox. línea 659):
```python
try:
    phonemes = text_to_ipa(clean, language=self.language, g2p_provider=self.g2p_provider)
except G2PUnavailableError as exc:
    logger.warning("G2P failed for word %r (language=%r): %s; emitting <star>", clean, self.language, exc)
    tokens.append(AlignToken(kind="star"))
    emitted_word = True
    emitted_any = True
    continue
```
El `logger` ya existe en el módulo (o se importa `logging` puro — Ring A).
El token `<star>` actúa como comodín, preservando la alineación global del resto
del texto. No alterar la lógica de estrella inter-bloque ni el `emitted_word` ya
existente.

### Sub-cambio B — Scripts faltantes en `_LANGUAGE_MAP`

Archivo: `src/core/alignment/g2p.py`

En `_LANGUAGE_MAP` (aprox. línea 110), agregar solo las entradas faltantes:
```python
"latin":   "en-us",   # script detect fallback: Latin-script sin idioma declarado
"hangul":  "ko",      # ya cubierto conceptualmente pero no en el mapa
"cjk":     "cmn",     # CJK sin idioma declarado → mandarín
"greek":   "el",
"arabic":  "ar",
```
Verificar previamente (con `grep`) que ninguna de estas claves ya exista en el mapa.
`"kana"` → `"ja"` y `"cyrillic"` → `"ru"` ya están; no duplicar.

Nota: `"latin"` → `"en-us"` es un fallback razonable para texto de script latino
sin idioma declarado. Para letras japonesas en romaji el usuario **debe** declarar
`language="ja"` en Preferencias para activar `romaji_to_ipa`. La detección
automática de script no puede distinguir inglés de romaji dentro de texto Latino —
eso es un límite conocido de la detección de script, no un bug a resolver aquí.

### Sub-cambio C — Ampliar catch de degradación en `sync_lyrics_to_audio`

Archivo: `src/core/auto_sync.py`, aprox. línea 1564.

Cambiar la condición del `except Exception` de degradación a `grapheme`:
```python
if (
    getattr(backend, "kind", "") in ("romanized", "phoneme")
    or getattr(backend, "model_id", "") in ("mms_fa", "wav2vec2_lv60_espeak_cv_ft")
):
```
Esto cubre `phoneme_ipa` (`kind="phoneme"`, `model_id="wav2vec2_lv60_espeak_cv_ft"`)
sin romper la cobertura existente para `mms_fa`.

### Tests a agregar en `tests/test_align_language.py` y/o `tests/test_g2p.py`

1. `test_latin_script_language_maps_to_espeak_safe_voice`: verifica que
   `normalize_g2p_language("latin")` devuelve un código que espeak-ng acepta
   (`"en-us"`), no el string `"latin"`.

2. `test_g2p_per_word_isolation`: verifica que `PhonemicUnitizer.unitize()` no
   lanza `G2PUnavailableError` cuando una palabra individual falla en G2P
   (mockear `text_to_ipa` para que falle en la primera palabra, pase en las
   siguientes, y verificar que se emiten tokens para el resto + al menos un
   `<star>` por la palabra fallida).

3. `test_phoneme_ipa_degradation_catch`: verifica que `sync_lyrics_to_audio` con
   `backend.kind == "phoneme"` y fallo en alineación no propaga la excepción sino
   que retorna un reporte con `degradation_step == "phonetic_unavailable"`.

El test `test_auto_with_phonetic_engine_does_not_force_spanish` **no se toca**: su
contrato (la resolución de idioma devuelve `"latin"` para script Latin auto-detectado)
sigue siendo correcto. El fix opera en la capa de G2P, no en la de resolución.

## Criterio de hecho

- [x] `normalize_g2p_language("latin")` devuelve `"en-us"` (y análogos para los scripts agregados).
- [x] `PhonemicUnitizer.unitize()` con una palabra que reventa G2P sigue procesando el resto de la canción y emite `<star>` + warning para la palabra fallida.
- [x] `sync_lyrics_to_audio` con `phoneme_ipa` y fallo en alineación degrada a `grapheme` con `degradation_step == "phonetic_unavailable"` (no propaga excepción).
- [x] Tests nuevos en verde. **Ningún test preexistente en rojo.**
- [x] Suite completa verde + ruff limpio.
- [x] Commit: `fix(g2p): aislamiento por palabra + scripts en _LANGUAGE_MAP + degradación phoneme_ipa`

---

# FASE 1 — Persistir `sync_report` en `projects/<song>/sync_reports/`

**Estado:** `[x]`

## Revisión previa

| # | Pregunta | Respuesta |
|---|----------|-----------|
| 1 | ¿El problema sigue existiendo? | Sí: `sync_lyrics_to_audio` genera el reporte completo en memoria pero se descarta; `project_manager.py` no lo persiste |
| 2 | ¿La solución es la correcta? | Sí: escribir el report como sidecar JSON en `sync_reports/`, sin modificar el schema de `project.json` |
| 3 | ¿Qué pulir? | El nombre del archivo debe ser único y descriptivo; la carpeta debe crearse si no existe |
| 4 | ¿Impacta tests / packaging / i18n? | `main_window.py` (slot de resultado del hilo de sync), posiblemente `project_manager.py` para creación de carpeta |
| 5 | ¿Criterio de hecho verificable? | Test unitario mock que verifica escritura del archivo; test de integración ligero |
| 6 | **GO** / **AJUSTAR** / **POSPONER** | **GO** |

## Objetivo

Cada vez que el usuario ejecuta "Auto-Sync" desde la UI y la corrida termina
(con éxito o con degradación), el reporte de esa corrida se escribe a disco en:

```
projects/<song_name>/sync_reports/YYYYMMDD_HHMMSS_<engine>_<lang>_<source>.json
```

donde `<source>` es `align_language_source` (`user`, `detected`, `default`).

El reporte persistido contiene exactamente los campos que ya devuelve
`sync_lyrics_to_audio()` en su `dict` de retorno:
`align_engine`, `align_model_id`, `align_language`, `align_language_source`,
`degradation_step`, `wildcard_unit_rate`, `mean_word_confidence`,
`phrase_onset_mae_ms` (si hay referencia), `wall_clock_s`, y cualesquiera otros
campos del reporte actual — **sin filtrar nada**. Se escribe el dict completo.

**`project.json` no cambia su schema.** Los sync_reports son archivos sidecar,
independientes del estado editable del proyecto.

## Instrucciones

### Creación de carpeta en `project_manager.py`

Al crear o abrir un proyecto cuya ruta ya exista en `projects/`, asegurar que
`<project_dir>/sync_reports/` exista (crear con `Path.mkdir(parents=True,
exist_ok=True)` si no está). No es necesario guardar nada en `project.json`.

### Escritura del report en `main_window.py`

Localizar el slot o callback que procesa el resultado del hilo de auto-sync
(donde hoy se llama `block.mark_timing_source("auto")`, aprox. línea 507).
El resultado del hilo incluye el reporte. Añadir, justo después de procesar el
resultado y **antes** de habilitar la UI de nuevo:

```python
def _write_sync_report(self, report: dict, project_dir: Path) -> None:
    """Persiste el reporte de la corrida de auto-sync como sidecar JSON."""
    import json, datetime
    reports_dir = project_dir / "sync_reports"
    reports_dir.mkdir(parents=True, exist_ok=True)
    ts = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
    engine = report.get("align_engine", "unknown")
    lang = report.get("align_language", "unknown")
    source = report.get("align_language_source", "unknown")
    fname = f"{ts}_{engine}_{lang}_{source}.json"
    (reports_dir / fname).write_text(
        json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8"
    )
```

Llamar a `_write_sync_report(report, project_dir)` cuando `project_dir` esté
disponible (el project manager debe exponer la ruta del proyecto activo).
Si el proyecto no tiene ruta en `projects/` (proyecto sin guardar), omitir
silenciosamente y loguear un warning.

### Test unitario

Mockear `sync_lyrics_to_audio` para devolver un reporte conocido. Verificar
que tras el flujo el archivo `sync_reports/<ts>_<engine>_...json` exista y
su contenido sea el JSON esperado. Usar `tmp_path` de pytest para no escribir en
el repo de verdad.

## Criterio de hecho

- [x] Cada corrida de auto-sync escribe un `.json` en `projects/<song>/sync_reports/`.
- [x] El nombre del archivo incluye timestamp, engine, lang y source.
- [x] El contenido es el dict completo del reporte (`align_engine`, `degradation_step`, etc.).
- [x] Si el proyecto no tiene carpeta en `projects/`, no crashea: silencia y loguea.
- [x] Test unitario mock en verde. Suite completa verde + ruff limpio.
- [x] Commit: `feat(project): persistir sync_report en projects/<song>/sync_reports/`

---

# FASE 2 — Estructura `projects/` + `.gitignore` selectivo

**Estado:** `[x]`

## Revisión previa

| # | Pregunta | Respuesta |
|---|----------|-----------|
| 1 | ¿El problema sigue existiendo? | Sí: `projects/` está 100% ignorado por git (línea en `.gitignore` raíz) — nada dentro se versiona |
| 2 | ¿La solución es la correcta? | Sí: eliminar la línea `projects/` del `.gitignore` raíz y crear `projects/.gitignore` con reglas finas |
| 3 | ¿Qué pulir? | Decidir exactamente qué extensiones ignorar; la carpeta `projects/` es nueva así que no hay historia que preservar |
| 4 | ¿Impacta tests / packaging / i18n? | No — es solo configuración de git |
| 5 | ¿Criterio de hecho verificable? | `git check-ignore -v projects/OriginalSatireKaraoke/project.json` NO debe devolver resultado; sí para un `.mp4` |
| 6 | **GO** / **AJUSTAR** / **POSPONER** | **GO** |

## Objetivo

Establecer la estructura canónica de `projects/<SongName>/` con `.gitignore`
selectivo que versiona texto/JSON y excluye media pesada. La carpeta `projects/`
es nueva — sin historia que preservar.

## Schema canónico de carpeta por proyecto

```
projects/
  .gitignore                        ← reglas para TODOS los proyectos
  <SongName>/
    project.json                    ← estado actual corregido (VERSIONADO)
    subtitles.ass                   ← ASS actual corregido (VERSIONADO)
    sync_reports/                   ← carpeta de sidecars de sync (VERSIONADA)
      YYYYMMDD_HHMMSS_<engine>_<lang>_<source>.json
    .ass_cache.json                 ← NO versionado (cache regenerable)
    preview.mp4                     ← NO versionado
    files-used/                     ← NO versionado (stems de audio, pesados)
    output/                         ← NO versionado (renders finales)
```

## Instrucciones

### 1. Modificar `.gitignore` raíz

Eliminar la línea `projects/` de la sección "Project specific" (línea ~47 del
archivo). Verificar con `git diff` que solo se elimina esa línea, nada más.

### 2. Crear `projects/.gitignore`

Contenido exacto:
```gitignore
# Media (audio / video — pesados, locales, con copyright)
*.mp4
*.wav
*.m4a
*.mp3
*.mkv
*.aac
*.flac
*.ogg
preview.mp4

# Cache regenerable
.ass_cache.json

# Renders de salida
output/

# Stems de audio (copiados del separador vocal)
files-used/
```

### 3. Verificar

Después de crear `projects/.gitignore`, verificar manualmente (o instruir al
agente a correr):
```bash
# Debe NO estar ignorado:
git check-ignore -v projects/OriginalSatireKaraoke/project.json
git check-ignore -v projects/OriginalSatireKaraoke/subtitles.ass

# Debe SÍ estar ignorado:
git check-ignore -v "projects/OriginalSatireKaraoke/files-used/1_Original Satire (128kbit_AAC)_(Vocals).wav"
git check-ignore -v projects/OriginalSatireKaraoke/preview.mp4
```

No hay tests de pytest para esta fase (es configuración de git). El criterio de
verificación es la salida de `git check-ignore`.

## Criterio de hecho

- [x] Línea `projects/` eliminada del `.gitignore` raíz.
- [x] `projects/.gitignore` creado con el contenido especificado.
- [x] `git check-ignore` confirma: `project.json`, `subtitles.ass`, `sync_reports/*.json` NO ignorados.
- [x] `git check-ignore` confirma: `*.mp4`, `*.wav`, `files-used/`, `output/`, `preview.mp4`, `.ass_cache.json` SÍ ignorados.
- [x] Suite completa verde (esta fase no toca código Python) + ruff limpio.
- [x] Commit: `chore(repo): projects/ versionado con .gitignore fino de media`

---

# FASE 3 — Migración de proyectos existentes al nuevo schema

**Estado:** `[x]`

## Revisión previa

| # | Pregunta | Respuesta |
|---|----------|-----------|
| 1 | ¿El problema sigue existiendo? | Sí: los proyectos actuales no tienen carpeta `sync_reports/` ni están versionados aún |
| 2 | ¿La solución es la correcta? | Sí: es una migración trivial (crear carpetas, primer `git add`) |
| 3 | ¿Qué pulir? | Los proyectos actuales no tienen sync_reports históricos — se empieza desde cero; no hace falta reconstruir el pasado |
| 4 | ¿Impacta tests / packaging / i18n? | No |
| 5 | ¿Criterio de hecho verificable? | `git status` muestra los tres proyectos como nuevos archivos listos para commitear |
| 6 | **GO** / **AJUSTAR** / **POSPONER** | **GO** |

## Objetivo

Dejar los tres proyectos existentes (`CallSign`, `IdentityCrisis`,
`OriginalSatireKaraoke`) en el schema canónico y con sus archivos de texto
versionados en git.

## Estado actual de los proyectos (referencia)

| Proyecto | Contexto | Uso como corpus |
|----------|----------|-----------------|
| `CallSign` | Auto-sync que salió mal, sin corrección manual completa | Caso de estudio de fallo; útil como referencia negativa |
| `IdentityCrisis` | Sincronizado 100% manualmente | Ground truth de alta calidad para comparación |
| `OriginalSatireKaraoke` | Mix de auto-sync + corrección manual en progreso | Caso real de mejora continua (desencadenó este ciclo) |

## Instrucciones

1. Para cada proyecto, crear `projects/<SongName>/sync_reports/` con un
   `README_INICIAL.md` o `.gitkeep` para que la carpeta quede versionada (git no
   versiona carpetas vacías):
   ```
   projects/CallSign/sync_reports/.gitkeep
   projects/IdentityCrisis/sync_reports/.gitkeep
   projects/OriginalSatireKaraoke/sync_reports/.gitkeep
   ```

2. Correr `git status` para confirmar que `project.json`, `subtitles.ass` y
   `.gitkeep` de cada proyecto aparecen como archivos nuevos a agregar, y que
   los archivos de media (`*.mp4`, `*.wav`, `files-used/`, `output/`) **no**
   aparecen.

3. Hacer `git add projects/` (solo los archivos que no están ignorados) y
   commitear.

**DECISIÓN BLOQUEANTE:** si `git add projects/` intenta agregar algún archivo
de media o binario pesado (`.mp4`, `.wav`, etc.), **STOP inmediato**: algo en el
`.gitignore` no está funcionando correctamente. Resolver la Fase 2 primero.

## Criterio de hecho

- [x] `projects/CallSign/sync_reports/.gitkeep` (o análogo) existe y se agrega a git.
- [x] `projects/IdentityCrisis/sync_reports/.gitkeep` existe y se agrega a git.
- [x] `projects/OriginalSatireKaraoke/sync_reports/.gitkeep` existe y se agrega a git.
- [x] `project.json` y `subtitles.ass` de los tres proyectos en el staging de git.
- [x] Ningún archivo de media en staging (verificado con `git status`).
- [x] Commit: `chore(projects): migración inicial CallSign / IdentityCrisis / OriginalSatireKaraoke`

---

# FASE 4 — Extender `build_reference_from_ass.py` con datos word-level de `project.json`

**Estado:** `[x]`

## Revisión previa

| # | Pregunta | Respuesta |
|---|----------|-----------|
| 1 | ¿El problema sigue existiendo? | Sí: `build_reference_from_ass.py` extrae solo timings de frase del ASS; la señal de palabra (`word_timings`, `timing_source`, `score`, `anchor`) en `project.json` no se usa |
| 2 | ¿La solución es la correcta? | Sí: agregar modo `--project-json` al script que lee `project.json` y genera referencia de palabra cuando `timing_source == "manual"` o `anchor == true` |
| 3 | ¿Qué pulir? | Solo incluir palabras con `timing_source == "manual"` como referencia fuerte; las `"auto"` quedan como referencia débil/ausente (mismo comportamiento que hoy) |
| 4 | ¿Impacta tests / packaging / i18n? | Solo el script de build_tools; no es código de producto |
| 5 | ¿Criterio de hecho verificable? | Correr el script sobre `OriginalSatireKaraoke/project.json` y verificar que el `.reference.json` resultante tiene entradas `word_timings` donde `timing_source == "manual"` |
| 6 | **GO** / **AJUSTAR** / **POSPONER** | **GO** |

## Objetivo

Agregar al script `build_tools/auto_sync_spike/build_reference_from_ass.py` el
flag `--project-json <ruta>` que, cuando se provee, lee las correcciones humanas
directamente de `project.json` (bloques con `word_timings` y sus `timing_source`,
`score`, `anchor`) y las incluye en el `reference.json` generado como referencia
de palabra con calidad `"manual_corrected"`.

El flujo resultante para una canción nueva promovida al corpus sería:
```bash
python build_tools/auto_sync_spike/build_reference_from_ass.py \
  --ass projects/OriginalSatireKaraoke/subtitles.ass \
  --project-json projects/OriginalSatireKaraoke/project.json \
  --fixture-id original_satire_v2 \
  --language ja
```

## Instrucciones

1. Agregar `--project-json` como argumento opcional a `argparse`.

2. Cuando `--project-json` se provee: leer el JSON, iterar los bloques. Para cada
   bloque con `"word_timings"`, filtrar las entradas donde
   `timing_source == "manual"` **o** `anchor == true`. Agregar un campo
   `"word_timings"` al bloque de referencia con `ref_start`, `ref_end` y la
   metadata original (`score`, `anchor`, `timing_source`).

3. Actualizar `phrase_ref_quality` a `"from_project_manual_corrected"` y
   `word_ref_quality` a `"manual_corrected"` cuando al menos el 50% de los
   bloques tienen al menos una palabra manual.

4. El script sigue siendo un script de build_tools, no código de producto. Sin
   dependencias nuevas.

## Criterio de hecho

- [x] `--project-json` funciona sobre `projects/OriginalSatireKaraoke/project.json`.
- [x] El `reference.json` generado tiene bloques con `word_timings` donde `timing_source == "manual"`.
- [x] Sin `--project-json`, el script se comporta exactamente igual que antes.
- [x] Ruff limpio sobre el script modificado.
- [x] Commit: `feat(tooling): build_reference_from_ass acepta --project-json para word-level refs`

---

# FASE 5 — Script de análisis automático del corpus (`corpus_analyze.py`)

**Estado:** `[x]`

## Revisión previa

| # | Pregunta | Respuesta |
|---|----------|-----------|
| 1 | ¿El problema sigue existiendo? | Sí: no existe tooling para comparar automáticamente sync_reports (auto) contra project.json (corregido) |
| 2 | ¿La solución es la correcta? | Sí: un script nuevo `build_tools/corpus_analyze.py` que itera `projects/` y genera métricas de corpus |
| 3 | ¿Qué pulir? | Reusar la estructura de output de `auto_sync_compare.py` para consistencia; no duplicar código de métricas |
| 4 | ¿Impacta tests / packaging / i18n? | No — solo build_tools |
| 5 | ¿Criterio de hecho verificable? | El script corre sobre los tres proyectos existentes y genera un resumen legible |
| 6 | **GO** / **AJUSTAR** / **POSPONER** | **GO** |

## Objetivo

`build_tools/corpus_analyze.py` — script autónomo que analiza el corpus completo
de `projects/` y responde:

1. **Por canción:** cuántos bloques fueron corregidos manualmente (`timing_source`
   cambió de `"auto"` a `"manual"`), delta promedio/mediana de timing (segundos),
   y correlación entre `score` bajo en el sync_report y probabilidad de corrección.

2. **Por motor / idioma detectado:** en qué condiciones (`align_engine`, `align_language`,
   `degradation_step`) se producen más correcciones manuales.

3. **Patrones globales:** palabras que fallan en G2P con frecuencia
   (`wildcard_unit_rate` alto + correcciones manuales), detectadas por comparar
   los `sync_reports/*.json` con `project.json`.

El script genera un resumen JSON (`build_tools/corpus_analyze_result.json`,
gitignorado como los demás `*_result.json`) y una salida de texto a stdout.

## Instrucciones

1. Crear `build_tools/corpus_analyze.py`.

2. Estructura de entrada:
   - Itera `projects/*/` buscando `project.json` y `sync_reports/*.json`.
   - Para cada proyecto, toma el `sync_report` más reciente (por timestamp en
     el nombre del archivo).
   - Lee `project.json` para obtener `timing_source`, `score`, `anchor` por bloque
     y palabra.

3. Métricas a calcular:

   **Por canción:**
   - `n_blocks_total`: total de bloques.
   - `n_blocks_manual`: bloques con `timing_source == "manual"`.
   - `correction_rate`: `n_blocks_manual / n_blocks_total`.
   - `delta_timing_mean_ms`: promedio del `|start_time_corrected - start_time_auto|`
     (requiere comparar contra el sync_report; si no hay datos de bloque en el
     report, omitir).
   - `low_score_correction_correlation`: correlación Pearson entre `score` por
     bloque y si fue corregido manualmente (1 = corregidos tenían score más bajo).

   **Global:**
   - Tabla de `(align_engine, align_language, degradation_step)` → `correction_rate` promedio.
   - Lista de los bloques de texto con corrección manual más frecuente
     (candidatos a ancla o diccionario fonético personalizado).

4. Reusar `auto_sync_compare.py` importando sus helpers de A/B si aplica, en vez
   de reimplementar.

5. Agregar al `.gitignore` raíz:
   ```
   build_tools/corpus_analyze_result.json
   ```

## Criterio de hecho

- [x] `python build_tools/corpus_analyze.py` corre sin error sobre los tres proyectos existentes.
- [x] Genera salida de texto legible con las métricas por canción.
- [x] `corpus_analyze_result.json` en el `.gitignore` raíz.
- [x] Ruff limpio sobre el script nuevo.
- [x] Commit: `feat(tooling): corpus_analyze.py — análisis automático de correcciones manuales`

---

# FASE 6 — Gates, docs y cierre

**Estado:** `[x]`

## Objetivo

Actualizar `EVAL_GATES.md` con los fixtures reales del corpus, sincronizar
`docs/procesos/README.md` para mover este plan a "Finalizados", y archivar el
documento en `docs/procesos/finalizados/`.

## Instrucciones

1. En `build_tools/auto_sync_spike/fixtures/EVAL_GATES.md`, agregar una sección
   **"Corpus de proyectos reales"** con:
   - Los tres proyectos y su `correction_rate` inicial (tomado de la primera
     corrida de `corpus_analyze.py`).
   - El gate informal: `correction_rate` debería disminuir en futuras corridas
     del mismo motor tras aplicar mejoras de código (este es el KPI del loop
     de mejora continua).

2. Actualizar `docs/procesos/README.md`:
   - Mover `PLAN_CORPUS_MEJORA_CONTINUA.md` de "En curso" a "Finalizados".
   - Actualizar la tabla de "En curso" para indicar que no hay plan abierto.

3. Mover `docs/procesos/PLAN_CORPUS_MEJORA_CONTINUA.md` a
   `docs/procesos/finalizados/PLAN_CORPUS_MEJORA_CONTINUA.md`.

4. Asegurar suite completa verde y ruff limpio como cierre final del ciclo.

## Criterio de hecho

- [x] `EVAL_GATES.md` actualizado con sección de corpus real.
- [x] `docs/procesos/README.md` actualizado.
- [x] Plan archivado en `finalizados/`.
- [x] Suite completa verde + ruff limpio.
- [x] Commit: `docs(plan): cierre PLAN_CORPUS_MEJORA_CONTINUA`

---

## Resultado al cerrar

Ciclo cerrado 2026-09-08. El bug `language="latin"` → espeak-ng ya no tumba la
canción entera: `_LANGUAGE_MAP` cubre scripts faltantes (`latin`→`en-us`,
`greek`→`el`, `arabic`→`ar`; `hangul`/`cjk` ya existían), `PhonemicUnitizer`
aísla fallos G2P por palabra emitiendo `<star>`, y `phoneme_ipa` degrada a
`grapheme` con `degradation_step="phonetic_unavailable"`. Infra de corpus:
`projects/` versionado con `.gitignore` fino (sin media), sidecar
`sync_reports/` en cada auto-sync, `build_reference_from_ass.py --project-json`
y `corpus_analyze.py`. Baseline de `correction_rate`: CallSign 0.000,
IdentityCrisis 0.000 (`timing_source` ausente), OriginalSatireKaraoke 0.096.
`AUTO_TUNING_ENABLED` sigue en `False`.

---

## Bitácora

| Fecha | Fase | Estado | Resumen (1 línea) | Commit | Siguiente |
|-------|------|--------|-------------------|--------|-----------|
| 2026-09-08 | — | `[x]` | Plan creado tras conversación: bug latin→espeak diagnosticado, corpus e infra de mejora continua diseñados | plan only | Fase 0 |
| 2026-09-08 | 0 | `[x]` | G2P: aislamiento por palabra + `latin`/`greek`/`arabic` en mapa + degradación `phoneme_ipa`. `hangul`/`cjk` ya existían. Si todas las palabras fallan G2P se re-lanza (preserva test preexistente). | `1a65347` | Fase 1 |
| 2026-09-08 | 1 | `[x]` | Sidecar `sync_reports/*.json` al terminar auto-sync; `ProjectManager` crea la carpeta al crear/abrir/guardar-como. | `ecabba8` | Fase 2 |
| 2026-09-08 | 1b | `[x]` | Guard: no persistir si `project_dir` no es `str`/`Path` (evita escribir `MagicMock/` desde tests de integración). | `1f86064` | Fase 2 |
| 2026-09-08 | 2 | `[x]` | `projects/` deja de estar ignorado en bloque; `.gitignore` fino versiona JSON/ASS y excluye media. | `dd3594a` | Fase 3 |
| 2026-09-08 | 3 | `[x]` | Versionados `project.json` + `subtitles.ass` + `sync_reports/.gitkeep` de CallSign, IdentityCrisis y OriginalSatireKaraoke. Sin media. | `6cd3220` | Fase 4 |
| 2026-09-08 | 4 | `[x]` | `--project-json` adjunta word timings manual/anchor. En OriginalSatire: 9/83 bloques con words (36 manual); calidad global sigue ASS porque <50%. | `2a78020` | Fase 5 |
| 2026-09-08 | 5 | `[x]` | `corpus_analyze.py` sobre 3 canciones: CallSign 0.000, IdentityCrisis 0.000 (timing_source ausente), OriginalSatire 0.096. Sin sync_reports aún. | `d72092f` | Fase 6 |
| 2026-09-08 | 6 | `[x]` | Gates de corpus, README a Finalizados, plan archivado. | (este commit) | — |

---

## Fuera de alcance (recordatorio)

- **Auto-tuning / fine-tuning del modelo acústico** — descartado explícitamente
  (`AUTO_TUNING_ENABLED = False`). No se reabre.
- Reabrir el motor de orden (global + anclas + `<star>` + invariantes).
- Borrar o dejar de testear `grapheme`/`mms_fa` — se mantienen como reserva.
- Versionar media (audio/video/WAV/MP4) — siempre gitignorado.
- Detección automática de idioma real dentro de script Latin (distinguir inglés
  de romaji japonés) — límite conocido de `detect_script`; requiere idioma
  declarado por el usuario.
- Dashboard/UI de comparación de corpus — con ≤5 canciones, el script CLI alcanza.
- Comparación automatizada contra Croonify — entrega MP4 quemado sin datos de
  timing extraíbles; comparación queda como revisión subjetiva manual.
- Empaquetar y distribuir este build a terceros con GPL (espeak-ng/phonemizer)
  sin revisar la licencia del conjunto primero.
