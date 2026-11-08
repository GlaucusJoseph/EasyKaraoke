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

## Estado (2026-11-07)

Implementado y en producción como motor predeterminado (`karaoke`). El set de
evaluación japonés ya tiene **9 canciones / 2093 palabras** (Fase 0 cerrada).
Siguiente: medir otros idiomas (UltraStar) y recalibrar con validación cruzada.

### Línea base ampliada (2026-11-07, 9 canciones japonesas)

`venv/Scripts/python -m build_tools.sync_bench.run --engines hybrid hybrid_mix_only`.
`ALL` = todas las palabras de referencia. `verified` = solo palabras tocadas
por el usuario (bloque movido a mano o palabra editada): **sesgo pesimista**,
porque son justo las difíciles. Las demás son salida del propio motor aceptada
sin cambios (**sesgo optimista**). La calidad real está entre ambas filas.

| Motor | Alcance | Palabras | <100 ms | <250 ms | Mediana | MAE | Dudosas |
|-------|---------|----------|---------|---------|---------|-----|---------|
| `hybrid` (mezcla + voz) | ALL | 2093 | 80.2 % | 85.5 % | 13 ms | 224 ms | 14.3 % |
| `hybrid` (mezcla + voz) | verified | 1040 | 63.0 % | 72.8 % | 34 ms | 409 ms | 24.5 % |
| `hybrid_mix_only` | ALL | 2093 | 79.3 % | 84.7 % | 18 ms | 239 ms | 36.3 % |
| `hybrid_mix_only` | verified | 1040 | 62.1 % | 71.9 % | 44 ms | 429 ms | 51.4 % |

Por canción (`hybrid`, ALL, <100 ms / MAE): identity_crisis 80 % / 88 ms ·
original_satire_v4 75 % / 146 ms · hiyori_ame 87 % / 411 ms ·
kyouhan_houjo 81 % / 108 ms · kyoumei_keishou 79 % / 555 ms ·
resistance 90 % / 77 ms · burden_of_guilt 74 % / 382 ms ·
i_love_you_26 88 % / 82 ms · resonica 72 % / 196 ms.

Lecturas: (1) la voz aporta poco a la precisión (+1 pt) pero **reduce a la
mitad las falsas dudosas** (36 % → 14 %); (2) los MAE altos con mediana baja
(hiyori_ame, kyoumei_keishou, burden_of_guilt) son pocos errores de segundos
(líneas enteras desplazadas): candidato a investigar antes de recalibrar.

### Resultados (set actual: 2 canciones, 422 palabras con referencia)

`identity_crisis` = referencia 100 % manual (la fiable). `original_satire` =
solo bloques manuales/ancla de `OriginalSatireKaraoke2`; parte de sus palabras
"manuales" son salida del motor viejo, así que es una referencia ruidosa.

| Motor | Anclas | IC <100 ms | IC <250 ms | IC MAE | OS <100 ms | OS <250 ms |
|-------|--------|-----------|-----------|--------|-----------|-----------|
| `phoneme_ipa` (anterior) | 1ª+última manual | 52.8 % | 73.4 % | 273 ms | 59.6 %* | 74.3 %* |
| `phoneme_ipa` (anterior) | ninguna | 0.3 % | 2.1 % | 9.1 s | 0 % | 1.5 % |
| `mms_fa` | 1ª+última manual | 44.1 % | 60.1 % | 824 ms | 45.6 % | 63.2 % |
| **`karaoke` (nuevo)** | **ninguna** | **80.1 %** | **95.5 %** | **88 ms** | **72.1 %** | **87.5 %** |
| `karaoke`, voz separada automáticamente | ninguna | 79.7 % | 95.5 % | 89 ms | 71.3 % | 87.5 % |
| `karaoke` + siglas deletreadas (actual) | ninguna | 80.1 % | 95.5 % | 88 ms | 74.3 % | 89.0 % |

`original_satire_v4` (OriginalSatireKaraoke4, primera canción corregida a mano
**sobre el motor nuevo**; referencia = sus 19 bloques manuales, es decir, los
difíciles): 70.5 % <100 ms, 76.8 % <250 ms; las dudosas cubren el 73 % de los
errores. De 350 palabras el usuario editó 41 (12 %), 18 de ellas marcadas.

\* inflado: la referencia OS contiene palabras producidas por ese mismo motor.

- Fin de palabra (mediana del error, IC): 118 ms → 54 ms.
- Palabras marcadas como dudosas: 5–11 %; capturan 30–60 % de los errores >250 ms.
  En IC, los errores no marcados son palabras donde los tres modelos coinciden
  entre sí (±40 ms) y discrepan ~0.4 s de la referencia manual antigua: es
  probable que ahí la imprecisa sea la referencia. Hace falta más evaluación
  para afinar la confianza (ver Pendiente).
- Tiempo: ~20 s por canción con GPU (+ ~70 s la primera vez si hay que separar
  la voz; queda en caché). El entorno tenía torch **solo CPU** pese a una RTX
  4060 Ti; se instaló `torch==2.8.0+cu128`.

---

## Arquitectura final

```
Mezcla ──► [Separación Kim MelBand-Roformer] ──► voz   (solo si no hay stem del usuario; caché)
                                                   │
Letra romaji ──► [Capa T align_text] ──► romaji / kana / ja-en por palabra (índice 1:1)
                                                   │
Anclas explícitas del usuario (opcionales) ──► ventanas independientes, frase congelada
                                                   │
   ┌───────────────────────┬───────────────────────┴──────────┐
   ▼                       ▼                                  ▼
karaoke_mix             karaoke_vocals                    kana_vocals
NextFire MMS-300m       NextFire MMS-300m                 sakasegawa wav2vec2-large
karaoke ja-Latn         karaoke ja-Latn                   hiragana CTC (inglés = <star>)
   └───────────────────────┴──────────────┬───────────────────┘
                                          ▼
          Fusión por palabra: ≥2 de acuerdo (±120 ms) → promedio;
          sin mayoría → mejor opinión + dudosa. Corrección de sesgo +60 ms.
                                          ▼
          Modelado musical: legato (fin = siguiente inicio salvo pausa >350 ms),
          sostenido de fin de frase por actividad vocal (≤4 s), sílabas por mora
                                          ▼
          build_quality_report → resumen, F8 / "Aceptar palabra", sync_reports
```

Código: `src/core/hybrid_sync.py`, `src/core/alignment/{align_text,char_ctc,kana_ctc}.py`,
`src/core/separation.py`, `src/core/review.py`; despacho en
`auto_sync.sync_lyrics_to_audio(align_engine="karaoke")`.

### Decisiones tomadas con datos (desvíos respecto al plan inicial)

| Plan inicial | Decisión | Evidencia |
|--------------|----------|-----------|
| Fase 3: anclas automáticas Whisper + DP | **Cancelada.** El modelo de karaoke alinea la canción entera sin anclas | Sin anclas supera al motor anterior *con* anclas (80 % vs 53 % <100 ms) |
| Fase 2: Whisper/stable-ts, SOFA como candidatos | NextFire karaoke ja-Latn (MMS-300m afinado con timings de karaokes japoneses; CC-BY-NC-SA, uso personal) + kana CTC | Descubierto en el spike vía *karatimer*; es exactamente el caso de uso (romaji) |
| Entrada: solo voz | Karaoke sobre **mezcla y voz** | El modelo rinde mejor en la mezcla (entrenado con vídeos de karaoke); la voz aporta una opinión independiente |
| Vistas a distinta velocidad (karatimer) | Descartadas | Sin mejora consistente |
| Separación: voz → voz principal → de-reverb | **Solo voz (Kim)** | Voz principal empeoró (73 % vs 80 % <100 ms); de-reverb no aporta y tarda ~6 min |
| Inglés con lectura katakana ("wenzudee") para los modelos | **Descartado** (2026-10-25) | Romaji fonético: OS4 70.5 → 63.2 % <100 ms, MAE ~1 s; kana: mixto. El modelo karaoke se entrenó con inglés en ortografía normal |
| Extensión de fin de frase más corta | Sin cambio | IC pide finales más largos (−103 ms), OS4 más cortos (+206 ms); muestra OS4 sesgada (solo bloques corregidos) |
| Tope de 2.0 s por palabra | No se aplica en el motor `karaoke` | Las notas sostenidas reales superan 2 s |
| Regla "nunca tocar tests existentes" | Se actualizaron 6 tests que fijaban la política anterior (`phoneme_ipa` recomendado / `grapheme` por defecto) | Fase 8 cambia ese contrato a propósito; la preferencia explícita guardada sigue respetándose |

### Arreglos colaterales

- `undo_commands._copy_word_timings` y la edición en el panel de palabras
  descartaban `score` y **sílabas**: cualquier edición o deshacer borraba los
  `\kf` por sílaba del bloque. Corregido con tests.
- Números en la letra (`9-miri`) se leen en japonés para alinear.
- Siglas en mayúsculas (`OPP`, `OVA`, `O.A`) se cantan deletreadas: se leen
  con nombres de letra japoneses ("ō pī pī") y su `\kf` va letra a letra.
  Arregló `OPP` (+0.94 s → −0.03 s) y `OVA` (+0.93 s → −0.01 s).

---

## Fases

Leyenda: `[ ]` Pendiente · `[~]` En curso · `[x]` Hecho · `[-]` Cancelado.

| Fase | Estado | Resultado |
|------|--------|-----------|
| 0 — Banco de evaluación | `[x]` | `build_tools/sync_bench/` (referencias de proyecto y **UltraStar**, KPIs por palabra, agregados por idioma y `verified`, separación automática). 9 canciones japonesas |
| 1 — Capa de texto | `[x]` | `align_text.py`: moras, kana, ja/en por palabra, números, sílabas de display |
| 2 — Motores de alineación fina | `[x]` | NextFire karaoke (mezcla + voz) + kana CTC (voz) |
| 3 — Anclas automáticas | `[-]` | Innecesarias (ver decisiones) |
| 4 — Fusión y confianza | `[x]` | Mayoría; score 1.0 / 0.8 / 0.3 → dudosa < 0.5. Calibración fina pendiente de más datos |
| 5 — Modelado musical | `[x]` | Sesgo +60 ms, legato, sostenido por actividad vocal, sílabas por mora |
| 6 — Separación integrada | `[x]` | `separation.py` (Kim MelBand-Roformer), caché en `files-used/autosync_stems` |
| 7 — Flujo de revisión | `[x]` | F8 "siguiente dudosa" (envuelve), "Aceptar palabra" (score 1.0) en el panel |
| 8 — Consolidación | `[x]` | `karaoke` predeterminado; otros motores como reserva; README, licencias, requirements |

## Pendiente: otros idiomas y recalibración

Para añadir canciones sin etiquetar a mano (también en otros idiomas):

1. Conseguir el `.txt` UltraStar y el audio de la canción. Dejarlos en
   `build_tools/sync_bench/corpus/<idioma>/<canción>/` (gitignorado).
2. Añadirlas a `build_tools/sync_bench/songs.local.json` (gitignorado):

   ```json
   [
     {"id": "mi_cancion", "kind": "ultrastar",
      "txt": "corpus/es/mi_cancion/song.txt",
      "mix": "corpus/es/mi_cancion/song.mp3", "language": "es"}
   ]
   ```

   Basta con la mezcla: si no hay `audio` (voz), el banco la separa
   automáticamente (caché en `cache/sep/`). Si el audio de UltraStar está
   desplazado respecto al tuyo, usa `"offset_s"`.
3. `venv/Scripts/python -m build_tools.sync_bench.run --engines hybrid grapheme_firstlast current_ipa_firstlast`
   (`grapheme` = modelo WhisperX del idioma de la canción). Los motores que no
   son `karaoke` necesitan anclas: sin ellas la app degrada siempre a
   "ventanas" (ASR), da igual el motor elegido.
   Otros idiomas: `--corpus jamendo` (JamendoLyrics, en/es/de/fr).
4. `--summary-only` re-puntúa resultados guardados sin volver a alinear.
5. Recalibrar las constantes de `hybrid_sync.py` con validación cruzada (no
   calibrar y medir en las mismas canciones).

Fuente pasiva adicional: cada palabra que corriges o aceptas (F8 → Aceptar)
queda en `project.json`; un proyecto revisado entero sirve como referencia
`"kind": "project", "trusted": "all"`.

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
| 2026-10-25 | 0 | `[~]` | Banco + línea base; torch CUDA instalado |
| 2026-10-25 | 1–2 | `[x]` | Capa T; spike: NextFire karaoke + kana CTC ganan sin anclas |
| 2026-10-25 | 3 | `[-]` | Anclas Whisper innecesarias |
| 2026-10-25 | 4–8 | `[x]` | Motor karaoke predeterminado; separación Kim; F8/Aceptar; fix sílabas en undo |
| 2026-10-25 | 0/T | `[x]` | OS4 como referencia; siglas deletreadas; lectura katakana del inglés descartada |
