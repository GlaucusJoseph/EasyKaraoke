# Packaging spike 0.3 — ASS live (libasslite)

## Qué se prueba

Empaquetar el **harness aislado** (no el instalable completo EasyKaraoke) y
verificar que el exe pinta ASS sin el venv.

## Comandos (Windows / Git Bash)

Desde la raíz del repo:

```bash
# Deps spike (si aún no)
venv/Scripts/pip.exe install -r build_tools/ass_live_spike/requirements-spike.txt

# Build one-folder
venv/Scripts/pyinstaller.exe build_tools/ass_live_spike/spike.spec --noconfirm --clean

# Humo del exe empaquetado
./dist/ass_live_spike/AssLiveSpike.exe
```

Checklist H0.3:

```
[ ] Arranca sin traceback (consola abierta a propósito)
[ ] Texto ASS visible en canvas (fondo azul oscuro)
[ ] Play/seek actualiza subtítulo
[ ] Reload ASS (recolor) → rosa, sin FFmpeg burn
[ ] Tamaño carpeta dist/ass_live_spike (aprox): ___ MB
```

## Binarios / datos a empaquetar (T0.3.b)

| Pieza | Origen | Notas |
|-------|--------|-------|
| `libasslite` (wheel .pyd/wrapper) | `collect_all('libasslite')` | Binding PyO3 |
| `libasslite_bundle` + `.libs/*.dll` | `collect_all('libasslite_bundle')` | **~5.0 MiB** de DLLs (ass-9 + freetype + fribidi + harfbuzz + …) |
| `native-manifest.json` | dentro del bundle | Activa `os.add_dll_directory` vía `library_path()` |
| PyQt6 (+ Multimedia) | ya en app | Spike también lo incluye |
| `src.core.subtitle_generator` + models | hiddenimports | Solo para fixtures del spike |

Lista DLL (Windows x64, bundle 0.1.3 / libass 0.17.5):

`ass-9.dll`, `freetype.dll`, `fribidi-0.dll`, `harfbuzz*.dll`, `libpng16.dll`,
`brotli*.dll`, `bz2.dll`, `z.dll`

## Impacto en `easykaraoke.spec` (plan 5.3 — hecho)

Incorporado en el spec de producto:

1. `pip` deps: `libasslite` + `libasslite_bundle` (en `requirements.txt`).
2. Spec: `collect_all('libasslite')` + `collect_all('libasslite_bundle')`.
3. `hiddenimports` para adaptadores live ASS + packages.
4. **No** hace falta `LIBASSLITE_LIBRARY` si el bundle se importa (auto `library_path()`).
5. Avisos: raíz `THIRD_PARTY_NOTICES.md` (también en `datas` del COLLECT).

`publish.sh` no cambia de flujo; el instalable crece ~+5 MiB nativos libass
(además del overhead PyQt/torch ya existente).

## Impacto futuro en `easykaraoke.spec` (histórico 0.3)

Añadir (cuando Fase 5 / GO Plan A):

1. `pip` deps: `libasslite` + `libasslite_bundle` (o equivalente vcpkg).
2. En el spec: `collect_all('libasslite')` + `collect_all('libasslite_bundle')`.
3. `hiddenimports` para el adaptador live ASS.
4. **No** hace falta `LIBASSLITE_LIBRARY` si el bundle se importa (auto `library_path()`).
5. Copiar avisos third-party (fribidi LGPL, etc.) a NOTICE / docs.

`publish.sh` no cambia en el spike; solo el tamaño del instalable (+~5 MiB nativos + overhead PyQt ya existente).

## Licencias (obligaciones)

| Componente | Licencia típica | Acción |
|------------|-----------------|--------|
| App EasyKaraoke | MIT | Sin cambio |
| libasslite (wrapper) | MIT | NOTICE opcional |
| libass | ISC | NOTICE |
| fribidi | LGPL | Enlace dinámico (DLL) + ofrecer fuentes/aviso; COLLECT one-folder OK |
| freetype | FTL / GPL+FTL | Aviso |
| harfbuzz | MIT | Aviso |
| libpng / zlib / brotli / bzip2 | permisivas | Aviso |

Bundle publica `notice_ports` en `native-manifest.json`; en producto final:
incluir carpeta `THIRD_PARTY` o sección README con esos puertos + URL de fuentes
correspondientes del release del bundle.

## Env / runtime

- Dev: `pip install -r requirements-spike.txt` → bundle se auto-descubre.
- Frozen: PyInstaller debe empaquetar `libasslite_bundle/.libs` + manifest.
- Opcional: `LIBASSLITE_LIBRARY` / `LIBASSLITE_BUNDLE=0` (ver docs libasslite).

## Decisión (rellenar tras H0.3)

```
GO Plan A
```

**Cerrado 2026-08-24:** usuario confirmó exe empaquetado equivale al harness venv.
`dist/ass_live_spike` ≈ **125 MB** (PyQt spike); `libasslite_bundle` ≈ **5.1 MB**.
Continuar Fase 1 Plan A.
