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

## Metrics

- `%` bloques posicionados
- MAE / mediana onset **frase** (ms) — primary (`phrase_ref_quality=exact_from_concat`)
- MAE / mediana onset **palabra** (ms) — secondary; word refs are equal-split approx
- **Block 0 onset abs err** (ms) — critical for intro fixture (`block0_onset_abs_err_ms`)
- conteo failed
- `monotonicity_violations`, `nesting_count`, `overlap_count`,
  `overlap_seconds`, `max_word_duration`
- wall-clock (s)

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
# short clip (no intro)
build_tools/auto_sync_spike/.venv_spike/Scripts/python \
  build_tools/auto_sync_eval.py --fixture es_mix_synthetic

# intro clip
build_tools/auto_sync_spike/.venv_spike/Scripts/python \
  build_tools/auto_sync_eval.py --fixture es_mix_synthetic_intro
```

To capture the Phase 0 diagnostic artifact explicitly:

```bash
venv/Scripts/python build_tools/auto_sync_eval.py \
  --fixture es_mix_synthetic \
  --diagnostic-out build_tools/auto_sync_spike/fixtures/phase0_diagnostic.json
```

The artifact contains the input segments, raw WhisperX output, final block
timings, quality report, and structural metrics. It is ignored by git.

Results: `eval_whisperx_product_*_result.json` (gitignored).
Use `--audio` to compare another local source, such as the vocals stem, and
`--out` to avoid replacing the mix result.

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
