"""Child processes must not flash console windows in the GUI build."""

import subprocess
import sys
import unittest

from src.utils import hidden_console


class ApplyNoWindowTests(unittest.TestCase):
    def test_adds_flag_when_missing(self):
        kwargs = hidden_console.apply_no_window({})
        self.assertEqual(kwargs["creationflags"], hidden_console.CREATE_NO_WINDOW)

    def test_keeps_existing_flags(self):
        kwargs = hidden_console.apply_no_window({"creationflags": 0x200})
        self.assertEqual(
            kwargs["creationflags"], 0x200 | hidden_console.CREATE_NO_WINDOW
        )

    def test_respects_explicit_console_request(self):
        new_console = getattr(subprocess, "CREATE_NEW_CONSOLE", 0x10)
        kwargs = hidden_console.apply_no_window({"creationflags": new_console})
        self.assertEqual(kwargs["creationflags"], new_console)


@unittest.skipUnless(sys.platform == "win32", "Windows only")
class InstallTests(unittest.TestCase):
    def test_patched_popen_still_captures_output(self):
        original = subprocess.Popen.__init__
        try:
            self.assertTrue(hidden_console.install(force=True))
            out = subprocess.run(
                [sys.executable, "-c", "print('ok')"],
                capture_output=True,
                text=True,
                check=True,
            ).stdout
            self.assertEqual(out.strip(), "ok")
        finally:
            subprocess.Popen.__init__ = original
            hidden_console._installed = False

    def test_patched_popen_passes_no_window_flag(self):
        """The patch itself must reach Popen (output alone passes unpatched)."""
        original = subprocess.Popen.__init__
        seen = []

        def recording_init(self, *args, **kwargs):
            seen.append(kwargs.get("creationflags", 0))
            original(self, *args, **kwargs)

        subprocess.Popen.__init__ = recording_init
        try:
            self.assertTrue(hidden_console.install(force=True))
            subprocess.run([sys.executable, "-c", "pass"], check=True)
            subprocess.run(
                [sys.executable, "-c", "pass"],
                check=True,
                creationflags=subprocess.DETACHED_PROCESS,
            )
        finally:
            subprocess.Popen.__init__ = original
            hidden_console._installed = False

        self.assertEqual(len(seen), 2)
        self.assertTrue(seen[0] & hidden_console.CREATE_NO_WINDOW)
        self.assertFalse(seen[1] & hidden_console.CREATE_NO_WINDOW)


if __name__ == "__main__":
    unittest.main()
