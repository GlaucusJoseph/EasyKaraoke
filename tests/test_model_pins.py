"""Pinned model revisions, local backup override and the update notice."""

from src.core import model_updates
from src.core.alignment import model_source
from src.core.alignment.model_registry import MODELS, pinned_repos, pinned_revision


def test_karaoke_models_are_pinned_to_a_commit():
    pins = pinned_repos()
    for repo in (
        "NextFire/mms-300m-ForcedAligner-karaoke-ja-Latn",
        "sakasegawa/japanese-wav2vec2-large-hiragana-ctc",
        "reazon-research/japanese-wav2vec2-large",
        "mrfakename/w2v-bert-2.0-music-lyrics-ctc",
    ):
        assert len(pins[repo]) == 40
    assert pinned_revision("someone/unpinned") is None
    assert MODELS["w2vbert_music_lyrics"].commercial_ok


def test_prefetch_script_uses_the_same_pins():
    from pathlib import Path

    text = (Path(__file__).resolve().parents[1] / "build_tools" / "installer" / "prefetch_models.py").read_text(
        encoding="utf-8"
    )
    for revision in pinned_repos().values():
        assert revision in text


def test_pretrained_args_pins_revision_or_uses_restored_backup(tmp_path, monkeypatch):
    repo = "mrfakename/w2v-bert-2.0-music-lyrics-ctc"
    monkeypatch.delenv(model_source.MODEL_DIR_ENV, raising=False)
    assert model_source.pretrained_args(repo) == (repo, {"revision": pinned_revision(repo)})
    folder = tmp_path / "mrfakename--w2v-bert-2.0-music-lyrics-ctc"
    folder.mkdir()
    monkeypatch.setenv(model_source.MODEL_DIR_ENV, str(tmp_path))
    # Incomplete restore is ignored.
    assert model_source.pretrained_args(repo)[0] == repo
    (folder / ".complete").write_text("x")
    assert model_source.pretrained_args(repo) == (str(folder), {})


def test_update_check_reports_updates_missing_and_offline(caplog):
    pins = pinned_repos()
    updated, missing, offline = sorted(pins)[:3]

    class NotFound(Exception):
        pass

    NotFound.__name__ = "RepositoryNotFoundError"

    def fetch(repo):
        if repo == updated:
            return "f" * 40
        if repo == missing:
            raise NotFound(repo)
        if repo == offline:
            raise OSError("no network")
        return pins[repo]

    with caplog.at_level("WARNING", logger=model_updates.__name__):
        results = model_updates.check_model_updates(fetch)
    assert results[updated][0] == model_updates.STATUS_UPDATED
    assert results[missing][0] == model_updates.STATUS_MISSING
    assert results[offline][0] == model_updates.STATUS_UNKNOWN
    others = set(pins) - {updated, missing, offline}
    assert all(results[r][0] == model_updates.STATUS_CURRENT for r in others)
    text = caplog.text
    assert updated in text and missing in text and offline not in text
