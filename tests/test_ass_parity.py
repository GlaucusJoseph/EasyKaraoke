"""T5.1 — ASS content parity: live preview ↔ preview burn ↔ export."""

from __future__ import annotations

import hashlib
import tempfile
import unittest
from pathlib import Path

from src.core.video_generator import VideoGenerator
from src.models import LyricsModel, WordTiming
from src.services.preview import prepare_preview_job
from src.services.subtitles import (
    ensure_project_ass,
    generate_ass_file,
    subtitle_settings_from_project,
)
from src.utils.ass_playres import ASS_PLAYRES_SIZE


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _sample_model() -> LyricsModel:
    model = LyricsModel()
    block = model.add_block("Hola karaoke", 1.0, 3.0)
    block.word_timings = [
        WordTiming("Hola", 1.0, 2.0),
        WordTiming("karaoke", 2.0, 3.0),
    ]
    model.global_styles = {
        "text_color": "#FFFFFF",
        "font_family": "Arial",
        "font_size": 48,
        "position": "bottom",
        "effects": {},
    }
    return model


class TestAssParityLiveExport(unittest.TestCase):
    """Export may change video resolution; ASS timings/styles must match live."""

    def setUp(self) -> None:
        self._tmpdir = tempfile.TemporaryDirectory()
        self.project_dir = Path(self._tmpdir.name)
        self.model = _sample_model()
        self.project_data = {
            "subtitle_settings": {
                "advance_subtitles": True,
                "uppercase_subtitles": True,
            }
        }

    def tearDown(self) -> None:
        self._tmpdir.cleanup()

    def test_t5_1_a_live_and_export_paths_same_hash(self) -> None:
        """ensure_project_ass (live) == generate_ass_file with same settings (export)."""
        live = ensure_project_ass(
            self.model, self.project_dir, self.project_data, force=True
        )
        self.assertIsNotNone(live)
        assert live is not None
        live_hash = _sha256(live)

        settings = subtitle_settings_from_project(self.project_data)
        export_dir = self.project_dir / "export_side"
        export_dir.mkdir()
        export_path = generate_ass_file(
            self.model,
            export_dir,
            timing_offset_seconds=settings["timing_offset_seconds"],
            uppercase=settings["uppercase_subtitles"],
            force=True,
            fill_lead_seconds=settings["fill_lead_seconds"],
        )
        self.assertIsNotNone(export_path)
        assert export_path is not None
        self.assertEqual(live_hash, _sha256(export_path))

    def test_t5_1_a_preview_job_reuses_live_ass_bytes(self) -> None:
        live = ensure_project_ass(
            self.model, self.project_dir, self.project_data, force=True
        )
        assert live is not None
        live_hash = _sha256(live)

        media = self.project_dir / "media.mp4"
        media.write_bytes(b"fake")
        job = prepare_preview_job(
            self.model,
            str(media),
            self.project_dir,
            self.project_data,
            force_ass=True,
        )
        self.assertIsNotNone(job)
        assert job is not None
        self.assertEqual(Path(job.ass_file_path).resolve(), live.resolve())
        self.assertEqual(live_hash, _sha256(Path(job.ass_file_path)))

    def test_t5_1_a_default_settings_also_match(self) -> None:
        live = ensure_project_ass(self.model, self.project_dir, {}, force=True)
        assert live is not None
        settings = subtitle_settings_from_project({})
        other = self.project_dir / "other"
        other.mkdir()
        export_path = generate_ass_file(
            self.model,
            other,
            timing_offset_seconds=settings["timing_offset_seconds"],
            uppercase=settings["uppercase_subtitles"],
            force=True,
            fill_lead_seconds=settings["fill_lead_seconds"],
        )
        assert export_path is not None
        self.assertEqual(_sha256(live), _sha256(export_path))

    def test_t5_1_ffmpeg_ass_filter_uses_playres(self) -> None:
        gen = VideoGenerator(self.model)
        filt = gen._ass_vf_filter(str(self.project_dir / "subs.ass"))
        self.assertIn(
            f"original_size={ASS_PLAYRES_SIZE[0]}x{ASS_PLAYRES_SIZE[1]}",
            filt,
        )


if __name__ == "__main__":
    unittest.main()
