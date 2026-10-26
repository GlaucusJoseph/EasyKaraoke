"""Shared pytest fixtures."""

import pytest


@pytest.fixture(autouse=True)
def _isolated_user_config(tmp_path, monkeypatch):
    """Never let a test read or write the developer's real config.json.

    ``get_config_dir`` resolves ``%APPDATA%`` (Windows) or ``~/.config``.
    """
    monkeypatch.setenv("APPDATA", str(tmp_path / "appdata"))
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    monkeypatch.setenv("USERPROFILE", str(tmp_path / "home"))
