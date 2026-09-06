"""Import-time purity: listed modules must not pull torch or align backends."""

from __future__ import annotations

import os
import subprocess
import sys
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
BLOCKED_IMPORTS = ("torch", "torchaudio", "whisperx", "transformers")

# Modules this cycle marks as pure. Later phases append to this list; they
# must not import heavy deps at module level (or transitively at import time).
PURE_MODULES = (
    "src.core.alignment.base",
    "src.core.alignment.tokens",
    "src.core.alignment.cuts",
    "src.core.alignment.units",
    "src.core.alignment.model_registry",
    "src.core.alignment.romanize",
    "src.core.alignment.factory",
    "src.core.alignment.vocal_activity",
    "src.core.alignment.script_detect",
    "src.core.alignment.g2p",
    "src.core.stems",
)


class TestModuleBoundaries(unittest.TestCase):
    def test_pure_modules_do_not_import_torch(self):
        env = os.environ.copy()
        env["PYTHONPATH"] = os.pathsep.join(
            [str(REPO_ROOT), env.get("PYTHONPATH", "")]
        )
        for module_name in PURE_MODULES:
            script = (
                "import sys\n"
                f"import {module_name}\n"
                "blocked = [name for name in "
                f"{BLOCKED_IMPORTS!r} if name in sys.modules]\n"
                "raise SystemExit('blocked:' + ','.join(blocked) if blocked else 0)\n"
            )
            result = subprocess.run(
                [sys.executable, "-c", script],
                cwd=str(REPO_ROOT),
                env=env,
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(
                result.returncode,
                0,
                f"{module_name} imported blocked libs: {result.stdout}{result.stderr}",
            )


if __name__ == "__main__":
    unittest.main()
