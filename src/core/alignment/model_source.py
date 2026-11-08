"""Where a Hugging Face model is loaded from: pinned revision or local backup.

``EASYKARAOKE_MODEL_DIR`` (optional) points at a folder restored by
``build_tools/models/backup_models.py restore``: one sub-folder per repo
(``owner--name``) with the pinned files. When present it wins over the HF
cache/network, so the app keeps working if a model disappears upstream.
"""

from __future__ import annotations

import os
from pathlib import Path
from typing import Optional

from src.core.alignment.model_registry import pinned_revision

MODEL_DIR_ENV = "EASYKARAOKE_MODEL_DIR"


def local_copy(repo_id: str) -> Optional[Path]:
    """Restored backup folder for ``repo_id``, if configured and present."""
    root = os.environ.get(MODEL_DIR_ENV)
    if not root:
        return None
    folder = Path(root) / repo_id.replace("/", "--")
    return folder if (folder / ".complete").exists() else None


def pretrained_args(repo_id: str) -> tuple[str, dict]:
    """``(name_or_path, kwargs)`` for ``from_pretrained``."""
    local = local_copy(repo_id)
    if local is not None:
        return str(local), {}
    revision = pinned_revision(repo_id)
    return repo_id, ({"revision": revision} if revision else {})


def hub_file(repo_id: str, filename: str) -> str:
    """Local path of one file (backup copy, else pinned HF download)."""
    local = local_copy(repo_id)
    if local is not None and (local / filename).exists():
        return str(local / filename)
    from huggingface_hub import hf_hub_download

    revision = pinned_revision(repo_id)
    return hf_hub_download(repo_id, filename, **({"revision": revision} if revision else {}))
