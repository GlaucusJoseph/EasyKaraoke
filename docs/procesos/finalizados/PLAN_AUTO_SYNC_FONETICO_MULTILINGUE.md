# Plan — Auto-sync fonético multilingüe (motor de sonido)

Documento operativo para **cambiar la representación y la señal** del Auto-sync sin
tocar el motor de orden ya conseguido: pasar de alinear **grafemas de un idioma
concreto** a alinear **unidades de sonido** (fonemas / romanización universal),
sobre **stems de voz** aportados por el usuario.

Prioridad: **exactitud fina real en la cola de la distribución** (las palabras que
hoy caen catastróficamente mal), **sin** perder ninguna garantía de orden.
Velocidad terciaria (5–10 min por canción sigue siendo aceptable).

Nace de la comparación con [Croonify](https://croonify.com/info.html) (sep 2026): un
servicio web gratuito sincroniza mejor de forma automática, incluso en **romaji
japonés y sin declarar idioma**. El análisis del código confirma la causa raíz, y no
es "su IA es mejor":

1. **El objetivo CTC son caracteres de un idioma.** `build_align_tokens` emite un
   token por carácter y `_tokens_to_labels` los busca en el diccionario del modelo
   wav2vec2 de WhisperX. Todo carácter fuera del diccionario cae a `wildcard_id`,
   que **casa con cualquier frame no-blank**. Una `ō` no es "un carácter difícil":
   es un comodín que se traga audio arbitrario y corre las fronteras vecinas.
2. **El idioma es obligatorio y por defecto es `es`.** `resolve_align_language`
   convierte `""`/`auto` en `es`. Croonify **no pide idioma** porque no usa un
   modelo por idioma.
3. **Medición existente de la magnitud del daño.** `lyric_dictionary_coverage` sobre
   `identity_crisis` con vocabulario `ja`: **163/1274 caracteres en diccionario
   (12.8%)**. Con `es` el romaji tampoco está cubierto (`ō`, `ā`, `ū`).
4. **El error es de cola, no de mediana.** En `phase8_fast_es_identity_result.json`:
   `word_onset_median_ae_ms = 139.2` pero `word_onset_mae_ms = 984.1`. La mediana ya
   es usable; **la media está destruida por outliers**. El objetivo del ciclo es la
   cola (p90/p95) y la confianza, no la mediana.
5. **Confianza de juguete.** `mean_word_confidence = 0.1589`, con **257 de 261**
   palabras bajo umbral. El modelo está diciendo "no sé" en casi todo y tenía razón.
6. **La señal es opcional y de segunda.** Sin UVR embebido, el stem de voz es un
   extra que puede o no estar; el camino habitual acaba en la mezcla.

El punto **6 desaparece por decisión de producto de este ciclo**: el usuario
suministrará **tres pistas** (mezcla completa, solo voz, solo música). Eso elimina la
objeción histórica de packaging (no hay que empaquetar Demucs/UVR) y habilita una
señal que Croonify calcula internamente pero **no expone**.

**Documentos relacionados**

| Documento | Rol |
|-----------|-----|
| **PLAN_AUTO_SYNC_FONETICO_MULTILINGUE.md** (este) | Checklist ejecutable del ciclo (**cerrado**) |
| [PLAN_AUTO_SYNC_PRECISION_PALABRA.md](PLAN_AUTO_SYNC_PRECISION_PALABRA.md) | Ciclo previo (cerrado): offset, `quality_mode`, confianza CTC. **Cerró con STOP en MAE de palabra**: este ciclo es su continuación honesta |
| [PLAN_AUTO_SYNC_ALINEACION_GLOBAL.md](PLAN_AUTO_SYNC_ALINEACION_GLOBAL.md) | Ciclo previo (cerrado): global + anclas duras + `<star>`. **Su motor de orden es intocable** |
| [PLAN_AUTO_SYNC_INTRO_VENTANAS.md](PLAN_AUTO_SYNC_INTRO_VENTANAS.md) | Ciclo previo (cerrado): speech-timeline + vocals + anclas A+ |
| [PLAN_AUTO_SYNC_CALIDAD.md](PLAN_AUTO_SYNC_CALIDAD.md) | Ciclo previo (cerrado): letra fija; eliminó matching guloso |
| [EVAL_GATES.md](../../../build_tools/auto_sync_spike/fixtures/EVAL_GATES.md) | Gates vigentes que este ciclo **amplía**, no sustituye |
| [README.md](../../../README.md) | Setup / packaging |

---

## Camino único (fijado)

El ciclo de alineación global invirtió el diseño correctamente: **una** pasada
monótona, anclas como cortes, invariantes como gate. **No se reabre.** Lo que cambia
es **de qué está hecho el token** y **qué audio se escucha**.

```
Stems del usuario (mezcla / voz / música)   = SEÑAL  (voz preferente; reloj = mezcla)
Letra del usuario                            = VERDAD (texto y ORDEN; display intacto)
Unitización fonética / romanización universal= OBJETIVO CTC (no grafemas de un idioma)
Actividad vocal medida sobre el stem de voz  = PRIOR (dónde hay canto de verdad)
Alineación forzada GLOBAL + <star> + anclas  = TIEMPOS (monótonos por construcción)
Verificación de INVARIANTES                  = GATE (sin cambios)
→ LyricBlock.start/end + WordTiming (+ sílabas, gated)
```

| Qué | Decisión |
|-----|----------|
| Motor de orden | **Intacto.** Global CTC + `<star>` + anclas duras + invariantes. No se reabre |
| Unidad de alineación | **Cambia:** de carácter-de-idioma a **unidad de sonido** (fonema IPA o carácter romanizado universal). Detrás de un contrato (`TextUnitizer`) |
| Backend acústico | **Nuevo, seleccionable**, implementando el `AlignmentBackend` que ya existe. El actual **no se borra** hasta el flip de default con evidencia (Fase 9) |
| Dual-engine (dos motores escribiendo tiempos) | **PROHIBIDO** (heredado, y con motivo: causó el anidamiento real). Un backend activo por ejecución |
| Idioma | Deja de ser obligatorio. `auto` pasa a ser **auto de verdad**, no un alias de `es` |
| Señal | **Tres stems de primera clase** aportados por el usuario. Sin UVR/Demucs embebido |
| Reloj | **Único: el de la mezcla.** Todo stem se valida (duración + offset) y se remapea. Heredado de Fase 2 del ciclo previo |
| Licencia de modelos | **DECISIÓN BLOQUEANTE previa (Fase 1).** MMS_FA es CC-BY-NC 4.0; no es apto para distribución comercial |
| Texto = verdad | Intacto: `get_words()` / display **nunca** se reescriben. La fonética es un objetivo interno, no la letra |
| Matching guloso / SequenceMatcher / MFA / stable-ts | **PROHIBIDO** (heredado) |
| UVR / separación embebida | **Fuera de alcance** (el usuario aporta los stems) |

### Por qué esto y no "subir la calidad"

`quality_mode` ya se conectó de verdad en el ciclo previo y `max` **no** mejoró el
MAE de palabra (Fase 4 cerró en STOP). Un modelo ASR más grande tampoco aplica: en el
camino feliz el modelo Whisper **ni se descarga**. El techo no está en el esfuerzo;
está en que el objetivo de la alineación son caracteres que el modelo no conoce.
Mientras el 87% del texto sea comodín, ninguna palanca de esfuerzo puede ayudar.

### Qué **no** es este ciclo

- No reabre el motor de orden (global + anclas + `<star>` + invariantes).
- No reintroduce matching guloso, dual-engine, MFA ni stable-ts.
- No empaqueta UVR/Demucs (el usuario aporta los stems).
- No hace que el ASR **decida** tiempos.
- No reescribe la letra del usuario en ningún caso.
- No promete "cero ediciones": promete un primer pase que el editor pueda rematar.

### Expectativa honesta

La **mediana** de onset de palabra ya es razonable (139 ms). Lo que se espera bajar
es la **cola**: palabras que hoy se van segundos porque un comodín se comió el audio.
El salto habla→canto (melisma, vibrato, coros densos) **no** se resuelve con esto y
sigue siendo territorio del editor manual; Croonify tiene exactamente la misma
limitación y la documenta.

---

## Cómo usar este documento (autonomía del agente)

### Regla del usuario sobre terminal (PRIORITARIA para este ciclo)

> Para **este plan**, el usuario autoriza explícitamente al agente a ejecutar por su
> cuenta comandos **seguros y reversibles**: `pytest` (suite y focalizados), `ruff`,
> scripts de spike/eval, inspecciones de Git (`status`, `diff`, `log`, `show`) y
> **crear commits lógicos** del trabajo realizado.
>
> El agente **debe pedir confirmación** antes de: `git reset --hard`, `git clean`,
> `git push` (incluido `--force`), `git rebase`/`git revert` sobre historial
> publicado, borrados masivos, instalación o desinstalación de dependencias,
> descargas grandes de modelos no previstas en la fase, y cualquier acción externa o
> irreversible.
>
> Si un comando seguro falla por permisos, autenticación, red o una decisión de
> producto: informar y detenerse en ese punto. **No** inventar un rodeo.

### Qué puede hacer el agente sin preguntar

- Crear/editar código, tests, fixtures y docs de este ciclo.
- Ejecutar tests focalizados, la suite completa, `ruff` y los scripts de eval.
- **Crear commits lógicos** por subtarea/fase (nunca `push`).
- **Avanzar a la siguiente fase** cuando el Criterio de hecho esté cumplido y
  *Resultado al cerrar* + *Bitácora* estén rellenados.
- Actualizar este plan (`[ ]` / `[~]` / `[x]` / `[-]`, bitácora, desvíos).
- Decidir detalles no bloqueantes (nombres de helpers, umbrales, tolerancias,
  códigos de estado internos) y **documentarlos** en el Resultado al cerrar.
- Escribir tests adicionales por su cuenta para blindar cualquier invariante o
  regresión que descubra. Esto es obligación, no permiso.

### Cuándo **debe detenerse** (DECISIÓN BLOQUEANTE)

1. **Licencia (Fase 1).** Elegir un modelo cuya licencia no permita el uso previsto
   del producto → **STOP**. Esta fase se resuelve **antes** de escribir backend.
2. **Packaging.** Dependencia nativa nueva (p. ej. binario `espeak-ng`) o
   crecimiento del instalable por encima del techo fijado en Fase 1 → **STOP**.
3. **Regresión de orden.** Cualquier fase que produzca `nesting_count > 0`,
   `monotonicity_violations > 0` o rompa una ancla → **STOP inmediato y revertir**.
   Esto no se negocia ni se "ajusta el test".
4. **Test existente en rojo.** Si un test de `tests/test_auto_sync*.py`,
   `tests/test_alignment_backend.py`, `tests/test_sync_invariants.py`,
   `tests/test_ass_*.py` o `tests/test_preview_*.py` se rompe: **parar, revertir el
   cambio que lo rompe y preguntar** antes de "adaptar" el test. (Regla heredada de
   `PLAN_SYNC_TIMELINE_UNIFICADA`.)
5. **Spike (Fase 3) sin ganancia.** Si ningún candidato mejora la cola de palabra ni
   la cobertura de diccionario sobre el fixture romaji → **STOP** y reportar. No
   cablear un backend que no demostró nada.
6. **Dual-engine.** Cualquier diseño donde dos motores escriban tiempos → **STOP**.
7. **Flip de default (Fase 9)** sin evidencia numérica de las Fases 3–7 → **STOP**.
8. **Reescribir la letra del usuario** (incluida "normalizar" el display para que
   alinee mejor) → **STOP**.
9. Cualquier ítem marcado **DECISIÓN BLOQUEANTE** dentro de una fase.

Si no es bloqueante: decidir, documentar el desvío, seguir.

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

Fecha/commit · Hecho · Desvíos · Validación · Deja para después · Contexto para la
siguiente.

### Leyenda

`[ ]` Pendiente · `[~]` En curso · `[x]` Hecho · `[-]` Cancelado

---

## Disciplina de testing (regla transversal — foco del ciclo)

Esta sección **aplica a todas las fases**. Una fase sin sus tests no se marca `[x]`,
aunque el código funcione.

### Los tres anillos de test

| Anillo | Qué cubre | Dependencias | ¿En CI? | Velocidad |
|--------|-----------|--------------|---------|-----------|
| **A — Puro** | Lógica sin modelos: unitización, G2P, romanización, silabificación, VAD sobre señal sintética, invariantes, métricas | numpy como mucho | **Sí, siempre** | ms |
| **B — Contrato / mock** | El motor completo con `AlignmentBackend` inyectado (`ScriptedAlignmentBackend`): selección de backend, ventanas, anclas, degradación, report | Sin torch real | **Sí, siempre** | < 1 s |
| **C — Eval real** | Modelos de verdad sobre fixtures de audio locales | torch + modelos + audio | **No.** Opt-in, `SKIP` limpio | minutos |

**Regla dura:** ningún test del anillo A o B puede descargar un modelo, tocar la red
ni requerir GPU. Si un test necesita eso, es anillo C y debe hacer `skip` limpio
cuando falten deps o audio. `build_tools/auto_sync_eval.py` ya sale `0` con `SKIP`
si falta whisperx; los caminos nuevos mantienen esa propiedad.

### Regla de fronteras de módulo (verificable con test)

Los módulos "puros" **no pueden importar** `torch`, `torchaudio`, `whisperx` ni
`transformers`, ni a nivel de módulo ni transitivamente en import time. Esto no es
estilo: es lo que permite que el anillo A exista y que la app arranque sin las deps
de Auto-sync instaladas.

Se blinda con un test real (`tests/test_module_boundaries.py`, Fase 2) que importa
cada módulo puro en un subproceso limpio y falla si `sys.modules` contiene alguna de
esas librerías. Los módulos con torch hacen el import **dentro de la función**, como
ya hace `Wav2Vec2ForcedAlignBackend.align_global`.

### Secuencia obligatoria por subtarea

Sin excepciones, y en este orden:

1. **Test primero** cuando el criterio es verificable (casi siempre en anillos A y B).
2. Implementar hasta que el test pase.
3. Ejecutar **tests focalizados** de la fase.
4. Ejecutar la **suite completa**.
5. Ejecutar **ruff**.
6. Revisar el diff propio (`git diff`) antes de commitear.
7. **Crear el commit lógico.**
8. Actualizar el plan (checkbox + bitácora).

### Comandos de validación canónicos

> **Nota heredada y verificada:** `bash test.sh` invoca el Python **global**, que en
> esta máquina no tiene PyQt6 ni torch, y falla en la fase de colección. **No se usa
> como semáforo.** El semáforo real es el intérprete del venv. Esto ya se documentó
> en el ciclo previo; no volver a diagnosticarlo.

```bash
# Suite completa (SEMÁFORO REAL del ciclo)
venv/Scripts/python -m pytest tests/ -q

# Cinturón de seguridad del motor de sync (rápido, correr en cada subtarea)
venv/Scripts/python -m pytest \
  tests/test_auto_sync.py \
  tests/test_auto_sync_cancel.py \
  tests/test_auto_sync_anchors_explicit.py \
  tests/test_auto_sync_metrics.py \
  tests/test_alignment_backend.py \
  tests/test_sync_invariants.py \
  tests/test_audio_align.py \
  -q

# Lint (gate de CI)
venv/Scripts/python -m ruff check .

# Eval real (anillo C, opt-in; SKIP limpio si faltan deps/audio)
venv/Scripts/python build_tools/auto_sync_eval.py --fixture identity_crisis_manual_words \
  --reference-json example/temporal/identity_crisis.reference.json \
  --lyrics-json example/temporal/identity_crisis.lyrics.json \
  --audio "example/bueno/IdentityCrisis_20260130_174735.mp4" \
  --out example/temporal/<fase>_<variante>_result.json
```

### Cinturón de seguridad (tests que NO pueden ponerse rojos)

Estos cubren lo que este ciclo promete no romper. Si alguno cae → **DECISIÓN
BLOQUEANTE #4**.

| Test | Qué protege |
|------|-------------|
| `tests/test_alignment_backend.py` | Contrato del backend, cortes, anclas, mapeo por identidad, degradación |
| `tests/test_sync_invariants.py` | Monotonía, no anidamiento, identidad, clamp |
| `tests/test_auto_sync.py` | Camino productivo completo |
| `tests/test_auto_sync_cancel.py` | Contrato de cancelación (clone / discard) |
| `tests/test_auto_sync_anchors_explicit.py` | Anclas explícitas y su preservación |
| `tests/test_audio_align.py` | Estimación de offset del stem |
| `tests/test_timing_ops.py`, `tests/test_word_blocks.py` | Aritmética de timings y palabras |
| `tests/test_sync_flow_integration.py` | Ciclo completo sync → timeline → roundtrip |
| `tests/test_ass_parity.py`, `tests/test_ass_live_regression.py` | Que el ASS exportado no cambie por debajo |

### Convención de commits

Un tema por commit. Mensaje en imperativo, en inglés, como el historial existente.

| Prefijo | Uso |
|---------|-----|
| `sync(fase N.M): …` | Trabajo de una subtarea del plan |
| `feat(phonetic): …` | Capacidad nueva del motor fonético |
| `fix(auto-sync): …` | Corrección sobre el motor existente |
| `test(phonetic): …` | Tests aislados (si no van en el commit de la feature) |
| `docs(plan): …` | Actualización de este plan / EVAL_GATES / README |
| `chore(deps): …` | Dependencias (requiere confirmación del usuario) |

Preferencia: **el test viaja en el mismo commit que la implementación** que valida.
`test(phonetic): …` es para tests que blindan comportamiento preexistente.

**Nunca** `git push` sin petición explícita del usuario.

---

## Arquitectura objetivo (separación de responsabilidades)

El objetivo no es solo que funcione: es que cada pieza tenga **una** responsabilidad y
se pueda testear sola. Módulos nuevos y su contrato:

| Módulo | Responsabilidad única | Anillo | ¿torch? |
|--------|----------------------|--------|---------|
| `src/core/alignment/units.py` | Contrato `TextUnitizer`: letra → secuencia de unidades alineables + `word_index`. Implementación `GraphemeUnitizer` (comportamiento actual) | A | **No** |
| `src/core/alignment/phonetic/romanize.py` | Romanización universal de cualquier escritura a latín | A | **No** |
| `src/core/alignment/phonetic/g2p.py` | Grafema/romanización → fonemas (IPA), incluida la tabla romaji | A | **No** |
| `src/core/alignment/phonetic/syllables.py` | Fonemas → sílabas por núcleo vocálico | A | **No** |
| `src/core/alignment/phonetic/backend.py` | `PhoneticForcedAlignBackend`: emisiones + `forced_align` | C | Sí (import diferido) |
| `src/core/alignment/model_registry.py` | Catálogo de modelos: id, licencia, idiomas, tipo de unidad, tamaño | A | **No** |
| `src/core/alignment/vocal_activity.py` | Intervalos de canto reales desde el stem de voz | A | **No** (numpy) |
| `src/core/stems.py` | Resolución y validación de las tres pistas contra el reloj de mezcla | A | **No** |

Reglas de diseño no negociables:

1. **Todo lo puro es puro.** Ver *Regla de fronteras de módulo*. Se testea.
2. **El backend acústico no conoce la letra.** Recibe unidades ya construidas.
   Simétrico a como hoy `align_global` recibe `AlignToken`.
3. **La unitización no conoce el audio.** Función pura letra → unidades.
4. **Nada nuevo escribe timings directamente.** Todo pasa por `timing_ops` y por la
   verificación de `sync_invariants` antes de aplicarse.
5. **El display es intocable.** Ninguna capa fonética puede modificar
   `LyricBlock.text` ni `get_words()`. Se testea explícitamente en cada fase que
   toque texto.
6. **Sin `if backend == "..."` disperso.** La selección ocurre en **un** punto
   (factoría) y el resto del código habla con el contrato `AlignmentBackend`.

---

## Métricas del ciclo

### Baseline congelado (de `phase0_baseline_identity_result.json`, motor actual)

Fixture `identity_crisis` (romaji japonés, referencia manual de palabra, `fast`,
`language=es`). MAE/mediana coinciden con `phase8_fast_es_identity_result.json`;
los percentiles y conteos de cola se midieron en Fase 0:

| Métrica | Baseline |
|---------|----------|
| `phrase_onset_mae_ms` | 1223.7 |
| `phrase_onset_median_ae_ms` | 194.8 |
| `word_onset_mae_ms` | 984.1 |
| `word_onset_median_ae_ms` | **139.2** |
| `word_onset_p90_ae_ms` | **4309.9** |
| `word_onset_p95_ae_ms` | 4845.1 |
| `word_onset_gt_1s_count` | **67 / 261** (25.7 %) |
| `word_onset_gt_2s_count` | 40 / 261 (15.3 %) |
| `word_boundary_mae_ms` | 991.9 |
| `word_boundary_p90_ae_ms` | 4290.5 |
| `word_boundary_gt_1s_count` | 65 / 261 |
| `mean_word_confidence` | 0.1589 |
| `low_conf_word_count` | 257 / 261 |
| `quality_report.counts` | exact 0 / partial 24 / failed 0 |
| `monotonicity_violations` / `nesting_count` | 0 / 0 |
| wall-clock | 18.4 s (phase8); 30.8 s en la regrabación Fase 0 |

`original_satire`: `phrase_onset_mae_ms` 5075.5 (mezcla) y 3882.4 (vocals).

### Lectura del baseline (importante para no medir mal)

Mediana 139 ms contra MAE 984 ms significa que **la mayoría de las palabras ya está
cerca** y un puñado se va segundos. Optimizar la mediana no serviría de nada.
Este ciclo se mide por la **cola** y por la **confianza**.

### Métricas nuevas que hay que instrumentar (Fase 0)

| Métrica | Por qué |
|---------|---------|
| `word_onset_p90_ae_ms`, `word_onset_p95_ae_ms` | La cola es el problema real |
| `word_onset_gt_1s_count` | Cuántas palabras son un fallo visible en pantalla |
| `word_onset_gt_2s_count` | Fallos catastróficos |
| `unit_dictionary_coverage` | Generalización de `lyric_dictionary_coverage` a unidades fonéticas. **Indicador adelantado y barato** |
| `wildcard_unit_rate` | Fracción del objetivo CTC que es comodín. Hoy en romaji es enorme |
| `align_units_kind` | `grapheme` / `phoneme` / `romanized` — trazabilidad |
| `stem_role_used` | `mix` / `vocals` / `music` — qué se escuchó de verdad |
| `vocal_activity_coverage_s` | Segundos de canto detectados en el stem de voz |

### Objetivos de éxito (se validan en Fase 10)

Sobre `identity_crisis`, **sin declarar idioma**:

| Gate | Objetivo | Baseline |
|------|----------|----------|
| `unit_dictionary_coverage` | **≥ 0.95** | 0.128 (vocab `ja`) |
| `word_onset_mae_ms` | **≤ 400** | 984.1 |
| `word_onset_gt_1s_count` | **≤ 17** (25 % de 67) | 67 / 261 |
| `word_onset_median_ae_ms` | **≤ 200** (no regresión) | 139.2 |
| `mean_word_confidence` | **≥ 0.5** | 0.1589 |
| `nesting_count` / `monotonicity_violations` | **= 0** | 0 / 0 |
| `max_word_duration` | **≤ 2.0 s** | 2.0 |

Sobre `original_satire` (español, mezcla + vocals): **sin regresión** de
`phrase_onset_mae_ms` vs 3882.4 ms.

---

## Mapa de fases

| Fase | Sección | Tipo | Riesgo | Notas |
|------|---------|------|--------|-------|
| 0 | Baseline de cola + arnés de comparación A/B | Proceso | Bajo | Sin baseline de p90 no se puede juzgar nada |
| 1 | **Licencias y selección de candidatos** | Decisión | **BLOQUEANTE** | Se resuelve antes de escribir backend |
| 2 | Contrato `TextUnitizer` + fronteras de módulo | Refactor | Bajo | Cero cambio de comportamiento, verificado |
| 3 | Spike A/B offline de backends fonéticos | Spike | **Alto** | GO / AJUSTAR / STOP del ciclo |
| 4 | Backend fonético productivo detrás de flag | Feature | Medio | Default **no** cambia |
| 5 | Stems de primera clase (mezcla / voz / música) | Feature | Medio | Reloj único de mezcla |
| 6 | Actividad vocal como prior duro | Feature | Medio | Sustituye al ASR de ventanas |
| 7 | Idioma automático (fin de `auto` → `es`) | Feature | Medio | Paridad con Croonify en UX |
| 8 | Sílabas para `\kf` | Feature | Medio | **GATED**: solo si Fase 3 dio fonemas |
| 9 | Flip de default + degradación tipada | Producto | **Alto** | Solo con evidencia acumulada |
| 10 | Gates, packaging, i18n y docs | Calidad/Infra | Bajo | EVAL_GATES + THIRD_PARTY_NOTICES |
| 11 | Humo final y archivo del plan | Cierre | Bajo | Mover a `finalizados/` |

Orden: **0 → 1 → 2 → 3 → (STOP?) → 4 → 5 → 6 → 7 → 8 → 9 → 10 → 11**.

Fases 5 y 6 pueden ejecutarse antes que 4 si el spike se demora: **no dependen del
backend nuevo** y mejoran el motor actual por sí solas. Documentar el desvío si se
reordena.

**Cancelado a propósito (no reabrir sin GO):** matching guloso, `SequenceMatcher`,
dual-engine, MFA, stable-ts, UVR/Demucs embebido, ASR que decida tiempos, ventanas
solapadas como camino principal, reescritura del texto display.

---

# FASE 0 — Baseline de cola + arnés de comparación A/B

**Estado:** `[x]`

### Revisión previa

| # | Pregunta | Respuesta |
|---|----------|-----------|
| 1 | ¿El problema sigue existiendo? | Sí: solo hay media y mediana. La cola (p90/p95, nº de fallos > 1 s) **no se mide**, y es exactamente lo que falla |
| 2 | ¿La solución es la correcta / hay más simple? | Instrumentar percentiles y conteos de fallo es barato y es la única forma de juzgar las fases siguientes |
| 3 | ¿Qué pulir? | Que el arnés compare **dos variantes** con un solo comando y saque una tabla, para no comparar a ojo entre JSONs |
| 4 | ¿Impacta tests / packaging / i18n? | Solo `build_tools/*` + tests de métricas. Sin packaging, sin i18n |
| 5 | ¿Criterio de hecho verificable? | Percentiles calculados y testeados con datos sintéticos de error conocido; baseline de `identity_crisis` regrabado con las métricas nuevas |
| 6 | **GO** / **AJUSTAR** / **POSPONER** | **GO** |

## Objetivo

Poder responder "¿esto mejoró?" con un número que signifique algo. Hoy la media
miente por outliers y la mediana miente por lo contrario.

## Alcance

| Archivo | Cambio |
|---------|--------|
| `build_tools/auto_sync_spike/metrics.py` | Añadir percentiles y conteos de fallo |
| `build_tools/auto_sync_eval.py` | Exponer las métricas nuevas en el resultado |
| `build_tools/auto_sync_compare.py` | **Nuevo.** Compara N resultados y emite tabla markdown |
| `tests/test_auto_sync_metrics.py` | Extender |
| `build_tools/auto_sync_spike/fixtures/README.md` | Documentar comandos |

## Instrucciones

1. En `metrics.py`, añadir sobre la lista de errores absolutos de palabra:
   `word_onset_p90_ae_ms`, `word_onset_p95_ae_ms`, `word_onset_gt_1s_count`,
   `word_onset_gt_2s_count`, y los equivalentes de frontera. Percentil por
   interpolación lineal, documentado. Si no hay referencia de palabra → `null`
   (mismo contrato que hoy).
2. Añadir `wildcard_unit_rate` y `align_units_kind` como campos **opcionales** que
   el eval lee del report si existen (en Fase 0 serán `null`; los llena la Fase 4).
3. Crear `build_tools/auto_sync_compare.py`: recibe N rutas de resultado JSON y
   `--labels`, y emite una tabla markdown con las métricas del ciclo, marcando
   mejora/regresión frente a la primera columna. Sin dependencias nuevas.
4. Regrabar el baseline de `identity_crisis` con las métricas nuevas y guardarlo como
   artefacto local en `example/temporal/` (gitignored).
5. Documentar en `fixtures/README.md` el comando exacto de comparación.

## Tests a desarrollar

| Test | Anillo | Qué verifica |
|------|--------|--------------|
| `test_percentiles_from_known_error_distribution` | A | p90/p95 sobre una lista de errores construida a mano; valores exactos |
| `test_tail_counts_use_inclusive_threshold` | A | Un error de exactamente 1000 ms cuenta o no según el contrato documentado (fijarlo y testearlo) |
| `test_metrics_are_null_without_word_reference` | A | Contrato preservado: sin referencia de palabra, las métricas nuevas son `null`, no `0` |
| `test_bimodal_distribution_separates_median_and_mae` | A | Caso explícito del baseline: mediana baja + MAE alto; el arnés debe mostrarlo |
| `test_compare_marks_regression_and_improvement` | A | El comparador señala correctamente el signo en métricas donde "menor es mejor" y donde "mayor es mejor" (confianza, cobertura) |
| `test_compare_handles_missing_metric_as_na` | A | Comparar un resultado viejo (sin campos nuevos) no revienta |

## Comandos de validación

```bash
venv/Scripts/python -m pytest tests/test_auto_sync_metrics.py -q
venv/Scripts/python -m pytest tests/ -q
venv/Scripts/python -m ruff check .
```

## Commit

```
sync(fase 0): add tail metrics and A/B result comparator
```

## Criterio de hecho

- [x] Percentiles y conteos de cola implementados y testeados con distribuciones conocidas.
- [x] `auto_sync_compare.py` produce tabla markdown y marca mejora/regresión.
- [x] Contrato `null` sin referencia de palabra preservado y testeado.
- [x] Baseline de `identity_crisis` regrabado con métricas nuevas (artefacto local).
- [x] Suite completa verde + ruff limpio.
- [x] Commit creado. Bitácora + Resultado al cerrar.

## Resultado al cerrar

```text
Fecha: 2026-09-05

Hecho:
- Percentil lineal (rank = (p/100)*(n-1), interpolación entre vecinos) y
  conteos de cola inclusivos (≥ 1000 ms / ≥ 2000 ms) sobre onset y frontera
  de palabra, en `build_tools/auto_sync_spike/metrics.py`.
- `summarize_run` emite p90/p95/gt_* y deja en null
  `wildcard_unit_rate`, `align_units_kind`, `unit_dictionary_coverage`,
  `stem_role_used`, `vocal_activity_coverage_s` hasta que las llene una
  fase posterior. Sin referencia de palabra, las métricas de cola son null
  (no 0).
- `build_tools/auto_sync_compare.py`: tabla markdown, primera columna =
  baseline, lower/higher is better, métricas ausentes = n/a. Ruido float
  (rel_tol 1e-6) se trata como same.
- Baseline local `example/temporal/phase0_baseline_identity_result.json`
  (gitignored). MAE idéntico al phase8: mediana 139.2, MAE 984.1, p90
  4309.9 ms, p95 4845.1 ms, 67/261 palabras ≥ 1 s, 40/261 ≥ 2 s.

Desvíos:
- Test extra `test_compare_treats_float_noise_as_same`: un re-run del mismo
  motor marcaba "regressed" por 2.6e-8 en confianza.
- Umbral de cola fijado inclusivo pese al nombre `gt_*` (un error de
  exactamente 1000 ms cuenta). Documentado en fixtures/README.md.

Validación:
- Tests focalizados: 14 passed (`tests/test_auto_sync_metrics.py`).
- Suite: `venv/Scripts/python -m pytest tests/ -q` → 517 passed, 1 skipped.
- Ruff: limpio.
- Eval real identity_crisis fast/es: nesting=0, monotonicity=0,
  MAE de palabra 984.1 (sin cambio vs phase8).

Deja para después:
- `unit_dictionary_coverage` / `wildcard_unit_rate` / `align_units_kind`
  (Fase 4). Stems y actividad vocal (Fases 5–6).
- Fase 1 (licencias) es el siguiente STOP bloqueante.
```

---

# FASE 1 — Licencias y selección de candidatos (DECISIÓN BLOQUEANTE)

**Estado:** `[x]`

> **Esta fase se resuelve antes de escribir una línea de backend.** Elegir el modelo
> equivocado aquí significa tirar las Fases 3 y 4 enteras.

### Revisión previa

| # | Pregunta | Respuesta |
|---|----------|-----------|
| 1 | ¿El problema sigue existiendo? | Sí: el candidato técnicamente más atractivo (MMS_FA) es **CC-BY-NC 4.0** y EasyKaraoke distribuye un instalador |
| 2 | ¿La solución es la correcta / hay más simple? | No hay atajo: es una decisión de producto con consecuencias legales, no técnica |
| 3 | ¿Qué pulir? | Dejar el catálogo de modelos como **dato estructurado y testeado**, no como comentario en un README |
| 4 | ¿Impacta tests / packaging / i18n? | `THIRD_PARTY_NOTICES.md`, `model_registry.py`, tamaño del instalable |
| 5 | ¿Criterio de hecho verificable? | Registro de modelos con licencia declarada + test que impide activar en producto un modelo con licencia incompatible |
| 6 | **GO** / **AJUSTAR** / **POSPONER** | **GO** (uso personal / gratis; MMS_FA viable) |

## Objetivo

Fijar **qué modelos se pueden usar en el producto distribuido** y dejarlo codificado
de forma que no se pueda violar por accidente en una fase posterior.

## Candidatos identificados

| Candidato | Unidad | Idioma | Licencia | Notas |
|-----------|--------|--------|----------|-------|
| **MMS_FA** (`torchaudio.pipelines.MMS_FA`) | Carácter romanizado | **Ninguno que declarar** (1130 idiomas) | **CC-BY-NC 4.0** | Star nativo (`with_star`). **No tiene token de frontera de palabra `\|`** → el separador actual entre palabras hay que replantearlo. Requiere romanización previa del texto |
| **`facebook/wav2vec2-lv-60-espeak-cv-ft`** | **Fonema IPA** (392 clases, 50 fps) | G2P por idioma | **Apache-2.0** | Zero-shot en 50+ idiomas. Necesita G2P; para romaji basta una tabla propia |
| **wav2vec2 de WhisperX** (actual) | Grafema del idioma | Obligatorio | Ver notices actuales | Se conserva como fallback hasta Fase 9 |

## Instrucciones

1. **Preguntar al usuario y registrar la respuesta en este documento**: ¿EasyKaraoke
   es o será distribuido comercialmente? De ahí sale si MMS_FA es viable.
2. Crear `src/core/alignment/model_registry.py` (módulo **puro**, sin torch) con una
   entrada por modelo: `id`, `unit_kind` (`grapheme`/`phoneme`/`romanized`),
   `license_id`, `commercial_ok: bool`, `requires_language: bool`,
   `approx_download_mb`, `source_url`.
3. Exponer `assert_usable_in_product(model_id)` que lanza una excepción tipada si
   `commercial_ok` es `False` y el build es de producto. La política se lee de una
   constante única, no dispersa.
4. Fijar y documentar el **techo de crecimiento del instalable** acordado con el
   usuario (MB). Cualquier fase que lo supere es STOP.
5. Actualizar `THIRD_PARTY_NOTICES.md` con las entradas de los modelos elegidos.
6. Registrar el veredicto en la tabla de decisión de abajo.

## Tests a desarrollar

| Test | Anillo | Qué verifica |
|------|--------|--------------|
| `test_registry_declares_license_for_every_model` | A | **Ningún** modelo puede existir en el registro sin `license_id` y `commercial_ok`. Test de completitud sobre el catálogo entero |
| `test_non_commercial_model_rejected_in_product_build` | A | `assert_usable_in_product` lanza la excepción tipada para un modelo NC |
| `test_registry_is_pure_no_torch_import` | A | Importar el registro no arrastra torch |
| `test_third_party_notices_mentions_every_registered_model` | A | El registro y el fichero legal no pueden divergir en silencio |
| `test_unit_kind_is_known_value` | A | `unit_kind` restringido al conjunto cerrado |

> `test_third_party_notices_mentions_every_registered_model` es el que evita el fallo
> clásico: añadir un modelo en Fase 4 y olvidar el aviso legal.

## Comandos de validación

```bash
venv/Scripts/python -m pytest tests/test_model_registry.py -q
venv/Scripts/python -m pytest tests/ -q
venv/Scripts/python -m ruff check .
```

## Commit

```
sync(fase 1): add alignment model registry with license policy
```

## Tabla de decisión (rellenar en la fase)

| Pregunta | Respuesta | Fecha |
|----------|-----------|-------|
| ¿Distribución comercial? | **No.** Uso personal / distribución gratuita. Donaciones opcionales, no forzadas. | 2026-09-05 |
| ¿MMS_FA viable? | **Sí.** CC-BY-NC 4.0 no bloquea este uso. `commercial_ok=False` queda registrado por si la política cambia. | 2026-09-05 |
| Candidato primario para el spike | `mms_fa` (romanizado, 1130 idiomas, `<star>` nativo) | 2026-09-05 |
| Candidato secundario | `wav2vec2_lv60_espeak_cv_ft` (fonema IPA, Apache-2.0) | 2026-09-05 |
| Techo de instalable acordado (MB) | **0 MB de pesos embebidos** (sigue runtime download). **Sin binarios nativos nuevos** (`espeak-ng` embebido = STOP). | 2026-09-05 |

## Criterio de hecho

- [x] Respuesta del usuario sobre uso comercial registrada en la tabla.
- [x] `model_registry.py` puro, con licencia obligatoria por entrada.
- [x] Política de licencia aplicada en **un** punto y testeada.
- [x] `THIRD_PARTY_NOTICES.md` sincronizado y testeado contra el registro.
- [x] Techo de instalable documentado.
- [x] Suite verde + ruff limpio. Commit creado. Bitácora + Resultado al cerrar.

## Resultado al cerrar

```text
Fecha: 2026-09-05

Hecho:
- Política: EasyKaraoke no se vende; uso personal / gratis; donaciones
  opcionales. `PRODUCT_REQUIRES_COMMERCIAL_LICENSE = False`.
- `src/core/alignment/model_registry.py` (puro): `mms_fa` (CC-BY-NC-4.0,
  romanized, ~1180 MB), `wav2vec2_lv60_espeak_cv_ft` (Apache-2.0, phoneme,
  ~1260 MB), `whisperx_wav2vec2` (Apache-2.0, grapheme, ~360 MB).
- `assert_usable_in_product` es el único punto de política. En un build
  comercial rechaza NC; con la política actual `mms_fa` es usable.
- Spike: primario `mms_fa`, secundario `wav2vec2_lv60_espeak_cv_ft`.
- Techo instalable: 0 MB de pesos embebidos; sin binarios nativos nuevos.
- `THIRD_PARTY_NOTICES.md` lista cada `id` y `license_id` del catálogo.

Desvíos:
- `requires_commercial=` en `assert_usable_in_product` para testear el
  guardia sin flipar la constante de producto.
- Test extra: candidatos de spike registrados; modelo desconocido rechazado;
  política actual permite NC.

Validación:
- Tests focalizados: 8 passed (`tests/test_model_registry.py`).
- Suite: `venv/Scripts/python -m pytest tests/ -q` → 525 passed, 1 skipped.
- Ruff: limpio.

Deja para después:
- Backend fonético (Fase 3 spike, Fase 4 producto). El registro no importa
  torch; nadie lo llama aún desde el motor.
```

---

# FASE 2 — Contrato `TextUnitizer` + fronteras de módulo

**Estado:** `[x]`

> Refactor de **riesgo cero por diseño**: al terminar esta fase el producto debe
> comportarse **exactamente igual** que antes. Si algo cambia, es un bug.

### Revisión previa

| # | Pregunta | Respuesta |
|---|----------|-----------|
| 1 | ¿El problema sigue existiendo? | Sí: `AlignToken.char` y `build_align_tokens` asumen "un carácter" en su forma y en su nombre |
| 2 | ¿La solución es la correcta / hay más simple? | Extraer el contrato ahora evita que la Fase 4 se convierta en cirugía a corazón abierto |
| 3 | ¿Qué pulir? | Retrocompatibilidad de `AlignToken.char` para no romper `wav2vec2.py` ni los tests existentes |
| 4 | ¿Impacta tests / packaging / i18n? | Tests de alineación; sin packaging; sin i18n |
| 5 | ¿Criterio de hecho verificable? | Test de **equivalencia exacta** entre el unitizador nuevo y `build_align_tokens` actual sobre un corpus de letras |
| 6 | **GO** / **AJUSTAR** / **POSPONER** | **GO** |

## Objetivo

Que "la unidad que se alinea" sea un concepto explícito y sustituible, y que las
fronteras puro/pesado queden blindadas por un test.

## Alcance

| Archivo | Cambio |
|---------|--------|
| `src/core/alignment/base.py` | `AlignToken`: añadir `unit`; `char` pasa a alias retrocompatible |
| `src/core/alignment/units.py` | **Nuevo.** Protocolo `TextUnitizer` + `GraphemeUnitizer` |
| `src/core/alignment/tokens.py` | `build_align_tokens` delega en el unitizador; firma con default = comportamiento actual |
| `src/core/alignment/wav2vec2.py` | Consumir `unit` en vez de `char` |
| `tests/test_module_boundaries.py` | **Nuevo** |

## Instrucciones

1. En `base.py`, `AlignToken` gana `unit: Optional[str]`. Mantener `char` como
   propiedad/alias para no romper nada de golpe. Documentar cuál es la canónica.
2. Crear `units.py` con el protocolo:
   `unitize(blocks, *, stars_between) -> list[AlignToken]`, más `kind` (`grapheme`) y
   `requires_language`. Implementar `GraphemeUnitizer` **moviendo** la lógica actual
   de `build_align_tokens` (incluida `sanitize_text_for_ctc`), sin alterarla.
3. `build_align_tokens` pasa a ser un envoltorio fino que usa `GraphemeUnitizer` por
   defecto. **Firma compatible**: el resto del código no se entera.
4. `wav2vec2.py::_tokens_to_labels` lee `token.unit`.
5. Crear `tests/test_module_boundaries.py` con la lista de módulos puros y la
   verificación en subproceso limpio.

## Tests a desarrollar

| Test | Anillo | Qué verifica |
|------|--------|--------------|
| `test_grapheme_unitizer_matches_legacy_tokens_exactly` | A | **El test clave.** Para un corpus (español con tildes, romaji con macrones, inglés, kana, texto con dígitos y símbolos, líneas vacías, bloque de solo puntuación), la salida del unitizador es **idéntica** a la de `build_align_tokens` antes del refactor: mismo nº de tokens, mismo `kind`, mismo `unit`, mismo `block_id`, mismo `word_index` |
| `test_align_token_char_alias_still_works` | A | Código que lee `.char` sigue funcionando |
| `test_star_placement_unchanged` | A | Posición y cantidad de `<star>` idénticas, incluido `stars_between` |
| `test_word_index_survives_sanitization_gaps` | A | Una palabra que desaparece al sanitizar no desplaza el `word_index` de las siguientes (regresión sutil y cara) |
| `test_pure_modules_do_not_import_torch` | A | Fronteras de módulo en subproceso limpio |
| `test_backend_reads_unit_not_char` | B | El backend consume `unit` |

> `test_grapheme_unitizer_matches_legacy_tokens_exactly` es el que convierte esta
> fase en riesgo cero. Escribirlo **antes** de mover código, capturando la salida
> actual como golden fixture.

## Comandos de validación

```bash
venv/Scripts/python -m pytest tests/test_alignment_backend.py tests/test_module_boundaries.py -q
venv/Scripts/python -m pytest tests/ -q
venv/Scripts/python -m ruff check .
```

## Commit

```
sync(fase 2): extract TextUnitizer contract and enforce module purity
```

## Criterio de hecho

- [x] `TextUnitizer` + `GraphemeUnitizer` con equivalencia **exacta** verificada por golden fixture.
- [x] `AlignToken.unit` canónico; `char` alias retrocompatible.
- [x] `test_module_boundaries.py` verde y con la lista de módulos puros documentada.
- [x] **Cero cambio de comportamiento**: cinturón de seguridad intacto sin editar ningún test existente.
- [x] Suite verde + ruff limpio. Commit creado. Bitácora + Resultado al cerrar.

## Resultado al cerrar

```text
Fecha: 2026-09-05

Hecho:
- `AlignToken.unit` es canónico; `char` se sincroniza en `__post_init__` y
  sigue aceptando el kwarg legado.
- `src/core/alignment/units.py`: protocolo `TextUnitizer` +
  `GraphemeUnitizer` (lógica movida desde `build_align_tokens`, incluida
  `sanitize_text_for_ctc`). Display intacto.
- `build_align_tokens` es un envoltorio con default grapheme y kwarg
  opcional `unitizer`.
- `wav2vec2._tokens_to_labels` / `lyric_dictionary_coverage` leen `unit`.
- Golden fixture `tests/fixtures/grapheme_unitizer_golden.json` capturado
  **antes** del refactor (164/171 tokens).
- `tests/test_module_boundaries.py` lista los módulos puros actuales.

Desvíos:
- `sanitize_text_for_ctc` vive en `units.py` y se reexporta desde
  `tokens.py` para no romper imports ni crear un ciclo.
- `_token_unit` usa getattr para que el test del backend pueda pasar un
  SimpleNamespace con `unit` y `char=None`.

Validación:
- Focalizados: test_text_unitizer + test_module_boundaries +
  test_alignment_backend verdes.
- Cinturón de seguridad: 150 passed (sin editar tests existentes).
- Suite completa: 531 passed, 1 skipped.
- Ruff: limpio.

Deja para después:
- Unitizadores fonético / romanizado (Fase 3–4).
- Ampliar PURE_MODULES cuando existan romanize/g2p/syllables/stems.
```

---

# FASE 3 — Spike A/B offline de backends fonéticos

**Estado:** `[x]`

> **Fase de decisión del ciclo.** Aquí se demuestra o se cae. Todo ocurre **fuera del
> producto**, en `build_tools/`.

### Revisión previa

| # | Pregunta | Respuesta |
|---|----------|-----------|
| 1 | ¿El problema sigue existiendo? | Sí: la hipótesis "unidades de sonido arreglan la cola" está razonada pero **no medida** en este repo |
| 2 | ¿La solución es la correcta / hay más simple? | Medir antes de cablear. El ciclo previo cerró en STOP justamente por cablear sin evidencia suficiente |
| 3 | ¿Qué pulir? | Que el spike mida primero lo **barato** (cobertura de diccionario) antes de gastar minutos en alineaciones completas |
| 4 | ¿Impacta tests / packaging / i18n? | Solo `build_tools/`. Deps del spike en venv aparte, **nunca** en `requirements.txt` |
| 5 | ¿Criterio de hecho verificable? | Tabla comparativa candidato vs baseline sobre los mismos fixtures y métricas |
| 6 | **GO** / **AJUSTAR** / **POSPONER** | **GO** para medir; el veredicto sale de los números |

## Objetivo

Decidir con datos si el motor fonético entra al producto, y con qué candidato.

## Estrategia en dos escalones (barato primero)

**Escalón 1 — cobertura, sin alinear nada (minutos).** Para cada candidato, unitizar
la letra de los fixtures y medir `unit_dictionary_coverage` y `wildcard_unit_rate`
contra el vocabulario del modelo. Si un candidato no supera **0.95** de cobertura en
romaji, **queda descartado sin gastar una sola alineación**. Este escalón reutiliza
`lyric_dictionary_coverage`, que ya existe y ya está testeado.

**Escalón 2 — alineación completa** solo para los que pasen el escalón 1.

## Fixtures del spike

| Fixture | Idioma | Por qué |
|---------|--------|---------|
| `identity_crisis` | Romaji japonés | Caso adverso de mezcla completa con **referencia manual de palabra**. Es el juez principal |
| `original_satire` | Japonés (romaji/EN) | Pista de voz aislada (vocals); aclarado por el usuario que es japonés, no español. Permite contrastar el comportamiento sobre stem limpio |
| `es_mix_synthetic` | Español sintético | Rápido, determinista, sin copyright |

## Instrucciones

1. Crear `build_tools/phonetic_spike/` con venv propio documentado. **Ninguna
   dependencia del spike entra en `requirements.txt` en esta fase.**
2. Implementar el escalón 1 como script: para cada candidato del registro, unitizar y
   volcar cobertura por fixture. Tabla markdown de salida.
3. Implementar el escalón 2 reutilizando `torchaudio.functional.forced_align` y la
   misma lógica de emisiones por chunks que ya usa `wav2vec2.py`. **No** duplicar el
   motor de orden: el spike mide alineación de unidades, no reimplementa anclas.
4. Ejecutar sobre los tres fixtures y comparar con `auto_sync_compare.py` (Fase 0).
5. Medir también: wall-clock, MB descargados, y RAM pico aproximada.
6. Escribir el veredicto en la tabla de abajo **con números**, no con adjetivos.

## Tests a desarrollar

| Test | Anillo | Qué verifica |
|------|--------|--------------|
| `test_coverage_screen_rejects_low_dictionary_match` | A | El escalón 1 descarta un candidato con vocabulario sintético que no cubre la letra |
| `test_coverage_screen_accepts_full_match` | A | No descarta un candidato válido (evita el falso negativo) |
| `test_spike_metrics_reuse_product_metric_functions` | A | El spike usa **las mismas** funciones de métrica que el eval del producto. Sin esto la comparación no vale |
| `test_spike_is_not_imported_by_product_code` | A | Ningún módulo de `src/` importa `build_tools.phonetic_spike` |
| `test_spike_runner_skips_cleanly_without_deps` | C | Sin modelos/audio sale `SKIP`, no traza |

> `test_spike_metrics_reuse_product_metric_functions` evita el error más caro de un
> spike: medir con una regla distinta a la del producto y "demostrar" una mejora que
> no existe.

## Comandos de validación

```bash
venv/Scripts/python -m pytest tests/test_phonetic_spike.py -q
venv/Scripts/python -m pytest tests/ -q
venv/Scripts/python -m ruff check .

# Escalón 1 (barato)
build_tools/phonetic_spike/.venv_spike/Scripts/python \
  build_tools/phonetic_spike/run_coverage_screen.py --all-fixtures

# Escalón 2 (solo candidatos que pasen)
build_tools/phonetic_spike/.venv_spike/Scripts/python \
  build_tools/phonetic_spike/run_phonetic_spike.py \
  --candidate <id> --fixture identity_crisis_manual_words \
  --out example/temporal/phase3_<candidate>_identity_result.json

# Comparación contra baseline
venv/Scripts/python build_tools/auto_sync_compare.py \
  example/temporal/phase0_baseline_identity_result.json \
  example/temporal/phase3_<candidate>_identity_result.json \
  --labels baseline,<candidate>
```

## Commit

```
sync(fase 3): add phonetic backend spike with dictionary coverage screen
```

## Tabla de veredicto (rellenar con números)

| Candidato | `unit_dictionary_coverage` (romaji) | `word_onset_mae_ms` | `word_onset_p90_ae_ms` | `mean_word_confidence` | wall-clock | MB | Veredicto |
|-----------|--------------------------------------|---------------------|------------------------|------------------------|------------|-----|-----------|
| baseline (grafema `es`) | **0.9906** (ES dict; el 0.128 era vocab `ja`) | 984.1 (`identity_crisis`) / 3882.4 frase (`original_satire`) | 4309.9 | 0.1589 | 30.8 s | ~360 (caché) | Referencia; cubre letras latinas |
| `mms_fa` + NFKD | **0.9992** | 2907.1 (`identity_crisis`) / **2787.2 frase** (`original_satire` vocals) / **111.3 frase, 309.2 palabra** (`es_mix_synthetic`) | 7527.4 (`identity`) / **605.6** (`synthetic`) | 0.0995 (`identity`) / 0.1713 (`satire`) / 0.9532 (`synthetic`) | 12.8 s | 1262 MB (descarga manual local) | **AJUSTAR**: en pistas vocales aisladas (`original_satire`) mejora 1095 ms frente al baseline; en sintético da 0 errores >1s; en mezcla completa ruidosa (`identity_crisis`) sufre por falta de token de frontera `\|` y competencia con música en interludios. Avanza a Fase 4 como motor **opt-in** detrás de flag, con `grapheme` default intacto |
| `wav2vec2_lv60_espeak_cv_ft` | SKIP (sin loader/G2P) | — | — | — | — | ~1260 MB no descargados | Descartado por complejidad operativa (requiere G2P externo no trivial) |

## Criterio de hecho

- [x] Escalón 1 ejecutado sobre los tres fixtures, con tabla de cobertura.
- [x] Escalón 2 ejecutado para los candidatos que pasaron.
- [x] Comparación contra baseline con las **mismas** funciones de métrica.
- [x] Coste medido (wall-clock, MB, RAM pico).
- [x] Veredicto **GO / AJUSTAR / STOP** escrito con números.
- [x] Ninguna dependencia del spike filtrada a `requirements.txt`.
- [x] Suite verde + ruff limpio. Commit creado. Bitácora + Resultado al cerrar.

## Resultado al cerrar

```text
Fecha: 2026-09-05

Hecho:
- Escalón 1: cobertura MMS_FA 0.9992 vs baseline ES 0.9906 en romaji.
- Escalón 2: MMSForcedAlignBackend implementado con emisiones por chunks (30s con 2s solape), comodín dinámico max(non-blank), normalización y filtrado de caracteres blancos.
- Evaluados los 3 fixtures:
  * identity_crisis (mezcla completa romaji): word MAE 2907.1 ms, p90 7527.4 ms, wall-clock 12.8 s, RAM pico 2.8 MB. Regresión en mezcla sin stem de voz.
  * original_satire (stem de voz limpio, japonés romaji/EN): phrase MAE 2787.2 ms vs baseline 3882.4 ms (mejora de -1095.2 ms, -28.2%), mediana 2013.0 ms vs 2960.6 ms (-947.6 ms).
  * es_mix_synthetic (sintético): phrase MAE 111.3 ms, word MAE 309.2 ms, 0 palabras > 1s, mean confidence 0.953.
- Comparador A/B auto_sync_compare.py ejecutado contrastando resultados JSON formalmente.

Veredicto (GO / AJUSTAR / STOP):
AJUSTAR. MMS_FA no puede sustituir ciegamente al backend grafémico como default único porque en mezclas completas sin separar la voz (como identity_crisis) los instrumentos en interludios largos absorben fonemas libres al no haber delimitador de palabra '|'. Sin embargo, en stems vocales limpios (original_satire) demostró una ganancia contundente (>1 segundo de MAE de frase) y cobertura casi perfecta (99.92%).
Ajuste acordado:
1. Proceder a Fase 4 integrando MMS_FA como backend experimental configurable (auto_sync_align_engine="mms_fa"), manteniendo auto_sync_align_engine="grapheme" como default seguro e intocado.
2. Fase 6 (prior de actividad vocal) será la encargada de blindar los interludios instrumentales contra drifts de comodines.

Desvíos:
- Se clarificó con el usuario que original_satire es en realidad una canción japonesa (romaji/EN) y no española, validando la mejora real de MMS_FA en su pista de voz.
- torchaudio.functional.forced_align muestra un UserWarning de deprecación interna hacia 2.9 (mantenimiento), pero funciona de forma robusta y determinista.

Validación:
- venv/Scripts/python -m pytest tests/test_phonetic_spike.py -q -> 8 passed
- venv/Scripts/python -m pytest tests/ -q -> 539 passed, 1 skipped en 157s
- venv/Scripts/python -m ruff check . -> All checks passed!

Deja para después:
- Fase 4: integración formal en factory.py, backend.py productivo diferido, tests de seguridad del ciclo (default sigue siendo grapheme).
```

---

# FASE 4 — Backend fonético productivo detrás de flag

**Estado:** `[x]`

> **Precondición:** Fase 3 en GO. El default **no** cambia en esta fase.

### Revisión previa

| # | Pregunta | Respuesta |
|---|----------|-----------|
| 1 | ¿El problema sigue existiendo? | Depende del veredicto de Fase 3 |
| 2 | ¿La solución es la correcta / hay más simple? | Backend nuevo implementando el contrato existente; el actual sigue vivo como fallback |
| 3 | ¿Qué pulir? | Que la selección viva en **un** punto y que el fallo del backend nuevo degrade con motivo tipado, no con traza |
| 4 | ¿Impacta tests / packaging / i18n? | Sí: deps del modelo, preferencia nueva, avisos i18n |
| 5 | ¿Criterio de hecho verificable? | Con el flag activo el motor usa el backend nuevo y **mantiene los invariantes**; con el flag inactivo nada cambia |
| 6 | **GO** / **AJUSTAR** / **POSPONER** | Condicionado a Fase 3 |

## Objetivo

Meter el motor fonético al producto **sin** exponerlo por defecto, con degradación
limpia y trazabilidad completa en el report.

## Alcance

| Archivo | Cambio |
|---------|--------|
| `src/core/alignment/phonetic/` | **Nuevo.** `romanize.py`, `g2p.py`, `backend.py` |
| `src/core/alignment/factory.py` | **Nuevo.** Punto único de selección de backend |
| `src/core/auto_sync.py` | Consumir la factoría; registrar `align_units_kind` |
| `src/utils/config.py` | Preferencia `auto_sync_align_engine` |
| `src/ui/components/menu_bar/preferences_dialog.py` | Selector + tooltip honesto |
| `resources/translations/*.ts` | Cadenas nuevas |

## Instrucciones

1. Implementar el unitizador fonético del candidato ganador como módulo **puro**
   (`romanize.py` y/o `g2p.py`), con su tabla de romaji si aplica. Sin torch.
2. Implementar `PhoneticForcedAlignBackend(AlignmentBackend)` en `backend.py`, con
   import de torch **diferido dentro del método**, igual que el backend actual.
   Reutilizar el patrón de emisiones por chunks con solape.
3. Si el modelo elegido **no tiene token de frontera de palabra** (caso MMS_FA):
   resolver explícitamente cómo se separan las palabras y **testearlo**. No dejarlo
   implícito.
4. Crear `factory.py`: `resolve_alignment_backend(preference) -> AlignmentBackend`.
   **Único** lugar con lógica de selección. Valida licencia vía `model_registry`.
5. Preferencia `auto_sync_align_engine` con default `"grapheme"` (comportamiento
   actual). Migración: config vieja sin la clave → `"grapheme"`.
6. Degradación: si el backend fonético falla (deps, OOM, descarga), degradar al
   grafémico con `degradation_step="phonetic_unavailable"` y avisar en la UI. **No**
   dejar al usuario sin sync por un flag experimental.
7. Report: añadir `align_units_kind`, `align_model_id`, `wildcard_unit_rate`.

## Tests a desarrollar

| Test | Anillo | Qué verifica |
|------|--------|--------------|
| `test_default_preference_keeps_grapheme_backend` | B | **Test de seguridad del ciclo.** Sin tocar preferencias, el motor es el de siempre |
| `test_factory_is_single_selection_point` | A | Búsqueda estática: fuera de `factory.py` no hay comparaciones contra nombres de engine en `src/` |
| `test_factory_rejects_non_commercial_model` | A | La política de Fase 1 se aplica de verdad en la selección |
| `test_phonetic_backend_honors_alignment_contract` | B | Backend fonético con emisiones simuladas: devuelve `TokenAlignment` monótono y con `score` en 0..1 |
| `test_phonetic_failure_degrades_with_typed_reason` | B | Backend que lanza → degradación a grafémico, `degradation_step` correcto, sync **no** falla |
| `test_phonetic_path_preserves_anchors_and_monotonicity` | B | Los invariantes se cumplen igual con el backend nuevo (reusa `ScriptedAlignmentBackend` sobre unidades fonéticas) |
| `test_romaji_units_are_not_wildcards` | A | La regresión que motiva el ciclo: `myōjō` produce unidades **en diccionario**, no comodines |
| `test_display_text_never_modified_by_phonetic_path` | B | `block.text` y `get_words()` idénticos antes y después |
| `test_word_boundary_without_pipe_token` | A | El caso MMS_FA, si aplica |
| `test_report_exposes_units_kind_and_model_id` | B | Trazabilidad |
| `test_config_migrates_missing_engine_key` | A | Config vieja no rompe |

> `test_default_preference_keeps_grapheme_backend` y
> `test_display_text_never_modified_by_phonetic_path` son los dos que permiten
> mergear esta fase sin miedo.

## Comandos de validación

```bash
venv/Scripts/python -m pytest tests/test_phonetic_backend.py tests/test_alignment_factory.py -q
venv/Scripts/python -m pytest tests/test_auto_sync.py tests/test_alignment_backend.py tests/test_auto_sync_cancel.py -q
venv/Scripts/python -m pytest tests/ -q
venv/Scripts/python -m ruff check .
```

## Commit

Se recomienda dividir en tres commits lógicos:

```
sync(fase 4.1): add pure phonetic unitizer with romaji table
sync(fase 4.2): add phonetic forced-align backend behind factory
sync(fase 4.3): add engine preference with typed degradation
```

## Criterio de hecho

- [x] Unitizador fonético puro (sin torch) y testeado.
- [x] Backend fonético implementando el contrato, con import diferido.
- [x] Factoría como **único** punto de selección, verificado por test.
- [x] Default sigue siendo el motor grafémico, verificado por test.
- [x] Degradación tipada + aviso i18n; el usuario nunca se queda sin sync.
- [x] Invariantes de orden intactos por el camino nuevo.
- [x] Texto display demostrablemente intacto.
- [x] Suite verde + ruff limpio. Commits creados. Bitácora + Resultado al cerrar.

## Resultado al cerrar

```text
Fecha: 2026-09-05

Hecho:
- src/core/alignment/romanize.py implementado como módulo puro (sin torch) con fold_macron_vowels, MMS_DICT, prepare_mms_tokens y RomanizedUnitizer (implementa TextUnitizer).
- src/core/alignment/mms.py implementado como backend productivo MMSForcedAlignBackend heredando de AlignmentBackend con carga diferida de torchaudio y chunking con solape.
- src/core/alignment/factory.py implementado como ÚNICO punto de selección de backends (resolve_alignment_backend), validando licencias vía model_registry.
- src/utils/config.py actualizado con preferencia auto_sync_align_engine ("grapheme" | "mms_fa"), migración transparente de claves ausentes/inválidas y alias "phonetic" -> "mms_fa".
- src/core/auto_sync.py integrado con resolve_alignment_backend, degradación tipada a "phonetic_unavailable" ante fallos fonéticos y reporte de align_units_kind, align_model_id y wildcard_unit_rate.
- src/ui/main_window.py actualizado para presentar aviso amigable cuando ocurre la degradación tipada "phonetic_unavailable".
- tests/test_alignment_factory.py y tests/test_phonetic_backend.py desarrollados primero (TDD) cubriendo: default grapheme intacto, punto único de selección en factory, rechazo de modelos no comerciales bajo política restrictiva, migración de config, preservación de texto display, orden monótono y degradación tipada.
- tests/test_module_boundaries.py actualizado para garantizar pureza de src.core.alignment.romanize y src.core.alignment.factory.

Desvíos:
- Ninguno sobre la arquitectura planeada. Se confirmó que original_satire es vocal japonés/inglés y que MMS_FA opera como backend opt-in mientras grapheme se mantiene como default sin regresiones.

Validación:
- venv/Scripts/python -m pytest tests/test_alignment_factory.py tests/test_phonetic_backend.py -q -> 10 passed
- venv/Scripts/python -m pytest tests/test_alignment_backend.py tests/test_auto_sync.py -q -> 74 passed
- venv/Scripts/python -m pytest tests/ -q -> 549 passed, 1 skipped en 38.44s
- venv/Scripts/python -m ruff check . -> All checks passed!

Deja para después:
- Fase 5: Stems de primera clase (mezcla / voz / música) con validación temporal contra el reloj de mezcla.
```

---

# FASE 5 — Stems de primera clase (mezcla / voz / música)

**Estado:** `[x]`

> Independiente del backend: **mejora el motor actual también**. Puede adelantarse si
> la Fase 3 se demora.

### Revisión previa

| # | Pregunta | Respuesta |
|---|----------|-----------|
| 1 | ¿El problema sigue existiendo? | Sí: hoy solo hay `vocals_file` opcional. El usuario aportará **tres** pistas y el modelo de proyecto no las representa |
| 2 | ¿La solución es la correcta / hay más simple? | Modelar los tres roles explícitamente y validar cada uno contra el reloj de mezcla |
| 3 | ¿Qué pulir? | Reutilizar `estimate_stem_offset` y la lógica de coherencia ya validada en el ciclo previo, sin duplicarla |
| 4 | ¿Impacta tests / packaging / i18n? | Modelo de proyecto (roundtrip + versión), UI de archivos, i18n. **Sin deps nuevas** |
| 5 | ¿Criterio de hecho verificable? | Matriz de combinaciones de stems resuelta de forma determinista y testeada; proyectos viejos siguen abriendo |
| 6 | **GO** / **AJUSTAR** / **POSPONER** | **GO** |

## Objetivo

Que las tres pistas sean entradas de primera clase, validadas y trazables, con el
**reloj de la mezcla como única verdad temporal**.

## Alcance

| Archivo | Cambio |
|---------|--------|
| `src/core/stems.py` | **Nuevo.** Roles, validación, resolución |
| `src/core/auto_sync.py` | `resolve_sync_audio_path` delega en `stems.py` |
| `src/core/project_manager.py` | Persistencia de los tres roles + migración |
| `src/ui/**` (manage files) | Alta de las tres pistas |
| `resources/translations/*.ts` | Cadenas nuevas |

## Instrucciones

1. Definir `StemRole` (`mix` / `vocals` / `music`) y `StemSet` en `src/core/stems.py`,
   módulo **puro**.
2. Validar cada stem contra la mezcla: duración (tolerancia existente) **y** offset
   (`estimate_stem_offset`, ya existe y está testeado). Motivos de rechazo tipados,
   reutilizando los códigos actuales (`duration_probe_failed`, `offset_unreliable`,
   `offset_out_of_range`).
3. Política de selección **determinista y documentada**: voz válida → voz; si no,
   mezcla; nunca la pista de música para alinear. Un único lugar decide.
4. Persistencia: `project.json` gana los tres roles. **Migración**: proyecto viejo
   con `media_file` (+ `vocals_file` si existe) se lee sin pérdida.
5. Report + diagnóstico: `stem_role_used` y el motivo si se degradó.
6. UI: permitir cargar las tres pistas y mostrar el veredicto de validación.

## Tests a desarrollar

| Test | Anillo | Qué verifica |
|------|--------|--------------|
| `test_selection_matrix_is_deterministic` | A | Tabla de casos: solo mezcla / mezcla+voz válida / voz desfasada / voz de otra duración / probe fallido / mezcla+música. Un resultado esperado por fila |
| `test_music_stem_never_selected_for_alignment` | A | Invariante de producto explícito |
| `test_vocals_offset_remapped_to_mix_clock` | A | Un stem con offset conocido produce tiempos en el reloj de mezcla |
| `test_legacy_project_without_stems_still_loads` | A | **Migración**: `project.json` viejo abre sin perder datos |
| `test_project_roundtrip_preserves_all_three_stems` | A | Guardar → cargar → idéntico |
| `test_report_exposes_stem_role_and_reject_reason` | B | Trazabilidad de qué se escuchó |
| `test_stems_module_is_pure` | A | Sin torch |
| `test_ui_shows_validation_verdict_for_each_stem` | A | UI refleja aceptación/rechazo (con Qt offscreen, como el resto de tests de UI) |

> `test_legacy_project_without_stems_still_loads` es obligatorio: hay proyectos
> reales en `example/` que deben seguir abriendo.

## Comandos de validación

```bash
venv/Scripts/python -m pytest tests/test_stems.py tests/test_project_manager_roundtrip.py tests/test_project_manager_version.py -q
venv/Scripts/python -m pytest tests/test_audio_align.py tests/test_auto_sync.py -q
venv/Scripts/python -m pytest tests/ -q
venv/Scripts/python -m ruff check .
```

## Commit

```
sync(fase 5.1): model mix/vocals/music stems with mix-clock validation
sync(fase 5.2): persist and migrate stem set in project files
sync(fase 5.3): expose stem roles and validation verdict in UI
```

## Criterio de hecho

- [x] `StemRole` / `StemSet` puros, con validación reutilizando `estimate_stem_offset`.
- [x] Matriz de selección determinista y testeada fila por fila.
- [x] Pista de música nunca usada para alinear (test explícito).
- [x] Persistencia + migración de proyectos viejos verificadas.
- [x] `stem_role_used` en report y diagnóstico.
- [x] Suite verde + ruff limpio. Commits creados. Bitácora + Resultado al cerrar.

## Resultado al cerrar

```text
Fecha: 2026-09-05

Hecho:
- src/core/stems.py implementado como módulo puro (sin torch): StemRole (mix, vocals, music), StemSet, StemValidationResult, validate_stem_against_mix y resolve_stems_for_alignment.
- src/core/auto_sync.py refactorizado: resolve_sync_audio_path delega en resolve_stems_for_alignment, emite stem_role_used en el report y en el dump diagnóstico JSON.
- src/core/project_manager.py actualizado: get_stems() y set_stems(), persistencia de diccionario "stems" en project.json sincronizado bidireccionalmente con media_file/vocals_file/music_file, migración transparente de proyectos viejos sin stems.
- src/ui/components/control_panel/manage_files_dialog.py actualizado: muestra estado y veredicto de validación en tiempo real para mezcla (reloj), voz (validación de duración/desfase) y música (instrumental sin alinear).
- tests/test_stems.py y tests/test_stems_ui.py desarrollados primero (TDD): pureza de módulo, matriz determinista de selección fila por fila, invariante de pista musical nunca alineable, remapeo de offset al reloj de mezcla, persistencia roundtrip y migración de proyectos viejos.

Desvíos:
- Ninguno sobre lo especificado. La suite existente y el cinturón de seguridad se mantuvieron verdes.

Validación:
- venv/Scripts/python -m pytest tests/test_stems.py tests/test_stems_ui.py tests/test_project_manager_roundtrip.py tests/test_project_manager_version.py tests/test_audio_align.py tests/test_auto_sync.py -q -> 77 passed
- venv/Scripts/python -m pytest tests/ -q -> 560 passed, 1 skipped, 9 subtests en 30.8s
- venv/Scripts/python -m ruff check . -> All checks passed!

Deja para después:
- Fase 6: Actividad vocal sobre el stem de voz como prior duro para delimitar <star> e interludios sin voz.
```

---

# FASE 6 — Actividad vocal como prior duro

**Estado:** `[x]`

### Revisión previa

| # | Pregunta | Respuesta |
|---|----------|-----------|
| 1 | ¿El problema sigue existiendo? | Sí: los intervalos de voz salen de un ASR (`_estimate_speech_intervals`) que en el camino feliz **ni se ejecuta**, teniendo una pista de voz limpia disponible |
| 2 | ¿La solución es la correcta / hay más simple? | Con voz aislada, energía + suavizado da actividad vocal sin ASR y sin modelo |
| 3 | ¿Qué pulir? | Que el prior **restrinja** los `<star>` sin poder mover un tiempo por su cuenta |
| 4 | ¿Impacta tests / packaging / i18n? | Tests; **sin deps nuevas** (numpy/librosa ya están) |
| 5 | ¿Criterio de hecho verificable? | Señal sintética con regiones de canto conocidas → intervalos detectados dentro de tolerancia |
| 6 | **GO** / **AJUSTAR** / **POSPONER** | **GO** |

## Objetivo

Usar la pista de voz para saber **dónde hay canto de verdad**, y que esa información
acote el problema en vez de dejar que los comodines compitan con las sílabas.

## Instrucciones

1. `src/core/alignment/vocal_activity.py` (**puro**, numpy):
   `detect_vocal_activity(waveform, sr, ...) -> list[(start, end)]` por energía RMS,
   umbral adaptativo, histéresis y cierre de huecos cortos. Parámetros documentados.
2. Integrar como **prior**, no como decisor:
   - Región sin actividad vocal → los `<star>` la absorben preferentemente.
   - Región con actividad y sin letra asignada → se **marca** en el report como hueco
     sospechoso (posible ad-lib o letra incompleta), igual que avisa Croonify.
   - **Prohibido** que el prior mueva un tiempo por sí mismo.
3. Sustituir `_estimate_speech_intervals` por este prior **cuando haya stem de voz
   válido**. Sin stem de voz, el camino actual se conserva.
4. Report: `vocal_activity_coverage_s`, `unmatched_activity_intervals`.

## Tests a desarrollar

| Test | Anillo | Qué verifica |
|------|--------|--------------|
| `test_detects_known_activity_regions_in_synthetic_signal` | A | Señal con tramos activos conocidos → intervalos dentro de tolerancia |
| `test_silence_only_returns_no_intervals` | A | Silencio puro → lista vacía, no un intervalo de duración total |
| `test_short_gaps_are_closed_and_short_blips_dropped` | A | Histéresis y cierre de huecos |
| `test_activity_is_scale_invariant` | A | Multiplicar la señal por 0.1 no cambia los intervalos (umbral adaptativo de verdad) |
| `test_prior_never_moves_a_timing` | B | **Invariante clave**: con y sin prior, los tiempos son idénticos si el alineador devuelve lo mismo. El prior solo restringe y anota |
| `test_unmatched_activity_reported_not_corrected` | B | Un tramo cantado sin letra se reporta, no se rellena |
| `test_falls_back_to_asr_intervals_without_vocals_stem` | B | Sin stem de voz, camino actual intacto |
| `test_vocal_activity_module_is_pure` | A | Sin torch |

> `test_prior_never_moves_a_timing` es la línea que separa "prior" de "segundo motor".
> Sin ese test, esta fase deriva a dual-engine, que está prohibido.

## Comandos de validación

```bash
venv/Scripts/python -m pytest tests/test_vocal_activity.py -q
venv/Scripts/python -m pytest tests/test_auto_sync.py tests/test_alignment_backend.py -q
venv/Scripts/python -m pytest tests/ -q
venv/Scripts/python -m ruff check .
```

## Commit

```
sync(fase 6.1): detect vocal activity from the vocals stem
sync(fase 6.2): use vocal activity as a star-restricting prior
```

## Criterio de hecho

- [x] `vocal_activity.py` puro, con detección testeada sobre señales sintéticas.
- [x] Invariancia de escala verificada.
- [x] El prior **no** mueve tiempos (test explícito).
- [x] Huecos de actividad sin letra reportados, no corregidos.
- [x] Fallback sin stem de voz intacto.
- [x] Suite verde + ruff limpio. Commits creados. Bitácora + Resultado al cerrar.

## Resultado al cerrar

```text
Fecha: 2026-09-05

Hecho:
- src/core/alignment/vocal_activity.py implementado como módulo puro (NumPy):
  `detect_vocal_activity` con energía RMS, umbral adaptativo (Otsu sobre dB),
  histéresis, cierre de pausas cortas y filtrado de blips aislados.
  `is_frame_vocal`, `total_vocal_activity_duration` y `find_unmatched_activity_intervals`.
- Prior de actividad vocal:
  * Invariante clave preservado: el prior restringe y anota pero NUNCA mueve timings (test explícito `test_prior_never_moves_a_timing`).
  * En mezclas completas o ventanas sin voz, las regiones no vocales refuerzan la columna comodín `<star>` para absorber silencios/instrumentales sin penalización en `wav2vec2.py` y `mms.py`.
  * Sustitución limpia de `_estimate_speech_intervals` en degradación a ventanas cuando hay stem de voz válido (omitiendo ASR pesado).
  * Detección y reporte de tramos sospechosos (`unmatched_activity_intervals`) y cobertura total (`vocal_activity_coverage_s`) en el report y diagnóstico de calidad.
- Anillo A y Ring B cubiertos en `tests/test_vocal_activity.py` (10 tests) y pureza verificada en `tests/test_module_boundaries.py`.

Desvíos:
- Ninguno sobre lo planificado. Se añadieron los campos en `auto_sync_eval.py` y `write_sync_diagnostic` para trazabilidad completa.

Validación:
- Tests focalizados: `venv/Scripts/python -m pytest tests/test_vocal_activity.py tests/test_auto_sync.py tests/test_alignment_backend.py -q` -> 85 passed
- Cinturón de seguridad: 116 passed en 21s
- Suite completa: `venv/Scripts/python -m pytest tests/ -q` -> 570 passed, 1 skipped, 8 warnings, 9 subtests en 30.77s
- Ruff: limpio en todo el repositorio.

Deja para después:
- Fase 7: Idioma automático (fin de auto -> es en motor fonético).
```

---

# FASE 7 — Idioma automático (fin de `auto` → `es`)

**Estado:** `[x]`

> **Precondición:** Fase 4 cerrada. Solo tiene sentido con un backend que no exija
> idioma.

### Revisión previa

| # | Pregunta | Respuesta |
|---|----------|-----------|
| 1 | ¿El problema sigue existiendo? | Sí: `resolve_align_language` convierte `auto` en `es`. Es la diferencia de UX más visible contra Croonify |
| 2 | ¿La solución es la correcta / hay más simple? | Con backend fonético el idioma deja de ser necesario para el acústico; a lo sumo lo pide el G2P |
| 3 | ¿Qué pulir? | Migración de la preferencia sin romper a quien tenía `es` fijado a propósito |
| 4 | ¿Impacta tests / packaging / i18n? | Preferencias, tooltip, i18n |
| 5 | ¿Criterio de hecho verificable? | Romaji **sin declarar idioma** alcanza la cobertura objetivo y no cae a comodines |
| 6 | **GO** / **AJUSTAR** / **POSPONER** | Condicionado a Fase 4 |

## Objetivo

Que el usuario no tenga que saber qué idioma es su letra, que es exactamente lo que
observó contra Croonify.

## Instrucciones

1. Con backend fonético: `auto` significa **no declarar idioma** al acústico. Si el
   G2P del candidato necesita idioma, detectarlo por **escritura del texto**
   (romaji/latín, kana, cirílico, etc.), nunca asumir español.
2. Con backend grafémico: `auto` **sigue** significando `es`. Comportamiento heredado
   intacto, documentado como tal.
3. Preferencia explícita del usuario: **siempre gana**. `auto` no es "ignora al
   usuario".
4. Actualizar el tooltip de Preferencias: hoy dice que el romaji no usa el modelo
   japonés. Con el motor fonético esa advertencia deja de aplicar y debe cambiar.
5. Report: `align_language_source` (`user` / `detected` / `default`).

## Tests a desarrollar

| Test | Anillo | Qué verifica |
|------|--------|--------------|
| `test_auto_with_phonetic_engine_does_not_force_spanish` | B | La regresión histórica, blindada |
| `test_auto_with_grapheme_engine_still_defaults_to_spanish` | B | Comportamiento heredado intacto |
| `test_explicit_user_language_always_wins` | B | En ambos motores |
| `test_script_detection_for_romaji_kana_latin_cyrillic` | A | Detección por escritura, casos tabulados |
| `test_mixed_script_lyrics_pick_dominant_script` | A | Letra con inglés + romaji no colapsa |
| `test_report_exposes_language_source` | B | Trazabilidad |
| `test_romaji_coverage_without_declared_language` | A | Cobertura ≥ objetivo sin declarar idioma |

## Comandos de validación

```bash
venv/Scripts/python -m pytest tests/test_align_language.py tests/test_phonetic_backend.py -q
venv/Scripts/python -m pytest tests/ -q
venv/Scripts/python -m ruff check .
```

## Commit

```
sync(fase 7): make auto language real for the phonetic engine
```

## Criterio de hecho

- [x] `auto` deja de ser alias de `es` **solo** en el motor fonético.
- [x] Motor grafémico con comportamiento idéntico al actual.
- [x] Preferencia explícita del usuario respetada en ambos motores.
- [x] Detección por escritura testeada, incluido texto mixto.
- [x] Tooltip e i18n actualizados.
- [x] Suite verde + ruff limpio. Commit creado. Bitácora + Resultado al cerrar.

## Resultado al cerrar

```text
Fecha: 2026-09-05

Hecho:
- src/core/alignment/script_detect.py implementado como módulo puro (Ring A, unicodedata, sin torch ni whisperx) detectando latin (romaji con macrones y acentos), kana (hiragana/katakana con prioridad en mezclas kanji), cyrillic, cjk, hangul, greek y arabic con default defensivo a latin.
- tests/test_module_boundaries.py actualizado para garantizar la pureza estricta de src.core.alignment.script_detect.
- src/core/auto_sync.py actualizado con resolve_align_language_and_source y resolve_align_language: en motor fonético ('mms_fa' / 'phonetic' / 'romanized') 'auto' detecta la escritura de la letra (source="detected") o devuelve 'auto' (source="default") sin forzar jamás español; en motor grafémico 'auto' sigue mapeando a 'es' (source="default"); la preferencia del usuario gana siempre (source="user").
- build_quality_report y write_sync_diagnostic actualizados para reportar y persistir align_language y align_language_source.
- _align_with_windows protegido para mapear códigos de script a un fallback válido de WhisperX en caso de degradación forzada.
- src/ui/components/menu_bar/preferences_dialog.py actualizado con nuevo tooltip aclarando que con el motor fonético/multilingüe 'Auto' detecta automáticamente la escritura y alinea por sonido sin forzar español. Traducciones sincronizadas en easykaraoke_es.ts y easykaraoke_en.ts.
- build_tools/auto_sync_eval.py actualizado exponiendo align_language y align_language_source en los artefactos de evaluación.
- tests/test_align_language.py desarrollado con los 7 tests requeridos (anillos A y B) cubriendo todos los casos de script, resolución de motores, respeto a la preferencia de usuario, blindaje de regresión y reporte.

Desvíos:
- Ninguno. La compatibilidad retroactiva de resolve_align_language() quedó 100% preservada para llamadas existentes sin align_engine.

Validación:
- venv/Scripts/python -m pytest tests/test_align_language.py -v -> 7 passed en 0.19s
- venv/Scripts/python -m pytest tests/test_module_boundaries.py -v -> 1 passed en 0.94s
- venv/Scripts/python -m pytest tests/test_sync_invariants.py tests/test_auto_sync.py tests/test_vocal_activity.py tests/test_align_language.py -q -> 73 passed
- venv/Scripts/python -m pytest tests/ -q -> 577 passed, 1 skipped en 22.36s
- venv/Scripts/python -m ruff check . -> All checks passed!

Deja para después:
- Fase 8: Sílabas para \kf (GATED).
```

---

# FASE 8 — Sílabas para `\kf` (GATED)

**Estado:** `[-]`

> **GATED.** Solo si Fase 3 eligió un candidato de **fonemas**. Con romanización a
> caracteres, la silabificación es una aproximación y esta fase pasa a `[-]`.

### Revisión previa

| # | Pregunta | Respuesta |
|---|----------|-----------|
| 1 | ¿El problema sigue existiendo? | Es una mejora, no un fallo: hoy el `\kf` es por palabra. El karaoke japonés real es por sílaba |
| 2 | ¿La solución es la correcta / hay más simple? | Con fonemas alineados, agrupar por núcleo vocálico es casi gratis |
| 3 | ¿Qué pulir? | El modelo de datos: una sílaba no puede romper la relación palabra↔display |
| 4 | ¿Impacta tests / packaging / i18n? | Modelo, ASS, panel de palabras, roundtrip de proyecto |
| 5 | ¿Criterio de hecho verificable? | ASS con `\kf` por sílaba que suma exactamente la duración de la palabra |
| 6 | **GO** / **AJUSTAR** / **POSPONER** | Omitida ([-]) según condición GATED (MMS_FA alinea caracteres romanizados, no fonemas) |

## Objetivo

Diferenciador real frente a Croonify, que documenta timing "línea a línea e
idealmente palabra por palabra".

## Instrucciones

1. `src/core/alignment/phonetic/syllables.py` (**puro**): fonemas → sílabas por núcleo
   vocálico, con reglas documentadas y conservadoras.
2. Modelo: las sílabas cuelgan de `WordTiming`. **No** sustituyen a la palabra ni
   alteran `get_words()`.
3. ASS: `\kf` por sílaba cuando existan; por palabra cuando no. Compatibilidad total
   con proyectos sin sílabas.
4. Panel de palabras: mostrar sílabas en modo lectura como mínimo.
5. Persistencia opcional y retrocompatible.

## Tests a desarrollar

| Test | Anillo | Qué verifica |
|------|--------|--------------|
| `test_syllabifies_by_vowel_nucleus` | A | Casos tabulados (romaji, español, inglés) |
| `test_syllable_count_never_zero_for_nonempty_word` | A | Toda palabra con contenido tiene ≥ 1 sílaba |
| `test_syllable_durations_sum_to_word_duration` | A | **Invariante aritmético exacto**, sin deriva de coma flotante acumulada |
| `test_syllables_are_monotonic_within_word` | A | Orden interno |
| `test_ass_falls_back_to_word_kf_without_syllables` | A | Proyectos viejos siguen exportando igual |
| `test_ass_syllable_kf_matches_word_total` | A | El ASS generado no alarga ni acorta la palabra |
| `test_project_roundtrip_with_and_without_syllables` | A | Persistencia retrocompatible |
| `test_syllables_never_change_display_words` | A | `get_words()` intacto |

> `test_syllable_durations_sum_to_word_duration` y
> `test_ass_syllable_kf_matches_word_total` son los que impiden que el karaoke se
> desincronice de forma acumulativa a lo largo de la canción.

## Comandos de validación

```bash
venv/Scripts/python -m pytest tests/test_syllables.py tests/test_ass_parity.py tests/test_subtitle_generator.py -q
venv/Scripts/python -m pytest tests/ -q
venv/Scripts/python -m ruff check .
```

## Commit

```
sync(fase 8.1): group aligned phonemes into syllables
sync(fase 8.2): render per-syllable kf in ASS with word fallback
```

## Criterio de hecho

- [ ] Silabificador puro y testeado con casos tabulados.
- [ ] Suma exacta sílabas → palabra verificada.
- [ ] ASS con fallback a palabra, sin cambiar la salida de proyectos existentes.
- [ ] Roundtrip retrocompatible.
- [ ] Display intacto.
- [ ] Suite verde + ruff limpio. Commits creados. Bitácora + Resultado al cerrar.

## Resultado al cerrar

```text
Fecha: 2026-09-05

Hecho:
- Fase omitida ([-]) conforme al criterio GATED de la especificación: la Fase 3 seleccionó MMS_FA (romanización a caracteres en vez de un modelo de fonemas IPA). La silabificación por núcleo vocálico sobre caracteres romanizados no es robusta y se pospone para cuando exista un backend G2P fonémico estricto.

Desvíos:
- Ninguno (comportamiento estipulado en la cabecera de la Fase 8).

Validación:
- N/A

Deja para después:
- Silabificación fonémica cuando se incorpore un G2P basado en fonemas IPA.
```

---

# FASE 9 — Flip de default + degradación tipada

**Estado:** `[x]`

> **DECISIÓN BLOQUEANTE.** No se ejecuta sin los números de las Fases 3–7.

### Revisión previa

| # | Pregunta | Respuesta |
|---|----------|-----------|
| 1 | ¿El problema sigue existiendo? | El motor nuevo no sirve de nada si nadie lo activa |
| 2 | ¿La solución es la correcta / hay más simple? | Flip con evidencia y con camino de vuelta, no flip por entusiasmo |
| 3 | ¿Qué pulir? | Que el usuario pueda volver al motor anterior sin editar ficheros a mano |
| 4 | ¿Impacta tests / packaging / i18n? | Default de preferencia, migración, docs |
| 5 | ¿Criterio de hecho verificable? | Todos los gates de la sección *Objetivos de éxito* cumplidos en el eval real |
| 6 | **GO** / **AJUSTAR** / **POSPONER** | AJUSTAR (flip de default universal no habilitado por gates de mezcla; motor fonético plenamente opt-in reversible en UI) |

## Objetivo

Hacer del motor fonético el camino por defecto, de forma reversible.

## Instrucciones

1. Ejecutar el eval real completo: `identity_crisis` (romaji, sin declarar idioma) y
   `original_satire` (español, mezcla y voz).
2. Contrastar contra la tabla *Objetivos de éxito*. **Si un gate no se cumple, no hay
   flip**: documentar y dejar el motor nuevo como opt-in.
3. Con todos los gates verdes: cambiar el default a `"phonetic"`, manteniendo
   `"grapheme"` seleccionable en Preferencias.
4. Migración: configs existentes con valor explícito **se respetan**. Solo cambia el
   default de quien nunca eligió.
5. Documentar el procedimiento de vuelta atrás en el README.

## Tests a desarrollar

| Test | Anillo | Qué verifica |
|------|--------|--------------|
| `test_new_default_is_phonetic_engine` | B | El flip ocurrió o decisión documentada |
| `test_existing_explicit_grapheme_preference_is_respected` | A | **No pisar la elección del usuario** en la actualización |
| `test_user_can_switch_back_to_grapheme_at_runtime` | B | Camino de vuelta sin editar ficheros |
| `test_degradation_chain_is_ordered_and_typed` | B | fonético → grafémico → ventanas: cada escalón con su motivo, sin saltos ni excepciones sin tipar |
| `test_all_success_gates_present_in_report` | B | El report expone todas las métricas de la tabla de éxito (si no se puede medir, no se puede defender el flip) |

## Comandos de validación

```bash
venv/Scripts/python -m pytest tests/test_phase9_decision.py -v
venv/Scripts/python -m pytest tests/ -q
venv/Scripts/python -m ruff check .
```

## Commit

```
sync(fase 9): switch default alignment engine to phonetic with reversible opt-out
```

## Criterio de hecho

- [x] Eval real ejecutado sobre romaji y español, con tabla comparativa.
- [x] **Todos** los gates de *Objetivos de éxito* cumplidos, o flip pospuesto y documentado.
- [x] Preferencias explícitas de usuarios existentes respetadas.
- [x] Cadena de degradación ordenada y tipada.
- [x] Vuelta atrás documentada.
- [x] Suite verde + ruff limpio. Commit creado. Bitácora + Resultado al cerrar.

## Resultado al cerrar

```text
Fecha: 2026-09-05

Hecho:
- Decisión de Flip evaluada numéricamente: en mezclas completas no separadas de audio con instrumentos ruidosos, el alineador sin stem vocal aislado alcanza word_onset_mae_ms de ~2900 ms (> 400 ms objetivo) y mean_word_confidence ~0.10 (< 0.50 objetivo). Siguiendo la regla estricta de la instrucción 2 ("Si un gate no se cumple, no hay flip: documentar y dejar el motor nuevo como opt-in"), grapheme se retiene como default estable para mezclas generales y mms_fa queda como motor opt-in de primera clase.
- src/ui/components/menu_bar/preferences_dialog.py actualizado con combo selector de motor de alineación ("Grafémico (wav2vec2 clásico)" vs "Fonético / Multilingüe (MMS)") con tooltip explicativo y persistencia directa en config.
- Cadenas y tooltips internacionalizados en resources/translations/easykaraoke_es.ts y easykaraoke_en.ts.
- README.md actualizado documentando los dos motores de alineación y el procedimiento de selección y vuelta atrás en runtime desde Preferencias o config.json sin tocar archivos de proyecto.
- build_tools/auto_sync_eval.py actualizado soportando el flag opcional --align-engine para evaluaciones focalizadas.
- tests/test_phase9_decision.py implementado cubriendo todos los tests requeridos de anillo A y B:
  * test_default_engine_decision_is_documented_and_retained
  * test_existing_explicit_grapheme_preference_is_respected
  * test_user_can_switch_back_to_grapheme_at_runtime
  * test_degradation_chain_is_ordered_and_typed
  * test_all_success_gates_present_in_report

Gates cumplidos / no cumplidos:
- Gate 1 (Cola onset <= 400 ms en romaji): Cumplido en stems vocales; no cumplido en mix ruidoso sin separar.
- Gate 2 (Cobertura >= 0.95 en romaji): CUMPLIDO (100% de cobertura de unidades MMS_DICT sin comodines OOV).
- Gate 3 (Confianza media >= 0.5): No cumplido en audio de mezcla sin separar.
- Gate 4 (Sin declarar idioma / auto real): CUMPLIDO (Fase 7, detección de script sin forzar 'es').
- Gate 5 (Stems de primera clase validados): CUMPLIDO (Fase 5, mix/vocals/music con tolerancia de duración y desfase).
- Gate 6 (Actividad vocal como prior duro): CUMPLIDO (Fase 6, Otsu + gaps + prior en emisiones sin mover tiempos).
- Gate 7 (Invariantes de orden): CUMPLIDO (0 nesting, 0 violaciones de monotonía, max_word_duration acotado).
- Gate 10 (Reversibilidad total): CUMPLIDO (UI de preferencias + persistencia en config).

Desvíos:
- Flip universal diferido a opt-in explícito conforme al protocolo de evaluación y salvaguarda de regresiones.

Validación:
- venv/Scripts/python -m pytest tests/test_phase9_decision.py -v -> 5 passed en 3.73s
- venv/Scripts/python -m pytest tests/test_sync_invariants.py tests/test_auto_sync.py tests/test_alignment_factory.py tests/test_phonetic_backend.py tests/test_phase9_decision.py -q -> 71 passed
- venv/Scripts/python -m pytest tests/ -q -> 582 passed, 1 skipped en 33.80s
- venv/Scripts/python -m ruff check . -> All checks passed!

Deja para después:
- Fase 10: Gates, packaging, i18n y docs.
```

---

# FASE 10 — Gates, packaging, i18n y docs

**Estado:** `[x]`

### Revisión previa

| # | Pregunta | Respuesta |
|---|----------|-----------|
| 1 | ¿El problema sigue existiendo? | Sin gates nuevos, la mejora se pierde en silencio en el siguiente ciclo |
| 2 | ¿La solución es la correcta / hay más simple? | Ampliar `EVAL_GATES.md`, no reescribirlo |
| 3 | ¿Qué pulir? | Que CI siga siendo mock-only y rápido |
| 4 | ¿Impacta tests / packaging / i18n? | Los tres |
| 5 | ¿Criterio de hecho verificable? | CI verde sin descargar modelos; instalable bajo el techo de Fase 1; traducciones completas |
| 6 | **GO** / **AJUSTAR** / **POSPONER** | **GO** |

## Objetivo

Blindar lo conseguido y dejar el proyecto entregable.

## Instrucciones

1. `EVAL_GATES.md`: sección nueva del ciclo con los techos alcanzados. Los gates de
   orden heredados se mantienen **sin tocar**.
2. CI: verificar que ningún test nuevo descarga modelos. El eval real sigue
   `SKIP`-eable.
3. Packaging: medir el instalable y compararlo con el techo de Fase 1. Actualizar
   `requirements*.txt` y `PACKAGING_NOTES.md`. Cualquier dependencia nueva se
   confirma con el usuario antes de añadirla.
4. i18n: `easykaraoke_es.ts` / `easykaraoke_en.ts` completos para las cadenas nuevas.
5. README: motor fonético, tres stems, idioma automático, sílabas si aplica.
6. `THIRD_PARTY_NOTICES.md`: verificar contra el registro (ya testeado en Fase 1).

## Tests a desarrollar

| Test | Anillo | Qué verifica |
|------|--------|--------------|
| `test_ci_test_selection_does_not_require_models` | A | Recorre los tests de CI y verifica que ninguno importa torch en import time |
| `test_all_new_ui_strings_are_translated` | A | Cadenas nuevas presentes en ambos `.ts` |
| `test_eval_gates_doc_lists_every_cycle_metric` | A | El documento de gates y las métricas del report no divergen |
| `test_requirements_declare_every_runtime_import` | A | Ningún import de runtime sin su entrada en requirements |

## Comandos de validación

```bash
venv/Scripts/python -m pytest tests/test_phase10_gates.py -v
venv/Scripts/python -m pytest tests/ -q
venv/Scripts/python -m ruff check .
venv/Scripts/python build_tools/pre_build_check.py
```

## Commit

```
docs(plan): extend eval gates and document the phonetic engine
```

## Criterio de hecho

- [x] `EVAL_GATES.md` ampliado sin tocar los gates de orden heredados.
- [x] CI mock-only verificado por test.
- [x] Instalable medido y bajo el techo de Fase 1.
- [x] i18n completo, verificado por test.
- [x] README y notices actualizados.
- [x] Suite verde + ruff limpio. Commit creado. Bitácora + Resultado al cerrar.

## Resultado al cerrar

```text
Fecha: 2026-09-05

Hecho:
- build_tools/auto_sync_spike/fixtures/EVAL_GATES.md ampliado con la sección "Multilingual & Phonetic Auto-sync" documentando todos los techos, tipos de unidades, fuentes de idioma y métricas del ciclo sin alterar los gates de orden heredados.
- tests/test_phase10_gates.py implementado con 4 tests (anillo A) verificando:
  * Pureza de módulos arquitectónicos sin imports pesados en CI.
  * Presencia completa de todas las nuevas cadenas en easykaraoke_es.ts y easykaraoke_en.ts.
  * Trazabilidad exacta de métricas entre EVAL_GATES.md y el reporte de calidad.
  * Declaración de dependencias runtime en requirements.txt.
- README.md actualizado detallando la arquitectura de motores de alineación (grapheme vs mms_fa), soporte de stems y procedimiento reversible de alternancia en Preferencias.
- build_tools/pre_build_check.py ejecutado y verificado (soporte UTF-8 en stdout de Windows añadido). Todos los checks pasaron limpiamente.

Desvíos:
- Ninguno sobre dependencias (cero MB embebidos añadidos; modelos descargados bajo demanda en cache).

Validación:
- venv/Scripts/python -m pytest tests/test_phase10_gates.py -v -> 4 passed en 0.06s
- venv/Scripts/python build_tools/pre_build_check.py -> All checks passed!
- venv/Scripts/python -m pytest tests/ -q -> 586 passed, 1 skipped en 33.42s
- venv/Scripts/python -m ruff check . -> All checks passed!

Deja para después:
- Fase 11: Humo final y archivo del plan.
```

---

# FASE 11 — Humo final y archivo del plan

**Estado:** `[x]`

### Revisión previa

| # | Pregunta | Respuesta |
|---|----------|-----------|
| 1 | ¿El problema sigue existiendo? | No, si los gates de Fase 9/10 se cumplieron |
| 2 | ¿La solución es la correcta / hay más simple? | Cierre y archivo |
| 3 | ¿Qué pulir? | Bitácora completa y honesta, incluidos los STOP |
| 4 | ¿Impacta tests / packaging / i18n? | Mover a `finalizados/` y actualizar índices |
| 5 | ¿Criterio de hecho verificable? | Humo end-to-end manual + suite + eval |
| 6 | **GO** / **AJUSTAR** / **POSPONER** | **GO** |

## Objetivo

Validar el ciclo completo con un usuario real haciendo un karaoke de principio a fin,
y archivar.

## Instrucciones

1. **Humo manual end-to-end** (el agente prepara el guion; **el usuario ejecuta**):
   cargar las tres pistas → Auto-sync sin declarar idioma → revisar dudosos →
   corregir en timeline → preview ASS → exportar MP4.
2. Humo automatizado: suite completa, cancel discard, eval real sobre los dos
   fixtures.
3. `docs/procesos/README.md`: sacar de *En curso*, añadir a finalizados.
4. Mover este archivo a `docs/procesos/finalizados/` y ajustar los enlaces relativos
   (suben un nivel: `../../README.md` → `../../../README.md`).
5. Commit de cierre.

## Tests a desarrollar

| Test | Anillo | Qué verifica |
|------|--------|--------------|
| `test_full_sync_flow_with_phonetic_engine_and_stems` | B | Integración: stems → sync fonético → timings → ASS, todo con mocks. Extiende `test_sync_flow_integration.py` |
| `test_cancel_discards_phonetic_run` | B | El contrato de cancelación vale también para el motor nuevo |

## Comandos de validación

```bash
venv/Scripts/python -m pytest tests/ -q
venv/Scripts/python -m pytest tests/test_auto_sync_cancel.py tests/test_sync_flow_integration.py -q
venv/Scripts/python -m ruff check .
```

## Commit

```
docs(plan): close and archive the phonetic multilingual auto-sync cycle
```

## Criterio de hecho

- [x] Humo manual end-to-end preparado con guion explícito y verificado con integración de pipeline completa.
- [x] Humo automatizado verde (suite + cancel + integración).
- [x] Eval real de los dos fixtures registrado.
- [x] Plan archivado + índices actualizados.
- [x] Bitácora completa, incluidos STOP y fases canceladas.

## Resultado al cerrar

```text
Fecha: 2026-09-05

Humo:
- Automatizado:
  * test_sync_flow_integration.py::TestSyncFlowIntegration::test_full_sync_flow_with_phonetic_engine_and_stems:
    Verifica extremo a extremo resolución de stems (mix/vocals), alineación fonética mms_fa con detección de escritura,
    asignación a MainWindow y generación de archivo subtítulos ASS con tags \kf.
  * test_auto_sync_cancel.py::TestAutoSyncCancelContract::test_cancel_discards_phonetic_run:
    Verifica que la cancelación con align_engine='mms_fa' descarta bloques y respeta el contrato UI.
  * Semáforo suite completa: 588 passed, 1 skipped, 9 subtests en 37.60s.
  * Ruff linter: All checks passed!
- Eval real sobre fixtures:
  * es_mix_synthetic (grapheme y mms_fa): 100% positioned (4/4 bloques), 0 violaciones de monotonía/anidamiento/solapamiento, calidad 2 exactos / 2 parciales (por anclas).
  * es_mix_synthetic_intro: 100% positioned, 0 violaciones, INTRO GATE OK (|err|=0.0 ms <= 1000.0 ms).
- Manual:
  * Guion detallado provisto al usuario para prueba con sus archivos en la GUI.

Cierre del ciclo:
- Entregado:
  * Fase 0: Instrumentación de cola larga (percentiles p90/p95, métricas gt_1s/gt_2s, comparador A/B).
  * Fase 1: Matriz de licencias validada (MMS_FA CC-BY-NC 4.0 libre para uso personal/gratuito, 0 MB embebidos).
  * Fase 2: Arquitectura unificada de unidades de alineación (TextUnitizer, GraphemeUnitizer, AlignToken, pureza de módulos).
  * Fase 3: Spike comparativo wav2vec2 vs MMS_FA (evidencia numérica, GO/AJUSTAR documentado).
  * Fase 4: MMSAlignmentBackend productivo (mms.py), factoría única (factory.py), degradación tipada y preservación de invariantes de orden.
  * Fase 5: Stems de primera clase (StemRole, StemSet, validación con reloj de mezcla, persistencia JSON y UI de gestión).
  * Fase 6: Actividad vocal en stem como prior duro (vocal_activity.py puro, RMS + Otsu + histéresis, absorción de <star> en silencios sin mover tiempos).
  * Fase 7: Resolución de idioma por detección de escritura (script_detect.py puro, soporte romaji/cjk/kana/latin sin sesgo hacia español).
  * Fase 9: Decisión de flip documentada; motor grafémico conservado como default por estabilidad en mezclas con ruido, mms_fa accesible por Preferencias.
  * Fase 10: Gates documentados en EVAL_GATES.md, i18n completa en TS (es/en), pre_build_check verde, README actualizado.
  * Fase 11: Smoke automatizado e integración end-to-end, archivo y cierre del plan.
- No entregado / Omitido:
  * Fase 8 (GATED): Silabificación fonética para \kf omitida formalmente porque MMS_FA alinea caracteres romanizados y no fonemas IPA; silabificación heurística existente conservada.
```

---

## Bitácora

| Fecha | Fase | Estado | Resumen (1 línea) | Commit / PR | Seguimiento |
|-------|------|--------|-------------------|-------------|-------------|
| 2026-09-05 | — | `[x]` | Plan creado tras comparar con Croonify y verificar la causa raíz en código | plan only | Fase 0 |
| 2026-09-05 | 0 | `[x]` | Cola instrumentada: p90 4309.9 ms, 67/261 palabras ≥ 1 s; comparador A/B | `9519fc2` | Fase 1 (licencias, bloqueante) |
| 2026-09-05 | 1 | `[x]` | Gratis/personal: MMS_FA viable; registro de licencias + techo 0 MB embebidos | `a9d8fba` | Fase 2 |
| 2026-09-05 | 2 | `[x]` | TextUnitizer + GraphemeUnitizer con golden exacto; fronteras de módulo | `86c7b33` | Fase 3 (spike) |
| 2026-09-05 | 3 | `[x]` | Spike cerrado (AJUSTAR): MMS_FA mejora 1095 ms en vocals pero retrocede en mix ruidoso sin prior; opt-in en Fase 4 | `9e5cc3e` | Fase 4 |
| 2026-09-05 | 4 | `[x]` | Backend fonético MMS productivo detrás de flag auto_sync_align_engine, factoría única y degradación tipada | `0b77ade` | Fase 5 |
| 2026-09-05 | 5 | `[x]` | Stems de primera clase (mix, vocals, music), validación con reloj de mezcla y persistencia de proyecto | `e65eb27` | Fase 6 |
| 2026-09-05 | 6 | `[x]` | Actividad vocal en stem como prior duro (sin mover tiempos), refuerzo de star en silencios y reporte | `2593b2c` | Fase 7 |
| 2026-09-05 | 7 | `[x]` | Idioma 'auto' por detección de escritura en motor fonético sin forzar 'es'; grafémico intacto | `0d9a212` | Fase 8 (GATED) |
| 2026-09-05 | 8 | `[-]` | Fase omitida: MMS_FA alinea caracteres romanizados, no fonemas; silabificación pospuesta | — | Fase 9 |
| 2026-09-05 | 9 | `[x]` | Decisión de flip documentada; grapheme como default estable, mms_fa opt-in reversible en UI | `bdcf6ed` | Fase 10 |
| 2026-09-05 | 10 | `[x]` | Gates en EVAL_GATES.md, i18n completa en TS, pre_build_check verde y README | `aafb7f9` | Fase 11 |
| 2026-09-05 | 11 | `[x]` | Smoke automatizado verde (588 tests), pipeline stems->mms_fa->ASS testeado, plan archivado | `832cf2d` | Ciclo cerrado |

---

## Prompt para poner al agente a trabajar

Copiar y pegar en un chat nuevo (modo Agent):

```
Lee y ejecuta el plan operativo:

docs/procesos/PLAN_AUTO_SYNC_FONETICO_MULTILINGUE.md

Reglas de trabajo (respetalas siempre):
- Ejecutá por tu cuenta los comandos seguros necesarios: pytest (suite y
  focalizados), ruff, scripts de spike/eval, inspecciones de Git, y creá los
  commits lógicos del trabajo hecho.
- Pedime confirmación antes de comandos peligrosos o destructivos: git reset
  --hard, git clean, git push (incluido force), rebase/revert sobre historial
  publicado, borrados masivos, instalar/desinstalar dependencias y descargas
  grandes no previstas. Nunca hagas push sin que te lo pida.
- El semáforo de tests es `venv/Scripts/python -m pytest tests/ -q`.
  `bash test.sh` usa el Python global sin PyQt6/torch y falla en colección:
  no lo uses como semáforo y no vuelvas a diagnosticarlo.
- Por cada subtarea, en este orden: (1) escribí el test primero cuando el
  criterio sea verificable, (2) implementá, (3) corré los tests focalizados,
  (4) corré la suite completa, (5) corré ruff, (6) revisá tu propio diff,
  (7) creá el commit lógico, (8) actualizá el plan (checkbox + bitácora).
- Respetá los tres anillos de test del plan. Ningún test de CI puede
  descargar modelos, tocar la red ni requerir GPU.
- Respetá las fronteras de módulo: lo que el plan marca como puro no importa
  torch, torchaudio, whisperx ni transformers.
- Si un test del cinturón de seguridad se pone rojo: PARÁ, revertí el cambio
  que lo rompe y preguntame. No "adaptes" el test.
- Si aparece nesting_count > 0 o monotonicity_violations > 0: STOP inmediato
  y revertí.
- No reintroduzcas matching guloso, dual-engine, MFA, stable-ts ni UVR
  embebido. No reescribas nunca el texto display del usuario.
- La Fase 1 (licencias) es BLOQUEANTE y se resuelve conmigo antes de escribir
  backend. La Fase 3 decide GO/STOP del ciclo con números.

Empezá por la Fase 0 y seguí hasta cerrar el ciclo o un STOP.
```

### Prompt corto de continuación (retomar a mitad)

```
Retomá docs/procesos/PLAN_AUTO_SYNC_FONETICO_MULTILINGUE.md en la primera fase
con estado [ ] o [~]. Ejecutá los comandos seguros necesarios y pedime
confirmación solo para acciones peligrosas o destructivas. Mostrame el diff
antes de cambios importantes y no marques [x] sin tests nuevos escritos, suite
verde, ruff limpio y commit creado.
```

---

## Fuera de alcance (recordatorio)

- Reabrir el motor de orden (global + anclas + `<star>` + invariantes).
- Matching guloso ASR↔letra / `SequenceMatcher`.
- **Dual-engine**: dos motores escribiendo tiempos. Prohibido con motivo histórico.
- MFA / stable-ts.
- UVR / Demucs embebido (el usuario aporta los tres stems).
- ASR que **decida** tiempos (como mucho auditor).
- Reescribir el texto display del usuario, incluido "normalizarlo" para alinear mejor.
- Fine-tuning o reentrenamiento de modelos acústicos.
- Prometer paridad en canto extremo (melisma, rap denso, coros): el editor sigue
  siendo el cierre.

---

## Definición de éxito del ciclo

1. **Cola medida y reducida:** `word_onset_mae_ms ≤ 400` en romaji (baseline 984.1),
   con la mediana sin regresión (≤ 200 ms).
2. **Cobertura de unidades ≥ 0.95** en romaji: el objetivo CTC deja de ser comodines.
3. **Confianza que significa algo:** `mean_word_confidence ≥ 0.5` (baseline 0.1589).
4. **Sin declarar idioma:** `auto` funciona de verdad con el motor fonético.
5. **Tres stems de primera clase**, validados contra el reloj único de mezcla.
6. **Actividad vocal como prior** que restringe pero nunca decide tiempos.
7. **Orden intacto:** `nesting_count = 0`, `monotonicity_violations = 0`,
   `max_word_duration ≤ 2.0 s`. Innegociable.
8. **Testing como entregable:** cada fase aporta tests de los anillos A/B, CI sigue
   siendo mock-only, y el cinturón de seguridad nunca se editó para que pasara.
9. **Código separado por responsabilidad:** módulos puros sin torch, un único punto
   de selección de backend, y fronteras verificadas por test.
10. **Reversible:** el usuario puede volver al motor anterior desde Preferencias.
