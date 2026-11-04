"""Tests for media duration / video-track helpers."""

import sys
import types
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

from src.core.media import get_media_duration, media_has_video_track


class TestGetMediaDuration(unittest.TestCase):
    def test_missing_path_returns_none(self):
        self.assertIsNone(get_media_duration(""))
        self.assertIsNone(get_media_duration("/no/such/file.mp4"))

    @patch("src.core.media._duration_via_pydub", return_value=None)
    @patch("src.core.media._duration_via_moviepy_audio", return_value=None)
    @patch("src.core.media._duration_via_moviepy_video", return_value=12.5)
    @patch("os.path.exists", return_value=True)
    def test_uses_video_probe_first(self, _exists, video, audio, pydub):
        self.assertEqual(get_media_duration("song.mp4"), 12.5)
        video.assert_called_once()
        audio.assert_not_called()
        pydub.assert_not_called()

    @patch("src.core.media._duration_via_pydub", return_value=3.0)
    @patch("src.core.media._duration_via_moviepy_audio", return_value=None)
    @patch("src.core.media._duration_via_moviepy_video", return_value=None)
    @patch("os.path.exists", return_value=True)
    def test_falls_back_to_pydub(self, _exists, video, audio, pydub):
        self.assertEqual(get_media_duration("song.wav"), 3.0)
        video.assert_called_once()
        audio.assert_called_once()
        pydub.assert_called_once()

    @patch("os.path.exists", return_value=True)
    def test_accepts_path_object(self, _exists):
        with patch(
            "src.core.media._duration_via_moviepy_video", return_value=1.0
        ) as video:
            self.assertEqual(get_media_duration(Path("a.mp3")), 1.0)
            video.assert_called_once_with("a.mp3")


class TestMediaHasVideoTrack(unittest.TestCase):
    def test_missing_path_returns_none(self):
        self.assertIsNone(media_has_video_track(""))
        self.assertIsNone(media_has_video_track("/no/such/file.mp4"))

    @patch("os.path.exists", return_value=True)
    def test_true_when_clip_has_video(self, _exists):
        mock_clip = MagicMock()
        mock_clip.reader.infos = {"video_found": True, "audio_found": True}
        fake_editor = types.ModuleType("moviepy.editor")
        fake_editor.VideoFileClip = MagicMock(return_value=mock_clip)
        with patch.dict(
            sys.modules,
            {"moviepy.editor": fake_editor, "moviepy": types.ModuleType("moviepy")},
        ):
            self.assertTrue(media_has_video_track("v.mp4"))
            mock_clip.close.assert_called_once()

    @patch("os.path.exists", return_value=True)
    def test_false_when_audio_only(self, _exists):
        mock_clip = MagicMock()
        mock_clip.reader.infos = {"video_found": False, "audio_found": True}
        fake_editor = types.ModuleType("moviepy.editor")
        fake_editor.VideoFileClip = MagicMock(return_value=mock_clip)
        with patch.dict(
            sys.modules,
            {"moviepy.editor": fake_editor, "moviepy": types.ModuleType("moviepy")},
        ):
            self.assertFalse(media_has_video_track("a.mp3"))


class TestMediaHasVideoTrackReal(unittest.TestCase):
    """Real MoviePy on a tiny generated file (mocks hid an API mismatch)."""

    def test_real_mp4_has_video(self):
        import shutil
        import subprocess
        import tempfile

        ffmpeg = Path(__file__).resolve().parents[1] / "ffmpeg" / "ffmpeg.exe"
        exe = str(ffmpeg) if ffmpeg.exists() else shutil.which("ffmpeg")
        if not exe:
            self.skipTest("FFmpeg not available")
        with tempfile.TemporaryDirectory() as tmp:
            video = Path(tmp, "v.mp4")
            subprocess.run(
                [exe, "-loglevel", "error", "-y", "-f", "lavfi", "-i",
                 "color=c=black:s=64x64:r=10:d=1", "-pix_fmt", "yuv420p", str(video)],
                check=True,
            )
            self.assertTrue(media_has_video_track(video))
