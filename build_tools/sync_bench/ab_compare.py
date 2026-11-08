"""A/B regression check: same benchmark harness, app code (``src``) from a commit.

Proves a change does not move Auto-Sync output (e.g. Japanese must not regress)::

    git worktree add --detach ../ek_before <old-commit>
    venv/Scripts/python -m build_tools.sync_bench.ab_compare run ../ek_before ab/before hybrid
    venv/Scripts/python -m build_tools.sync_bench.ab_compare run .           ab/after  hybrid
    venv/Scripts/python -m build_tools.sync_bench.ab_compare diff ab/before ab/after
    git worktree remove --force ../ek_before

``run`` imports ``src`` from ``<src_root>`` before anything else, so every
later ``src.*`` import resolves there, while the harness comes from this repo.
Extra args after the engines are passed to ``run`` (e.g. ``--corpus jamendo``).
``diff`` compares every word prediction (start, end, dubious) of both folders.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]


def run(src_root: str, results_dir: str, args: list[str]) -> int:
    sys.path.insert(0, str(Path(src_root).resolve()))
    import src  # noqa: F401  (pins the package to src_root)

    loaded_from = Path(src.__file__).resolve().parent.parent
    if loaded_from != Path(src_root).resolve():
        raise SystemExit(f"src imported from {loaded_from}, expected {src_root}")
    sys.path.insert(0, str(REPO))
    from build_tools.sync_bench import run as bench

    bench.RESULTS_DIR = Path(results_dir).resolve()
    print("src from:", loaded_from, flush=True)
    engines = [a for a in args if not a.startswith("--")]
    rest = args[len(engines):]
    sys.argv = ["run", "--engines", *engines, *rest]
    return bench.main()


def diff(before: str, after: str) -> int:
    compared = different = missing = 0
    worst = 0.0
    for left in sorted(Path(before).glob("*/*.json")):
        right = Path(after) / left.parent.name / left.name
        if not right.exists():
            missing += 1
            continue
        a = json.loads(left.read_text(encoding="utf-8"))
        b = json.loads(right.read_text(encoding="utf-8"))
        for p, q in zip(a["pairs"], b["pairs"]):
            compared += 1
            if any(p[k] != q[k] for k in ("pred_start", "pred_end", "dubious")):
                different += 1
                if p["pred_start"] is not None and q["pred_start"] is not None:
                    worst = max(worst, abs(p["pred_start"] - q["pred_start"]))
    print(
        f"compared {compared} word predictions: {different} different "
        f"(max onset delta {worst * 1000:.1f} ms), {missing} result files missing"
    )
    return 1 if different or missing else 0


if __name__ == "__main__":
    command, *rest = sys.argv[1:] or ["help"]
    if command == "run" and len(rest) >= 3:
        raise SystemExit(run(rest[0], rest[1], rest[2:]))
    if command == "diff" and len(rest) == 2:
        raise SystemExit(diff(*rest))
    print(__doc__)
    raise SystemExit(2)
