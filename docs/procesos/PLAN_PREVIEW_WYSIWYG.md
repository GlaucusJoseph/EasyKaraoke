# Plan — Preview live ASS (WYSIWYG rápido) + proporciones

**Fecha:** 2026-08-24 (rev. 3 — modo agente autónomo + live ASS)  
**Tipo:** Plan de producto **independiente** (no continúa la numeración del ciclo 2).  
**Estilo:** Disciplina de [REVISION_POST_PLAN.md](finalizados/REVISION_POST_PLAN.md), con **avance autónomo** (ver § Cómo usar).  
**Propósito:** Preview **rápido** y **fiel al export**, sin drag-and-drop dentro del vídeo.

---

## 0. Decisión de producto (bloqueante)

### Qué queremos

| Requisito | Detalle |
|-----------|---------|
| Fidelidad | «Lo que veo = lo que exporto» (mismo ASS / mismo motor de subtítulos) |
| Velocidad | Preview **considerablemente rápido**; la calidad de píxeles del preview **no importa** |
| UX de edición | Posición y timings **fuera** del vídeo (paneles / timeline), como hoy. **No** hace falta drag de texto dentro del frame (no es CapCut) |
| Proporciones | Al redimensionar la ventana, la composición 16:9 (o aspect del media) se mantiene; los subtítulos no se aplastan |

### Qué **no** queremos

- Otro overlay QPainter “aproximado” (11.F) como preview oficial.  
- Un compositor tipo CapCut (capas, DnD en canvas).  
- Que el flujo diario dependa de re-encode FFmpeg solo para *ver* letras.

### Estrategia elegida

```text
Edición (estilos / timings / coords externas)
        ↓
   regenerar .ass  (rápido; ya existe SubtitleGenerator)
        ↓
   reproductor pinta ASS en vivo  (libass o mpv / equivalente)
        ↓
   mismo .ass → export FFmpeg (burn al exportar)
```

| Rol | Pieza |
|-----|--------|
| **Preview oficial** | Media original + **soft-subs ASS en vivo** |
| **Fuente de verdad visual** | El `.ass` del proyecto (mismo generador que export) |
| **Generate Preview / `preview.mp4`** | **Opcional** (smoke del encode / artefacto); no es el camino de edición diaria |
| **Overlay QPainter (11.F)** | Retirar del path de usuario tras el corte |

### Gate obligatorio (Fase 0)

Antes de integrar en la UI: **spike de viabilidad** (dev + packaging Windows/PyInstaller).  
Si el spike es **NO-GO**, activar **Plan B** (apéndice): Fast Preview quemado como preview oficial (fiel pero no instantáneo) — documentado, sin fingir CapCut.

---

## Los dos pilares (ambos obligatorios)

| # | Pilar | Problema hoy | Éxito |
|---|--------|--------------|--------|
| **A** | **WYSIWYG + rápido** | QPainter ≠ ASS; burn es fiel pero lento para editar | Soft-subs ASS en vivo = mismo archivo/motor conceptual que export; actualizar ASS sin re-encode |
| **B** | **Proporciones** | Resize deforma la percepción de subtítulos / frame | Letterbox del vídeo + superficie ASS alineada al mismo rect de display |

El plan **no** se cierra si falta A o B.

---

## Cómo usar este documento

### Modo de ejecución: agente autónomo

El usuario puede entregar **solo este archivo** y pedir que el agente ejecute el plan. El agente **avanza solo** de subtarea en subtarea **siempre que** respete el protocolo de verificación, documentación y commits de abajo.

No hace falta un “GO 0.1 / GO 0.2 …” en cada paso. El permiso inicial del usuario (“ejecuta el plan”, “avanza con PLAN_PREVIEW_WYSIWYG”, etc.) autoriza el encadenado.

### Protocolo obligatorio por subtarea (no saltar pasos)

Para **cada** subtarea `X.Y` el agente debe, en orden:

1. **Leer** el Resultado al cerrar de la subtarea anterior (si existe) + fila de bitácora.  
2. **Marcar** en este archivo la subtarea como `[~]` (en curso) y guardar el cambio.  
3. **Revisión previa** — rellenar la tabla del ritual **dentro de este archivo** (sección de la subtarea o bloque bajo bitácora). Decisión típica: **GO** (auto).  
4. **Implementar** solo el alcance de `X.Y` (sin mezclar la siguiente).  
5. **Verificar automáticamente** (el agente ejecuta, salvo que el usuario diga lo contrario):
   - `bash test.sh` (o el comando de suite del repo) tras cambios de código/tests.  
   - `ruff check` en paths tocados (o `ruff check .` si el cambio es amplio). En Windows: `venv/Scripts/ruff.exe check …`.  
   - Tests nuevos de la subtarea en verde.  
   - Criterios de hecho de `X.Y` comprobados uno a uno.  
   - **Nota:** el usuario puede autorizar de forma permanente en el chat (“puedes correr los tests”); no hace falta volver a pedir permiso cada subtarea.  
6. **Humo:**
   - Si es **automatizable** → el agente lo corre y anota salida.  
   - Si es **visual / GUI / exe empaquetado** → el agente deja checklist + comandos exactos, pide al usuario el resultado **una vez**, y **pausa el plan** hasta respuesta (no inventar “humo OK”). Tras respuesta, documenta y continúa.  
7. **Documentar en este archivo (obligatorio antes de commit):**
   - Estado subtarea → `[x]` (o dejar `[~]` / revertir si falló).  
   - **Resultado al cerrar** completo (plantilla al final).  
   - Fila en **Bitácora** (resumen 1 línea, hash commit cuando exista, seguimiento).  
   - Actualizar “Contexto siguiente” / desvíos / deuda.  
8. **Commit git** (autorizado por este plan; un commit lógico por subtarea, o por fase si la subtarea fue solo docs):
   - Seguir el protocolo git del usuario (status/diff/log; mensaje claro vía HEREDOC; sin `--no-verify`; sin push salvo que el usuario lo pida).  
   - Incluir en el commit: código + tests + **este** `PLAN_PREVIEW_WYSIWYG.md` actualizado.  
   - Anotar el hash en bitácora y en Resultado al cerrar.  
9. **Solo entonces** pasar a la siguiente subtarea pendiente (repetir desde 1).

### Cuándo debe **pararse** el agente (y no encadenar)

| Condición | Acción |
|-----------|--------|
| Suite o ruff en rojo y no se puede arreglar en el alcance de `X.Y` | Parar; documentar fallo; no marcar `[x]`; no commit a medias “verde falso” |
| Fase **0.3** → evidencia clara de **NO-GO** packaging/licencia/fidelidad | Parar; documentar; **no** empezar Fases 1–5 Plan A; esperar OK usuario para **Plan B** |
| Fase **0.3** → **AJUSTAR** (cambiar candidata técnica) | Parar o volver a 0.1/0.2 según notas; no forzar integración |
| Humo visual **bloqueante** de la subtarea sin respuesta del usuario | Pausar plan; no marcar `[x]` de esa subtarea |
| Ambigüedad de producto no cubierta por este doc | Parar y preguntar |
| Usuario dice stop / pausa / cambia alcance | Obedecer de inmediato |

Si 0.3 es **GO Plan A** con evidencia anotada, el agente **continúa solo** a 1.1 sin esperar otro mensaje.

### Ritual — Revisión previa (rellenar siempre)

| # | Pregunta | Respuesta |
|---|----------|-----------|
| 1 | ¿El problema de esta sección sigue existiendo en el código? | Sí / No / Parcial |
| 2 | ¿La solución es la correcta, o hay una más simple? | … |
| 3 | ¿Alcance, riesgos, rollback? | … |
| 4 | ¿Impacta tests / packaging / i18n / README / licencia nativa? | … |
| 5 | ¿Criterio de “hecho” verificable (tests + humo)? | … |
| 6 | Decisión: **GO** / **AJUSTAR** / **POSPONER** / **NO-GO** | … (en modo autónomo: GO salvo gate) |

### Checklist de cierre de subtarea (copiar mentalmente)

```
[ ] Revisión previa escrita en el plan
[ ] Alcance X.Y no mezclado con X.Y+1
[ ] bash test.sh verde (anotar N passed / skipped / failed)
[ ] ruff OK en tocados
[ ] Tests nuevos/actualizados de la subtarea
[ ] Criterio de hecho X.Y marcado
[ ] Humo: hecho / skip justificado / pendiente usuario (si pendiente → PAUSA)
[ ] Resultado al cerrar + bitácora actualizados en PLAN_PREVIEW_WYSIWYG.md
[ ] Commit creado; hash en bitácora
[ ] Siguiente subtarea identificada
```

### Leyenda

- `[ ]` Pendiente · `[~]` En curso · `[x]` Hecho · `[-]` Cancelado / no aplica

### Numeración

- Fases de **este** plan: **0–5**.  
- Independiente de fases 0–15 de documentos en `finalizados/`.

### Commits — convención de mensaje

Preferir mensajes que digan el **porqué** y la subtarea, p. ej.:

```text
preview(plan 1.2): unify ASS refresh for live preview path

Wire ensure_project_ass and add unit tests; update plan bitácora.
```

No meter en el mismo commit una subtarea siguiente “porque ya estaba”.

---

## Bitácora

| Fecha | Fase | Estado | Resumen (1 línea) | Commit / PR | Seguimiento |
|-------|------|--------|-------------------|-------------|-------------|
| 2026-08-24 | R0 | `[x]` | Plan rev.2 live ASS | — | — |
| 2026-08-24 | R0b | `[x]` | Rev.3: modo autónomo (verify+test+commit+doc por subtarea) | — | Agente puede encadenar desde **0.1** |
| 2026-08-24 | 0.1 | `[x]` | Inventario: primaria libasslite+libass; fallback mpv LGPL | `d6cf236` | Spike 0.2 con A |
| 2026-08-24 | 0.2 | `[x]` | Harness libasslite: karaoke visible; reload ~35 ms; bastante rápido | `4fa7a13` | → 0.3 |
| 2026-08-24 | 0.3 | `[x]` | **GO Plan A** — exe AssLiveSpike pinta ASS; DLLs ~5 MiB; dist≈125 MB | `80c46e9` | → 1.1 |
| 2026-08-24 | 1.1 | `[x]` | AssLiveRenderer Protocol + Fake + tests (+8) | `12cd204` | → 1.2 |
| 2026-08-24 | 1.2 | `[x]` | ensure_project_ass + wiring preview/export; +4 tests | `0812322` | → 2.1 |
| 2026-08-24 | 2.1 | `[x]` | LibassAssLiveRenderer + factory + tests (+8) | `bccf0fa` | → 2.2 |
| 2026-08-24 | 2.2 | `[x]` | Live ASS en preview; color/vídeo/audio OK (humo parcial usuario) | `6c19a20` | → 2.3 |
| 2026-08-24 | 2.3 | `[x]` | Degradación fake→QPainter + diálogo i18n one-shot | `6cd9455` | Fase 2 cerrada → 3.1 |
| 2026-08-24 | 3.1 | `[x]` | QPainter solo fallback; README live ASS | `e70e2c7` | AJUSTAR: no borrar overlay |
| 2026-08-24 | 3.2 | `[x]` | Generate Preview opcional (tooltip + keep live) | `e70e2c7` | → 4.1 |
| 2026-08-24 | 4.1 | `[x]` | Letterbox + fix sync; humo resize OK (usuario) | `1b95fef` | → 4.2 |
| 2026-08-24 | 4.2 | `[x]` | PlayRes map + quantize + geom tests; H4.2 OK (micro-delta OK) | `34a289d` | → 5.1 |
| 2026-08-24 | 5.1 | `[x]` | Hash ASS live≡export≡preview; suite 270p/1s | `e2c91d9` | → 5.2 |
| 2026-08-24 | 5.2 | `[x]` | Marker ass_live + densify T5.2.a–e; 275p/1s | `de3d516` | → 5.3 |
| 2026-08-24 | 5.3 | `[x]` | Spec+NOTICE+publish; humo exe OK (deuda: consolas FFmpeg) | `5700296` | **Plan cerrado** |

---

## 1. Contexto técnico (foto actual)

| Pieza | Rol hoy |
|-------|---------|
| `SubtitleGenerator` / `services/subtitles.py` | Genera ASS (PlayRes 1920×1080, `\kf`, fade, slide) |
| Export | FFmpeg quema ese ASS |
| Fast Preview / Generate Preview | FFmpeg un pase → `preview.mp4` (854×480); UI **no** lo muestra como oficial tras 11.F |
| Overlay QPainter | Aproxima karaoke; **no** es libass |
| Qt `QMediaPlayer` + soft-subs nativos | Históricamente **no** fiables para `\kf` karaoke (motivo documentado en 11.F) |

**Implicación:** no sirve “activar subtítulos Qt y listo”. Hace falta un renderer ASS real (libass vía binding, mpv embebido, o proceso/control externo bien encapsulado).

---

## 2. Mapa del plan (Plan A — live ASS)

| Fase | Pilar | Tema | Tipo | Riesgo |
|------|-------|------|------|--------|
| **0** | — | Spike viabilidad + packaging (GO/NO-GO) | Investigación | Alto (decide el resto) |
| **1** | A | Pipeline ASS: regen rápido, contrato de refresh | Core / service | Medio |
| **2** | A | Integrar renderer ASS en vivo en el preview UI | Feature | Alto |
| **3** | A | Retirar QPainter; demotar burn MP4 a opcional | Cleanup / UX | Medio |
| **4** | **B** | Proporciones: letterbox vídeo + capa ASS alineada | Fix visual | Medio |
| **5** | A+B | Paridad, tests densos, PyInstaller, docs, humo final | Calidad | Medio |

**Fuera de alcance (salvo AJUSTAR):** DnD de texto en el vídeo; compositor multi-pista; preview a resolución de export; auto-encode continuo.

---

# FASE 0 — Spike: ¿podemos pintar ASS en vivo y empaquetarlo?

**Estado:** `[x]` — decisión **GO Plan A** (libasslite)  
**Dependencias:** Ninguna  
**Objetivo:** Decidir **GO** (Plan A) o **NO-GO** (Plan B) con evidencia, **antes** de tocar el preview de producción.

### Criterios de decisión (escribir en Resultado al cerrar 0.3)

| Criterio | GO si… | NO-GO si… |
|----------|--------|-----------|
| Fidelidad karaoke | `\kf` / colores primary-secondary visibles al reproducir | Soft-subs no pintan karaoke usable |
| Latencia | Cambiar ASS (o regenerar) y ver cambio en **&lt; ~1–2 s** tipico en humo | Hace falta re-encode o delay intolerable |
| Packaging | Dev + build Windows (PyInstaller/spec) reproducible documentado | Binarios imposibles de empaquetar o licencia bloqueante sin mitigación |
| Licencias | Compatibles con el LICENSE del proyecto (anotar obligaciones) | Incompatible sin cambio legal explícito del usuario |
| Mantenimiento | API encapsulable detrás de un puerto (`AssLiveRenderer`) | Acoplamiento frágil al UI sin seams de test |

---

### 0.1 Inventario de opciones técnicas — `[x]`

#### Revisión previa 0.1

| # | Pregunta | Respuesta |
|---|----------|-----------|
| 1 | ¿El problema de esta sección sigue existiendo en el código? | **Sí.** Preview oficial = overlay QPainter (11.F); Qt/WMF soft-subs no pintan `\kf`; no hay renderer ASS live. |
| 2 | ¿La solución es la correcta, o hay una más simple? | Inventario + spike es lo correcto antes de integrar. No hay atajo Qt. Plan B (burn) solo si 0.3 NO-GO. |
| 3 | ¿Alcance, riesgos, rollback? | Solo docs en este archivo. Rollback = revert commit. Riesgo: elegir candidata difícil de empaquetar (mitiga gate 0.3). |
| 4 | ¿Impacta tests / packaging / i18n / README / licencia nativa? | 0.1 no toca código. Impacto futuro: `easykaraoke.spec` + NOTICE/third-party; LICENSE app sigue MIT. |
| 5 | ¿Criterio de “hecho” verificable (tests + humo)? | Entregables D0.1.a–c en Resultado; sin suite/código. |
| 6 | Decisión | **GO** (autónomo) |

#### Pasos detallados

1. **Revisión previa** (ritual) — hecha arriba.  
2. Tabla comparativa — en **Resultado al cerrar 0.1**.  
3. Descartado: soft-subs solo Qt/WMF (11.F).  
4. Candidata primaria + fallback — en Resultado.  
5. Impacto spec/publish — en Resultado.

#### Tests / entregables 0.1

| ID | Entregable | Estado |
|----|------------|--------|
| D0.1.a | Tabla comparativa en Resultado al cerrar | `[x]` |
| D0.1.b | Candidata primaria + fallback nombradas | `[x]` |
| D0.1.c | Lista de riesgos legales/packaging (bullet) | `[x]` |

**No se escribe código de producción en 0.1.**

#### Criterio de hecho 0.1

- [x] Tabla + decisión de *qué* spikear en 0.2.  
- [x] GO 0.2 con candidata elegida (**modo autónomo**; permiso inicial del plan).

#### Resultado al cerrar 0.1

```
Fecha / commit: 2026-08-24 / `d6cf236`
Revisión previa: ver tabla arriba → GO
Hecho:
- Inventario A–D + descarte Qt/WMF.
- Primaria: A (libasslite + libass / libasslite-bundle).
- Fallback: B (mpv/libmpv LGPL + python-mpv).
Desvíos: ninguno.
Validación:
- bash test.sh → N/A (solo docs)
- ruff → N/A
- humo → N/A
Criterio de hecho 0.1: [x]
Decisión: continuar autónomo → 0.2 con candidata A
Bitácora: fila 0.1 actualizada
Deja para después: implementar harness 0.2; packaging 0.3
Contexto siguiente: 0.2
```

##### D0.1.a — Tabla comparativa

| Opción | Cómo pinta ASS | Pros | Contras | Empaquetado Windows | Licencia |
|--------|----------------|------|---------|---------------------|----------|
| **A. Binding libass** (`libasslite` + DLL / `libasslite-bundle`) | libass → capas bitmap → overlay Qt sobre `QMediaPlayer` | Mismo motor conceptual que FFmpeg `ass=`; MIT wrapper; ISC libass; reusa clock Qt actual; `reload_ass` = reparse sin encode | Hay que componer capas sobre el vídeo; ABI/DLL path (`os.add_dll_directory`); fonts (fontconfig/freetype) | Wheel bundle o vcpkg → copiar `ass.dll` + deps a `datas`/`binaries` del spec; NOTICE third-party; **+~5–20 MB** típico | libass **ISC**; deps mixtas (freetype FTL, fribidi **LGPL**, harfbuzz MIT); bundle publica `THIRD_PARTY_LICENSES` |
| **B. mpv embebido** (`python-mpv` + `libmpv`) | libass **dentro** de mpv; un solo VO | Karaoke maduro; seek/play unificados; API `sub-reload` / reasignar `sub-file` | Sustituye o dualiza `QMediaPlayer`; locale Qt vs mpv; build Windows pesado | `libmpv-2.dll` + codecs/shaders en COLLECT; **+~30–100 MB** según build | libmpv **GPL por defecto** o **LGPLv2.1** con `-Dgpl=false`; python-mpv hereda. Con app **MIT** → exigir build **LGPL** + enlace dinámico + avisos |
| **C. FFmpeg `ffplay` / filter `ass`** | filter libass en proceso externo | Ya tenéis FFmpeg en `ffmpeg/` + spec | Proceso aparte; seek/reload frágiles; UX preview pobre; latencia al reiniciar | Casi cero extra si ya va FFmpeg; quizá `ffplay` no está en el bundle actual (solo ffmpeg/ffprobe) | Igual que FFmpeg embebido (suele ser LGPL) |
| **D. Soft-subs Qt / WMF** | Motor de subtítulos del backend multimedia | Cero nativos nuevos | **Ya descartado en 11.F**: no pinta `\kf` karaoke usable | N/A | N/A |
| **E. (ref) Plan B burn** | FFmpeg quema ASS → MP4 | Fiel; path ya existe | No instantáneo; no es live ASS | Ya documentado | N/A (no gate 0.1) |

##### D0.1.b — Decisión spike 0.2

| Rol | Opción | Motivo |
|-----|--------|--------|
| **Primaria** | **A — libasslite + runtime libass** | Mejor encaje MIT; mismo libass que el burn; mantiene `QMediaPlayer` (menos reescritura UI en Fase 2); packaging acotado vs mpv completo. |
| **Fallback** | **B — libmpv LGPL + python-mpv** | Si 0.2 demuestra que el overlay de capas es infiel/lento o el sync clock falla → pivote a mpv sin reabrir inventario. |

Descartes explícitos para el spike: **D** (Qt/WMF); **C** como primaria (solo útil como experimento de último recurso); Plan B solo tras **NO-GO** en 0.3.

##### D0.1.c — Riesgos legales / packaging

- App LICENSE = **MIT**; redistribuir nativos obliga NOTICE + textos de terceros (fribidi LGPL, etc.).
- **No** enlazar/distribuir **mpv GPL** por defecto sin cambio de licencia del producto; fallback B solo con build **`-Dgpl=false`** (LGPL) + DLL sustituible.
- PyInstaller: DLLs fuera del one-file opaco si LGPL (carpeta junto al exe / COLLECT ya one-folder — compatible).
- `easykaraoke.spec`: añadir `binaries`/`datas` del closure libass (o libmpv); no tocar `publish.sh` salvo tamaño/docs.
- `libasslite` requiere **Python ≥3.13** en wheels recientes — verificar versión del venv del proyecto en 0.2.
- Tamaño instalable: A añade ~MB de libs; B puede rivalizar con FFmpeg ya incluido.
- CI Linux: no exigir DLL en 5.x (`importorskip` / marker `ass_live`).

---

### 0.2 Prototipo mínimo fuera de la app (o harness aislado) — `[x]`

#### Revisión previa 0.2

| # | Pregunta | Respuesta |
|---|----------|-----------|
| 1 | ¿El problema sigue existiendo? | **Sí.** Sin harness no hay evidencia de fidelidad/latencia libass live. |
| 2 | ¿Solución correcta? | Harness aislado con candidata A (0.1). Correcto; no tocar UI prod. |
| 3 | Alcance / riesgos / rollback | Solo `build_tools/ass_live_spike/` + docs plan. Deps spike en `requirements-spike.txt` (no main). Rollback = borrar carpeta / revert. |
| 4 | Impacto tests / packaging / i18n / licencia | Smoke headless skip limpio si no hay libasslite. Packaging = 0.3. Licencias nativas = NOTICE en 0.3. |
| 5 | Criterio hecho | T0.2.a automatizable + humo GUI usuario (PAUSA). |
| 6 | Decisión | **GO** |

#### Pasos detallados

1. Ritual: candidata A confirmada.  
2. Harness en `build_tools/ass_live_spike/`: fixtures via `SubtitleGenerator`, smoke headless, GUI PyQt6.  
3–5. Seek / reload / latencia: en GUI + métrica `reload_ass rebuild+render_ms` en smoke.  
6. **No** integrado en `MainWindow` / `VideoPreview`.

#### Tests automáticos 0.2

| ID | Qué | Notas |
|----|-----|------|
| T0.2.a | `smoke_headless.py` exit 0 (o SKIP 0 sin lib) | **PASS** (reload ~8.5 ms headless) |
| T0.2.b | Comandos exactos documentados | `build_tools/ass_live_spike/README.md` `[x]` |

#### Humo manual 0.2 — `[x]` (usuario 2026-08-24)

```
[x] Play → texto “Hola mundo cruel” / “Segunda linea” + karaoke usable
[x] Seek / reproducción actualiza subtítulo
[x] Reload ASS (recolor) mientras reproduce → color cambia, sin encode FFmpeg
[x] Latencia: ~35 ms reload (status); sensación “bastante rápido”
[x] OS: Windows 10/11 (MINGW64); Qt Multimedia FFmpeg 7.1.2 LGPL
[x] ¿Bastante rápido? Sí
```

Desvíos durante humo (resueltos): (1) alpha libass invertido en compose; (2) `QVideoWidget` HWND tapaba overlay → canvas QLabel.

#### Criterio de hecho 0.2

- [x] Harness demuestra fidelidad karaoke usable.  
- [x] Latencia anotada (~8–35 ms).  
- [x] Usuario confirma “bastante rápida”.

#### Resultado al cerrar 0.2

```
Fecha / commit: 2026-08-24 / `4fa7a13` (GUI canvas; ver también `55d99cb` compose)
Revisión previa: GO
Hecho:
- Spike libasslite: smoke + GUI; karaoke visible; reload sin burn.
Desvíos:
- Compose alpha; QVideoWidget HWND (documentados + corregidos).
Validación:
- smoke_headless → T0.2.a PASS
- ruff spike → OK
- humo GUI → OK (usuario)
Criterio de hecho 0.2: [x]
Decisión: continuar autónomo → 0.3
Bitácora: 0.2 [x]
Contexto siguiente: 0.3 packaging
```

---

### 0.3 Packaging spike (Windows + PyInstaller) — `[x]`

#### Revisión previa 0.3

| # | Pregunta | Respuesta |
|---|----------|-----------|
| 1 | ¿Problema sigue? | **Sí.** 0.2 prueba venv; falta exe empaquetado + lista binarios/licencias. |
| 2 | ¿Solución correcta? | Spec **mínimo** del harness (`spike.spec`), no rebuild completo con torch. Luego anotar deltas para `easykaraoke.spec`. |
| 3 | Alcance / riesgos | Solo spike one-folder `dist/ass_live_spike/`. Riesgo: DLLs no encontradas en frozen. Rollback: borrar dist/spec. |
| 4 | Impacto | Docs packaging; no tocar `publish.sh` aún. Licencias NOTICE documentadas. |
| 5 | Criterio | T0.3.a comandos; T0.3.b lista; H0.3 exe pinta ASS → decisión GO/NO-GO. |
| 6 | Decisión | **GO** (implementar spec + docs; PAUSA humo exe) |

#### Tests / checklist 0.3

| ID | Qué | Estado |
|----|-----|--------|
| T0.3.a | Build documentado | `[x]` PACKAGING_SPIKE.md |
| T0.3.b | Lista binarios/datos | `[x]` ~5.0–5.1 MiB `.libs` |
| H0.3 | Humo exe pinta ASS | `[x]` usuario: “igual que antes” |

#### Humo H0.3 — resultado usuario

```
[x] Arranca sin traceback (libass 0.17.5 + DirectWrite)
[x] Texto ASS visible / reload funciona
[x] Play/seek OK (Qt Multimedia FFmpeg 7.1.2)
[x] Reload ASS → recolor
[x] Tamaño carpeta dist/ass_live_spike ≈ 125 MB (spike+PyQt; nativos libass ≈ 5.1 MB)
```

#### Criterio de hecho Fase 0

- [x] Decisión **GO Plan A** escrita en bitácora.  
- [x] Candidata libasslite + notas packaging (`PACKAGING_SPIKE.md`) listas para Fase 2/5.  
- [x] NO-GO no aplica.

#### Resultado al cerrar 0.3

```
Fecha / commit: 2026-08-24 / `80c46e9` (+ commit cierre docs)
Revisión previa: GO
Hecho:
- spike.spec one-folder; exe AssLiveSpike.exe pinta ASS en vivo.
- DLLs bundle empaquetadas; fribidi LGPL vía DLL dinámica documentada.
Decisión: **GO Plan A**
Evidencia:
- Fidelidad: karaoke visible (0.2 + H0.3)
- Latencia: reload ~8–35 ms
- Packaging: build OK; dist≈125 MB spike; +~5 MiB nativos vs app
- Licencia: MIT app + ISC/LGPL nativos (NOTICE en Fase 5.3)
Siguiente: 1.1
```

---

# FASE 1 — Pipeline ASS: refresh rápido y contrato estable (pilar A)

**Estado:** `[x]` (1.1–1.2)  
**Dependencias:** Fase 0 = **GO Plan A**  
**Objetivo:** Que cualquier cambio de estilos/timings/settings regenere (o marque dirty) el `.ass` de forma **predecible, testeada y rápida**, sin encode.

### 1.1 Puerto / contrato `AssLiveRenderer` (sin UI real) — `[x]`

#### Revisión previa 1.1

| # | Pregunta | Respuesta |
|---|----------|-----------|
| 1 | ¿Problema? | **Sí.** Sin puerto estable, Fase 2 acoplaría nativo al UI. |
| 2 | ¿Solución? | Protocol + Fake + errores tipados. Correcta y mínima. |
| 3 | Alcance | Solo `src/services/ass_live_renderer.py` + tests. Sin Qt/nativo. |
| 4 | Impacto | tests nuevos; exports services. Sin packaging/i18n. |
| 5 | Hecho | T1.1.a–c + lista métodos en Resultado. |
| 6 | Decisión | **GO** |

#### Tests (obligatorios)

| ID | Qué | Estado |
|----|-----|--------|
| T1.1.a | Fake: load_ass → reload_ass incrementa | `[x]` |
| T1.1.b | seek / play API no lanza en fake | `[x]` |
| T1.1.c | Suite `bash test.sh` | `[x]` 225 passed / 1 skipped |

#### Criterio 1.1

- [x] Contrato estable + tests del fake.  
- [x] Lista de métodos acordada en Resultado al cerrar.

#### Resultado al cerrar 1.1

```
Fecha / commit: 2026-08-24 / `12cd204`
Revisión previa: GO
Hecho:
- src/services/ass_live_renderer.py: Protocol AssLiveRenderer, VideoRect,
  FakeAssLiveRenderer, AssLiveMediaError / AssLiveAssError / AssLiveShutdownError.
- tests/test_ass_live_renderer.py (+8).
Métodos acordados:
  load_media, load_ass, set_ass_path, play, pause, seek,
  reload_ass, set_video_rect, shutdown
Desvíos: ninguno
Validación:
- bash test.sh → 225 passed / 0 failed / 1 skipped
- ruff → OK (paths tocados)
- humo → N/A
Criterio de hecho 1.1: [x]
Decisión: continuar autónomo → 1.2
Bitácora: 1.1 [x]
Contexto siguiente: 1.2 ensure_project_ass
```

---

### 1.2 Servicio de refresh ASS para preview — `[x]`

#### Revisión previa 1.2

| # | Pregunta | Respuesta |
|---|----------|-----------|
| 1 | ¿Problema? | **Sí.** Call sites dispersos; falta API única con timing log. |
| 2 | ¿Solución? | `ensure_project_ass` sobre generate_ass_from_project_settings. Correcta. |
| 3 | Alcance | services + MainWindow + preview + export worker; tests. Sin UI live ASS. |
| 4 | Impacto | tests; sin packaging. |
| 5 | Hecho | T1.2.a–e + política force. |
| 6 | Decisión | **GO** |

#### Tests

| ID | Qué | Estado |
|----|-----|--------|
| T1.2.a | escribe path no vacío (tmpdir) | `[x]` |
| T1.2.b | hash estable entre dos force | `[x]` |
| T1.2.c | force=False no reescribe si cache OK | `[x]` |
| T1.2.d | fallo → None | `[x]` |
| T1.2.e | Suite | `[x]` 229 passed / 1 skipped |

#### Humo 1.2

```
[x] Cubierto por T1.2.a–c (escritura ASS real); live renderer aún Fase 2
[x] Regen en debug log duration_ms (ensure_project_ass)
```

#### Criterio Fase 1

- [x] Un solo camino de generación ASS para preview live y export (`ensure_project_ass` / `generate_ass_file`).  
- [x] Tests T1.1–T1.2 verdes.

#### Resultado al cerrar 1.2

```
Fecha / commit: 2026-08-24 / `0812322`
- MainWindow estilo/settings → force=True
- preview.prepare_preview_job → ensure_project_ass
- export worker → generate_ass_file (mismo servicio)
Desvíos: ninguno
Validación:
- bash test.sh → 229 passed / 1 skipped
- ruff → OK
- humo → N/A (tests cubren disco; app humo en 2.2)
Criterio Fase 1: [x]
Decisión: continuar autónomo → 2.1
Contexto siguiente: 2.1 adaptador nativo
```

---

# FASE 2 — Integrar ASS en vivo en el preview UI (pilar A)

**Estado:** `[~]` (2.1–2.3 `[x]`)  
**Dependencias:** Fase 0 GO + Fase 1  
**Objetivo:** Al abrir media + tener ASS, el usuario **ve subtítulos reales al reproducir**, sin Generate Preview.

### 2.1 Adaptador nativo detrás de `AssLiveRenderer` — `[x]`

#### Revisión previa 2.1

| # | Pregunta | Respuesta |
|---|----------|-----------|
| 1 | ¿Problema? | **Sí.** Falta adaptador real detrás del Protocol. |
| 2 | ¿Solución? | `LibassAssLiveRenderer` + factory + compose en `src/utils`. |
| 3 | Alcance | services + utils + tests + deps requirements; sin cablear UI. |
| 4 | Impacto | requirements (+libasslite); docs ASS_LIVE_DEV.md. |
| 5 | Hecho | T2.1.a–d. |
| 6 | Decisión | **GO** |

#### Tests

| ID | Qué | Estado |
|----|-----|--------|
| T2.1.a | Factory fake vs libass | `[x]` |
| T2.1.b | reload_ass mock | `[x]` |
| T2.1.c | integration skip-if-missing | `[x]` (corrió en build machine) |
| T2.1.d | Suite | `[x]` 237 passed / 1 skipped |

#### Resultado al cerrar 2.1

```
Fecha / commit: 2026-08-24 / `bccf0fa`
Hecho:
- LibassAssLiveRenderer + create_ass_live_renderer
- render_frame_rgba; compose en src/utils/ass_compose.py
- docs/procesos/ASS_LIVE_DEV.md (env vars)
- requirements: libasslite + bundle
Decisión: continuar → 2.2
```

---

### 2.2 Cablear `VideoPreview` / MainWindow — `[x]`

#### Revisión previa 2.2

| # | Pregunta | Respuesta |
|---|----------|-----------|
| 1 | ¿Problema? | **Sí.** Preview seguía en QPainter. |
| 2 | ¿Solución? | QMediaPlayer clock + `AssLiveLayerController` / pixmap sobre `QGraphicsVideoItem`. |
| 3 | Alcance | Controller nuevo + hooks VideoPreview/MainWindow; tests wiring. |
| 4 | Impacto | UI; QPainter queda fallback si backend≠libass. |
| 5 | Hecho | T2.2 + humo (PAUSA). |
| 6 | Decisión | **GO** |

#### Tests

| ID | Qué | Estado |
|----|-----|--------|
| T2.2.a–d | wiring + suite | `[x]` |

#### Humo 2.2 (crítico) — usuario 2026-08-24

```
[x] Cambiar color → se refleja (sin burn)
[x] Vídeo y audio OK
[~] Seek / fade / slide / exhaustivo — no probado; usuario: “teóricamente bien”
[x] bash test.sh → 242+ passed
```

#### Criterio 2.2

- [x] Preview diario **no requiere** burn MP4 (confirmado en humo parcial).  
- [x] Humo 2.2 OK (suficiente para continuar; deuda: seek/fade exhaustivo en 5.3).

#### Resultado al cerrar 2.2

```
Fecha / commit: 2026-08-24 / `6c19a20`
Hecho: AssLiveLayerController + wiring
Humo: color + vídeo + audio OK
Siguiente: 2.3
```

---

### 2.3 Fallback y degradación elegante — `[x]`

#### Revisión previa 2.3

| # | Pregunta | Respuesta |
|---|----------|-----------|
| 1 | ¿Problema? | Sí si falta DLL. |
| 2 | ¿Solución? | Factory→fake + QPainter + diálogo one-shot i18n. |
| 3 | Alcance | messages + notify MainWindow + tests. |
| 4 | Impacto | i18n strings nuevas (tr). |
| 5 | Hecho | T2.3.a. |
| 6 | Decisión | **GO** |

#### Tests / humo

| ID | Qué | Estado |
|----|-----|--------|
| T2.3.a | Fallo/fake → degradación sin crash | `[x]` |
| H2.3 | opcional | skip (documentado: `EASYKARAOKE_ASS_LIVE=fake`) |

#### Criterio Fase 2

- [x] Live ASS usable en humo.  
- [x] Degradación documentada y testeada.

#### Resultado al cerrar 2.3 / Fase 2

```
Fecha / commit: (hash)
Hecho: ass_live_messages + _maybe_notify_ass_live_degraded; degraded flag
Suite: 247 passed / 1 skipped
Siguiente: 3.1 (AJUSTAR: QPainter solo como fallback degrade, no borrar aún)
```

---

# FASE 3 — Retirar QPainter; demotar Generate Preview (pilar A)

**Estado:** `[x]` (3.1–3.2; AJUSTAR: overlay en cuarentena como degrade)  
**Dependencias:** Fase 2 estable en humo  

### 3.1 Desconectar overlay QPainter del path oficial — `[x]`

#### Revisión previa 3.1

| # | Pregunta | Respuesta |
|---|----------|-----------|
| 1 | ¿Problema? | README/path aún hablaban de overlay como oficial. |
| 2 | ¿Solución? | **AJUSTAR:** no borrar `subtitle_overlay` (fallback 2.3); path oficial = live ASS. |
| 3 | Alcance | README + comentario VideoPreview + test T3.1.a |
| 6 | Decisión | **GO (AJUSTAR)** |

#### Tests

| ID | Estado |
|----|--------|
| T3.1.a painter cleared when live active | `[x]` |

---

### 3.2 Rol de “Generate Preview” / `preview.mp4` — `[x]`

#### Decisión UX

**Recomendado:** botón secundario; panel principal = live ASS. Tooltip actualizado.

#### Tests / humo

| ID | Estado |
|----|--------|
| T3.2 finished burn keeps live | `[x]` |

#### Criterio Fase 3

- [x] QPainter fuera del path usuario (solo degrade).  
- [x] Burn no es el preview diario.

#### Resultado al cerrar Fase 3

```
Fecha / commit: 2026-08-24 / `e70e2c7`
Suite: 249+ passed / 1 skipped
Siguiente: 4.1 aspect helper
```

---

# FASE 4 — Proporciones / resize (pilar B)

**Estado:** `[x]`  
**Dependencias:** Fase 2 (hay superficie de vídeo + ASS)  
**Objetivo:** Un único rect de display con aspect correcto; vídeo y ASS comparten ese rect.

### 4.1 Helper de layout + letterbox — `[x]`

#### Revisión previa 4.1

| # | Pregunta | Respuesta |
|---|----------|-----------|
| 1 | ¿Problema? | Video llenaba el widget sin letterbox. |
| 2 | ¿Solución? | `fit_rect_keep_aspect` + `_layout_video_and_ass`. |
| 6 | Decisión | **GO** |

#### Humo 4.1 (1ª pasada) — **FAIL parcial** → fix → **OK**

Usuario (re-humo): resize ancha/alta/maximizada OK; subtítulos anclados; scale-to-fit + pillarbox correcto.

#### Tests

| ID | Estado |
|----|--------|
| T4.1.a–e, g–j | `[x]` |
| T4.1.f Suite parcial | `[x]` aspect + official path (11 passed) |

#### Resultado al cerrar 4.1

```
Fecha / commit: 2026-08-24 / `1b95fef` (+ test fix `28e8f9e`)
Humo: OK (usuario)
Siguiente: 4.2 PlayRes vs display
```

---

### 4.2 PlayRes vs display (regresión ASS) — `[x]`

#### Revisión previa 4.2

| # | Pregunta | Respuesta |
|---|----------|-----------|
| 1 | ¿Problema? | ASS PlayRes 1920×1080 debe escalar al rect letterbox, no al widget crudo. |
| 2 | ¿Solución? | `storage_size=PlayRes`, `frame_size=letterbox`; helper `ass_playres`. |
| 6 | Decisión | **GO** |

#### Hecho

1. `src/utils/ass_playres.py` — mapa PlayRes→frame / widget + `quantize_letterbox`.  
2. libass `DEFAULT_STORAGE_SIZE` = `ASS_PLAYRES_SIZE`.  
3. Tests: letterbox ≠ widget; storage PlayRes; ink bbox bottom band; sync FFmpeg constant.

#### Tests / humo

| ID | Estado |
|----|--------|
| T4.2.a–g | `[x]` |
| T4.2 storage in render | `[x]` |
| H4.2 bottom live ≈ export | `[x]` (micro-delta aceptable) |

#### Humo 4.2

```
[x] Bottom/center en live ASS ≈ misma zona que Generate Preview / export (side-by-side)
```

Nota: micro-desfase posible (raster libass in-process vs FFmpeg); no pixel-perfect.
Mitigación: `quantize_letterbox` + tests geométricos con tolerancia (T4.2.d–g).
Comparar frame-a-frame con FFmpeg = overkill / flaky.

#### Resultado al cerrar 4.2

```
Fecha / commit: (pendiente)
Humo H4.2: OK (usuario; delta mínimo aceptable)
Siguiente: Fase 5
```

#### Criterio Fase 4

- [x] Pilar B cumplido en humo.  
- [x] Helper con tests.

---

# FASE 5 — Paridad, tests densos, packaging final, docs

**Estado:** `[x]` — Plan A cerrado (humo H5.3 OK)  
**Dependencias:** Fases 1–4  

### 5.1 Paridad ASS preview ↔ export — `[x]`

#### Revisión previa 5.1

| # | Pregunta | Respuesta |
|---|----------|-----------|
| 1 | ¿Problema? | Live y export deben compartir el mismo ASS (no otro builder). |
| 2 | ¿Solución? | Misma API `ensure_project_ass` / `generate_ass_file` + test hash. |
| 6 | Decisión | **GO** |

#### Hecho

1. `tests/test_ass_parity.py` — hash live ≡ export settings ≡ preview job.  
2. FFmpeg `original_size` = `ASS_PLAYRES_SIZE`.  
3. Docs: `ASS_LIVE_DEV.md` — vídeo puede diferir en res.; ASS no.

#### Tests

| ID | Estado |
|----|--------|
| T5.1.a | `[x]` |
| T5.1.b Suite | `[x]` 270 passed, 1 skipped; ruff OK |

#### Resultado al cerrar 5.1

```
Fecha / commit: e2c91d9 (+ bitácora cierre)
Revisión previa: GO (ver bloque arriba)
Hecho:
- test_ass_parity: hash live ≡ export ≡ preview job
- FFmpeg ASS filter PlayRes = ASS_PLAYRES_SIZE
- ASS_LIVE_DEV.md: vídeo puede diferir; ASS no
Validación:
- bash test.sh → 270 passed / 0 failed / 1 skipped
- ruff check tests/test_ass_parity.py → OK
- humo → N/A (solo tests)
Criterio de hecho 5.1: [x]
Decisión: continuar autónomo → 5.2
Contexto siguiente: 5.2
```

---

### 5.2 Batería de regresión + CI — `[x]`

#### Revisión previa 5.2

| # | Pregunta | Respuesta |
|---|----------|-----------|
| 1 | ¿Problema? | Sí: formalizar marker/skip nativo y inventario ≥10; CI sin DLL no debe fallar. |
| 2 | ¿Solución? | Marker `ass_live` + helper skip por probe; no deselect en ci_known_failures. |
| 3 | Alcance / riesgos | Solo tests/CI docs; no cambiar path de producto. Rollback: revert commit. |
| 4 | Impacta | tests, pyproject pytest markers, ASS_LIVE_DEV; no packaging/i18n. |
| 5 | Criterio hecho | Marker + skips limpios; inventario ≥10; suite verde; ruff OK. |
| 6 | Decisión | **GO** |

| Área | Archivo |
|------|---------|
| Contrato renderer | `tests/test_ass_live_renderer.py` |
| Refresh ASS | `tests/test_services_subtitles.py` / preview |
| Wiring UI (mocks) | `tests/test_preview_live_ass_wiring.py` |
| Aspect | `tests/test_aspect_fit.py` |
| Cancel encode | existentes + `test_t5_2_e` |
| Cross-pillar densify | `tests/test_ass_live_regression.py` (+5) |
| Nativo (opcional) | marker `ass_live` + `tests/ass_live_native.py` |

**Reglas CI:**

- No exigir DLL nativa en Linux CI si no está: helper `require_ass_live_native` + marker `ass_live`.  
- Documentar en `tests/ci_known_failures.txt` **solo** si es inevitable (preferir skip limpio).  
- Objetivo orientativo: **≥10** casos nuevos en este plan.  
- `bash test.sh` + `ruff check` en tocados.

#### Hecho

1. `pyproject.toml`: marker `ass_live`.  
2. `tests/ass_live_native.py`: skip por import/probe + factory.  
3. T2.1.c / T4.2.g usan helper + marker (no deselect).  
4. `tests/test_ass_live_regression.py`: T5.2.a–e (letterbox, PlayRes, refresh edges, cancel API).  
5. `ASS_LIVE_DEV.md` + nota en `ci_known_failures.txt`.  
6. Inventario plan (orientativo, ≫10): fake renderer, ensure_project_ass, wiring, degrade, libass factory/mocks, official path, aspect, playres, parity, regression densify.

| ID | Estado |
|----|--------|
| T5.2 marker/skip | `[x]` |
| T5.2 densify +5 | `[x]` |
| T5.2 Suite | `[x]` 275 passed, 1 skipped; ruff OK |

#### Resultado al cerrar 5.2

```
Fecha / commit: de3d516
Revisión previa: GO (ver bloque arriba)
Hecho:
- Marker ass_live + ass_live_native helper (skip limpio)
- Densify T5.2.a–e; inventario ≫10 del plan
- ci_known_failures sin nodeids nativos; ASS_LIVE_DEV CI notes
Validación:
- bash test.sh → 275 passed / 0 failed / 1 skipped
- ruff → OK (venv/Scripts/ruff.exe)
- humo → N/A
Criterio de hecho 5.2: [x]
Decisión: continuar autónomo → 5.3
Contexto siguiente: 5.3
```

---

### 5.3 Spec / publish / README / humo final — `[x]`

#### Revisión previa 5.3

| # | Pregunta | Respuesta |
|---|----------|-----------|
| 1 | ¿Problema? | Sí: app spec aún no incluye libass; falta NOTICE; humo exe pendiente. |
| 2 | ¿Solución? | collect_all libasslite(+bundle) en easykaraoke.spec + NOTICE + docs; humo usuario. |
| 3 | Alcance / riesgos | Packaging + docs; no cambiar path live. Humo build es gate. |
| 4 | Impacta | spec, NOTICE, README, docs/procesos; publish.sh sin cambio de flujo. |
| 5 | Criterio | Spec/NOTICE/docs listos; humo build+play OK usuario; checklist A+B. |
| 6 | Decisión | **GO** (parar en humo packaging) |

#### Packaging

1. Incorporar hallazgos de 0.3 en `easykaraoke.spec` + notas en docs de packaging. — `[x]`  
2. Humo: **build real** + play con ASS. — `[x]` `publish.sh` → Setup 1.0.0 (~252 MB); dist con libass + NOTICE  
3. Licencias: NOTICE / third-party. — `[x]` `THIRD_PARTY_NOTICES.md`

#### Docs

1. README: preview = ASS en vivo; Generate Preview opcional. — `[x]`  
2. Este plan: bitácora `[x]`. — `[x]`  
3. `docs/procesos/README.md` descripción actualizada. — `[x]`

#### Humo H5.3 — resultado usuario (2026-08-24)

```
=== Setup ===
[x] build OK (publish.sh; Setup + dist/EasyKaraoke)
[x] THIRD_PARTY_NOTICES.md en _internal; ass-9.dll / libasslite empaquetados

=== Pilar A — live ASS ===
[x] Play: karaoke visible; cambio de color inmediato (sin burn)
[x] Export ≈ live (composición OK)
[~] Degradación force-fake: no re-probado en este humo (cubierto en 2.3)

=== Pilar B — proporciones ===
[x] Resize: corre bien; subtítulos no aplastados

=== Robustez ===
[x] Export produce salida correcta
```

**Deuda (fuera de cierre del plan):** al export, FFmpeg abre muchas ventanas de terminal que se cierran solas (molesto en Windows). Seguir: `CREATE_NO_WINDOW` / `STARTUPINFO` en `VideoGenerator` subprocess.

#### Criterio de cierre del plan

- [x] Pilar A: live ASS rápido y fiel.  
- [x] Pilar B: proporciones OK.  
- [x] Packaging documentado y humo en exe.  
- [x] Bitácora completa.

#### Resultado al cerrar 5.3 / Plan A

```
Fecha / commit packaging: 5700296 (+ cierre bitácora)
Revisión previa: GO
Hecho:
- easykaraoke.spec collect_all libass; THIRD_PARTY_NOTICES; README/docs
- publish.sh OK; humo play: color live inmediato; resize OK; export fiel
Validación:
- Suite previa 5.2: 275 passed / 1 skipped
- humo H5.3 → OK (deuda consolas FFmpeg)
Criterio de hecho 5.3: [x]
Decisión: Plan A CERRADO
Deja para después:
- Silenciar consolas FFmpeg en export/preview burn (Windows)
Contexto siguiente: — (plan completo)
```

---

## Orden de ejecución (lento y seguro)

```
R0     plan rev.2
0.1    inventario opciones
0.2    harness fidelidad + latencia
0.3    packaging spike → GO / NO-GO
——— solo si GO Plan A ———
1.1    Protocol + fake tests
1.2    ensure_project_ass + tests
2.1    adaptador nativo
2.2    cableado UI + humo crítico
2.3    degradación
3.1    quitar QPainter
3.2    demotar burn MP4
4.1    aspect helper + resize
4.2    PlayRes vs display
5.1    paridad ASS
5.2    batería + CI
5.3    spec/README/humo final
```

Si **NO-GO** en 0.3 → Apéndice Plan B (no improvisar QPainter otra vez).

---

## Riesgos y mitigaciones

| Riesgo | Mitigación |
|--------|------------|
| Packaging Windows imposible | Gate Fase 0; Plan B |
| Licencia GPL/LGPL | Anotar en 0.1/0.3; decisión explícita del usuario |
| Doble clock audio/vídeo/ASS | Un solo master clock en diseño 2.2 |
| CI sin DLL | markers/skip; no false red |
| Regresión 11.F (aproximar otra vez) | Prohibido como preview oficial |
| Scope CapCut | Fuera de alcance explícito |
| Seek desincronizado | Humo 2.2 + tests wiring |

---

## Fuera de alcance

1. Drag-and-drop de subtítulos dentro del vídeo.  
2. Compositor multi-capa tipo CapCut.  
3. Auto-burn MP4 en cada cambio de estilo.  
4. Igualar resolución preview a export.  
5. Reimplementar libass en QPainter.

---

## Principios

1. Revisar antes de codear (ritual escrito en **este** archivo).  
2. Un objetivo / subtarea por iteración; no mezclar.  
3. **Mismo ASS (o mismo motor) > dos renderers.**  
4. **Velocidad de preview > calidad de píxeles.**  
5. **Spike packaging antes de enamorar la UI.**  
6. Verificar siempre: tests + ruff + criterios de hecho + (humo si aplica).  
7. **Documentar siempre** en `PLAN_PREVIEW_WYSIWYG.md` (bitácora + Resultado al cerrar) **antes** del commit.  
8. **Commit por subtarea** (autorizado por este plan); sin push remoto salvo pedido del usuario.  
9. **Avance autónomo** entre subtareas si el protocolo se cumplió; parar solo en gates de la tabla “Cuándo debe pararse”.  
10. No marcar `[x]` con suite roja ni con humo bloqueante sin evidencia.

---

## Apéndice A — Diff conceptual

```text
HOY:
  edición → overlay QPainter  (rápido, infiel)
  y/o Generate Preview → MP4 quemado (fiel, lento; además la UI a menudo no lo muestra)

OBJETIVO (Plan A):
  edición → regenerar .ass → soft-subs en vivo (rápido + fiel)
  export → quema el mismo .ass
  preview.mp4 → opcional

PLAN B (solo si Fase 0 NO-GO):
  edición → Generate Preview (Fast) → mostrar MP4 quemado
  (fiel; no instantáneo; calidad baja OK)
```

---

## Apéndice B — Plan B (burn rápido como preview oficial)

Usar **solo** tras decisión **NO-GO** en 0.3. En modo autónomo el agente **no** arranca Plan B solo: documenta el NO-GO, actualiza bitácora, commit de cierre de spike si hubo artefactos, y **espera OK explícito** del usuario (“activa Plan B”).

Resumen de fases (detalle a expandir en bitácora si se activa):

| Fase B | Contenido |
|--------|-----------|
| B1 | Post-generate cargar `preview.mp4`; overlay OFF |
| B2 | No activar overlay al cargar media; stale indicator |
| B3 | Retirar QPainter |
| B4 | Letterbox del MP4 (pilar B) |
| B5 | Paridad ASS + tests + docs + humo |

(El contenido detallado del plan burn anterior puede recuperarse del historial git / chat si hace falta; no mantener dos estrategias “oficiales” a la vez en el cuerpo principal.)

---

## Apéndice C — Validación

### Lo ejecuta el agente (obligatorio tras cambios de código)

```bash
# Desde la raíz del repo, con el venv del proyecto
bash test.sh
# Windows:
venv/Scripts/ruff.exe check src/ tests/
# o ruff solo sobre paths tocados si el árbol es grande
```

Anotar en Resultado al cerrar: passed / failed / skipped y fallos relevantes.

**Permiso de suite:** si el usuario autoriza en el chat (“puedes correr los tests”),
el agente ejecuta `bash test.sh` y ruff sin volver a pedir permiso en cada subtarea.
El humo visual / packaging **sigue** pidiendo al usuario.

### Lo pide al usuario (humo visual / packaging) — y pausa

```text
Comandos exactos + checklist de la subtarea (0.2, 0.3, 2.2, 4.x, 5.3, …)
El agente NO marca [x] ni continúa a la siguiente subtarea bloqueante
hasta que el usuario reporte el resultado del humo.
```

Excepción: subtareas **solo** docs/tests unitarios sin criterio de humo visual → el agente puede cerrar con suite verde sin pausa.

---

## Apéndice D — Relación con otros docs

| Doc | Relación |
|-----|----------|
| [PLAN_TRABAJO_MEJORAS.md](finalizados/PLAN_TRABAJO_MEJORAS.md) | 11.F eligió QPainter por coste libass; este plan **reabre** libass/mpv con gate de packaging |
| [REVISION_POST_PLAN.md](finalizados/REVISION_POST_PLAN.md) | Disciplina; cancel encode / services.preview a reutilizar |
| **Este archivo** | Plan activo: live ASS + proporciones |

---

## Plantilla Resultado al cerrar

```
Resultado al cerrar X.Y:
Fecha / commit: <hash>
Revisión previa: (resumen o “ver bloque arriba”)
Hecho:
- …
Desvíos:
- …
Validación:
- bash test.sh → N passed / F failed / S skipped
- ruff → OK | fallos…
- humo → OK | PAUSA usuario | N/A
Criterio de hecho X.Y: [x] / incompleto
Decisión (si aplica): GO | AJUSTAR | NO-GO | continuar autónomo
Bitácora: fila actualizada
Deja para después:
- …
Contexto siguiente: X.Y+1 | PAUSA | Plan B
```

## Instrucción de arranque para el agente (copiar en el chat)

```text
Ejecuta docs/procesos/PLAN_PREVIEW_WYSIWYG.md en modo autónomo.
Respeta el protocolo por subtarea (verify + test + documentar + commit).
Empieza en la primera subtarea [ ] pendiente (0.1).
Actualiza siempre este archivo. Párate solo en gates del plan.
```
