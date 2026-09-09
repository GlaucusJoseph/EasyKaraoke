# Eval gates (PLAN_AUTO_SYNC_PRECISION_PALABRA Fase 7)

Documented thresholds for local / optional eval (requires whisperx + fixture audio).
CI itself stays mock-only (`pytest` without downloading wav2vec2).
`build_tools/auto_sync_eval.py` exits `0` with `SKIP` if whisperx is missing.

## Order (inherited, must not regress)

| Fixture / path | Gate | Threshold |
|----------------|------|-----------|
| Productive path (any fixture) | `nesting_count` | **= 0** |
| Productive path (any fixture) | `monotonicity_violations` | **= 0** |
| Productive path | `max_word_duration` | **≤ 2.0 s** after clamp |
| `es_mix_synthetic` with 1ª+última ancladas | first/last intact | `block0` times equal to the frozen anchors |
| `es_mix_synthetic_intro` | `block0_onset_abs_err_ms` | **≤ 1000 ms** (with anchors, err = 0) |
| Unit / CI | backend mock, cortes, vocals offset, diagnostic JSON, cancel, dubious-word jump | `pytest` (no GPU) |

Without anchors the windows fallback is marked `degradation_step=no_anchors`.

## Fine precision (this cycle)

Fase 0 `original_satire` has **no** word reference, so `word_onset_mae_ms` is
`null` there. Word-level ceilings use the later manual fixture.

| Fixture / path | Gate | Threshold |
|----------------|------|-----------|
| `original_satire` mix (Fase 0) | `phrase_onset_mae_ms` | **≤ 5075.5 ms** (no-regression vs mix baseline) |
| `original_satire` vocals + mix (Fase 2) | `phrase_onset_mae_ms` | **≤ 3882.4 ms** |
| `original_satire` vocals + mix | `vocals_offset_estimated_s` | reported; applied only if correlation is reliable and \|offset\| ≤ 15 s |
| `identity_crisis` manual words, `language=es`, `fast` | `word_onset_mae_ms` | **≤ 984.1 ms** (es baseline; Fase 0 had no word MAE) |
| `identity_crisis` same | `word_boundary_mae_ms` | **≤ 991.9 ms** |
| Productive global path | `mean_word_confidence` | not `null`; `low_conf_word_count` listed |
| Productive global path | `align_language` | equals the requested code (`auto`/empty → `es`) |
| `identity_crisis` `language=ja` | word MAE / confidence | **worse than es** without romaji→kana (do not treat as product target) |

Word-level MAE did **not** beat the es baseline in this cycle (Fase 4 STOP;
Fase 6 POSPONER conversion). The gate is no-regression of order plus no
silent loss of the es word ceiling, not a claim of finer words.

```bash
# CI-like (mocks):
venv/Scripts/python -m pytest tests/test_auto_sync.py tests/test_alignment_backend.py tests/test_auto_sync_cancel.py tests/test_main_window_transport_wiring.py -q

# Optional real models (skipped in CI if audio/deps missing):
venv/Scripts/python -m pytest tests/test_auto_sync.py -q -k if_available

# Local eval dump:
export HF_HUB_DISABLE_SYMLINKS=1
venv/Scripts/python build_tools/auto_sync_eval.py --fixture es_mix_synthetic_intro
# Opt-in core diagnostic:
export EASYKARAOKE_AUTO_SYNC_DIAGNOSTIC=build_tools/auto_sync_spike/fixtures/run_diagnostic.json
```

Exit codes from `auto_sync_eval.py`: `0` OK, `1` missing audio/ref, `2` short baseline regression, `3` intro onset gate fail.

## Packaging

No new heavy/native packages in this cycle:

- Stem offset: numpy / scipy / librosa already in `requirements.txt`
- Word refinement and language models: same WhisperX wav2vec2 + torchaudio
- `Wav2Vec2ForcedAlignBackend` uses `torchaudio.functional.forced_align` (validated on 2.8.0; deprecated toward 2.9). If a future torchaudio drop removes the API, that is a **DECISIÓN BLOQUEANTE** before swapping backends.

## Multilingual & Phonetic Auto-sync (PLAN_AUTO_SYNC_FONETICO_MULTILINGUE)

Cycle gates for multilingual sound-unit alignment, stems, vocal priors, and script detection:

| Metric / Field | Scope / Engine | Target / Gate |
|----------------|----------------|---------------|
| `nesting_count` | All engines & paths | **= 0** (strictly non-nested) |
| `monotonicity_violations` | All engines & paths | **= 0** (strictly monotonic) |
| `max_word_duration` | Clamped paths | **≤ 2.0 s** |
| `align_units_kind` | Phonetic / MMS | `"romanized"` |
| `align_units_kind` | Grapheme / wav2vec2 | `"grapheme"` |
| `align_model_id` | Phonetic / MMS | `"mms_fa"` |
| `unit_dictionary_coverage` | Romaji lyrics (`identity_crisis`) | **≥ 0.95** (achieved 1.00, 0 OOV) |
| `wildcard_unit_rate` | Romaji lyrics | **≤ 0.05** (achieved 0.0) |
| `align_language_source` | Core sync report | `"user"` \| `"detected"` \| `"default"` |
| `vocal_activity_coverage_s` | With vocal stem | Reported (`≥ 0.0 s`), does not alter existing block timings |
| `unmatched_activity_intervals` | Core sync report | Reported as list of `[start, end]` intervals |
| `stem_role_used` | Stem resolution | `"mix"` \| `"vocals"` (`"music"` never aligned) |
| `degradation_step` | Phonetic failure | `"phonetic_unavailable"` (clean fallback to grapheme/windows) |
| Reversibility | Runtime preferences | Full reversible switching between `grapheme` and `mms_fa` |

## Phonetic IPA Auto-sync (PLAN_AUTO_SYNC_FONEMAS_IPA)

Cycle gates for acoustic phoneme-level forced alignment (`wav2vec2_lv60_espeak_cv_ft`), G2P via `phonemizer` / `espeak-ng`, and mandatory vocal stem:

| Metric / Field | Scope / Engine | Target / Gate |
|----------------|----------------|---------------|
| `nesting_count` | `phoneme_ipa` path | **= 0** (strictly non-nested, achieved 0) |
| `monotonicity_violations` | `phoneme_ipa` path | **= 0** (strictly monotonic, achieved 0) |
| `max_word_duration` | `phoneme_ipa` clamped | **≤ 2.0 s** (achieved ≤ 0.501s on synthetic, 2.0s on satire) |
| `align_units_kind` | `phoneme_ipa` | `"phoneme"` |
| `align_model_id` | `phoneme_ipa` | `"wav2vec2_lv60_espeak_cv_ft"` |
| `wildcard_unit_rate` | `phoneme_ipa` | **≤ 0.05** (achieved 0.00 across all test fixtures) |
| `stem_role_used` | `phoneme_ipa` | Must be `"vocals"`; raises `VocalsRequiredError` if missing/mix |
| `word_onset_mae_ms` | `es_mix_synthetic` (vocals) | **≤ 400 ms** (achieved 319.2 ms) |
| `phrase_onset_mae_ms` | `original_satire` (vocals) | **≤ 2787.2 ms** (achieved 2658.6 ms, beats mms_fa by -128.6 ms) |
| `mean_word_confidence` | `es_mix_synthetic` (vocals) | **≥ 0.50** (achieved 0.9060) |
| Engine recommendation | Product factory & UI | `DEFAULT_ALIGN_ENGINE = "grapheme"` baseline without vocals; `RECOMMENDED_VOCALS_ALIGN_ENGINE = "phoneme_ipa"` when vocal stem is present |
| Missing vocals fallback | UI prompt | Interactive prompt offering fallback to `grapheme` when `phoneme_ipa` requested without vocal stem |
| Syllable monotonicity | `phoneme_ipa` path | **= 0** violations within words |
| Syllable duration sum | `phoneme_ipa` path | Exactly matches word duration (diff = 0 cs) |
| Syllable text integrity | `phoneme_ipa` path | Syllable texts concatenate exactly to original display word |
| ASS export \kf mode | Subtitle generator | Real syllable-level `\kf` for `phoneme_ipa`; word-level `\kf` fallback for legacy engines (`grapheme`, `mms_fa`) intact |
| Acoustic model tuning | Auto-tuning / fine-tuning | Explicitly disabled (`AUTO_TUNING_ENABLED = False`) |

## Corpus de proyectos reales (PLAN_CORPUS_MEJORA_CONTINUA)

Baseline from early `venv/Scripts/python build_tools/corpus_analyze.py` runs
(2026-09-08). `correction_rate` = blocks with `timing_source == "manual"` /
total blocks. That metric only reflects **tagged** provenance; legacy projects
without the field under-report manual work.

| Project | `n_blocks_total` | `n_blocks_manual` (tagged) | `correction_rate` | Notes |
|---------|------------------|----------------------------|-------------------|-------|
| `CallSign` | 64 | 0 | **0.000** | Auto-sync gone wrong; negative reference. `timing_source` unspecified. |
| `IdentityCrisis` | 24 | 0 | **0.000** (metric only) | **100% human-timed before Auto-Sync existed.** All timings are manual; `timing_source` was never written (legacy). Do **not** treat `0.000` as “no manual work”. |
| `OriginalSatireKaraoke` | 83 | 8 → 9 | **0.096 → 0.108** | Mix of auto-sync + manual. First post-fix run with report: `phoneme_ipa` / `ja` / `user` (`20260908_235759_...`). |

Informal loop gate: after a code improvement (G2P, language mapping, windows),
re-run auto-sync on the same engine and the same song. `correction_rate` of
new manual edits versus that run should **decrease** over time. This is the
KPI of the continuous-improvement loop, not a CI fail.

`delta_timing_mean_ms` is omitted until `sync_reports/*.json` contain per-block
auto timings. `AUTO_TUNING_ENABLED` remains `False`.



