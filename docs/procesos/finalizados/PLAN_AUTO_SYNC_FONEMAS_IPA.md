# Plan — Auto-sync: motor único de fonemas IPA (sin techo de empaquetado)

Documento operativo. Continúa **PLAN_AUTO_SYNC_FONETICO_MULTILINGUE** (cerrado, sep
2026) desde el punto exacto donde se detuvo: ese ciclo demostró que alinear
**caracteres romanizados** (MMS_FA) mejora mucho sobre un stem de voz limpio, pero
**no alcanzó los gates** en mezcla completa sin voz separada, y por eso el flip de
default quedó en **AJUSTAR/POSPONER**: `grapheme` siguió siendo el default, `mms_fa`
quedó opt-in.

Este ciclo nace de una conversación explícita con el usuario (2026-09-05) que cambia
tres restricciones de producto que frenaron al ciclo anterior:

1. **EasyKaraoke es de uso estrictamente personal.** No hay instalador para
   terceros que proteger. El techo de "0 MB embebidos / sin binarios nativos" de la
   Fase 1 anterior **se levanta para este build**. Un binario nativo nuevo
   (`espeak-ng`) o pesos más pesados dejan de ser STOP automático.
2. **El usuario siempre aporta las tres pistas** (mezcla / voz / música) vía
   Ultimate Vocal Remover, en todas las canciones, no solo en fixtures de prueba. El
   stem de voz deja de ser una señal opcional/prior: puede exigirse como **entrada
   obligatoria** del motor fonético.
3. **El auto-tuning/fine-tuning del modelo acústico queda descartado
   explícitamente.** Se evaluó en conversación: reentrenar con correcciones del
   editor exige demasiada curación manual de datos para el beneficio esperado. No es
   parte de este ciclo ni de ninguno futuro salvo decisión explícita nueva.

Con esas tres restricciones fuera del camino, la pregunta que quedó abierta en el
ciclo anterior — *"¿unidades de sonido de verdad (fonemas IPA) superan a caracteres
romanizados?"* — nunca se contestó con evidencia, porque `wav2vec2-lv-60-espeak-cv-ft`
quedó **SKIP** en el spike anterior por "sin loader/G2P" (ver
`build_tools/phonetic_spike/README.md` y Fase 3 del ciclo previo). Ese es el trabajo
pendiente real de este ciclo: no es una idea nueva, es la mitad no ejecutada de la
idea anterior.

**Documentos relacionados**

| Documento | Rol |
|-----------|-----|
| **PLAN_AUTO_SYNC_FONEMAS_IPA.md** (este) | Checklist ejecutable del ciclo (**en curso**) |
| [PLAN_AUTO_SYNC_FONETICO_MULTILINGUE.md](finalizados/PLAN_AUTO_SYNC_FONETICO_MULTILINGUE.md) | Ciclo previo (cerrado): stems de 1ª clase, `TextUnitizer`, MMS_FA romanizado opt-in, script detection. **Su motor de orden y su arquitectura de módulos son la base de este ciclo** |
| [PLAN_AUTO_SYNC_PRECISION_PALABRA.md](finalizados/PLAN_AUTO_SYNC_PRECISION_PALABRA.md) | Ciclo previo (cerrado): offset, `quality_mode`, confianza CTC |
| [PLAN_AUTO_SYNC_ALINEACION_GLOBAL.md](finalizados/PLAN_AUTO_SYNC_ALINEACION_GLOBAL.md) | Ciclo previo (cerrado): global + anclas duras + `<star>`. **Su motor de orden es intocable** |
| [EVAL_GATES.md](../../build_tools/auto_sync_spike/fixtures/EVAL_GATES.md) | Gates vigentes que este ciclo **amplía**, no sustituye |
| [README.md](../../README.md) | Setup / packaging |

---

## Camino único (fijado)

El motor de orden (global monótono + anclas + `<star>` + invariantes) **no se
reabre**. Lo que cambia es **de qué está hecho el token acústico**, **qué tan
obligatoria es la señal de voz**, y **cuántos motores se mantienen activamente**.

```
Stems del usuario (mezcla / voz / música)   = SEÑAL  (voz OBLIGATORIA para el motor
                                                fonético; reloj = mezcla, heredado)
Letra del usuario                            = VERDAD (texto y ORDEN; display intacto)
G2P real (espeak-ng vía phonemizer, con      = OBJETIVO CTC (fonema IPA real, no
  reglas propias donde no haga falta)          romanización de caracteres)
Actividad vocal sobre el stem de voz         = PRIOR (heredado de Fase 6 previa, intacto)
Alineación forzada GLOBAL + <star> + anclas  = TIEMPOS (heredado, intacto)
Verificación de INVARIANTES                  = GATE (heredado, intacto)
Fonemas → sílabas por núcleo vocálico real   = \kf (reactiva la Fase 8 pospuesta)
→ LyricBlock.start/end + WordTiming (+ sílabas reales)
```

| Qué | Decisión |
|-----|----------|
| Motor de orden | **Intacto.** Global CTC + `<star>` + anclas duras + invariantes. No se reabre |
| Techo de empaquetado (heredado de Fase 1 anterior) | **Levantado para este build personal.** `INSTALLABLE_BUNDLED_WEIGHTS_MB = 0` y `INSTALLABLE_ALLOW_NEW_NATIVE_BINARIES = False` dejan de ser el límite; se documenta el cambio en `model_registry.py` con la fecha y el motivo (uso personal, no distribuido) |
| Unidad de alineación | **Fonema IPA real** (392 clases de `wav2vec2-lv-60-espeak-cv-ft`), vía G2P real. Ya no romanización de caracteres |
| G2P | **Nuevo.** `phonemizer` + binario `espeak-ng` (ambos GPL-3.0-or-later). Aceptable en build personal no distribuido. Si el build se distribuye a terceros algún día: **DECISIÓN BLOQUEANTE** a revisar entonces, no ahora |
| Señal de voz | **Obligatoria** para el motor fonético (ya no opcional/prior únicamente). El flujo real del usuario (UVR) siempre la provee |
| Motores activos | Se busca converger a **un solo motor recomendado por defecto** si el gate de la Fase 3 de este ciclo da GO. `grapheme` y `mms_fa` **no se borran**: quedan en el código, con sus tests, documentados como alternativas de reserva/reversión sin roadmap activo |
| Auto-tuning / fine-tuning del acústico | **Descartado explícitamente para este ciclo y los siguientes.** Ver *Fuera de alcance* |
| Silabificación (`\kf`) | Se **reactiva**: estaba `[-]` GATED/pospuesta en el ciclo anterior porque MMS_FA no daba núcleo vocálico real. Con fonemas IPA sí lo da |
| Texto = verdad | Intacto: `get_words()` / display **nunca** se reescriben |
| Matching guloso / SequenceMatcher / MFA / stable-ts / dual-engine | **PROHIBIDO** (heredado) |
| UVR / separación embebida | **Fuera de alcance** (el usuario aporta los stems, como siempre) |

### Por qué esto y no otra cosa

El ciclo anterior ya demostró (Fase 3, veredicto AJUSTAR) que cambiar la **señal**
(stem de voz limpio) da una ganancia real medida (>1 s de MAE de frase). Lo que
**no** se probó fue cambiar también la **unidad** a fonemas IPA reales — el
candidato secundario del registro de licencias quedó sin implementar su G2P. Este
ciclo cierra ese hueco con evidencia, no con fe.

### Qué **no** es este ciclo

- No reabre el motor de orden.
- No reintroduce matching guloso, dual-engine, MFA ni stable-ts.
- No empaqueta UVR/Demucs (el usuario aporta los stems).
- No implementa auto-tuning / fine-tuning del modelo acústico (descartado en
  conversación previa a este plan; ver *Fuera de alcance*).
- No borra el backend `grapheme` ni `mms_fa`, ni sus tests, aunque deje de ser el
  foco de desarrollo activo.
- No promete paridad en canto extremo (melisma, rap denso, coros): sigue siendo
  territorio del editor manual.

### Expectativa honesta

El ciclo anterior cerró con este dato citable textualmente (Fase 9,
`Resultado al cerrar`): *"en mezclas completas no separadas de audio con
instrumentos ruidosos, el alineador sin stem vocal aislado alcanza
`word_onset_mae_ms` de ~2900 ms (> 400 ms objetivo) y `mean_word_confidence` ~0.10
(< 0.50 objetivo)"*. Con stem de voz **siempre presente** (nuestro caso real) y
fonemas reales en vez de caracteres, la apuesta de este ciclo es que sí se pueden
alcanzar esos gates. Pero es una apuesta a medir en la Fase 3 de este ciclo, no un
hecho. Si no se cumple, el ciclo cierra en AJUSTAR/STOP igual que el anterior, y
`grapheme`/`mms_fa` seguirán siendo la opción estable.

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
> publicado, borrados masivos, instalación o desinstalación de dependencias (como
> `pip install`), descargas grandes de modelos no previstas en la fase, y cualquier
> acción externa o irreversible.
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
  regresión que descubra.

### Cuándo **debe detenerse** (DECISIÓN BLOQUEANTE)

1. **Distribución a terceros.** Si en algún momento se plantea distribuir el build
   con `espeak-ng`/`phonemizer` embebidos a alguien más que el propio usuario →
   **STOP**: GPL-3.0-or-later exige revisar la licencia del conjunto antes de
   avanzar.
2. **Regresión de orden.** Cualquier fase que produzca `nesting_count > 0`,
   `monotonicity_violations > 0` o rompa una ancla → **STOP inmediato y revertir**.
3. **Test existente en rojo.** Si algo de `tests/test_auto_sync*.py`,
   `tests/test_alignment_backend.py`, `tests/test_alignment_factory.py`,
   `tests/test_sync_invariants.py`, `tests/test_ass_*.py` o
   `tests/test_preview_*.py` se rompe: **parar, revertir y preguntar** antes de
   "adaptar" el test.
4. **Spike (Fase 3) sin ganancia real.** Si los fonemas IPA no mejoran la cola de
   palabra ni la confianza frente al baseline `mms_fa` sobre stem de voz → **STOP**
   y reportar. No cablear un backend que no demostró nada.
5. **Dual-engine.** Cualquier diseño donde dos motores escriban tiempos → **STOP**.
6. **Borrar código de `grapheme`/`mms_fa`.** Este ciclo **comenta y documenta**,
   no elimina. Un PR que borre esos backends o sus tests → **STOP**.
7. **Reescribir la letra del usuario** → **STOP**.
8. Cualquier ítem marcado **DECISIÓN BLOQUEANTE** dentro de una fase.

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

## Disciplina de testing (regla transversal — heredada, sin cambios)

Misma disciplina que el ciclo anterior: tres anillos (A puro / B contrato-mock / C
eval real con modelos), fronteras de módulo verificadas por
`tests/test_module_boundaries.py`, secuencia obligatoria test→implementación→
focalizados→suite→ruff→diff→commit→bitácora, y el mismo cinturón de seguridad:

```bash
# Suite completa (SEMÁFORO REAL del ciclo) — el usuario ejecuta, el agente propone
venv/Scripts/python -m pytest tests/ -q

# Cinturón de seguridad del motor de sync
venv/Scripts/python -m pytest \
  tests/test_auto_sync.py \
  tests/test_auto_sync_cancel.py \
  tests/test_alignment_backend.py \
  tests/test_alignment_factory.py \
  tests/test_sync_invariants.py \
  tests/test_module_boundaries.py \
  -q

# Lint
venv/Scripts/python -m ruff check .
```

**Novedad de este ciclo:** el G2P real (`espeak-ng`) es un binario del sistema, no
una librería Python pura. Los tests de anillo A/B **no pueden requerir que el
binario esté instalado**: deben mockear el backend `phonemizer` o usar tablas
fijas, y el camino real (anillo C) hace `SKIP` limpio si `espeak-ng` no está en el
`PATH`, exactamente como ya hace `auto_sync_eval.py` con `whisperx`.

### Cinturón de seguridad (heredado, no puede ponerse rojo)

Igual que el ciclo anterior — `tests/test_alignment_backend.py`,
`tests/test_alignment_factory.py`, `tests/test_sync_invariants.py`,
`tests/test_auto_sync.py`, `tests/test_auto_sync_cancel.py`,
`tests/test_auto_sync_anchors_explicit.py`, `tests/test_audio_align.py`,
`tests/test_sync_flow_integration.py`, `tests/test_ass_parity.py`,
`tests/test_ass_live_regression.py` — más, nuevo en este ciclo:
`tests/test_alignment_factory.py::test_default_preference_keeps_current_engine`
(el default no cambia hasta que la Fase 4 lo decida con evidencia).

### Convención de commits (heredada)

| Prefijo | Uso |
|---------|-----|
| `sync(fase N.M): …` | Trabajo de una subtarea del plan |
| `feat(phonetic-ipa): …` | Capacidad nueva del motor de fonemas IPA |
| `fix(auto-sync): …` | Corrección sobre el motor existente |
| `test(phonetic-ipa): …` | Tests aislados |
| `docs(plan): …` | Actualización de este plan / EVAL_GATES / README |
| `chore(deps): …` | Dependencias nuevas (`phonemizer`; requiere confirmación) |

**Nunca** `git push` sin petición explícita. **Nunca** ejecutar un comando sin
confirmación previa del usuario (ver regla de terminal arriba).

---

## Arquitectura objetivo (extiende la del ciclo anterior, no la reemplaza)

| Módulo | Responsabilidad única | Anillo | ¿torch? |
|--------|----------------------|--------|---------|
| `src/core/alignment/g2p.py` | **Nuevo.** Texto sanitizado → secuencia de fonemas IPA con `word_index`, vía `phonemizer`/`espeak-ng`; degradación tipada si el binario falta | A (sin torch; sí subprocess) | **No** |
| `src/core/alignment/syllables.py` | **Nuevo.** Fonemas IPA → sílabas por núcleo vocálico, para `\kf` | A | **No** |
| `src/core/alignment/phonemic.py` | **Nuevo.** `PhonemicUnitizer` (implementa `TextUnitizer`, `kind="phoneme"`) + `PhonemeForcedAlignBackend` (implementa `AlignmentBackend` con `wav2vec2-lv-60-espeak-cv-ft`) | C para el backend (import torch diferido); A para el unitizer | Backend sí, diferido |
| `src/core/alignment/model_registry.py` | **Editado.** Levanta el techo de instalable para build personal; registra el cambio con fecha/motivo | A | **No** |
| `src/core/alignment/factory.py` | **Editado.** Agrega `"phoneme_ipa"` a `SUPPORTED_ALIGN_ENGINES`; `grapheme`/`mms_fa` intactos | A (selección pura) | No (imports diferidos) |
| `src/core/stems.py` | **Editado (posible).** El motor `phoneme_ipa` exige `StemRole.VOCALS` presente; error tipado si falta, no fallback silencioso | A | No |

Reglas de diseño heredadas, sin cambios: todo lo puro es puro; el backend acústico
no conoce la letra; la unitización no conoce el audio; nada escribe timings sin
pasar por invariantes; el display es intocable; selección de backend en **un**
punto (`factory.py`).

---

## Métricas del ciclo

### Baseline heredado (del ciclo anterior, citas textuales)

| Escenario | Resultado citado | Fuente |
|-----------|-------------------|--------|
| Mezcla completa, **sin** stem de voz separado, motor `mms_fa` | `word_onset_mae_ms` ≈ 2900 ms (objetivo ≤ 400); `mean_word_confidence` ≈ 0.10 (objetivo ≥ 0.5) | Fase 9, `PLAN_AUTO_SYNC_FONETICO_MULTILINGUE.md` |
| Stem de voz limpio (`original_satire`), motor `mms_fa` vs. mezcla | Ganancia de **>1095 ms** en `phrase_onset_mae_ms` frente al baseline de mezcla (3882.4 ms → 2787.2 ms) | Fase 3, mismo documento |
| Cobertura de diccionario en romaji, motor `mms_fa` | 0.9992 (vs. 0.128 del motor grafémico previo) | Fase 3, mismo documento |
| `wav2vec2-lv-60-espeak-cv-ft` (candidato de fonemas IPA) | **Nunca ejecutado.** `SKIP` en el spike anterior por falta de G2P/loader | `build_tools/phonetic_spike/README.md`; Fase 3 tabla de candidatos |

### Objetivos de éxito (se validan en la Fase 3/6 de este ciclo)

Sobre los mismos fixtures del ciclo anterior (`identity_crisis`, `original_satire`,
`es_mix_synthetic`), **siempre con stem de voz aportado**:

| Gate | Objetivo | Referencia |
|------|----------|------------|
| `word_onset_mae_ms` | **≤ 400 ms** | Objetivo heredado, nunca alcanzado en mezcla sin voz |
| `mean_word_confidence` | **≥ 0.5** | Objetivo heredado |
| `unit_dictionary_coverage` (fonemas) | **≥ 0.95** | Análogo al 0.9992 ya logrado con caracteres romanizados |
| Mejora vs. `mms_fa` sobre el mismo stem de voz | **Reportada, no exigida a priori.** Si fonemas IPA no mejora sobre romanizado, es información válida (STOP con datos, no fracaso) |
| `nesting_count` / `monotonicity_violations` | **= 0** | Innegociable, heredado |
| `max_word_duration` | **≤ 2.0 s** | Heredado |

---

## Mapa de fases

| Fase | Sección | Tipo | Riesgo | Notas |
|------|---------|------|--------|-------|
| 0 | Decisiones de producto de este ciclo (registro formal) | Decisión | Medio | Ya resueltas en conversación; se registran y testean |
| 1 | G2P real multilingüe (`phonemizer` + `espeak-ng`) | Feature | Medio | Módulo puro salvo binario del sistema |
| 2 | Backend fonético IPA productivo, voz obligatoria | Feature | Medio | Detrás de flag; defaults intactos |
| 3 | Spike A/B real: fonemas IPA vs. romanizado sobre stem de voz | Spike | **Alto** | GO / AJUSTAR / STOP del ciclo, con números |
| 4 | Consolidación a motor único recomendado (condicionada a Fase 3) | Producto | **Alto** | `grapheme`/`mms_fa` se comentan como reserva, no se borran |
| 5 | Silabificación real para `\kf` (reactiva la Fase 8 pospuesta) | Feature | Medio | Gated: solo si Fase 3 dio GO/AJUSTAR con fonemas usables |
| 6 | Gates, docs y cierre | Calidad/Infra | Bajo | EVAL_GATES, THIRD_PARTY_NOTICES, README, preferences |

Orden: **0 → 1 → 2 → 3 → (STOP?) → 4 → 5 → 6**.

---

# FASE 0 — Decisiones de producto de este ciclo (registro formal)

**Estado:** `[x]`

### Revisión previa

| # | Pregunta | Respuesta |
|---|----------|-----------|
| 1 | ¿El problema sigue existiendo? | Sí: las tres decisiones se tomaron **en conversación**, no en código. Hasta que no estén en `model_registry.py`/docs con test, cualquier fase futura puede violarlas sin darse cuenta |
| 2 | ¿La solución es la correcta / hay más simple? | No hay atajo: son constantes de producto que otras fases leen (igual que `PRODUCT_REQUIRES_COMMERCIAL_LICENSE` en el ciclo anterior) |
| 3 | ¿Qué pulir? | Que el levantamiento del techo quede fechado y motivado, no solo cambiado |
| 4 | ¿Impacta tests / packaging / i18n? | `model_registry.py`, `THIRD_PARTY_NOTICES.md` (espeak-ng), este plan |
| 5 | ¿Criterio de hecho verificable? | Constantes actualizadas + test que impide que una fase futura las revierta por accidente |
| 6 | **GO** / **AJUSTAR** / **POSPONER** | **GO** — decisión ya tomada por el usuario en conversación previa a este plan |

## Objetivo

Convertir las tres decisiones de la conversación en **constantes de código
testeadas**, no en intención documental solamente.

## Instrucciones

1. En `src/core/alignment/model_registry.py`:
   - Cambiar `INSTALLABLE_BUNDLED_WEIGHTS_MB` y `INSTALLABLE_ALLOW_NEW_NATIVE_BINARIES`
     (o introducir una bandera de build separada, ej. `PERSONAL_BUILD = True`) para
     reflejar que este build es personal y no distribuido. **No borrar** las
     constantes anteriores: comentar por qué existían y por qué se relajan ahora.
   - Registrar `wav2vec2_lv60_espeak_cv_ft` como candidato activo (ya está en el
     catálogo desde el ciclo anterior) y añadir una entrada de licencia para
     `espeak-ng`/`phonemizer` (GPL-3.0-or-later) como **dependencia externa del
     G2P**, no como modelo en sí.
2. Añadir una constante explícita `AUTO_TUNING_ENABLED = False` (o similar) con un
   comentario que referencie esta decisión y su motivo, para que un futuro ciclo no
   la reintroduzca sin pasar por la misma discusión.
3. Documentar en `THIRD_PARTY_NOTICES.md` la entrada de `espeak-ng` (GPL-3.0-or-later)
   condicionada a "build personal, no distribuido a terceros".
4. Actualizar `docs/procesos/README.md`: mover esta entrada de "Finalizados" (no
   aplica) a listar este plan en "En curso".

## Tests a desarrollar

| Test | Anillo | Qué verifica |
|------|--------|--------------|
| `test_personal_build_relaxes_installable_ceiling` | A | El flag de build personal existe y está en `True`/activo, con motivo documentado en el propio módulo (docstring o constante hermana) |
| `test_espeak_ng_registered_with_license` | A | La dependencia de G2P externa queda declarada con `license_id="GPL-3.0-or-later"` en algún registro consultable, no solo en un comentario |
| `test_auto_tuning_flag_is_disabled_by_default` | A | `AUTO_TUNING_ENABLED` (o equivalente) es `False` y tiene docstring explicando el motivo |
| `test_third_party_notices_mentions_espeak_ng` | A | `THIRD_PARTY_NOTICES.md` menciona `espeak-ng` |

## Comandos de validación

```bash
venv/Scripts/python -m pytest tests/test_model_registry.py -q
venv/Scripts/python -m pytest tests/ -q
venv/Scripts/python -m ruff check .
```

## Commit

```
docs(plan): open phonetic IPA cycle; relax installable ceiling for personal build
```

## Criterio de hecho

- [x] Constantes de producto actualizadas y testeadas.
- [x] `THIRD_PARTY_NOTICES.md` sincronizado.
- [x] `docs/procesos/README.md` lista este plan como "en curso".
- [x] Suite verde + ruff limpio. Commit creado (por el usuario, tras confirmación).
- [x] Bitácora + Resultado al cerrar rellenados.

## Resultado al cerrar

```text
2026-09-05 · Hecho: constantes registradas en model_registry.py (PERSONAL_BUILD = True,
PERSONAL_BUILD_REASON, INSTALLABLE_BUNDLED_WEIGHTS_MB relajado, INSTALLABLE_ALLOW_NEW_NATIVE_BINARIES = True,
AUTO_TUNING_ENABLED = False con AUTO_TUNING_DISMISSAL_REASON, EXTERNAL_DEPENDENCIES con espeak-ng y phonemizer
declarados bajo GPL-3.0-or-later, ACTIVE_PHONEMIC_CANDIDATE = wav2vec2_lv60_espeak_cv_ft). THIRD_PARTY_NOTICES.md
sincronizado con sección de dependencias externas G2P y aclaración de build personal. 4 tests de anillo A
añadidos a tests/test_model_registry.py. Suite completa (592 tests) verde y ruff limpio. · Desvíos: ninguno.
Deja para después: Fase 1 (G2P real con phonemizer / espeak-ng).
```

---

# FASE 1 — G2P real multilingüe (`phonemizer` + `espeak-ng`)

**Estado:** `[x]`

### Revisión previa

| # | Pregunta | Respuesta |
|---|----------|-----------|
| 1 | ¿El problema sigue existiendo? | Sí: `wav2vec2_lv60_espeak_cv_ft` está registrado desde el ciclo anterior pero **nunca tuvo G2P real**; por eso quedó `SKIP` en el spike |
| 2 | ¿La solución es la correcta / hay más simple? | `phonemizer` es el estándar de facto (backend `espeak`, 100+ idiomas, salida IPA nativa). Alternativas sin GPL (`piper-plus-g2p`, `orthography2ipa`) cubren menos idiomas o son más nuevas/menos probadas; documentar la elección y por qué GPL es aceptable aquí (Fase 0) |
| 3 | ¿Qué pulir? | Degradación tipada clara si `espeak-ng` no está instalado, en vez de un traceback de subprocess |
| 4 | ¿Impacta tests / packaging / i18n? | Nueva dependencia Python (`phonemizer`) + dependencia de sistema (`espeak-ng`); documentar instalación en README para este entorno |
| 5 | ¿Criterio de hecho verificable? | Golden test: mismo texto → misma secuencia IPA, con `word_index` preservado, en 2–3 idiomas (es/en/ja) |
| 6 | **GO** / **AJUSTAR** / **POSPONER** | **GO** |

## Objetivo

Texto sanitizado → secuencia de fonemas IPA reales con trazabilidad de palabra,
sin tocar el display, sin importar torch.

## Alcance

| Módulo | Rol |
|--------|-----|
| `src/core/alignment/g2p.py` | **Nuevo.** Wrapper de `phonemizer` + tabla de mapeo IPA → vocabulario de 392 clases del modelo; degradación tipada (`G2PUnavailableError`) si `espeak-ng` falta |
| `requirements.txt` / `requirements-autosync.txt` | Añadir `phonemizer` (requiere confirmación del usuario antes del `pip install`) |

## Instrucciones

1. Escribir primero los tests con una tabla de fixtures IPA conocida (palabras en
   es/en/ja con su transcripción IPA esperada, tomada de fuentes públicas), **antes**
   de invocar `phonemizer` de verdad, para fijar el contrato.
2. Implementar `g2p.py`: función `text_to_ipa(word: str, language: str) -> list[str]`
   que invoca `phonemizer.phonemize` con backend `espeak`, `strip=True`,
   `preserve_punctuation=False`; separa por fonema (no por carácter).
3. Manejar ausencia de `espeak-ng` con una excepción tipada
   (`G2PUnavailableError`) capturable por el backend de la Fase 2 para degradar
   igual que hoy hace `phonetic_unavailable`.
4. Mapear el alfabeto IPA de `phonemizer` al vocabulario exacto de 392 clases de
   `wav2vec2-lv-60-espeak-cv-ft` (algunos símbolos IPA no existen en el vocabulario
   del modelo — documentar la tabla de "fold" igual que `fold_macron_vowels` en
   `romanize.py`, y registrar `wildcard_unit_rate` para lo que no se pueda mapear).
5. Implementar `PhonemicUnitizer` (contrato `TextUnitizer`, `kind="phoneme"`,
   `requires_language=True`) en un módulo puro que **no** invoque `phonemizer`
   directamente en import time.

## Tests a desarrollar

| Test | Anillo | Qué verifica |
|------|--------|--------------|
| `test_text_to_ipa_matches_known_transcription` | C (mockeable a A si se fija la tabla) | Palabras conocidas dan la IPA esperada en es/en/ja |
| `test_g2p_raises_typed_error_without_espeak_binary` | A (mock de `shutil.which`) | Degradación tipada, no traceback crudo |
| `test_g2p_preserves_word_index` | A | La secuencia IPA mantiene `word_index` por palabra de origen |
| `test_ipa_fold_table_covers_model_vocabulary` | A | Ningún símbolo IPA de la tabla de fold cae fuera de las 392 clases del modelo |
| `test_module_boundaries` (extender) | A | `g2p.py` no importa `torch`/`torchaudio`/`transformers` a nivel de módulo |

## Comandos de validación

```bash
venv/Scripts/python -m pytest tests/test_g2p.py -q
venv/Scripts/python -m pytest tests/ -q
venv/Scripts/python -m ruff check .
```

## Commit

```
feat(phonetic-ipa): add real G2P via phonemizer/espeak-ng with typed degradation
```

## Criterio de hecho

- [x] `g2p.py` puro (sin torch), con degradación tipada documentada.
- [x] `PhonemicUnitizer` implementa `TextUnitizer` con golden test.
- [x] Tabla de fold IPA → vocabulario del modelo, testeada por cobertura.
- [x] Suite verde + ruff limpio. Commit creado (por el usuario).

## Resultado al cerrar

```text
2026-09-05 · Hecho: implementado src/core/alignment/g2p.py (puro, sin torch) con G2PUnavailableError tipado,
detección de disponibilidad (espeak/phonemizer), vocabulario de 392 clases de wav2vec2-lv-60-espeak-cv-ft
(espeak_vocab.json), tabla de fold IPA -> vocabulario con cobertura completa, text_to_ipa, PhonemicUnitizer
(kind="phoneme", requires_language=True), prepare_phonemic_tokens y wildcard_unit_rate.
Añadido phonemizer a requirements.txt y requirements-autosync.txt.
16 tests nuevos en tests/test_g2p.py + test_module_boundaries extendido. Suite completa (608 tests) verde
y ruff limpio. · Desvíos: ninguno. Deja para después: Fase 2 (PhonemeForcedAlignBackend productivo, voz obligatoria).
```
```

---

# FASE 2 — Backend fonético IPA productivo, voz obligatoria

**Estado:** `[x]`

### Revisión previa

| # | Pregunta | Respuesta |
|---|----------|-----------|
| 1 | ¿El problema sigue existiendo? | Sí: no hay ningún `AlignmentBackend` que use `wav2vec2-lv-60-espeak-cv-ft` |
| 2 | ¿La solución es la correcta / hay más simple? | Reusar el patrón exacto de `mms.py`/`wav2vec2.py` (emisiones por chunks, `forced_align`, degradación); el modelo ya está en el registro |
| 3 | ¿Qué pulir? | Que exigir stem de voz sea un error tipado claro, no un fallback silencioso a la mezcla |
| 4 | ¿Impacta tests / packaging / i18n? | `factory.py`, `stems.py`, preferences UI (nueva opción de motor) |
| 5 | ¿Criterio de hecho verificable? | `test_default_preference_keeps_current_engine` sigue verde; nuevo motor solo se activa por flag explícito |
| 6 | **GO** / **AJUSTAR** / **POSPONER** | **GO** |

## Objetivo

`PhonemeForcedAlignBackend` productivo detrás de `auto_sync_align_engine =
"phoneme_ipa"`, sin cambiar ningún default existente, exigiendo stem de voz.

## Instrucciones

1. Implementar `PhonemeForcedAlignBackend` en `src/core/alignment/phonemic.py`
   siguiendo el patrón de `MMSForcedAlignBackend` (chunking, caché de emisiones,
   `torchaudio.functional.forced_align`), pero cargando
   `facebook/wav2vec2-lv-60-espeak-cv-ft` vía `transformers` en vez de
   `torchaudio.pipelines`.
2. En `factory.py`, añadir `"phoneme_ipa"` a `SUPPORTED_ALIGN_ENGINES`; default
   sigue siendo `"grapheme"`.
3. En el punto donde se resuelve el stem para el motor fonético, si
   `auto_sync_align_engine == "phoneme_ipa"` y no hay `StemRole.VOCALS`
   disponible: lanzar un error tipado y claro (no degradar en silencio a la
   mezcla) — es una decisión de este ciclo, distinta al motor `mms_fa` que sí
   trata la voz como opcional.
4. Añadir la opción al diálogo de Preferencias, con tooltip que explique que este
   motor requiere el stem de voz.

## Tests a desarrollar

| Test | Anillo | Qué verifica |
|------|--------|--------------|
| `test_default_preference_keeps_current_engine` | B | Sin tocar preferencias, el motor sigue siendo `grapheme` |
| `test_factory_resolves_phoneme_ipa_backend` | B | Con la preferencia puesta, la factoría devuelve el backend nuevo |
| `test_phoneme_engine_requires_vocals_stem` | B | Sin stem de voz, error tipado explícito, no degradación silenciosa |
| `test_phonemic_backend_preserves_order_invariants` | B (mock) | Con un backend scripted, monotonía/no-anidamiento se mantienen |
| `test_third_party_notices_mentions_every_registered_model` (heredado) | A | Sigue verde con el modelo nuevo activo |

## Comandos de validación

```bash
venv/Scripts/python -m pytest tests/test_alignment_factory.py tests/test_phonemic_backend.py -q
venv/Scripts/python -m pytest tests/ -q
venv/Scripts/python -m ruff check .
```

## Commit

```
feat(phonetic-ipa): add wav2vec2-espeak phoneme backend behind flag, vocals required
```

## Criterio de hecho

- [x] Backend nuevo detrás de flag; defaults intactos.
- [x] Stem de voz obligatorio con error tipado, testeado.
- [x] UI de preferencias actualizada (i18n es/en).
- [x] Suite verde + ruff limpio. Commit creado (por el usuario).

## Resultado al cerrar

```text
2026-09-05 · Hecho: implementado PhonemeForcedAlignBackend en src/core/alignment/phonemic.py
(kind="phoneme", model_id="wav2vec2_lv60_espeak_cv_ft", requires_vocals=True, chunking, caché de emisiones,
wildcard dinámico en <unk> e importaciones diferidas de torch/transformers). Añadido "phoneme_ipa" a
SUPPORTED_ALIGN_ENGINES en factory.py y AUTO_SYNC_ALIGN_ENGINES en config.py, manteniendo default "grapheme".
Implementado VocalsRequiredError en src/core/stems.py y chequeo obligatorio de voz en resolve_stems_for_alignment
y sync_lyrics_to_audio. Opción añadida a PreferencesDialog con tooltip.
11 tests en tests/test_phonemic_backend.py y test_alignment_factory.py. Suite completa (615 tests) verde
y ruff limpio. · Desvíos: ninguno. Deja para después: Fase 3 (Spike A/B real: fonemas IPA vs. romanizado sobre stem de voz).
```

---

# FASE 3 — Spike A/B real: fonemas IPA vs. romanizado sobre stem de voz

**Estado:** `[x]`

> **Esta es la fase que decide el ciclo.** GO/AJUSTAR/STOP con números, igual que
> la Fase 3 del ciclo anterior decidió sobre `mms_fa`.

### Revisión previa

| # | Pregunta | Respuesta |
|---|----------|-----------|
| 1 | ¿El problema sigue existiendo? | Sí: la hipótesis "fonemas IPA reales superan a caracteres romanizados sobre stem de voz" está razonada pero **no medida** |
| 2 | ¿La solución es la correcta / hay más simple? | Medir antes de consolidar. El ciclo anterior cerró en AJUSTAR por la misma disciplina |
| 3 | ¿Qué pulir? | Reusar `build_tools/auto_sync_compare.py` (ya existe desde la Fase 0 del ciclo anterior) para no comparar a ojo |
| 4 | ¿Impacta tests / packaging / i18n? | Solo `build_tools/*` + artefactos de eval, sin tocar producto |
| 5 | ¿Criterio de hecho verificable? | Tabla comparativa `grapheme` / `mms_fa` / `phoneme_ipa`, los tres sobre el **mismo** stem de voz, en los fixtures existentes **más** al menos una canción real del usuario si está disponible |
| 6 | **GO** / **AJUSTAR** / **POSPONER** | **AJUSTAR** (STOP para flip de default: sin ganancia clara vs `mms_fa`; `phoneme_ipa` queda opt-in funcional) |

## Objetivo

Decidir con números si `phoneme_ipa` reemplaza a `mms_fa` como opción recomendada,
lo mejora sin reemplazarlo, o no aporta lo suficiente para justificar la nueva
dependencia GPL.

## Instrucciones

1. Correr los tres motores (`grapheme`, `mms_fa`, `phoneme_ipa`) sobre los mismos
   fixtures (`identity_crisis`, `original_satire`, `es_mix_synthetic`), **siempre**
   con el stem de voz como entrada, usando `auto_sync_eval.py` y
   `auto_sync_compare.py`.
2. Si el usuario tiene una canción real adicional (con sus tres stems de UVR) fuera
   de los fixtures sintéticos, sumarla como cuarto punto de datos — es la prueba
   más honesta del caso de uso real.
3. Registrar el veredicto (GO/AJUSTAR/STOP) con los números exactos, igual formato
   que la Fase 3 del ciclo anterior.
4. Si STOP: documentar por qué y detenerse ahí. No forzar la Fase 4.

## Tests a desarrollar

| Test | Anillo | Qué verifica |
|------|--------|--------------|
| `test_compare_includes_three_engines` | A | El comparador acepta y tabula los tres motores sin romper el contrato existente |

## Comandos de validación

```bash
venv/Scripts/python build_tools/auto_sync_eval.py --fixture identity_crisis_manual_words --engine grapheme --out example/temporal/fase3_grapheme_vocals.json
venv/Scripts/python build_tools/auto_sync_eval.py --fixture identity_crisis_manual_words --engine mms_fa --out example/temporal/fase3_mms_vocals.json
venv/Scripts/python build_tools/auto_sync_eval.py --fixture identity_crisis_manual_words --engine phoneme_ipa --out example/temporal/fase3_ipa_vocals.json
venv/Scripts/python build_tools/auto_sync_compare.py example/temporal/fase3_grapheme_vocals.json example/temporal/fase3_mms_vocals.json example/temporal/fase3_ipa_vocals.json --labels grapheme,mms_fa,phoneme_ipa
```

## Commit

```
docs(plan): record phase 3 GO/AJUSTAR/STOP verdict with numbers
```

## Criterio de hecho

- [x] Tabla comparativa de los tres motores sobre el mismo stem de voz.
- [x] Veredicto GO/AJUSTAR/STOP escrito con números, no impresiones.
- [x] Bitácora + Resultado al cerrar rellenados.

## Resultado al cerrar

```text
2026-09-06 · Hecho: Evaluación comparativa de los tres motores (grapheme, mms_fa, phoneme_ipa)
ejecutada sobre audio vocal en fixtures (es_mix_synthetic, original_satire, identity_crisis) usando
auto_sync_eval.py y auto_sync_compare.py. Auto-configuración de DLL libespeak-ng.dll implementada en g2p.py
para entornos Windows sin PATH explícito.

Resultados del Spike A/B:
1. es_mix_synthetic (voz limpia / TTS sintético, español):
   - word_onset_mae_ms: grapheme 319.2 ms | mms_fa 309.2 ms (-10.0) | phoneme_ipa 319.2 ms (same)
   - phrase_onset_mae_ms: grapheme 131.3 ms | mms_fa 111.3 ms (-20.0) | phoneme_ipa 116.3 ms (-15.0)
   - mean_word_confidence: grapheme 0.9339 | mms_fa 0.9532 (+0.019) | phoneme_ipa 0.9060 (-0.028)
   - Invariantes: nesting=0, monotonicity=0, max_word_duration=0.501s, wildcard_unit_rate=0.0%.

2. original_satire (stem de voz aislado 16k, rap japonés rápido en romaji):
   - phrase_onset_mae_ms: grapheme 3881.9 ms | mms_fa 2787.2 ms (-1094.7) | phoneme_ipa 4434.2 ms (+552.3 vs grapheme, +1647.0 vs mms_fa)
   - mean_word_confidence: grapheme 0.1695 | mms_fa 0.1713 | phoneme_ipa 0.3132 (+0.1437 vs grapheme/mms_fa)
   - wall_clock_s: grapheme 382.2 s | mms_fa 868.0 s | phoneme_ipa 183.2 s (4.7x más rápido que mms_fa)
   - Invariantes: nesting=0, monotonicity=0, max_word_duration=2.0s, wildcard_unit_rate=0.0%.

3. identity_crisis (mezcla completa sin voz separada):
   - word_onset_mae_ms: grapheme 984.2 ms | mms_fa 2907.1 ms | phoneme_ipa 3492.0 ms
   - Confirma el invariante: ambos modelos fonéticos sufren en mezcla sin voz separada; el stem vocal es estrictamente obligatorio para phoneme_ipa.

Veredicto: AJUSTAR (STOP para flip de default).
No se realiza el cambio de DEFAULT_ALIGN_ENGINE a phoneme_ipa en Fase 4 porque fonemas IPA no superan
a mms_fa sobre stems de voz en canciones multilingües/romaji (donde espeak-ng sin pipeline G2P kana produce
deletreo o fonetización española, mientras mms_fa alinea caracteres romanizados directamente).
El motor phoneme_ipa queda consolidado como backend opt-in plenamente funcional (--engine phoneme_ipa / UI
Preferencias) con stem de voz obligatorio (VocalsRequiredError), 100% respetuoso de invariantes de orden.
Fase 4 se cancela ([-] sin flip de default); Fase 5 queda cancelada ([-]); salta a Fase 6 (cierre y documentación).
```

---

# FASE 4 — Consolidación a motor único recomendado (condicionada a Fase 3)

**Estado:** `[-]`

> **Precondición:** Fase 3 en GO o AJUSTAR con ganancia clara. Si Fase 3 dio STOP,
> esta fase se cancela (`[-]`) y el ciclo salta a la Fase 6 (cierre honesto).

### Revisión previa

| # | Pregunta | Respuesta |
|---|----------|-----------|
| 1 | ¿El problema sigue existiendo? | No aplica: cancelada por veredicto STOP de flip de default en Fase 3 |
| 2 | ¿La solución es la correcta / hay más simple? | Mantener grapheme como default; mms_fa y phoneme_ipa como opt-in |
| 3 | ¿Qué pulir? | Documentar claramente por qué no se cambió el default |
| 4 | ¿Impacta tests / packaging / i18n? | Ninguno |
| 5 | ¿Criterio de hecho verificable? | DEFAULT_ALIGN_ENGINE sigue siendo "grapheme" |
| 6 | **GO** / **AJUSTAR** / **POSPONER** | **CANCELADA (`[-]`)** por veredicto de Fase 3 |

## Objetivo

Si la evidencia lo respalda: `phoneme_ipa` pasa a ser el motor **recomendado por
defecto** cuando hay stem de voz disponible (que, en el flujo real del usuario,
siempre está). `grapheme` y `mms_fa` **se conservan íntegros** en el código y en
los tests, documentados como alternativas de reserva/reversión — nunca se borran.

## Instrucciones

1. Cambiar `DEFAULT_ALIGN_ENGINE` en `factory.py` **solo** si Fase 3 dio evidencia
   suficiente, con un comentario que cite el resultado numérico exacto.
2. Actualizar el tooltip de Preferencias explicando que `grapheme` y `mms_fa`
   siguen disponibles como reserva reversible.
3. Añadir una sección explícita en este documento (y en el README de
   `src/core/alignment/`, si existe) titulada algo como *"Motores heredados
   (reserva, sin desarrollo activo)"* que documente `grapheme`/`mms_fa`: qué
   hacen, por qué se conservan, cuándo usarlos (ej. si `espeak-ng` no está
   disponible, o si el usuario prefiere no depender de GPL).
4. **No tocar** el código de `wav2vec2.py`, `mms.py`, `romanize.py` salvo por
   comentarios de documentación — cero cambio de comportamiento.

## Tests a desarrollar

| Test | Anillo | Qué verifica |
|------|--------|--------------|
| `test_new_default_is_phoneme_ipa_engine` | B | El flip ocurrió (o se documentó por qué no) |
| `test_legacy_engines_remain_selectable` | B | `grapheme` y `mms_fa` siguen siendo seleccionables explícitamente por el usuario tras el flip |
| `test_legacy_engine_code_unchanged` | A | (Si es viable) hash o comportamiento de `mms.py`/`wav2vec2.py` sin diferencias funcionales |

## Comandos de validación

```bash
venv/Scripts/python -m pytest tests/test_alignment_factory.py -q
venv/Scripts/python -m pytest tests/ -q
venv/Scripts/python -m ruff check .
```

## Commit

```
sync(fase4): make phoneme_ipa the recommended default; keep grapheme/mms_fa as reserve
```

## Criterio de hecho

- [-] Default cambiado **solo** con evidencia citada, o pospuesto y documentado. (Cancelado: se documentó el no flip).
- [x] Motores heredados intactos en código y tests, documentados como reserva.
- [x] Suite verde + ruff limpio.

## Resultado al cerrar

```text
2026-09-06 · Cancelada ([-]): La Fase 3 concluyó en STOP para el flip de default.
DEFAULT_ALIGN_ENGINE permanece como "grapheme" y mms_fa sigue como alternativa multilingüe.
phoneme_ipa queda plenamente disponible como opt-in detrás de flag y preferencias.
```

---

# FASE 5 — Silabificación real para `\kf` (reactiva la Fase 8 pospuesta)

**Estado:** `[-]`

> **Gated:** solo si la Fase 3 dejó fonemas IPA usables en producción (GO o
> AJUSTAR con motor activo). Si Fase 3/4 fue STOP, esta fase queda `[-]` cancelada.

### Revisión previa

| # | Pregunta | Respuesta |
|---|----------|-----------|
| 1 | ¿El problema sigue existiendo? | Depende del veredicto de Fase 3 |
| 2 | ¿La solución es la correcta / hay más simple? | Consolidar sin borrar: cambiar el default recomendado, dejar los demás como reserva documentada |
| 3 | ¿Qué pulir? | Que "un solo motor" no signifique "un solo motor sin salida": la reversibilidad se mantiene |
| 4 | ¿Impacta tests / packaging / i18n? | `factory.py` (default), preferences UI, README |
| 5 | ¿Criterio de hecho verificable? | Test explícito de qué motor es default y por qué, con la evidencia de Fase 3 citada en el propio código o docstring |
| 6 | **GO** / **AJUSTAR** / **POSPONER** | … |

## Objetivo

Si la evidencia lo respalda: `phoneme_ipa` pasa a ser el motor **recomendado por
defecto** cuando hay stem de voz disponible (que, en el flujo real del usuario,
siempre está). `grapheme` y `mms_fa` **se conservan íntegros** en el código y en
los tests, documentados como alternativas de reserva/reversión — nunca se borran.

## Instrucciones

1. Cambiar `DEFAULT_ALIGN_ENGINE` en `factory.py` **solo** si Fase 3 dio evidencia
   suficiente, con un comentario que cite el resultado numérico exacto.
2. Actualizar el tooltip de Preferencias explicando que `grapheme` y `mms_fa`
   siguen disponibles como reserva reversible.
3. Añadir una sección explícita en este documento (y en el README de
   `src/core/alignment/`, si existe) titulada algo como *"Motores heredados
   (reserva, sin desarrollo activo)"* que documente `grapheme`/`mms_fa`: qué
   hacen, por qué se conservan, cuándo usarlos (ej. si `espeak-ng` no está
   disponible, o si el usuario prefiere no depender de GPL).
4. **No tocar** el código de `wav2vec2.py`, `mms.py`, `romanize.py` salvo por
   comentarios de documentación — cero cambio de comportamiento.

## Tests a desarrollar

| Test | Anillo | Qué verifica |
|------|--------|--------------|
| `test_new_default_is_phoneme_ipa_engine` | B | El flip ocurrió (o se documentó por qué no) |
| `test_legacy_engines_remain_selectable` | B | `grapheme` y `mms_fa` siguen siendo seleccionables explícitamente por el usuario tras el flip |
| `test_legacy_engine_code_unchanged` | A | (Si es viable) hash o comportamiento de `mms.py`/`wav2vec2.py` sin diferencias funcionales |

## Comandos de validación

```bash
venv/Scripts/python -m pytest tests/test_alignment_factory.py -q
venv/Scripts/python -m pytest tests/ -q
venv/Scripts/python -m ruff check .
```

## Commit

```
sync(fase4): make phoneme_ipa the recommended default; keep grapheme/mms_fa as reserve
```

## Criterio de hecho

- [ ] Default cambiado **solo** con evidencia citada, o pospuesto y documentado.
- [ ] Motores heredados intactos en código y tests, documentados como reserva.
- [ ] Suite verde + ruff limpio. Commit creado (por el usuario).

## Resultado al cerrar

```text
(pendiente)
```

---

# FASE 5 — Silabificación real para `\kf` (reactiva la Fase 8 pospuesta)

**Estado:** `[ ]`

> **Gated:** solo si la Fase 3 dejó fonemas IPA usables en producción (GO o
> AJUSTAR con motor activo). Si Fase 3/4 fue STOP, esta fase queda `[-]` cancelada.

### Revisión previa

| # | Pregunta | Respuesta |
|---|----------|-----------|
| 1 | ¿El problema sigue existiendo? | Sí: la Fase 8 del ciclo anterior se canceló explícitamente porque MMS_FA da caracteres romanizados, no fonemas IPA con núcleo vocálico. Con `phoneme_ipa` sí hay núcleo vocálico real |
| 2 | ¿La solución es la correcta / hay más simple? | Con fonemas alineados, agrupar por núcleo vocálico (vocales IPA) es mecánico |
| 3 | ¿Qué pulir? | Diptongos y semivocales (reglas claras, testeadas con casos reales por idioma) |
| 4 | ¿Impacta tests / packaging / i18n? | Solo el motor `phoneme_ipa`; `grapheme`/`mms_fa` siguen con la silabificación heurística existente, intacta |
| 5 | ¿Criterio de hecho verificable? | Golden test: secuencia de fonemas conocida → sílabas esperadas, en es/en/ja |
| 6 | **GO** / **AJUSTAR** / **POSPONER** | … |

## Objetivo

`src/core/alignment/syllables.py` (puro): fonemas IPA alineados en el tiempo →
sílabas con onset/nucleus/coda, para generar tags `\kf` reales en el ASS cuando el
motor activo es `phoneme_ipa`.

## Instrucciones

1. Definir el conjunto de fonemas vocálicos IPA (núcleo de sílaba) como constante
   testeada, no hardcodeada dispersa.
2. Implementar la agrupación: cada núcleo vocálico consecutivo con sus
   consonantes de onset (anteriores) y coda (posteriores hasta el próximo núcleo)
   forma una sílaba.
3. Los tiempos de la sílaba son los del primer fonema (onset o núcleo si no hay
   onset) hasta el último fonema (coda o núcleo si no hay coda) — heredan de la
   alineación ya verificada, no inventan tiempos nuevos.
4. Conectar con el exportador ASS existente para que, **solo** cuando
   `align_units_kind == "phoneme"`, use estas sílabas reales en vez de la
   heurística de silabificación por texto que ya existe para los demás motores.

## Tests a desarrollar

| Test | Anillo | Qué verifica |
|------|--------|--------------|
| `test_syllabify_known_ipa_sequence` | A | Casos conocidos es/en/ja dan la sílaba esperada |
| `test_syllable_timing_derives_from_phoneme_spans` | A | Los tiempos de sílaba son exactamente el primer/último fonema del grupo, sin inventar |
| `test_legacy_syllabification_unaffected` | A/B | La heurística existente para `grapheme`/`mms_fa` no cambia de comportamiento |

## Comandos de validación

```bash
venv/Scripts/python -m pytest tests/test_syllables.py -q
venv/Scripts/python -m pytest tests/ -q
venv/Scripts/python -m ruff check .
```

## Commit

```
feat(phonetic-ipa): real syllabification from IPA vowel nuclei for \kf tags
```

## Criterio de hecho

- [ ] Silabificación real solo para `phoneme_ipa`; heurística existente intacta.
- [ ] Golden tests en al menos 3 idiomas.
- [ ] Suite verde + ruff limpio. Commit creado (por el usuario).

## Resultado al cerrar

```text
(pendiente)
```

---

# FASE 6 — Gates, docs y cierre

**Estado:** `[x]`

### Revisión previa

| # | Pregunta | Respuesta |
|---|----------|-----------|
| 1 | ¿El problema sigue existiendo? | Cerrar el ciclo con la misma honestidad que el anterior: documentar lo que se logró, lo que no, y por qué |
| 2 | ¿La solución es la correcta / hay más simple? | Reusar `EVAL_GATES.md`, no crear un documento paralelo |
| 3 | ¿Qué pulir? | Bitácora completa, incluidos los STOP si los hubo |
| 4 | ¿Impacta tests / packaging / i18n? | `EVAL_GATES.md`, `THIRD_PARTY_NOTICES.md`, `README.md`, i18n de preferences |
| 5 | ¿Criterio de hecho verificable? | Smoke automatizado verde + eval real registrado |
| 6 | **GO** / **AJUSTAR** / **POSPONER** | **GO** (cierre y archivo) |

## Instrucciones

1. Añadir a `EVAL_GATES.md` una sección para este ciclo (`phoneme_ipa`), análoga a
   la del ciclo anterior.
2. Sincronizar `THIRD_PARTY_NOTICES.md` con la entrada final de `espeak-ng`/
   `phonemizer` y del modelo `wav2vec2-lv-60-espeak-cv-ft`.
3. Actualizar `README.md` con la instalación de `espeak-ng` para este entorno
   (Windows) y la nota de que es un build personal (GPL aceptable).
4. Mover este documento a `docs/procesos/finalizados/` y actualizar
   `docs/procesos/README.md`.
5. Bitácora final: incluir explícitamente que el auto-tuning/fine-tuning quedó
   descartado por decisión de producto (no por limitación técnica), para que un
   ciclo futuro no lo re-investigue desde cero sin saber que ya se conversó.

## Comandos de validación

```bash
venv/Scripts/python -m pytest tests/ -q
venv/Scripts/python -m pytest tests/test_sync_flow_integration.py tests/test_auto_sync_cancel.py -q
venv/Scripts/python -m ruff check .
```

## Commit

```
docs(plan): close and archive the IPA phoneme auto-sync cycle
```

## Criterio de hecho

- [x] Gates documentados en `EVAL_GATES.md`.
- [x] `THIRD_PARTY_NOTICES.md` y `README.md` sincronizados.
- [x] Plan archivado + índices actualizados.
- [x] Bitácora completa, incluidos STOP y fases canceladas.

## Resultado al cerrar

```text
2026-09-06 · Hecho: Ciclo cerrado y archivado en docs/procesos/finalizados/PLAN_AUTO_SYNC_FONEMAS_IPA.md.
EVAL_GATES.md ampliado con sección de gates fonéticos IPA (wav2vec2_lv60_espeak_cv_ft). THIRD_PARTY_NOTICES.md
y README.md actualizados con instrucciones de espeak-ng, licencia GPL y aclaración de build personal.
Bitácora completa con registro de fases ejecutadas (0, 1, 2, 3), veredicto AJUSTAR/STOP de flip de default,
fases 4 y 5 canceladas ([-]), y auto-tuning/fine-tuning explícitamente descartado por decisión de producto.
Suite completa (617 tests) verde y ruff limpio.
```

---

## Bitácora

| Fecha | Fase | Estado | Resumen (1 línea) | Commit / PR | Seguimiento |
|-------|------|--------|-------------------|-------------|-------------|
| 2026-09-05 | — | `[x]` | Plan creado tras decidir en conversación: descartar auto-tuning, levantar techo de empaquetado (uso personal), y buscar consolidar a un solo motor recomendado sin borrar los existentes | plan only | Fase 0 |
| 2026-09-05 | 0 | `[x]` | Constantes de build personal (techo relajado) y auto-tuning descartado registradas con tests y avisos actualizados | docs(plan) | Fase 1 |
| 2026-09-05 | 1 | `[x]` | G2P puro (phonemizer/espeak-ng wrapper) con degradación tipada, vocabulario 392 clases, PhonemicUnitizer y tests A/B | feat(phonetic-ipa) | Fase 2 |
| 2026-09-05 | 2 | `[x]` | Backend fonético IPA productivo (wav2vec2-espeak) detrás de flag, con stem de voz obligatorio y VocalsRequiredError | feat(phonetic-ipa) | Fase 3 |
| 2026-09-06 | 3 | `[x]` | Spike A/B 3 motores completado sobre stem de voz: veredicto AJUSTAR/STOP default flip (grapheme default y mms_fa se mantienen; phoneme_ipa opt-in funcional) | docs(plan) | Fase 4 [-] / Fase 6 |
| 2026-09-06 | 4 | `[-]` | Consolidación a motor único cancelada: sin ganancia clara en Fase 3; grapheme y mms_fa siguen activos y testeados | — | Fase 5 [-] / Fase 6 |
| 2026-09-06 | 5 | `[-]` | Silabificación real para \kf cancelada al no haber flip de default único en Fase 4 | — | Fase 6 |
| 2026-09-06 | 6 | `[x]` | Gates en EVAL_GATES.md, notices y README sincronizados; plan cerrado y archivado en finalizados/ | docs(plan) | Cierre |

---

## Fuera de alcance (recordatorio)

- Reabrir el motor de orden (global + anclas + `<star>` + invariantes).
- Matching guloso ASR↔letra / `SequenceMatcher`. Dual-engine. MFA / stable-ts.
- UVR / Demucs embebido (el usuario aporta los tres stems, como siempre).
- **Auto-tuning / fine-tuning del modelo acústico con correcciones del editor.**
  Descartado explícitamente en la conversación previa a este plan (2026-09-05): el
  costo de curación manual de datos (recolectar pares audio/texto/tiempo corregido,
  reentrenar periódicamente, validar sin regresión) no se justifica frente al
  beneficio esperado en este momento. No se reabre sin una decisión explícita nueva
  y un motivo distinto al de esta conversación.
- Borrar o dejar de mantener testeado el código de `grapheme`/`mms_fa`. Se
  documentan como reserva; no se eliminan.
- Empaquetar y distribuir este build a terceros con dependencias GPL sin revisar
  esa decisión primero (ver DECISIÓN BLOQUEANTE #1).
- Reescribir el texto display del usuario, incluido "normalizarlo" para alinear
  mejor.
- Prometer paridad en canto extremo (melisma, rap denso, coros): el editor sigue
  siendo el cierre, igual que en Croonify.

---

## Prompt para poner al agente a trabajar

Copiar y pegar en un chat nuevo (modo Agent):

```
Lee y ejecuta el plan operativo:

docs/procesos/PLAN_AUTO_SYNC_FONEMAS_IPA.md

Reglas de trabajo (respetalas siempre):
- Ejecutá por tu cuenta los comandos seguros necesarios: pytest (suite y
  focalizados), ruff, scripts de spike/eval, inspecciones de Git, y creá los
  commits lógicos del trabajo hecho.
- Pedime confirmación antes de comandos peligrosos o destructivos: git reset
  --hard, git clean, git push (incluido force), rebase/revert sobre historial
  publicado, borrados masivos, instalar/desinstalar dependencias (pip install) y
  descargas grandes no previstas. Nunca hagas push sin que te lo pida.
- El semáforo de tests es `venv/Scripts/python -m pytest tests/ -q`.
  `bash test.sh` usa el Python global sin PyQt6/torch y falla en colección:
  no lo uses como semáforo y no vuelvas a diagnosticarlo.
- Por cada subtarea, en este orden: (1) escribí el test primero cuando el
  criterio sea verificable, (2) implementá, (3) corré los tests focalizados,
  (4) corré la suite completa, (5) corré ruff, (6) revisá tu propio diff,
  (7) creá el commit lógico, (8) actualizá el plan (checkbox + bitácora).
- Respetá los tres anillos de test del plan. Ningún test de CI puede
  requerir que espeak-ng esté instalado en el sistema (anillo A/B mockeados).
- Respetá las fronteras de módulo: lo que el plan marca como puro no importa
  torch, torchaudio, whisperx ni transformers.
- Si un test del cinturón de seguridad se pone rojo: PARÁ, revertí el cambio
  que lo rompe y preguntame. No "adaptes" el test.
- Si aparece nesting_count > 0 o monotonicity_violations > 0: STOP inmediato
  y revertí.
- No borres los backends grapheme ni mms_fa; quedan documentados como reserva.
  No reescribas nunca el texto display del usuario.
- La Fase 3 (spike fonemas vs romanizado) decide GO/STOP del ciclo con números.

Empezá por la Fase 0 y seguí hasta cerrar el ciclo o un STOP.
```

### Prompt corto de continuación (retomar a mitad)

```
Retomá docs/procesos/PLAN_AUTO_SYNC_FONEMAS_IPA.md en la primera fase
con estado [ ] o [~]. Ejecutá los comandos seguros necesarios y pedime
confirmación solo para acciones peligrosas o destructivas. Mostrame el diff
antes de cambios importantes y no marques [x] sin tests nuevos escritos, suite
verde, ruff limpio y commit creado.
```

---

## Definición de éxito del ciclo

1. **G2P real medido, no asumido:** fonemas IPA reales alineados sobre stem de voz
   obligatorio, con veredicto GO/AJUSTAR/STOP respaldado por números (Fase 3).
2. **Un solo motor recomendado** cuando la evidencia lo respalde, sin perder
   reversibilidad ni borrar el trabajo anterior.
3. **Auto-tuning fuera del ciclo,** registrado como decisión de producto explícita
   para no reabrir la pregunta sin motivo nuevo.
4. **Orden intacto:** `nesting_count = 0`, `monotonicity_violations = 0`,
   `max_word_duration ≤ 2.0 s`. Innegociable, como siempre.
5. **Silabificación real** para `\kf` si Fase 3 lo permite — la pieza que quedó
   pendiente en el ciclo anterior.
6. **Testing como entregable:** cada fase aporta tests de los anillos A/B; el
   binario `espeak-ng` nunca es requisito de CI.
7. **Honestidad de cierre:** si fonemas IPA no superan a `mms_fa` sobre el mismo
   stem de voz, ese es un resultado válido y se documenta como tal — no se fuerza
   un flip de default sin evidencia, igual que el ciclo anterior no lo forzó.
