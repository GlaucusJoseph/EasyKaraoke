# Evaluación Auto-Sync en otros idiomas (en / es / de / fr)

Estado: **en curso**. Iniciado 2026-11-07. Medición pausada a mitad de camino;
ver *Cómo continuar*.

## Objetivo

El motor `karaoke` (híbrido) está calibrado y medido solo con japonés + inglés
intercalado ([PLAN_AUTO_SYNC_HIBRIDO.md](PLAN_AUTO_SYNC_HIBRIDO.md)). Antes de
construir nada para otros idiomas (p. ej. "idiomas de la canción" + reparto por
línea), medir cómo se comporta cada motor actual fuera del japonés.

**Regla:** el japonés no se toca. Cualquier cambio derivado de esta evaluación
se aplica solo a otros idiomas y se valida con `ab_compare` (0 diferencias en
el set japonés).

## Corpus

[JamendoLyrics MultiLang](https://huggingface.co/datasets/jamendolyrics/jamendolyrics)
(Durand, Stoller, Ewert; ICASSP 2023): **79 canciones** (20 en, 20 es, 20 de,
19 fr), tiempos por palabra **anotados a mano**, audio incluido (Creative
Commons). Revisado antes de descargar: solo datos (mp3/csv/txt/jsonl), escaneo
antivirus de HF "safe", scripts del repo leídos y **no ejecutados**.

- Descarga: `venv/Scripts/python -m build_tools.sync_bench.jamendo --download`
  (solo archivos de datos, cabecera MP3 verificada; ~393 MB en
  `build_tools/sync_bench/corpus/`, gitignorado).
- Las voces separadas quedan en `build_tools/sync_bench/cache/sep/` (~3 GB,
  gitignorado): la segunda ejecución no vuelve a separar.
- No cubre: portugués, canciones con varios idiomas (solo algo de inglés dentro
  de canciones en español), escrituras no latinas.

## Resultados hasta ahora (2026-11-07)

Métrica principal: % de palabras cuyo inicio cae a < 100 ms de la referencia.

### 1. Híbrido (motor por defecto, sin anclas): 79 canciones, 21 580 palabras

| Idioma | < 100 ms | < 250 ms | Desfase mediano | Dudosas |
|--------|----------|----------|-----------------|---------|
| en | 69.0 % | 90.7 % | +65 ms | 8 % |
| es | 68.2 % | 89.5 % | +62 ms | 10 % |
| fr | 65.2 % | 79.0 % | +44 ms | 21 % |
| de | 59.4 % | 82.8 % | +72 ms | 18 % |
| **Total** | **65.5 %** | **85.6 %** | **+61 ms** | 14 % |
| *ja (referencia, 9 canciones)* | *80.2 %* | *85.5 %* | *+10 ms* | *14 %* |

Sin voz separada (`hybrid_mix_only`): 60.5 % < 100 ms y **76 % dudosas**
(frente a 14 %). La separación de voz es imprescindible también aquí.

### 2. Hallazgo: el ajuste +60 ms del híbrido es específico del japonés

`ONSET_SHIFT_S` (+60 ms, `hybrid_sync.py`) se calibró con japonés. En los 4
idiomas el híbrido llega ~60 ms tarde. Estimación **offline** (restando el
ajuste a las predicciones guardadas, sin cambiar la app):

| Ajuste | ja | en | es | fr | de |
|--------|----|----|----|----|----|
| +60 ms (actual) | **80.2 %** | 69.0 % | 68.2 % | 65.2 % | 59.4 % |
| +30 ms | 79.8 % | 78.0 % | 76.8 % | 68.5 % | 69.6 % |
| 0 ms | 77.9 % | **81.3 %** | **80.5 %** | **69.1 %** | **73.6 %** |

→ Quitar el ajuste **solo para idiomas no japoneses** subiría en/es ~12 pts y
de ~14 pts; en japonés hay que mantenerlo (bajaría 2.3 pts). Pendiente:
confirmar con validación cruzada y aplicarlo condicionado por idioma.

### 3. Motores con anclas (primera + última línea manual)

Los motores que no son `karaoke` necesitan anclas: sin ellas la app degrada
siempre a "ventanas" (ASR) sea cual sea el motor (≈ 12 % < 100 ms en el piloto).

Fonemas IPA vs híbrido, **mismas 41 canciones** (20 de, 19 en, 1 es, 1 fr;
11 022 palabras):

| Motor | < 100 ms | < 250 ms | Desfase | Dudosas |
|-------|----------|----------|---------|---------|
| `phoneme_ipa` + 2 anclas | **83.4 %** | **90.5 %** | +19 ms | **84 %** |
| híbrido (sin anclas) | 65.2 % | 87.0 % | +66 ms | 13 % |

El IPA alinea mejor, pero **su marca de dudosa no sirve** (señala el 84 % de
las palabras), y exige que el usuario ancle a mano. Con el ajuste de 0 ms el
híbrido se acercaría (~80 %) sin anclas y con dudosas útiles.

Piloto (1 canción por idioma, solo indicativo): MMS + anclas 84 %, WhisperX
del idioma + anclas 71 %.

## Ideas a evaluar (siguiente ronda, en el banco, sin tocar la app)

1. Híbrido con `ONSET_SHIFT_S` por idioma (0 ms fuera de `ja`): validación
   cruzada por canciones.
2. Combinación: el híbrido coloca anclas automáticas (líneas con alta
   confianza) y el motor IPA afina el resto; dudosas desde el híbrido.
3. Fusión IPA + híbrido por palabra cuando coinciden.

## Cómo continuar

Pendiente de la ejecución completa: `current_ipa_firstlast` 41/79,
`grapheme_firstlast` 4/79, `current_mms_firstlast` 4/79 (los 4 del piloto).
`--resume` reutiliza lo guardado y solo ejecuta lo que falta:

```bash
venv/Scripts/python -m build_tools.sync_bench.run --corpus jamendo --resume \
  --engines hybrid hybrid_mix_only current_ipa_firstlast grapheme_firstlast current_mms_firstlast
```

Tiempo estimado restante: ~4 h (IPA ~70–120 s/canción, MMS ~60 s, WhisperX
~30 s). Para algo más corto: `--per-language 10`.

Resúmenes sin volver a alinear: `--summary-only --corpus jamendo --engines ...`.
