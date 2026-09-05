"""Tests for first-class stems modeling, validation, and mix-clock resolution."""

from __future__ import annotations

import os
import subprocess
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

from src.core.stems import (
    DEFAULT_VOCALS_DURATION_TOLERANCE_S,
    DEFAULT_VOCALS_OFFSET_MAX_S,
    DEFAULT_VOCALS_OFFSET_MIN_CONFIDENCE,
    AutoSyncError,
    StemRole,
    StemSet,
    StemValidationResult,
    SyncAudioChoice,
    resolve_stems_for_alignment,
    validate_stem_against_mix,
)
from src.models.lyrics import LyricsModel

REPO_ROOT = Path(__file__).resolve().parents[1]


class TestStemPurity(unittest.TestCase):
    """Ring A: stems module must be pure python without torch/whisperx dependencies."""

    def test_stems_module_is_pure(self):
        env = os.environ.copy()
        env["PYTHONPATH"] = os.pathsep.join([str(REPO_ROOT), env.get("PYTHONPATH", "")])
        blocked = ("torch", "torchaudio", "whisperx", "transformers")
        script = (
            "import sys\n"
            "import src.core.stems\n"
            f"blocked = [m for m in {blocked!r} if m in sys.modules]\n"
            "raise SystemExit('blocked:' + ','.join(blocked) if blocked else 0)\n"
        )
        res = subprocess.run(
            [sys.executable, "-c", script],
            cwd=str(REPO_ROOT),
            env=env,
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(res.returncode, 0, f"src.core.stems pulled blocked deps: {res.stdout}{res.stderr}")


class TestStemSetModel(unittest.TestCase):
    """StemSet dataclass accessors and dictionary serialization."""

    def test_stem_set_accessors(self):
        stems = StemSet(mix="mix.wav", vocals="vocals.wav", music="music.wav")
        self.assertEqual(stems.get(StemRole.MIX), "mix.wav")
        self.assertEqual(stems.get(StemRole.VOCALS), "vocals.wav")
        self.assertEqual(stems.get(StemRole.MUSIC), "music.wav")
        self.assertEqual(stems.get("mix"), "mix.wav")
        self.assertEqual(stems.get("vocals"), "vocals.wav")
        self.assertEqual(stems.get("music"), "music.wav")
        self.assertIsNone(stems.get("unknown"))

    def test_stem_set_dict_roundtrip(self):
        original = StemSet(mix="a.mp3", vocals="v.wav", music=None)
        as_dict = original.to_dict()
        self.assertEqual(as_dict, {"mix": "a.mp3", "vocals": "v.wav", "music": None})
        rebuilt = StemSet.from_dict(as_dict)
        self.assertEqual(rebuilt.mix, "a.mp3")
        self.assertEqual(rebuilt.vocals, "v.wav")
        self.assertIsNone(rebuilt.music)


class TestStemValidation(unittest.TestCase):
    """Direct validation of a stem against mix clock."""

    def test_validate_stem_against_mix_success(self):
        result = validate_stem_against_mix(
            mix_path="mix.wav",
            stem_path="vocals.wav",
            role=StemRole.VOCALS,
            duration_fn=lambda p: 10.0,
            load_audio_fn=lambda p: [0.0],
            offset_estimator_fn=lambda m, s, sr: (0.1, 0.95),
            isfile_fn=lambda p: True,
        )
        self.assertIsInstance(result, StemValidationResult)
        self.assertTrue(result.is_valid)
        self.assertEqual(result.role, StemRole.VOCALS)
        self.assertEqual(result.offset_s, 0.1)
        self.assertEqual(result.confidence, 0.95)
        self.assertEqual(result.duration_s, 10.0)
        self.assertEqual(result.mix_duration_s, 10.0)
        self.assertIsNone(result.reject_reason)


class TestStemSelectionMatrix(unittest.TestCase):
    """Deterministic selection matrix across stem combinations and failure modes."""

    def _mock_helpers(
        self,
        *,
        files_existing: set[str],
        durations: dict[str, float | None],
        offsets: dict[str, tuple[float | None, float]],
    ):
        def isfile(path: str) -> bool:
            return path in files_existing

        def get_duration(path: str) -> float | None:
            return durations.get(path)

        def estimate_offset(mix_audio, stem_audio, sr):
            return offsets.get("offset", (0.0, 1.0))

        def load_audio(path: str):
            return [0.0]

        return isfile, get_duration, estimate_offset, load_audio

    def test_selection_matrix_is_deterministic(self):
        cases = [
            # 1. Solo mezcla
            {
                "name": "only_mix",
                "stems": StemSet(mix="mix.wav"),
                "existing": {"mix.wav"},
                "durations": {"mix.wav": 10.0},
                "offset": (0.0, 1.0),
                "expected_path": "mix.wav",
                "expected_source": "main",
                "expected_role": "mix",
                "expected_coherent": None,
                "expected_reject": None,
                "expected_offset_applied": False,
            },
            # 2. Mezcla + voz válida
            {
                "name": "mix_and_valid_vocals",
                "stems": StemSet(mix="mix.wav", vocals="vocals.wav"),
                "existing": {"mix.wav", "vocals.wav"},
                "durations": {"mix.wav": 10.0, "vocals.wav": 10.0},
                "offset": (0.5, 0.9),
                "expected_path": "vocals.wav",
                "expected_source": "vocals",
                "expected_role": "vocals",
                "expected_coherent": True,
                "expected_reject": None,
                "expected_offset_applied": True,
            },
            # 3. Mezcla + voz con probe de duración fallido
            {
                "name": "duration_probe_failed",
                "stems": StemSet(mix="mix.wav", vocals="vocals.wav"),
                "existing": {"mix.wav", "vocals.wav"},
                "durations": {"mix.wav": 10.0, "vocals.wav": None},
                "offset": (0.0, 1.0),
                "expected_path": "mix.wav",
                "expected_source": "main",
                "expected_role": "mix",
                "expected_coherent": False,
                "expected_reject": "duration_probe_failed",
                "expected_offset_applied": False,
            },
            # 4. Mezcla + voz con duración desfasada (> tol 1.0s)
            {
                "name": "duration_mismatch",
                "stems": StemSet(mix="mix.wav", vocals="vocals.wav"),
                "existing": {"mix.wav", "vocals.wav"},
                "durations": {"mix.wav": 10.0, "vocals.wav": 13.0},
                "offset": (0.0, 1.0),
                "expected_path": "mix.wav",
                "expected_source": "main",
                "expected_role": "mix",
                "expected_coherent": False,
                "expected_reject": "duration_mismatch",
                "expected_offset_applied": False,
            },
            # 5. Mezcla + voz con offset poco confiable (conf < 0.25)
            {
                "name": "offset_unreliable",
                "stems": StemSet(mix="mix.wav", vocals="vocals.wav"),
                "existing": {"mix.wav", "vocals.wav"},
                "durations": {"mix.wav": 10.0, "vocals.wav": 10.0},
                "offset": (0.5, 0.15),
                "expected_path": "mix.wav",
                "expected_source": "main",
                "expected_role": "mix",
                "expected_coherent": False,
                "expected_reject": "offset_unreliable",
                "expected_offset_applied": False,
            },
            # 6. Mezcla + voz con offset fuera de rango (> 15.0s)
            {
                "name": "offset_out_of_range",
                "stems": StemSet(mix="mix.wav", vocals="vocals.wav"),
                "existing": {"mix.wav", "vocals.wav"},
                "durations": {"mix.wav": 30.0, "vocals.wav": 30.0},
                "offset": (18.0, 0.85),
                "expected_path": "mix.wav",
                "expected_source": "main",
                "expected_role": "mix",
                "expected_coherent": False,
                "expected_reject": "offset_out_of_range",
                "expected_offset_applied": False,
            },
            # 7. Mezcla + música (sin voz): música no se usa, usa mezcla
            {
                "name": "mix_and_music",
                "stems": StemSet(mix="mix.wav", music="music.wav"),
                "existing": {"mix.wav", "music.wav"},
                "durations": {"mix.wav": 10.0, "music.wav": 10.0},
                "offset": (0.0, 1.0),
                "expected_path": "mix.wav",
                "expected_source": "main",
                "expected_role": "mix",
                "expected_coherent": None,
                "expected_reject": None,
                "expected_offset_applied": False,
            },
            # 8. Mezcla + voz válida + música: música no interfiere, usa voz
            {
                "name": "mix_vocals_and_music",
                "stems": StemSet(mix="mix.wav", vocals="vocals.wav", music="music.wav"),
                "existing": {"mix.wav", "vocals.wav", "music.wav"},
                "durations": {"mix.wav": 10.0, "vocals.wav": 10.0, "music.wav": 10.0},
                "offset": (0.2, 0.95),
                "expected_path": "vocals.wav",
                "expected_source": "vocals",
                "expected_role": "vocals",
                "expected_coherent": True,
                "expected_reject": None,
                "expected_offset_applied": True,
            },
            # 9. Solo voz (sin mezcla): usa voz
            {
                "name": "only_vocals",
                "stems": StemSet(vocals="vocals.wav"),
                "existing": {"vocals.wav"},
                "durations": {"vocals.wav": 10.0},
                "offset": (0.0, 1.0),
                "expected_path": "vocals.wav",
                "expected_source": "vocals",
                "expected_role": "vocals",
                "expected_coherent": None,
                "expected_reject": None,
                "expected_offset_applied": False,
            },
        ]

        for case in cases:
            with self.subTest(case=case["name"]):
                isfile, dur_fn, off_fn, load_fn = self._mock_helpers(
                    files_existing=case["existing"],
                    durations=case["durations"],
                    offsets={"offset": case["offset"]},
                )
                choice = resolve_stems_for_alignment(
                    case["stems"],
                    duration_fn=dur_fn,
                    load_audio_fn=load_fn,
                    offset_estimator_fn=off_fn,
                    isfile_fn=isfile,
                )
                self.assertEqual(choice.path, case["expected_path"])
                self.assertEqual(choice.audio_source, case["expected_source"])
                self.assertEqual(choice.stem_role_used, case["expected_role"])
                self.assertEqual(choice.vocals_coherent, case["expected_coherent"])
                self.assertEqual(choice.reject_reason, case["expected_reject"])
                self.assertEqual(choice.vocals_offset_applied, case["expected_offset_applied"])

    def test_music_stem_never_selected_for_alignment(self):
        """Invariant: music stem can NEVER be the alignment audio source."""
        # Only music available -> must raise AutoSyncError
        isfile = lambda p: p == "music.wav"  # noqa: E731
        dur_fn = lambda p: 10.0  # noqa: E731

        with self.assertRaises(AutoSyncError):
            resolve_stems_for_alignment(
                StemSet(music="music.wav"),
                duration_fn=dur_fn,
                isfile_fn=isfile,
            )

        # Mix + music -> stem_role_used MUST be 'mix', never 'music'
        choice = resolve_stems_for_alignment(
            StemSet(mix="mix.wav", music="music.wav"),
            duration_fn=dur_fn,
            isfile_fn=lambda p: True,
        )
        self.assertNotEqual(choice.stem_role_used, "music")
        self.assertEqual(choice.stem_role_used, "mix")
        self.assertEqual(choice.path, "mix.wav")

    def test_report_exposes_stem_role_and_reject_reason(self):
        choice = SyncAudioChoice(
            path="mix.wav",
            audio_source="main",
            stem_role_used="mix",
            vocals_coherent=False,
            reject_reason="duration_mismatch",
            mix_duration_s=10.0,
            vocals_duration_s=12.5,
        )
        rep = choice.to_report()
        self.assertEqual(rep["stem_role_used"], "mix")
        self.assertEqual(rep["vocals_reject_reason"], "duration_mismatch")
        self.assertFalse(rep["vocals_coherent"])
        self.assertEqual(rep["mix_duration_s"], 10.0)
        self.assertEqual(rep["vocals_duration_s"], 12.5)


class TestVocalsOffsetClockRemapping(unittest.TestCase):
    """End-to-end integration: vocals offset remapping shifts timings to mix clock."""

    @patch("src.core.auto_sync._estimate_speech_intervals", return_value=[])
    @patch("src.core.auto_sync._run_whisperx_align")
    @patch("src.core.auto_sync.get_media_duration", return_value=10.0)
    def test_vocals_offset_remapped_to_mix_clock(self, _dur, run_align, _speech):
        from src.core.auto_sync import sync_lyrics_to_audio

        model = LyricsModel()
        block = model.add_block("Vocals Timing Test", 0.0, 0.0)
        run_align.return_value = {
            "segments": [
                {
                    "_block_id": block.id,
                    "words": [{"word": "Vocals", "start": 3.0, "end": 4.0}],
                }
            ]
        }

        # Offset = 1.0s delay in vocals stem; should be shifted by -1.0s to 2.0s - 3.0s
        audio_meta = {
            "stem_role_used": "vocals",
            "vocals_offset_applied": True,
            "vocals_offset_estimated_s": 1.0,
            "vocals_coherent": True,
        }

        with patch("src.core.auto_sync.os.path.isfile", return_value=True):
            report = sync_lyrics_to_audio(
                lyrics_model=model,
                audio_path="vocals.wav",
                audio_source="vocals",
                audio_meta=audio_meta,
            )

        updated_block = model.get_block(block.id)
        self.assertAlmostEqual(updated_block.start_time, 2.0)
        self.assertAlmostEqual(updated_block.end_time, 3.0)
        self.assertEqual(report.get("stem_role_used"), "vocals")


if __name__ == "__main__":
    unittest.main()
