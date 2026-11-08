"""Terminal notice when a pinned Hugging Face model changed upstream.

The app loads every HF model at a pinned commit (``model_registry``), so an
upstream update never changes results silently. This check only *tells* the
developer (log warning in the terminal) that a newer revision exists, or that
the repo is gone (then restore the backup: build_tools/models/backup_models.py).
Network errors are ignored: no notice, no crash.
"""

from __future__ import annotations

import logging
import threading
from typing import Callable, Optional

from src.core.alignment.model_registry import pinned_repos

logger = logging.getLogger(__name__)

STATUS_CURRENT = "current"
STATUS_UPDATED = "updated"
STATUS_MISSING = "missing"
STATUS_UNKNOWN = "unknown"


def _upstream_sha(repo_id: str) -> Optional[str]:
    from huggingface_hub import HfApi

    return HfApi().model_info(repo_id, timeout=10).sha


def check_model_updates(
    fetch: Callable[[str], Optional[str]] = _upstream_sha,
) -> dict[str, tuple[str, Optional[str]]]:
    """``repo_id -> (status, upstream_sha)`` for every pinned repo; logs notices."""
    results: dict[str, tuple[str, Optional[str]]] = {}
    for repo_id, pinned in sorted(pinned_repos().items()):
        try:
            upstream = fetch(repo_id)
        except Exception as exc:  # noqa: BLE001
            status = STATUS_MISSING if _is_not_found(exc) else STATUS_UNKNOWN
            results[repo_id] = (status, None)
            if status == STATUS_MISSING:
                logger.warning(
                    "Model %s is no longer available on Hugging Face; restore the "
                    "backup with build_tools/models/backup_models.py restore.",
                    repo_id,
                )
            continue
        if upstream and upstream != pinned:
            results[repo_id] = (STATUS_UPDATED, upstream)
            logger.warning(
                "Model update available: %s (pinned %s, upstream %s). The app keeps "
                "using the pinned revision; re-run sync_bench before updating the pin.",
                repo_id,
                pinned[:10],
                upstream[:10],
            )
        else:
            results[repo_id] = (STATUS_CURRENT, upstream)
    return results


def _is_not_found(exc: Exception) -> bool:
    name = type(exc).__name__
    return name in {"RepositoryNotFoundError", "GatedRepoError"} or "404" in str(exc)


def start_background_check() -> threading.Thread:
    """Run :func:`check_model_updates` in a daemon thread (never blocks the UI)."""

    def run() -> None:
        try:
            check_model_updates()
        except Exception:  # noqa: BLE001
            logger.debug("model update check failed", exc_info=True)

    thread = threading.Thread(target=run, name="model-update-check", daemon=True)
    thread.start()
    return thread
