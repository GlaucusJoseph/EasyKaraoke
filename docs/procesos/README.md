# Documentación de procesos

Planes, revisiones y bitácoras de mejora del proyecto EasyKaraoke.

## En curso

| Documento | Descripción |
|-----------|-------------|
| [PLAN_UI_REDISENO.md](PLAN_UI_REDISENO.md) | Rediseño UI/UX (layout de editor de vídeo, timeline legible, es/en completo). Cerrado 2026-10-25 |
| [PLAN_AUTO_SYNC_HIBRIDO.md](PLAN_AUTO_SYNC_HIBRIDO.md) | Motor `karaoke` híbrido (predeterminado): 3 modelos CTC sin anclas, dudosas + F8, separación integrada. Implementado; set japonés de 9 canciones |
| [EVAL_MULTI_IDIOMA.md](EVAL_MULTI_IDIOMA.md) | Evaluación en en/es/de/fr con JamendoLyrics (79 canciones): resultados por motor, hallazgo del ajuste +60 ms, cómo continuar |

## Ideas (sin implementar)

| Documento | Descripción |
|-----------|-------------|
| [IDEA_EFECTOS_FONDO.md](IDEA_EFECTOS_FONDO.md) | Efectos sobre el video de fondo al exportar (oscurecer, desenfoque, espejo, zoom, B/N) vía filtros FFmpeg antes del `ass=` |
| [IDEA_EDICION_SILABAS.md](IDEA_EDICION_SILABAS.md) | Arrastrar a mano los bordes de cada sílaba en el detalle de palabras (y la variante "alargar la última sílaba") |

## Guías vivas (no son planes)

| Documento | Descripción |
|-----------|-------------|
| [CORPUS_ANALISIS.md](CORPUS_ANALISIS.md) | Cómo correr Auto-Sync → corregir → `corpus_analyze.py` y leer métricas del corpus real |
| [ASS_LIVE_DEV.md](ASS_LIVE_DEV.md) | Notas de desarrollo live ASS (env, CI marker, packaging) |
| [THIRD_PARTY_NOTICES.md](../../THIRD_PARTY_NOTICES.md) | Avisos libass / fribidi / etc. en el instalable |

## Finalizados

Planes cerrados → [finalizados/](finalizados/).

| Documento | Descripción |
|-----------|-------------|
| [PLAN_CORPUS_MEJORA_CONTINUA.md](finalizados/PLAN_CORPUS_MEJORA_CONTINUA.md) | Corpus de proyectos reales + loop de mejora continua: fix G2P `latin`→espeak, `sync_reports/`, `projects/` versionado, `corpus_analyze.py` (cerrado sep 2026) |
| [PLAN_AUTO_SYNC_FONEMAS_IPA.md](finalizados/PLAN_AUTO_SYNC_FONEMAS_IPA.md) | Motor fonético IPA (`wav2vec2_lv60_espeak_cv_ft`, 392 clases) sobre stem de voz con G2P puro (`espeak-ng`/`phonemizer`), motor recomendado con voz, y silabificación real para tags `\kf` de ASS (cerrado sep 2026) |
| [PLAN_AUTO_SYNC_FONETICO_MULTILINGUE.md](finalizados/PLAN_AUTO_SYNC_FONETICO_MULTILINGUE.md) | Auto-sync fonético / multilingüe por unidades de sonido (MMS_FA) sobre stems de voz; detección de script y prioridad de voz (cerrado sep 2026) |
| [PLAN_AUTO_SYNC_PRECISION_PALABRA.md](finalizados/PLAN_AUTO_SYNC_PRECISION_PALABRA.md) | Precisión fina Auto-sync: offset, `quality_mode`, confianza CTC y dudoso por palabra (cerrado ago 2026; MAE de palabra gated) |
| [PLAN_AUTO_SYNC_ALINEACION_GLOBAL.md](finalizados/PLAN_AUTO_SYNC_ALINEACION_GLOBAL.md) | Alineación forzada global + anclas duras + `<star>` (cerrado ago 2026) |
| [PLAN_AUTO_SYNC_INTRO_VENTANAS.md](finalizados/PLAN_AUTO_SYNC_INTRO_VENTANAS.md) | Speech-timeline + vocals + anclas A+ (cerrado ago 2026) |
| [PLAN_AUTO_SYNC_CALIDAD.md](finalizados/PLAN_AUTO_SYNC_CALIDAD.md) | Auto-sync WhisperX letra fija (cerrado ago 2026); sin híbrido ni vocals |
| [PLAN_PREVIEW_WYSIWYG.md](finalizados/PLAN_PREVIEW_WYSIWYG.md) | Preview ASS en vivo + proporciones (Plan A; cerrado ago 2026) |
| [PLAN_TRABAJO_MEJORAS.md](finalizados/PLAN_TRABAJO_MEJORAS.md) | Ciclo 1 (cerrado ago 2026): fases 0–11 |
| [REVISION_POST_PLAN.md](finalizados/REVISION_POST_PLAN.md) | Ciclo 2 (cerrado ago 2026): fases 12–15; regla de techo UI (14.3) |
| [PLAN_SYNC_TIMELINE_UNIFICADA.md](finalizados/PLAN_SYNC_TIMELINE_UNIFICADA.md) | Sync unificada en timeline + PlaybackCoordinator + panel de palabras (cerrado ago 2026) |

Setup de usuario / desarrollo: [README.md](../../README.md).
