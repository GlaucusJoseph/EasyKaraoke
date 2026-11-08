# Análisis del corpus (mejora continua)

Guía viva: cómo usar canciones reales en `projects/` para medir si el Auto-Sync
mejora con el tiempo. No es fine-tuning del modelo; es evidencia de correcciones
manuales → patrones → mejoras de código.

Relacionado: [PLAN_CORPUS_MEJORA_CONTINUA.md](finalizados/PLAN_CORPUS_MEJORA_CONTINUA.md)
(cerrado), script `build_tools/corpus_analyze.py`.

---

## Idea en una frase

1. Corrés Auto-Sync → se guarda un `sync_report`.
2. Corregís a mano lo que falló → se guarda en `project.json`.
3. Corrés el analizador → ves cuánto tuviste que tocar.

KPI informal: con el **mismo motor** y la **misma canción**, el
`correction_rate` (bloques que marcaste como manual) debería **bajar** después
de mejoras de código.

---

## Rol de cada proyecto

| Proyecto | Rol | Nota importante |
|----------|-----|-----------------|
| `OriginalSatireKaraoke` | Caso mixto (auto + manual) | Primer loop real; romaji japonés → preferí idioma `ja`. |
| `CallSign` | Referencia negativa | Auto-sync que salió mal; útil para ver fallos. |
| `IdentityCrisis` | Ground truth 100% manual | Hecho **antes** de que existiera el Auto-Sync. **Todos** los timings son manuales. El analizador puede mostrar `manual=0` porque esos bloques no tienen el campo `timing_source` (proyecto legacy). No significa “sin trabajo manual”. |
| `日和雨`, `共犯幇助`, `共鳴継承`, `RESISTANCE`, `burden of guilt`, `I Love Yoooooou'26`, `ResonicaProclamationLiberation` | Ground truth revisada (motor `karaoke`) | Revisados palabra por palabra por el usuario (2026-11). En `sync_bench` como `trusted: "all"`. Ojo: las palabras aceptadas sin cambios son salida del propio motor → el banco reporta también el subconjunto `verified`. |
| `OriginalSatireKaraoke4` | Referencia parcial | Corregido sobre el motor nuevo pero no perfeccionado: solo bloques manuales (`trusted: "manual"`). |
| `PityPantoime` | Fuera del banco | Bueno pero no perfeccionado y solo 2 bloques manuales (5 palabras): no sirve como referencia. |
| `OriginalSatireKaraoke` 1–3, `IdentityCrisis2`, `ResonicaProclamationLiberation2` | Duplicados | Versiones anteriores de la misma canción; no usar como muestras independientes. |
| `NancharaBubbles` | Fuera del banco | Sin revisar y sin stem de voz. |

---

## Flujo de trabajo (paso a paso)

### 1. Abrí el proyecto y prepará audio

- Proyecto en `projects/<Canción>/` con stem de voz si usás `phoneme_ipa`.
- Preferencias:
  - Motor: `phoneme_ipa` (recomendado con vocals).
  - Idioma: `ja` para romaji japonés (no dejes solo `auto` si es romaji en script latino).

### 2. Anclas (si aplica)

Marcá al menos primera/última frase bien posicionada (o las anclas que uses).
Guardá el proyecto.

### 3. Auto-Sync

Corrés Auto-Sync y dejá que termine.

Al terminar con éxito, se escribe un sidecar:

```text
projects/<Canción>/sync_reports/YYYYMMDD_HHMMSS_<engine>_<lang>_<source>.json
```

Ejemplo real (OriginalSatire, sep 2026):

```text
projects/OriginalSatireKaraoke/sync_reports/20260908_235759_phoneme_ipa_ja_user.json
```

`<source>` suele ser `user` / `detected` / `default` (de dónde salió el idioma).

### 4. Corregí a mano

Ajustá frases/palabras en la timeline. Eso deja `timing_source=manual` en los
bloques que tocás (en proyectos nuevos / corridas actuales).

Guardá el proyecto (`project.json` + `subtitles.ass`).

### 5. Analizá el corpus

Desde la raíz del repo, con el venv:

```bash
venv/Scripts/python build_tools/corpus_analyze.py
```

Salida:

- Resumen por canción en consola.
- JSON regenerable (gitignorado): `build_tools/corpus_analyze_result.json`.

### 6. (Opcional) Generar referencia word-level para eval/spike

Si querés un `reference.json` con palabras manuales/anclas:

```bash
venv/Scripts/python build_tools/auto_sync_spike/build_reference_from_ass.py \
  --ass projects/OriginalSatireKaraoke/subtitles.ass \
  --project-json projects/OriginalSatireKaraoke/project.json \
  --fixture-id original_satire_v2 \
  --language ja
```

---

## Cómo leer la salida de `corpus_analyze.py`

Ejemplo (después del primer Auto-Sync post-fix en OriginalSatire):

```text
OriginalSatireKaraoke: blocks=83 manual=9 correction_rate=0.108
  report=.../20260908_235759_phoneme_ipa_ja_user.json
```

| Campo | Significado |
|-------|-------------|
| `blocks` | Total de bloques en `project.json`. |
| `manual` | Bloques con `timing_source == "manual"`. |
| `correction_rate` | `manual / blocks`. Más bajo = menos retoque (mejor, en el mismo setup). |
| `report` | Último `sync_reports/*.json` por nombre (timestamp). `none` = aún no corriste Auto-Sync con persistencia. |
| `delta_timing_mean_ms` | Diferencia media auto vs corregido. Hoy suele ser `n/a` si el report no trae tiempos por bloque comparables. |
| `score_vs_manual` | Correlación score CTC ↔ “fue corregido”. Útil cuando hay scores en palabras. |
| By engine / language / degradation | Agrupa canciones que ya tienen report por motor/idioma. |

### Qué **no** interpreta mal

- `IdentityCrisis` con `manual=0` **no** dice que no hay trabajo humano: es ground
  truth 100% manual sin metadata `timing_source`.
- Un solo `sync_report` ya alcanza como referencia de esa corrida; el loop
  gana valor cuando repetís Auto-Sync **después** de un cambio de código y
  comparás cuánto tuviste que corregir otra vez.

---

## Checklist rápido (una canción)

1. [ ] Idioma / motor correctos (ej. `ja` + `phoneme_ipa` + vocals).
2. [ ] Auto-Sync → aparece un `.json` nuevo en `sync_reports/`.
3. [ ] Corrección manual + guardar proyecto.
4. [ ] `venv/Scripts/python build_tools/corpus_analyze.py`
5. [ ] Anotá `correction_rate` y el nombre del report (fecha/engine/lang).
6. [ ] (Más adelante) Tras un fix de código: repetí 2–5 y compará el rate.

---

## Qué versionar / qué no

| Versionar | No versionar |
|-----------|--------------|
| `project.json`, `subtitles.ass`, `sync_reports/*.json` | `*.mp4`, `*.wav`, `files-used/`, `output/`, `preview.mp4` |
| | `build_tools/corpus_analyze_result.json` (regenerable) |

Media nunca entra al repo (`.gitignore` en `projects/`).

---

## Límites conocidos

- Distinguir inglés vs romaji japonés con `language=auto` **no** está resuelto:
  hay que declarar idioma.
- `AUTO_TUNING_ENABLED` sigue en `False` (no se reentrena el modelo acústico).
- Con pocas canciones, este CLI alcanza; no hace falta un dashboard.
