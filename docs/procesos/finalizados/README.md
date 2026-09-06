# Procesos finalizados

Planes y revisiones **cerrados**. Guías vivas (p. ej. `ASS_LIVE_DEV.md`) viven en [../](../). Planes activos → [../](../).

| Documento | Descripción |
|-----------|-------------|
| [PLAN_AUTO_SYNC_FONEMAS_IPA.md](PLAN_AUTO_SYNC_FONEMAS_IPA.md) | Motor fonético IPA (`wav2vec2_lv60_espeak_cv_ft`, 392 clases) sobre stem de voz con G2P puro (`espeak-ng`/`phonemizer`), motor recomendado con voz, y silabificación real para tags `\kf` de ASS (cerrado sep 2026) |
| [PLAN_AUTO_SYNC_FONETICO_MULTILINGUE.md](PLAN_AUTO_SYNC_FONETICO_MULTILINGUE.md) | Auto-sync fonético / multilingüe por unidades de sonido (MMS_FA) sobre stems de voz; detección de script y prioridad de voz (cerrado sep 2026) |
| [PLAN_AUTO_SYNC_PRECISION_PALABRA.md](PLAN_AUTO_SYNC_PRECISION_PALABRA.md) | Precisión fina Auto-sync: offset, `quality_mode`, confianza CTC y dudoso por palabra |
| [PLAN_AUTO_SYNC_ALINEACION_GLOBAL.md](PLAN_AUTO_SYNC_ALINEACION_GLOBAL.md) | Alineación forzada global + anclas duras + `<star>` |
| [PLAN_AUTO_SYNC_CALIDAD.md](PLAN_AUTO_SYNC_CALIDAD.md) | Auto-sync WhisperX (letra fija); sin híbrido ni vocals |
| [PLAN_PREVIEW_WYSIWYG.md](PLAN_PREVIEW_WYSIWYG.md) | Preview ASS en vivo + proporciones (Plan A) |
| [PLAN_TRABAJO_MEJORAS.md](PLAN_TRABAJO_MEJORAS.md) | Ciclo 1: fases 0–11 |
| [REVISION_POST_PLAN.md](REVISION_POST_PLAN.md) | Ciclo 2: fases 12–15 |
| [PLAN_SYNC_TIMELINE_UNIFICADA.md](PLAN_SYNC_TIMELINE_UNIFICADA.md) | Sync unificada en timeline + PlaybackCoordinator + panel de palabras |
