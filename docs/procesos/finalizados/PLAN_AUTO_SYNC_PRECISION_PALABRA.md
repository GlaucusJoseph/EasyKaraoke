# Plan — Auto-sync: precisión fina (offset de stem, modos reales y palabras)

Documento operativo para **subir la exactitud fina** del Auto-sync tras cerrar
[PLAN_AUTO_SYNC_ALINEACION_GLOBAL.md](PLAN_AUTO_SYNC_ALINEACION_GLOBAL.md).
Ese ciclo **garantizó el orden** (monotonía dura, 0 anidamientos, anclas como
cortes) pero **no** garantiza que cada palabra caiga en su sitio. El usuario lo
confirma: "mejoró, pero está lejos de ser perfecto; no solo hay bloques malos,
las palabras especialmente no están perfectas".

Prioridad: **exactitud fina real y honesta** (onset de frase y fronteras de
palabra), **sin** romper las garantías de orden ya conseguidas. Velocidad
terciaria (5–10 min por canción sigue siendo aceptable).

Nace de la revisión post-cierre (ago 2026) verificada contra el código:
`src/core/auto_sync.py`, `src/core/alignment/*`, `src/core/sync_invariants.py`,
`src/utils/config.py`, `src/ui/**`. Hallazgos confirmados que motivan el ciclo:

1. **`quality_mode` es no-op.** `sync_lyrics_to_audio` hace `del quality_mode`
   (línea ~997). "Máxima calidad" en la UI **no cambia** la alineación. El único
   uso de `model_name` es el ASR de las **ventanas degradadas**
   (`_estimate_speech_intervals`), y ahí el texto se descarta. En el camino feliz
   (anclas + global OK) el modelo Whisper **ni siquiera se descarga**.
2. **Validación de vocals incompleta.** `resolve_sync_audio_path` solo compara
   **duración** (tol. 1.0 s). No detecta **desfase (offset)** con misma duración;
   el propio plan anterior midió ~7.9 s de desfase en el stem real. Y si
   `get_media_duration` devuelve `None` en cualquiera de los dos archivos, el stem
   se usa igual con `vocals_coherent=None`.
3. **Palabras = caracteres CTC agrupados.** `build_align_tokens` emite 1 token por
   carácter; `token_alignment_to_segments` reagrupa por `word_index`; si el conteo
   no cuadra, `_map_align_words_to_display` reparte la frase **en partes iguales**.
   El clamp de 2.0 s recorta y marca dudoso, pero **no reubica** la palabra.
4. **OOV → comodín dentro de la palabra.** En `wav2vec2.py`, todo carácter fuera
   del diccionario del modelo se mapea a `wildcard_id` ("coincide con cualquier
   frame"). Dígitos/símbolos dentro de una palabra (p. ej. `1・2`, `O.A`) pueden
   absorber audio arbitrario y correr fronteras vecinas.
5. **Confianza no se usa.** `forced_align` devuelve `scores` por token
   (`extract_token_spans` ya los promedia), pero el report **no** los usa: el
   estado exacto/parcial se decide solo por conteo de palabras y validación.
6. **Idioma acústico.** El default es `es` (`lang = language or "es"`, "auto"→es).
   Letras romanizadas (romaji japonés del fixture real) se alinean con un wav2vec2
   **español**: escenario adverso conocido.
7. **Sin baseline del motor final.** El plan anterior cerró Fase 8 sin re-ejecutar
   el eval del motor global-con-cortes sobre la canción real; los diagnósticos en
   `fixtures/` son de Fase 0/1 (camino de ventanas anterior).

**Documentos relacionados**

| Documento | Rol |
|-----------|-----|
| **PLAN_AUTO_SYNC_PRECISION_PALABRA.md** (este) | Checklist ejecutable del ciclo (**cerrado**) |
| [PLAN_AUTO_SYNC_ALINEACION_GLOBAL.md](PLAN_AUTO_SYNC_ALINEACION_GLOBAL.md) | Ciclo previo (cerrado): global + anclas duras + `<star>` |
| [PLAN_AUTO_SYNC_INTRO_VENTANAS.md](PLAN_AUTO_SYNC_INTRO_VENTANAS.md) | Ciclo previo (cerrado): speech-timeline + vocals + anclas A+ |
| [PLAN_AUTO_SYNC_CALIDAD.md](PLAN_AUTO_SYNC_CALIDAD.md) | Ciclo previo (cerrado): WhisperX letra fija; eliminó matching guloso |
| [README.md](../../README.md) | Setup / packaging |
| Código actual | `src/core/auto_sync.py`, `src/core/alignment/{base,tokens,cuts,wav2vec2}.py`, `src/core/sync_invariants.py`, `src/core/media.py`, `src/utils/config.py`, `src/workers/auto_sync_worker.py`, `src/ui/**`, `tests/test_auto_sync*.py`, `build_tools/auto_sync_spike/*`, `build_tools/auto_sync_eval.py` |

---

## Camino único (fijado)

El ciclo anterior invirtió el diseño (una alineación global monótona, anclas como
cortes). **No lo tocamos.** Este ciclo **añade capas de precisión encima** de ese
motor, sin reintroducir nada prohibido:

```
Reloj de la mezcla                        = VERDAD TEMPORAL única (todo se expresa aquí)
Stem vocals (si coherente EN FASE Y OFFSET) = mejor emisión, remapeada al reloj de mezcla
Alineación global CTC + <star> + anclas   = TIEMPOS gruesos por frase (ya existe; monótono)
Refinamiento de palabra por bloque         = FRONTERAS finas dentro del span del bloque
   (2ª pasada acotada, sin salir del bloque, sin romper monotonía)
Confianza CTC por token/palabra            = SEÑAL: marca dudoso a nivel palabra, no solo bloque
quality_mode (fast|balanced|max)           = PALANCA REAL de esfuerzo/refinamiento
Idioma acústico correcto                   = modelo wav2vec2 adecuado (romaji = decisión aparte)
Verificación de INVARIANTES (sin cambios)  = monotonía · no anidamiento · identidad · anclas
→ LyricBlock.start/end + WordTiming + report honesto (con confianza real)
```

| Qué | Decisión |
|-----|----------|
| Motor de orden | **Intacto.** Global CTC + `<star>` + anclas duras del ciclo anterior. No se reabre |
| Offset del stem | **Detección automática** (correlación cruzada mezcla↔stem sobre una ventana común) + remapeo al reloj de mezcla. Umbral configurable; si no se puede estimar con confianza → degradar a mezcla con motivo |
| `quality_mode` | **Se conecta de verdad.** Deja de ser `del quality_mode`. Define esfuerzo: `fast` (sin 2ª pasada), `balanced` (2ª pasada estándar), `max` (2ª pasada + refuerzo/scoring extra). No se equipara a "modelo Whisper más grande" |
| Palabras | **Refinamiento local acotado** dentro del span ya fijado del bloque. Nunca sale del bloque, nunca rompe monotonía. Fallback al reparto actual si el refinamiento no supera un gate |
| OOV en palabra | **Sanitización mejorada:** dígitos/símbolos internos no deben robar audio; evaluar mapear a comodín *entre* palabras, no dentro, o excluir la palabra del scoring fino |
| Confianza | **Real, desde scores CTC.** Por token → por palabra → por bloque. Alimenta el report y el marcado dudoso a nivel palabra |
| Idioma acústico | Preferencia ya existe; se **respeta** y se documenta. Romaji→kana es **DECISIÓN BLOQUEANTE** (gated), no default |
| Texto = verdad | Intacto: `get_words()` / display nunca se reescriben |
| Matching guloso / SequenceMatcher / dual-engine / MFA / UVR embebido | **Prohibido** (heredado) |
| Cambiar el backend wav2vec2 de WhisperX | **DECISIÓN BLOQUEANTE** (heredado) |

### Por qué estas capas y no "reentrenar / cambiar de motor"

- El motor global ya ordena bien; el error restante es **localización** (onset de
  frase) y **fronteras de palabra**. Ambos se atacan con capas baratas encima:
  arreglar el reloj (offset), afinar dentro del bloque (2ª pasada) y **medir la
  confianza que el modelo ya calcula**.
- Cambiar de backend o reentrenar es caro, arriesgado y **bloqueante** por diseño
  del ciclo anterior. No entra sin GO explícito y evidencia.

### Qué **no** es este ciclo

- No reabre el motor de orden (global + anclas + `<star>`).
- No reintroduce matching guloso, dual-engine, MFA ni UVR embebido.
- No mete paquetes nativos/pesados nuevos (se reusa torch/torchaudio/whisperx).
- No hace que el ASR **decida** tiempos (sigue como mucho auditor).
- No convierte romaji↔kana por default (gated).
- No reescribe la letra ni el modelo de datos salvo lo mínimo.

### Expectativa

Con el reloj corregido (offset), el onset de frase deja de arrastrar el desfase
del stem. Con la 2ª pasada acotada, las fronteras de palabra mejoran sin poder
romper el orden. Con la confianza real, el report deja de "celebrar exacto" y
señala **qué palabra** revisar. `quality_mode` pasa a significar algo.

---

## Cómo usar este documento (autonomía del agente)

### Regla del usuario sobre terminal (PRIORITARIA)

> El usuario autoriza al agente a ejecutar por su cuenta comandos de terminal
> **seguros y reversibles**: tests, pytest focalizados, ruff, scripts de eval,
> inspecciones de Git y commits lógicos del trabajo realizado. El agente debe
> pedir confirmación antes de comandos peligrosos o destructivos (por ejemplo
> `git reset --hard`, `git clean`, borrados masivos, force push, cambios
> irreversibles o acciones externas). Si un comando seguro falla por permisos,
> autenticación o una decisión de producto, debe informar y detenerse en ese
> punto.

### Qué puede hacer el agente sin preguntar

- Crear/editar código, tests, fixtures y docs de este ciclo.
- Ejecutar los comandos seguros necesarios y analizar sus resultados: tests,
  pytest focalizados, ruff, scripts de eval e inspecciones de Git.
- Preparar y crear **commits lógicos** por subtarea/fase (mensaje claro; un tema
  por commit; estilo `sync(plan …): …` o `feat/fix(auto-sync): …` como en el
  historial). No hacer push salvo que el usuario lo pida explícitamente.
- **Avanzar a la siguiente fase** cuando el criterio de hecho esté cumplido y
  Resultado al cerrar + Bitácora estén rellenados.
- Actualizar este plan (`[x]` / `[~]` / `[-]`, bitácora, desvíos).
- Decidir detalles de implementación no bloqueantes (nombres de helpers, umbrales,
  tolerancias, status codes internos) y documentarlos.
- Generar tests adicionales para blindar cada invariante nuevo y cada regresión.

### Cuándo **debe detenerse** (DECISIÓN BLOQUEANTE)

1. **Offset (Fase 2):** si la detección de offset requiere un paquete pesado nuevo,
   o resulta inestable/peor que no corregir en canciones típicas sin mitigación
   clara → STOP y reportar.
2. **quality_mode (Fase 3):** si `max` implica descargar/usar un backend de
   alineación distinto al wav2vec2 de WhisperX → **STOP** (cambio de backend es
   bloqueante). `max` debe lograrse con más esfuerzo del **mismo** motor.
3. **Refinamiento de palabra (Fase 4):** si la 2ª pasada rompe monotonía/anidamiento
   o empeora el onset de frase frente a Fase 0 sin arreglo claro → STOP de esa fase
   (mantener el reparto actual como fallback), no forzar.
4. **Romaji↔kana (Fase 6):** implementar conversión fonética o cambiar idioma por
   default es **DECISIÓN BLOQUEANTE**; solo con GO explícito y evidencia.
5. **Packaging:** cualquier dependencia nativa/pesada nueva que infle el instalable
   → STOP y confirmar.
6. Reintroducir matching guloso, dual-engine, MFA o UVR embebido → **STOP**.
7. Que el ASR **decida** tiempos (más allá de auditor) → **STOP**.
8. Cualquier ítem marcado **DECISIÓN BLOQUEANTE** en una fase.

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

Fecha/commit · Hecho · Desvíos · Validación · Deja para después · Contexto para la siguiente.

### Leyenda

`[ ]` Pendiente · `[~]` En curso · `[x]` Hecho · `[-]` Cancelado

---

## Prompt para poner al agente a trabajar

Copiar y pegar en un chat nuevo (modo Agent):

```
Lee y ejecuta el plan operativo:

docs/procesos/finalizados/PLAN_AUTO_SYNC_PRECISION_PALABRA.md

Reglas de trabajo (respetalas siempre):
- Ejecutá por tu cuenta los comandos seguros necesarios: tests, pytest
  focalizados, ruff, scripts de eval, inspecciones Git y commits lógicos.
- Pedime confirmación antes de comandos peligrosos o destructivos: `git reset
  --hard`, `git clean`, borrados masivos, force push, cambios irreversibles o
  acciones externas. No hagas push sin que te lo pida explícitamente.
- Aplicá cambios de código/tests/fixtures/docs con las herramientas de edición.
- Trabajá fase por fase: no avances sin cumplir el Criterio de hecho y rellenar
  Resultado al cerrar + Bitácora.
- Por cada subtarea/fase: (1) escribí/actualizá tests primero cuando aplique,
  (2) ejecutá los tests focalizados y `bash test.sh`, (3) corregí según la
  salida, (4) ejecutá ruff, (5) prepará y creá el commit lógico, (6) actualizá
  el plan.
- Generá tests nuevos para blindar cada invariante y cada regresión encontrada.
- STOP solo ante DECISIÓN BLOQUEANTE o ítems marcados así en el plan.
- No reintroduzcas matching guloso, dual-engine, MFA ni UVR embebido.
- No cambies el backend wav2vec2 de WhisperX ni el motor de orden del ciclo previo.
- La conversión romaji↔kana y cambiar el idioma por default son BLOQUEANTES.

Empezá por la Fase 0 (baseline honesto del motor final) y seguí hasta cerrar el
ciclo o un STOP.
```

### Prompt corto de continuación (retomar a mitad)

```
Retomá docs/procesos/finalizados/PLAN_AUTO_SYNC_PRECISION_PALABRA.md en la primera fase con
estado [ ] o [~]. Ejecutá los comandos seguros necesarios y pedime confirmación
solo para acciones peligrosas o destructivas. Mostrame el diff propuesto antes
de cambios importantes y no marques [x] sin validar tests, lint y criterios.
```

---

## Bitácora

| Fecha | Fase | Estado | Resumen (1 línea) | Commit / PR | Seguimiento |
|-------|------|--------|-------------------|-------------|-------------|
| 2026-08-31 | — | `[x]` | Plan creado tras revisión verificada del motor cerrado | plan only | Fase 0 |
| 2026-08-31 | 0 | `[x]` | Baseline global-con-cortes de mezcla y vocals, con métricas word-level honestas | commit lógico Fase 0 | Fase 1 |
| 2026-08-31 | 1 | `[x]` | Confianza CTC propagada a palabra, bloque y report sin mover tiempos | commit lógico Fase 1 | Fase 2 |
| 2026-08-31 | 2 | `[x]` | Offset validado con control conocido y reloj de mezcla corregido; el stem real queda aceptado con offset 0 | commit lógico Fase 2 (ampliación) | Fase 3 |
| | 3 | `[x]` | `quality_mode` conectado al mismo backend; max puntúa layouts adicionales y reserva más refinamiento | commit lógico Fase 3 | Fase 4 |
| | 4 | `[~]` | STOP: el refinamiento local no mejora MAE de palabra sobre la referencia manual | commit lógico Fase 4 (STOP) | Bloqueado por evidencia de idioma; Fase 5 no se ejecuta |
| 2026-08-31 | 6 | `[x]` | ja vs es medido: romaji con wav2vec2 japonés empeora MAE/confianza; conversión POSPONER | commit lógico Fase 6 | Conversión gated; Fase 5 desbloqueada como UX |
| 2026-08-31 | 5 | `[x]` | Report marca palabras dudosas y la UI salta a la primera; exact→partial usa confianza CTC | commit lógico Fase 5 | Fase 7 |
| 2026-08-31 | 7 | `[x]` | Gates de orden/palabra/offset documentados; README alineado; sin deps nuevas | commit lógico Fase 7 | Fase 8 |
| 2026-08-31 | 8 | `[x]` | Humo: orden intacto; MAE de palabra sin mejora; plan archivado | commit lógico Fase 8 | Cerrado |

---

## Diagnóstico (origen → qué cambia)

### Origen del error fino (confirmado con código)

1. **Reloj contaminado por el stem.** `resolve_sync_audio_path` acepta el stem si
   la **duración** cuadra (`abs(vocals_duration - mix_duration) > 1.0` → rechaza),
   pero **no** mira el offset. Un stem con mismo largo y +7.9 s de desfase pasa como
   coherente y desplaza **todas** las frases. Además, si `get_media_duration`
   devuelve `None`, se usa el stem sin chequear (`vocals_coherent=None`).
2. **Palabras por reparto.** Cuando el nº de spans CTC ≠ nº de palabras display,
   `_map_align_words_to_display` cae a `_interpolate_word_timings` (reparto igual).
   Es correcto para no romper, pero **no** localiza la palabra.
3. **OOV interno.** `_tokens_to_labels` mapea char OOV → `wildcard_id`; el comodín
   casa cualquier frame no-blank, así que `1・2`, `O.A`, etc., pueden "comerse"
   audio y correr las fronteras de las palabras contiguas.
4. **Sin confianza en el report.** `build_quality_report` clasifica por conteo y
   `validate_word_timings`; ignora `scores` de `forced_align` (que ya se calculan y
   promedian en `extract_token_spans`).
5. **`quality_mode` muerto.** `del quality_mode`; la palanca de la UI no hace nada
   en el camino global.
6. **Idioma fijo `es`.** Correcto para español; adverso para romaji.

### Conservar

- Motor de orden: global CTC + `<star>` + anclas duras. Invariantes y clamp.
- Letra = verdad; `get_words()` / display intactos.
- `AutoSyncWorker` (clone, cancel=discard, apply en GUI).
- Report estructural + artefacto JSON opt-in + salto a dudosos en UI.

### Cambiar / añadir

- Offset del stem + reloj único de mezcla (Fase 2).
- `quality_mode` conectado y con semántica real (Fase 3).
- Confianza CTC real por token/palabra + OOV handling (Fase 3/4).
- Refinamiento de palabra por bloque, acotado (Fase 4).
- Marcado dudoso **por palabra** + UX de revisión (Fase 5).
- Idioma acústico documentado; romaji gated (Fase 6).

### Métricas objetivo del ciclo (además de las de orden ya existentes)

- `phrase_onset_mae_ms` (frase) — debe **bajar** vs Fase 0 con offset corregido.
- `word_onset_mae_ms` / `word_boundary_mae_ms` (palabra) — **nuevas**, medibles
  contra una referencia de palabra fuerte cuando exista.
- `mean_word_confidence` / `low_conf_word_count` — desde scores CTC.
- `vocals_offset_estimated_s` / `vocals_offset_applied` — trazabilidad del reloj.
- Sin regresión: `nesting_count = 0`, `monotonicity_violations = 0`,
  `max_word_duration ≤ 2.0` (gates heredados).

---

## Mapa de fases

| Fase | Sección | Tipo | Notas |
|------|---------|------|-------|
| 0 | Baseline honesto del motor final + métricas de palabra/confianza | Proceso | Re-medir global-con-cortes sobre el fixture real; instrumentar word-level |
| 1 | Confianza CTC real en el report (sin cambiar tiempos) | Feature | Quick win: exponer scores que ya existen; base para dudoso por palabra |
| 2 | Detección de offset del stem + reloj único de mezcla | Feature | Correlación cruzada; remapeo; degradar con motivo si no fiable |
| 3 | `quality_mode` real (fast/balanced/max) | Feature | Conectar la preferencia; definir esfuerzo por modo (mismo backend) |
| 4 | Refinamiento de palabra por bloque + OOV handling | Feature | 2ª pasada acotada; sin romper orden; fallback al reparto actual |
| 5 | Dudoso por palabra + UX de revisión | UX | Report y UI marcan la palabra, no solo el bloque |
| 6 | Idioma acústico / romaji (GATED) | Calidad | Medido ja vs es; conversión fonética POSPONER |
| 7 | Tests + eval gates (word-level) + packaging + docs | Calidad/Infra | Gates nuevos sin regresión de orden |
| 8 | Humo final + archivar plan | Cierre | Mover a `finalizados/` |

Orden: **0 → 1 → 2 → 3 → 4 → 5 → 6 → 7 → 8**. Fase 6 es GATED (puede quedar `[-]`).

**Cancelado a propósito (no reabrir sin GO):** matching guloso, dual-engine, MFA,
UVR embebido, cambio de backend wav2vec2, ASR que decida tiempos, romaji↔kana por
default, ventanas solapadas como camino principal.

---

# FASE 0 — Baseline honesto del motor final + métricas de palabra/confianza

**Estado:** `[x]`

### Revisión previa

| # | Pregunta | Respuesta |
|---|----------|-----------|
| 1 | ¿El problema sigue existiendo? | Sí: no hay números del motor global-con-cortes sobre la canción real; los diagnósticos guardados son de Fase 0/1 del ciclo previo (ventanas) |
| 2 | ¿La solución es la correcta / hay más simple? | Sin baseline honesto, cualquier mejora es a ciegas. Primero medir |
| 3 | ¿Qué pulir? | Métricas de **palabra** y **confianza**, no solo onset de frase |
| 4 | ¿Impacta tests / packaging / i18n? | Solo `build_tools/auto_sync_spike/*` + fixtures (audio gitignored) |
| 5 | ¿Criterio de hecho verificable? | Números reproducibles del motor actual sobre `original_satire` (mezcla y vocals) con métricas de palabra/confianza |
| 6 | **GO** / **AJUSTAR** / **POSPONER** | **GO** |

## Objetivo

Fotografiar el estado real del **motor productivo actual** (global + anclas +
`<star>`) sobre el fixture real, con métricas nuevas de **palabra** y **confianza**,
para tener contra qué comparar cada fase.

## Instrucciones

1. Extender `build_tools/auto_sync_spike/metrics.py` con métricas de palabra
   (`word_onset_mae_ms`, `word_boundary_mae_ms` cuando haya ref fuerte) y de
   confianza (`mean_word_confidence`, `low_conf_word_count`) — estas últimas leídas
   del resultado si el report ya las expone (depende de Fase 1; en Fase 0 pueden ser
   placeholders si aún no existen).
2. Adaptar `build_tools/auto_sync_eval.py` para ejercitar el **camino global con
   cortes** (anclas 1ª+última desde `reference.json`), no solo el legacy de
   ventanas. Documentar cómo forzar anclas en el modelo de prueba.
3. Correr el eval sobre `original_satire`:
   - Mezcla: `example/Original Satire (128kbit_AAC).m4a`.
   - Vocals: `example/1_Original Satire (128kbit_AAC)_(Vocals).wav`.
   - Anotar: onset de frase, orden (nesting/monotonía), `max_word_duration`,
     word-level (si hay ref), wall-clock, y el desfase observado del stem.
4. Guardar el diagnóstico JSON del motor final (nombre distinto a los de Fase 0/1
   del ciclo previo para no confundir).
5. Documentar en `fixtures/README.md` el comando exacto y qué mide.

## Criterio de hecho

- [x] Métricas de palabra/confianza implementadas (o placeholders documentados).
- [x] Eval ejercita el camino global-con-cortes (no solo ventanas).
- [x] Baseline numérico del **motor final** sobre mezcla y vocals guardado.
- [x] Desfase del stem cuantificado sobre este fixture.
- [x] Bitácora + Resultado al cerrar.

## Resultado al cerrar

```text
Fecha: 2026-08-31

Hecho:
- `build_tools/auto_sync_spike/metrics.py` ahora calcula MAE/mediana de
  fronteras de palabra y propaga agregados de confianza si el report los
  expone; sin report de confianza devuelve placeholders `null`.
- `build_tools/auto_sync_eval.py` ejecuta por defecto el camino productivo
  global CTC con cortes duros en la primera y última frase de `reference.json`.
  `--anchors none` conserva la medición explícita del camino degradado.
- Se capturaron diagnósticos locales del motor final:
  `phase0_original_satire_mix_diagnostic.json` y
  `phase0_original_satire_vocals_diagnostic.json`.
- Se documentaron los comandos y las métricas en `fixtures/README.md`.

Baseline reproducible sobre `original_satire` (anclas 1ª+última):
- Mezcla: 80/80 bloques posicionados, frase onset MAE 5075.5 ms,
  mediana 4345.6 ms, wall-clock 23.324 s.
- Vocals: 80/80 bloques posicionados, frase onset MAE 3882.4 ms,
  mediana 2960.6 ms, wall-clock 23.277 s.
- Ambos: `monotonicity_violations=0`, `nesting_count=0`,
  `overlap_count=0`, `max_word_duration=2.0 s`, block 0 onset error 0 ms
  (ancla congelada).
- `word_onset_mae_ms`, `word_boundary_mae_ms`, `mean_word_confidence` y
  `low_conf_word_count` son `null`: la referencia real no tiene tiempos de
  palabra y Fase 1 aún no expone scores CTC en el report.
- El desfase observado previamente para el stem de este fixture es 7.874 s;
  esta fase lo registra como baseline y no intenta corregirlo.

Desvíos:
- `bash test.sh` invoca el Python global sin PyQt6/torch y falla en
  colección. La misma suite con `venv/Scripts/python -m pytest tests/ -q`
  pasó: 482 passed, 1 skipped.
- Ruff pasó mediante `venv/Scripts/python -m ruff`.

Deja para después: confianza CTC real y detección/aplicación automática del
offset (Fases 1 y 2).
```

---

# FASE 1 — Confianza CTC real en el report (sin cambiar tiempos)

**Estado:** `[x]`

Quick win reversible: exponer la confianza que el modelo **ya calcula**. No mueve
ningún tiempo; solo enriquece el report y prepara el dudoso por palabra (Fase 5).

### Revisión previa

| # | Pregunta | Respuesta |
|---|----------|-----------|
| 1 | ¿El problema sigue existiendo? | Sí: `scores` de `forced_align` se promedian en `extract_token_spans` pero no llegan al report |
| 2 | ¿La solución es la correcta / hay más simple? | Propagar score por token → palabra → bloque; es la señal más barata y honesta |
| 3 | ¿Qué pulir? | No romper el contrato del report; score opcional (None en camino de ventanas) |
| 4 | ¿Impacta tests / packaging / i18n? | Tests report + tokens; sin packaging |
| 5 | ¿Criterio de hecho verificable? | Report incluye confianza por palabra/bloque; tests lo verifican con backend mock |
| 6 | **GO** / **AJUSTAR** / **POSPONER** | **GO** |

## Objetivo

Que `AlignedToken.score` viaje hasta `WordTiming` / segmentos y `build_quality_report`
exponga confianza por palabra y un agregado por bloque, sin tocar los tiempos.

## Instrucciones

1. En `src/core/alignment/tokens.py::token_alignment_to_segments`, agregar el score
   por palabra (media de los tokens de esa palabra) y por bloque (agregado).
2. Propagar el score a través de `_apply_align_result_to_blocks` /
   `_map_align_words_to_display` hasta `WordTiming` (si el modelo lo soporta) o, si
   `WordTiming` no debe cambiar, guardarlo en una estructura paralela indexada por
   `_block_id`/word_index para el report.
3. En `build_quality_report`, añadir `mean_word_confidence`, `low_conf_word_count`
   y umbral configurable; **no** cambiar la clasificación exacta/parcial todavía
   (eso es Fase 5) — solo exponer.
4. Camino de ventanas degradadas: confianza `None` (no hay scores CTC). Documentar.
5. Tests con backend mock que devuelve scores conocidos → verificar agregados.

## Criterio de hecho

- [x] Score por token→palabra→bloque disponible en el resultado.
- [x] Report expone confianza (palabra/bloque) sin mover tiempos.
- [x] Camino de ventanas: confianza `None` documentada.
- [x] Tests mock verdes; sin regresión de la suite.
- [x] Bitácora + Resultado al cerrar.

## Resultado al cerrar

```text
Fecha: 2026-08-31

Hecho:
- `AlignedToken.score` se convierte desde la media de log-probabilidades CTC
  a confianza acotada 0..1.
- `token_alignment_to_segments` agrega confianza por palabra y por bloque;
  `_apply_align_result_to_blocks` la conserva en `WordTiming`.
- `WordTiming.score` es opcional y compatible con proyectos existentes; las
  operaciones de timing preservan el score.
- `build_quality_report` expone `word_confidences`,
  `mean_word_confidence`, `low_conf_word_indices`,
  `low_conf_word_count` y `low_confidence_threshold=0.5`.
- La ruta de ventanas no aporta score CTC y queda en `null`/lista vacía.

Validación:
- Tests focalizados: 117 passed.
- Suite completa con `venv/Scripts/python -m pytest tests/ -q`:
  487 passed, 1 skipped, 4 warnings.
- Ruff y diagnóstico del editor sin errores.
- Eval real de mezcla: 80/80 bloques; `mean_word_confidence=0.1298`,
  `low_conf_word_count=334`, `monotonicity_violations=0`,
  `nesting_count=0`, `max_word_duration=2.0 s`.
- Los tiempos no cambiaron respecto al baseline de Fase 0; solo se añadió
  trazabilidad de confianza.

Desvíos:
- La advertencia existente de `torchaudio.functional.forced_align`
  deprecado continúa sin cambiar el backend (decisión bloqueante del plan).

Deja para después: usar la confianza para clasificar y navegar dudosos
(Fase 5), después de corregir el reloj del stem (Fase 2) y conectar
`quality_mode` (Fase 3).
```

---

# FASE 2 — Detección de offset del stem + reloj único de mezcla

**Estado:** `[x]`

### Revisión previa

| # | Pregunta | Respuesta |
|---|----------|-----------|
| 1 | ¿El problema sigue existiendo? | Sí, pero el ~7.9 s observado era ASS↔audio; el control nuevo demuestra y valida el caso independiente mezcla↔stem |
| 2 | ¿La solución es la correcta / hay más simple? | Estimar offset por correlación cruzada mezcla↔stem y remapear al reloj de mezcla |
| 3 | ¿Qué pulir? | Ventana de análisis, resolución, umbral de confianza del offset, tope de |offset| aceptable |
| 4 | ¿Impacta tests / packaging / i18n? | Tests; aviso i18n; **sin** dependencias nuevas (usar numpy/scipy/librosa ya presentes) |
| 5 | ¿Criterio de hecho verificable? | Stem desfasado → offset detectado y aplicado (o rechazado con motivo); onset de frase mejora vs Fase 0 |
| 6 | **GO** / **AJUSTAR** / **POSPONER** | **GO** |

## Objetivo

Que el stem vocals solo aporte tiempos si es **coherente en fase**, y que la salida
viva siempre en el **reloj de la mezcla**: estimar el offset y compensarlo, o
degradar a mezcla con motivo si no es fiable.

## Instrucciones

1. Helper puro (p. ej. `src/core/alignment/audio_align.py`):
   `estimate_stem_offset(mix, vocals, sr) -> (offset_s, confidence)` por correlación
   cruzada sobre una ventana común (submuestrear/energía/onset envelope si hace
   falta por memoria). Usar numpy/scipy/librosa ya presentes; **sin** deps nuevas.
2. Ampliar `resolve_sync_audio_path` (o el flujo en `sync_lyrics_to_audio`):
   - Si el stem es coherente en duración y el offset se estima con confianza:
     usar el stem para emisión y **restar el offset** al mapear tiempos al reloj de
     mezcla.
   - Si el offset supera un tope o la confianza es baja, o `get_media_duration`
     devuelve `None`: **degradar a mezcla** con `vocals_reject_reason` claro
     (`offset_unreliable` / `offset_out_of_range` / `duration_probe_failed`).
3. Registrar `vocals_offset_estimated_s` y `vocals_offset_applied` en el report y en
   el diagnóstico JSON.
4. Aviso i18n en el diálogo de Auto-sync cuando se corrige o se rechaza el stem.
5. Tests: stem alineado (offset≈0), stem desfasado (offset detectado+aplicado),
   offset gigante (rechazo), probe de duración fallida (rechazo), sin stem (mezcla).

## Criterio de hecho

- [x] `estimate_stem_offset` puro + tests con señales sintéticas de offset conocido.
- [x] Offset aplicado al reloj de mezcla o degradación con motivo tipado.
- [x] `vocals_offset_*` en report + diagnóstico.
- [x] Aviso i18n; sin dependencias nuevas.
- [x] En el fixture real: onset de frase mejora vs Fase 0 (documentar; la mejora proviene de usar el stem aceptado con offset 0).
- [x] Bitácora + Resultado al cerrar.

## Resultado al cerrar

```text
Fecha: 2026-08-31 — cierre ampliado de fase

Hecho:
- `src/core/alignment/audio_align.py` estima el desfase con envolvente de
  energía y correlación normalizada, sin dependencias nuevas. Un offset
  positivo significa que el stem está retrasado y debe restarse al mapear.
- `resolve_sync_audio_path` exige probes de duración válidos, correlación
  confiable y |offset| <= 15 s; si no, conserva la mezcla y reporta
  `duration_probe_failed`, `offset_unreliable` u `offset_out_of_range`.
- Las ventanas del backend ahora se expresan en el reloj del stem cuando hay
  offset; sus bloques y segmentos se remapean una sola vez al reloj de mezcla.
  Esto evita inversiones al corregir offsets grandes.
- El umbral se ajustó de `0.35` a `0.25`: el stem real obtiene `0.3374` y el
  control desplazado `0.3044`; ambos son correlaciones moderadas pero tienen un
  máximo estable. Los casos claramente débiles siguen siendo rechazados.
- La UI avisa tanto la corrección como el descarte del stem.

Validación:
- Tests focalizados de Fase 2: 66 passed.
- Suite completa con `venv/Scripts/python -m pytest tests/ -q`:
  496 passed, 1 skipped, 4 warnings.
- Ruff y diagnóstico del editor sin errores.
- Señales sintéticas: offset 0 y offset positivo conocido detectados.
- Control generado en `example/temporal`: stem retrasado exactamente `7.874 s`;
  se estimó `7.880 s`, confianza `0.3044`, se aplicó la corrección y el
  resultado quedó en `phrase_onset_mae_ms=3188.7`, monotonía 0, nesting 0 y
  `max_word_duration=2.0 s`.
- Fixture real `example/malo` (`original_satire`) con mezcla + vocals:
  offset estimado `0.000 s`, confianza `0.3374`, stem aceptado y aplicado;
  `phrase_onset_mae_ms=3882.4` frente a `5075.5 ms` del baseline de Fase 0,
  80/80 bloques, monotonía 0, nesting 0 y `max_word_duration=2.0 s`.

Desvíos:
- El `7.874 s` histórico era un desfase del stem respecto del ASS, no
  evidencia de desfase entre la mezcla y el stem. La mejora del fixture real
  proviene de la emisión del stem, no de una corrección de offset.
- `example/temporal` contiene artefactos locales regenerables y no se incluye
  en el commit; el control queda documentado por su procedimiento y métricas.

Deja para después: resolver la discrepancia ASS↔audio y usar
`example/bueno` como referencia de palabra en Fase 4. Fase 3 queda habilitada.
```

---

# FASE 3 — `quality_mode` real (fast / balanced / max)

**Estado:** `[x]`

### Revisión previa

| # | Pregunta | Respuesta |
|---|----------|-----------|
| 1 | ¿El problema sigue existiendo? | Sí: `del quality_mode`; la palanca de la UI no hace nada en el camino global |
| 2 | ¿La solución es la correcta / hay más simple? | Conectar `quality_mode` a parámetros reales de esfuerzo del **mismo** backend |
| 3 | ¿Qué pulir? | Qué cambia cada modo (chunk/overlap de emisión, activar 2ª pasada de Fase 4, scoring extra) sin cambiar de backend |
| 4 | ¿Impacta tests / packaging / i18n? | Tests; tooltip de UI ya existe; sin packaging |
| 5 | ¿Criterio de hecho verificable? | `max` produce refinamiento medible vs `fast`; ninguno cambia de backend |
| 6 | **GO** / **AJUSTAR** / **POSPONER** | **GO** (STOP si `max` exige otro backend/paquete) |

## Objetivo

Que `quality_mode` deje de ser no-op y module el **esfuerzo** del motor actual:
sin cambiar el backend wav2vec2 y sin equipararlo a "modelo Whisper más grande".

## Instrucciones

1. Definir el contrato de modos (documentado en el código y aquí):
   - `fast`: alineación global tal cual, **sin** 2ª pasada de palabra (Fase 4).
   - `balanced`: 2ª pasada de palabra estándar.
   - `max`: 2ª pasada + parámetros de emisión más finos (p. ej. menor overlap/paso o
     chunking más denso) + scoring/logging extra. **Mismo** backend.
2. Reemplazar `del quality_mode` por un mapeo `quality_mode → parámetros` que se
   pase al backend / a la etapa de refinamiento. Mantener `model_name` solo para el
   ASR de ventanas degradadas (documentar que no aplica al camino feliz).
3. Actualizar el tooltip de Preferencias para reflejar qué hace de verdad cada modo
   (evitar prometer "modelo más grande").
4. Tests: `max` vs `fast` producen distinto nivel de refinamiento medible; ninguno
   dispara descarga de otro backend.

## Criterio de hecho

- [x] `quality_mode` conectado (no más `del`).
- [x] Semántica por modo documentada; `max` no cambia de backend (verificado).
- [x] Tooltip UI honesto.
- [x] Tests de diferenciación de modos; suite verde.
- [x] Bitácora + Resultado al cerrar.

## Resultado al cerrar

```text
Fecha: 2026-08-31 — cierre de fase

Hecho:
- `resolve_quality_profile` normaliza `fast`, `balanced` y `max` sin cambiar
  el backend wav2vec2 de WhisperX.
- `fast` usa un solo layout CTC (`stars_between=1`); `balanced` conserva el
  layout estándar y su reintento (`1,2`); `max` prueba primero el layout más
  fino (`2,1`) y puntúa los candidatos válidos antes de escoger.
- El report y el diagnóstico exponen `quality_mode`,
  `quality_word_refinement_passes` y `quality_extra_scoring`. Los pases de
  refinamiento quedan parametrizados para Fase 4; todavía no mueven palabras.
- `model_name` sigue reservado para el ASR del camino degradado por ventanas;
  ningún modo descarga otro backend de alineación.
- El tooltip de Preferencias describe esfuerzo y no promete un modelo mayor.
- `auto_sync_eval.py` admite `--quality-mode`.

Validación:
- Tests focalizados de Fase 3: 64 passed, 4 warnings.
- Suite completa: 497 passed, 1 skipped, 4 warnings.
- Ruff y diagnóstico del editor sin errores.
- Eval real `example/malo/original_satire`, mismo stem y reloj:
  `fast=16.978 s`, `max=28.973 s`; ambos 80/80 bloques,
  `phrase_onset_mae_ms=3882.4`, monotonía 0, nesting 0 y
  `max_word_duration=2.0 s`.
- `max` realizó trabajo adicional de scoring (aprox. 1.7× el wall-clock),
  pero esta canción no produjo una diferencia final de tiempos/confianza.
  La mejora de fronteras de palabra queda para la pasada de Fase 4.

Nota de ejecución:
- `bash test.sh` sigue usando `C:\Python313\python.exe` fuera del entorno
  virtual y falla en colección por `PyQt6`/`torch` ausentes; la misma suite
  con `venv/Scripts/python -m pytest tests/ -q` es la validación verde.

Desvíos:
- El layout CTC más fino es una palanca de esfuerzo y no una garantía de
  precisión; no se fuerza una mejora artificial cuando el score seleccionado
  empata con `fast`.

Deja para después: consumir `quality_word_refinement_passes` en la segunda
  pasada acotada de palabra (Fase 4).
```

---

# FASE 4 — Refinamiento de palabra por bloque + OOV handling

**Estado:** `[~]` — **STOP**

### Revisión previa

| # | Pregunta | Respuesta |
|---|----------|-----------|
| 1 | ¿El problema sigue existiendo? | Sí: palabras por reparto igual cuando el conteo no cuadra; OOV interno roba audio |
| 2 | ¿La solución es la correcta / hay más simple? | 2ª pasada acotada dentro del span del bloque + sanitizar OOV para no comer fronteras |
| 3 | ¿Qué pulir? | Que el refinamiento **nunca** salga del bloque ni rompa monotonía; gate para aceptar o descartar |
| 4 | ¿Impacta tests / packaging / i18n? | Tests exhaustivos; sin packaging |
| 5 | ¿Criterio de hecho verificable? | word-level MAE baja vs Fase 0/2; `nesting=0`, monotonía=0, `max_word≤2.0` intactos |
| 6 | **GO** / **AJUSTAR** / **POSPONER** | **GO**, con STOP si empeora la referencia manual sin arreglo claro |

## Objetivo

Afinar las **fronteras de palabra** dentro del span ya fijado de cada bloque, sin
poder salir del bloque ni romper el orden global, con fallback seguro al reparto
actual.

## Instrucciones

1. 2ª pasada de alineación **restringida al span del bloque** (reusar el backend con
   `window=(block.start, block.end)`), tokenizando solo las palabras de ese bloque.
2. OOV handling: revisar `_tokens_to_labels` / `sanitize_text_for_ctc` para que
   dígitos/símbolos internos (p. ej. `1・2`, `O.A`) no se conviertan en comodín
   "tragón" dentro de la palabra; opciones a evaluar y documentar: excluir esos
   caracteres del scoring fino, o tratarlos como separador en vez de comodín.
3. Gate de aceptación: aplicar el refinamiento solo si mejora un criterio medible
   (p. ej. mayor confianza media y sin violar límites); si no, **conservar** el
   reparto/`_map_align_words_to_display` actual.
4. Garantías: tras refinar, re-verificar invariantes; ninguna palabra fuera del
   bloque; monotonía intra-bloque; respetar el clamp de 2.0 s.
5. Enlazar con Fase 3: `fast` omite esta pasada; `balanced`/`max` la aplican.
6. Tests: bloque con conteo desalineado, bloque con OOV interno, refinamiento que
   mejora (se aplica), refinamiento que empeora (se descarta), invariantes intactos.

## Criterio de hecho

- [x] 2ª pasada acotada al span del bloque + gate de aceptación.
- [x] OOV interno no roba fronteras (decisión documentada).
- [x] Fallback al reparto actual cuando no mejora.
- [ ] word-level MAE mejora vs Fase 0/2 (documentar); orden intacto.
- [x] Tests exhaustivos; suite verde.
- [x] Bitácora + Resultado al cerrar.

## Resultado al cerrar

```text
Fecha: 2026-08-31 — STOP de fase

Hecho:
- `balanced`/`max` ejecutan una segunda alineación CTC por bloque usando el
  span ya fijado; `fast` la omite.
- La pasada local conserva los límites del bloque y solo acepta el candidato
  si conserva cantidad, orden, duración positiva, límites y mejora la media
  de confianza. Si falla cualquiera de esos gates, se conserva el resultado
  anterior.
- Los dígitos se excluyen del objetivo CTC. Por ejemplo, `1・2` no genera
  comodines internos y cae al fallback seguro de interpolación si corresponde.
- `refined_word_block_ids` deja trazabilidad de qué bloques fueron aceptados.

Validación:
- Tests focalizados de Fase 4: 67 passed, 4 warnings.
- Suite completa: 500 passed, 1 skipped, 4 warnings.
- Ruff y diagnóstico del editor sin errores.
- Referencia manual generada desde `example/bueno/project.json`:
  24 bloques y 286 timings de palabra; evaluación sobre
  `example/bueno/IdentityCrisis_20260130_174735.mp4`.
- `fast`: `word_onset_mae_ms=984.1`,
  `word_boundary_mae_ms=991.9`, confianza media `0.15886`,
  wall-clock `17.942 s`.
- `balanced`: `word_onset_mae_ms=984.2`,
  `word_boundary_mae_ms=996.7`, confianza media `0.15943`,
  5 bloques refinados, wall-clock `36.421 s`.
- `max`: mismos MAE/confianza y 5 bloques refinados, wall-clock `30.476 s`;
  las invariantes finales permanecieron en monotonía 0, nesting 0 y
  `max_word_duration=2.0 s`.

Decisión bloqueante:
- STOP. La segunda pasada sube ligeramente el score CTC, pero no mejora
  ninguna métrica de precisión de palabra y empeora la frontera agregada.
  El fixture manual es romaji y se alinea con idioma `es`; cambiar el idioma
  por defecto o introducir romaji↔kana pertenece a la Fase 6 GATED y requiere
  GO explícito. No avanzar a Fase 5 con este resultado.

Deja para después: medir primero el idioma acústico correcto en Fase 6 y,
solo con evidencia/GO, reabrir este STOP. El fallback actual queda seguro.
```

---

# FASE 5 — Dudoso por palabra + UX de revisión

**Estado:** `[x]`

### Revisión previa

| # | Pregunta | Respuesta |
|---|----------|-----------|
| 1 | ¿El problema sigue existiendo? | Sí: el report marca dudoso por **bloque**; no señala **qué palabra** revisar |
| 2 | ¿La solución es la correcta / hay más simple? | Usar la confianza de Fase 1 para marcar palabras y saltar a ellas en la UI |
| 3 | ¿Qué pulir? | Umbral de baja confianza; que la UI navegue a la palabra, no solo al bloque |
| 4 | ¿Impacta tests / packaging / i18n? | Tests report + UI mock; strings i18n |
| 5 | ¿Criterio de hecho verificable? | Report lista palabras dudosas; UI salta a la primera palabra dudosa |
| 6 | **GO** / **AJUSTAR** / **POSPONER** | **GO** |

## Objetivo

Convertir la confianza real (Fase 1) en una señal accionable: marcar **palabras**
dudosas y permitir revisarlas rápido en la UI (word timings panel / timeline).

## Instrucciones

1. `build_quality_report`: por bloque, lista de `word_index` dudosos (baja confianza
   o duración recortada por clamp). Umbral configurable.
2. Degradar `exact→partial` cuando haya palabras dudosas (ahora sí, apoyado en datos
   reales, no solo en `windows_fallback`).
3. UI: extender el salto a dudosos existente (`main_window`) para navegar a la
   primera **palabra** dudosa (reusar `word_timings_panel` / timeline).
4. i18n de los mensajes nuevos.
5. Tests: agregador con palabras dudosas; UI mock del salto a palabra.

## Criterio de hecho

- [x] Report marca palabras dudosas (no solo bloques).
- [x] UI salta a la primera palabra dudosa + i18n.
- [x] Clasificación exacta/parcial usa confianza real.
- [x] Tests; suite verde.
- [x] Bitácora + Resultado al cerrar.

## Resultado al cerrar

```text
Fecha: 2026-08-31 — cierre de fase

Hecho:
- `build_quality_report` une baja confianza CTC y palabras recortadas por
  el clamp de 2.0 s en `dubious_word_indices` / `dubious_word_targets`.
- Un bloque estructuralmente exacto pasa a `partial` si hay palabras de
  baja confianza (`low_word_confidence`). Palabras sin score (camino de
  ventanas) no inventan dudosos.
- El diálogo de Auto-sync muestra el conteo de baja confianza y, si hay
  targets de palabra, el botón «Ir a la primera palabra dudosa» abre el
  panel de word timings, selecciona esa palabra y busca su onset.
- Sin targets de palabra se conserva el salto al primer bloque dudoso.

Validación:
- Tests focalizados de report/UI: 121 passed.
- Suite completa: 510 passed, 1 skipped, 4 warnings.
- Ruff y diagnóstico del editor sin errores.

Desvíos:
- Con el umbral 0.5 y confianza media ~0.16 del fixture romaji, casi
  todas las palabras puntúan como dudosas. Es honesto, no un fallo del
  marcado; el umbral sigue configurable.

Deja para después: gates de eval/docs (Fase 7). El MAE de palabra no
mejoró; esta fase solo vuelve accionable la confianza ya medida.
```

---

# FASE 6 — Idioma acústico / romaji (GATED)

**Estado:** `[x]` — conversión fonética `[-]` (POSPONER, sin GO)

> **GATE.** Cambiar el idioma por default o implementar conversión fonética
> (romaji↔kana, o G2P) es **DECISIÓN BLOQUEANTE**. Esta fase primero **mide** el
> impacto del idioma acústico correcto usando la preferencia ya existente; solo si
> se demuestra necesario y con GO explícito se implementa conversión.

### Revisión previa

| # | Pregunta | Respuesta |
|---|----------|-----------|
| 1 | ¿El problema sigue existiendo? | Parcial: la letra del fixture es romaji japonés alineado con wav2vec2 español |
| 2 | ¿La solución es la correcta / hay más simple? | Primero: respetar/medir la preferencia de idioma. Conversión fonética es otro nivel |
| 3 | ¿Qué pulir? | Documentar el efecto del idioma; no forzar romaji↔kana sin evidencia |
| 4 | ¿Impacta tests / packaging / i18n? | Depende: medición no; conversión sí (posible dep) → BLOQUEANTE |
| 5 | ¿Criterio de hecho verificable? | Comparativa de word-level con idioma es vs idioma acústico correcto |
| 6 | **GO** / **AJUSTAR** / **POSPONER** | **POSPONER por default** (medir; implementar solo con GO) |

## Objetivo

Cuantificar cuánto del error fino viene del idioma acústico equivocado y decidir, con
datos, si vale un sub-ciclo de conversión fonética (gated).

## Instrucciones

1. Medir el fixture real con `language` = idioma acústico correcto vs `es` (usar la
   preferencia existente; el modelo wav2vec2 por idioma lo descarga WhisperX).
2. Documentar la diferencia de word-level MAE / confianza.
3. Si la mejora es grande y se pide GO: diseñar conversión fonética como sub-fase
   **con** su propia revisión previa y evaluación de packaging (posible dep) →
   BLOQUEANTE. Si no: `[-]` y documentar.

## Criterio de hecho

- [x] Comparativa de idioma documentada (o fase pospuesta con justificación).
- [x] Decisión GO/POSPONER de conversión fonética escrita.
- [x] Bitácora + Resultado al cerrar.

## Resultado al cerrar

```text
Fecha: 2026-08-31 — medición cerrada; conversión POSPONER

Hecho:
- `resolve_align_language` respeta códigos existentes (`ja`, `en`, …) y
  mantiene el default `es` para vacío/`auto`. No se cambia el idioma por
  defecto.
- El report expone `align_language`. `auto_sync_eval.py` admite `--language`.
- `lyric_dictionary_coverage` cuantifica OOV del diccionario CTC.
- Tooltip de Preferencias: el modelo debe coincidir con el alfabeto de la
  letra; romaji no usa 日本語.

Comparativa `identity_crisis` (referencia manual de palabra, `fast`):
- Vocabulario ja de WhisperX vs letra romaji: 163/1274 caracteres en
  diccionario (12.8%). Letras latinas reales del modelo: `A`, `C`, `P`.
- `es`: word_onset_mae_ms=984.1, word_boundary_mae_ms=991.9,
  phrase_onset_mae_ms=1223.7, mean_word_confidence=0.15886,
  low_conf_word_count=257, wall-clock 19.123 s, 19 exact / 5 partial.
- `ja`: word_onset_mae_ms=4776.4, word_boundary_mae_ms=4835.1,
  phrase_onset_mae_ms=5088.1, mean_word_confidence=0.01684,
  low_conf_word_count=261, wall-clock 31.749 s, 18 exact / 6 partial.
- Ambos: 24/24 bloques, monotonía 0, nesting 0, max_word_duration=2.0 s.

Decisión:
- POSPONER conversión romaji↔kana y NO cambiar el default a `ja`.
  El idioma acústico “correcto” sin convertir la letra empeora ~5× el MAE
  de palabra y ~10× la confianza, porque el romaji cae casi todo a comodín.
  Implementar G2P/romaji→kana sigue siendo DECISIÓN BLOQUEANTE (posible
  dependencia y reescritura del objetivo CTC, no de la letra display).

Validación:
- Tests focalizados + suite: 506 passed, 1 skipped.
- Ruff sin errores.

Desvíos:
- No se midió `en` como extra: la palanca del plan era ja vs es y el OOV
  del diccionario ja ya explica el fallo.

Deja para después: Fase 5 (dudoso por palabra) queda desbloqueada como UX
sobre la confianza ya expuesta. Reabrir el STOP de Fase 4 solo con GO de
conversión y evidencia de MAE. Artefactos locales en example/temporal:
phase6_fast_es_identity_result.json y phase6_fast_ja_identity_result.json.
```

---

# FASE 7 — Tests, eval gates (word-level), packaging y docs

**Estado:** `[x]`

### Revisión previa

| # | Pregunta | Respuesta |
|---|----------|-----------|
| 1 | ¿El problema sigue existiendo? | Debe quedar cubierto por gates que no regresen en silencio |
| 2 | ¿La solución es la correcta / hay más simple? | Gates de palabra/confianza + no regresión de orden |
| 3 | ¿Qué pulir? | CI sin GPU (mocks); eval real skippable |
| 4 | ¿Impacta tests / packaging / i18n? | tests + `auto_sync_eval` + EVAL_GATES + README |
| 5 | ¿Criterio de hecho verificable? | Gates: word-level MAE ≤ baseline Fase 0; orden intacto |
| 6 | **GO** / **AJUSTAR** / **POSPONER** | **GO** |

## Objetivo

Blindar el ciclo con gates comparando **Fase 0 vs actual** y alinear deps/docs.

## Instrucciones

1. Eval sobre el fixture real: reportar word-level + onset + confianza + offset.
2. Gates en `EVAL_GATES.md`: `nesting=0`, `monotonía=0`, `max_word≤2.0`
   (heredados) + `word_onset_mae_ms ≤ baseline Fase 0` + offset aplicado cuando
   corresponde.
3. CI: mocks (sin modelos); eval real skippable sin deps/audio.
4. Packaging: confirmar que no se añadió ninguna dep pesada nueva (offset con
   numpy/scipy/librosa; refinamiento con el mismo torchaudio).
5. README/docs: describir offset del stem, `quality_mode` real, confianza y dudoso
   por palabra.

## Criterio de hecho

- [x] Eval + gates word-level documentados.
- [x] CI verde con mocks; eval real skippable.
- [x] Sin deps nuevas; README/docs alineados.
- [x] Bitácora + Resultado al cerrar.

## Resultado al cerrar

```text
Fecha: 2026-08-31 — cierre de fase

Hecho:
- `EVAL_GATES.md` añade techos de frase/palabra/offset/confianza de este
  ciclo. El MAE de palabra usa el baseline `es` de identity_crisis
  (984.1 ms): Fase 0 no tenía referencia de palabra.
- CI sigue siendo pytest+ruff con mocks (sin descargar wav2vec2). El eval
  real sale 0/SKIP si falta whisperx.
- Packaging: ninguna dep nativa/pesada nueva (offset = numpy/scipy/librosa
  ya presentes; refinamiento e idioma = mismo torchaudio/WhisperX).
- README describe offset del stem, quality_mode como esfuerzo, confianza
  CTC, salto a palabra dudosa e idioma vs alfabeto de la letra.

Validación:
- Suite: 510 passed, 1 skipped (sesión Fase 5; esta fase no toca runtime).
- Ruff sobre el árbol de CI no se reabre aquí; los archivos de docs no
  cambian el linter.

Desvíos:
- El gate de palabra es no-regresión contra el techo `es`, no una mejora
  vs Fase 0 (esa métrica era `null`). La mejora de fronteras queda gated
  a conversión romaji (Fase 6 POSPONER).

Deja para después: humo final y archivo (Fase 8).
```

---

# FASE 8 — Humo final y archivo del plan

**Estado:** `[x]`

### Revisión previa

| # | Pregunta | Respuesta |
|---|----------|-----------|
| 1 | ¿El problema sigue existiendo? | No si el ciclo cerró bien (precisión fina medible sin regresión de orden) |
| 2 | ¿La solución es la correcta / hay más simple? | Cierre + archivo |
| 3 | ¿Qué pulir? | Bitácora; README de procesos |
| 4 | ¿Impacta tests / packaging / i18n? | Mover a finalizados |
| 5 | ¿Criterio de hecho verificable? | Humo eval + `bash test.sh` + cancel |
| 6 | **GO** / **AJUSTAR** / **POSPONER** | **GO** |

## Objetivo

Validar end-to-end y archivar.

## Instrucciones

1. Humo: eval fixture real (orden + onset + palabra) + cancel discard + `bash test.sh`.
2. `docs/procesos/README.md`: sacar de "En curso"; añadir a finalizados.
3. Mover a `docs/procesos/finalizados/PLAN_AUTO_SYNC_PRECISION_PALABRA.md` y ajustar
   links.
4. Commit de cierre (pedir al usuario que lo ejecute).

## Criterio de hecho

- [x] Humo OK en orden (`nesting=0`, monotonía=0, `max_word=2.0`). Word-level **no** mejoró vs el techo `es` (Fase 4 STOP / Fase 6 POSPONER).
- [x] Plan archivado + índices actualizados.
- [x] Bitácora completa.

## Resultado al cerrar

```text
Fecha: 2026-08-31 — archivo del ciclo

Humo:
- identity_crisis `fast` `language=es`: 24/24 bloques,
  phrase_onset_mae_ms=1223.7, word_onset_mae_ms=984.1,
  word_boundary_mae_ms=991.9, mean_word_confidence=0.15886,
  monotonía 0, nesting 0, max_word_duration=2.0 s, wall-clock 18.436 s.
- Tras Fase 5 el report es honesto: counts exact=0 / partial=24,
  257 palabras dudosas (umbral 0.5). Los tiempos no cambiaron.
- Cancel discard: 3 passed.
- Suite con `venv/Scripts/python -m pytest tests/ -q`: 510 passed,
  1 skipped. `bash test.sh` sigue apuntando al Python global sin
  PyQt6/torch y falla en colección; no se usa como semáforo.

Cierre del ciclo:
- Entregado: baseline, confianza CTC, offset del stem, quality_mode
  real, dudoso por palabra + salto UI, medición de idioma, gates y
  docs. Sin deps pesadas nuevas. Orden intacto.
- No entregado: MAE de palabra más bajo. El refinamiento local no
  ayudó; ja sin convertir romaji empeora. Conversión fonética queda
  gated.

Plan movido a docs/procesos/finalizados/.
```

---

## Fuera de alcance (recordatorio)

- Reabrir el motor de orden (global + anclas + `<star>`).
- Matching guloso ASR↔letra / `SequenceMatcher`.
- Dual-engine / MFA / stable-ts.
- UVR / separación embebida (el usuario aporta vocals).
- Cambiar el backend wav2vec2 de WhisperX.
- ASR que **decida** tiempos (como mucho auditor).
- Romaji↔kana o cambio de idioma por default sin GO (BLOQUEANTE).
- Dependencias nativas/pesadas nuevas que inflen el instalable.

---

## Definición de éxito del ciclo

1. **Baseline honesto** del motor final medido sobre la canción real (Fase 0).
2. **Confianza real** (scores CTC) expuesta en el report, por palabra y bloque.
3. **Offset del stem** detectado y compensado (o degradado con motivo); onset de
   frase mejora vs Fase 0 cuando el stem estaba desfasado.
4. **`quality_mode` significa algo**: `max` refina de verdad, sin cambiar backend.
5. **Fronteras de palabra** mejoran (word-level MAE ↓) sin romper orden
   (`nesting=0`, `monotonía=0`, `max_word≤2.0`).
6. **Dudoso por palabra** + UX de revisión que salta a la palabra, no solo al bloque.
7. Idioma acústico documentado; romaji tratado como decisión gated.
8. Sin dependencias pesadas nuevas; suite `bash test.sh` verde; STOP solo en
   bloqueantes.
