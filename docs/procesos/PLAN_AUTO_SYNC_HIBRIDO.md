# Plan — Auto-Sync híbrido (anclas automáticas + doble alineador + modelado musical)

Plan de fondo para llevar el Auto-Sync a calidad de producto final: cargar canción,
pulsar Auto-Sync, revisar solo las pocas palabras marcadas como dudosas.

Nace del análisis de oct 2026 sobre el corpus real (`OriginalSatireKaraoke*`,
`IdentityCrisis*`, `phoneme_ipa`, `ja`):

- Confianzas por sílaba 0.01–0.5 (67/83 bloques `partial`): el modelo
  `wav2vec2-lv-60-espeak-cv-ft` (habla leída) apenas reconoce canto.
- `phrase_onset_mae_ms` 2658 ms y mediana 1.7 s con voz limpia; `word_onset_mae_ms`
  ~984 ms. Competidores típicos: < 200–300 ms.
- Sin anclas manuales el motor degrada a reparto por speech-clock.
- Huecos entre palabras (mediana 80 ms) y tope de 2.0 s por palabra que corta notas
  sostenidas.
- Corpus de evaluación ≈ 1 canción; `correction_rate` es binario por bloque y
  `delta_timing_mean_ms` sale `0.0`.

Los ciclos previos pulieron G2P sobre una canción. El cuello de botella es el modelo
acústico, la dependencia de anclas manuales y la medición. Este plan ataca esos tres.

---

## Contexto de producto (fijado con el usuario)

| Tema | Decisión |
|------|----------|
| Idioma | Japonés con inglés intercalado. Letra visible en **romaji** (sagrada). Kana/kanji original **opcional** como ayuda de alineación. |
| Recursos | Uso personal: **tamaño y velocidad no importan**. Siempre modelos grandes, ensemble, máxima calidad. GPU si existe, CPU aceptable. |
| Etiquetado manual | **No** depender de corregir canciones enteras a mano. La evaluación usa referencias externas + correcciones pasivas. |
| Licencias | Uso personal: MMS (CC-BY-NC) y similares son aceptables; registrar en `model_registry`. |

---

## Arquitectura objetivo

```
Mezcla ──► [1 Separación] ──► voz principal seca
                                  │
Letra romaji ──► [T Texto de alineación] ──► romaji / kana / IPA por palabra (índice 1:1)
                                  │
              ┌───────────────────┴───────────────────┐
              ▼                                       ▼
   [2 Ubicación gruesa]                         (anclas manuales,
   Whisper large-v3 transcribe                   si existen, mandan)
   + alineación DP global letra↔transcripción
   → anclas automáticas
              │
              ▼
   [3 Alineación fina]  dos motores independientes entre anclas
   (candidatos: Whisper/stable-ts align, MMS_FA romaji, phoneme_ipa, SOFA)
              │
              ▼
   [4 Fusión + confianza]  acuerdo → aceptar; desacuerdo → dudosa
              │
              ▼
   [5 Modelado musical]  sostenido, cierre de huecos, onsets, moras → \kf
              │
              ▼
   Invariantes existentes (orden, anidamiento, identidad) + sync report por palabra
```

Se **conserva**: `sync_invariants.py`, `cuts.py` (cortes duros), identidad 1:1 de
bloques, `sync_reports/`, tests por anillos, `AlignmentBackend` como contrato.

Se **sustituye**: anclas manuales obligatorias, speech-clock como camino sin anclas,
confianza de un solo CTC, `clamp_suspicious_durations` a 2.0 s por palabra,
sílabas derivadas de picos de fonema.

### Regla revisada: matching

Los planes previos prohibían "matching". Lo prohibido sigue siendo el **matching
guloso** (`SequenceMatcher`, emparejar por orden de aparición). Se **permite**
alineación **global por programación dinámica** (Needleman-Wunsch / DTW) entre la
transcripción ASR y la letra: es monótona por construcción, respeta el orden y solo
produce anclas cuando el emparejamiento es de alta confianza.

---

## Capa T — Texto de alineación (transversal)

La letra visible nunca cambia. Cada motor recibe su propia representación, generada
**por palabra** para que el mapeo a `word_index` sea trivial:

| Motor | Entrada | Origen |
|-------|---------|--------|
| Whisper (ja) | kana (o kanji/kana original si el usuario lo aporta) + inglés en latino | romaji→kana determinista (tabla inversa de `_ROMAJI_MORA_MAP`, incl. `ō/ou`, `ē`, sokuon `kk`, `n'`) |
| MMS_FA | romaji tal cual (ya es romanización) | directo |
| phoneme_ipa | IPA | `g2p.py` existente |

Clasificación de palabra japonés/inglés: reutilizar `romaji_to_ipa()` (`None` →
inglés) + lista de excepciones (`bye`, `yeah`, `no way`, abreviaturas).

Si el usuario aporta letra original (kana/kanji): convertirla a romaji (pykakasi /
cutlet), alinearla con la letra romaji por DP para heredar el mapeo de palabras, y
usar el original como entrada de Whisper.

---

## Evaluación sin etiquetado manual

| Fuente | Qué aporta | Coste para el usuario |
|--------|-----------|-----------------------|
| **UltraStar `.txt`** (comunidad; muchas canciones anime/J-pop/vocaloid ya en romaji, timing por sílaba) | Referencia de inicio/fin por sílaba en decenas de canciones | Conseguir el `.txt` de canciones cuyo audio ya tiene |
| **Correcciones pasivas** | Cada palabra que el usuario mueve en uso normal queda registrada (auto vs final) | Ninguno |
| **Revisión con "aceptar"** (Fase 7) | Palabras revisadas y aceptadas pasan a referencia | Mínimo |
| **Acuerdo entre motores** | Proxy de error sin referencia | Ninguno |
| Proyectos existentes | Smoke test / no-regresión | Ninguno |

Notas UltraStar: timing en beats (`BPM`, `GAP`), ruido propio ~50–100 ms; su audio
puede diferir del del usuario → estimar offset global por correlación y descartar
canciones con offset no fiable o tempo distinto.

### Métricas canónicas (por palabra y por sílaba)

- `onset_within_100ms`, `onset_within_250ms` (% palabras) — **KPI principal**.
- `word_onset_mae_ms`, mediana, p90.
- `word_end_mae_ms` (con modelado de sostenido).
- `dubious_precision` / `dubious_recall`: ¿las palabras marcadas son las erróneas
  (error > 250 ms)?
- `dubious_rate`: % palabras marcadas (carga de revisión).

### Objetivos finales (a recalibrar tras la línea base de Fase 0)

| Métrica | Objetivo |
|---------|----------|
| `onset_within_250ms` | ≥ 92 % |
| `onset_within_100ms` | ≥ 75 % |
| `dubious_recall` (errores > 250 ms marcados) | ≥ 85 % |
| `dubious_rate` | ≤ 10 % |
| Anclas manuales necesarias | 0 |
| Invariantes (monotonía, anidamiento) | 0 violaciones |

---

## Fases

Leyenda: `[ ]` Pendiente · `[~]` En curso · `[x]` Hecho · `[-]` Cancelado.
Cada fase se cierra con resultados medidos en el set de evaluación, nunca en una
sola canción.

### Fase 0 — Banco de evaluación `[ ]`

- [ ] Importador UltraStar → `reference.json` (palabra + sílaba, segundos), con
      agrupación de sílabas UltraStar en palabras de la letra romaji vía DP.
- [ ] Estimación/validación de offset referencia↔audio; descarte automático.
- [ ] Runner `build_tools/auto_sync_bench.py`: N canciones × M motores, caché de
      audio separado y emisiones, salida JSON + tabla.
- [ ] Sync report **por palabra** (inicio/fin/score/motor) y registro de diff
      auto→final al guardar; arreglar `delta_timing_mean_ms`.
- [ ] Línea base del sistema actual registrada en este plan.

**Hecho cuando:** ≥ 8 canciones con referencia válida (meta 15+) y línea base
publicada aquí.

### Fase 1 — Capa de texto de alineación `[ ]`

- [ ] `alignment/align_text.py`: romaji→kana, clasificación ja/en por palabra,
      representación por motor con índice de palabra 1:1.
- [ ] Letra original opcional en el proyecto (`lyrics_original`), mapeo DP.
- [ ] Tests anillo A: tabla de moras completa, long vowels, sokuon, `n`, mezcla
      ja/en, casos del corpus (`bye`, `O.A`, `kēsu`).

**Hecho cuando:** 100 % de palabras del set convertidas sin pérdida de índice.

### Fase 2 — Spike de motores de alineación fina `[ ]`

Candidatos (backend `AlignmentBackend` cada uno, misma ventana y anclas de
referencia para comparar solo la capa fina):

- [ ] Whisper large-v3 alineación forzada de texto (stable-ts `align`) sobre kana.
- [ ] MMS_FA sobre romaji (existe; re-medir sobre voz principal).
- [ ] `phoneme_ipa` actual (línea base).
- [ ] SOFA (aligner orientado a canto) si hay modelo japonés utilizable.
- [ ] Variantes de entrada: voz cruda vs voz principal seca (requiere Fase 6
      parcial: se puede usar `audio-separator` ya en el spike).

**Hecho cuando:** tabla comparativa en este plan y elección de los **dos mejores
motores complementarios** (no solo los dos mejores: interesa que fallen en sitios
distintos; medir correlación de errores).

### Fase 3 — Anclas automáticas `[ ]`

- [ ] Transcripción Whisper large-v3 (ja, word timestamps) de la voz.
- [ ] Alineación DP global transcripción↔letra a nivel kana/mora, con costes de
      sustitución fonética y gaps.
- [ ] Selección de anclas: tramos con racha de coincidencias y score alto;
      monotonía garantizada; anclas manuales del usuario tienen prioridad.
- [ ] Retirar speech-clock/equal-split como camino sin anclas (queda solo como
      último recurso marcado).

**Hecho cuando:** sin anclas manuales, ≥ 95 % de bloques con inicio de frase
< 500 ms del de referencia.

### Fase 4 — Fusión y confianza `[ ]`

- [ ] Correr los dos motores elegidos entre anclas.
- [ ] Por palabra: acuerdo (< X ms) → combinar (mediana/peso por fiabilidad
      medida); desacuerdo → elegir el de mayor fiabilidad histórica y marcar dudosa.
- [ ] Calibrar X y pesos en el set (validación cruzada: no calibrar y medir en las
      mismas canciones).

**Hecho cuando:** `dubious_recall` ≥ 85 % con `dubious_rate` ≤ 10 %.

### Fase 5 — Modelado musical `[ ]`

- [ ] Fin de palabra: extender hasta el siguiente inicio mientras la envolvente del
      stem siga activa; respiraciones reales (silencio) cortan.
- [ ] Sustituir el tope de 2.0 s por palabra por un límite basado en actividad vocal.
- [ ] Sílabas = **moras** desde la capa T (no picos de fonema); ajuste de inicio a
      onsets / cambios de pitch del stem (librosa `onset`, `pyin`).
- [ ] Corrección de sesgo sistemático (error con signo medido en Fase 0/2).

**Hecho cuando:** `word_end_mae_ms` y `onset_within_100ms` mejoran vs Fase 4 sin
regresión de invariantes; `\kf` sin pausas en frases ligadas.

### Fase 6 — Separación integrada `[ ]`

- [ ] `audio-separator`: Roformer (voz) → modelo karaoke (voz principal vs coros)
      → de-reverb. Caché por hash de audio en `files-used/`.
- [ ] Si el usuario aporta stem de voz, usarlo como entrada de los pasos 2–3 de
      la cadena (karaoke + de-reverb), no saltárselos.
- [ ] Re-medir Fases 2–5 con la entrada definitiva.

**Hecho cuando:** la cadena integrada iguala o supera al stem manual UVR en el set.

### Fase 7 — Flujo de revisión `[ ]`

- [ ] Timeline/panel: "siguiente palabra dudosa", resaltado por confianza.
- [ ] "Aceptar" palabra/bloque → `timing_source=reviewed` → entra al corpus como
      referencia.

**Hecho cuando:** revisar una canción del set requiere visitar solo las dudosas.

### Fase 8 — Consolidación `[ ]`

- [ ] Motor híbrido como default; motores antiguos como opt-in o retirados.
- [ ] Limpieza de caminos muertos, docs (`README`, `CORPUS_ANALISIS.md`).
- [ ] Objetivos finales cumplidos y registrados.

---

## Riesgos

| Riesgo | Mitigación |
|--------|-----------|
| Pocas canciones UltraStar coinciden con el audio del usuario | Correcciones pasivas + revisión con "aceptar" alimentan el set con el tiempo |
| Whisper alucina en interludios / repite | VAD del stem + anclas solo con rachas de alta confianza; DP penaliza saltos |
| Inglés con acento japonés mal reconocido | Doble motor + marca de dudosa; Whisper ja suele transcribir loanwords en katakana → capa T genera katakana para palabras inglesas como variante |
| SOFA u otro candidato no instalable en Windows | Se descarta en Fase 2 sin bloquear |
| Dependencias pesadas (whisperx, stable-ts, audio-separator) en conflicto de versiones de torch | Fijar versiones en Fase 2; entorno validado antes de Fase 3 |

---

## Reglas heredadas

- Letra del usuario sagrada: nunca se reescribe la letra visible.
- Invariantes de orden y anidamiento: 0 violaciones en cualquier camino.
- Tests: anillos A/B en CI sin red ni GPU; anillo C (modelos reales) opt-in.
- Commits lógicos por fase; nunca `push` sin confirmación.

## Bitácora

| Fecha | Fase | Estado | Nota |
|-------|------|--------|------|
| 2026-10-25 | — | Plan creado | A partir del análisis de calidad del Auto-Sync |
