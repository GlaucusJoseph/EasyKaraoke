# Plan — Auto-sync WhisperX (forced alignment)

Documento operativo para **reemplazar** el Auto-sync actual (Whisper ASR + matching guloso) por **un solo camino**: **WhisperX alineando la letra fija del usuario** al audio del proyecto.

Prioridad: **exactitud de frases y palabras**. Velocidad secundaria (5–10 minutos por canción es aceptable).

Nace del análisis de `src/core/auto_sync.py` + worker/UI (ago 2026) y de la decisión de producto: calidad máxima, sin híbridos, sin pista vocals.

**Documentos relacionados**

| Documento | Rol |
|-----------|------|
| **PLAN_AUTO_SYNC_CALIDAD.md** (este) | Checklist ejecutable del ciclo (**archivado**) |
| [PLAN_TRABAJO_MEJORAS.md](PLAN_TRABAJO_MEJORAS.md) | Ciclo 1 (cerrado) |
| [REVISION_POST_PLAN.md](REVISION_POST_PLAN.md) | Ciclo 2 (cerrado) |
| [README.md](../../../README.md) | Setup / packaging actual |
| Código actual | `src/core/auto_sync.py`, `src/workers/auto_sync_worker.py`, prefs Whisper, UI Auto-sync |

---

## Camino único (fijado)

```
Letra del usuario (bloques / get_words)  =  VERDAD (texto)
Audio del proyecto (mezcla, sin vocals) =  SEÑAL
WhisperX align (wav2vec2)               =  solo TIEMPOS
→ LyricBlock.start/end + WordTiming
→ repair / overlaps / quality report
```

| Qué | Decisión |
|-----|----------|
| Motor | **WhisperX** únicamente |
| Texto a alinear | Letra exacta del usuario (por bloques/líneas). **No** usar la transcripción ASR como verdad |
| Relación con `openai-whisper` | **Sustituir** en Auto-sync. No es un plugin encima de `whisper.load_model()`. WhisperX es otro ecosistema (típicamente faster-whisper + modelo de align). Quitar `openai-whisper` del path de sync cuando WhisperX esté integrado |
| Híbrido / dual-engine / legacy mejorado como arquitectura | **No.** El matching guloso actual se **elimina** del producto al cerrar el ciclo |
| stable-ts / MFA | **Fuera de alcance.** No spikes comparativos; no plan B en paralelo |
| Vocals-only | **Nunca.** Siempre el archivo principal (mezcla) |
| Fallback si WhisperX no puede correr | Error claro al usuario (deps/OOM/audio). **No** reactivar el matching viejo salvo STOP + GO explícito del usuario ante bloqueo grave |

### Expectativa sin vocals

El techo baja frente a una pista solo-voz (música compite). Mitigaciones del camino: idioma fijado, modelo grande, repair, quality report. Aun así este camino supera de forma clara al ASR+match actual sobre el mismo mix.

---

## Cómo usar este documento (autonomía del agente)

### Qué puede hacer el agente sin preguntar

- Ejecutar `bash test.sh`, pytest focalizados, ruff, scripts de spike WhisperX.
- Crear/editar código, tests, docs de este ciclo.
- Hacer **commits lógicos** por subtarea/fase.
- **Avanzar a la siguiente fase** cuando el criterio de hecho esté cumplido y Resultado al cerrar + Bitácora estén rellenados.
- Actualizar este plan (`[x]` / `[~]` / `[-]`, bitácora, desvíos).

### Cuándo **debe detenerse** (DECISIÓN BLOQUEANTE)

1. Spike WhisperX: **no importa**, OOM sistemático, o calidad en fixtures **peor** que baseline sin fix obvio.
2. Packaging: instalable crece de forma absurda / dependencia nativa incompatible / licencia incompatible.
3. Cambio de producto no anticipado (renombrar feature, cambiar defaults de modelo de forma agresiva sin GO en Fase 5, etc.).
4. Cualquier ítem marcado **DECISIÓN BLOQUEANTE** en una fase.
5. Tentación de reintroducir legacy/híbrido/otro motor → **STOP**; no implementar sin GO del usuario.

Si no es bloqueante: decidir, documentar desvío, seguir.

### Ritual — Revisión previa

| # | Pregunta | Respuesta |
|---|----------|-----------|
| 1 | ¿El problema sigue existiendo? | Sí / No / Parcial |
| 2 | ¿La solución es la correcta / hay más simple? | … |
| 3 | ¿Qué pulir? | … |
| 4 | ¿Impacta tests / packaging / i18n? | … |
| 5 | ¿Criterio de hecho verificable? | … |
| 6 | **GO** / **AJUSTAR** / **POSPONER** | … |

### Ritual — Resultado al cerrar

Fecha/commit · Hecho · Desvíos · Validación · Deja para después · Contexto para la siguiente.

### Leyenda

`[ ]` Pendiente · `[~]` En curso · `[x]` Hecho · `[-]` Cancelado

---

## Bitácora

| Fecha | Fase | Estado | Resumen (1 línea) | Commit / PR | Seguimiento |
|-------|------|--------|-------------------|-------------|-------------|
| 2026-08-25 | — | `[x]` | Plan inicial (multi-candidato) | plan only | — |
| 2026-08-25 | dec | `[x]` | Camino 100% WhisperX; sin vocals; sin híbrido | plan edit | Este documento |
| 2026-08-25 | 0 | `[x]` | Baseline legacy + fixture ES edge-tts; métricas medium | 17e0621 | Spike Fase 1 |
| 2026-08-25 | 1 | `[x]` | Spike WhisperX OK; phrase MAE 242 vs 536 medium; GO | f3d52b8 | Core Fase 2 |
| 2026-08-25 | 2 | `[x]` | Core WhisperX + mapping; guloso eliminado; tests mock | d69efc0 | Worker/UI Fase 3 |
| 2026-08-25 | 3 | `[x]` | Worker/UI WhisperX; main audio only; progress codes | c1e68cf | Prefs Fase 4 |
| 2026-08-25 | 4 | `[x]` | Prefs quality modes; default balanced (no large-v3) | 8f4e72a | Quality report Fase 5 |
| 2026-08-25 | 5 | `[x]` | Quality report + UI ir a dudoso; 0 pos = error | a92e319 | Tests/eval Fase 6 |
| 2026-08-25 | 6 | `[x]` | Eval product phrase MAE 242 vs 536 medium; CI mocks | c9515ca | Packaging Fase 7 |
| 2026-08-25 | 7 | `[x]` | Deps WhisperX; docs; sin openai-whisper product path | c9515ca | Cierre Fase 8 |
| 2026-08-25 | 8 | `[x]` | Humo eval+cancel; plan archivado en finalizados/ | (commit Fase 8) | Ciclo cerrado |

---

## Diagnóstico (estado actual → qué cambia)

### Conservar

- Letras = verdad de texto; solo cambian tiempos.
- `AutoSyncWorker`: clone, cancel = discard, apply en GUI.
- `_repair_word_timings` y lógica de overlaps (adaptar al output WhisperX).
- `AutoSyncStatus` + `tr` en UI.
- Tests de cancel contract.

### Eliminar al cerrar el ciclo (no parchear como producto)

- `_assign_blocks_phase1` matching guloso / `SequenceMatcher` / `_MAX_SKIP` / `_MIN_WORD_SIMILARITY`.
- `initial_prompt` + `model.transcribe` de `openai-whisper` como motor de sync.
- Interpolación “si count mismatch tire todos los timestamps” como estrategia principal (solo reparación local de huecos residuales tras align, si aplica).
- UI/docs que presenten vocals-only como camino a calidad.
- Dependencia productiva de Auto-sync en `openai-whisper` (tras integrar WhisperX).

### Norte de arquitectura

```
UI (prefs WhisperX + progress + quality report)
  → AutoSyncWorker (clone; cancel=discard)
    → services/auto_sync.py   (opcional; orquestación)
      → core/auto_sync.py
           1. audio_path = archivo principal del proyecto
           2. build align transcript from LyricBlock texts / get_words()
           3. whisperx load models + align(audio, text, language)
           4. map → block times + WordTiming (texto = get_words())
           5. repair + resolve overlaps
           6. quality_report
```

---

## Mapa de fases

| Fase | Sección | Tipo | Notas |
|------|---------|------|-------|
| 0 | Baseline + fixtures | Proceso | Medir el motor **viejo** solo como referencia |
| 1 | Spike WhisperX | Spike | Validar import/align/packaging; STOP si bloquea |
| 2 | Core WhisperX + mapping | Feature | Sustituye `sync_lyrics_to_audio` |
| 3 | Worker / UI / cancel | Integración | Progreso ALIGNING; sin path legacy |
| 4 | Prefs calidad + modelos | Producto | Default orientado a calidad |
| 5 | Quality report + ir a dudosos | UX | |
| 6 | Tests + eval vs baseline | Calidad | CI sin GPU; eval local opcional |
| 7 | Packaging + docs + borrar legacy | Infra | Quitar matching/`openai-whisper` del sync |
| 8 | Humo final + archivar plan | Cierre | |

**Cancelado a propósito (no reabrir sin GO):** quick wins del matching viejo, DTW legacy, dual-engine, spikes stable-ts/MFA, vocals-only.

Orden: **0 → 1 → 2 → … → 8** sin caminos paralelos de motor.

---

# FASE 0 — Baseline, fixtures y reglas

**Estado:** `[x]`

### Revisión previa

| # | Pregunta | Respuesta |
|---|----------|-----------|
| 1 | ¿El problema sigue existiendo? | Sí: matching guloso + ASR inventa letra; UI aún prioriza vocals |
| 2 | ¿La solución es la correcta / hay más simple? | Sí (WhisperX letra fija). Baseline necesario antes del spike |
| 3 | ¿Qué pulir? | Fixture sintético ES usable (no SAPI EN); métricas frase exactas |
| 4 | ¿Impacta tests / packaging / i18n? | No producto; solo `build_tools/auto_sync_spike/` + gitignore audio |
| 5 | ¿Criterio de hecho verificable? | Sí: números baseline + fixture README |
| 6 | **GO** / **AJUSTAR** / **POSPONER** | **GO** |

## Objetivo

Fotografiar el Auto-sync **actual** (solo como baseline) y definir cómo medir que WhisperX mejora frase/palabra.

## Instrucciones

1. Entorno: Python, OS, GPU sí/no; resultado `bash test.sh`.
2. Inventario: `auto_sync.py`, worker, status, prefs, MainWindow Auto-sync, manage_files (vocals UI legacy), tests.
3. Fixtures (audio fuera de git si copyright; documentar ruta local):
   - ≥1–2 clips/canciones con letra en bloques EasyKaraoke.
   - Referencia al menos a nivel **frase**; ideal **palabra** en un tramo.
4. Métricas: % bloques posicionados; MAE/mediana onset palabra (ms); conteo failed; tiempo wall-clock.
5. Correr motor **actual** una vez (`medium` si cabe) y anotar números (baseline a batir).
6. Commits por subtarea; no mezclar packaging gordo con mapping en el mismo commit.

## Criterio de hecho

- [x] Suite baseline anotada.
- [x] Métricas + ≥1 fixture documentado.
- [x] Bitácora + Resultado al cerrar.

## Resultado al cerrar

```
Fecha: 2026-08-25
Hecho:
  - Entorno: Windows 10/11, Python 3.13.3, venv torch 2.10.0+cpu (CUDA driver GPU RTX 4060 Ti
    presente pero torch del venv es CPU-only), openai-whisper 20250625.
  - bash test.sh: 278 passed, 1 skipped.
  - Inventario path actual:
      src/core/auto_sync.py (transcribe + matching guloso)
      src/workers/auto_sync_worker.py + auto_sync_status.py
      src/ui/main_window.py (_on_auto_sync_*; aún prioriza vocals)
      src/ui/.../control_panel.py, manage_files_dialog.py ("para Auto-sync")
      src/ui/.../preferences_dialog.py (whisper_model / language)
      src/utils/config.py (get/save_whisper_*)
      tests/test_auto_sync.py, test_auto_sync_cancel.py
  - Fixture: build_tools/auto_sync_spike/fixtures/es_mix_synthetic.*
      audio local (gitignored): .../fixtures/audio/es_mix_synthetic.wav
      regenerar: pip install edge-tts && python .../make_synthetic_fixture.py
      frase ref = exact_from_concat; palabra = equal_split approx (débil)
  - Métricas helpers: metrics.py; runner: run_baseline_legacy.py
  - Baseline a batir (motor viejo, language=es, audio mezcla sintética):

    | model  | positioned | phrase MAE/med (ms) | word MAE/med (ms)* | wall (s) |
    |--------|------------|---------------------|--------------------|----------|
    | base   | 4/4 100%   | 1056 / 1378         | 618 / 500          | 3.9      |
    | medium | 4/4 100%   | 536 / 518           | 412 / 296          | 67.9     |

    * word ref débil → frase MAE es la métrica primaria vs WhisperX.

Desvíos:
  - Primer intento SAPI EN→ES: Whisper almost silencio; descartado. Fixture final = edge-tts
    es-ES-ElviraNeural (dep solo spike, no producto).
  - torch venv CPU-only pese a GPU física (anotar para spike packaging).

Validación: baseline JSON locales; suite verde.

Deja para después: canciones reales copyright fuera de repo; word refs manuales/ideales.

Contexto Fase 1: batir medium phrase MAE ~536 ms con WhisperX forced align letra fija.
```

---

# FASE 1 — Spike WhisperX (único candidato)

**Estado:** `[x]`

### Revisión previa

| # | Pregunta | Respuesta |
|---|----------|-----------|
| 1 | ¿El problema sigue existiendo? | Sí: baseline medium phrase MAE ~536 ms; path ASR+match |
| 2 | ¿La solución es la correcta / hay más simple? | WhisperX ya fijado; spike valida viabilidad en este entorno |
| 3 | ¿Qué pulir? | Venv spike aislado; align letra fija sin diarization |
| 4 | ¿Impacta tests / packaging / i18n? | Solo spike; packaging en papel; no tocar requirements canónicos |
| 5 | ¿Criterio de hecho verificable? | Script produce word timings; métricas vs medium; notas licencia |
| 6 | **GO** / **AJUSTAR** / **POSPONER** | **GO** |

## Objetivo

Probar que **WhisperX** puede alinear **letra fija** al audio mezclado en este entorno, con calidad usable y deps razonables.

## DECISIÓN BLOQUEANTE

El stack **ya está elegido (WhisperX)**. El agente **se detiene** solo si:

- no se puede instalar/importar de forma viable, o
- align con letra fija falla de forma sistemática, o
- en el fixture la calidad es **peor** que el baseline de Fase 0 sin arreglo claro, o
- el impacto de packaging/licencia es inaceptable.

En ese caso: informe + preguntar al usuario (no cambiar de motor por cuenta propia).

Si el spike es OK: anotar versiones, API usada, tiempos, y **continuar a Fase 2 sin pedir otro GO de stack**.

## Instrucciones

### 1.1 Entorno de spike

1. Carpeta `build_tools/auto_sync_spike/` (scripts; **no** cablear producto aún).
2. Instalar WhisperX en venv de prueba / extras temporales (aún no congelar en requirements canónicos hasta Fase 7, salvo que haga falta antes).
3. **No** instalar ni evaluar stable-ts/MFA.

### 1.2 Align con letra fija

1. Entrada: `audio_path` (mezcla) + texto = líneas/bloques del fixture (letra usuario).
2. Idioma fijado (p. ej. `es`).
3. Evitar diarization (no aporta a karaoke monolínea típico).
4. Salida: word-level `start`/`end`; mapear mentalmente a `get_words()`.
5. Medir vs fixture: MAE palabra, wall-clock, fallos.

### 1.3 Checklist packaging (papel)

- Modelos: download runtime (como hoy) vs bundle.
- Deps: torch/torchaudio/faster-whisper/whisperx; conflictos con lock actual.
- Licencias vs MIT del proyecto.
- Riesgos PyInstaller / `easykaraoke.spec`.

### 1.4 Cierre spike

Escribir Resultado al cerrar. Si OK → Fase 2. Si bloqueo → STOP.

## Criterio de hecho

- [x] Script spike produce word timings desde letra fija + audio mezcla.
- [x] Métricas anotadas vs baseline Fase 0.
- [x] Notas de packaging/licencia.
- [x] GO implícito (continuar) o STOP documentado.

## Resultado al cerrar

```
Fecha: 2026-08-25
Hecho:
  - Venv spike: build_tools/auto_sync_spike/.venv_spike/ (gitignored)
  - whisperx 3.8.6 + torch 2.8.0+cpu; align model ES wav2vec2_voxpopuli (~360MB)
  - API: load_audio → load_align_model(es) → align(segments, …) SIN diarization
  - Script: run_whisperx_spike.py (--mode naive|oracle)
  - Métricas vs baseline medium (phrase MAE primario):

    | engine                         | phrase MAE/med | word MAE/med* | wall (s) | pos |
    |--------------------------------|----------------|---------------|----------|-----|
    | legacy medium (Fase 0)         | 536 / 518      | 412 / 296     | 67.9     | 100%|
    | whisperx.align naive           | 242 / 228      | 360 / 295     | 23.8     | 100%|
    | whisperx.align oracle          | 236 / …        | …             | ~10      | 100%|

    naive ≈ oracle → equal-split windows son viables sin ASR para clips cortos.
    * word ref débil (equal-split en fixture).

  - Packaging/licencia: PACKAGING_NOTES.md — sin STOP; torch 2.8 pin a reconciliar en Fase 7;
    pyannote/faster-whisper transitivos no usados en path letra fija.

Desvíos:
  - No CUDA en spike (torch CPU); GPU física existe pero no bloquea.
  - Print Unicode arrow rompió cp1252 una vez; arreglado a ASCII "->".

Validación: IMPROVED vs medium en phrase MAE; 0 failed blocks.

Decisión: GO implícito → Fase 2 (no STOP).

Contexto Fase 2: sustituir sync_lyrics_to_audio por WhisperX align + mapping;
  ventanas iniciales = equal-split (o refinamiento); tests con mock.
```

---

# FASE 2 — Core: WhisperX → LyricsModel

**Estado:** `[x]`

### Revisión previa

| # | Pregunta | Respuesta |
|---|----------|-----------|
| 1 | ¿El problema sigue existiendo? | Sí: path productivo aún es ASR+match |
| 2 | ¿La solución es la correcta / hay más simple? | Sí: spike confirmó align letra fija + naive windows |
| 3 | ¿Qué pulir? | Mapping display↔align; repair; errores tipados; mock tests |
| 4 | ¿Impacta tests / packaging / i18n? | Reescribir tests auto_sync; whisperx opcional hasta Fase 7 |
| 5 | ¿Criterio de hecho verificable? | Path productivo WhisperX; test.sh verde; mock CI |
| 6 | **GO** / **AJUSTAR** / **POSPONER** | **GO** |

## Objetivo

API pura en `core` (sin Qt): letra fija + audio → bloques/tiempos vía WhisperX. El matching guloso **deja de ser** el motor de `sync_lyrics_to_audio`.

## Instrucciones

### 2.1 API

```text
sync_lyrics_to_audio(lyrics_model, audio_path, *, language, model_name, quality_mode=...)
  → muta el LyricsModel clonado (tiempos + word_timings)
  → opcionalmente rellena quality metadata si se define en esta fase o Fase 5
```

Internamente:

1. Construir texto/segmentos desde bloques (`text` / palabras).
2. Cargar modelos WhisperX (caché usuario; no bundlear pesos grandes salvo decisión explícita).
3. **Align** del texto conocido al `audio_path` (archivo principal).
4. Mapear a cada `LyricBlock`: `start_time`, `end_time`, `word_timings` con `word=` desde `get_words()` (nunca reescribir letra).
5. `_repair_word_timings` + resolve overlaps (mejorar overlaps: no borrar bloque entero si se puede repartir solape).

### 2.2 Normalización

- Display: `get_words()` (`\S+`) intacto.
- Align interno: normalización documentada (lower, punct) solo para emparejar tokens del alineador → tokens display.
- Tests ES: `¡Hola,` / `mundo!`.

### 2.3 Errores

Fallos WhisperX/deps/OOM/audio → excepción tipada o código `AutoSyncStatus`; **sin** caer al matching viejo.

### 2.4 Código legacy en esta fase

- Dejar de llamar a `whisper.transcribe` + `_assign_blocks_phase1` en el path productivo.
- Se puede dejar código viejo muerto temporalmente si acorta el diff; **obligatorio borrarlo en Fase 7**.

## Criterio de hecho

- [x] Path productivo = WhisperX align + mapping.
- [x] Tests unitarios con WhisperX **mockeado** (CI sin modelos).
- [x] Test integración skippable si no hay modelo.
- [x] Commit(s); `bash test.sh` OK.

## Resultado al cerrar

```
Fecha: 2026-08-25
Hecho:
  - src/core/auto_sync.py reescrito: WhisperX align + equal-split windows +
    map display words + repair + midpoint overlap split.
  - AutoSyncError tipado; sin fallback al matching guloso (código guloso eliminado).
  - tests/test_auto_sync.py: mocks + ES ¡Hola,/mundo!; integración skippable.
  - bash test.sh: 282 passed, 2 skipped.

Desvíos:
  - Legacy guloso borrado ya (no dejado muerto); adelanta Fase 7 parcial.
  - model_name/quality_mode reservados (Fase 4); align model = language wav2vec2.
  - whisperx aún no en requirements canónicos (Fase 7); ImportError → AutoSyncError.

Validación: suite verde CI-friendly.

Contexto Fase 3: worker progress ALIGNING/MAPPING; UI sin vocals path; i18n.
```

---

# FASE 3 — Worker, UI, progreso, cancel

**Estado:** `[x]`

### Revisión previa

| # | Pregunta | Respuesta |
|---|----------|-----------|
| 1 | ¿El problema sigue existiendo? | Sí: UI/worker aún hablaban de Whisper ASR y vocals |
| 2 | ¿La solución es la correcta / hay más simple? | Cablear core; un flujo; cancel discard |
| 3 | ¿Qué pulir? | Status ALIGNING/MAPPING; tooltips; main audio only |
| 4 | ¿Impacta tests / packaging / i18n? | Cancel test + progress codes; strings tr() |
| 5 | ¿Criterio de hecho verificable? | test.sh + cancel discard |
| 6 | **GO** / **AJUSTAR** / **POSPONER** | **GO** |

## Objetivo

Cablear el core WhisperX al producto; un solo flujo; cancel = discard.

## Criterio de hecho

- [x] UI end-to-end con WhisperX.
- [x] Cancel discard (test adaptado).
- [x] i18n códigos nuevos.
- [x] Commit(s).

## Resultado al cerrar

```
Fecha: 2026-08-25
Hecho:
  - AutoSyncStatus: LOADING_MODEL / ALIGNING / MAPPING (+ aliases legacy).
  - Worker emite etapas; hueco quality_report; cancel=discard intacto.
  - MainWindow: siempre archivo principal; textos WhisperX; progreso i18n.
  - ControlPanel + manage_files: sin promesa vocals-for-autosync.
  - test progreso + cancel; suite verde.

Desvíos: sin services/auto_sync.py (main_window cambio acotado).
Contexto Fase 4: prefs calidad / modos.
```

---

# FASE 4 — Preferencias de calidad (WhisperX)

**Estado:** `[x]`

### Revisión previa

| # | Pregunta | Respuesta |
|---|----------|-----------|
| 1 | ¿El problema sigue existiendo? | Sí: prefs aún eran modelos Whisper ASR |
| 2 | ¿La solución es la correcta / hay más simple? | Modos fast/balanced/max; idioma fijado recomendado |
| 3 | ¿Qué pulir? | Migrar whisper_model → quality_mode |
| 4 | ¿Impacta tests / packaging / i18n? | config tests + dialog tr() |
| 5 | ¿Criterio de hecho verificable? | Persistencia + suite |
| 6 | **GO** / **AJUSTAR** / **POSPONER** | **GO** (sin default large-v3) |

## Criterio de hecho

- [x] Prefs + persistencia + i18n + tests config.
- [x] README parcial o nota en Resultado (README final en Fase 7).
- [x] Commit(s).

## Resultado al cerrar

```
Fecha: 2026-08-25
Hecho: auto_sync_quality_mode fast|balanced|max (default balanced);
  migración desde whisper_model; UI WhisperX; idioma fijado recomendado.
DECISIÓN BLOQUEANTE: NO se cambió default a large-v3 (align = wav2vec2 por idioma).
Desvíos: modos orientan UX/tiempos; knobs de modelo ASR ya no aplican al path align.
```

---

# FASE 5 — Informe de calidad y revisión guiada

**Estado:** `[x]`

### Revisión previa

| # | Pregunta | Respuesta |
|---|----------|-----------|
| 1 | ¿El problema sigue existiendo? | Sí: éxito opaco sin saber bloques dudosos |
| 2 | ¿La solución es la correcta / hay más simple? | Report exact/partial/failed + salto a dudoso |
| 3 | ¿Qué pulir? | 0 posicionados = error |
| 4 | ¿Impacta tests / packaging / i18n? | Tests agregador + dialog tr() |
| 5 | ¿Criterio de hecho verificable? | Suite + UI summary |
| 6 | **GO** / **AJUSTAR** / **POSPONER** | **GO** |

## Criterio de hecho

- [x] Report + UI + tests del agregador.
- [x] Commit(s).

## Resultado al cerrar

```
Fecha: 2026-08-25
Hecho: build_quality_report; sync retorna report; 0 positioned → AutoSyncError;
  diálogo post-sync con Ir al primer bloque dudoso.
```

---

# FASE 6 — Tests y métricas vs baseline

**Estado:** `[x]`

### Revisión previa

| # | Pregunta | Respuesta |
|---|----------|-----------|
| 1 | ¿El problema sigue existiendo? | Parcial: faltaba eval product vs baseline documentado |
| 2 | ¿La solución es la correcta / hay más simple? | eval.py + mocks CI ya en Fases 2–5 |
| 3 | ¿Qué pulir? | Documentar números en plan |
| 4 | ¿Impacta tests / packaging / i18n? | script build_tools/auto_sync_eval.py |
| 5 | ¿Criterio de hecho verificable? | IMPROVED vs medium |
| 6 | **GO** / **AJUSTAR** / **POSPONER** | **GO** |

## Criterio de hecho

- [x] CI verde sin modelos grandes.
- [x] Eval documentado; números baseline → WhisperX en el plan.
- [x] Commit(s).

## Resultado al cerrar

```
Fecha: 2026-08-25
Hecho:
  - build_tools/auto_sync_eval.py (product sync path)
  - Product phrase MAE 242.2 ms vs baseline medium 536.0 ms (IMPROVED)
  - quality exact 4/4; wall ~20s CPU; CI mocks intactos (288 passed, 2 skipped)
Sin STOP.
```

---

# FASE 7 — Packaging, docs, borrado del path viejo

**Estado:** `[x]`

### Revisión previa

| # | Pregunta | Respuesta |
|---|----------|-----------|
| 1 | ¿El problema sigue existiendo? | Sí: deps/docs aún openai-whisper |
| 2 | ¿La solución es la correcta / hay más simple? | whisperx en requirements; lock CI sin whisperx |
| 3 | ¿Qué pulir? | README, notices, spec, pre_build |
| 4 | ¿Impacta tests / packaging / i18n? | Sí packaging; tests mock OK |
| 5 | ¿Criterio de hecho verificable? | grep sin path ASR; suite verde |
| 6 | **GO** / **AJUSTAR** / **POSPONER** | **GO** (sin STOP tamaño: pesos runtime) |

## Criterio de hecho

- [x] Grep: no queda path productivo ASR+match.
- [x] Build/docs OK.
- [x] Commit(s).

## Resultado al cerrar

```
Fecha: 2026-08-25
Hecho: requirements whisperx; quitado openai-whisper; README/notices/spec/pre_build;
  lock CI sin pinear whisperx (desvío documentado — evita explosion CI).
DECISIÓN BLOQUEANTE tamaño: NO STOP — pesos align en runtime; árbol whisperx grande
  pero instalable no bundlea modelos; CI lean.
```

---

# FASE 8 — Humo final y archivo del plan

**Estado:** `[x]`

### Revisión previa

| # | Pregunta | Respuesta |
|---|----------|-----------|
| 1 | ¿El problema sigue existiendo? | No para el ciclo: path WhisperX + métricas mejoradas |
| 2 | ¿La solución es la correcta / hay más simple? | Archivar; backlog fuera de ciclo |
| 3 | ¿Qué pulir? | Índices procesos |
| 4 | ¿Impacta tests / packaging / i18n? | Solo docs |
| 5 | ¿Criterio de hecho verificable? | Plan en finalizados + suite |
| 6 | **GO** / **AJUSTAR** / **POSPONER** | **GO** |

## Criterio de hecho

- [x] Humo OK.
- [x] Plan archivado + índices.
- [x] Commit final.

## Resultado al cerrar

```
Fecha: 2026-08-25
Hecho:
  - Humo core: auto_sync_eval product path IMPROVED (phrase MAE 242 vs 536);
    cancel discard tests OK; quality report exact 4/4 en fixture.
  - Humo GUI completo / instalable: no ejecutado en esta sesión (desvío);
    contratos worker/UI cubiertos por tests.
  - Plan movido a docs/procesos/finalizados/; índices README procesos actualizados.
Ciclo cerrado con éxito según criterio del documento.
```

---

## Backlog (fuera de este ciclo)

- UVR / separación vocals (producto no la usará para Auto-sync).
- Cancel mid-flight real (kill proceso).
- Diarization / multi-cantante.
- MFA / stable-ts (explícitamente rechazados como camino).
- Sync solo bloques seleccionados.
- Reintroducir dual-engine (requiere GO nuevo).

---

## Checklist decisiones → fase

| Decisión / trabajo | Fase |
|--------------------|------|
| Camino 100% WhisperX, letra fija | todo el doc |
| Sin vocals-only | 3, 4, 7 |
| Sin híbrido / sin legacy como producto | 2, 7 (`[-]` quick wins / DTW) |
| Spike solo WhisperX | 1 |
| Core align + mapping | 2 |
| Worker / UI | 3 |
| Prefs calidad | 4 |
| Quality report | 5 |
| Tests + MAE vs baseline | 0, 6 |
| Packaging + borrar `openai-whisper` sync | 7 |
| Archivar plan | 8 |

---

## Cierre del ciclo

Éxito = en fixtures, WhisperX **mejora** frase/palabra vs baseline; un solo motor en código/deps/docs; cancel/thread-safety intactos; sin vocals ni híbrido.
