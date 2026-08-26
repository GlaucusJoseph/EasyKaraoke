# Plan — Auto-sync: ventanas con línea temporal de voz (fix intro)

Documento operativo para **corregir** el fallo de Auto-sync donde el primer subtítulo arranca en ~0 s aunque la voz empiece ~10 s después (intro instrumental / silencio), y para **subir el techo de calidad** con señal vocals opcional y anclas manuales opcionales.

Prioridad: **exactitud de onset de frase** (especialmente el primer bloque) sin romper el camino WhisperX letra fija. Velocidad secundaria (5–10 minutos por canción sigue siendo aceptable).

Nace del diagnóstico post-ciclo WhisperX (ago 2026): equal-split sobre duración total + bug/comportamiento de align con ventanas acolchadas; quality report estructural; fixtures sin intro. Ampliado (ago 2026) con GO usuario: vocals preferente opcional + anclas 1ª/última (modo A+); two-pass fuera de ciclo.

**Documentos relacionados**

| Documento | Rol |
|-----------|-----|
| **PLAN_AUTO_SYNC_INTRO_VENTANAS.md** (este) | Checklist ejecutable del ciclo (**archivado**) |
| [PLAN_AUTO_SYNC_CALIDAD.md](PLAN_AUTO_SYNC_CALIDAD.md) | Ciclo previo (archivado): WhisperX letra fija |
| [README.md](../../../README.md) | Setup / packaging |
| Código actual | `src/core/auto_sync.py`, `src/workers/auto_sync_worker.py`, prefs, UI Auto-sync / manage_files (vocals), `tests/test_auto_sync.py`, `build_tools/auto_sync_*` |

---

## Camino único (fijado)

```
Letra del usuario (bloques / get_words)     = VERDAD (texto)
Audio de sync                               = vocals_file SI existe y es válido;
                                              si no → archivo principal (mezcla)
ASR WhisperX / faster-whisper               = solo INTERVALOS DE VOZ (texto ASR descartado)
Anclas opcionales (1er + último bloque)     = si ambos posicionados → span [t0, t1]
Mapear bloques → reloj de voz (en span)     = ventanas rough
WhisperX align (wav2vec2, versión sana)     = TIEMPOS finos
→ LyricBlock.start/end + WordTiming
→ repair / overlaps / quality report (con señales temporales)
```

| Qué | Decisión |
|-----|----------|
| Motor de sync | **WhisperX align** sobre letra fija |
| Audio de sync | **Vocals opcional preferente:** si el proyecto tiene `vocals_file` usable → usarlo para timeline + align; si no → mezcla (main). **Sin UVR embebido** (el usuario aporta el stem) |
| Origen de ventanas | **Línea temporal de voz** (ASR timestamps only). **No** equal-split sobre `[0, duración]` como camino principal |
| Anclas manuales | **Modo A+ (fijado):** si el **primer** y el **último** bloque *con texto* están `is_positioned()`, el span de trabajo es `[first.start_time, last.end_time]`. Dentro de ese span: speech-clock con intervalos recortados al span; si no hay intervalos → equal-split **solo dentro del span**. Si falta alguna ancla → speech-timeline completo sobre el audio de sync |
| Texto ASR | **Descartado.** No se muestra, no se alinea, no se hace matching guloso con la letra |
| Matching guloso / SequenceMatcher | **Prohibido** |
| UVR / separación dentro de la app | **Fuera de alcance** este ciclo |
| MFA / dual-engine / reactivar legacy | **Fuera de alcance** sin GO nuevo |
| Two-pass refine (realinear con ventanas de 1ª pasada) | **Fuera de alcance** este ciclo (dejar para después) |
| WhisperX pin | Fijar versión con align sano (**3.8.2** al inicio, o equivalente verificado) + sanitizar OOV solo para CTC |
| Fallback si no hay speech detectado | Equal-split en span (anclas) o full-duration **solo** como último recurso + quality report **dudoso** |
| Fallback si WhisperX no corre | Error claro; **no** reactivar matching viejo |

### Por qué modo A+ (elección del agente, GO usuario)

- **A puro** (solo equal-split entre anclas): simple, pero desperdicia el speech-clock en el medio.
- **B** (speech siempre + anclas como soft constraints): más complejo, conflictos ASR↔usuario.
- **A+**: si el usuario marcó bordes, **confía en ese span**; dentro, speech-clock si hay voz detectada. Sin anclas, speech-timeline completo. Claro, testeable, robusto.

### Qué **no** es este ciclo

- No es “volver al ASR+match”.
- No es un offset fijo de intro ni un pin de versión aislado.
- No es MFA, dual-engine, UVR embebido, ni two-pass refine.
- No obliga vocals ni anclas: ambos son **opcionales** que suben calidad cuando existen.

### Expectativa

Equal-split full-duration era válido solo para clips cortos sin intro. Canciones reales **requieren** ventanas ancladas a voz (y/o anclas manuales). Vocals stem sube el techo del align en mezcla; no sustituye el speech-timeline.

---

## Cómo usar este documento (autonomía del agente)

### Qué puede hacer el agente sin preguntar

- Ejecutar `bash test.sh`, pytest focalizados (`tests/test_auto_sync.py`, cancel, etc.), ruff.
- Ejecutar scripts de spike/eval en `build_tools/auto_sync_spike/` y `build_tools/auto_sync_eval.py` (venv spike o deps instaladas).
- Crear/editar código, tests, fixtures, docs de este ciclo.
- Hacer **commits lógicos** por subtarea/fase (mensaje claro; un tema por commit).
- **Avanzar a la siguiente fase** cuando el criterio de hecho esté cumplido y Resultado al cerrar + Bitácora estén rellenados.
- Actualizar este plan (`[x]` / `[~]` / `[-]`, bitácora, desvíos).
- Decidir detalles de implementación no bloqueantes (nombres de helpers, márgenes ±0.3–0.8 s, status codes internos) y documentarlos.

### Cuándo **debe detenerse** (DECISIÓN BLOQUEANTE)

1. Spike/eval con fixture de **intro**: calidad **peor** que equal-split en el fixture corto **sin** fix obvio, o intro sigue fallando tras speech-timeline + pin.
2. Pin WhisperX 3.8.2 (u otra) **rompe** deps/packaging de forma incompatible sin reconciliación clara.
3. Tentación de reintroducir matching guloso, dual-engine, MFA, UVR embebido, o two-pass → **STOP**; no implementar sin GO del usuario.
4. Cambio de producto no anticipado (renombrar feature, defaults agresivos, UI mayor) sin GO.
5. Cualquier ítem marcado **DECISIÓN BLOQUEANTE** en una fase.
6. OOM sistemático / imposibilidad de correr ASR-timeline + align en CPU en canciones típicas sin mitigación documentada.

Si no es bloqueante: decidir, documentar desvío, seguir.

**Nota:** vocals **preferente opcional** y anclas **A+** ya tienen GO (2026-08-25). No son STOP; son parte del camino.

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

## Prompt para poner al agente a trabajar

Copiar y pegar en un chat nuevo (modo Agent):

```
Lee y ejecuta el plan operativo:

docs/procesos/PLAN_AUTO_SYNC_INTRO_VENTANAS.md

Seguí las reglas de autonomía del documento:
- Ejecutá tests en terminal (bash test.sh, pytest focalizados, scripts de eval/spike).
- Hacé commits lógicos por subtarea/fase.
- Avanzá solo de fase en fase; actualizá bitácora + Resultado al cerrar.
- STOP solo ante DECISIÓN BLOQUEANTE o ítems marcados así en el plan.
- No reintroduzcas matching guloso, dual-engine, MFA, UVR embebido ni two-pass.
- SÍ implementá (ya tienen GO): vocals opcional preferente + anclas 1ª/última modo A+.

Empezá por la primera fase pendiente (Fase 0) y continuá hasta cerrar el ciclo o un STOP.
```

---

## Bitácora

| Fecha | Fase | Estado | Resumen (1 línea) | Commit / PR | Seguimiento |
|-------|------|--------|-------------------|-------------|-------------|
| 2026-08-25 | — | `[x]` | Plan creado tras diagnóstico intro≈0 + tests ciegos | plan only | Fase 0 |
| 2026-08-25 | dec | `[x]` | GO: vocals preferente opcional; anclas A+; two-pass fuera | plan edit | Este documento |
| 2026-08-25 | 0 | `[x]` | Fixture intro + baseline: block0 0s vs ref 10s; QR exact=4 | cd3e81e | Fase 1 |
| 2026-08-25 | 1 | `[x]` | Spike GO: intro block0 10s→220ms; corto sin regresión (wx 3.8.6) | 17eb884 | Fase 2 |
| 2026-08-25 | 2 | `[x]` | Core speech-clock + A+; intro product block0_err=220ms | d87da11 | Fase 3 |
| 2026-08-25 | 3 | `[x]` | Pin whisperx==3.8.6 + sanitize CTC for align | 2c0cb8e | Fase 4 |
| 2026-08-25 | 4 | `[x]` | Vocals preferente + report temporal + ESTIMATING_SPEECH | a272d72 | Fase 5 |
| 2026-08-25 | 5–7 | `[x]` | Gates + README + humo; plan archivado | (cierre) | — |

---

## Diagnóstico (origen → qué cambia)

### Origen del fallo (confirmado)

1. `_build_equal_split_segments` reparte `[0, duración]` → bloque 0 siempre con ventana desde **0**.
2. `whisperx.align` **fuerza** el texto **dentro** de esa ventana; no busca onset global.
3. Con intro ~10 s (y/o bug WhisperX 3.8.3–3.8.6 + OOV/puntuación), la primera frase queda en ~0 s.
4. `build_quality_report` solo valida estructura → “todos exactos” aunque el onset sea absurdo.
5. Fixture/eval sin intro → el ciclo previo no detectó el caso.
6. Auto-sync ignora `vocals_file` aunque la UI ya lo permite → techo bajo en mezcla.

### Conservar

- Letra = verdad de texto; `get_words()` / display intacto.
- `AutoSyncWorker`: clone, cancel = discard, apply en GUI.
- `_repair_word_timings`, `_resolve_block_overlaps`, mapping display↔align.
- Prefs de idioma de audio (para align **y** para ASR-timeline).
- UI de manage_files para cargar vocals (reutilizar; corregir tip/copy).

### Cambiar

- Constructor de ventanas: speech-timeline (+ anclas A+).
- Audio de sync: vocals si hay, else mezcla.
- Pin / sanitizado de WhisperX align.
- Quality report + fixtures/eval con intro.
- Progress UI: etapa “estimando voz” / timeline (código estable + `tr`).
- Tips UI: vocals **sí** ayuda Auto-sync; anclas 1ª/última opcionales mejoran intro/outro.

### Norte de arquitectura (post-ciclo)

```
UI (prefs + progress + quality report; vocals tip correcto)
  → AutoSyncWorker (clone; cancel=discard)
    → core/auto_sync.sync_lyrics_to_audio(audio_path=…)
         0. audio_path = vocals si válido else main (resuelto en UI/worker)
         1. opcional: leer anclas 1er/último bloque posicionados → span
         2. ASR/whisperx → speech intervals (DESCARTAR texto); clip al span si hay anclas
         3. build windows: blocks → speech clock (+ margin) | fallback equal-split en span/full
         4. sanitize text for CTC only; whisperx.align (versión pinneada)
         5. map → block times + WordTiming (texto = get_words())
         6. repair + resolve overlaps
         7. quality_report (estructura + señales temporales / fallback / audio usado)
```

---

## Mapa de fases

| Fase | Sección | Tipo | Notas |
|------|---------|------|-------|
| 0 | Fixture intro + baseline del fallo | Proceso | Reproducir onset≈0; métrica primer bloque |
| 1 | Spike speech-timeline + pin WhisperX | Spike | Validar intro; STOP si no mejora |
| 2 | Core: speech-clock + anclas A+ | Feature | Sustituye equal-split; helpers testeables |
| 3 | Align harden (pin + sanitize CTC) | Infra/calidad | Anti-bug wildcard / OOV |
| 4 | Vocals preferente + quality/UI | Integración/UX | Worker audio; tips; report temporal |
| 5 | Tests + eval gates | Calidad | Intro + anclas unit; CI mocks |
| 6 | Packaging, docs | Infra | Pin; README vocals/anclas |
| 7 | Humo final + archivar plan | Cierre | Mover a `finalizados/` |

**Cancelado a propósito (no reabrir sin GO):** offset fijo de intro, MFA, dual-engine, UVR embebido, two-pass refine, reactivar `_assign_blocks_phase1`.

Orden: **0 → 1 → 2 → … → 7**. No implementar Fase 2 en producto sin GO implícito de Fase 1 (spike OK).

---

# FASE 0 — Fixture con intro + fotografiar el fallo

**Estado:** `[x]`

### Revisión previa

| # | Pregunta | Respuesta |
|---|----------|-----------|
| 1 | ¿El problema sigue existiendo? | Sí: equal-split + align → onset≈0 con intro |
| 2 | ¿La solución es la correcta / hay más simple? | Primero medir; sin métrica el fix es ciego |
| 3 | ¿Qué pulir? | Fixture sintético con silencio/instrumental ~8–15 s antes de la 1ª frase |
| 4 | ¿Impacta tests / packaging / i18n? | Solo `build_tools/auto_sync_spike/fixtures/` (+ gitignore audio si aplica) |
| 5 | ¿Criterio de hecho verificable? | ref_start primer bloque ≥ 8 s; eval actual falla o MAE onset alto |
| 6 | **GO** / **AJUSTAR** / **POSPONER** | **GO** |

## Objetivo

Tener un fixture **con intro** y números del path **actual** (equal-split) que demuestren el fallo del primer bloque.

## Instrucciones

1. Extender o crear fixture (preferible sintético, sin copyright):
   - Audio: silencio o pad ~8–15 s + mismas frases TTS (o clip nuevo documentado).
   - `reference.json`: `ref_start` del **primer** bloque ≈ inicio real de voz (≠ 0).
   - Documentar en `fixtures/README.md`.
2. Correr path productivo actual (`sync_lyrics_to_audio` o eval) y anotar:
   - `predicted start` del bloque 0 vs `ref_start`.
   - phrase onset MAE (global y del primer bloque).
3. Confirmar que quality report puede marcar “exact” con onset malo (documentar).
4. Commit: fixture + docs + script/notas de baseline intro si aplica.

## Criterio de hecho

- [x] Fixture intro documentado (audio generable o ruta local).
- [x] Baseline numérico del fallo (bloque 0 onset).
- [x] Bitácora + Resultado al cerrar.

## Resultado al cerrar

```
Fecha: 2026-08-25
Hecho:
  - Fixture es_mix_synthetic_intro (pad 10 s; ref_start[0]=10.0; audio gitignored).
  - make_synthetic_fixture.py genera short+intro; README + BASELINE_INTRO.md.
  - auto_sync_eval.py acepta --fixture; baseline product path.
Desvíos: audio intro generado paddeando WAV corto (edge-tts no estaba en venv);
  regenerable con make_synthetic_fixture.py --intro-only cuando haya edge-tts.
Validación:
  block0 predicted=0.0 vs ref=10.0 (|err|=10000 ms); phrase MAE≈6445 ms;
  quality_report exact=4 pese a onset malo.
Deja para después: speech-timeline (Fase 1).
Contexto siguiente: spike equal_split vs speech_clock en intro + corto; pin WhisperX.
```

---

# FASE 1 — Spike: speech-timeline + pin WhisperX

**Estado:** `[x]`

### Revisión previa

| # | Pregunta | Respuesta |
|---|----------|-----------|
| 1 | ¿El problema sigue existiendo? | Sí (tras Fase 0) |
| 2 | ¿La solución es la correcta / hay más simple? | Spike fuera de producto; comparar equal-split vs speech-clock |
| 3 | ¿Qué pulir? | API mínima: intervals → windows; probar whisperx==3.8.2; opcional smoke con anclas |
| 4 | ¿Impacta tests / packaging / i18n? | Solo spike venv / scripts |
| 5 | ¿Criterio de hecho verificable? | Onset bloque 0 en intro fixture dentro de tolerancia (~1 s) |
| 6 | **GO** / **AJUSTAR** / **POSPONER** | **GO** (STOP si no mejora) |

## Objetivo

Probar **fuera del path productivo** que:

1. ASR → intervalos (ignorar texto) → equal-split sobre reloj de voz → align mejora el intro.
2. Pin `whisperx==3.8.2` (o verificación de align sano) reduce pegado al borde izquierdo.
3. (Opcional spike) anclas A+ con first/last ref forzado → ventanas en span correcto.

## Instrucciones

1. Script spike (p. ej. `run_speech_timeline_spike.py`) con modos:
   - `equal_split` (baseline producto).
   - `speech_clock` (ASR intervals → map blocks).
   - (opcional) `anchors_span` (span first/last ref + speech_clock dentro).
2. Probar en fixture intro **y** en `es_mix_synthetic` (no regresionar el corto).
3. Anotar versiones whisperx; si 3.8.6 falla y 3.8.2 mejora en ventanas acolchadas, documentarlo.
4. **DECISIÓN BLOQUEANTE:** si speech_clock no mejora intro de forma clara → STOP y reportar al usuario.

## Criterio de hecho

- [x] Spike documentado con métricas intro + clip corto.
- [x] Decisión GO / STOP escrita en Resultado.
- [x] Commit(s) de scripts/notas.

## Resultado al cerrar

```
Fecha: 2026-08-25
Hecho:
  - run_speech_timeline_spike.py (equal_split | speech_clock | anchors_span).
  - Intro: block0_err 10000 → 220 ms; phrase MAE 6445 → 236 ms.
  - Corto: sin regresión (~242 ms ambos modos).
  - Notas: SPIKE_SPEECH_TIMELINE.md
Desvíos: validado con whisperx 3.8.6 (no downgrade a 3.8.2 en spike);
  pin 3.8.2 diferido a Fase 3 (OOV). HF_HUB_DISABLE_SYMLINKS=1 en Windows.
Validación: onset intro ≪ 1 s; corto estable.
Decisión: **GO → Fase 2**
Deja para después: pin deps + sanitize CTC (Fase 3).
```

---

# FASE 2 — Core: speech-clock + anclas A+

**Estado:** `[x]`

### Revisión previa

| # | Pregunta | Respuesta |
|---|----------|-----------|
| 1 | ¿El problema sigue existiendo? | Sí en producto hasta cablear spike |
| 2 | ¿La solución es la correcta / hay más simple? | Sí tras GO Fase 1 |
| 3 | ¿Qué pulir? | Helpers puros: intervals, span anclas, speech-clock, fallback |
| 4 | ¿Impacta tests / packaging / i18n? | Tests mock; worker audio en Fase 4 |
| 5 | ¿Criterio de hecho verificable? | Unit tests mapeo + anclas; sync mockeado |
| 6 | **GO** / **AJUSTAR** / **POSPONER** | Solo tras GO Fase 1 |

## Objetivo

Sustituir equal-split full-duration como path principal por:

1. `_estimate_speech_intervals(audio_path, language, device) -> list[(start, end)]`  
   - WhisperX / faster-whisper; **descartar texto ASR**.
2. `_resolve_anchor_span(blocks) -> Optional[(t0, t1)]`  
   - Primer y último bloque **con texto** ambos `is_positioned()` → `(first.start, last.end)` si `t1 > t0`; si no → `None`.
3. `_build_speech_clock_segments(blocks, intervals, *, span=None, margin_s=...) -> list[dict]`  
   - Si `span`: clip intervals al span; speech-clock dentro del span.  
   - Sin intervals: equal-split **dentro del span** o full-duration + `windows_fallback=True`.
4. `sync_lyrics_to_audio`: anclas → intervals → windows → align → map → repair.

## Instrucciones

1. Helpers puros + tests (reloj vacío, un intervalo, gaps, N bloques, con/sin anclas, ancla inválida).
2. Mockear estimación de speech en CI.
3. Conservar mapping display / repair / overlaps.
4. **Prohibido:** SequenceMatcher / matching por texto ASR.
5. Commit(s); `bash test.sh` OK.

## Criterio de hecho

- [x] Path productivo usa speech-clock (+ A+ si hay anclas).
- [x] Equal-split solo fallback (span o full) + flag dudoso.
- [x] Tests unitarios + sync mockeado.
- [x] Commit(s); suite verde.

## Resultado al cerrar

```
Fecha: 2026-08-25
Hecho:
  - Helpers: _estimate_speech_intervals, _resolve_anchor_span,
    _build_speech_clock_segments (+ merge/clip/speech→wall).
  - sync_lyrics_to_audio: anclas → ASR intervals → speech-clock → align.
  - report.windows_fallback / report.anchor_span.
  - Tests unit + mocked sync; suite 298 passed.
Validación: eval intro product block0_err=220 ms (antes 10000).
Desvíos: speech fail → equal-split fallback (no abort); margin 0.5 s.
Deja para después: pin+sanitize (F3); vocals/UI/report temporal (F4).
```

---

# FASE 3 — Harden align: pin WhisperX + sanitize CTC

**Estado:** `[x]`

### Revisión previa

| # | Pregunta | Respuesta |
|---|----------|-----------|
| 1 | ¿El problema sigue existiendo? | Parcial: ventanas mejores + bug OOV/wildcard posible |
| 2 | ¿La solución es la correcta / hay más simple? | Pin verificado en Fase 1 + sanitize display≠align |
| 3 | ¿Qué pulir? | requirements / lock notes; no romper CI |
| 4 | ¿Impacta tests / packaging / i18n? | Sí packaging; tests de sanitize |
| 5 | ¿Criterio de hecho verificable? | Pin documentado; sanitize tested |
| 6 | **GO** / **AJUSTAR** / **POSPONER** | **GO** (STOP si pin imposible — reportar) |

## Objetivo

Reducir el pegado de palabras al borde izquierdo por bug/wildcard OOV.

## Instrucciones

1. Fijar `whisperx` a la versión validada en Fase 1 (default esperado: `==3.8.2`) en `requirements.txt` / `requirements-autosync.txt` y notas.
2. Sanitizar **solo** el `text` enviado a `whisperx.align`; display intacto.
3. Tests de sanitize.
4. Documentar pin (issues upstream #1220 / #1449).
5. **DECISIÓN BLOQUEANTE:** pin incompatible → STOP o desvío con GO usuario.

## Criterio de hecho

- [x] Pin (o equivalente) en deps + nota.
- [x] Sanitize CTC + tests.
- [x] Commit(s).

## Resultado al cerrar

```
Fecha: 2026-08-25
Hecho:
  - Pin whisperx==3.8.6 (versión validada en spike; no downgrade a 3.8.2).
  - _sanitize_text_for_ctc antes de align; display intacto.
  - Notas en requirements + PACKAGING_NOTES (#1220/#1449).
Desvíos: 3.8.6 en lugar de 3.8.2 — speech-windows ya corrigen intro;
  pin = versión verificada, no downgrade especulativo.
Validación: tests sanitize + suite auto_sync.
Decisión: OK (no STOP).
```

---

# FASE 4 — Vocals preferente + quality report temporal + UI

**Estado:** `[x]`

### Revisión previa

| # | Pregunta | Respuesta |
|---|----------|-----------|
| 1 | ¿El problema sigue existiendo? | UI ignora vocals; report “exact” engañoso |
| 2 | ¿La solución es la correcta / hay más simple? | Preferir vocals_file; report + progress |
| 3 | ¿Qué pulir? | Validar archivo existe; tip manage_files; i18n |
| 4 | ¿Impacta tests / packaging / i18n? | Worker/MainWindow; status; strings |
| 5 | ¿Criterio de hecho verificable? | Con vocals mock → audio_path=vocals; tip corregido |
| 6 | **GO** / **AJUSTAR** / **POSPONER** | **GO** (GO usuario 2026-08-25) |

## Objetivo

1. Auto-sync use **vocals** cuando el proyecto las tenga; si no, mezcla.
2. Quality report con señales temporales / fallback / (opcional) `audio_source: vocals|main`.
3. Progress + copy UI coherentes (vocals ayudan; anclas 1ª/última opcionales).

## Instrucciones

1. `MainWindow` / worker:  
   `sync_audio = vocals_path if usable else main_audio`.  
   Usable = path no vacío + `os.path.isfile`. Log/report qué audio se usó.
2. Corregir tip en `manage_files_dialog` (hoy dice que vocals **no** mejoran Auto-sync → mentira tras este ciclo).
3. Tooltip Auto-sync / post-sync: mencionar que vocals + marcar 1ª/última frase a mano mejoran calidad (breve).
4. Extender `build_quality_report`:
   - `windows_fallback` → dudoso.
   - onset ≈ `segment_in.start` (pegado a borde) → sospechoso.
   - (Opcional) score WhisperX si existe.
5. `AutoSyncStatus`: p. ej. `ESTIMATING_SPEECH` / `ALIGNING` / `MAPPING` + `tr`.
6. Cancel contract intacto; tests.
7. Commit(s).

## Criterio de hecho

- [x] Vocals preferente cableado + tip UI corregido.
- [x] Report temporal / fallback.
- [x] Progress + i18n.
- [x] Tests; commit(s).

## Resultado al cerrar

```
Fecha: 2026-08-25
Hecho:
  - resolve_sync_audio_path; MainWindow usa vocals si existe.
  - Tips manage_files + tooltips Auto-sync corregidos.
  - Quality: windows_fallback / onset_stuck → partial+dubious; audio_source.
  - ESTIMATING_SPEECH progress + tr; cancel OK.
Validación: 304 passed.
```

---

# FASE 5 — Tests + eval gates

**Estado:** `[x]`

### Revisión previa

| # | Pregunta | Respuesta |
|---|----------|-----------|
| 1 | ¿El problema sigue existiendo? | Debe quedar cubierto por tests/eval |
| 2 | ¿La solución es la correcta / hay más simple? | Gate intro + anclas unit + no regresión corto |
| 3 | ¿Qué pulir? | CI sin GPU; eval local con modelos |
| 4 | ¿Impacta tests / packaging / i18n? | tests + `auto_sync_eval` |
| 5 | ¿Criterio de hecho verificable? | intro onset umbral; anclas fuerzan span; corto OK |
| 6 | **GO** / **AJUSTAR** / **POSPONER** | **GO** |

## Objetivo

Que intro / anclas / fallback **no regresen en silencio**.

## Instrucciones

1. Unit: speech-clock, anclas A+ (con/sin), fallback, sanitize, report, resolución audio vocals vs main (puro o mock).
2. Eval: fixture corto + fixture intro (gate onset bloque 0).
3. Umbrales documentados (p. ej. |onset0 − ref0| ≤ 1000 ms en intro sintético).
4. CI mocks; eval real skippable sin whisperx/audio.
5. `bash test.sh` verde.

## Criterio de hecho

- [x] Gates documentados.
- [x] Suite CI verde.
- [x] Eval intro ejecutable con deps.
- [x] Commit(s).

## Resultado al cerrar

```
Fecha: 2026-08-25
Hecho: EVAL_GATES.md; intro gate ≤1000 ms in auto_sync_eval; suite 304 passed.
Validación: intro block0_err=220 ms GATE OK; short IMPROVED vs legacy.
```

---

# FASE 6 — Packaging, docs

**Estado:** `[x]`

### Revisión previa

| # | Pregunta | Respuesta |
|---|----------|-----------|
| 1 | ¿El problema sigue existiendo? | Docs/deps deben reflejar el nuevo camino |
| 2 | ¿La solución es la correcta / hay más simple? | Alinear README/requirements |
| 3 | ¿Qué pulir? | Vocals opcional; anclas; speech-timeline; pin |
| 4 | ¿Impacta tests / packaging / i18n? | requirements, README, spec si hace falta |
| 5 | ¿Criterio de hecho verificable? | README no dice “nunca vocals”; equal-split no es el camino |
| 6 | **GO** / **AJUSTAR** / **POSPONER** | **GO** |

## Objetivo

Deps/docs coherentes.

## Instrucciones

1. Pin whisperx + notas lock CI.
2. README: speech-timeline; letra = verdad; vocals preferente si hay; anclas 1ª/última opcionales; sin UVR embebido.
3. Spec / pre_build si hace falta.
4. Commit(s).

## Criterio de hecho

- [x] Deps + docs alineados.
- [x] Commit(s).

## Resultado al cerrar

```
Fecha: 2026-08-25
Hecho: README + requirements pin 3.8.6 + PACKAGING_NOTES; sin UVR; vocals preferente documentado.
```

---

# FASE 7 — Humo final + archivar plan

**Estado:** `[x]`

### Revisión previa

| # | Pregunta | Respuesta |
|---|----------|-----------|
| 1 | ¿El problema sigue existiendo? | No en fixtures intro+corto si el ciclo cerró bien |
| 2 | ¿La solución es la correcta / hay más simple? | Cierre + archivo |
| 3 | ¿Qué pulir? | Bitácora; README procesos |
| 4 | ¿Impacta tests / packaging / i18n? | Mover a finalizados |
| 5 | ¿Criterio de hecho verificable? | Humo eval intro + test.sh + cancel |
| 6 | **GO** / **AJUSTAR** / **POSPONER** | **GO** |

## Objetivo

Validar end-to-end y archivar.

## Instrucciones

1. Humo: eval intro + eval corto + cancel discard.
2. `docs/procesos/README.md`: sacar de “En curso”; añadir a finalizados.
3. Mover a `docs/procesos/finalizados/PLAN_AUTO_SYNC_INTRO_VENTANAS.md` y ajustar links.
4. Commit de cierre.

## Criterio de hecho

- [x] Humo OK.
- [x] Plan archivado + índices actualizados.
- [x] Bitácora completa.

## Resultado al cerrar

```
Fecha: 2026-08-25
Hecho: Humo intro GATE OK + suite 304 + cancel tests; plan → finalizados/.
Ciclo cerrado.
```

---

## Fuera de alcance (recordatorio)

- Offset manual fijo de intro como “solución”.
- MFA / stable-ts / segundo motor.
- Matching guloso ASR↔letra.
- **UVR / separación embebida** en la app (el usuario puede aportar vocals).
- **Two-pass refine** (dejar para un ciclo futuro).
- Anclas u vocals **obligatorias**.
- Rediseño mayor de prefs/UI salvo progress/quality/tips mínimos.

---

## Definición de éxito del ciclo

1. Fixture **con intro**: onset del primer bloque dentro del umbral vs referencia.
2. Fixture **corto sin intro**: sin regresión material vs métricas post-ciclo WhisperX.
3. Con anclas 1ª/última posicionadas: ventanas respetan el span (tests).
4. Con `vocals_file`: Auto-sync usa esa pista; sin ella, mezcla.
5. Quality report no celebra onsets absurdos como “todos exactos” ante fallback/borde.
6. Camino documentado: (vocals|mix) → speech-timeline (± anclas A+) → align letra fija.
7. Suite `bash test.sh` verde; STOP solo en bloqueantes.
