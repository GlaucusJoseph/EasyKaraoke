# Eval gates (PLAN_AUTO_SYNC_INTRO_VENTANAS Fase 5)

Documented thresholds for local / optional CI eval (requires whisperx + fixture audio).

| Fixture | Gate | Threshold |
|---------|------|-----------|
| `es_mix_synthetic_intro` | `block0_onset_abs_err_ms` | **≤ 1000 ms** |
| `es_mix_synthetic` (corto) | phrase MAE vs legacy medium baseline | better than baseline when baseline JSON present |
| Unit / CI | speech-clock, anchors A+, fallback, sanitize, vocals resolve, cancel | `pytest` (mocks; no GPU) |

```bash
# CI-like (mocks):
venv/Scripts/python -m pytest tests/test_auto_sync.py tests/test_auto_sync_cancel.py -q

# Local eval (models + audio):
export HF_HUB_DISABLE_SYMLINKS=1   # Windows without Developer Mode
venv/Scripts/python build_tools/auto_sync_eval.py --fixture es_mix_synthetic_intro
venv/Scripts/python build_tools/auto_sync_eval.py --fixture es_mix_synthetic
```

Exit codes from `auto_sync_eval.py`: `0` OK, `1` missing audio/ref, `2` short baseline regression, `3` intro onset gate fail.
