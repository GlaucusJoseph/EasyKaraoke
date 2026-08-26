# Plan — Auto-sync: ventanas con línea temporal de voz (fix intro)

Documento operativo para **corregir** el fallo de Auto-sync donde el primer subtítulo arranca en ~0 s aunque la voz empiece ~10 s después (intro instrumental / silencio).

Prioridad: **exactitud de onset de frase** (especialmente el primer bloque) sin romper el camino WhisperX letra fija. Velocidad secundaria (5–10 minutos por canción sigue siendo aceptable).

Nace del diagnóstico post-ciclo WhisperX (ago 2026): equal-split sobre duración total + bug/comportamiento de align con ventanas acolchadas; quality report estructural; fixtures sin intro.

**Documentos relacionados**

| Documento | Rol |
|-----------|-----|
| **PLAN_AUTO_SYNC_INTRO_VENTANAS.md** (este) | Checklist ejecutable del ciclo (**activo**) |
| [PLAN_AUTO_SYNC_CALIDAD.md](finalizados/PLAN_AUTO_SYNC_CALIDAD.md) | Ciclo previo (archivado): WhisperX letra fija |
| [README.md](../../README.md) | Setup / packaging |
| Código actual | `src/core/auto_sync.py`, `src/workers/auto_sync_worker.py`, prefs, UI Auto-sync, `tests/test_auto_sync.py`, `build_tools/auto_sync_*` |

---

## Camino único (fijado)

```
Letra del usuario (bloques / get_words)     = VERDAD (texto)
Audio del proyecto (mezcla, sin vocals)     = SEÑAL
ASR WhisperX / faster-whisper               = solo INTERVALOS DE VOZ (texto ASR descartado)
Mapear bloques → reloj de voz → ventanas    = ventanas rough
WhisperX align (wav2vec2, versión sana)     = TIEMPOS finos
→ LyricBlock.start/end + WordTiming
→ repair / overlaps / quality report (con señales temporales)
```

| Qué | Decisión |
|-----|----------|
| Motor de sync | **WhisperX align** sobre letra fija (igual que el ciclo previo) |
| Origen de ventanas | **Línea temporal de voz** (ASR timestamps only). **No** equal-split sobre `[0, duración]` como camino principal |
| Texto ASR | **Descartado.** No se muestra, no se alinea, no se hace matching guloso con la letra |
| Matching guloso / SequenceMatcher | **Prohibido.** Mapeo por posición en el reloj de voz / duración, no por similitud de texto |
| Vocals-only / UVR | **Nunca** para Auto-sync |
| MFA / dual-engine / reactivar legacy | **Fuera de alcance** sin GO nuevo del usuario |
| WhisperX pin | Fijar versión con align sano (**3.8.2** al inicio del ciclo, o equivalente verificado) + sanitizar OOV solo para CTC |
| Fallback si no hay speech detectado | Equal-split full-duration **solo** como último recurso + quality report **dudoso** (nunca “todos exactos” silenciosos) |
| Fallback si WhisperX no corre | Error claro; **no** reactivar matching viejo |

### Qué **no** es este ciclo

- No es “volver al ASR+match”.
- No es un offset fijo de intro ni un pin de versión aislado.
- No es MFA ni un segundo motor de producto.

### Expectativa

Equal-split era válido solo para clips cortos sin intro (fixture sintético). Canciones reales con intro instrumental **requieren** ventanas ancladas a voz. El techo en mezcla sigue siendo más bajo que vocals-only; este ciclo no cambia esa regla.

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

1. Spike/eval con fixture de **intro**: calidad **peor** que el camino actual equal-split en el fixture corto **sin** fix obvio, o intro sigue fallando tras speech-timeline + pin.
2. Pin WhisperX 3.8.2 (u otra) **rompe** deps/packaging de forma incompatible sin reconciliación clara.
3. Tentación de reintroducir matching guloso, dual-engine, MFA, o vocals-only → **STOP**; no implementar sin GO del usuario.
4. Cambio de producto no anticipado (renombrar feature, cambiar defaults agresivos, UI mayor) sin GO.
5. Cualquier ítem marcado **DECISIÓN BLOQUEANTE** en una fase.
6. OOM sistemático / imposibilidad de correr ASR-timeline + align en CPU en canciones típicas sin mitigación documentada.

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
- No reintroduzcas matching guloso, dual-engine, MFA ni vocals-only.

Empezá por la primera fase pendiente (Fase 0) y continuá hasta cerrar el ciclo o un STOP.
```

---

## Bitácora

| Fecha | Fase | Estado | Resumen (1 línea) | Commit / PR | Seguimiento |
|-------|------|--------|-------------------|-------------|-------------|
| 2026-08-25 | — | `[x]` | Plan creado tras diagnóstico intro≈0 + tests ciegos | plan only | Fase 0 |

---

## Diagnóstico (origen → qué cambia)

### Origen del fallo (confirmado)

1. `_build_equal_split_segments` reparte `[0, duración]` → bloque 0 siempre con ventana desde **0**.
2. `whisperx.align` **fuerza** el texto **dentro** de esa ventana; no busca onset global.
3. Con intro ~10 s (y/o bug WhisperX 3.8.3–3.8.6 + OOV/puntuación), la primera frase queda en ~0 s.
4. `build_quality_report` solo valida estructura → “todos exactos” aunque el onset sea absurdo.
5. Fixture/eval sin intro → el ciclo previo no detectó el caso.

### Conservar

- Letra = verdad de texto; `get_words()` / display intacto.
- `AutoSyncWorker`: clone, cancel = discard, apply en GUI.
- `_repair_word_timings`, `_resolve_block_overlaps`, mapping display↔align.
- Audio = archivo principal (mezcla).
- Prefs de idioma de audio (para align **y** para ASR-timeline).

### Cambiar

- Constructor de ventanas: speech-timeline → slots por bloque.
- Pin / sanitizado de WhisperX align.
- Quality report + fixtures/eval con intro.
- Progress UI: etapa “estimando voz” / timeline (código estable + `tr`).

### Norte de arquitectura (post-ciclo)

```
UI (prefs + progress + quality report)
  → AutoSyncWorker (clone; cancel=discard)
    → core/auto_sync.sync_lyrics_to_audio
         1. audio_path = archivo principal
         2. ASR/whisperx → speech intervals (DESCARTAR texto)
         3. build windows: lyric blocks mapped onto speech clock (+ margin)
         4. sanitize text for CTC only; whisperx.align (versión pinneada)
         5. map → block times + WordTiming (texto = get_words())
         6. repair + resolve overlaps
         7. quality_report (estructura + señales temporales / sospechosos)
```

---

## Mapa de fases

| Fase | Sección | Tipo | Notas |
|------|---------|------|-------|
| 0 | Fixture intro + baseline del fallo | Proceso | Reproducir onset≈0; métrica primer bloque |
| 1 | Spike speech-timeline + pin WhisperX | Spike | Validar intro; STOP si no mejora |
| 2 | Core: ventanas speech-clock | Feature | Sustituye equal-split como path principal |
| 3 | Align harden (pin + sanitize CTC) | Infra/calidad | Anti-bug wildcard / OOV |
| 4 | Quality report temporal + UI | UX | Dudosos reales; progress codes |
| 5 | Tests + eval gates | Calidad | CI mocks; eval intro obligatorio en local/spike |
| 6 | Packaging, docs, prefs si hace falta | Infra | Pin en requirements; README |
| 7 | Humo final + archivar plan | Cierre | Mover a `finalizados/` |

**Cancelado a propósito (no reabrir sin GO):** offset fijo de intro, MFA, dual-engine, vocals-only, reactivar `_assign_blocks_phase1`.

Orden: **0 → 1 → 2 → … → 7**. No implementar Fase 2 en producto sin GO implícito de Fase 1 (spike OK).

---

# FASE 0 — Fixture con intro + fotografiar el fallo

**Estado:** `[ ]`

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

- [ ] Fixture intro documentado (audio generable o ruta local).
- [ ] Baseline numérico del fallo (bloque 0 onset).
- [ ] Bitácora + Resultado al cerrar.

## Resultado al cerrar

```
(pendiente)
```

---

# FASE 1 — Spike: speech-timeline + pin WhisperX

**Estado:** `[ ]`

### Revisión previa

| # | Pregunta | Respuesta |
|---|----------|-----------|
| 1 | ¿El problema sigue existiendo? | Sí (tras Fase 0) |
| 2 | ¿La solución es la correcta / hay más simple? | Spike fuera de producto; comparar equal-split vs speech-clock |
| 3 | ¿Qué pulir? | API mínima: intervals → windows; probar whisperx==3.8.2 |
| 4 | ¿Impacta tests / packaging / i18n? | Solo spike venv / scripts |
| 5 | ¿Criterio de hecho verificable? | Onset bloque 0 en intro fixture dentro de tolerancia (~1 s) |
| 6 | **GO** / **AJUSTAR** / **POSPONER** | **GO** (STOP si no mejora) |

## Objetivo

Probar **fuera del path productivo** que:

1. ASR → intervalos (ignorar texto) → equal-split sobre reloj de voz → align mejora el intro.
2. Pin `whisperx==3.8.2` (o verificación de align sano) reduce pegado al borde izquierdo.

## Instrucciones

1. Script spike (p. ej. `run_speech_timeline_spike.py`) con modos:
   - `equal_split` (baseline producto).
   - `speech_clock` (ASR intervals → map blocks).
2. Probar en fixture intro **y** en `es_mix_synthetic` (no regresionar el corto).
3. Anotar versiones whisperx; si 3.8.6 falla y 3.8.2 mejora en ventanas acolchadas, documentarlo.
4. **DECISIÓN BLOQUEANTE:** si speech_clock no mejora intro de forma clara → STOP y reportar al usuario.

## Criterio de hecho

- [ ] Spike documentado con métricas intro + clip corto.
- [ ] Decisión GO / STOP escrita en Resultado.
- [ ] Commit(s) de scripts/notas.

## Resultado al cerrar

```
(pendiente)
```

---

# FASE 2 — Core: ventanas speech-clock en `auto_sync.py`

**Estado:** `[ ]`

### Revisión previa

| # | Pregunta | Respuesta |
|---|----------|-----------|
| 1 | ¿El problema sigue existiendo? | Sí en producto hasta cablear spike |
| 2 | ¿La solución es la correcta / hay más simple? | Sí tras GO Fase 1 |
| 3 | ¿Qué pulir? | Helpers puros testeables; fallback dudoso |
| 4 | ¿Impacta tests / packaging / i18n? | Tests mock ASR timeline; worker progress después |
| 5 | ¿Criterio de hecho verificable? | Unit tests del mapeo reloj; sync mockeado |
| 6 | **GO** / **AJUSTAR** / **POSPONER** | Solo tras GO Fase 1 |

## Objetivo

Sustituir equal-split full-duration como path principal por:

1. `_estimate_speech_intervals(audio_path, language, device) -> list[(start, end)]`  
   - Usa WhisperX / faster-whisper.  
   - **No** persiste ni alinea el texto ASR.
2. `_build_speech_clock_segments(blocks, intervals, *, margin_s=...) -> list[dict]`  
   - Reloj de voz; un slot por bloque usable; márgenes; clamp a duración audio.
3. `sync_lyrics_to_audio`: speech-clock → align → map → repair.  
   - Si `intervals` vacío: fallback equal-split + flag interno `windows_fallback=True` para quality report.

## Instrucciones

1. Extraer helpers con tests unitarios (reloj vacío, un intervalo, gaps, N bloques).
2. Mockear la estimación de speech en CI (no bajar modelos).
3. Conservar mapping display / repair / overlaps.
4. **Prohibido:** SequenceMatcher / matching por texto ASR.
5. Commit(s); `bash test.sh` OK.

## Criterio de hecho

- [ ] Path productivo usa speech-clock (equal-split solo fallback).
- [ ] Tests unitarios del mapeo + sync mockeado.
- [ ] Sin matching guloso.
- [ ] Commit(s); suite verde.

## Resultado al cerrar

```
(pendiente)
```

---

# FASE 3 — Harden align: pin WhisperX + sanitize CTC

**Estado:** `[ ]`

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
2. Sanitizar **solo** el `text` enviado a `whisperx.align` (puntuación / chars fuera de vocab cuando aplique); `WordTiming.word` y `block.text` siguen siendo display.
3. Tests: sanitize no altera display mapping.
4. Documentar en README / PACKAGING_NOTES el pin y el motivo (issue upstream #1220 / #1449).
5. **DECISIÓN BLOQUEANTE:** pin incompatible con torch/packaging → STOP o desvío documentado con GO usuario.

## Criterio de hecho

- [ ] Pin (o equivalente) en deps + nota.
- [ ] Sanitize CTC + tests.
- [ ] Commit(s).

## Resultado al cerrar

```
(pendiente)
```

---

# FASE 4 — Quality report temporal + UI progress

**Estado:** `[ ]`

### Revisión previa

| # | Pregunta | Respuesta |
|---|----------|-----------|
| 1 | ¿El problema sigue existiendo? | UX aún puede decir “exactos” ante onset dudoso |
| 2 | ¿La solución es la correcta / hay más simple? | Señales temporales + etapa progress |
| 3 | ¿Qué pulir? | i18n; no alarmismo falso |
| 4 | ¿Impacta tests / packaging / i18n? | Status codes + `tr` + tests report |
| 5 | ¿Criterio de hecho verificable? | Fallback → dubious; edge-pinned → dubious |
| 6 | **GO** / **AJUSTAR** / **POSPONER** | **GO** |

## Objetivo

Que “éxito” no signifique solo estructura válida.

## Instrucciones

1. Extender `build_quality_report` (o helper) con señales, p. ej.:
   - `windows_fallback` → bloques / run dudosos.
   - onset del bloque ≈ `segment_in.start` (pegado al borde izquierdo de la ventana) → sospechoso.
   - (Opcional) score medio de palabras WhisperX si está disponible.
2. UI: resumen post-sync refleja dudosos reales; “ir al primero dudoso” sigue funcionando.
3. `AutoSyncStatus`: etapa clara p. ej. `ESTIMATING_SPEECH` / `ALIGNING` / `MAPPING` + labels `tr`.
4. Tests del report; cancel contract intacto.
5. Commit(s).

## Criterio de hecho

- [ ] Report con señales temporales / fallback.
- [ ] Progress + i18n.
- [ ] Tests; commit(s).

## Resultado al cerrar

```
(pendiente)
```

---

# FASE 5 — Tests + eval gates

**Estado:** `[ ]`

### Revisión previa

| # | Pregunta | Respuesta |
|---|----------|-----------|
| 1 | ¿El problema sigue existiendo? | Debe quedar cubierto por tests/eval |
| 2 | ¿La solución es la correcta / hay más simple? | Gate intro + no regresión clip corto |
| 3 | ¿Qué pulir? | CI sin GPU/modelos; eval local con modelos |
| 4 | ¿Impacta tests / packaging / i18n? | tests + `auto_sync_eval` |
| 5 | ¿Criterio de hecho verificable? | eval intro: |onset0 - ref0| bajo umbral; corto no empeora materialmente |
| 6 | **GO** / **AJUSTAR** / **POSPONER** | **GO** |

## Objetivo

Que el fallo intro **no pueda regresar en silencio**.

## Instrucciones

1. Unit/integration: speech-clock mapping, fallback, sanitize, report.
2. Actualizar `build_tools/auto_sync_eval.py` (o script hermano) para:
   - fixture corto (regresión).
   - fixture intro (gate de onset bloque 0).
3. Umbrales documentados (p. ej. primer bloque ≤ 1000 ms de error vs ref en intro sintético).
4. CI: mocks; eval real opcional/skippable si no hay whisperx/audio.
5. `bash test.sh` verde.

## Criterio de hecho

- [ ] Gates documentados.
- [ ] Suite CI verde.
- [ ] Eval intro ejecutable en entorno con deps.
- [ ] Commit(s).

## Resultado al cerrar

```
(pendiente)
```

---

# FASE 6 — Packaging, docs, prefs

**Estado:** `[ ]`

### Revisión previa

| # | Pregunta | Respuesta |
|---|----------|-----------|
| 1 | ¿El problema sigue existiendo? | Docs/deps deben reflejar el nuevo camino |
| 2 | ¿La solución es la correcta / hay más simple? | Alinear README/requirements/spec |
| 3 | ¿Qué pulir? | No prometer vocals; mencionar intro/timeline |
| 4 | ¿Impacta tests / packaging / i18n? | requirements, README, notices si aplica |
| 5 | ¿Criterio de hecho verificable? | grep: equal-split no es “el” camino documentado |
| 6 | **GO** / **AJUSTAR** / **POSPONER** | **GO** |

## Objetivo

Instalable/docs coherentes con speech-timeline + pin.

## Instrucciones

1. `requirements.txt` / `requirements-autosync.txt` / notas de lock CI.
2. README: Auto-sync usa ASR **solo** para estimar dónde hay voz; letra = verdad; pin WhisperX.
3. `easykaraoke.spec` / pre_build si hace falta hiddenimports.
4. Prefs: solo si hace falta (p. ej. tip del idioma del audio afecta timeline+align); no inventar UI gorda.
5. Commit(s).

## Criterio de hecho

- [ ] Deps + docs alineados.
- [ ] Commit(s).

## Resultado al cerrar

```
(pendiente)
```

---

# FASE 7 — Humo final + archivar plan

**Estado:** `[ ]`

### Revisión previa

| # | Pregunta | Respuesta |
|---|----------|-----------|
| 1 | ¿El problema sigue existiendo? | No en fixtures intro+corto si el ciclo cerró bien |
| 2 | ¿La solución es la correcta / hay más simple? | Cierre + archivo |
| 3 | ¿Qué pulir? | Bitácora completa; README procesos |
| 4 | ¿Impacta tests / packaging / i18n? | Mover plan a finalizados |
| 5 | ¿Criterio de hecho verificable? | Humo eval intro + test.sh + cancel |
| 6 | **GO** / **AJUSTAR** / **POSPONER** | **GO** |

## Objetivo

Validar end-to-end y archivar.

## Instrucciones

1. Humo: eval intro (onset OK) + eval corto (sin regresión grave) + cancel discard.
2. Actualizar `docs/procesos/README.md`: quitar de “En curso”; añadir a finalizados.
3. Mover este archivo a `docs/procesos/finalizados/PLAN_AUTO_SYNC_INTRO_VENTANAS.md` y ajustar links.
4. Commit de cierre.

## Criterio de hecho

- [ ] Humo OK.
- [ ] Plan archivado + índices actualizados.
- [ ] Bitácora completa.

## Resultado al cerrar

```
(pendiente)
```

---

## Fuera de alcance (recordatorio)

- Offset manual de intro como “solución”.
- MFA / stable-ts / segundo motor.
- Matching guloso ASR↔letra.
- Vocals-only / UVR para Auto-sync.
- Rediseño mayor de prefs o UI salvo progress/quality mínimos.

---

## Definición de éxito del ciclo

1. Fixture **con intro**: onset del primer bloque dentro del umbral vs referencia.
2. Fixture **corto sin intro**: sin regresión material vs métricas post-ciclo WhisperX.
3. Quality report ya no celebra onsets absurdos como “todos exactos” cuando hay fallback o pegado a borde.
4. Un solo camino documentado: speech-timeline → align letra fija.
5. Suite `bash test.sh` verde; agente pudo avanzar con commits y STOP solo en bloqueantes.
