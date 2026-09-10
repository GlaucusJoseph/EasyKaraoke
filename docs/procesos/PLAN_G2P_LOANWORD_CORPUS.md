# Plan — G2P: loanwords japonés + delta timing en corpus

Documento operativo para corregir **dos bugs de fonética confirmados** en `g2p.py`
que causan correcciones manuales repetidas, y para **activar la métrica
`delta_timing_mean_ms`** en el corpus analyzer (hoy siempre `n/a`).

Nace del análisis del corpus `OriginalSatireKaraoke2` (sep 2026) con 4 runs de
Auto-Sync: `correction_rate_mean=0.114` sobre el único motor activo
(`phoneme_ipa`, `lang=ja`). Los 10 bloques manuales en el último run se dividían
en **anclas por diseño** (primeros bloques del intro, colocadas intencionalmente) y
**fallos reales del motor** en el medio y fin de canción. De esos fallos reales, al
menos dos tienen causa raíz mecánica en G2P:

1. **`bye` falso positivo en romaji:** `"bye"` está en `_ROMAJI_MORA_MAP` como la
   combinación びぇ → `["b","j","e"]`. En inglés la pronunciación es `/baɪ/`.
   El bloque `"By Bye Bye Bye BY bye bye bye"` (id 83) se fonemi mal en los tokens
   "Bye"/"bye" y necesita corrección manual en ambas versiones del proyecto.

2. **Abreviatura `O.A` parseada como romaji:** `sanitize_text_for_ctc("O.A")`
   devuelve `"O A"` (el punto se reemplaza por espacio). Eso hace que
   `romaji_to_ipa("O A")` lo parsee como dos vocales japonesas `["o","a"]` en lugar
   de fallar y derivar a `en-us`. El bloque `"Bareru futei ni wa O.A"` (id 16)
   queda mal alineado en el token final.

3. **`delta_timing_mean_ms = n/a` en todos los proyectos:** la función
   `_delta_timing_mean_ms` en `corpus_analyze.py` busca `start_time`/`start` en los
   bloques del sync report, pero el formato real no incluye esos campos. El KPI no
   puede medir qué tan lejos estaba el auto de la corrección manual.

El plan es quirúrgico: **mínimo código, máximo test**, sin reabrir el motor de
alineación global ni tocar invariantes de orden.

**Documentos relacionados**

| Documento | Rol |
|-----------|-----|
| **PLAN_G2P_LOANWORD_CORPUS.md** (este) | Checklist ejecutable del ciclo |
| [PLAN_AUTO_SYNC_FONETICO_MULTILINGUE.md](finalizados/PLAN_AUTO_SYNC_FONETICO_MULTILINGUE.md) | Ciclo previo: construyó `romaji_to_ipa` y el fallback `en-us` que este plan corrige |
| [CORPUS_ANALISIS.md](CORPUS_ANALISIS.md) | Guía del corpus loop; KPI `correction_rate` |
| `src/core/alignment/g2p.py` | Módulo con los bugs |
| `build_tools/corpus_analyze.py` | Analizador con el KPI de delta |
| `tests/test_g2p.py` | Tests unitarios del G2P (anillo A) |
| `tests/test_corpus_analyze.py` | Tests del analizador (anillo A) |

---

## Camino fijo

```
Corpus OriginalSatireKaraoke(2): 83 bloques · phoneme_ipa · ja · correction_rate ~0.11
  ↓
Bug 1: bye en mora map      →  romaji_to_ipa("bye") = ["b","j","e"]  (debe ser None)
Bug 2: O.A → "o a" romaji   →  text_to_ipa("O.A", "ja") = ["o","a"] (debe ser ["o","eɪ"] vía en-us)
Bug 3: delta_timing_mean_ms →  corpus_analyze no puede calcular la distancia auto↔manual
  ↓
Fixes quirúrgicos en g2p.py + auto_sync.py + corpus_analyze.py
Sin cambios al motor de orden, anclas, invariantes ni modelo acústico
  ↓
Nuevo sync del proyecto de referencia → correction_rate esperado ≈ 0.06–0.08
```

| Qué | Decisión fijada |
|-----|----------------|
| Motor de orden (global + anclas + `<star>` + invariantes) | **Intacto. No se reabre.** |
| Letra del usuario | **Sagrada.** Jamás se reescribe ni normaliza. |
| Fallback `en-us` para préstamos | **Camino ya existente**; este plan solo lo activa correctamente. |
| `romaji_to_ipa` y `sanitize_text_for_ctc` | Se corrigen; sus contratos públicos NO cambian. |
| Dual-engine / matching guloso | **PROHIBIDO** (heredado). |

---

## Cómo usar este documento (autonomía del agente)

### Regla del usuario (PRIORITARIA)

> El agente ejecuta por su cuenta los comandos **seguros y reversibles**:
> `pytest` (suite y focalizados), `ruff`, scripts de corpus/eval, inspecciones de
> Git (`status`, `diff`, `log`, `show`) y **crea commits lógicos** del trabajo
> realizado.
>
> El agente **debe pedir confirmación** antes de: `git reset --hard`, `git clean`,
> `git push` (incluido `--force`), `git rebase`/`git revert` sobre historial
> publicado, borrados masivos, instalación/desinstalación de paquetes en
> `requirements.txt`, y descargas pesadas no previstas.
>
> Si un comando seguro falla por permisos, red o una decisión de producto:
> informar y detenerse. **No** inventar un rodeo.

### Qué puede hacer el agente sin preguntar

- Crear/editar código, tests y docs de este ciclo.
- Ejecutar tests focalizados, la suite completa, `ruff` y `corpus_analyze.py`.
- **Crear commits lógicos** por fase (nunca `push`).
- **Avanzar a la siguiente fase** cuando el Criterio de hecho esté cumplido y
  *Resultado al cerrar* + *Bitácora* estén rellenados.
- Actualizar este plan (`[ ]` / `[~]` / `[x]` / `[-]`, bitácora, desvíos).
- Escribir tests adicionales por su cuenta para blindar invariantes descubiertos.

### Cuándo **debe detenerse** (DECISIÓN BLOQUEANTE)

1. **Test existente en rojo.** Si `tests/test_g2p.py`, `tests/test_phonemic_backend.py`,
   `tests/test_auto_sync*.py`, `tests/test_alignment_backend.py`,
   `tests/test_sync_invariants.py` o `tests/test_corpus_analyze.py` se ponen en rojo
   por un cambio de este plan: **parar, revertir, consultar**. No adaptar el test
   existente.
2. **Regresión de orden.** Cualquier violación de monotonía o anidamiento → STOP.
3. **Reescribir letra del usuario** para mejorar G2P → STOP.
4. **Dual-engine / matching guloso** → STOP.
5. **Comportamiento de `text_to_ipa` en idiomas distintos de `ja` cambia** debido
   a los fixes → STOP y revisar el alcance.
6. **`delta_timing_mean_ms`** requiere cambiar el contrato público del sync report de
   forma incompatible con downstream → STOP y diseñar versionado.
7. Cualquier ítem marcado **DECISIÓN BLOQUEANTE** dentro de una fase.

Si no es bloqueante: decidir, documentar el desvío, seguir.

### Ritual — Revisión previa (por fase)

| # | Pregunta | Respuesta |
|---|----------|-----------|
| 1 | ¿El problema sigue existiendo en el código actual? | … |
| 2 | ¿La solución propuesta es la más simple? | … |
| 3 | ¿Impacta idiomas distintos de `ja`? ¿Otros tests? | … |
| 4 | ¿Criterio de hecho verificable antes de empezar? | … |
| 5 | **GO** / **AJUSTAR** / **POSPONER** | … |

### Ritual — Resultado al cerrar (por fase)

Fecha/commit · Hecho · Desvíos · Validación · Deja para después · Contexto para la siguiente.

### Leyenda

`[ ]` Pendiente · `[~]` En curso · `[x]` Hecho · `[-]` Cancelado

---

## Disciplina de testing (transversal)

### Los tres anillos

| Anillo | Qué cubre | Dependencias | CI | Velocidad |
|--------|-----------|-------------|----|-----------| 
| **A — Puro** | Lógica G2P, romaji, corpus analyze. Sin red, sin GPU, sin modelos. | numpy como mucho | **Sí, siempre** | ms |
| **B — Mock/contrato** | Motor completo con backend inyectado; sync report con campos nuevos | Sin torch real | **Sí, siempre** | < 1 s |
| **C — Eval real** | Modelos reales, audio local | torch + audio + modelos | **No.** Opt-in, `SKIP` limpio | min |

**Regla dura:** A y B no descargan modelos, no tocan red, no requieren GPU.

### Secuencia obligatoria por subtarea

1. **Test primero** cuando el criterio es verificable.
2. Implementar hasta que el test pase.
3. Tests focalizados de la fase.
4. Suite completa.
5. `ruff`.
6. `git diff` propio antes de commitear.
7. Commit lógico.
8. Actualizar este plan (checkbox + bitácora).

### Comandos canónicos

```bash
# Suite completa (SEMÁFORO)
venv/Scripts/python -m pytest tests/ -q

# Tests focalizados de este plan
venv/Scripts/python -m pytest tests/test_g2p.py tests/test_corpus_analyze.py -v

# Cinturón de seguridad del motor (correr en cada fase)
venv/Scripts/python -m pytest \
  tests/test_auto_sync.py \
  tests/test_auto_sync_anchors_explicit.py \
  tests/test_auto_sync_metrics.py \
  tests/test_alignment_backend.py \
  tests/test_sync_invariants.py \
  tests/test_phonemic_backend.py \
  -q

# Lint
venv/Scripts/python -m ruff check .

# Corpus (requiere proyectos locales con audio)
venv/Scripts/python build_tools/corpus_analyze.py
```

> **Recordatorio heredado:** `bash test.sh` usa el Python global sin PyQt6/torch y
> falla en colección. **No** usarlo como semáforo. No diagnosticar ese fallo.

### Convención de commits

| Prefijo | Uso |
|---------|-----|
| `fix(g2p): …` | Corrección en `g2p.py` |
| `fix(corpus): …` | Corrección en `corpus_analyze.py` |
| `fix(sync-report): …` | Corrección en el sidecar del sync report |
| `test(g2p): …` | Tests nuevos de G2P aislados del fix (raro) |
| `docs(plan): …` | Actualización de este plan |

El test viaja en el mismo commit que la implementación que valida.

---

## Cinturón de seguridad (tests que NO pueden ponerse rojos)

| Test | Qué protege |
|------|-------------|
| `tests/test_g2p.py::TestRomajiToIPA::test_romaji_to_ipa_matches_japanese_phonology` | Romaji japonés legítimo sigue funcionando |
| `tests/test_g2p.py::TestRomajiToIPA::test_romaji_to_ipa_rejects_english_words` | Palabras inglesas siguen retornando None |
| `tests/test_g2p.py::TestPhonemicUnitizer::test_g2p_preserves_word_index` | El unitizador mantiene `block_id`/`word_index` |
| `tests/test_g2p.py::TestG2PContractsAndDegradation` | Contratos de error tipado intactos |
| `tests/test_phonemic_backend.py` | Backend fonético completo |
| `tests/test_auto_sync_metrics.py` | Reporte de calidad del sync |
| `tests/test_sync_invariants.py` | Monotonía y no-anidamiento |
| `tests/test_corpus_analyze.py::test_correction_rate_and_summary_without_sync_report` | Analizador base |

---

## Fases

---

### Fase 0 — Diagnóstico verificable: tests que capturan el estado actual roto

**Motivación:** antes de tocar código, escribir tests de anillo A que:
(a) documentan el comportamiento ACTUAL incorrecto, y
(b) pasarán en verde exactamente cuando los bugs estén corregidos.
Esto da un gate mecánico y un historial exacto del before/after.

#### Ritual previo

| # | Pregunta | Respuesta |
|---|----------|-----------|
| 1 | ¿Los bugs son reproducibles con el código actual? | Sí (analizado manualmente) |
| 2 | ¿Hay riesgo de falso positivo en los tests nuevos? | No: son aserciones directas sobre funciones puras |
| 3 | ¿Impacta idiomas distintos de `ja`? | No: los tests son específicos a `ja` |
| 4 | Criterio de hecho | Tests nuevos en `test_g2p.py` y `test_corpus_analyze.py` corren sin error (aunque fallen las aserciones que prueban el bug); suite completa sin regresiones |
| 5 | GO | ✓ |

#### Subtareas

- [x] **0.1 — Verificar bug `bye` manualmente**

  Confirmar en consola / test temporal que el comportamiento actual es el esperado:

  ```python
  from src.core.alignment.g2p import romaji_to_ipa
  assert romaji_to_ipa("bye") == ["b", "j", "e"]   # bug presente
  assert romaji_to_ipa("Bye") == ["b", "j", "e"]   # idem (lowercase interno)
  ```

  Si la aserción falla (el bug ya fue corregido de alguna forma), documentarlo y
  saltar a Fase 1 directamente.

  > **Verificado 2026-09-09:** `romaji_to_ipa("bye")` = `["b","j","e"]` (bug presente).

- [x] **0.2 — Verificar bug `O.A` manualmente**

  ```python
  from src.core.alignment.g2p import text_to_ipa
  result = text_to_ipa("O.A", language="ja")
  # Bug: retorna ["o", "a"] porque sanitize convierte "O.A" → "O A" → dos vocales romaji
  assert result == ["o", "a"]
  ```

  Si espeak-ng no está disponible en el entorno de test, verificarlo a través de los
  helpers de mock o inspeccionando el camino de código lógicamente (ver 0.3).

  > **Verificado 2026-09-09:** `sanitize("O.A")="O A"`; `text_to_ipa("O.A","ja")=["o","a"]` (bug presente).

- [x] **0.3 — Escribir tests de regresión en `tests/test_g2p.py`**

  Agregar al final de la clase `TestRomajiToIPA`:

  ```python
  def test_romaji_to_ipa_rejects_bye_as_english(self):
      """'bye' must return None so en-us fallback handles it, not romaji びぇ."""
      # Currently FAILS: returns ["b", "j", "e"] (mora map entry for びぇ)
      # Will PASS after removing "bye" from _ROMAJI_MORA_MAP
      self.assertIsNone(romaji_to_ipa("bye"))
      self.assertIsNone(romaji_to_ipa("Bye"))

  def test_romaji_to_ipa_still_handles_bya_byu_byo(self):
      """Removing 'bye' must not affect real yōon び variants."""
      self.assertEqual(romaji_to_ipa("bya"), ["b", "j", "a"])
      self.assertEqual(romaji_to_ipa("byu"), ["b", "j", "ɯ"])
      self.assertEqual(romaji_to_ipa("byo"), ["b", "j", "o"])
      for phone in romaji_to_ipa("bya"):
          self.assertIn(phone, __import__("src.core.alignment.g2p",
                                          fromlist=["ESPEAK_VOCAB"]).ESPEAK_VOCAB)
  ```

  Estos tests deben **fallar** en este momento (el primero) y pasar (el segundo).
  Verificarlo explícitamente con `pytest tests/test_g2p.py::TestRomajiToIPA::test_romaji_to_ipa_rejects_bye_as_english -v`.

- [x] **0.4 — Escribir test de regresión para `O.A` en `tests/test_g2p.py`**

  Agregar a una clase nueva o a `TestRomajiToIPA`:

  ```python
  def test_text_to_ipa_ja_abbreviation_does_not_parse_as_romaji(self):
      """Abbreviations like 'O.A' must not be tokenized as Japanese vowels.

      sanitize_text_for_ctc("O.A") produces "O A"; the two-vowel sequence
      ["o","a"] is phonetically wrong for an English abbreviation.
      After the fix, the path falls through to en-us (or star if unavailable).
      """
      from src.core.alignment.g2p import romaji_to_ipa
      from src.core.alignment.units import sanitize_text_for_ctc
      # Document the sanitize behavior (must remain unchanged):
      self.assertEqual(sanitize_text_for_ctc("O.A"), "O A")
      # Document that "O A" parses as romaji (the root cause):
      self.assertEqual(romaji_to_ipa("O A"), ["o", "a"])  # bug carrier
      # This test passes today because it documents the current state.
      # The fix happens in text_to_ipa, not in romaji_to_ipa itself.
  ```

  Y en `TestPhonemicUnitizer` agregar:

  ```python
  def test_text_to_ipa_ja_oa_abbreviation_not_romaji_vowels(self):
      """text_to_ipa('O.A', language='ja') must not produce ['o','a'].

      After the fix, either returns None / empty (espeak unavailable)
      or falls through to en-us and produces a valid English pronunciation.
      """
      from src.core.alignment.g2p import text_to_ipa, G2PUnavailableError
      from unittest.mock import patch
      # Patch espeak as unavailable so we can test the routing logic cleanly
      with patch("src.core.alignment.g2p.is_phonemizer_available", return_value=False):
          with patch("src.core.alignment.g2p.is_espeak_available", return_value=False):
              # Before fix: text_to_ipa("O.A", "ja") returns ["o","a"] (romaji path)
              # After fix: raises G2PUnavailableError (routed to en-us, but espeak unavailable)
              try:
                  result = text_to_ipa("O.A", language="ja")
                  # If we reach here without error, the romaji bug is still present
                  self.assertNotEqual(
                      result, ["o", "a"],
                      "O.A was incorrectly routed to romaji and parsed as ['o','a']"
                  )
              except G2PUnavailableError:
                  pass  # Expected after fix: en-us path was taken, espeak unavailable
  ```

  > **Nota:** con espeak-ng no disponible en CI, el test verifica la RUTA de código
  > (¿va a romaji o a en-us?), no el fonema final. Es anillo A correcto.

- [x] **0.5 — Verificar que los nuevos tests corren sin error de colección**

  ```bash
  venv/Scripts/python -m pytest tests/test_g2p.py -v
  ```

  Esperado: la mayoría en verde; `test_romaji_to_ipa_rejects_bye_as_english` en ROJO
  (bug presente); `test_text_to_ipa_ja_oa_abbreviation_not_romaji_vowels` puede estar
  rojo o verde según estado actual.

- [x] **0.6 — Suite completa baseline**

  ```bash
  venv/Scripts/python -m pytest tests/ -q
  venv/Scripts/python -m ruff check .
  ```

  Anotar exactamente cuántos tests pasan/fallan antes de cualquier cambio.

  > **Baseline 2026-09-09:** `2 failed, 655 passed, 1 skipped`; ruff limpio.
  > Rojos intencionales (bugs): `test_romaji_to_ipa_rejects_bye_as_english`,
  > `test_text_to_ipa_ja_oa_abbreviation_not_romaji_vowels`.

#### Criterio de hecho

- Tests nuevos añadidos y corriendo sin errores de sintaxis/colección.
- Se documenta en la bitácora cuántos tests estaban rojos (por los bugs) antes del fix.

#### Resultado al cerrar

**2026-09-09** · Commit `2b60b64` · Hecho: bugs `bye` y `O.A` reproducidos; 4 tests de regresión añadidos
(2 rojos intencionales, 2 verdes de documentación/yōon). Baseline suite:
`2 failed, 655 passed, 1 skipped`; ruff OK. · Desvíos: ninguno. · Siguiente: Fase 1
(eliminar `"bye"` del mora map).

---

### Fase 1 — Fix `bye` en `_ROMAJI_MORA_MAP`

**Motivación:** `"bye"` en el mora map como びぇ es un falso positivo puro: びぇ no
es una combinación real del japonés moderno y los tokens "bye/Bye/BY" en canciones
japonesas siempre son inglés (pronunciación /baɪ/). Eliminar la entrada no afecta
ningún romaji legítimo.

#### Ritual previo

| # | Pregunta | Respuesta |
|---|----------|-----------|
| 1 | ¿`"bya"`, `"byu"`, `"byo"` siguen en el mapa? | Sí; solo se elimina `"bye"` |
| 2 | ¿Hay tests existentes que usan `"bye"`? | No (verificado en Fase 0) |
| 3 | ¿Impacta idiomas distintos de `ja`? | No: el mora map solo se usa en `romaji_to_ipa` |
| 4 | Criterio de hecho | `test_romaji_to_ipa_rejects_bye_as_english` pasa; `test_romaji_to_ipa_still_handles_bya_byu_byo` pasa; suite completa verde |
| 5 | GO | ✓ |

#### Subtareas

- [x] **1.1 — Eliminar `"bye"` de `_ROMAJI_MORA_MAP` en `src/core/alignment/g2p.py`**

  Localizar el bloque yōon de `by-`:

  ```python
  # ANTES (línea ~331 aprox.)
  "bye": ["b", "j", "e"],

  # DESPUÉS: eliminar esa línea completa
  ```

  No tocar `"bya"`, `"byu"`, `"byo"`.

- [x] **1.2 — Añadir `"bye"` al test `test_romaji_to_ipa_rejects_english_words` existente**

  En `tests/test_g2p.py`, clase `TestRomajiToIPA`:

  ```python
  def test_romaji_to_ipa_rejects_english_words(self):
      """English loanwords that violate Romaji phonotactics return None."""
      self.assertIsNone(romaji_to_ipa("break"))
      self.assertIsNone(romaji_to_ipa("always"))
      self.assertIsNone(romaji_to_ipa("friday"))
      self.assertIsNone(romaji_to_ipa("thursday"))
      self.assertIsNone(romaji_to_ipa("yeah"))
      self.assertIsNone(romaji_to_ipa("bye"))   # ← nueva línea
      self.assertIsNone(romaji_to_ipa("Bye"))   # ← nueva línea
  ```

  Este test ahora valida tanto el comportamiento heredado como el fix nuevo.

- [x] **1.3 — Tests focalizados**

  ```bash
  venv/Scripts/python -m pytest tests/test_g2p.py -v
  ```

  Esperado: todos en verde, incluidos los tests de regresión de Fase 0.

- [x] **1.4 — Cinturón de seguridad del motor**

  ```bash
  venv/Scripts/python -m pytest \
    tests/test_auto_sync.py \
    tests/test_auto_sync_anchors_explicit.py \
    tests/test_auto_sync_metrics.py \
    tests/test_alignment_backend.py \
    tests/test_phonemic_backend.py \
    -q
  ```

- [x] **1.5 — Suite completa + ruff**

  ```bash
  venv/Scripts/python -m pytest tests/ -q
  venv/Scripts/python -m ruff check .
  ```

- [x] **1.6 — Commit**

  ```
  fix(g2p): remove "bye" from romaji mora map (false positive for English "Bye")
  ```

#### Criterio de hecho

- `romaji_to_ipa("bye")` retorna `None`.
- `romaji_to_ipa("bya/byu/byo")` siguen retornando sus fonemas correctos.
- `test_romaji_to_ipa_rejects_english_words` pasa con la nueva línea "bye".
- Suite completa verde.

#### Resultado al cerrar

**2026-09-09** · Commit `2c0f0a1` · Hecho: eliminado `"bye"` del mora map; yōon `bya/byu/byo` intactos.
Suite: `1 failed` (O.A, Fase 2), `656 passed`; cinturón 104 passed; ruff OK.
· Desvíos: ninguno. · Siguiente: Fase 2 (abreviaturas).

---

### Fase 2 — Fix abreviaturas: `O.A` y similares no se parsean como romaji

**Motivación:** `sanitize_text_for_ctc("O.A")` = `"O A"`, que `romaji_to_ipa`
acepta como dos vocales japonesas `["o","a"]`. El fix es que `text_to_ipa` use el
**word original** (no el `clean_word` sanitizado) para el check de romaji. La función
`romaji_to_ipa` ya tiene su propia verificación:
```python
if re.search(r"[^a-zː'\u00e0-\u00ff]", w):
    return None
```
El punto en `"o.a"` triggerea ese return None, lo que derivaría la palabra a `en-us`
correctamente.

> **DECISIÓN BLOQUEANTE:** verificar antes de implementar que pasar el word original
> a `romaji_to_ipa` no rompe palabras con signos de exclamación/interrogación legítimos
> (p. ej. `"ne!"` → debería seguir siendo `["n","e"]` vía romaji, no caer a en-us).
> Si hay regresión, diseñar una solución más quirúrgica (ej. strip solo el punct
> externo antes de pasar a romaji).

#### Ritual previo

| # | Pregunta | Respuesta |
|---|----------|-----------|
| 1 | ¿Qué pasa con `"ne!"`, `"way!"` si se pasa el original? | `romaji_to_ipa("ne!")` → "ne!" → "!" fails `re.search` → None → en-us. Regresión posible en "ne!" |
| 2 | ¿Solución alternativa? | Strip solo punct externo: `word.strip(punctuation)`. O usar un pre-check específico para abreviaturas de letras separadas por puntos |
| 3 | ¿Cuál es la solución mínima segura? | Pre-check: si el `clean_word` **contiene un espacio** (resultado de sanitize sobre un signo interno como el punto), y el **original** tenía caracteres no-letra entre letras mayúsculas → es abreviatura → skip romaji |
| 4 | Criterio de hecho verificable | `text_to_ipa("O.A", "ja")` NO produce `["o","a"]`; `text_to_ipa("ne!", "ja")` sigue produciendo `["n","e"]` |
| 5 | GO / AJUSTAR | Ajustar según análisis del punto 1–3 antes de codear |

#### Subtareas

- [x] **2.1 — Análisis de casos límite: anotar resultado en Ritual previo**

  Ejecutar manualmente (o vía test temporal) los siguientes casos con el código
  actual para entender el terreno:

  | Palabra | `sanitize` produce | `romaji_to_ipa(clean)` | `romaji_to_ipa(original)` |
  |---------|-------------------|----------------------|--------------------------|
  | `"O.A"` | `"O A"` | `["o","a"]` (bug) | `None` (fix ✓) |
  | `"ne!"` | `"ne"` | `["n","e"]` ✓ | `None` (regresión ✗) |
  | `"way!"` | `"way"` | `None` ✓ | `None` ✓ |
  | `"Bye"` | `"Bye"` | `None` (post F1) | `None` ✓ |
  | `"D.J."` | `"D J"` | `None` (ya cae a en-us) | `None` ✓ |
  | `"WiFi"` | `"WiFi"` | `["w","i","ɸ","i"]` | igual |
  | `"9-miri"` | `"-miri"` | `None` → en-us | `None` |

  > **Nota sobre `9-miri`:** con original también `None`; no priorizar (está en auto).

  Documentar los resultados reales en la tabla y decidir el approach.

  > **Decisión 2026-09-09:** approach regex `[A-Za-z][^A-Za-z\s][A-Za-z]` sobre
  > `word` original. Captura `O.A`/`D.J.` sin tocar `ne!`.

- [x] **2.2 — Diseñar el fix más quirúrgico**

  **Approach recomendado (mínimo cambio, sin regresiones):**
  en `text_to_ipa`, para el path `ja` con texto latin, **antes de llamar a
  `romaji_to_ipa(clean_word)`**, hacer un pre-check con el word original:

  ```python
  # Check: if original word looks like an abbreviation (letters separated by
  # non-alpha chars), bypass romaji and go straight to en-us
  import re as _re
  _is_abbreviation = bool(_re.search(r'[A-Za-z][^A-Za-z\s][A-Za-z]', word))
  if not _is_abbreviation:
      romaji_phones = romaji_to_ipa(clean_word)
      if romaji_phones is not None:
          return [...]
  espeak_lang = "en-us"
  ```

  El regex `[A-Za-z][^A-Za-z\s][A-Za-z]` captura `O.A`, `D.J.`, etc. sin tocar
  `"ne!"` (que termina en punct, no tiene punct ENTRE letras).

  > Si este approach tiene edge cases, el agente documenta el desvío y propone
  > una alternativa más simple que cumpla el criterio de hecho sin regresiones.
  > No forzar si no se puede verificar que `"ne!"` sigue funcionando.

- [x] **2.3 — Implementar el pre-check en `text_to_ipa`**

  Editar `src/core/alignment/g2p.py` función `text_to_ipa`, bloque del path `ja`:

  ```python
  # Japanese handling: Romaji / Kana / English loanwords
  if espeak_lang == "ja":
      has_japanese_script = bool(
          re.search(r"[\u3040-\u30ff\u31f0-\u31ff\u4e00-\u9fff]", clean_word)
      )
      if not has_japanese_script:
          # Skip romaji for abbreviations: letters separated by non-alpha chars
          # e.g. "O.A" -> clean_word="O A"; skip so en-us handles it.
          is_abbreviation = bool(re.search(r"[A-Za-z][^A-Za-z\s][A-Za-z]", word))
          if not is_abbreviation:
              romaji_phones = romaji_to_ipa(clean_word)
              if romaji_phones is not None:
                  return [
                      fold_ipa_phone(p)
                      for p in romaji_phones
                      if fold_ipa_phone(p) and fold_ipa_phone(p) not in (" ", "-", "_")
                  ]
          # English loanword fallback (incl. abbreviations)
          espeak_lang = "en-us"
  ```

  > La variable `word` (original) es el primer parámetro de `text_to_ipa`. Verificar
  > que está en scope en ese punto del código.

- [x] **2.4 — Escribir tests de las dos caras del fix**

  En `tests/test_g2p.py`, clase nueva `TestTextToIpaJaCodeSwitch` (anillo A,
  usando mocks para espeak):

  ```python
  class TestTextToIpaJaCodeSwitch(unittest.TestCase):
      """Ring A: Verify that abbreviations and code-switch words route correctly."""

      def test_oa_abbreviation_does_not_produce_romaji_vowels(self):
          """'O.A' in a ja song must NOT produce ['o','a'] romaji tokens."""
          from src.core.alignment.g2p import text_to_ipa, G2PUnavailableError
          with (
              patch("src.core.alignment.g2p.is_phonemizer_available", return_value=False),
              patch("src.core.alignment.g2p.is_espeak_available", return_value=False),
          ):
              with self.assertRaises(G2PUnavailableError):
                  # After fix: routes to en-us, espeak unavailable → raises
                  text_to_ipa("O.A", language="ja")

      def test_ne_with_exclamation_still_romaji(self):
          """'ne!' in a ja song must still produce romaji ['n','e'] (trailing punct only)."""
          result = text_to_ipa("ne!", language="ja")
          self.assertEqual(result, ["n", "e"])

      def test_dj_abbreviation_routes_to_english(self):
          """'D.J.' is an abbreviation; must not be parsed as romaji."""
          from src.core.alignment.g2p import text_to_ipa, G2PUnavailableError
          with (
              patch("src.core.alignment.g2p.is_phonemizer_available", return_value=False),
              patch("src.core.alignment.g2p.is_espeak_available", return_value=False),
          ):
              with self.assertRaises(G2PUnavailableError):
                  text_to_ipa("D.J.", language="ja")

      def test_plain_romaji_word_not_affected(self):
          """Plain romaji words (no internal punct) still use romaji path."""
          result = text_to_ipa("tamaranai", language="ja")
          # Expected: pure romaji parse, no espeak needed
          self.assertIsNotNone(result)
          self.assertGreater(len(result), 0)
  ```

- [x] **2.5 — Tests focalizados**

  ```bash
  venv/Scripts/python -m pytest tests/test_g2p.py -v
  ```

- [x] **2.6 — Cinturón de seguridad**

  ```bash
  venv/Scripts/python -m pytest \
    tests/test_auto_sync.py \
    tests/test_auto_sync_anchors_explicit.py \
    tests/test_auto_sync_metrics.py \
    tests/test_alignment_backend.py \
    tests/test_phonemic_backend.py \
    -q
  ```

- [x] **2.7 — Suite completa + ruff**

  ```bash
  venv/Scripts/python -m pytest tests/ -q
  venv/Scripts/python -m ruff check .
  ```

- [x] **2.8 — Commit**

  ```
  fix(g2p): skip romaji parse for abbreviations with internal punctuation (e.g. O.A)
  ```

#### Criterio de hecho

- `text_to_ipa("O.A", language="ja")` no produce `["o","a"]`.
- `text_to_ipa("ne!", language="ja")` sigue produciendo `["n","e"]`.
- Los tests de la clase `TestTextToIpaJaCodeSwitch` pasan.
- Suite completa verde.

#### Resultado al cerrar

**2026-09-09** · Hecho: pre-check de abreviatura en `text_to_ipa` (ja);
`O.A`/`D.J.` → en-us; `ne!` sigue romaji. Suite: `661 passed, 1 skipped`; ruff OK.
· Desvíos: ninguno (regex del plan validado). · Siguiente: Fase 3 (delta timing).

---

### Fase 3 — `delta_timing_mean_ms` funcional en corpus_analyze

**Motivación:** el KPI siempre retorna `n/a` porque los bloques del sync report
(`projects/*/sync_reports/*.json`) no incluyen `start_time`/`end_time`. El analizador
los busca con `auto.get("start_time", auto.get("start"))` pero no los encuentra.

Fix en dos partes:

**Parte A — `auto_sync.py`:** en `build_sync_report`, incluir `start_time` y
`end_time` (en segundos) en cada entrada del array `blocks`. Son los timings del
bloque en el momento de la generación del reporte (los auto-generados).

**Parte B — `corpus_analyze.py`:** cambiar el matching de índice a matching por
`block_id` para mayor robustez. Si el campo no existe (report viejo sin timing),
devuelve `None` (retrocompatible).

> **DECISIÓN BLOQUEANTE:** si añadir `start_time`/`end_time` al sync report rompe
> algún test existente que verifica la estructura exacta del reporte → STOP y ver
> cómo versionar el cambio antes de proceder.

#### Ritual previo

| # | Pregunta | Respuesta |
|---|----------|-----------|
| 1 | ¿Hay tests que verifican la estructura exacta del sync report? | Verificar en `test_auto_sync_metrics.py` y `test_sync_report_persist.py` |
| 2 | ¿Añadir campos nuevos rompe esos tests? | Probablemente no (tests suelen hacer `assertIn` no igualdad exacta), pero verificar |
| 3 | ¿El matching por índice vs `block_id` puede producir resultados distintos? | Sí si hay bloques reordenados; por eso el fix es matching por `block_id` |
| 4 | Criterio de hecho verificable | `corpus_analyze.py` muestra un número en `delta_timing_mean_ms` para OriginalSatireKaraoke(2) |
| 5 | GO | Condicionado a punto 2 |

#### Subtareas

- [ ] **3.1 — Auditar tests que verifican estructura del sync report**

  ```bash
  venv/Scripts/python -m pytest tests/test_auto_sync_metrics.py tests/test_sync_report_persist.py -v
  ```

  Leer los tests que hacen aserciones sobre los campos del reporte. Identificar si
  añadir `start_time`/`end_time` en `blocks[]` rompería alguno. Documentar aquí:
  
  | Test | ¿Verifica estructura exacta de `blocks[]`? | ¿Rompe con campos nuevos? |
  |------|------------------------------------------|--------------------------|
  | … | … | … |

- [ ] **3.2 — Escribir test para el nuevo campo en `test_auto_sync_metrics.py`**

  ```python
  def test_sync_report_blocks_include_start_end_time(self):
      """Each block entry in the sync report must include start_time and end_time."""
      # Build a minimal sync report via build_sync_report with a mock LyricsModel
      # Verify that each block dict has 'start_time' and 'end_time' keys.
      # This is anillo B (mock / contrato).
      ...
  ```

  Adaptar al estilo existente en el archivo. Este test debe estar en ROJO antes del fix.

- [ ] **3.3 — Escribir test para `delta_timing_mean_ms` en `test_corpus_analyze.py`**

  Extender el test existente `test_correction_rate_and_summary_without_sync_report`
  o añadir uno nuevo:

  ```python
  def test_delta_timing_mean_ms_computed_when_report_has_timings(self):
      """delta_timing_mean_ms is a float when the sync report includes block timings."""
      # Create a temp project with:
      # - project.json: one manual block (start_time=2.5) + one auto block
      # - sync_report: same block with start_time=2.0 (auto original)
      # Expected: delta_timing_mean_ms = abs(2.5 - 2.0) * 1000 = 500.0 ms
      ...
      self.assertAlmostEqual(song_row["delta_timing_mean_ms"], 500.0, places=0)
  ```

  > Verificar que el sync report fixture del test usa el formato NUEVO (con
  > `start_time` en `blocks[]`), y que el test existente sin report sigue pasando.

- [ ] **3.4 — Añadir `start_time`/`end_time` en `build_sync_report` (`auto_sync.py`)**

  Buscar la función `build_sync_report` (o el equivalente que construye el dict con
  `"counts"`, `"blocks"`, etc.) y en el loop que construye cada entrada de bloque,
  añadir:

  ```python
  entry["start_time"] = float(block.start_time) if block.start_time is not None else None
  entry["end_time"]   = float(block.end_time)   if block.end_time   is not None else None
  ```

  Donde `block` es el `LyricBlock` del `lyrics_model.get_blocks()`.

- [ ] **3.5 — Actualizar `_delta_timing_mean_ms` en `corpus_analyze.py`**

  Reemplazar el matching por índice por matching por `block_id`:

  ```python
  def _delta_timing_mean_ms(blocks: list[dict], report: Optional[dict]) -> Optional[float]:
      """Mean |start_corrected - start_auto| in ms using block_id matching."""
      if not report:
          return None
      auto_blocks = report.get("blocks") or []
      if not auto_blocks:
          return None
      # Build lookup by block_id for robustness
      auto_by_id: dict[int, dict] = {}
      for ab in auto_blocks:
          if isinstance(ab, dict) and ab.get("block_id") is not None:
              auto_by_id[int(ab["block_id"])] = ab
      if not auto_by_id:
          return None
      deltas: list[float] = []
      for block in blocks:
          bid = block.get("id")
          if bid is None:
              continue
          auto = auto_by_id.get(int(bid))
          if auto is None:
              continue
          auto_start = auto.get("start_time")          # new field
          corrected  = block.get("start_time")
          if auto_start is None or corrected is None:
              continue
          try:
              deltas.append(abs(float(corrected) - float(auto_start)) * 1000.0)
          except (TypeError, ValueError):
              continue
      return (sum(deltas) / len(deltas)) if deltas else None
  ```

- [ ] **3.6 — Tests focalizados**

  ```bash
  venv/Scripts/python -m pytest tests/test_corpus_analyze.py tests/test_auto_sync_metrics.py -v
  ```

- [ ] **3.7 — Cinturón de seguridad**

  ```bash
  venv/Scripts/python -m pytest \
    tests/test_auto_sync.py \
    tests/test_sync_report_persist.py \
    tests/test_auto_sync_metrics.py \
    tests/test_alignment_backend.py \
    -q
  ```

- [ ] **3.8 — Suite completa + ruff**

  ```bash
  venv/Scripts/python -m pytest tests/ -q
  venv/Scripts/python -m ruff check .
  ```

- [ ] **3.9 — Commit**

  ```
  fix(sync-report): persist block start_time/end_time for corpus delta metric
  fix(corpus): compute delta_timing_mean_ms using block_id matching
  ```

  > Si los cambios son pequeños e independientes, puede ser un solo commit. Si son
  > significativos por separado, dividir en dos commits.

#### Criterio de hecho

- `delta_timing_mean_ms` muestra un número (no `n/a`) en `corpus_analyze.py` para
  los proyectos que tienen sync_report **generado con la nueva versión**.
  Los proyectos con reportes viejos (sin `start_time` en bloques) siguen mostrando `n/a`.
- Tests nuevos en verde.
- Suite completa verde.

#### Resultado al cerrar

_Fecha/commit · Hecho · Desvíos · Deja para después_

---

### Fase 4 — Validación con corpus real (eval)

**Motivación:** verificar con datos reales que los fixes reducen la `correction_rate`.
No requiere re-sync completo del proyecto: solo correr `corpus_analyze.py` después de
un nuevo Auto-Sync sobre el proyecto de referencia.

> Esta fase es **opt-in**: requiere que el usuario corra Auto-Sync manualmente en la
> UI (o via `auto_sync_eval.py` si existe el fixture). El agente prepara los
> comandos y documenta los resultados, pero no puede correr el Auto-Sync por sí solo.

#### Subtareas

- [ ] **4.1 — Instruir al usuario para re-sync**

  El agente documenta el procedimiento exacto para el usuario:

  ```
  1. Abrir EasyKaraoke
  2. Abrir proyecto: projects/OriginalSatireKaraoke2/project.json
  3. Quitar TODAS las anclas manuales de los bloques no-intro (ids > 14)
     O simplemente: correr Auto-Sync fresh sobre el proyecto con las
     anclas mínimas (solo primera y última frase).
  4. Correr Auto-Sync (phoneme_ipa, ja, vocals).
  5. Revisar específicamente: id 83 "By Bye Bye...", id 16 "Bareru... O.A".
  6. Guardar el proyecto.
  ```

- [ ] **4.2 — Correr corpus_analyze y anotar resultado**

  ```bash
  venv/Scripts/python build_tools/corpus_analyze.py
  ```

  Anotar aquí:

  | Proyecto | Antes (baseline) | Después (post-fix) |
  |----------|-----------------|-------------------|
  | OriginalSatireKaraoke2 | correction_rate=0.120 | … |
  | delta_timing_mean_ms | n/a | … |

  **KPI objetivo:** `correction_rate ≤ 0.08` para OriginalSatireKaraoke2 con
  anclas mínimas (solo ids 1 y 83). Si no se alcanza, documentar qué bloques
  siguen en manual y por qué.

- [ ] **4.3 — Commit de documentación**

  ```
  docs(plan): record post-fix corpus validation results
  ```

#### Criterio de hecho

- Tabla de resultados completada.
- Los bloques "Bye"/"O.A" son `auto` en el nuevo sync o fueron mejorados.

#### Resultado al cerrar

_Fecha/commit · Hecho · Desvíos · Deja para después_

---

## Bitácora

| Fecha | Fase | Estado | Resumen (1 línea) | Commit | Seguimiento |
|-------|------|--------|-------------------|--------|-------------|
| 2026-09-09 | — | `[ ]` | Plan creado desde análisis corpus OriginalSatireKaraoke2 | plan only | Fase 0 |
| 2026-09-09 | 0 | `[x]` | Tests regresión bye/O.A; baseline 2 failed (bugs), 655 passed | `2b60b64` | Fase 1 |
| 2026-09-09 | 1 | `[x]` | Remove "bye" from mora map; bye→None, bya/byu/byo OK | `2c0f0a1` | Fase 2 |
| 2026-09-09 | 2 | `[x]` | Skip romaji for abbrev. (O.A); ne! intact; suite 661 passed | (pendiente) | Fase 3 |

---

## Fuera de alcance

- Propagación automática de correcciones a bloques repetidos (coro) — próximo ciclo.
- Umbral CTC calibrado por motor (no baja correction_rate, mejora UX) — próximo ciclo.
- Procesado automático de días de la semana, acrónimos generales, etc. — escalado
  natural de Fase 2 pero requiere corpus más amplio para validar sin regresiones.
- Cambios al motor de orden (global + anclas + `<star>` + invariantes) — intacto.

---

## Límites conocidos

- `"no"` y `"so"` son válidos como romaji (の, そ) Y como inglés; su pronunciación
  japonesa es fonéticamente cercana al inglés. No se corrigen en este ciclo.
- `"one"`, `"two"`: mismo análisis; están en bloques `auto` del corpus → no son
  problemas activos.
- Los reportes viejos (previos a Fase 3) seguirán mostrando `delta_timing_mean_ms=n/a`.
  Eso es correcto: retrocompatibilidad sin invención de datos.
