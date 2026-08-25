# Packaging / license notes (Fase 1 spike — papel)

## Stack versions (spike venv)

| Package | Version | Notes |
|---------|---------|-------|
| whisperx | 3.8.6 | Forced align via `whisperx.align` + `load_align_model` |
| torch / torchaudio | 2.8.0+cpu | WhisperX pins `torch~=2.8`; product venv had 2.10+cpu |
| faster-whisper | 1.2.1 | Pulled in; **not used** in letra-fija spike path |
| pyannote-audio | 4.0.7 | Pulled in; **diarization not used** |
| transformers | 4.57.6 | Align / HF models |
| Python | 3.13.3 | OK on Windows |

## Models (runtime download)

- Align ES: `wav2vec2_voxpopuli_base_10k_asr_es.pt` (~360 MB) via torchaudio hub → `~/.cache/torch/hub/checkpoints/`
- Decision provisional: **runtime download** (like today), no bundle of weights in installer unless Fase 7 revises.

## Conflicts with product lock

- Installing WhisperX into the **app venv** would force torch 2.8 and a large dep tree (pyannote, lightning, …).
- Spike kept in `build_tools/auto_sync_spike/.venv_spike/` (gitignored).
- Fase 7 must reconcile: either pin torch 2.8 for the app, or isolate autosync extras carefully.

## Licenses (high level — verify in Fase 7)

| Component | Typical license | Risk |
|-----------|-----------------|------|
| EasyKaraoke | MIT | — |
| WhisperX | BSD-ish / project LICENSE | Check NOTICE |
| wav2vec2 / torchaudio pipelines | Apache-2.0 / Facebook | Usually OK with MIT |
| pyannote (if kept) | MIT + model terms; some need HF token | Prefer **not** shipping diarization |
| faster-whisper / ctranslate2 | MIT | OK if unused still transitive |

**No STOP** from spike: no GPL viral flag found in the critical align path; confirm THIRD_PARTY_NOTICES in Fase 7.

## PyInstaller risks

- Heavy: torch, torchaudio, ctranslate2, onnxruntime, transformers, pyannote.
- Need `hiddenimports` for whisperx/alignment; possibly exclude pyannote if unused.
- Installable size will grow a lot vs openai-whisper alone — watch Fase 7 DECISIÓN BLOQUEANTE (crecimiento absurdo).

## API used (product-relevant)

```python
audio = whisperx.load_audio(path)
model_a, metadata = whisperx.load_align_model(language_code="es", device=device)
result = whisperx.align(segments, model_a, metadata, audio, device, return_char_alignments=False)
# segments = [{"text": user_line, "start": rough_t0, "end": rough_t1}, ...]
# result["segments"][i]["words"] -> {word, start, end}
```

No diarization. Text = user lyrics. Rough windows in spike `naive` = equal-split of duration (viable without ASR).
