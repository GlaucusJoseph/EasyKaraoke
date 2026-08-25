# Live ASS preview — developer notes (plan 2.1 / 2.3)

## Dependencies

```bash
venv/Scripts/pip.exe install -r requirements.txt
# or spike-only:
venv/Scripts/pip.exe install -r build_tools/ass_live_spike/requirements-spike.txt
```

## Environment

| Variable | Effect |
|----------|--------|
| `EASYKARAOKE_ASS_LIVE=fake` | Force `FakeAssLiveRenderer` (tests / degrade) |
| `EASYKARAOKE_ASS_LIVE=libass` | Require libasslite; raise if missing |
| `LIBASSLITE_LIBRARY` | Explicit path to `ass-9.dll` / `.so` |
| `LIBASSLITE_BUNDLE=0` | Do not use `libasslite-bundle` discovery |

## ASS parity (plan 5.1)

Live preview, optional Generate Preview (burn), and export all generate ASS
through ``src.services.subtitles`` (`ensure_project_ass` /
`generate_ass_file`) from the same `LyricsModel` + subtitle settings.

- **Identical:** ASS timings, styles, PlayRes 1920×1080, karaoke `\kf`.
- **May differ:** output *video* resolution (preview 854×480 vs export 1080p,
  etc.). Soft-subs and burn scale the same ASS via PlayRes → frame.

Do not maintain a second ASS builder for preview.

## ASS live API

```python
from src.services import create_ass_live_renderer

handle = create_ass_live_renderer()  # backend: "libass" | "fake"
renderer = handle.renderer
```

Clock: software (`seek` / `play`); UI keeps `QMediaPlayer` as master and
calls `seek(position_s)` + `render_frame_rgba(w, h)` each frame (wired in 2.2).

## Packaging producto (plan 5.3)

`easykaraoke.spec` mirrors the spike:

- `collect_all('libasslite')` + `collect_all('libasslite_bundle')`
- Hidden imports for `src.services.ass_live_renderer` /
  `src.services.libass_live_renderer`
- Ships `THIRD_PARTY_NOTICES.md` next to the app

Build / installer (usuario):

```bash
# Carpeta dist (rápido para humo)
venv/Scripts/python.exe build.py --clean
# o instalable Windows:
./publish.sh
```

Humo: abrir `dist/EasyKaraoke/EasyKaraoke.exe` (o el Setup), play con ASS
en vivo sin Generate Preview.

## CI / tests (plan 5.2)

- Marker: `@pytest.mark.ass_live` (registered in `pyproject.toml`).
- Helper: `tests/ass_live_native.py` — `require_ass_live_native` /
  `create_or_skip_ass_live_native` skip when import or probe fails.
- Prefer **SkipTest** over entries in `tests/ci_known_failures.txt`.
- Pure-Python battery (fake renderer, wiring, aspect, parity, cancel) runs
  without native DLL on Linux CI.

Run only native-gated tests locally (when DLLs present):

```bash
python -m pytest tests/ -m ass_live -v
```

## Degradation (plan 2.3)

If libass cannot load, the factory returns **fake**. The UI keeps the
approximate QPainter overlay and shows a one-shot information dialog suggesting
**Generate Preview**. No crash.

To force that path for testing:

```bash
EASYKARAOKE_ASS_LIVE=fake venv/Scripts/python.exe -m src.main
```
