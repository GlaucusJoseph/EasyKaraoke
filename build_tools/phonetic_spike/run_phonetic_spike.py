#!/usr/bin/env python3
"""Escalón 2: phonetic forced-alignment spike (opt-in, not product).

Exits 0 with SKIP when torchaudio, the candidate weights, or fixture audio
are missing. Does not write product timings.

  build_tools/phonetic_spike/.venv_spike/Scripts/python \\
    build_tools/phonetic_spike/run_phonetic_spike.py \\
    --candidate mms_fa --fixture identity_crisis_manual_words
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO_ROOT))


def main(argv: list[str] | None = None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--candidate", required=True)
    parser.add_argument("--fixture", default="identity_crisis_manual_words")
    parser.add_argument("--audio", type=Path, default=None)
    parser.add_argument("--out", type=Path, default=None)
    args = parser.parse_args(argv)

    try:
        import torchaudio
    except ImportError:
        print("SKIP: torchaudio not installed", file=sys.stderr)
        return 0

    if not hasattr(torchaudio.functional, "forced_align"):
        print("SKIP: torchaudio.functional.forced_align is unavailable", file=sys.stderr)
        return 0

    if args.audio is not None and not args.audio.is_file():
        print(f"SKIP: missing audio {args.audio}", file=sys.stderr)
        return 0

    print(
        "SKIP: escalón 2 alignment is not wired until candidate weights are "
        f"downloaded for {args.candidate!r} (see phonetic_spike/README.md)",
        file=sys.stderr,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
