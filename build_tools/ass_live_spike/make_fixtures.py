"""Build sample ASS (and optional silent MP4) for the live-ASS spike."""

from __future__ import annotations

import argparse
import shutil
import subprocess
import sys
from pathlib import Path

# Allow `python -m` / direct run from repo root or this folder.
_SPIKE_DIR = Path(__file__).resolve().parent
_REPO_ROOT = _SPIKE_DIR.parents[1]
if getattr(sys, "frozen", False):
    _SPIKE_DIR = Path(sys.executable).resolve().parent
    _REPO_ROOT = _SPIKE_DIR
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

from src.core.subtitle_generator import SubtitleGenerator
from src.models import LyricsModel, WordTiming

SPIKE_DIR = _SPIKE_DIR
OUT_DIR = SPIKE_DIR / "out"


def build_karaoke_model() -> LyricsModel:
    model = LyricsModel()
    block = model.add_block("Hola mundo cruel", 1.0, 5.0)
    block.word_timings = [
        WordTiming("Hola", 1.0, 2.0),
        WordTiming("mundo", 2.0, 3.5),
        WordTiming("cruel", 3.5, 5.0),
    ]
    # Second line for seek tests past first dialogue.
    b2 = model.add_block("Segunda linea", 6.0, 8.0)
    b2.word_timings = [
        WordTiming("Segunda", 6.0, 7.0),
        WordTiming("linea", 7.0, 8.0),
    ]
    return model


def write_ass(out_dir: Path, *, primary: str = "#FFFFFF", force: bool = True) -> Path:
    out_dir.mkdir(parents=True, exist_ok=True)
    model = build_karaoke_model()
    # Mutate global style color if the model exposes it; otherwise rewrite ASS text.
    gen = SubtitleGenerator(model, out_dir)
    ok = gen.generate_ass_file(force=force)
    if not ok:
        raise RuntimeError("SubtitleGenerator failed")
    ass_path = Path(gen.get_ass_file_path())
    if primary.upper() != "#FFFFFF":
        text = ass_path.read_text(encoding="utf-8")
        # Default style uses &H00FFFFFF& (AA BB GG RR in ASS). Swap BBGG RR for a visible tint.
        # primary like #FF00FF → ASS &H00FF00FF& (AA BB GG RR) = magenta-ish.
        hex6 = primary.lstrip("#")
        if len(hex6) != 6:
            raise ValueError(f"primary must be #RRGGBB, got {primary}")
        rr, gg, bb = hex6[0:2], hex6[2:4], hex6[4:6]
        ass_primary = f"&H00{bb}{gg}{rr}&"
        # Replace first PrimaryColour in Default style line only (best-effort for spike).
        lines = []
        replaced = False
        for line in text.splitlines():
            if not replaced and line.startswith("Style: Default,"):
                parts = line.split(",")
                # ASS style: Name,Font,Size,Primary,Secondary,...
                if len(parts) > 4:
                    parts[3] = ass_primary
                    line = ",".join(parts)
                    replaced = True
            lines.append(line)
        ass_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return ass_path


def find_ffmpeg() -> str | None:
    if getattr(sys, "frozen", False):
        beside = Path(sys.executable).resolve().parent / "ffmpeg.exe"
        if beside.is_file():
            return str(beside)
    bundled = _REPO_ROOT / "ffmpeg" / "ffmpeg.exe"
    if bundled.is_file():
        return str(bundled)
    bundled_nix = _REPO_ROOT / "ffmpeg" / "ffmpeg"
    if bundled_nix.is_file():
        return str(bundled_nix)
    return shutil.which("ffmpeg")


def write_silent_mp4(out_dir: Path, duration_s: float = 10.0) -> Path | None:
    ffmpeg = find_ffmpeg()
    if not ffmpeg:
        return None
    out_dir.mkdir(parents=True, exist_ok=True)
    mp4 = out_dir / "sample_black.mp4"
    cmd = [
        ffmpeg,
        "-y",
        "-f",
        "lavfi",
        "-i",
        f"color=c=black:s=854x480:d={duration_s}",
        "-f",
        "lavfi",
        "-i",
        f"anullsrc=r=44100:cl=stereo",
        "-shortest",
        "-c:v",
        "libx264",
        "-pix_fmt",
        "yuv420p",
        "-c:a",
        "aac",
        str(mp4),
    ]
    subprocess.run(cmd, check=True, capture_output=True)
    return mp4


def main() -> int:
    parser = argparse.ArgumentParser(description="Generate ASS (+ optional MP4) for ASS live spike")
    parser.add_argument("--out", type=Path, default=OUT_DIR)
    parser.add_argument("--primary", default="#FFFFFF", help="PrimaryColour #RRGGBB override")
    parser.add_argument("--with-video", action="store_true", help="Also create silent black MP4 via FFmpeg")
    args = parser.parse_args()

    ass = write_ass(args.out, primary=args.primary)
    print(f"ASS: {ass}")
    if args.with_video:
        mp4 = write_silent_mp4(args.out)
        if mp4 is None:
            print("WARN: FFmpeg not found; skipped sample_black.mp4", file=sys.stderr)
            return 0
        print(f"MP4: {mp4}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
