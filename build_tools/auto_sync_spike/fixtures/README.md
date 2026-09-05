# Auto-sync spike / baseline fixtures

## Layout

| Path | Tracked? | Role |
|------|----------|------|
| `es_mix_synthetic.lyrics.json` | yes | Unpositioned EasyKaraoke-like blocks (user letter = truth) |
| `es_mix_synthetic.reference.json` | yes | Phrase (exact) + weak word refs for MAE |
| `audio/es_mix_synthetic.wav` | **no** (gitignored) | Short synthetic mix-like mono speech (edge-tts ES), **no intro** |
| `es_mix_synthetic_intro.lyrics.json` | yes | Same lyrics as short fixture |
| `es_mix_synthetic_intro.reference.json` | yes | Same phrases with `ref_start` shifted by intro pad (~10 s) |
| `audio/es_mix_synthetic_intro.wav` | **no** (gitignored) | Same TTS + **~10 s leading silence** (intro failure case) |

## Local audio path

After clone (needs `edge-tts` + `ffmpeg` on PATH):

```bash
pip install edge-tts   # spike-only; not a product dependency
python build_tools/auto_sync_spike/make_synthetic_fixture.py
# or only the intro variant:
python build_tools/auto_sync_spike/make_synthetic_fixture.py --intro-only
```

Expected paths on this machine:

- `c:/ProgramacionPersonal/EasyKaraoke/build_tools/auto_sync_spike/fixtures/audio/es_mix_synthetic.wav`
- `c:/ProgramacionPersonal/EasyKaraoke/build_tools/auto_sync_spike/fixtures/audio/es_mix_synthetic_intro.wav`

Optional real songs (copyrighted): keep **outside** the repo, e.g.
`%USERPROFILE%/EasyKaraokeFixtures/<song>/` and point eval scripts via CLI later.

To create a real-song reference from an existing `subtitles.ass`, keep the ASS
and audio outside Git, then generate only the JSON metadata in this directory:

```bash
venv/Scripts/python build_tools/auto_sync_spike/build_reference_from_ass.py \
  --ass "%USERPROFILE%/EasyKaraokeFixtures/<song>/subtitles.ass" \
  --fixture-id real_song \
  --audio audio/real_song.wav
```

Copy the corresponding audio to `fixtures/audio/` locally; that directory is
gitignored. The generated phrase timings come from ASS dialogue rows; word
timings are intentionally not inferred.

Current local Phase 0 fixture: `original_satire`, generated from
`example/subtitles.ass`. Its reference points to the ignored mix in
`example/`; the ignored vocals stem can be evaluated with
`auto_sync_eval.py --audio "example/1_Original Satire (128kbit_AAC)_(Vocals).wav"`.
The product eval seeds the first and last reference phrases as hard anchors by
default, so it exercises the final global-with-cuts path. Use
`--anchors none` only to measure the marked degraded windows path.

## Metrics

- `%` bloques posicionados
- MAE / mediana onset **frase** (ms) — primary (`phrase_ref_quality=exact_from_concat`)
- MAE / mediana onset **palabra** (ms) — secondary; word refs are equal-split approx
- **Cola de palabra** (ms / conteos) — `word_onset_p90_ae_ms`,
  `word_onset_p95_ae_ms`, `word_onset_gt_1s_count`, `word_onset_gt_2s_count`.
  Percentiles use linear interpolation (`(p/100)*(n-1)`). Tail counts are
  **inclusive** (≥ 1000 ms / ≥ 2000 ms). Null when there is no word reference.
- MAE / mediana **frontera de palabra** (ms) — only meaningful with a strong
  word reference; `original_satire` has no word reference. Same p90/p95/gt_*
  fields exist as `word_boundary_*`.
- **Block 0 onset abs err** (ms) — critical for intro fixture (`block0_onset_abs_err_ms`)
- conteo failed
- `monotonicity_violations`, `nesting_count`, `overlap_count`,
  `overlap_seconds`, `max_word_duration`
- `mean_word_confidence` / `low_conf_word_count` — CTC confidence from the
  product report (null on the degraded windows path)
- `quality_mode` / `quality_word_refinement_passes` — selected effort profile;
  all modes keep the same wav2vec2 backend
- `align_language` — wav2vec2 language actually used (`auto`/empty → `es`)
- `wildcard_unit_rate` / `align_units_kind` / `unit_dictionary_coverage` —
  optional; null until the phonetic backend fills them
- wall-clock (s)

## A/B comparison (PLAN_AUTO_SYNC_FONETICO_MULTILINGUE Fase 0)

Compare N eval result JSONs. The first file is the baseline; later columns
are marked `improved` / `regressed` / `same` / `n/a` against it. Lower is
better for error/count metrics; higher is better for confidence and coverage.
Missing fields (old results without tail metrics) render as `n/a`, not `0`.

```bash
venv/Scripts/python build_tools/auto_sync_compare.py \
  example/temporal/phase0_baseline_identity_result.json \
  example/temporal/phase3_<candidate>_identity_result.json \
  --labels baseline,<candidate>
```

Re-record the `identity_crisis` tail-metrics baseline (gitignored):

```bash
venv/Scripts/python build_tools/auto_sync_eval.py \
  --fixture identity_crisis_manual_words \
  --reference-json example/temporal/identity_crisis.reference.json \
  --lyrics-json example/temporal/identity_crisis.lyrics.json \
  --quality-mode fast \
  --language es \
  --audio "example/bueno/IdentityCrisis_20260130_174735.mp4" \
  --out example/temporal/phase0_baseline_identity_result.json
```

## Intro fixture (Fase 0 — PLAN_AUTO_SYNC_INTRO_VENTANAS)

Purpose: reproduce equal-split + align forcing the first phrase near **t≈0** while
true voice starts at `intro_pad_s` (~10 s).

```bash
python build_tools/auto_sync_spike/make_synthetic_fixture.py --intro-only
build_tools/auto_sync_spike/.venv_spike/Scripts/python \
  build_tools/auto_sync_eval.py --fixture es_mix_synthetic_intro
```

Expected with **current** product path (equal-split full duration):

- `block0_ref_start` ≈ 10.0
- `block0_predicted_start` ≈ 0.0 (failure)
- `quality_report.counts.exact` can still be 4 — structural report ignores onset vs voice

## Product eval

```bash
# Real product path: global CTC with first/last hard cuts
venv/Scripts/python \
  build_tools/auto_sync_eval.py --fixture es_mix_synthetic

# Real fixture, using the mix
venv/Scripts/python \
  build_tools/auto_sync_eval.py --fixture original_satire \
  --audio "example/Original Satire (128kbit_AAC).m4a" \
  --diagnostic-out build_tools/auto_sync_spike/fixtures/phase0_original_satire_mix_diagnostic.json

# Real fixture, using the vocals stem (baseline before offset correction)
venv/Scripts/python \
  build_tools/auto_sync_eval.py --fixture original_satire \
  --audio "example/1_Original Satire (128kbit_AAC)_(Vocals).wav" \
  --out build_tools/auto_sync_spike/fixtures/phase0_original_satire_vocals_result.json \
  --diagnostic-out build_tools/auto_sync_spike/fixtures/phase0_original_satire_vocals_diagnostic.json

# Intro clip
build_tools/auto_sync_spike/.venv_spike/Scripts/python \
  build_tools/auto_sync_eval.py --fixture es_mix_synthetic_intro
```

To capture the Phase 0 diagnostic artifact explicitly:

```bash
venv/Scripts/python build_tools/auto_sync_eval.py \
  --fixture original_satire \
  --audio "example/Original Satire (128kbit_AAC).m4a" \
  --diagnostic-out build_tools/auto_sync_spike/fixtures/phase0_original_satire_mix_diagnostic.json
```

For this phase, the exact real-song baseline commands are the two
`original_satire` commands above. They measure phrase onset MAE, word onset
MAE when references exist, word-boundary MAE when a strong reference exists,
structural order invariants, maximum word duration, wall-clock, and the
quality-report confidence. The vocals run is intentionally a separate
comparison: Phase 2 validates its clock before using it, so its difference
from the mix measures the emission quality after clock selection. The
artifact contains captured global alignment segments, final block timings,
quality report, and structural metrics. It is ignored by git.

Phase 2 comparison, with automatic stem validation and clock remapping:

```bash
venv/Scripts/python build_tools/auto_sync_eval.py \
  --fixture original_satire \
  --audio "example/malo/1_Original Satire (128kbit_AAC)_(Vocals).wav" \
  --mix-audio "example/malo/Original Satire (128kbit_AAC).m4a" \
  --out build_tools/auto_sync_spike/fixtures/phase2_original_satire_vocals_result.json \
  --diagnostic-out build_tools/auto_sync_spike/fixtures/phase2_original_satire_vocals_diagnostic.json
```

Results: `eval_whisperx_product_*_result.json` (gitignored).
Use `--audio` to compare another local source, such as the vocals stem, and
`--out` to avoid replacing the mix result.

Phase 3 quality-mode comparison:

```bash
venv/Scripts/python build_tools/auto_sync_eval.py \
  --fixture original_satire \
  --quality-mode fast \
  --audio "example/malo/1_Original Satire (128kbit_AAC)_(Vocals).wav" \
  --mix-audio "example/malo/Original Satire (128kbit_AAC).m4a" \
  --out example/temporal/phase3_fast_result.json

venv/Scripts/python build_tools/auto_sync_eval.py \
  --fixture original_satire \
  --quality-mode max \
  --audio "example/malo/1_Original Satire (128kbit_AAC)_(Vocals).wav" \
  --mix-audio "example/malo/Original Satire (128kbit_AAC).m4a" \
  --out example/temporal/phase3_max_result.json
```

`fast` performs one target-layout attempt; `balanced` keeps the standard
retry; `max` tries the finer target layout first and reserves more word
refinement passes for Fase 4. No mode selects another alignment backend.

Phase 4 manual word reference:

The manually synchronized `example/bueno/project.json` can be converted into
local reference/lyrics JSON files in `example/temporal`. The evaluator accepts
them with `--reference-json` and `--lyrics-json`, so the manual timings remain
outside Git:

```bash
venv/Scripts/python build_tools/auto_sync_eval.py \
  --fixture identity_crisis_manual_words \
  --reference-json example/temporal/identity_crisis.reference.json \
  --lyrics-json example/temporal/identity_crisis.lyrics.json \
  --quality-mode balanced \
  --audio "example/bueno/IdentityCrisis_20260130_174735.mp4" \
  --out example/temporal/phase4_balanced_identity_result.json
```

Phase 6 acoustic language comparison (same fixture, `fast`, no conversion):

```bash
venv/Scripts/python build_tools/auto_sync_eval.py \
  --fixture identity_crisis_manual_words \
  --reference-json example/temporal/identity_crisis.reference.json \
  --lyrics-json example/temporal/identity_crisis.lyrics.json \
  --quality-mode fast \
  --language es \
  --audio "example/bueno/IdentityCrisis_20260130_174735.mp4" \
  --out example/temporal/phase6_fast_es_identity_result.json

venv/Scripts/python build_tools/auto_sync_eval.py \
  --fixture identity_crisis_manual_words \
  --reference-json example/temporal/identity_crisis.reference.json \
  --lyrics-json example/temporal/identity_crisis.lyrics.json \
  --quality-mode fast \
  --language ja \
  --audio "example/bueno/IdentityCrisis_20260130_174735.mp4" \
  --out example/temporal/phase6_fast_ja_identity_result.json
```

`--language` overrides the reference JSON and selects the WhisperX wav2vec2
model. It does not rewrite lyrics. On this romaji fixture, `ja` is worse
than `es` (word onset MAE 4776.4 ms vs 984.1 ms) because ~87% of lyric
characters are outside the Japanese CTC dictionary. Phonetic conversion
stays gated; the product default remains `es`.

## Global forced-align spike

The experimental global path is intentionally outside the product path:

```bash
build_tools/auto_sync_spike/.venv_spike/Scripts/python \
  build_tools/auto_sync_spike/run_global_align_spike.py \
  --fixture original_satire \
  --audio "example/Original Satire (128kbit_AAC).m4a"
```

It uses a 30 s chunk / 2 s stitch overlap, a wildcard between lyric blocks,
and writes `spike_global_align_*_result.json` (gitignored). The unconstrained
real fixture was measured, but wiring that path is **AJUSTAR** (not product
GO): `<star>` can assign intro audio to the first lyric block and produce
absurd word spans.

To retry the intended architecture (hard first+last cuts, still outside
product):

```bash
build_tools/auto_sync_spike/.venv_spike/Scripts/python \
  build_tools/auto_sync_spike/run_global_align_spike.py \
  --fixture original_satire \
  --anchors first-last \
  --audio "example/Original Satire (128kbit_AAC).m4a"
```

Results: `spike_global_anchors_*_result.json` (gitignored). Compare
`interior_phrase_onset_mae_ms` and `interior_max_word_duration` against the
unconstrained global run and the Phase 1 product path. Do not treat overall
MAE as the verdict: first and last phrases are copied from the reference.

## Baseline runner (legacy motor)

```bash
python build_tools/auto_sync_spike/run_baseline_legacy.py --model base
python build_tools/auto_sync_spike/run_baseline_legacy.py --model medium
```

Results: `baseline_legacy*_result.json` (gitignored).
