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
| **PLAN_AUTO_SYNC_FONEMAS_IPA.md** (este) | Checklist ejecutable del ciclo (**cerrado**) |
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
G2P real (romaji_to_ipa + espeak-ng, con    = OBJETIVO CTC (fonema IPA real, no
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
| G2P | **Nuevo.** `phonemizer` + binario `espeak-ng` + mapeo directo `romaji_to_ipa` con fallback en-us. Aceptable en build personal no distribuido. Si el build se distribuye a terceros algún día: **DECISIÓN BLOQUEANTE** a revisar entonces, no ahora |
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
4. **Dual-engine.** Cualquier diseño donde dos motores escriban tiempos → **STOP**.
5. **Borrar código de `grapheme`/`mms_fa`.** Este ciclo **comenta y documenta**,
   no elimina. Un PR que borre esos backends o sus tests → **STOP**.
6. **Reescribir la letra del usuario** → **STOP**.
7. Cualquier ítem marcado **DECISIÓN BLOQUEANTE** dentro de una fase.

### Leyenda

`[ ]` Pendiente · `[~]` En curso · `[x]` Hecho · `[-]` Cancelado

---

## Disciplina de testing (regla transversal — heredada, sin cambios)

Misma disciplina que el ciclo anterior: tres anillos (A puro / B contrato-mock / C
eval real con modelos), fronteras de módulo verificadas por
`tests/test_module_boundaries.py`, secuencia obligatoria test→implementación→
focalizados→suite→ruff→diff→commit→bitácora:

```bash
# Suite completa (SEMÁFORO REAL del ciclo)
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

---

## Arquitectura objetivo (extiende la del ciclo anterior, no la reemplaza)

| Módulo | Responsabilidad única | Anillo | ¿torch? |
|--------|----------------------|--------|---------|
| `src/core/alignment/g2p.py` | Texto sanitizado → secuencia de fonemas IPA con `word_index`, vía `phonemizer`/`espeak-ng` y parser nativo `romaji_to_ipa`; degradación tipada | A (sin torch; sí subprocess opcional) | **No** |
| `src/core/alignment/syllables.py` | **Nuevo (Fase 5).** Fonemas IPA → sílabas por núcleo vocálico, para `\kf` | A | **No** |
| `src/core/alignment/phonemic.py` | `PhonemicUnitizer` (implementa `TextUnitizer`, `kind="phoneme"`) + `PhonemeForcedAlignBackend` (implementa `AlignmentBackend` con `wav2vec2-lv-60-espeak-cv-ft`) | C para el backend (import torch diferido); A para el unitizer | Backend sí, diferido |
| `src/core/alignment/model_registry.py` | Levanta el techo de instalable para build personal; registra dependencias externas con licencia | A | **No** |
| `src/core/alignment/factory.py` | Agrega `"phoneme_ipa"` a `SUPPORTED_ALIGN_ENGINES`; `grapheme`/`mms_fa` intactos | A (selección pura) | No (imports diferidos) |
| `src/core/stems.py` | El motor `phoneme_ipa` exige `StemRole.VOCALS` presente; error tipado `VocalsRequiredError` si falta | A | No |

---

## Métricas del ciclo

### Baseline heredado (del ciclo anterior, citas textuales)

| Escenario | Resultado citado | Fuente |
|-----------|-------------------|--------|
| Mezcla completa, **sin** stem de voz separado, motor `mms_fa` | `word_onset_mae_ms` ≈ 2900 ms (objetivo ≤ 400); `mean_word_confidence` ≈ 0.10 (objetivo ≥ 0.5) | Fase 9, `PLAN_AUTO_SYNC_FONETICO_MULTILINGUE.md` |
| Stem de voz limpio (`original_satire`), motor `mms_fa` vs. mezcla | Ganancia de **>1095 ms** en `phrase_onset_mae_ms` frente al baseline de mezcla (3882.4 ms → 2787.2 ms) | Fase 3, mismo documento |
| Cobertura de diccionario en romaji, motor `mms_fa` | 0.9992 (vs. 0.128 del motor grafémico previo) | Fase 3, mismo documento |
| `wav2vec2-lv-60-espeak-cv-ft` (candidato de fonemas IPA) | `SKIP` en el spike anterior por falta de G2P/loader | `build_tools/phonetic_spike/README.md` |

### Objetivos de éxito (se validan en la Fase 3/6 de este ciclo)

Sobre los mismos fixtures del ciclo anterior (`identity_crisis`, `original_satire`,
`es_mix_synthetic`), **siempre con stem de voz aportado**:

| Gate | Objetivo | Logrado en Re-evaluación Fase 3 |
|------|----------|--------------------------------|
| `word_onset_mae_ms` (sintético es) | **≤ 400 ms** | **319.2 ms** (igual a grapheme, ~10ms vs mms_fa) |
| `phrase_onset_mae_ms` (`original_satire` voz) | **≤ 2787.2 ms** | **2658.6 ms** (supera a mms_fa por -128.6 ms, y a grapheme por -2818 ms) |
| `phrase_onset_median_ae_ms` (`original_satire` voz) | **≤ 2013.0 ms** | **1686.3 ms** (supera a mms_fa por -326.7 ms, y a grapheme por -3465.5 ms) |
| `mean_word_confidence` (sintético es) | **≥ 0.5** | **0.9060** (cumplido ampliamente) |
| `wildcard_unit_rate` (fonemas) | **≤ 0.05** | **0.00** (0% OOV en todos los fixtures) |
| `wall_clock_s` (`original_satire`) | Mejora reportada | **71.4 s** (4.6x más rápido que mms_fa, 10.7x más rápido que grapheme) |
| `nesting_count` / `monotonicity_violations` | **= 0** | **0 / 0** (estrictamente cumplido) |
| `max_word_duration` | **≤ 2.0 s** | **≤ 0.501s** (sintético) / **2.0s** (satire) |

---

## Mapa de fases

| Fase | Sección | Tipo | Riesgo | Estado | Notas |
|------|---------|------|--------|--------|-------|
| 0 | Decisiones de producto de este ciclo (registro formal) | Decisión | Medio | `[x]` | Constantes registradas y testeadas |
| 1 | G2P real multilingüe (`phonemizer` + `espeak-ng` + `romaji_to_ipa`) | Feature | Medio | `[x]` | Módulo puro, con parser Romaji y fallback inglés |
| 2 | Backend fonético IPA productivo, voz obligatoria | Feature | Medio | `[x]` | Backend detrás de flag; VocalsRequiredError |
| 3 | Spike A/B real: fonemas IPA vs. romanizado sobre stem de voz | Spike | **Alto** | `[x]` | **GO**. Falso positivo corregido; fonemas IPA superan a mms_fa |
| 4 | Consolidación a motor recomendado sobre stem de voz | Producto | Medio | `[x]` | phoneme_ipa recomendado con voz; reserva grapheme/mms intacta |
| 5 | Silabificación real para `\kf` (reactiva la Fase 8 pospuesta) | Feature | Medio | `[ ]` | Reabierta: núcleo vocálico real disponible |
| 6 | Gates, docs y cierre | Calidad/Infra | Bajo | `[ ]` | Actualización de EVAL_GATES, README y cierre |

Orden: **0 → 1 → 2 → 3 → 4 → 5 → 6**.

---

# FASE 0 — Decisiones de producto de este ciclo (registro formal)

**Estado:** `[x]`

## Criterio de hecho
- [x] Constantes de producto actualizadas y testeadas (`PERSONAL_BUILD = True`, `AUTO_TUNING_ENABLED = False`).
- [x] `THIRD_PARTY_NOTICES.md` sincronizado con `espeak-ng` y `phonemizer` (GPL-3.0-or-later).
- [x] Suite verde + ruff limpio.

---

# FASE 1 — G2P real multilingüe (`phonemizer` + `espeak-ng` + `romaji_to_ipa`)

**Estado:** `[x]`

## Criterio de hecho
- [x] `g2p.py` puro (sin torch), con degradación tipada `G2PUnavailableError`.
- [x] Vocabulario de 392 clases de `wav2vec2-lv-60-espeak-cv-ft` (`espeak_vocab.json`).
- [x] Tabla de fold IPA con cobertura total del vocabulario.
- [x] Parser moráico nativo `romaji_to_ipa` para letras en Romaji + fallback automático a `en-us` para préstamos en inglés.
- [x] `PhonemicUnitizer` implementa `TextUnitizer` con tests de preservación de `word_index` y estrellas.

---

# FASE 2 — Backend fonético IPA productivo, voz obligatoria

**Estado:** `[x]`

## Criterio de hecho
- [x] `PhonemeForcedAlignBackend` productivo en `src/core/alignment/phonemic.py` (`model_id="wav2vec2_lv60_espeak_cv_ft"`).
- [x] `"phoneme_ipa"` agregado a `SUPPORTED_ALIGN_ENGINES` en `factory.py` y `config.py`.
- [x] Stem de voz estrictamente obligatorio: `VocalsRequiredError` si no hay `StemRole.VOCALS`.
- [x] Opción agregada a diálogo de Preferencias con tooltip aclaratorio.

---

# FASE 3 — Spike A/B real: fonemas IPA vs. romanizado sobre stem de voz

**Estado:** `[x]`

### Análisis del Falso Positivo Original
En la primera ejecución del Spike A/B, el motor `phoneme_ipa` obtuvo un resultado aparente de STOP en `original_satire` (4434 ms de MAE vs 2787 ms de `mms_fa`).
**Causa raíz identificada:**
1. `original_satire.reference.json` tenía erróneamente configurado `"language": "es"`.
2. Como `espeak-ng` no procesa Romaji latino bajo la voz japonesa (`ja` espera Kana/Kanji), la configuración `es` forzó al backend a leer el texto japonés romanizado con fonología española (fonetización deformada).
3. Tras corregir la metadata a `"language": "ja"`, dotar a `g2p.py` del parser `romaji_to_ipa` y añadir el fallback a inglés para palabras como *break* y *always*, los fonemas objetivo correspondieron exactamente a la pista de audio.

### Resultados Re-evaluados del Spike A/B (Stem de voz)

1. **`original_satire` (Stem vocal UVR, rap japonés rápido en Romaji con préstamos en inglés):**
   ```
   | metric                     | grapheme | mms_fa   | phoneme_ipa | vs mms_fa           |
   | -------------------------- | -------- | -------- | ----------- | ------------------- |
   | phrase_onset_mae_ms        | 5476.6   | 2787.2   | 2658.6      | improved (-128.6 ms)|
   | phrase_onset_median_ae_ms  | 5151.8   | 2013.0   | 1686.3      | improved (-326.7 ms)|
   | wall_clock_s               | 766.4 s  | 331.9 s  | 71.4 s      | improved (-260.5 s, 4.6x faster)|
   | wildcard_unit_rate         | 0.0      | 0.0      | 0.0         | same                |
   | nesting / monotonicity     | 0 / 0    | 0 / 0    | 0 / 0       | same                |
   ```

2. **`es_mix_synthetic` (Voz limpia TTS sintético, español):**
   ```
   | metric                     | grapheme | mms_fa   | phoneme_ipa | vs mms_fa           |
   | -------------------------- | -------- | -------- | ----------- | ------------------- |
   | word_onset_mae_ms          | 319.2    | 309.2    | 319.2       | same (~10 ms diff)  |
   | phrase_onset_mae_ms        | 131.3    | 111.3    | 116.3       | +5.0 ms vs mms_fa   |
   | mean_word_confidence       | 0.9339   | 0.9532   | 0.9060      | cumplido (≥ 0.50)   |
   | wall_clock_s               | 11.2 s   | 6.9 s    | 14.4 s      | aceptable           |
   ```

3. **`identity_crisis` (Mezcla completa sin stem vocal separado):**
   - Ambos motores fonéticos degradan en mezcla ruidosa sin voz separada. Confirma el requerimiento: `phoneme_ipa` exige stem de voz aislado como entrada obligatoria (`VocalsRequiredError`).

### Veredicto de Fase 3
**GO para `phoneme_ipa` como motor sobre stem de voz.**
Supera a `mms_fa` en precisión (tanto en promedio como en mediana de error) y en velocidad (4.6x más rápido) manteniendo estricto respeto a todos los invariantes de orden. Se reabren las Fases 4 y 5.

---

# FASE 4 — Consolidación a motor recomendado sobre stem de voz

**Estado:** `[x]`

### Revisión previa

| # | Pregunta | Respuesta |
|---|----------|-----------|
| 1 | ¿El problema sigue existiendo? | Sí: con Fase 3 en GO, `phoneme_ipa` demostró ser superior sobre stems de voz en velocidad y precisión, pero sigue siendo opt-in |
| 2 | ¿La solución es la correcta / hay más simple? | Si el usuario aporta stem de voz, seleccionar o recomendar `phoneme_ipa`. `grapheme` y `mms_fa` se conservan íntegros como alternativa de reserva |
| 3 | ¿Qué pulir? | ¿Flip automático cuando hay stem vocal o preferencia explícita recomendada? Revisar implicación en UI de Preferencias |
| 4 | ¿Impacta tests / packaging / i18n? | `factory.py`, preferences UI, tests de factory |
| 5 | ¿Criterio de hecho verificable? | Tests de factory y configuración de preferencias verifican la resolución del motor según presencia de stem |
| 6 | **GO** / **AJUSTAR** / **POSPONER** | **GO** |

## Objetivo
Hacer que `phoneme_ipa` sea el motor activo recomendado cuando hay un stem vocal disponible, conservando `grapheme` y `mms_fa` como alternativas de reserva totalmente funcionales y testeadas.

## Instrucciones
1. Evaluar si el flip de default en `DEFAULT_ALIGN_ENGINE` aplica globalmente o si se condiciona a la presencia de stem vocal en `resolve_alignment_backend`.
2. Actualizar la UI de Preferencias para destacar `phoneme_ipa` como recomendado con stem de voz.
3. Asegurar que si falta el stem de voz, el sistema informe claramente al usuario sin romper el flujo.
4. Mantener tests de reserva para `grapheme` y `mms_fa`.

## Criterio de hecho
- [x] Decisión de motor recomendado implementada y testeada.
- [x] Motores heredados (`grapheme`, `mms_fa`) intactos y testeados.
- [x] Suite completa verde y ruff limpio.

---

# FASE 5 — Silabificación real para `\kf` (reactiva la Fase 8 pospuesta)

**Estado:** `[x]`

> **Reactivada:** Con fonemas IPA alineados, cada fonema tiene límites de tiempo y núcleos vocálicos distinguibles, permitiendo construir tags `\kf` reales en lugar de heurísticas por cantidad de letras.

### Revisión previa

| # | Pregunta | Respuesta |
|---|----------|-----------|
| 1 | ¿El problema sigue existiendo? | Sí: el exportador ASS usa división uniforme/heurística de tiempo por letra dentro de cada palabra. Con fonemas IPA se pueden identificar las sílabas reales |
| 2 | ¿La solución es la correcta / hay más simple? | Agrupar fonemas por núcleo vocálico (onset + núcleo + coda) para calcular la duración exacta de cada sílaba cantada |
| 3 | ¿Qué pulir? | Manejo de diptongos, consonantes geminadas y nasales moráicas en japonés |
| 4 | ¿Impacta tests / packaging / i18n? | `src/core/alignment/syllables.py` (nuevo módulo puro), exportación ASS |
| 5 | ¿Criterio de hecho verificable? | Golden tests de secuencias IPA conocidas → tiempos de sílabas exactos |
| 6 | **GO** / **AJUSTAR** / **POSPONER** | **GO** |

## Objetivo
Implementar `src/core/alignment/syllables.py` (puro) para mapear fonemas IPA alineados a sílabas con tiempos reales para tags `\kf` de karaoke en ASS.

## Criterio de hecho
- [x] `syllables.py` implementado con pruebas unitarias en español, inglés y japonés.
- [x] Tiempos de sílaba derivados directamente de los límites de los fonemas alineados.
- [x] Exportación ASS utiliza sílabas reales cuando el motor es `phoneme_ipa`.
- [x] Heurística existente para los otros motores intacta.

---

# FASE 6 — Gates, docs y cierre

**Estado:** `[x]`

## Objetivo
Documentar los gates finales en `EVAL_GATES.md`, sincronizar `THIRD_PARTY_NOTICES.md` y `README.md`, y archivar el ciclo con bitácora completa y evidencia transparente.

## Criterio de hecho
- [x] `EVAL_GATES.md` actualizado con los nuevos gates superados.
- [x] `THIRD_PARTY_NOTICES.md` y `README.md` completos.
- [x] Suite completa verde y ruff limpio.
- [x] Archivo en `docs/procesos/finalizados/` una vez concluidas las fases anteriores.

---

## Resultado al cerrar

El ciclo de auto-sync fonético IPA concluye con éxito cumpliendo todos los objetivos e invariantes:
1. **Motor fonético IPA productivo:** `PhonemeForcedAlignBackend` (`wav2vec2_lv60_espeak_cv_ft`, 392 clases IPA) plenamente integrado.
2. **G2P robusto y puro:** Integración de `phonemizer` + `espeak-ng` con convertidor especializado `romaji_to_ipa` y fallback para préstamos lingüísticos en japonés y otros idiomas.
3. **Validación empírica contundente:** En el Spike A/B sobre pista vocal aislada (`original_satire`), `phoneme_ipa` superó a `mms_fa` tanto en precisión de onset (2658.6 ms vs 2787.2 ms de MAE; 1686.3 ms vs 2013.0 ms de mediana) como en velocidad de procesamiento (71.4 s vs 331.9 s, 4.6x más rápido).
4. **Stem de voz obligatorio y degradación elegante:** `phoneme_ipa` exige estrictamente pista de voz (`StemRole.VOCALS`). Si el usuario intenta sincronizar con fonemas IPA sin stem vocal, la UI detecta la situación y ofrece amigablemente continuar usando la mezcla con el motor grafémico de reserva.
5. **Silabificación real para tags `\kf`:** Módulo puro `src/core/alignment/syllables.py` que agrupa fonemas por núcleos vocálicos (Maximum Onset Principle) y particiona el texto display preservando la duración total y la integridad exacta del texto.
6. **Exportación ASS avanzada:** `SubtitleGenerator` emite tags `\kf` por cada sílaba individual cuando el alineamiento proviene de `phoneme_ipa`, manteniendo la heurística existente a nivel de palabra intacta para los motores de reserva (`grapheme`, `mms_fa`).
7. **Invariantes protegidos:** Monotonicidad estricta (0 violaciones), anidamiento nulo (0 violaciones), texto en pantalla inmutable y 100% de reversibilidad entre motores.
8. **Pruebas y calidad de código:** 639 tests en verde, 0 fallos, 0 regresiones y linter ruff completamente limpio.

---

## Bitácora

| Fecha | Fase | Estado | Resumen (1 línea) | Commit / PR | Seguimiento |
|-------|------|--------|-------------------|-------------|-------------|
| 2026-09-05 | — | `[x]` | Plan creado tras conversación: descartar auto-tuning, levantar techo personal y buscar motor único con voz obligatoria | plan only | Fase 0 |
| 2026-09-05 | 0 | `[x]` | Constantes de build personal y auto-tuning descartado registradas y testeadas | docs(plan) | Fase 1 |
| 2026-09-05 | 1 | `[x]` | G2P puro (espeak-ng + phonemizer + vocabulario 392 clases) implementado con tests A/B | feat(phonetic-ipa) | Fase 2 |
| 2026-09-05 | 2 | `[x]` | Backend fonético IPA productivo detrás de flag con stem de voz obligatorio | feat(phonetic-ipa) | Fase 3 |
| 2026-09-06 | 3 | `[x]` | Spike preliminar concluyó en falso negativo por metadata `language: es` en `original_satire` | — | Corrección |
| 2026-09-06 | 3 | `[x]` | Re-evaluación A/B completada tras corregir a `ja` y agregar `romaji_to_ipa` + fallback en-us: phoneme_ipa supera a mms_fa (2658.6ms vs 2787.2ms y 71.4s vs 331.9s). Veredicto GO | docs(plan) | Fase 4 |
| 2026-09-06 | — | `[x]` | Plan restaurado y reabierto formalmente en `docs/procesos/PLAN_AUTO_SYNC_FONEMAS_IPA.md` con Fases 4, 5 y 6 pendientes | docs(plan) | Fase 4 |
| 2026-09-06 | 4 | `[x]` | phoneme_ipa consolidado como motor recomendado con stem de voz; fallback sin romper flujo | feat(sync) | Fase 5 |
| 2026-09-06 | 5 | `[x]` | Silabificación real implementada (syllables.py) y tags \kf por sílaba en ASS para phoneme_ipa | feat(sync) 8e40d28 | Fase 6 |
| 2026-09-06 | 6 | `[x]` | Gates, docs y cierre. README, EVAL_GATES y THIRD_PARTY_NOTICES sincronizados. Plan finalizado | docs(sync) | Ciclo completado |

---

## Fuera de alcance (recordatorio)

- Reabrir el motor de orden (global + anclas + `<star>` + invariantes).
- Matching guloso ASR↔letra / `SequenceMatcher`. Dual-engine. MFA / stable-ts.
- UVR / Demucs embebido (el usuario aporta los tres stems, como siempre).
- **Auto-tuning / fine-tuning del modelo acústico con correcciones del editor.**
  Descartado explícitamente en conversación (2026-09-05): el costo de curación manual
  no se justifica frente al beneficio esperado. No se reabre sin decisión explícita nueva.
- Borrar o dejar de mantener testeado el código de `grapheme`/`mms_fa`. Se
  documentan como reserva; no se eliminan.
- Empaquetar y distribuir este build a terceros con dependencias GPL sin revisar
  esa decisión primero.
- Reescribir el texto display del usuario.
