# Third-party notices — EasyKaraoke

EasyKaraoke application code is licensed under the **MIT License**
(see [LICENSE](LICENSE)).

The live ASS preview path redistributes native libraries via
`libasslite` / `libasslite_bundle` (PyInstaller one-folder / installer).
Those components have their own licenses. Dynamic linking of LGPL
libraries (e.g. fribidi) is intentional; sources are available from the
upstream projects and from the `libasslite-bundle` release that ships
`native-manifest.json` / port notices.

## Live ASS stack (preview)

| Component | Typical license | Notes |
|-----------|-----------------|-------|
| libasslite (Python binding) | MIT | Wrapper around libass |
| libass | ISC | Subtitle renderer (same family as FFmpeg `ass` filter) |
| fribidi | LGPLv2.1+ | Bidirectional text; redistributed as DLL/SO |
| FreeType | FTL / GPL+FTL | Font rasterization |
| HarfBuzz | MIT | Text shaping |
| libpng / zlib / brotli / bzip2 | Permissive | Image / compression deps of the bundle |

Exact DLL/SO filenames and versions depend on the installed
`libasslite-bundle` wheel (see its `native-manifest.json` and any
`THIRD_PARTY_LICENSES` / `notice_ports` shipped in the package).

## Other bundled runtimes

| Component | Notes |
|-----------|--------|
| PyQt6 | LGPL/commercial — see Riverbank / Qt terms |
| FFmpeg (if shipped under `ffmpeg/`) | Typically LGPL build; see FFmpeg legal |
| OpenAI Whisper + PyTorch | Separately licensed; models download at runtime |
| WhisperX + PyTorch + wav2vec2 align models | BSD/Apache-family upstreams; models download at runtime (not bundled) |
| pyannote / faster-whisper (transitive) | Pulled by WhisperX; diarization **not used** by EasyKaraoke Auto-sync |

## Alignment models (runtime download, not bundled)

Catalog is `src/core/alignment/model_registry.py`. EasyKaraoke is **not** a
commercial product (personal / free distribution; optional donations), so
CC-BY-NC checkpoints may be used. Weights are **not** shipped in the
installer (`INSTALLABLE_BUNDLED_WEIGHTS_MB = 0`). Adding a new native
binary (e.g. `espeak-ng`) to the installer is STOP.

| id | Unit | License | Commercial OK | Approx. download | Source |
|----|------|---------|---------------|------------------|--------|
| `mms_fa` | romanized | **CC-BY-NC-4.0** | no | ~1180 MB | [torchaudio MMS_FA](https://docs.pytorch.org/audio/stable/generated/torchaudio.pipelines.MMS_FA.html) — Facebook MMS, 1130 languages, native `<star>`, no word-boundary `\|` |
| `wav2vec2_lv60_espeak_cv_ft` | phoneme (IPA) | **Apache-2.0** | yes | ~1260 MB | [facebook/wav2vec2-lv-60-espeak-cv-ft](https://huggingface.co/facebook/wav2vec2-lv-60-espeak-cv-ft) |
| `whisperx_wav2vec2` | grapheme | **Apache-2.0** (language packs via torchaudio / WhisperX; WhisperX itself is BSD-family) | yes | ~360 MB (ES) | current product fallback until a phonetic default is flipped with evidence |

## Packaging reference

- `easykaraoke.spec` — `collect_all('libasslite')` + `collect_all('libasslite_bundle')`
- Dev notes: `docs/procesos/ASS_LIVE_DEV.md`
- Historical spike notes: see closed plan
  `docs/procesos/finalizados/PLAN_PREVIEW_WYSIWYG.md` (Fase 0)
