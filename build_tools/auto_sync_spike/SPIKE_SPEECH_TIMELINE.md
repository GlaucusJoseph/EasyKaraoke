# Spike speech-timeline (Fase 1) — GO

Fecha: 2026-08-25  
WhisperX: **3.8.6** (spike venv)  
Script: `run_speech_timeline_spike.py`  
ASR: faster-whisper `base` via `whisperx.load_model` — **solo intervalos**; texto descartado.

## Intro (`es_mix_synthetic_intro`, pad 10 s)

| Mode | phrase MAE (ms) | block0 \|err\| (ms) | pred0 | ref0 |
|------|-----------------|---------------------|-------|------|
| equal_split | 6445 | **10000** | 0.0 | 10.0 |
| speech_clock | **236** | **220** | 10.22 | 10.0 |
| anchors_span | 236 | 220 | 10.22 | 10.0 |

ASR merged interval: `[10.156, 20.888]` (matches intro pad).

## Short (`es_mix_synthetic`, no intro)

| Mode | phrase MAE (ms) | block0 \|err\| (ms) |
|------|-----------------|---------------------|
| equal_split | 242.2 | 221 |
| speech_clock | 241.7 | 241 |
| anchors_span | 241.7 | 241 |

No material regression vs equal-split on the short clip.

## Pin WhisperX

- Validated path with **3.8.6** + correct speech windows: intro fixed; no left-edge paste when windows start ~voice onset.
- Pin to **3.8.2** remains planned in Fase 3 (OOV/wildcard hardening) — not required for GO of speech-timeline itself.
- Note Windows: set `HF_HUB_DISABLE_SYMLINKS=1` when downloading ASR models.

## Decisión

**GO → Fase 2** (cablear speech-clock + anclas A+ en producto).

Criterio cumplido: onset bloque 0 intro dentro de ~1 s (220 ms ≪ 1000 ms).
