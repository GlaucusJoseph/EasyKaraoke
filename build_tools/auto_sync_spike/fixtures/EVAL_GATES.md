# Eval gates (PLAN_AUTO_SYNC_ALINEACION_GLOBAL Fase 8)

Documented thresholds for local / optional CI eval (requires whisperx + fixture audio).
CI itself stays mock-only.

| Fixture / path | Gate | Threshold |
|----------------|------|-----------|
| Productive path (any fixture) | `nesting_count` | **= 0** |
| Productive path (any fixture) | `monotonicity_violations` | **= 0** |
| Productive path | `max_word_duration` | **≤ 2.0 s** after clamp (Fase 1) |
| `es_mix_synthetic` with 1ª+última ancladas | first/last intact | `block0` times equal to the frozen anchors |
| `es_mix_synthetic_intro` | `block0_onset_abs_err_ms` | **≤ 1000 ms** (legacy intro gate; with anchors, err = 0) |
| Unit / CI | backend mock, cortes, vocals mismatch, diagnostic JSON, cancel | `pytest` (no GPU) |

The unconstrained global of Fase 2 is **not** a product path. Without anchors the windows fallback is marked `degradation_step=no_anchors`.

```bash
# CI-like (mocks):
venv/Scripts/python -m pytest tests/test_auto_sync.py tests/test_alignment_backend.py tests/test_auto_sync_cancel.py -q

# Optional real models (skipped in CI if audio/deps missing):
venv/Scripts/python -m pytest tests/test_auto_sync.py -q -k if_available

# Local eval dump:
export HF_HUB_DISABLE_SYMLINKS=1
venv/Scripts/python build_tools/auto_sync_eval.py --fixture es_mix_synthetic_intro
# Opt-in core diagnostic:
export EASYKARAOKE_AUTO_SYNC_DIAGNOSTIC=build_tools/auto_sync_spike/fixtures/run_diagnostic.json
```

Exit codes from `auto_sync_eval.py`: `0` OK, `1` missing audio/ref, `2` short baseline regression, `3` intro onset gate fail.

## Packaging (torchaudio)

`Wav2Vec2ForcedAlignBackend` uses `torchaudio.functional.forced_align` (validated on 2.8.0; deprecated toward 2.9). No new heavy packages. If a future torchaudio drop removes the API, that is a **DECISIÓN BLOQUEANTE** (plan item 2 / 6) before swapping backends.
