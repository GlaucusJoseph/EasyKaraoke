# Evaluación Auto-Sync en otros idiomas (en / es / de / fr)

Estado: **medición completa** (2026-11-08). Iniciado 2026-11-07. Pendiente:
decidir e implementar el cambio en la app (ver *Recomendación*).

## Objetivo

El motor `karaoke` (híbrido) está calibrado y medido solo con japonés + inglés
intercalado ([PLAN_AUTO_SYNC_HIBRIDO.md](PLAN_AUTO_SYNC_HIBRIDO.md)). Antes de
construir nada para otros idiomas (p. ej. "idiomas de la canción" + reparto por
línea), medir cómo se comporta cada motor actual fuera del japonés y qué lo
mejora **sin trabajo manual del usuario**.

**Regla:** el japonés no se toca. Cualquier cambio derivado de esta evaluación
se aplica solo a otros idiomas y se valida con `ab_compare` (0 diferencias en
el set japonés).

## Corpus

[JamendoLyrics MultiLang](https://huggingface.co/datasets/jamendolyrics/jamendolyrics)
(Durand, Stoller, Ewert; ICASSP 2023): **79 canciones** (20 en, 20 es, 20 de,
19 fr), 21 580 palabras con tiempos **anotados a mano**, audio incluido
(Creative Commons). Revisado antes de descargar: solo datos (mp3/csv/txt/jsonl),
escaneo antivirus de HF "safe", scripts del repo leídos y **no ejecutados**.

- Descarga: `venv/Scripts/python -m build_tools.sync_bench.jamendo --download`
  (solo archivos de datos, cabecera MP3 verificada; ~393 MB en
  `build_tools/sync_bench/corpus/`, gitignorado).
- Voces separadas en `build_tools/sync_bench/cache/sep/` (~3 GB, gitignorado).
- No cubre: portugués, canciones con varios idiomas (solo algo de inglés dentro
  de canciones en español/francés), escrituras no latinas.

## Resultados finales (79 canciones)

Métrica principal: % de palabras cuyo inicio cae a < 100 ms de la referencia.
"Dudosas" = palabras marcadas para revisión; "recall" = % de los errores
(> 250 ms) que quedan marcados.

### Tabla general

| Motor | Trabajo usuario | < 100 ms | < 250 ms | en | es | de | fr | Dudosas | Recall |
|-------|-----------------|----------|----------|----|----|----|----|---------|--------|
| `hybrid` (app hoy) | ninguno | 65.5 % | 85.6 % | 69.0 | 68.2 | 59.4 | 65.2 | 14 % | 67 % |
| `hybrid_mix_only` (sin voz separada) | ninguno | 60.5 % | 84.9 % | 62.5 | 63.9 | 53.1 | 62.1 | 76 % | 95 % |
| `hybrid_lang_shift` (ajuste 0 ms fuera de ja) | ninguno | 76.2 % | 86.5 % | **81.3** | 80.5 | 73.6 | 69.1 | 14 % | 70 % |
| **`hybrid_ipa_auto2`** (híbrido → 2 anclas auto → IPA) | **ninguno** | **85.8 %** | **92.8 %** | 80.3 | **89.5** | **89.5** | **84.3** | 14 % | 56 % |
| `hybrid_ipa_auto20s` (anclas auto cada ≥ 20 s) | ninguno | 84.8 % | 92.3 % | 80.6 | 88.5 | 87.7 | 83.0 | 14 % | 56 % |
| `current_ipa_firstlast` (IPA) | 2 anclas manuales | 84.4 % | 90.7 % | 77.3 | 88.1 | 89.2 | 83.9 | 76 % | 99 % |
| `current_mms_firstlast` (MMS) | 2 anclas manuales | 82.3 % | 88.6 % | 70.8 | 88.1 | 86.9 | 84.3 | 45 % | 98 % |
| `grapheme_firstlast` (WhisperX) | 2 anclas manuales | 72.0 % | 89.4 % | 70.6 | 82.6 | 54.2 | 80.1 | 44 % | 92 % |
| *ja: `hybrid` (9 canciones propias)* | *ninguno* | *80.2 %* | *85.5 %* | | | | | *14 %* | |

Las anclas manuales del banco son las de la referencia (perfectas): en uso real
el IPA/MMS/WhisperX quedarían algo peor.

### Comparación pareada por canción (`hybrid_ipa_auto2` frente a…)

Bootstrap por canciones (2000 remuestreos), IC 95 %:

| Frente a | Diferencia | IC 95 % | Canciones gana / pierde |
|----------|-----------|---------|--------------------------|
| `hybrid` (app hoy) | **+20.2 pts** | [+18.0, +22.6] | 78 / 1 |
| `hybrid_lang_shift` | +9.6 pts | [+7.6, +11.8] | 64 / 11 |
| `current_ipa_firstlast` (anclas manuales) | +1.3 pts | [+0.5, +2.1] | 58 / 17 |
| `hybrid_ipa_auto20s` | +0.9 pts | [+0.5, +1.4] | 48 / 12 |

### Hallazgos

1. **El ajuste +60 ms (`ONSET_SHIFT_S`) es específico del japonés.** Fuera de
   `ja` el híbrido llega ~60 ms tarde. Validación cruzada dejando una canción
   fuera: el desfase óptimo elegido es estable (−65 ms para todos los idiomas
   no japoneses juntos; un valor por idioma no mejora: 76.1 % frente a 76.3 %).
   Con 0 ms fuera de `ja`: 65.5 % → 76.2 %. En japonés se mantiene +60 ms
   (sin él baja 2.3 pts). `hybrid_lang_shift` en el set japonés:
   **0 diferencias** en 2 093 palabras (`ab_compare`).
2. **El combinado híbrido → IPA es el mejor motor, y sin trabajo manual.** El
   híbrido (con el ajuste corregido) elige la primera y la última línea en las
   que confía del todo (≥ 3 palabras, ninguna dudosa) como anclas; el IPA
   alinea entre ellas; fuera del tramo y en las anclas se queda el híbrido.
   85.8 %, por encima del IPA con anclas manuales perfectas.
3. **Más anclas automáticas empeoran** (`auto20s` −0.9 pts): cada ancla
   equivocada del híbrido queda congelada. Dos bastan.
4. **En inglés el IPA no aporta**: híbrido solo 81.3 % frente a combinado
   80.3 %. Cuando discrepan (> 250 ms, 10 % de las palabras) aciertan 36 %
   (híbrido) frente a 27 % (IPA). En de/es/fr el IPA acierta mucho más cuando
   discrepan (de: 85 % frente a 5 %). Elegir motor por idioma daría ~86.0 %
   (+0.2 pts) y está medido sobre las mismas canciones: no compensa la
   complejidad por ahora.
5. **Dudosas del combinado: mejor si se añade el desacuerdo.** Con las marcas
   del híbrido solo se detecta el 56 % de los errores. Marcando además las
   palabras donde híbrido e IPA discrepan > 250 ms: **83 % de recall** con el
   19 % de palabras marcadas (frente a 14 %). Las del IPA no sirven (76 % de
   palabras marcadas).
6. **La voz separada es imprescindible** también aquí: sin ella las dudosas
   pasan del 14 % al 76 %.
7. **Errores gruesos (> 1 s)**: fr 11 %, de 7 %, en 4 %, es 4 % con el híbrido.
   Se concentran en pocas canciones (8 canciones = 38 % de los errores
   gruesos). La peor (fr, *CHRISTMAS AVEC TOI*) es el problema conocido de las
   vocalizaciones ("oh ah ah"): esas líneas se desplazan hasta 12 s y el resto
   sale bien. No es propio del idioma.
8. **El combinado NO sirve para japonés** (prueba informativa, set propio de
   9 canciones): 52.0 % < 100 ms frente a 80.2 % del híbrido. El IPA sobre
   japonés empeora todas las canciones. Confirma que el cambio debe ir
   condicionado a idiomas no japoneses.
9. WhisperX también llega tarde sistemáticamente (+45 ms de mediana, +90 ms en
   alemán): sesgo general de estos modelos CTC frente a la anotación humana.

## Ronda 2: modelos entrenados con canto (2026-11-08, tarde)

Hipótesis: IPA / MMS / WhisperX son modelos de voz hablada; el híbrido rinde
en japonés porque su modelo está reentrenado con karaoke. Se buscaron
alineadores entrenados con canto (Hugging Face) y se probaron 3, sin anclas,
canción entera:

- `qwen_fa`: [Qwen/Qwen3-ForcedAligner-0.6B-hf](https://huggingface.co/Qwen/Qwen3-ForcedAligner-0.6B-hf)
  (voz hablada, Apache 2.0). Corre en `venv_qwen` aparte
  ([qwen_runner.py](../../build_tools/sync_bench/qwen_runner.py)).
- `echora_vocals`: [hcX02/echora-mms-300m-multilingual-lyrics-forced-aligner](https://huggingface.co/hcX02/echora-mms-300m-multilingual-lyrics-forced-aligner)
  (MMS reentrenado con letras cantadas; uso personal, no comercial).
- `w2vbert_vocals` / `w2vbert_mix`: [mrfakename/w2v-bert-2.0-music-lyrics-ctc](https://huggingface.co/mrfakename/w2v-bert-2.0-music-lyrics-ctc)
  (CTC por caracteres entrenado con canciones completas; MIT).

% de palabras: perfecta (≤ 50 ms) / imperceptible (50–100) / se nota
(100–250) / mal (> 250):

| Motor | Total | es | de | fr | en |
|-------|-------|----|----|----|----|
| `hybrid` (app hoy) | 34/32/20/14 | 34/35/21/10 | 28/32/23/17 | 41/25/14/21 | 33/37/22/9 |
| `hybrid_ipa_auto2` | 67/19/7/7 | 74/16/5/5 | 71/19/6/5 | 67/17/6/10 | 57/24/11/9 |
| `current_ipa_firstlast` (2 anclas manuales) | 66/18/6/9 | 73/15/5/7 | 71/18/4/6 | 68/16/5/11 | 54/23/10/12 |
| `qwen_fa` | 34/24/17/25 | 31/27/18/23 | 42/23/13/22 | 27/28/25/20 | 37/17/12/34 |
| `echora_vocals` | 48/27/15/10 | 58/25/13/4 | 46/23/14/17 | 36/33/20/10 | 50/26/13/10 |
| **`w2vbert_vocals`** | 60/26/12/**2** | 74/19/6/1 | 53/34/13/1 | 75/16/6/3 | 39/33/24/4 |
| `w2vbert_mix` | 60/25/12/2 | 75/19/5/1 | 54/33/12/1 | 75/16/5/4 | 40/33/24/4 |
| **`w2vbert` −45 ms** (offline) | 64/27/7/**2** | 62/33/4/1 | 76/18/4/1 | 55/35/7/3 | 63/22/12/3 |

- **w2v-bert es el mejor en errores graves con diferencia: 2 % mal**, frente
  a 7 % del combinado y 14 % del híbrido. Un solo modelo, sin anclas, ~7 s
  por canción, igual con voz separada que con mezcla.
- Llega ~+30 ms tarde (desigual por idioma). Con −45 ms (validación cruzada
  dejando una canción fuera, desfase elegido −35…−45 ms): **90.7 % < 100 ms**
  (combinado 85.8 %). Un desfase por idioma probablemente mejore más
  (es ya estaba centrado).
- Qwen (voz hablada) se pierde en canciones: 25 % mal. Echora: 10 % mal y
  muy irregular en alemán (17 %), donde no tiene datos.
- **Control de contaminación** (el modelo no dice con qué canciones se
  entrenó): en las 9 canciones japonesas propias (no públicas, letra en
  romaji) w2v-bert da 76 % < 100 ms y 11 % mal (híbrido 80 % y 15 %). Rinde
  bien en canciones que no pudo ver → el resultado en Jamendo es creíble.
  Solo referencia: el japonés sigue con el híbrido.

## Ronda 3: ajuste fino de w2v-bert (fase A, offline sobre lo guardado)

| Prueba | Resultado |
|--------|-----------|
| Desfase por idioma (validación cruzada, dejando una canción fuera) | 92.2 % < 100 ms frente a 90.7 % con uno global. es −30 ms, de −55, fr −15, en −75; idioma desconocido (Auto): −45 |
| Finales de palabra con las reglas del híbrido (legato < 0.35 s, tope en la siguiente palabra) | error mediano 179 → **60 ms** (híbrido actual: 105 ms) |
| Dudosas = voz y mezcla discrepan > 0.25 s, o ambas con puntuación baja | **8.7 %** marcadas, detectan el **85 %** de los errores |
| Frases en inglés dentro de canciones es/fr/de | 69 % < 100 ms frente a 95 % (solo 194 palabras): límite conocido |

## Implementación en la app (2026-11-08)

- Motor `karaoke` con dos perfiles (`src/core/hybrid_sync.py`): japonés sin
  cambios; otros idiomas = w2v-bert (voz separada + mezcla), desfase por
  idioma y fusión/dudosas de la ronda 3. Alineador:
  `src/core/alignment/w2vbert_ctc.py`.
- Idioma **Auto** por defecto (`src/core/alignment/karaoke_language.py`): la
  letra decide; una letra claramente japonesa (texto japonés guardado, kana o
  ≥ 60 % romaji) va siempre al perfil japonés aunque la preferencia diga otro
  idioma.
- Corregido un fallo previo de `CharCTCAligner`: su caché de emisiones usaba
  `id(audio)`, que Python reutiliza al liberar el audio; una segunda
  sincronización en la misma sesión podía recibir las emisiones de la canción
  anterior (`tests/test_char_ctc_cache.py`).

### Verificación de la implementación

- **A/B japonés** (9 canciones, 2 093 palabras): motor híbrido antes/después
  → **0 diferencias**; ruta de la app con idioma Auto
  (`product_karaoke_auto`) frente al híbrido → **0 diferencias**.
- **Jamendo por la ruta de la app** (79 canciones, sin errores):

  | Preferencia | Perfecta / imperceptible / se nota / mal | < 100 ms | Final mediano | Dudosas (recall) |
  |-------------|------------------------------------------|----------|---------------|------------------|
  | Idioma indicado | 70 / 22 / 6 / **2** | 92.5 % | 54 ms | 8.7 % (85 %) |
  | Auto | 64 / 27 / 7 / **2** | 91.1 % | 56 ms | 8.7 % (83 %) |

- Límite de Auto: un proyecto japonés **sin** texto japonés guardado y con
  mucho inglés puede quedar por debajo del 60 % de romaji (Resonica sin su
  `alt_text`: 56 %) y se trataría como no japonés. Con texto japonés
  guardado o preferencia `ja` no pasa.
- Varios idiomas: no hace falta selección múltiple. ja + en ya lo resuelve el
  híbrido por palabra; mezclas sin japonés usan el mismo modelo y Auto aplica
  el desfase intermedio. Elegir el idioma principal solo afina el desfase
  (+1.4 pts < 100 ms).

### Idioma de la canción por proyecto (2026-11-08, noche)

- Ya no es una preferencia global: `song_language` en `project.json`
  (`auto` por defecto / `ja` / `multi`). Se elige al crear el proyecto
  (asistente, paso 1) y luego en Estilo → Global → Canción. Se quitó de
  Preferencias. Etiquetas: *Automático (recomendado)*, *Japonés (con
  inglés)*, *Multilingüe (otros idiomas)*.
- La elección manual se respeta siempre; la protección japonesa solo actúa en
  Automático.
- Automático y Multilingüe detectan el idioma principal por la letra
  (palabras frecuentes es/en/de/fr/it/pt, `detect_lyrics_language`) para el
  desfase por idioma. En las 79 letras de Jamendo: 77 aciertos, 2 sin
  decidir (canciones mitad fr / mitad en → desfase intermedio), 0 errores.
  Así Automático debería rendir como "idioma indicado" (92.5 %); no se volvió
  a pasar el banco completo.
- Re-sincronizar una frase usa el idioma resuelto con la canción entera, no
  solo con esa frase.
- Japonés: las 9 canciones del set siguen resolviendo a `ja` con Automático y
  `hybrid_sync.py` no cambió.

## Versiones fijadas y copias de los modelos

- Cada modelo de Hugging Face se carga en una revisión fija
  (`ModelSpec.repo_id/revision` y `EXTRA_PINNED_REPOS` en
  `src/core/alignment/model_registry.py`; repetidas en
  `build_tools/installer/prefetch_models.py`).
- Al arrancar (si `check_model_updates` no está desactivado en
  `config.json`), un hilo comprueba si hay revisión nueva o si el modelo
  desapareció y lo avisa por terminal (`src/core/model_updates.py`). La app
  sigue usando la revisión fijada; antes de cambiarla, repetir el banco.
- Copias: `build_tools/models/backup_models.py` (`snapshot` → carpeta
  `models_backup/`, ignorada en git; `publish` → release privada del repo con
  `gh`; `restore --tag <tag> --dest <dir>` + `EASYKARAOKE_MODEL_DIR=<dir>` para
  que la app cargue desde la copia; `verify`).

## Recomendación

> **Revisada tras la ronda 2:** el candidato principal pasa a ser
> w2v-bert (2 % mal, ~91 % < 100 ms con corrección de desfase, un solo
> modelo, MIT). La propuesta de abajo (combinado híbrido + IPA) queda como
> alternativa. Siguiente paso: desfase por idioma con validación cruzada,
> marcas de dudosas útiles y, quizá, w2v-bert como opinión extra del híbrido.

Propuesta inicial (ronda 1), para idiomas **no japoneses** (el japonés queda exactamente igual):

1. `ONSET_SHIFT_S = 0` (validado con validación cruzada, ja con 0
   diferencias).
2. Tras el híbrido, anclas automáticas en la primera y la última línea segura
   + alineación IPA entre ellas (el patrón de `hybrid_ipa_auto2`).
3. Dudosas = dudosas del híbrido ∪ palabras con desacuerdo híbrido/IPA
   > 250 ms.

Coste: ~+60 s de alineación por canción (IPA). Con anclas manuales del
usuario, el flujo actual no cambia.

Antes de darlo por bueno en la app: tests, `ab_compare` en el set japonés
(0 diferencias) y re-ejecución de `hybrid_ipa_auto2` contra la
implementación real (no la del banco).

## Pendiente / ideas

- Vocalizaciones ("oh ah ah", "lalala"): problema transversal, ver memoria del
  proyecto; es la mayor fuente de errores gruesos.
- Motor por idioma (híbrido solo en inglés): revisar con más canciones
  inglesas antes de decidir.
- Portugués y canciones con mezcla real de idiomas: sin corpus todavía.

## Reproducir

Motores del banco en [engines.py](../../build_tools/sync_bench/engines.py).
`--resume` reutiliza lo guardado; `--reverse` procesa al revés (para repartir
un motor entre dos procesos con `--resume`).

```bash
venv/Scripts/python -m build_tools.sync_bench.run --corpus jamendo --resume \
  --engines hybrid hybrid_mix_only hybrid_lang_shift hybrid_ipa_auto2 \
  hybrid_ipa_auto20s current_ipa_firstlast grapheme_firstlast current_mms_firstlast
```

Resúmenes sin volver a alinear: `--summary-only --corpus jamendo --engines ...`.
Tiempos por canción (RTX 4060 Ti): híbrido ~10–20 s, IPA ~65 s, MMS ~60 s,
WhisperX ~30 s, combinado ~80 s.
