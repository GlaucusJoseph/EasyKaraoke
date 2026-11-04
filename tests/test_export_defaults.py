"""Export options of the last export become the defaults for any project."""

import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from PyQt6.QtWidgets import QApplication

from src.models import LyricsModel
from src.ui.dialogs.export_video_dialog import (
    AUDIO_SOURCE_MUSIC,
    AUDIO_SOURCE_ORIGINAL,
    ExportVideoDialog,
)
from src.utils.config import get_export_defaults, save_export_defaults
from src.workers.video_export_worker import EXPORT_MODE_ASS, EXPORT_MODE_VIDEO

WEB = "Web"
CUSTOM_OPTIONS = {
    "mode": EXPORT_MODE_VIDEO,
    "audio": AUDIO_SOURCE_ORIGINAL,
    "profile": "Custom",
    "size": "720p (1280x720)",
    "fps": "60 fps (HD/Web)",
    "bitrate": "Low (3000k) - Smaller file",
    "preset": "Slow (slow) - Higher quality",
    "bg_dim": "Medium (40%)",
    "bg_blur": "Light",
    "bg_flip": "Horizontal mirror",
    "bg_color": "Black and white",
    "bg_zoom": "110%",
}


class TestExportDefaults(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.media = Path(self.tmp.name, "song.mp4")
        self.media.write_bytes(b"x")
        self.lyrics = LyricsModel()
        self.lyrics.add_block("Line 1", 0.0, 2.0)
        self.project = Mock()
        self.project.is_project_open = True
        self.project.get_project_path.return_value = Path(self.tmp.name)
        self.project.get_project_name.return_value = "song"
        self.project.get_project_data.return_value = {}

    def _dialog(self, *, has_video=True, music=None):
        with patch("src.core.media.media_has_video_track", return_value=has_video):
            return ExportVideoDialog(
                lyrics_model=self.lyrics,
                project_manager=self.project,
                media_file_path=str(self.media),
                music_file_path=music,
            )

    @staticmethod
    def _options(dialog):
        return {key: combo.currentData() for key, combo in dialog._option_combos().items()}

    def test_valid_export_saves_its_options(self):
        dialog = self._dialog()
        self.assertEqual(get_export_defaults(), {})
        for key, value in CUSTOM_OPTIONS.items():
            dialog._select_key(dialog._option_combos()[key], value)
        with patch("src.ui.dialogs.export_video_dialog.VideoExportWorker"), patch(
            "src.ui.dialogs.export_video_dialog.ProgressManager"
        ):
            dialog._start_export()
        self.assertEqual(get_export_defaults(), CUSTOM_OPTIONS)

    def test_invalid_export_saves_nothing(self):
        dialog = self._dialog()
        dialog.set_output_path("")
        with patch("src.ui.dialogs.export_video_dialog.QMessageBox.warning"):
            dialog._start_export()
        self.assertEqual(get_export_defaults(), {})

    def test_next_dialog_starts_with_saved_options(self):
        save_export_defaults(CUSTOM_OPTIONS)
        self.assertEqual(self._options(self._dialog()), CUSTOM_OPTIONS)

    def test_saved_profile_is_kept_with_its_settings(self):
        save_export_defaults({**CUSTOM_OPTIONS, "profile": WEB, "size": "720p (1280x720)",
                              "fps": "30 fps (NTSC/Web)", "bitrate": "Medium (5000k) - Recommended",
                              "preset": "Fast (veryfast) - Medium quality"})
        dialog = self._dialog()
        self.assertEqual(dialog.profile_combo.currentData(), WEB)
        self.assertEqual(dialog.fps_combo.currentData(), "30 fps (NTSC/Web)")

    def test_saved_mode_sets_the_output_extension(self):
        save_export_defaults({"mode": EXPORT_MODE_ASS})
        dialog = self._dialog()
        self.assertEqual(dialog.current_export_mode(), EXPORT_MODE_ASS)
        self.assertTrue(dialog.output_path().endswith(".ass"))

    def test_saved_audio_only_mode_from_older_versions_falls_back_to_video(self):
        save_export_defaults({"mode": "audio"})
        dialog = self._dialog()
        self.assertEqual(dialog.current_export_mode(), EXPORT_MODE_VIDEO)
        self.assertTrue(dialog.output_path().endswith(".mp4"))

    def test_music_only_falls_back_when_project_has_no_music(self):
        save_export_defaults({"audio": AUDIO_SOURCE_MUSIC})
        without_music = self._dialog(music=None)
        self.assertEqual(without_music.audio_combo.currentData(), AUDIO_SOURCE_ORIGINAL)
        music = Path(self.tmp.name, "music.wav")
        music.write_bytes(b"x")
        with_music = self._dialog(music=str(music))
        self.assertEqual(with_music.audio_combo.currentData(), AUDIO_SOURCE_MUSIC)

    def test_original_fps_is_not_used_for_audio_only_media(self):
        save_export_defaults({"fps": "Original", "bitrate": "Original"})
        dialog = self._dialog(has_video=False)
        self.assertEqual(dialog.fps_combo.currentData(), "30 fps (NTSC/Web)")
        self.assertEqual(dialog.bitrate_combo.currentData(), "Medium (5000k) - Recommended")

    def test_unknown_saved_values_are_ignored(self):
        save_export_defaults({"size": "8K (made up)", "preset": "Slow (slow) - Higher quality"})
        dialog = self._dialog()
        self.assertEqual(dialog.size_combo.currentData(), "1080p (1920x1080)")
        self.assertEqual(dialog.preset_combo.currentData(), "Slow (slow) - Higher quality")


    def test_saved_background_effects_reach_the_worker(self):
        save_export_defaults(CUSTOM_OPTIONS)
        dialog = self._dialog()
        effects = dialog.current_background_effects()
        self.assertEqual(
            (effects.dim, effects.blur, effects.flip, effects.grayscale, effects.zoom),
            (0.4, 6.0, True, True, 1.1),
        )
        with patch("src.ui.dialogs.export_video_dialog.VideoExportWorker") as worker, patch(
            "src.ui.dialogs.export_video_dialog.ProgressManager"
        ):
            dialog._start_export()
        self.assertEqual(worker.call_args.kwargs["background_effects"], effects)

    def test_background_effects_default_to_none(self):
        self.assertIsNone(self._dialog().current_background_effects())

    def test_background_disabled_for_ass_mode_and_audio_only_media(self):
        save_export_defaults(CUSTOM_OPTIONS)
        dialog = self._dialog()
        self.assertTrue(dialog.background_group.isEnabled())
        dialog.mode_combo.setCurrentIndex(dialog.mode_combo.findData(EXPORT_MODE_ASS))
        self.assertFalse(dialog.background_group.isEnabled())
        self.assertIsNone(dialog.current_background_effects())
        audio_only = self._dialog(has_video=False)
        self.assertFalse(audio_only.background_group.isEnabled())
        self.assertIsNone(audio_only.current_background_effects())


class TestExportOutputName(unittest.TestCase):
    """Folder and file name are separate; the name follows the project."""

    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.project = Mock()
        self.project.is_project_open = True
        self.project.get_project_path.return_value = Path(self.tmp.name)
        self.project.get_project_name.return_value = "Hiwa Ame"
        self.project.get_project_data.return_value = {}
        patcher = patch("src.ui.dialogs.export_video_dialog.get_export_defaults", return_value={})
        patcher.start()
        self.addCleanup(patcher.stop)

    def _dialog(self, japanese: bool):
        lyrics = LyricsModel()
        lyrics.add_block("hi wa", 0.0, 2.0, alt_text="日和" if japanese else None)
        return ExportVideoDialog(lyrics_model=lyrics, project_manager=self.project)

    def test_plain_project_uses_project_name_in_output_folder(self):
        dialog = self._dialog(japanese=False)
        self.assertEqual(dialog.output_dir_edit.text(), str(Path(self.tmp.name) / "output"))
        self.assertEqual(dialog.output_name_edit.text(), "Hiwa Ame")
        self.assertEqual(dialog.output_ext_label.text(), ".mp4")

    def test_japanese_project_adds_lyrics_version_and_follows_the_combo(self):
        dialog = self._dialog(japanese=True)
        combo = dialog.lyrics_display_combo
        combo.setCurrentIndex(combo.findData("primary"))
        self.assertEqual(dialog.output_name_edit.text(), "Hiwa Ame - Romaji")
        combo.setCurrentIndex(combo.findData("furigana"))
        self.assertEqual(dialog.output_name_edit.text(), "Hiwa Ame - Furigana")

    def test_typed_name_is_kept(self):
        dialog = self._dialog(japanese=True)
        dialog.output_name_edit.setText("mine")
        dialog._on_name_edited("mine")
        combo = dialog.lyrics_display_combo
        combo.setCurrentIndex(combo.findData("alt"))
        self.assertEqual(dialog.output_path(), str(Path(self.tmp.name) / "output" / "mine.mp4"))

    def test_existing_file_gets_a_numbered_name(self):
        out = Path(self.tmp.name) / "output"
        out.mkdir()
        (out / "Hiwa Ame.mp4").write_bytes(b"x")
        dialog = self._dialog(japanese=False)
        self.assertEqual(dialog.output_name_edit.text(), "Hiwa Ame (2)")

    def test_mode_change_swaps_extension(self):
        dialog = self._dialog(japanese=False)
        dialog.mode_combo.setCurrentIndex(dialog.mode_combo.findData(EXPORT_MODE_ASS))
        self.assertTrue(dialog.output_path().endswith("Hiwa Ame.ass"))


if __name__ == "__main__":
    unittest.main()
