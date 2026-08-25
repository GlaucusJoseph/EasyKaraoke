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

## Packaging reference

- `easykaraoke.spec` — `collect_all('libasslite')` + `collect_all('libasslite_bundle')`
- Dev notes: `docs/procesos/ASS_LIVE_DEV.md`
- Historical spike notes: see closed plan
  `docs/procesos/finalizados/PLAN_PREVIEW_WYSIWYG.md` (Fase 0)
