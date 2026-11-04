"""Media added to a project is copied into <project>/media/."""

from pathlib import Path

import pytest

from src.core import project_media
from src.core.project_media import (
    MEDIA_DIR,
    MediaImportCancelled,
    MediaImportError,
    import_media,
    plan_destination,
    to_project_relative,
)


@pytest.fixture
def dirs(tmp_path):
    outside = tmp_path / "downloads"
    outside.mkdir()
    project = tmp_path / "project"
    project.mkdir()
    return outside, project


def _write(path: Path, data: bytes) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)
    return path


def test_copies_outside_files_into_media(dirs):
    outside, project = dirs
    video = _write(outside / "song.mp4", b"video" * 1000)
    vocals = _write(outside / "vocals.wav", b"voice" * 500)

    result = import_media({"mix": str(video), "vocals": str(vocals), "music": None}, project)

    assert Path(result["mix"]) == project / MEDIA_DIR / "song.mp4"
    assert Path(result["vocals"]) == project / MEDIA_DIR / "vocals.wav"
    assert result["music"] is None
    assert Path(result["mix"]).read_bytes() == video.read_bytes()
    assert video.exists()  # original untouched
    assert not list((project / MEDIA_DIR).glob("*.part"))


def test_file_already_in_project_is_not_copied(dirs):
    _, project = dirs
    inside = _write(project / "clips" / "song.mp4", b"abc")

    result = import_media({"mix": str(inside)}, project)

    assert Path(result["mix"]) == inside
    assert not (project / MEDIA_DIR).exists()


def test_same_name_different_file_gets_unique_name(dirs):
    outside, project = dirs
    _write(project / MEDIA_DIR / "song.mp4", b"old video")
    new = _write(outside / "song.mp4", b"another video")

    result = import_media({"mix": str(new)}, project)

    assert Path(result["mix"]).name == "song (2).mp4"
    assert (project / MEDIA_DIR / "song.mp4").read_bytes() == b"old video"


def test_earlier_copy_of_same_file_is_reused(dirs):
    outside, project = dirs
    video = _write(outside / "song.mp4", b"same" * 10)
    first = import_media({"mix": str(video)}, project)
    second = import_media({"mix": str(video)}, project)

    assert first == second
    assert len(list((project / MEDIA_DIR).iterdir())) == 1


def test_two_files_with_same_name_in_one_import(dirs):
    outside, project = dirs
    a = _write(outside / "a" / "track.wav", b"first")
    b = _write(outside / "b" / "track.wav", b"second")

    result = import_media({"vocals": str(a), "music": str(b)}, project)

    assert Path(result["vocals"]).read_bytes() == b"first"
    assert Path(result["music"]).read_bytes() == b"second"
    assert result["vocals"] != result["music"]


def test_cancel_leaves_no_files(dirs, monkeypatch):
    outside, project = dirs
    monkeypatch.setattr(project_media, "_CHUNK", 4)
    a = _write(outside / "a.wav", b"x" * 40)
    b = _write(outside / "b.wav", b"y" * 40)
    calls = {"n": 0}

    def cancelled():
        calls["n"] += 1
        return calls["n"] > 15  # a.wav finishes, b.wav is stopped midway

    with pytest.raises(MediaImportCancelled):
        import_media({"vocals": str(a), "music": str(b)}, project, cancelled=cancelled)

    assert list((project / MEDIA_DIR).iterdir()) == []


def test_progress_reaches_total(dirs, monkeypatch):
    outside, project = dirs
    monkeypatch.setattr(project_media, "_CHUNK", 8)
    video = _write(outside / "v.mp4", b"z" * 100)
    seen = []

    import_media({"mix": str(video)}, project, progress=lambda d, t: seen.append((d, t)))

    assert seen[-1] == (100, 100)


def test_missing_source_raises(dirs):
    outside, project = dirs
    with pytest.raises(MediaImportError):
        import_media({"mix": str(outside / "nope.mp4")}, project)


def test_not_enough_space(dirs, monkeypatch):
    outside, project = dirs
    video = _write(outside / "v.mp4", b"z" * 10)

    class _Usage:
        free = 1

    monkeypatch.setattr(project_media.shutil, "disk_usage", lambda _p: _Usage())
    with pytest.raises(MediaImportError, match="disk space"):
        import_media({"mix": str(video)}, project)
    assert not (project / MEDIA_DIR).exists()


def test_plan_destination_reserved(dirs):
    outside, project = dirs
    src = _write(outside / "x.wav", b"1")
    dest, needs_copy = plan_destination(src, project, reserved=[project / MEDIA_DIR / "x.wav"])
    assert dest.name == "x (2).wav" and needs_copy


def test_to_project_relative(dirs):
    outside, project = dirs
    assert to_project_relative(str(project / MEDIA_DIR / "a.mp4"), project) == str(
        Path(MEDIA_DIR) / "a.mp4"
    )
    assert to_project_relative(str(outside / "a.mp4"), project) == str(outside / "a.mp4")
    assert to_project_relative(None, project) is None
