"""Headless smoke for libasslite karaoke render + ASS reload latency (plan T0.2.a)."""

from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path

_SPIKE = Path(__file__).resolve().parent
_REPO_ROOT = _SPIKE.parents[1]
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

from build_tools.ass_live_spike.ass_compose import compose_layers_rgba, rgba_to_ppm
from build_tools.ass_live_spike.make_fixtures import write_ass


def _load_libasslite():
    try:
        import libasslite
    except ImportError as exc:
        print(
            "SKIP: libasslite not installed. "
            "Run: venv/Scripts/pip.exe install -r build_tools/ass_live_spike/requirements-spike.txt",
            file=sys.stderr,
        )
        raise SystemExit(0) from exc
    return libasslite


def _make_renderer(libasslite, ass_bytes: bytes):
    # Prefer bundled runtime when available; library_path auto-discovery otherwise.
    try:
        return libasslite.AssRenderer(ass_bytes)
    except TypeError:
        return libasslite.AssRenderer(ass_bytes=ass_bytes)


def _layer_count(result) -> int:
    layers = getattr(result, "layers", None)
    if layers is None:
        return 0
    return len(list(layers))


def _ink_pixels_vs_bg(
    rgba: bytearray, width: int, height: int, bg: tuple[int, int, int, int]
) -> int:
    """Count pixels that differ from the solid background (ink / outline)."""
    br, bgc, bb, ba = bg
    n = 0
    for i in range(width * height):
        o = i * 4
        if (
            rgba[o] != br
            or rgba[o + 1] != bgc
            or rgba[o + 2] != bb
            or rgba[o + 3] != ba
        ):
            n += 1
    return n


def main() -> int:
    parser = argparse.ArgumentParser(description="Headless libasslite ASS smoke")
    parser.add_argument("--out", type=Path, default=_SPIKE / "out")
    parser.add_argument("--frame-w", type=int, default=854)
    parser.add_argument("--frame-h", type=int, default=480)
    args = parser.parse_args()

    libasslite = _load_libasslite()
    args.out.mkdir(parents=True, exist_ok=True)

    ass_path = write_ass(args.out, primary="#FFFFFF")
    ass_bytes = ass_path.read_bytes()
    renderer = _make_renderer(libasslite, ass_bytes)

    # Mid karaoke fill on first word (~1.5s) and mid second word (~2.7s).
    timestamps_ms = [1500, 2700, 6500]
    storage = (1920, 1080)
    frame = (args.frame_w, args.frame_h)
    # Non-black BG so black stroke layers still count as ink.
    bg = (16, 24, 48, 255)

    for ts in timestamps_ms:
        t0 = time.perf_counter()
        result = renderer.render(
            timestamp_ms=ts,
            frame_size=frame,
            storage_size=storage,
        )
        dt_ms = (time.perf_counter() - t0) * 1000.0
        n_layers = _layer_count(result)
        if n_layers < 1:
            print(f"FAIL: no layers at t={ts}ms (render {dt_ms:.1f}ms)")
            return 1
        rgba = compose_layers_rgba(
            args.frame_w,
            args.frame_h,
            result.layers,
            background=bg,
        )
        ink = _ink_pixels_vs_bg(rgba, args.frame_w, args.frame_h, bg)
        ppm = args.out / f"frame_{ts}ms.ppm"
        rgba_to_ppm(str(ppm), args.frame_w, args.frame_h, rgba)
        print(
            f"OK t={ts}ms layers={n_layers} ink_px={ink} "
            f"render_ms={dt_ms:.1f} wrote={ppm.name}"
        )
        if ink < 50:
            print(f"FAIL: suspiciously empty frame at t={ts}ms")
            return 1

    # Reload ASS with different primary colour; measure wall time to new frame.
    ass_recolor = write_ass(args.out, primary="#00FF88")
    t_reload0 = time.perf_counter()
    renderer2 = _make_renderer(libasslite, ass_recolor.read_bytes())
    result2 = renderer2.render(
        timestamp_ms=2700,
        frame_size=frame,
        storage_size=storage,
    )
    reload_ms = (time.perf_counter() - t_reload0) * 1000.0
    if _layer_count(result2) < 1:
        print("FAIL: reload render produced no layers")
        return 1
    rgba2 = compose_layers_rgba(
        args.frame_w, args.frame_h, result2.layers, background=bg
    )
    rgba_to_ppm(str(args.out / "frame_reload_2700ms.ppm"), args.frame_w, args.frame_h, rgba2)
    print(
        f"OK reload_ass rebuild+render_ms={reload_ms:.1f} "
        f"(API: new AssRenderer; no FFmpeg encode)"
    )
    if reload_ms > 2000:
        print(
            f"WARN: reload latency {reload_ms:.0f}ms exceeds ~2s soft target "
            "(still may be OK for humo; annotate in plan)"
        )

    print("T0.2.a PASS")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
