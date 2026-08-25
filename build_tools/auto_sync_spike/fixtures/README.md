# Auto-sync spike / baseline fixtures

## Layout

| Path | Tracked? | Role |
|------|----------|------|
| `es_mix_synthetic.lyrics.json` | yes | Unpositioned EasyKaraoke-like blocks (user letter = truth) |
| `es_mix_synthetic.reference.json` | yes | Phrase (exact) + weak word refs for MAE |
| `audio/es_mix_synthetic.wav` | **no** (gitignored) | Synthetic mix-like mono speech (edge-tts ES) |

## Local audio path

After clone (needs `edge-tts` + `ffmpeg` on PATH):

```bash
pip install edge-tts   # spike-only; not a product dependency
python build_tools/auto_sync_spike/make_synthetic_fixture.py
```

Expected path on this machine:

`c:/ProgramacionPersonal/EasyKaraoke/build_tools/auto_sync_spike/fixtures/audio/es_mix_synthetic.wav`

Optional real songs (copyrighted): keep **outside** the repo, e.g.
`%USERPROFILE%/EasyKaraokeFixtures/<song>/` and point eval scripts via CLI later.

## Metrics (Fase 0)

- `%` bloques posicionados
- MAE / mediana onset **frase** (ms) — primary (`phrase_ref_quality=exact_from_concat`)
- MAE / mediana onset **palabra** (ms) — secondary; word refs are equal-split approx
- conteo failed
- wall-clock (s)

## Baseline runner (legacy motor)

```bash
python build_tools/auto_sync_spike/run_baseline_legacy.py --model base
python build_tools/auto_sync_spike/run_baseline_legacy.py --model medium
```

Results: `baseline_legacy*_result.json` (gitignored).
