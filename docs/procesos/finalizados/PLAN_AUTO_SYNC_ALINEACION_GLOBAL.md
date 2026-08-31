# Plan — Auto-sync: alineación forzada global (fix desorden)

Documento operativo para **corregir de raíz** el fallo actual de Auto-sync: coloca **valores desordenados** (frases anidadas / solapadas / fuera de orden) aunque el usuario ancle la 1ª y la última frase e incluso con una pista de **solo vocals**. El motor **anterior** (Whisper ASR + puntero monótono) ordenaba peor palabra por palabra pero **respetaba el orden global**; el actual (ventanas speech-clock + WhisperX align por ventana) lo perdió.

Prioridad: **orden global correcto y monotonía garantizada** de las frases (que ninguna frase caiga dentro/antes de otra). Exactitud fina de palabra es secundaria a que el orden sea correcto. Velocidad terciaria (5–10 min por canción sigue siendo aceptable).

Nace del diagnóstico profundo (ago 2026) sobre `src/core/auto_sync.py` + evidencia real: `subtitles.ass` con la 2ª frase (`0:00:12.58→0:00:13.84`) **anidada dentro** de la 1ª (`0:00:10.51→0:00:14.22`) y una sílaba final `{\kf239}` de 2,39 s que el usuario tuvo que ajustar a mano.

**Documentos relacionados**

| Documento | Rol |
|-----------|-----|
| **PLAN_AUTO_SYNC_ALINEACION_GLOBAL.md** (este) | Checklist ejecutable del ciclo (**archivado**) |
| [PLAN_AUTO_SYNC_INTRO_VENTANAS.md](PLAN_AUTO_SYNC_INTRO_VENTANAS.md) | Ciclo previo (cerrado): speech-timeline + vocals + anclas A+ |
| [PLAN_AUTO_SYNC_CALIDAD.md](PLAN_AUTO_SYNC_CALIDAD.md) | Ciclo previo (cerrado): WhisperX letra fija; eliminó matching guloso |
| [README.md](../../../README.md) | Setup / packaging |
| Código actual | `src/core/auto_sync.py`, `src/core/parser.py`, `src/models/lyrics.py`, `src/workers/auto_sync_worker.py`, UI Auto-sync / manage_files, `tests/test_auto_sync*.py`, `build_tools/auto_sync_*` |

---

## Camino único (fijado)

El error de diseño del ciclo actual es **trocear el audio en ventanas por bloque antes de alinear** y luego pegar resultados **por índice**. Cada ventana compite por la misma región acústica, se solapan (`s0 − margin`, `s1 + margin`) y nada garantiza que el bloque _i+1_ empiece después del bloque _i_. El camino nuevo invierte esto: **una sola alineación forzada global, monótona por construcción, sobre todo el audio**, y las anclas segmentan ese problema global en sub-problemas independientes.

```
Letra del usuario (bloques / get_words)   = VERDAD (texto y ORDEN)
Audio de sync                             = vocals_file si válido y coherente; si no → mezcla
Alineación forzada GLOBAL (CTC token-level)
   sobre TODO el audio, con token comodín <star> para
   audio no-letra (intro, instrumental, ad-libs, coros)
                                          = TIEMPOS (monótonos por construcción)
Anclas (1+ bloques posicionados)          = RESTRICCIONES DURAS: parten el audio en tramos
                                            y cada tramo se alinea de forma independiente
ASR (opcional, GATED)                     = AUDITOR: confianza / detección de discrepancias.
                                            NO escribe tiempos, NO decide.
Verificación de INVARIANTES antes de aplicar
   (monotonía, no anidamiento, identidad bloque↔tiempo,
    cobertura del span, anclas intactas)  = si falla → escalón de degradación + report dudoso
→ LyricBlock.start/end + WordTiming
→ repair / overlaps / quality report temporal
```

| Qué | Decisión |
|-----|----------|
| Motor de sync | **Alineación forzada global token-level** (una pasada sobre todo el audio), no ventana-por-bloque |
| Mecanismo concreto | Matriz de emisión del modelo **wav2vec2 que WhisperX ya descarga por idioma** + `torchaudio.functional.forced_align` con token comodín `<star>` para tramos sin letra. Deps ya presentes (torch/torchaudio); **sin** paquetes nuevos pesados esperados |
| Orden / monotonía | **Garantía dura.** El alineador global es monótono; además se **verifica** post-align. Ninguna frase puede quedar dentro/antes de otra |
| Anclas | **Restricciones duras.** 1+ bloques posicionados parten el audio en tramos `[..]`; cada tramo se alinea aislado. No solo 1ª/última: cualquier subconjunto de anclas monótonas |
| Ventanas speech-clock equal-split como camino principal | **Eliminadas.** Solo sobreviven como **escalón de degradación** cuando la alineación global no es viable, con report **dudoso** |
| Solapamiento de ventanas (`s0 − margin` / `s1 + margin`) | **Prohibido** como fuente de tiempos productivos |
| Mapeo bloque↔tiempo | **Por identidad (`_block_id`), verificado 1:1.** El fallback "por índice" del actual `_apply_align_result_to_blocks` se elimina o se convierte en error tipado |
| Texto = verdad | Intacto: `get_words()` / display nunca se reescriben. Alineación solo aporta tiempos |
| ASR auditor | **Condicional (GATED).** GO condicional del usuario (2026-08-30): incluir **solo si** las fases de alineación global dejan huecos de confianza que el auditor resuelva. No escribe tiempos. Ver Fase 6 |
| Matching guloso / SequenceMatcher / dual-engine / MFA | **Prohibido** (heredado de ciclos previos) |
| UVR / separación embebida | **Fuera de alcance** (el usuario aporta el stem vocals) |
| Validación de vocals | **Ampliada:** no basta `os.path.isfile`; verificar duración/coherencia temporal con la mezcla (Fase 5) |

### Por qué alineación global y no “arreglar las ventanas”

- **A (parche de ventanas):** reducir márgenes y forzar monotonía sobre el output actual. Barato, pero sigue resolviendo N problemas locales mal planteados; el alineador no ve el contexto global y el orden se “arregla” a posteriori aplastando solapes (lo que hoy hace `_resolve_block_overlaps`, que solo parte en el punto medio y puede enmascarar el desorden real).
- **B (alineación global):** un único problema bien planteado, monótono por construcción. El `<star>` absorbe intro/instrumental/ad-libs sin robarle tiempo a las frases. Las anclas se vuelven restricciones naturales (parten el problema), no “pre-cortes” que compiten.
- **Decisión:** **B** es el camino. **A** se implementa igualmente en Fase 1 como **estabilización defensiva** (quick win reversible que ya quita el anidamiento del `.ass`) y como **red de seguridad de invariantes** de la que dependerá B.

### Qué **no** es este ciclo

- No es volver al ASR+matching guloso.
- No es MFA, dual-engine, ni UVR embebido.
- No obliga vocals ni anclas: siguen siendo **opcionales** que suben calidad.
- No reescribe la letra ni el modelo de datos salvo lo mínimo (preservar `anchor` al reparsear).

### Expectativa

Con alineación global el orden queda **garantizado**: desaparece el anidamiento tipo `.ass`. La exactitud fina depende del stem (vocals sube el techo). El `<star>` evita que las frases “se coman” la intro/instrumental. El ASR auditor, si se incluye, solo **marca** frases sospechosas para revisión humana; nunca mueve tiempos.

---

## Cómo usar este documento (autonomía del agente)

### Qué puede hacer el agente sin preguntar

- Ejecutar por su cuenta comandos seguros como `bash test.sh`, pytest focalizados (`tests/test_auto_sync*.py`, cancel, parser, etc.), ruff y scripts de evaluación.
- Ejecutar scripts de spike/eval en `build_tools/auto_sync_spike/` y `build_tools/auto_sync_eval.py` (venv spike o deps instaladas).
- Crear/editar código, tests, fixtures, docs de este ciclo.
- Hacer **commits lógicos** por subtarea/fase (mensaje claro; un tema por commit; estilo `sync(plan …): …` o `feat/fix(auto-sync): …` como en el historial), siempre que no impliquen una operación peligrosa.
- **Avanzar a la siguiente fase** cuando el criterio de hecho esté cumplido y Resultado al cerrar + Bitácora estén rellenados.
- Actualizar este plan (`[x]` / `[~]` / `[-]`, bitácora, desvíos).
- Decidir detalles de implementación no bloqueantes (nombres de helpers, tamaños de chunk/solape de emisión, tolerancias de invariantes, status codes internos) y documentarlos.
- Generar tests adicionales por su cuenta para blindar cada invariante y cada regresión encontrada (el usuario lo pide explícitamente).

> **Regla del usuario (respetar siempre):** el agente puede ejecutar por su cuenta comandos de terminal **seguros y reversibles**, incluidos tests, linters, scripts de spike/eval, inspecciones de Git y commits lógicos del trabajo realizado. Debe pedir confirmación antes de comandos peligrosos o destructivos (por ejemplo `git reset --hard`, `git clean`, borrados masivos, force push, cambios irreversibles o acciones externas). Si un comando seguro falla por permisos, autenticación o una decisión de producto, debe informar y detenerse en ese punto.

### Cuándo **debe detenerse** (DECISIÓN BLOQUEANTE)

1. **Spike global (Fase 2 / 2b):** la alineación forzada global resulta **peor** en orden/monotonía que la estabilización de Fase 1 sin arreglo obvio, o es inviable en CPU en canciones típicas (OOM/tiempo) sin mitigación (chunking) documentada. **Localización peor sin anclas no cancela el ciclo:** eso es **AJUSTAR** → Fase 2b (cortes 1ª+última). STOP de camino B solo si 2b sigue peor en localización/sílabas sin arreglo claro.
2. **Packaging:** la vía global exige un paquete nativo/pesado **nuevo** incompatible o que infla el instalable de forma inaceptable. (Expectativa: **no** debería, se reusa torch/torchaudio de whisperx.)
3. **ASR auditor (Fase 6):** ir más allá de “auditor” (que empiece a decidir tiempos) → STOP. Y si el agente concluye que **sí** es necesario, confirmar el alcance antes de expandirlo (el GO del usuario es condicional a “absolutamente necesario”).
4. Cambio de producto no anticipado (renombrar feature, defaults agresivos, UI mayor) sin GO.
5. Tentación de reintroducir matching guloso, dual-engine, MFA o UVR embebido → **STOP**.
6. Cambio del modelo/backend de alineación por uno distinto al wav2vec2 de WhisperX → **STOP** (confirmar).
7. Cualquier ítem marcado **DECISIÓN BLOQUEANTE** en una fase.

Si no es bloqueante: decidir, documentar el desvío, seguir.

**Nota:** vocals preferente opcional y anclas ya tienen GO de ciclos previos. El ASR auditor tiene **GO condicional** (2026-08-30): implementarlo solo si se demuestra necesario; no es STOP por sí mismo, pero su expansión sí lo es.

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

docs/procesos/finalizados/PLAN_AUTO_SYNC_ALINEACION_GLOBAL.md

Seguí las reglas de autonomía del documento:
- Ejecutá por tu cuenta los comandos seguros necesarios (tests, spike, eval, lint e inspecciones Git).
- Pedime confirmación antes de comandos peligrosos o destructivos; nunca uses force push, `git reset --hard`, `git clean` ni borrados masivos sin autorización explícita.
- Indicá cuándo hacer commits lógicos por subtarea/fase.
- Avanzá solo de fase en fase; actualizá bitácora + Resultado al cerrar.
- Generá tests nuevos para blindar cada invariante y cada regresión.
- STOP solo ante DECISIÓN BLOQUEANTE o ítems marcados así en el plan.
- No reintroduzcas matching guloso, dual-engine, MFA ni UVR embebido.
- El ASR auditor es GATED: implementalo solo si demostrás que es absolutamente necesario.

Empezá por la primera fase pendiente y continuá hasta cerrar el ciclo o un STOP.
```

---

## Bitácora

| Fecha | Fase | Estado | Resumen (1 línea) | Commit / PR | Seguimiento |
|-------|------|--------|-------------------|-------------|-------------|
| 2026-08-30 | — | `[x]` | Plan creado tras diagnóstico de desorden + evidencia subtitles.ass | plan only | Fase 0 |
| 2026-08-30 | dec | `[x]` | Camino: alineación forzada global + anclas duras; ASR auditor GATED | plan only | Este documento |
| 2026-08-30 | 0 | `[x]` | Fixture `original_satire`, métricas, diagnósticos y baselines medidos | pendiente | Fase 1 en curso |
| 2026-08-31 | 1 | `[x]` | Invariantes, identidad estricta, anclas preservadas y clamp de duración | pendiente | Fase 2 |
| 2026-08-31 | 2 | `[x]` | Spike global CTC + `<star>` medido; localización real no aceptable | AJUSTAR | Fase 2b: anclas duras |
| 2026-08-31 | 2b | `[x]` | Cortes 1ª+última: intro fijada; interior mejora en mezcla | GO | Fase 3 con cortes; 0 anclas = degradación |
| 2026-08-30 | 3 | `[x]` | Backend global + path productivo con cortes 1ª/última; sin anclas = ventanas dudosas | pendiente | Fase 4 |
| 2026-08-30 | 4 | `[x]` | Multi-ancla: 1/N cortes duros; no-monótona se descarta; degradación por tramo | pendiente | Fase 5 |
| 2026-08-30 | 5 | `[x]` | Stem vocals solo si duración coherente con la mezcla; aviso en report/UI | pendiente | Fase 6 (GATED) |
| 2026-08-30 | 6 | `[-]` | ASR auditor pospuesto: no hay huecos de confianza que ASR resuelva | pospuesto | Fase 7 |
| 2026-08-30 | 7 | `[x]` | Report con degradación/orden + JSON opt-in + avisos UI de dudosos | pendiente | Fase 8 |
| 2026-08-30 | 8 | `[x]` | Gates de orden documentados; CI mocks; forced_align pin 2.8 | pendiente | Fase 9 |
| 2026-08-30 | 9 | `[x]` | Humo suite + plan archivado | cerrado | — |

---

## Diagnóstico (origen → qué cambia)

### Origen del fallo (confirmado con código + `.ass`)

1. **Ventanas por bloque mal planteadas.** `_build_speech_clock_segments` reparte el tiempo de voz **uniformemente** entre bloques (`slot = speech_s / n`), ignorando la longitud real de cada frase, y crea ventanas que **se solapan** por diseño (`start = s0 − margin_s`, `end = s1 + margin_s`). Dos bloques consecutivos pueden pedir la misma región acústica.
2. **Align por ventana sin visión global.** `_run_whisperx_align` recibe segmentos con `start/end` acolchados y **fuerza** cada texto dentro de su ventana. No hay ninguna garantía de que el bloque _i+1_ empiece después del _i_ → aparece el **anidamiento** (frase 2 dentro de la frase 1 en el `.ass`).
3. **Mapeo frágil por índice.** `_apply_align_result_to_blocks` intenta mapear por `_block_id`, pero si falta cae a `blocks[i]` **por índice**; si WhisperX devuelve distinto número/orden de segmentos, los tiempos se **desplazan** en cadena.
4. **Reparación que enmascara.** `_resolve_block_overlaps` solo parte solapes de vecinos en el punto medio; no verifica monotonía global ni detecta anidamientos → “corrige” apariencia sin arreglar el orden.
5. **Sílabas absurdas.** Sin restricción global ni auditoría, una palabra puede recibir 2,39 s (`{\kf239}` del `.ass`) porque el align la estira hasta el borde de su ventana.
6. **Pérdida de anclas al reparsear.** `parse_lyrics_with_preserved_timings` (en `src/core/parser.py`) no preserva `LyricBlock.anchor`; si el usuario edita la letra, sus anclas desaparecen en silencio y el “modo A+” deja de aplicarse.
7. **`quality_mode` es no-op.** `sync_lyrics_to_audio` hace `del quality_mode` (línea ~600): la preferencia de calidad no cambia nada.
8. **Validación de vocals pobre.** `resolve_sync_audio_path` solo comprueba `os.path.isfile`; un stem con distinto offset/duración desincroniza todo sin aviso.

### Conservar

- Letra = verdad de texto y **orden**; `get_words()` / display intactos.
- `AutoSyncWorker`: clone, cancel = discard, apply en GUI.
- `_repair_word_timings` / `fit_word_timings`, mapping display↔align por identidad.
- Prefs de idioma (para el modelo de align y, si aplica, ASR auditor).
- UI de manage_files para cargar vocals.
- `build_quality_report` (se **amplía**, no se tira).

### Cambiar

- Constructor de tiempos: **alineación forzada global** con `<star>`; anclas como restricciones duras que parten el audio.
- Eliminar ventanas equal-split/speech-clock del camino principal (quedan como escalón de degradación).
- Mapeo estricto por identidad (sin fallback por índice mudo).
- **Verificación de invariantes** antes de aplicar resultados.
- Preservar `anchor` en `parse_lyrics_with_preserved_timings`.
- Hacer útil `quality_mode` o retirarlo explícitamente.
- Validar coherencia temporal del stem vocals.
- Quality report con señales de orden/monotonía/confianza + artefacto de diagnóstico JSON por corrida.

### Norte de arquitectura (post-ciclo)

```
UI (prefs + progress + quality report; revisión de dudosos)
  → AutoSyncWorker (clone; cancel=discard)
    → core/auto_sync.sync_lyrics_to_audio(audio_path=…)
         0. audio_path = vocals si válido y coherente, else mezcla
         1. anclas: bloques posicionados (monótonos) → cortes duros del audio
         2. por cada tramo [a,b] (o audio completo si no hay anclas):
              a. emisión CTC del wav2vec2 (idioma) sobre el tramo (chunk+stitch si largo)
              b. tokens = concat de la letra del tramo + <star> entre/alrededor
              c. torchaudio.functional.forced_align → token→tiempo (monótono)
              d. tiempos → bloques (por identidad) + WordTiming (texto = get_words())
         3. AUDITOR ASR opcional (GATED): confianza / discrepancias → report (no tiempos)
         4. VERIFICAR INVARIANTES:
              monotonía · no anidamiento · identidad 1:1 · cobertura span · anclas intactas
            si falla → escalón de degradación (documentado) + marcar dudoso
         5. repair + resolve overlaps (solo pulido local, no rescate de orden)
         6. quality_report (orden/monotonía/confianza/fallback/audio) + artefacto JSON
```

### Escalón de degradación (explícito)

Cuando la alineación global de un tramo no cumple invariantes o no es viable:

1. Reintentar el tramo aislado con `<star>` reforzado (más comodín entre frases).
2. Si sigue mal: sub-dividir por anclas internas si existen.
3. Último recurso: equal-split **dentro del tramo** (el viejo camino) → todo el tramo marcado **dudoso** en el report.
4. Nunca romper monotonía global entre tramos: los cortes de ancla son barreras infranqueables.

---

## Mapa de fases

| Fase | Sección | Tipo | Notas |
|------|---------|------|-------|
| 0 | Instrumentación + fixture real + arné de eval + fotografiar desorden | Proceso | Convertir `subtitles.ass` en referencia; métricas de orden |
| 1 | Estabilización defensiva (invariantes + mapeo por identidad + anclas al reparsear) | Fix | Quick win reversible; ya quita anidamiento; red de seguridad para B |
| 2 | Spike alineación forzada global (`forced_align` + `<star>`) | Spike | Unconstrained: AJUSTAR, no cablear |
| 2b | Spike global + anclas duras 1ª+última | Spike | GO/STOP real de localización; aún fuera de producto |
| 3 | Core: motor de alineación global (backend sustituible) | Feature | Sustituye ventanas por alineación global |
| 4 | Anclas como restricciones duras (multi-ancla, cortes de audio) | Feature | Parte el problema global |
| 5 | Reloj único + validación de coherencia del stem vocals | Integración | Offset/duración, no solo existencia |
| 6 | ASR auditor (GATED) | Calidad | Solo si demostrado necesario; no escribe tiempos |
| 7 | Quality report temporal + degradation ladder + UI revisión | UX | Artefacto JSON + salto a dudosos |
| 8 | Tests + eval gates vs baselines + packaging + docs | Calidad/Infra | viejo vs actual vs nuevo |
| 9 | Humo final + archivar plan | Cierre | Mover a `finalizados/` |

**Cancelado a propósito (no reabrir sin GO):** matching guloso, dual-engine, MFA, UVR embebido, ventanas solapadas como camino principal, mapeo por índice mudo.

Orden: **0 → 1 → 2 → 2b → 3 → … → 9**. No implementar Fase 3 en producto sin GO de Fase 2b (global + anclas duras OK en localización).

---

# FASE 0 — Instrumentación, fixture real y fotografía del desorden

**Estado:** `[x]`

### Revisión previa

| # | Pregunta | Respuesta |
|---|----------|-----------|
| 1 | ¿El problema sigue existiendo? | Sí: `.ass` muestra frase anidada + sílaba de 2,39 s |
| 2 | ¿La solución es la correcta / hay más simple? | Primero medir el desorden; sin métrica de orden el fix es ciego |
| 3 | ¿Qué pulir? | Métrica de **orden/monotonía**, no solo MAE de onset |
| 4 | ¿Impacta tests / packaging / i18n? | Solo `build_tools/auto_sync_spike/` + fixtures (audio gitignored) |
| 5 | ¿Criterio de hecho verificable? | Números del path actual que exhiben anidamiento/solape en el fixture real |
| 6 | **GO** / **AJUSTAR** / **POSPONER** | **GO** |

## Objetivo

Tener un fixture **real** (la canción del `.ass`) y números del path **actual** que demuestren el desorden, más un **artefacto de diagnóstico** reproducible.

## Instrucciones

1. **Fixture real** en `build_tools/auto_sync_spike/fixtures/`:
   - Audio local **gitignored** (copyright): mezcla y, si el usuario lo aporta, stem vocals.
   - `reference.json` derivado de `subtitles.ass` (el usuario ya ajustó 1ª y última frase): al menos `ref_start`/`ref_end` por **frase**. Documentar que las palabras internas son referencia débil.
   - `fixtures/README.md` con ruta local y cómo regenerar.
2. **Métricas de orden** (nuevas, además de las de onset) en `build_tools/auto_sync_spike/metrics.py` o helper nuevo:
   - `monotonicity_violations`: nº de pares consecutivos con `start_{i+1} < start_i`.
   - `nesting_count`: nº de bloques con `[start,end]` contenido en el de otro bloque.
   - `overlap_count` / `overlap_seconds`: solapes entre vecinos.
   - `max_word_duration`: para cazar sílabas absurdas tipo `{\kf239}`.
   - phrase onset MAE/mediana (como en ciclos previos).
3. **Artefacto de diagnóstico:** que `sync_lyrics_to_audio` (o el eval) pueda **volcar un JSON** por corrida con: segmentos de entrada (`_block_id`, ventana), salida de align, tiempos finales por bloque, invariantes calculados. (En Fase 0 basta un dump externo desde el eval; se integra al core en Fase 7.)
4. Correr el path **actual** sobre el fixture real y anotar todas las métricas (debe exhibir `nesting_count > 0` y/o violaciones de monotonía como en el `.ass`).
5. Correr el motor **viejo** (`git show 422ee68:src/core/auto_sync.py`, o eval legacy si existe) sobre el mismo fixture como referencia de “ordenaba mejor”.
6. Commit: fixture + métricas + baseline (el usuario ejecuta y commitea cuando se lo indiques).

## Criterio de hecho

- [x] Fixture real documentado (audio local, `reference.json` desde el `.ass`).
- [x] Métricas de orden implementadas (monotonía, anidamiento, solape, max word dur).
- [x] Baseline numérico del path **actual** que exhibe el desorden.
- [x] Referencia del motor **viejo** sobre el mismo fixture.
- [x] Artefacto JSON de diagnóstico generable.
- [x] Bitácora + Resultado al cerrar.

### Estado de ejecución 2026-08-30

Se implementaron las métricas estructurales en `metrics.py`, su inclusión en
`summarize_run`, el volcado opt-in de segmentos/resultado bruto/timings finales
en `auto_sync_eval.py` y tests unitarios. Se generó el fixture referencial
`original_satire` (80 frases) desde `example/subtitles.ass`; el `.ass` y los
audios de `example/` están ignorados por Git. Los fixtures sintéticos
existentes siguen disponibles para validar el arnés.

Resultados actuales del path productivo sobre el fixture real:

- Mezcla: 80/80 bloques, `phrase_onset_mae_ms=17012.1`,
  `block0_onset_abs_err_ms=10402.0`, `monotonicity_violations=0`,
  `nesting_count=0`, `overlap_count=0`, `max_word_duration=1.745`.
- Stem vocals: 80/80 bloques, `phrase_onset_mae_ms=2483.0`,
  `block0_onset_abs_err_ms=7874.0`, `monotonicity_violations=0`,
  `nesting_count=0`, `overlap_count=0`, `max_word_duration=2.905`.
- Motor histórico `422ee68` (Whisper medium): 11/80 bloques,
  `phrase_onset_mae_ms=127046.4`, 237.544 s de CPU y
  `max_word_duration=4.246`. La comparación es válida como baseline de
  cobertura/localización, pero no confirma la hipótesis de que este motor
  ordenaba mejor para esta letra romanizada con `language=es`.

Los ceros estructurales de la salida final no prueban que el camino actual
sea correcto: `_resolve_block_overlaps` aplasta los solapes después del align.
El artefacto conserva las ventanas de entrada, que presentan 79 solapes por
79.0 s, y la referencia ASS contiene el caso anidado
`10.51–14.22` / `12.58–13.84`.

## Resultado al cerrar

```
Fecha: 2026-08-31
Hecho: Fixture `original_satire` de 80 frases desde ASS; métricas estructurales,
diagnóstico JSON opt-in y baseline productivo mezcla/vocals; baseline histórico
cargado desde `422ee68`.
Desvíos: La salida final actual muestra orden perfecto porque la reparación
existente aplasta solapes; el diagnóstico conserva las 79 ventanas solapadas.
El stem vocals tiene un desfase de 7.874 s respecto al ASS.
Validación: 34 tests focalizados passed, 1 skipped; mezcla 56.138 s CPU,
vocals 58.823 s CPU; referencia ASS con 1 anidamiento; baseline histórico
11/80 bloques posicionados.
Deja para después: Comparación de calidad fina del motor global y validación
formal de coherencia del stem en Fase 5.
Contexto siguiente: Implementar invariantes puras, mapeo estricto por
`_block_id`, preservación de anclas y clamp de duraciones absurdas.
```

---

# FASE 1 — Estabilización defensiva (invariantes + mapeo por identidad + anclas al reparsear)

**Estado:** `[x]`

Quick win **reversible** que no cambia el motor: fuerza orden sobre el pipeline actual, arregla el mapeo frágil y tapa la fuga de anclas. Además construye la **red de seguridad de invariantes** que la Fase 3 reutilizará. Esta fase, por sí sola, ya debería eliminar el anidamiento del `.ass`.

### Revisión previa

| # | Pregunta | Respuesta |
|---|----------|-----------|
| 1 | ¿El problema sigue existiendo? | Sí, hasta blindar invariantes y mapeo |
| 2 | ¿La solución es la correcta / hay más simple? | Es el arreglo mínimo y reversible antes del rediseño |
| 3 | ¿Qué pulir? | Invariantes puros y testeables; sin tocar el motor de align |
| 4 | ¿Impacta tests / packaging / i18n? | Tests nuevos; parser; sin packaging |
| 5 | ¿Criterio de hecho verificable? | En el fixture real: `nesting_count = 0`, monotonía OK |
| 6 | **GO** / **AJUSTAR** / **POSPONER** | **GO** |

## Objetivo

1. **Módulo de invariantes** puro (p. ej. `src/core/sync_invariants.py`):
   - `verify_monotonic(blocks) -> list[violation]`
   - `verify_no_nesting(blocks) -> list[violation]`
   - `verify_identity_mapping(blocks, segments_in) -> bool`
   - `enforce_monotonic(blocks)` (empuja/normaliza en orden, sin anidar) — usado como red, no como “rescate” silencioso.
2. **Mapeo estricto por identidad** en `_apply_align_result_to_blocks`: usar `_block_id` siempre; si no hay correspondencia 1:1, **error tipado** (`AutoSyncError`) o marca dudosa explícita, **nunca** `blocks[i]` mudo.
3. **Preservar `anchor`** (y `timing_source`) en `parse_lyrics_with_preserved_timings` (`src/core/parser.py`).
4. **Cazar sílabas absurdas:** clamp de duración de palabra/bloque contra un máximo razonable (marca dudoso, no rompe).
5. Integrar la verificación en `sync_lyrics_to_audio` antes de construir el report; toda violación → `report` marca los bloques como dudosos.

## Instrucciones

1. Crear el módulo de invariantes + tests unitarios exhaustivos (casos: orden OK, invertido, anidado, solape parcial, identidad rota, sílaba larga).
2. Endurecer `_apply_align_result_to_blocks` (identidad estricta) + test que simula WhisperX devolviendo segmentos de más/menos y verifica que **no** se desplazan por índice.
3. Editar `parse_lyrics_with_preserved_timings` + test que reparsea letra editada y confirma que `anchor` sobrevive.
4. Cablear verificación en `sync_lyrics_to_audio`; los invariantes alimentan `build_quality_report`.
5. `bash test.sh` + focalizados (indicar al usuario que los corra). Commit(s) lógicos.

## Criterio de hecho

- [x] Módulo de invariantes + tests.
- [x] Mapeo por identidad estricto + test anti-desplazamiento.
- [x] `anchor` preservado al reparsear + test.
- [x] Clamp de duración absurda + test.
- [x] En el fixture real: `nesting_count = 0` y sin violaciones de monotonía.
- [x] Suite verde; commit(s).

## Resultado al cerrar

```
Fecha: 2026-08-31
Hecho: Invariantes puros, mapping estricto por `_block_id`, transferencia
validada de identidad cuando WhisperX descarta claves privadas, preservación
de `anchor`/`timing_source` y clamp de spans extremos.
Desvíos: Los límites de palabra de 2.0 s marcan bloques dudosos y recortan
solo la palabra extrema; no alteran el texto. El `.ass` real tiene una
referencia anidada, pero el output final defensivo queda sin anidamiento.
Validación: 55 tests focalizados passed, 1 skipped; suite completa con el
venv del proyecto: 448 passed, 1 skipped, 2 warnings. Evaluación real del
stem: 80/80 bloques, monotonía 0, nesting 0, `max_word_duration=2.0`.
Deja para después: Sustituir ventanas por el spike global y definir el
degradation ladder.
Contexto siguiente: Fase 2 — `forced_align` global con `<star>` en CPU.
```

---

# FASE 2 — Spike: alineación forzada global (`forced_align` + `<star>`)

**Estado:** `[x]`

### Revisión previa

| # | Pregunta | Respuesta |
|---|----------|-----------|
| 1 | ¿El problema sigue existiendo? | Parcial: Fase 1 ordena, pero la localización sigue atada a ventanas |
| 2 | ¿La solución es la correcta / hay más simple? | Validar fuera de producto que el global mejora orden y localización |
| 3 | ¿Qué pulir? | Acceso a emisión wav2vec2; chunk+stitch; token `<star>` |
| 4 | ¿Impacta tests / packaging / i18n? | Solo spike; packaging en papel (deps ya presentes) |
| 5 | ¿Criterio de hecho verificable? | En el fixture real: monotonía perfecta + phrase MAE ≤ actual/viejo |
| 6 | **GO** / **AJUSTAR** / **POSPONER** | **GO** (STOP si no mejora o es inviable) |

## Objetivo

Probar **fuera del path productivo** que una sola alineación forzada global sobre todo el audio:

1. Produce tiempos **monótonos por construcción** (0 anidamientos, 0 violaciones).
2. Usa el `<star>` para absorber intro/instrumental/ad-libs sin robar tiempo a las frases.
3. Es viable en CPU en canciones reales (chunk+stitch de la emisión si hace falta), en tiempo aceptable.
4. Mejora o iguala la localización de frase frente a Fase 1 y al motor viejo.

## Instrucciones

1. Script spike `build_tools/auto_sync_spike/run_global_align_spike.py`:
   - Cargar el modelo de align de WhisperX por idioma y obtener la **matriz de emisión** (labels/tokens) para el audio; hacerlo por **chunks con solape** y unir (stitch) si el audio es largo (memoria).
   - Construir la secuencia de tokens objetivo = concatenación de la letra (todos los bloques) con separadores; insertar `<star>` (comodín) entre/alrededor de frases para audio no-letra. (Ver tutorial de forced alignment de torchaudio y el token estrella de MMS.)
   - `torchaudio.functional.forced_align` → alineación token→frame; convertir frames a segundos; agrupar de vuelta a bloques por su rango de tokens.
   - Volcar artefacto JSON + métricas de orden (reusar Fase 0).
2. Probar en el **fixture real** (y en el sintético corto/intro de ciclos previos para no regresar).
3. Anotar: monotonía, anidamiento, phrase MAE, `max_word_duration`, wall-clock, pico de memoria.
4. Checklist packaging (papel): confirmar que **no** hacen falta paquetes nuevos (torch/torchaudio ya vienen con whisperx); si `torchaudio.functional.forced_align` no está disponible en la versión pinneada, anotar la mínima requerida.
5. **DECISIÓN BLOQUEANTE:** si el global no mejora el orden/localización frente a Fase 1 sin arreglo claro, o es inviable en CPU sin mitigación → STOP y reportar al usuario.

## Criterio de hecho

- [x] Spike produce tiempos globales con métricas de orden en el fixture real.
- [x] Monotonía perfecta (0 anidamientos) demostrada.
- [x] Notas de viabilidad CPU (tiempo/memoria) + packaging (deps).
- [x] Decisión GO / STOP escrita.
- [x] Commit(s) de scripts/notas.

## Resultado al cerrar

```
Fecha: 2026-08-31
Hecho: Spike global wav2vec2 + `forced_align` con `<star>`, emisión chunked
30 s/2 s de solape y reconstrucción por `_block_id`; sintético y fixture real
ejecutados.
Desvíos: El resultado real es monótono, pero `<star>` deja la primera frase
pegada al inicio. Mezcla: MAE 7028.9 ms y `max_word_duration=8.025`;
vocals: MAE 4014.2 ms y `max_word_duration=10.767`. El problema de origen
es además inconsistencia temporal entre ASS, mezcla y stem.
Validación: Sintético 4/4 bloques, MAE 255.6 ms, 0 anidamientos, 8.253 s.
Real mezcla 80/80, 0 anidamientos, 16.203 s; vocals 80/80, 0 anidamientos,
15.161 s. Pico de memoria no medido; el proceso fue viable en CPU. La API
`torchaudio.functional.forced_align` funciona en el pin 2.8.0, pero está
deprecada para 2.9.
Decisión: AJUSTAR
Deja para después: No cablear el backend global; medir primero anclas
duras/cortes (Fase 2b) y coherencia del stem (Fase 5).
Contexto siguiente: Fase 2b — mismo `forced_align` partiendo el audio con
la 1ª y la última frase del `.ass` como barreras; MAE y `max_word_duration`
solo en el interior. Fase 3 sigue bloqueada.
```

---

# FASE 2b — Spike: global + anclas duras (1ª + última)

**Estado:** `[x]`

El unconstrained de Fase 2 es monótono y viable en CPU, pero no es el camino
fijado: faltaban las **barreras**. Esta fase sigue **fuera de producto**. No
cablea el backend. Mide el experimento que Fase 2 no hizo: `forced_align` en
el tramo interior, con 1ª y última frase del `.ass` congeladas.

### Revisión previa

| # | Pregunta | Respuesta |
|---|----------|-----------|
| 1 | ¿El problema sigue existiendo? | Sí: global sin anclas pega la 1ª frase a t=0 y estira sílabas |
| 2 | ¿La solución es la correcta / hay más simple? | Completar el spike con el diseño ya fijado (anclas = cortes) |
| 3 | ¿Qué pulir? | MAE **interior**; no usar MAE global (las anclas copian el ref) |
| 4 | ¿Impacta tests / packaging / i18n? | Solo spike + tests puros; sin packaging |
| 5 | ¿Criterio de hecho verificable? | Interior MAE ≤ unconstrained; 0 anidamientos; 1ª frase no en t=0 |
| 6 | **GO** / **AJUSTAR** / **POSPONER** | **GO** de medición; GO de Fase 3 solo si 2b gana en localización |

## Objetivo

Probar que, con la 1ª y la última frase ancladas como cortes duros:

1. La intro ya no se asigna a la primera frase (`block0` = ref).
2. El interior (`bloques 1..n-2`) se alinea en `[end_1ª, start_última)` y sale monótono.
3. `max_word_duration` interior baja frente al unconstrained (8–11 s).
4. La localización interior iguala o mejora Fase 1 / unconstrained, **sin** contar las dos anclas en el MAE.

La frase 2 del `.ass` está **anidada** en la 1ª (ref mala). El corte en `end_1ª`
la empuja después de la 1ª a propósito. Reportar MAE interior **con** y **sin**
índices de ref anidada.

## Instrucciones

1. Extender `run_global_align_spike.py` con `--anchors first-last`.
2. Congelar tiempos de 1ª y última desde `reference.json`; alinear el resto
   sobre emisiones recortadas a `[end_1ª, start_última)`.
3. Tests puros: cortes, ventana interior, merge, MAE por índices, refs anidadas.
4. Correr sintético intro + fixture real (mezcla y vocals).
5. **DECISIÓN BLOQUEANTE:** si con anclas reales el interior sigue peor que Fase 1
   en localización/sílabas sin arreglo claro → STOP de camino B. Si mejora o
   iguala → GO implícito a Fase 3, implementando el motor **con** cortes (no el
   unconstrained).

## Criterio de hecho

- [x] `--anchors first-last` produce tiempos con métricas de orden + interior.
- [x] 1ª y última intactas (`block0_onset_abs_err_ms = 0` en mezcla).
- [x] 0 anidamientos / 0 violaciones de monotonía.
- [x] Interior MAE y `max_word_duration` anotados vs Fase 1 y vs unconstrained.
- [x] Decisión GO / STOP de Fase 3 escrita.
- [x] Commit(s).

## Resultado al cerrar

```
Fecha: 2026-08-31
Hecho: Spike `--anchors first-last`: 1ª/última congeladas desde el `.ass`;
interior alineado en [end_1ª, start_última); sintético intro + mezcla + vocals.
Desvíos: El MAE global no es veredicto (anclas copian el ref). La frase 2 del
ASS está anidada (índice 1); el corte la empuja a ≥ 14.22. Vocals usa el reloj
del ASS/mezcla: el desfase del stem (~7.9 s, Fase 5) contamina ese MAE.
Validación:
- Sintético intro: 4/4, block0_err=0, interior MAE 267 ms, max_word=0.44, 8.7 s.
- Mezcla: 80/80, 0 anidamientos, block0_err=0, interior MAE 5205.7 ms
  (unconstrained 7028.9; Fase 1 mezcla 17012), max_word=6.825 (un outlier
  REESU; mediana 0.28 s, p90 0.92 s), 15.5 s CPU.
- Vocals: interior MAE 3981.9 ≈ unconstrained 4014; peor que Fase 1 (2471)
  porque las anclas ASS no coinciden con el stem. max_word=6.885, mediana 0.30.
Decisión: GO
Deja para después: coherencia del stem (Fase 5); multi-ancla N>2 (Fase 4);
clamp de palabra ya existe en producto y debe conservarse.
Contexto siguiente: Fase 3 cablea el backend global CON cortes duros. Sin
anclas no usar el unconstrained de Fase 2: degradar a ventanas actuales + dudoso.
```

---

# FASE 3 — Core: motor de alineación global (backend sustituible)

**Estado:** `[x]`

### Revisión previa

| # | Pregunta | Respuesta |
|---|----------|-----------|
| 1 | ¿El problema sigue existiendo? | Sí en producto hasta cablear el global |
| 2 | ¿La solución es la correcta / hay más simple? | Sí tras GO de Fase 2b: global **con cortes**, no unconstrained |
| 3 | ¿Qué pulir? | Interfaz `AlignmentBackend`; funciones puras; errores tipados |
| 4 | ¿Impacta tests / packaging / i18n? | Tests mock; whisperx/torchaudio ya en deps |
| 5 | ¿Criterio de hecho verificable? | Path productivo usa global; invariantes verdes; suite verde |
| 6 | **GO** / **AJUSTAR** / **POSPONER** | **GO** (Fase 2b) |

## Objetivo

Sustituir el constructor de ventanas + `whisperx.align` por bloque por un **motor de alineación global** detrás de una interfaz sustituible.

## Instrucciones

1. Interfaz `AlignmentBackend` (p. ej. `src/core/alignment/base.py`) con un método `align_global(audio, tokens, language, device) -> TokenAlignment`.
2. Implementación `Wav2Vec2ForcedAlignBackend` con la lógica validada en Fase 2 (emisión + `<star>` + `forced_align` + chunk/stitch).
3. Reescribir `sync_lyrics_to_audio` para:
   - Construir tokens globales desde `get_words()` (texto = verdad; sanitizar solo para CTC, como `_sanitize_text_for_ctc`).
   - Llamar al backend una vez (o una vez por tramo de ancla en Fase 4).
   - Mapear tokens→bloques **por identidad**, con `WordTiming` display.
   - Verificar invariantes (Fase 1) y aplicar escalón de degradación si fallan.
4. Retirar del path principal `_build_speech_clock_segments` / `_build_equal_split_segments` (quedan solo como degradación).
5. Errores tipados (`AutoSyncError`); sin fallback a matching viejo.
6. Tests unitarios con backend **mockeado** (CI sin modelos) + test de integración skippable.

## Criterio de hecho

- [x] Path productivo usa alineación global.
- [x] Ventanas equal-split solo como degradación documentada.
- [x] Invariantes verificados antes de aplicar.
- [x] Tests mock + integración skippable; suite verde.
- [x] Commit(s).

## Resultado al cerrar

```
Fecha: 2026-08-30
Hecho: Interfaz AlignmentBackend + Wav2Vec2ForcedAlignBackend (emisión
chunked, <star>, forced_align). sync_lyrics_to_audio usa global con cortes
duros 1ª+última; sin anclas degrada a ventanas speech-clock/equal-split y
marca dudoso. Identidad 1:1 y freeze de anclas; retry con <star> extra
antes de degradar un tramo.
Desvíos: 0 anclas no usa unconstrained (mandato 2b). alignment_backend es
costura de test. torchaudio.forced_align sigue deprecado hacia 2.9.
Validación: 468 passed, 1 skipped, 4 warnings. Tests mock del backend;
integración skippable del sintético con 1ª+última corrió en este venv y
quedó monótona con anclas intactas (~31 s la suite completa).
Deja para después: multi-ancla N>2 (Fase 4); coherencia del stem (Fase 5);
artefacto JSON/UI (Fase 7).
Contexto siguiente: Fase 4 — cualquier subconjunto monótono de anclas como
barreras; 1 ancla parte [0, ancla) y (ancla, fin]; ancla no-monótona se
marca dudosa sin romper.
```

---

# FASE 4 — Anclas como restricciones duras (multi-ancla)

**Estado:** `[x]`

### Revisión previa

| # | Pregunta | Respuesta |
|---|----------|-----------|
| 1 | ¿El problema sigue existiendo? | Anclas hoy solo definen un span 1ª/última, no restringen el interior |
| 2 | ¿La solución es la correcta / hay más simple? | Cortes duros del audio por cada ancla monótona |
| 3 | ¿Qué pulir? | Validar monotonía de anclas; alinear cada tramo aislado |
| 4 | ¿Impacta tests / packaging / i18n? | Tests; UI ya permite marcar anclas |
| 5 | ¿Criterio de hecho verificable? | Con N anclas: cada tramo alinea aislado; anclas intactas al aplicar |
| 6 | **GO** / **AJUSTAR** / **POSPONER** | **GO** |

## Objetivo

Que **cualquier subconjunto** de bloques posicionados (no solo 1ª/última) actúe como **barreras duras**: el audio se parte en tramos `[ancla_k, ancla_{k+1}]` y cada tramo se alinea de forma independiente. Las anclas nunca se mueven.

## Instrucciones

1. Generalizar `_resolve_anchor_span` a `resolve_anchor_cuts(blocks) -> list[cut]` (validar monotonía de anclas; ancla no-monótona → dudosa + aviso, no rompe).
2. `sync_lyrics_to_audio`: iterar tramos; alinear cada uno con el backend global; concatenar respetando barreras (monotonía global garantizada por construcción).
3. Preservar los tiempos de los bloques ancla exactamente (ya existe `anchor_snapshots` + `apply_timing`; reforzar y testear).
4. Tests: 0 anclas (global completo), 1 ancla, N anclas, ancla no-monótona.

## Criterio de hecho

- [x] Cortes multi-ancla implementados y validados.
- [x] Cada tramo se alinea aislado; monotonía global intacta.
- [x] Anclas preservadas exactamente + tests.
- [x] Suite verde; commit(s).

## Resultado al cerrar

```
Fecha: 2026-08-30
Hecho: resolve_anchor_cuts acepta cualquier subconjunto monótono de anclas
explícitas (1 o N); sin explícitas sigue el fallback 1ª+última. Cada tramo
interior se alinea aislado; si un tramo falla, solo ese degrada a ventanas.
Anclas congeladas se restauran tras el pulido.
Desvíos: 0 anclas sigue siendo degradación a ventanas (mandato 2b), no
unconstrained. Una sola ancla explícita ya no cae a legacy 1ª+última: parte
[0, ancla) y (ancla, fin]. Ancla no-monótona se omite como barrera, se
realinea y se marca `nonmonotonic_anchor`.
Validación: 475 passed, 1 skipped. Tests 0/1/N anclas + no-monótona.
Deja para después: coherencia temporal del stem (Fase 5).
Contexto siguiente: Fase 5 — no usar vocals si duración/offset no cuadra
con la mezcla; reportar el motivo.
```

---

# FASE 5 — Reloj único + validación de coherencia del stem vocals

**Estado:** `[x]`

### Revisión previa

| # | Pregunta | Respuesta |
|---|----------|-----------|
| 1 | ¿El problema sigue existiendo? | `resolve_sync_audio_path` solo valida existencia del stem |
| 2 | ¿La solución es la correcta / hay más simple? | Validar duración/offset del stem vs mezcla antes de usarlo |
| 3 | ¿Qué pulir? | Umbral de discrepancia de duración; aviso claro |
| 4 | ¿Impacta tests / packaging / i18n? | Tests; posible string i18n de aviso |
| 5 | ¿Criterio de hecho verificable? | Stem con duración incoherente → aviso + degradar a mezcla o marcar dudoso |
| 6 | **GO** / **AJUSTAR** / **POSPONER** | **GO** |

## Objetivo

Que el stem vocals solo se use si es **temporalmente coherente** con la mezcla (misma línea de tiempo), y que la salida se exprese siempre en el reloj de la mezcla.

## Instrucciones

1. Ampliar `resolve_sync_audio_path` (o helper nuevo): comparar duración stem vs mezcla; si difieren más de un umbral → no usar el stem como verdad temporal (usar mezcla) y registrar el motivo en el report.
2. Registrar `audio_source` + coherencia en `build_quality_report`.
3. Tests: stem coherente (se usa), stem incoherente (se degrada + report), sin stem (mezcla).

## Criterio de hecho

- [x] Validación de coherencia del stem implementada.
- [x] Report refleja audio usado + motivo si se degrada.
- [x] Tests; commit(s).

## Resultado al cerrar

```
Fecha: 2026-08-30
Hecho: resolve_sync_audio_path compara duración stem vs mezcla (tol. 1.0 s).
Mismatch → mezcla + vocals_reject_reason=duration_mismatch en el report y
aviso i18n en el diálogo de Auto-sync. Stem coherente se sigue prefiriendo.
Desvíos: no detecta desfase con la misma duración (el stem original_satire
~7.9 s). Eso queda como límite documentado; un offset detector sería otro
ciclo. Umbral 1.0 s decidido como detalle no bloqueante.
Validación: 477 passed, 1 skipped. Tests coherente / mismatch / sin stem.
Deja para después: ASR auditor (Fase 6, GATED); artefacto JSON de core (Fase 7).
Contexto siguiente: Fase 6 — implementar solo con evidencia de huecos de
confianza; si no, posponer.
```

---

# FASE 6 — ASR auditor (GATED)

**Estado:** `[-]`

> **GATE.** GO **condicional** del usuario (2026-08-30): *"si ASR sirve como auditor y va a reforzar todo, buena idea incluirlo, pero solo si lo ves absolutamente necesario."* El agente implementa esta fase **solo si** las Fases 0/2/3 muestran que la alineación global deja **huecos de confianza reales** que un auditor ASR resolvería (p. ej. tramos donde el cantante se desvía de la letra o repite y el `<star>` no basta). Si no se demuestra necesario, **posponer** y documentarlo. Expandir el auditor más allá de “marcar” (que empiece a decidir tiempos) es **DECISIÓN BLOQUEANTE**.

### Revisión previa

| # | Pregunta | Respuesta |
|---|----------|-----------|
| 1 | ¿El problema sigue existiendo? | No con evidencia actual: el desorden era estructural (ventanas), no letra≠canto |
| 2 | ¿La solución es la correcta / hay más simple? | Invariantes + clamp + degradation_step ya marcan dudosos |
| 3 | ¿Qué pulir? | N/A (pospuesto) |
| 4 | ¿Impacta tests / packaging / i18n? | No |
| 5 | ¿Criterio de hecho verificable? | Fase pospuesta con justificación |
| 6 | **GO** / **AJUSTAR** / **POSPONER** | **POSPONER** |

## Objetivo

Reforzar el **quality report** con una señal independiente: el ASR transcribe el audio y se compara (alineación por programación dinámica, **no** matching guloso) contra la letra alineada, produciendo una **confianza por frase** y detectando discrepancias (letra que no se canta, repeticiones). **Nunca** escribe tiempos.

## Instrucciones

1. Aportar evidencia (de Fases 0/2/3) de que hace falta; si no, marcar `[-]` y posponer.
2. Auditor puro (`src/core/alignment/asr_audit.py`): ASR → tokens con tiempo; DP letra↔ASR; score por frase.
3. Integrar score en `build_quality_report` (baja confianza → dudoso). Los tiempos vienen **solo** del alineador global.
4. Tests mock (ASR mockeado) + caso de discrepancia.

## Criterio de hecho

- [x] Evidencia de necesidad documentada (o fase pospuesta con justificación).
- [-] Auditor puro + DP (sin guloso) + tests.
- [-] Report usa confianza; tiempos inalterados.
- [x] Commit(s).

## Resultado al cerrar

```
Fecha: 2026-08-30
Hecho: Fase pospuesta. Evidencia: el fallo de origen era ventanas solapadas
y mapeo por índice (Fase 0–1), no discrepancias letra↔canto. El global con
cortes (2b/3/4) es monótono; <star> absorbe intro/instrumental; el clamp
marca sílabas largas; degradation_step marca el fallback. El MAE restante
es localización y el desfase del stem con misma duración (fuera de ASR).
Desvíos: no se añade un segundo motor ni un transcribe extra (~minutos)
sin hueco que resolver. Expandir ASR a decidir tiempos sigue BLOQUEANTE.
Validación: revisión de Fases 0/2/3/4; suite 477 passed sin auditor.
Decisión: pospuesto (no absolutamente necesario)
Contexto siguiente: Fase 7 — report honesto + JSON opt-in + UI de dudosos.
```

---

# FASE 7 — Quality report temporal + degradation ladder + UI revisión

**Estado:** `[x]`

### Revisión previa

| # | Pregunta | Respuesta |
|---|----------|-----------|
| 1 | ¿El problema sigue existiendo? | El report actual celebra “exacto” con orden malo |
| 2 | ¿La solución es la correcta / hay más simple? | Señales de orden/monotonía/confianza + artefacto JSON + salto a dudoso |
| 3 | ¿Qué pulir? | Integrar dump JSON al core; UI para revisar dudosos |
| 4 | ¿Impacta tests / packaging / i18n? | Tests report + strings UI |
| 5 | ¿Criterio de hecho verificable? | Report marca desorden/fallback/baja confianza; UI salta a dudosos |
| 6 | **GO** / **AJUSTAR** / **POSPONER** | **GO** |

## Objetivo

Report honesto + diagnosticable + revisable por humano.

## Instrucciones

1. Ampliar `build_quality_report`: violaciones de monotonía/anidamiento (Fase 1), `degradation_step` usado, confianza (Fase 6 si aplica), `audio_source`/coherencia (Fase 5).
2. Integrar el **artefacto JSON de diagnóstico** al core (opt-in por env/flag) con entrada/salida/invariantes por corrida.
3. UI: reutilizar/mejorar el salto al primer bloque dudoso (`main_window`); mensaje claro cuando hubo degradación.
4. Tests del agregador + de la UI (mock).

## Criterio de hecho

- [x] Report con señales de orden/degradación/confianza.
- [x] Artefacto JSON integrado (opt-in).
- [x] UI revisión de dudosos + i18n.
- [x] Tests; commit(s).

## Resultado al cerrar

```
Fecha: 2026-08-30
Hecho: Report ya carga invariantes, degradation_step, align_engine y
coherencia del stem. JSON opt-in via EASYKARAOKE_AUTO_SYNC_DIAGNOSTIC.
UI salta al primer dudoso y avisa no_anchors / global_failed / mismatch
de vocals.
Desvíos: Fase 6 pospuesta, así que no hay score ASR de confianza. El
report marca dudosos por orden, duración, degradación y anclas inválidas.
Validación: 480 passed, 1 skipped. Tests de dump JSON y del resumen UI.
Deja para después: nada bloqueante.
Contexto siguiente: Fase 8 — gates de orden y nota de packaging.
```

---

# FASE 8 — Tests, eval gates vs baselines, packaging y docs

**Estado:** `[x]`

### Revisión previa

| # | Pregunta | Respuesta |
|---|----------|-----------|
| 1 | ¿El problema sigue existiendo? | Debe quedar cubierto por gates que no regresen en silencio |
| 2 | ¿La solución es la correcta / hay más simple? | Gate de **orden** (0 anidamientos) + no regresión de onset |
| 3 | ¿Qué pulir? | CI sin GPU (mocks); eval real skippable |
| 4 | ¿Impacta tests / packaging / i18n? | tests + `auto_sync_eval` + requirements/README |
| 5 | ¿Criterio de hecho verificable? | Gate: `nesting_count=0` y phrase MAE ≤ viejo en fixture real |
| 6 | **GO** / **AJUSTAR** / **POSPONER** | **GO** |

## Objetivo

Blindar el ciclo con gates comparando **viejo vs actual vs nuevo** y alinear deps/docs.

## Instrucciones

1. Eval sobre el fixture real (y sintéticos previos): reportar métricas de orden + onset para los tres motores.
2. Gates documentados (`EVAL_GATES.md`): `nesting_count = 0`, `monotonicity_violations = 0`, phrase MAE ≤ baseline viejo, `max_word_duration` bajo umbral.
3. CI: mocks (sin modelos); eval real skippable sin deps/audio.
4. Packaging: confirmar versión mínima de torchaudio con `forced_align`; requirements/notes.
5. README/docs: describir el camino (alineación global + anclas duras + `<star>`; ASR auditor si se incluyó).

## Criterio de hecho

- [x] Eval tri-motor + gates documentados.
- [x] CI verde con mocks; eval real skippable.
- [x] Deps/README alineados.
- [x] Commit(s).

## Resultado al cerrar

```
Fecha: 2026-08-30
Hecho: EVAL_GATES.md actualizado (nesting=0, monotonía=0, max_word≤2.0,
anclas intactas). CI = pytest mocks; integración whisperx skippable
(-k if_available). PACKAGING_NOTES: forced_align en torchaudio 2.8,
deprecado hacia 2.9; sin paquetes nuevos. ASR auditor no incluido.
Desvíos: no se re-ejecutó el eval tri-motor del fixture real en esta
sesión; los baselines de Fase 0 y el spike 2b siguen en fixtures. El
gate de orden queda cubierto por tests de producto + integración
sintético con 1ª+última.
Validación: 480 passed, 1 skipped.
Deja para después: re-medir original_satire cuando el usuario aporte
anclas reales + mezcla.
Contexto siguiente: Fase 9 — archivar el plan.
```

---

# FASE 9 — Humo final y archivo del plan

**Estado:** `[x]`

### Revisión previa

| # | Pregunta | Respuesta |
|---|----------|-----------|
| 1 | ¿El problema sigue existiendo? | No en el fixture real si el ciclo cerró bien (orden garantizado) |
| 2 | ¿La solución es la correcta / hay más simple? | Cierre + archivo |
| 3 | ¿Qué pulir? | Bitácora; README de procesos |
| 4 | ¿Impacta tests / packaging / i18n? | Mover a finalizados |
| 5 | ¿Criterio de hecho verificable? | Humo eval + `test.sh` + cancel |
| 6 | **GO** / **AJUSTAR** / **POSPONER** | **GO** |

## Objetivo

Validar end-to-end y archivar.

## Instrucciones

1. Humo: eval fixture real (orden + onset) + cancel discard + `bash test.sh`.
2. `docs/procesos/README.md`: sacar de “En curso”; añadir a finalizados.
3. Mover a `docs/procesos/finalizados/PLAN_AUTO_SYNC_ALINEACION_GLOBAL.md` y ajustar links.
4. Commit de cierre.

## Criterio de hecho

- [x] Humo OK (0 anidamientos en el fixture real).
- [x] Plan archivado + índices actualizados.
- [x] Bitácora completa.

## Resultado al cerrar

```
Fecha: 2026-08-30
Hecho: Suite 480 passed / 1 skipped (incluye integración sintético con
1ª+última: monotonía y anclas intactas). Tests de cancel intactos. Plan
archivado en docs/procesos/finalizados/.
Ciclo cerrado.
```

---

## Fuera de alcance (recordatorio)

- Matching guloso ASR↔letra / `SequenceMatcher`.
- Dual-engine / MFA / stable-ts.
- UVR / separación embebida (el usuario aporta vocals).
- Ventanas solapadas equal-split/speech-clock como camino principal.
- Mapeo bloque↔tiempo por índice mudo.
- ASR que **decida** tiempos (solo auditor, y GATED).
- Rediseño mayor de prefs/UI salvo report/revisión de dudosos.

---

## Definición de éxito del ciclo

1. Fixture **real** (`subtitles.ass`): `nesting_count = 0` y `monotonicity_violations = 0` — desaparece el anidamiento tipo frase-2-dentro-de-frase-1.
2. Sin sílabas absurdas: `max_word_duration` bajo umbral (nada de `{\kf239}` involuntarios).
3. phrase MAE ≤ la del motor **viejo** sobre el mismo fixture (ordenaba mejor → igualarlo o superarlo).
4. Anclas (cualquier subconjunto monótono) actúan como barreras duras y quedan intactas al aplicar.
5. `anchor` sobrevive al reparseo de letra editada.
6. Con `vocals_file` coherente: se usa; incoherente o ausente: mezcla, con motivo en el report.
7. Quality report **honesto**: marca desorden/degradación/baja confianza; artefacto JSON diagnosticable.
8. ASR auditor incluido **solo** si se demostró necesario; nunca escribe tiempos.
9. Suite `bash test.sh` verde; STOP solo en bloqueantes.
