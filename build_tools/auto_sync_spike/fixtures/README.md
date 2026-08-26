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

## Metrics

- `%` bloques posicionados
- MAE / mediana onset **frase** (ms) — primary (`phrase_ref_quality=exact_from_concat`)
- MAE / mediana onset **palabra** (ms) — secondary; word refs are equal-split approx
- **Block 0 onset abs err** (ms) — critical for intro fixture (`block0_onset_abs_err_ms`)
- conteo failed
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

Results: `eval_whisperx_product_*_result.json` (gitignored).

## Baseline runner (legacy motor)

```bash
python build_tools/auto_sync_spike/run_baseline_legacy.py --model base
python build_tools/auto_sync_spike/run_baseline_legacy.py --model medium
```

Results: `baseline_legacy*_result.json` (gitignored).
