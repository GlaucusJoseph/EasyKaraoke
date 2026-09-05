# Phonetic spike (PLAN_AUTO_SYNC_FONETICO_MULTILINGUE Fase 3)

Offline A/B of phonetic alignment backends. **Not** part of the product.
Spike dependencies stay in `.venv_spike/` here and must never be added to
`requirements.txt`.

## Venv (not created automatically)

Creating this venv and downloading MMS_FA (~1180 MB) or
`wav2vec2-lv-60-espeak-cv-ft` (~1260 MB) needs an explicit OK: those are
large optional downloads.

```bash
python -m venv build_tools/phonetic_spike/.venv_spike
build_tools/phonetic_spike/.venv_spike/Scripts/python -m pip install torch==2.8.0 torchaudio==2.8.0
```

Escalón 1 (coverage only) can run on the **product** venv: MMS_FA labels
come from the torchaudio bundle object and do not fetch `model.pt`.

```bash
venv/Scripts/python build_tools/phonetic_spike/run_coverage_screen.py --all-fixtures
```

Escalón 2 (forced align) is skipped until weights are present:

```bash
build_tools/phonetic_spike/.venv_spike/Scripts/python \
  build_tools/phonetic_spike/run_phonetic_spike.py \
  --candidate mms_fa \
  --fixture identity_crisis_manual_words \
  --out example/temporal/phase3_mms_fa_identity_result.json
```
