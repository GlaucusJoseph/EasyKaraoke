"""Copy the media files a project uses into its own ``media/`` folder.

A project only stores paths. Files outside the project folder are copied into
``<project>/media/`` when they are added, so the project keeps working when the
originals are moved or deleted and the folder can be moved as a whole.

No Qt here: progress and cancellation go through plain callbacks.
"""

from __future__ import annotations

import os
import shutil
from pathlib import Path
from typing import Callable, Iterable, Optional

from src.core.user_errors import QT_TRANSLATE_NOOP, UserFacingError

MEDIA_DIR = "media"
_CHUNK = 4 * 1024 * 1024
# Bytes compared at the start and the end to tell an earlier copy of the same
# file from another file with the same name and size.
_PROBE = 1024 * 1024
# Free space kept on the disk after the copy.
_SPACE_MARGIN = 50 * 1024 * 1024

# (bytes copied so far, total bytes) over the whole import.
ProgressCallback = Callable[[int, int], None]
CancelCheck = Callable[[], bool]


class MediaImportError(UserFacingError):
    """A media file could not be copied into the project."""


class MediaImportCancelled(Exception):
    """The user cancelled the copy (partial files are removed)."""


def is_inside_project(path: str | os.PathLike, project_dir: str | os.PathLike) -> bool:
    """True when ``path`` already lives in the project folder (no copy needed)."""
    try:
        Path(path).resolve().relative_to(Path(project_dir).resolve())
        return True
    except ValueError:
        return False


def _same_content(a: Path, b: Path) -> bool:
    try:
        size = a.stat().st_size
        if size != b.stat().st_size:
            return False
        with open(a, "rb") as fa, open(b, "rb") as fb:
            if fa.read(_PROBE) != fb.read(_PROBE):
                return False
            if size > _PROBE:
                fa.seek(-_PROBE, os.SEEK_END)
                fb.seek(-_PROBE, os.SEEK_END)
                return fa.read(_PROBE) == fb.read(_PROBE)
            return True
    except OSError:
        return False


def plan_destination(
    source: str | os.PathLike,
    project_dir: str | os.PathLike,
    reserved: Iterable[Path] = (),
) -> tuple[Path, bool]:
    """Where ``source`` goes inside the project, and whether it must be copied.

    An earlier copy of the same file is reused; another file with the same
    name gets a ``name (2).ext`` style name. ``reserved`` are destinations
    already taken by other files of the same import.
    """
    src = Path(source)
    if is_inside_project(src, project_dir):
        return src, False
    media_dir = Path(project_dir) / MEDIA_DIR
    taken = {Path(p).resolve() for p in reserved}
    n = 1
    while True:
        name = src.name if n == 1 else f"{src.stem} ({n}){src.suffix}"
        dest = media_dir / name
        if dest.resolve() not in taken:
            if not dest.exists():
                return dest, True
            if _same_content(src, dest):
                return dest, False
        n += 1


def _copy_file(
    src: Path,
    dest: Path,
    on_chunk: Callable[[int], None],
    cancelled: CancelCheck,
) -> None:
    """Chunked copy through ``dest.part`` so a stopped copy never looks complete."""
    dest.parent.mkdir(parents=True, exist_ok=True)
    part = dest.with_name(dest.name + ".part")
    try:
        with open(src, "rb") as fin, open(part, "wb") as fout:
            while True:
                if cancelled():
                    raise MediaImportCancelled()
                chunk = fin.read(_CHUNK)
                if not chunk:
                    break
                fout.write(chunk)
                on_chunk(len(chunk))
        shutil.copystat(src, part)
        os.replace(part, dest)
    except BaseException:
        part.unlink(missing_ok=True)
        raise


def import_media(
    sources: dict[str, Optional[str]],
    project_dir: str | os.PathLike,
    progress: Optional[ProgressCallback] = None,
    cancelled: Optional[CancelCheck] = None,
) -> dict[str, Optional[str]]:
    """Copy each source outside the project into ``<project>/media/``.

    ``sources`` maps a role (``mix``, ``vocals``, ...) to a path or None.
    Returns the same roles with the paths to use (absolute). Files already in
    the project, and empty roles, come back unchanged. On cancel or error
    nothing half-copied is left behind; copies finished earlier in the same
    call are removed too, so the project folder is as it was.
    """
    project_dir = Path(project_dir)
    cancelled = cancelled or (lambda: False)
    result: dict[str, Optional[str]] = {}
    plan: list[tuple[str, Path, Path]] = []
    reserved: list[Path] = []
    for role, path in sources.items():
        if not path:
            result[role] = path
            continue
        src = Path(path)
        if not src.is_file():
            raise MediaImportError(
                QT_TRANSLATE_NOOP("CoreErrors", "File not found: {path}"),
                path=path,
            )
        dest, needs_copy = plan_destination(src, project_dir, reserved)
        result[role] = str(dest)
        if needs_copy:
            plan.append((role, src, dest))
            reserved.append(dest)

    total = sum(src.stat().st_size for _, src, _ in plan)
    if not plan:
        return result

    try:
        free = shutil.disk_usage(project_dir).free
    except OSError:
        free = None
    if free is not None and total + _SPACE_MARGIN > free:
        raise MediaImportError(
            QT_TRANSLATE_NOOP(
                "CoreErrors",
                "Not enough disk space to copy the media into the project "
                "({needed} MB needed, {free} MB free).",
            ),
            needed=f"{total / 1048576:.0f}",
            free=f"{free / 1048576:.0f}",
        )

    done = 0

    def on_chunk(n: int) -> None:
        nonlocal done
        done += n
        if progress:
            progress(done, total)

    copied: list[Path] = []
    try:
        for _role, src, dest in plan:
            try:
                _copy_file(src, dest, on_chunk, cancelled)
            except OSError as exc:
                raise MediaImportError(
                    QT_TRANSLATE_NOOP(
                        "CoreErrors", "Could not copy {path} into the project: {error}"
                    ),
                    path=str(src),
                    error=exc,
                ) from exc
            copied.append(dest)
    except BaseException:
        for dest in copied:
            dest.unlink(missing_ok=True)
        raise
    return result


def to_project_relative(path: Optional[str], project_dir: str | os.PathLike) -> Optional[str]:
    """Path stored in project.json: relative inside the project, else as given."""
    if not path:
        return path
    try:
        return str(Path(path).resolve().relative_to(Path(project_dir).resolve()))
    except ValueError:
        return path
