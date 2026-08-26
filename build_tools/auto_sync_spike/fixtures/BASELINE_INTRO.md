# Baseline intro — product equal-split (Fase 0)

Fecha: 2026-08-25  
Fixture: `es_mix_synthetic_intro` (`intro_pad_s=10.0`, duration ≈ 21.5 s)  
Path: `sync_lyrics_to_audio` (WhisperX align + `_build_equal_split_segments`)  
Runner:

```bash
build_tools/auto_sync_spike/.venv_spike/Scripts/python \
  build_tools/auto_sync_eval.py --fixture es_mix_synthetic_intro
```

Raw result (gitignored): `fixtures/eval_whisperx_product_es_mix_synthetic_intro_result.json`

## Numbers

| Métrica | Valor |
|---------|-------|
| `block0_ref_start` | **10.0 s** |
| `block0_predicted_start` | **0.0 s** |
| `block0_onset_abs_err_ms` | **10000.0** |
| phrase onset MAE (global) | 6445.0 ms |
| phrase onset median AE | 6463.0 ms |
| blocks positioned | 4 / 4 |
| `quality_report.counts` | **exact=4**, partial=0, failed=0 |

Predicted block starts (product): `0.0`, `5.374`, `10.748`, `16.122`  
Reference starts: `10.0`, `12.968`, `16.08`, `18.976`

## Conclusión

Equal-split sobre duración total fuerza la ventana del bloque 0 a `[0, duration/N]`.  
WhisperX align clava el texto ahí → onset del primer subtítulo ≈ 0 aunque la voz empiece a ~10 s.  
El quality report estructural marca **todos exactos** pese al onset absurdo (sin señales temporales).

Siguiente: Fase 1 spike speech-timeline.
