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

## Factory

```python
from src.services import create_ass_live_renderer

handle = create_ass_live_renderer()  # backend: "libass" | "fake"
renderer = handle.renderer
```

Clock: software (`seek` / `play`); UI keeps `QMediaPlayer` as master and
calls `seek(position_s)` + `render_frame_rgba(w, h)` each frame (wired in 2.2).

## Degradation (plan 2.3)

If libass cannot load, the factory returns **fake**. The UI keeps the
approximate QPainter overlay and shows a one-shot information dialog suggesting
**Generate Preview**. No crash.

To force that path for testing:

```bash
EASYKARAOKE_ASS_LIVE=fake venv/Scripts/python.exe -m src.main
```
