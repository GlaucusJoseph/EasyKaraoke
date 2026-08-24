"""Tests for AssLiveRenderer contract + FakeAssLiveRenderer (plan 1.1)."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from src.services.ass_live_renderer import (
    AssLiveAssError,
    AssLiveMediaError,
    AssLiveRenderer,
    AssLiveShutdownError,
    FakeAssLiveRenderer,
    VideoRect,
)


class TestFakeAssLiveRenderer(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.media = self.root / "clip.mp4"
        self.ass = self.root / "subs.ass"
        self.media.write_bytes(b"fake-mp4")
        self.ass.write_text("[Script Info]\n", encoding="utf-8")
        self.r = FakeAssLiveRenderer()

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def test_fake_is_ass_live_renderer_protocol(self) -> None:
        self.assertIsInstance(self.r, AssLiveRenderer)

    def test_t1_1_a_load_ass_then_reload_increments(self) -> None:
        self.r.load_ass(self.ass)
        self.assertEqual(self.r.load_ass_count, 1)
        self.assertEqual(self.r.reload_count, 0)
        self.r.reload_ass()
        self.r.reload_ass()
        self.assertEqual(self.r.reload_count, 2)

    def test_t1_1_b_seek_play_pause_do_not_raise(self) -> None:
        self.r.load_media(self.media)
        self.r.load_ass(self.ass)
        self.r.play()
        self.assertTrue(self.r.playing)
        self.r.seek(12.5)
        self.assertAlmostEqual(self.r.position_seconds, 12.5)
        self.r.pause()
        self.assertFalse(self.r.playing)
        self.r.set_video_rect(VideoRect(10, 20, 854, 480))
        self.assertEqual(self.r.video_rect, VideoRect(10, 20, 854, 480))

    def test_set_ass_path_alias(self) -> None:
        self.r.set_ass_path(self.ass)
        self.assertEqual(self.r.ass_path, self.ass)
        self.assertEqual(self.r.load_ass_count, 1)

    def test_media_missing_raises(self) -> None:
        with self.assertRaises(AssLiveMediaError):
            self.r.load_media(self.root / "missing.mp4")

    def test_ass_missing_raises(self) -> None:
        with self.assertRaises(AssLiveAssError):
            self.r.load_ass(self.root / "missing.ass")

    def test_reload_without_load_raises(self) -> None:
        with self.assertRaises(AssLiveAssError):
            self.r.reload_ass()

    def test_shutdown_blocks_further_ops(self) -> None:
        self.r.load_ass(self.ass)
        self.r.shutdown()
        with self.assertRaises(AssLiveShutdownError):
            self.r.play()
        with self.assertRaises(AssLiveShutdownError):
            self.r.reload_ass()


if __name__ == "__main__":
    unittest.main()
