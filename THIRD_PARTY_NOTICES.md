# Third-party notices — EasyKaraoke

EasyKaraoke application code is licensed under the **GNU General Public
License v3.0 or later** (GPL-3.0-or-later; see [LICENSE](LICENSE)).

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

## Fonts

| Component | License | Notes |
|-----------|---------|-------|
| Montserrat ExtraBold | SIL OFL 1.1 | `resources/fonts/`, license text in `resources/licenses/Montserrat-OFL.txt` |
| Nunito Black | SIL OFL 1.1 | Static wght=900 instance of the Google Fonts variable font; `resources/licenses/Nunito-OFL.txt` |
| M PLUS Rounded 1c ExtraBold | SIL OFL 1.1 | `resources/licenses/MPLUSRounded1c-OFL.txt` |
| Noto Sans JP Black | SIL OFL 1.1 | Static wght=900 instance of the Google Fonts variable font; `resources/licenses/NotoSansJP-OFL.txt` |
| Zen Maru Gothic Black | SIL OFL 1.1 | Google Fonts static file; `resources/licenses/ZenMaruGothic-OFL.txt` |
| M PLUS 1p Black | SIL OFL 1.1 | Google Fonts static file; `resources/licenses/MPLUS1p-OFL.txt` |
| BIZ UDPGothic Bold | SIL OFL 1.1 | Google Fonts static file; `resources/licenses/BIZUDPGothic-OFL.txt` |
| Dela Gothic One | SIL OFL 1.1 | Google Fonts static file; `resources/licenses/DelaGothicOne-OFL.txt` |

## Other bundled runtimes

| Component | Notes |
|-----------|--------|
| PyQt6 | **GPLv3** or Riverbank commercial license (Qt itself is LGPLv3); used here under the GPL |
| FFmpeg 8.0.1 "essentials" (gyan.dev, shipped under `ffmpeg/`) | **GPLv3** build (includes GPL components such as libx264); run as a separate program. Source: <https://ffmpeg.org/download.html>, build info: <https://www.gyan.dev/ffmpeg/builds/> |
| OpenAI Whisper + PyTorch | Separately licensed; models download at runtime |
| WhisperX + PyTorch + wav2vec2 align models | BSD/Apache-family upstreams; models download at runtime (not bundled) |
| pyannote / faster-whisper (transitive) | Pulled by WhisperX; diarization **not used** by EasyKaraoke Auto-sync |

## Alignment models (runtime download, not bundled)

Catalog is `src/core/alignment/model_registry.py`. EasyKaraoke is strictly for
personal use by the developer (personal build, not distributed to third parties).
The packaging limit is relaxed on 2026-09-05 for this personal build.

| id | Unit | License | Commercial OK | Approx. download | Source |
|----|------|---------|---------------|------------------|--------|
| `mms_fa` | romanized | **CC-BY-NC-4.0** | no | ~1180 MB | [torchaudio MMS_FA](https://docs.pytorch.org/audio/stable/generated/torchaudio.pipelines.MMS_FA.html) — Facebook MMS, 1130 languages, native `<star>`, no word-boundary `\|` |
| `wav2vec2_lv60_espeak_cv_ft` | phoneme (IPA) | **Apache-2.0** | yes | ~1260 MB | [facebook/wav2vec2-lv-60-espeak-cv-ft](https://huggingface.co/facebook/wav2vec2-lv-60-espeak-cv-ft) |
| `nextfire_mms300m_karaoke_ja` | romanized | **CC-BY-NC-SA-4.0** | no | ~1270 MB | [NextFire/mms-300m-ForcedAligner-karaoke-ja-Latn](https://huggingface.co/NextFire/mms-300m-ForcedAligner-karaoke-ja-Latn) — MMS-300m fine-tuned on Japanese karaoke timings; hybrid engine (default) |
| `sakasegawa_kana_ctc` | kana | **Apache-2.0** | yes | ~1270 MB | [sakasegawa/japanese-wav2vec2-large-hiragana-ctc](https://huggingface.co/sakasegawa/japanese-wav2vec2-large-hiragana-ctc) — model definition adapted from [nyosegawa/hiragana-asr](https://github.com/nyosegawa/hiragana-asr) (Apache-2.0) in `src/core/alignment/kana_ctc.py` |
| `w2vbert_music_lyrics` | grapheme | **MIT** | yes | ~2330 MB | [mrfakename/w2v-bert-2.0-music-lyrics-ctc](https://huggingface.co/mrfakename/w2v-bert-2.0-music-lyrics-ctc) — w2v-BERT 2.0 char CTC trained on song mixes; karaoke engine for non-Japanese songs |
| Vocal separation (`audio-separator`) | — | **MIT** (library); model weights per their UVR authors | — | ~0.9–1.7 GB per model | Roformer vocals / karaoke / de-reverb models, downloaded on first use to `~/.easykaraoke/separation_models` |
| `whisperx_wav2vec2` | grapheme | **Apache-2.0** (language packs via torchaudio / WhisperX; WhisperX itself is BSD-family) | yes | ~360 MB (ES) | current product fallback until a phonetic default is flipped with evidence |

## External G2P dependencies (personal build, not distributed)

For the phonetic IPA alignment motor (`wav2vec2_lv60_espeak_cv_ft`), G2P
transcription uses `phonemizer` and the system binary `espeak-ng`.

| Component | License | Notes |
|-----------|---------|-------|
| `espeak-ng` | **GPL-3.0-or-later** | External system binary for IPA phoneme generation. Allowed in personal, non-distributed builds. If distributed to third parties, licensing must be re-evaluated. |
| `phonemizer` | **GPL-3.0-or-later** | Python wrapper library interfacing with espeak-ng. |

## Packaging reference

- `easykaraoke.spec` — `collect_all('libasslite')` + `collect_all('libasslite_bundle')`
- Dev notes: `docs/procesos/ASS_LIVE_DEV.md`
- Historical spike notes: see closed plan
  `docs/procesos/finalizados/PLAN_PREVIEW_WYSIWYG.md` (Fase 0)
