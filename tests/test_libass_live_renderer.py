"""Tests for libass AssLiveRenderer adapter + factory (plan 2.1 / 5.2)."""

from __future__ import annotations

import os
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from src.services.ass_live_renderer import (
    AssLiveAssError,
    FakeAssLiveRenderer,
    create_ass_live_renderer,
)
from src.services.libass_live_renderer import LibassAssLiveRenderer
from tests.ass_live_native import ass_live, create_or_skip_ass_live_native


class TestCreateAssLiveRendererFactory(unittest.TestCase):
    def test_t2_1_a_force_fake(self) -> None:
        handle = create_ass_live_renderer(force_fake=True)
        self.assertEqual(handle.backend, "fake")
        self.assertIsInstance(handle.renderer, FakeAssLiveRenderer)

    def test_t2_1_a_env_fake(self) -> None:
        with patch.dict(os.environ, {"EASYKARAOKE_ASS_LIVE": "fake"}):
            handle = create_ass_live_renderer()
        self.assertEqual(handle.backend, "fake")

    def test_t2_1_a_libass_when_probe_ok(self) -> None:
        with patch(
            "src.services.libass_live_renderer.probe_libasslite",
            return_value=(True, "ok"),
        ), patch(
            "src.services.libass_live_renderer.LibassAssLiveRenderer"
        ) as mock_cls:
            mock_cls.return_value = MagicMock()
            handle = create_ass_live_renderer(force_libass=True)
        self.assertEqual(handle.backend, "libass")
        mock_cls.assert_called_once()

    def test_t2_1_a_fallback_fake_when_unavailable(self) -> None:
        with patch(
            "src.services.libass_live_renderer.probe_libasslite",
            return_value=(False, "missing"),
        ), patch.dict(os.environ, {"EASYKARAOKE_ASS_LIVE": ""}, clear=False):
            # Clear override if set in environment of the agent machine.
            env = {k: v for k, v in os.environ.items() if k != "EASYKARAOKE_ASS_LIVE"}
            with patch.dict(os.environ, env, clear=True):
                handle = create_ass_live_renderer()
        self.assertEqual(handle.backend, "fake")


class TestLibassAssLiveRendererMock(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.ass = self.root / "subs.ass"
        self.ass.write_text("[Script Info]\nTitle: t\n", encoding="utf-8")
        self.media = self.root / "a.mp4"
        self.media.write_bytes(b"x")

        self.mock_lib = MagicMock()
        self.native = MagicMock()
        self.mock_lib.AssRenderer.return_value = self.native
        self.native.render.return_value = SimpleNamespace(layers=[])
        self.r = LibassAssLiveRenderer(libasslite_module=self.mock_lib)

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def test_t2_1_b_reload_ass_swaps_document_in_place(self) -> None:
        """Reload keeps the libass library/fonts: set_document, no rebuild."""
        self.r.load_ass(self.ass)
        self.assertEqual(self.mock_lib.AssRenderer.call_count, 1)
        self.r.reload_ass()
        self.r.load_ass(self.ass)
        self.assertEqual(self.r.reload_count, 1)
        self.assertEqual(self.mock_lib.AssRenderer.call_count, 1)
        self.assertEqual(self.native.set_document.call_count, 2)
        self.assertIs(self.r._native, self.native)

    def test_t2_1_b_reload_rebuilds_when_set_document_fails(self) -> None:
        self.r.load_ass(self.ass)
        self.native.set_document.side_effect = RuntimeError("bad doc")
        self.r.reload_ass()
        self.assertEqual(self.mock_lib.AssRenderer.call_count, 2)
        self.native.close.assert_called_once()

    def test_t2_1_b_reload_failure_clears_native(self) -> None:
        self.r.load_ass(self.ass)
        self.native.set_document.side_effect = RuntimeError("bad doc")
        self.mock_lib.AssRenderer.side_effect = RuntimeError("boom")
        with self.assertRaises(AssLiveAssError):
            self.r.reload_ass()
        self.assertIsNone(self.r._native)

    def test_render_frame_calls_native_at_seek(self) -> None:
        self.r.load_ass(self.ass)
        self.r.seek(1.5)
        buf = self.r.render_frame_rgba(64, 36)
        self.assertEqual(len(buf), 64 * 36 * 4)
        self.native.render.assert_called()
        kwargs = self.native.render.call_args.kwargs
        self.assertEqual(kwargs["timestamp_ms"], 1500)
        self.assertEqual(kwargs["frame_size"], (64, 36))
        self.assertEqual(kwargs["storage_size"], (1920, 1080))

    def test_t4_2_storage_is_playres_not_widget(self) -> None:
        """libass scales PlayRes→frame; frame is letterbox size, storage is PlayRes."""
        from src.utils.ass_playres import ASS_PLAYRES_SIZE

        self.r.load_ass(self.ass)
        self.r.render_frame_rgba(1280, 720)
        kwargs = self.native.render.call_args.kwargs
        self.assertEqual(kwargs["storage_size"], ASS_PLAYRES_SIZE)
        self.assertEqual(kwargs["frame_size"], (1280, 720))
        self.assertNotEqual(kwargs["frame_size"], kwargs["storage_size"])



@ass_live
class TestLibassIntegrationOptional(unittest.TestCase):
    """T2.1.c — real libasslite when installed; skip otherwise (plan 5.2)."""

    def test_t2_1_c_integration_render_if_available(self) -> None:
        from src.core.subtitle_generator import SubtitleGenerator
        from src.models import LyricsModel, WordTiming

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            model = LyricsModel()
            block = model.add_block("Hola", 1.0, 2.0)
            block.word_timings = [WordTiming("Hola", 1.0, 2.0)]
            gen = SubtitleGenerator(model, root)
            self.assertTrue(gen.generate_ass_file(force=True))
            ass = Path(gen.get_ass_file_path())

            handle = create_or_skip_ass_live_native()
            self.assertEqual(handle.backend, "libass")
            r = handle.renderer
            r.load_ass(ass)
            r.seek(1.5)
            buf = r.render_frame_rgba(320, 180, background=(16, 24, 48, 255))
            self.assertEqual(len(buf), 320 * 180 * 4)
            # Expect some non-background ink.
            ink = sum(
                1
                for i in range(0, len(buf), 4)
                if buf[i : i + 4] != bytes((16, 24, 48, 255))
            )
            self.assertGreater(ink, 20)
            r.shutdown()


if __name__ == "__main__":
    unittest.main()
