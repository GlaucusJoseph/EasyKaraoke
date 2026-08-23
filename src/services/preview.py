"""Preview use-case helpers (ASS + worker construction; no Qt widgets)."""

from __future__ import annotations

import logging
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

from src.models import LyricsModel
from src.services.subtitles import generate_ass_from_project_settings
from src.workers.preview_worker import PreviewGenerationWorker

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class PreviewJob:
    """Prepared inputs for a preview encode worker."""

    lyrics_model: LyricsModel
    media_file_path: str
    project_dir: Path
    ass_file_path: str


def prepare_preview_job(
    lyrics_model: LyricsModel,
    media_file_path: str,
    project_dir: Path | str,
    project_data: Optional[dict],
    *,
    force_ass: bool = True,
) -> Optional[PreviewJob]:
    """Generate ASS from project settings and return a preview job.

    Returns ``None`` if ASS generation fails.
    """
    project_dir = Path(project_dir)
    ass_path = generate_ass_from_project_settings(
        lyrics_model, project_dir, project_data, force=force_ass
    )
    if not ass_path:
        logger.error("Preview job aborted: ASS generation failed")
        return None
    return PreviewJob(
        lyrics_model=lyrics_model,
        media_file_path=media_file_path,
        project_dir=project_dir,
        ass_file_path=str(ass_path),
    )


def create_preview_worker(job: PreviewJob) -> PreviewGenerationWorker:
    """Build a configured (not started) preview worker for ``job``."""
    return PreviewGenerationWorker(
        lyrics_model=job.lyrics_model,
        media_file_path=job.media_file_path,
        project_dir=job.project_dir,
        ass_file_path=job.ass_file_path,
    )


def build_preview_worker(
    lyrics_model: LyricsModel,
    media_file_path: str,
    project_dir: Path | str,
    project_data: Optional[dict],
    *,
    force_ass: bool = True,
) -> Optional[PreviewGenerationWorker]:
    """Prepare ASS + return a ready preview worker, or ``None`` on ASS failure."""
    job = prepare_preview_job(
        lyrics_model,
        media_file_path,
        project_dir,
        project_data,
        force_ass=force_ass,
    )
    if job is None:
        return None
    return create_preview_worker(job)
