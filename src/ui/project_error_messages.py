"""Translate ProjectError codes for the UI layer."""

from __future__ import annotations

from typing import Callable, Optional

from src.core.project_errors import ProjectError, ProjectErrorCode

TranslateFn = Callable[[str], str]


def format_project_error(
    tr: TranslateFn, error: Optional[ProjectError]
) -> str:
    """Build a localized message for ``error`` (or unknown fallback)."""
    if error is None:
        return tr("Unknown error")

    p = dict(error.params)
    path = p.get("path", "")
    detail = p.get("detail", "")
    version = p.get("version", "")
    min_version = p.get("min_version", "")

    code = error.code
    if code == ProjectErrorCode.DIR_NOT_FOUND:
        return tr("The project directory does not exist:\n%1").replace("%1", path)
    if code == ProjectErrorCode.NOT_A_DIRECTORY:
        return tr("The specified path is not a directory:\n%1").replace("%1", path)
    if code == ProjectErrorCode.PROJECT_FILE_MISSING:
        return (
            tr(
                "Project file not found:\n%1\n\n"
                "Make sure the directory contains a valid project.json file."
            ).replace("%1", path)
        )
    if code == ProjectErrorCode.READ_PERMISSION:
        return tr("You do not have permission to read the project file:\n%1").replace(
            "%1", path
        )
    if code == ProjectErrorCode.FILE_ACCESS:
        return tr("Error accessing the project file:\n%1").replace("%1", detail or path)
    if code == ProjectErrorCode.JSON_CORRUPT:
        return (
            tr(
                "The project file is corrupt or has an invalid format:\n\n"
                "Error: %1\n\nFile: %2\n\n"
                "The file may have been edited manually or damaged. "
                "Try restoring from a backup."
            )
            .replace("%1", detail)
            .replace("%2", path)
        )
    if code == ProjectErrorCode.MIGRATE_FAILED:
        return (
            tr(
                "Error migrating the project to the current version:\n\n%1\n\n"
                "The project may be incompatible with this application version."
            ).replace("%1", detail)
        )
    if code == ProjectErrorCode.OPEN_UNEXPECTED:
        return (
            tr("Unexpected error opening the project:\n\n%1\n\nDirectory: %2")
            .replace("%1", detail)
            .replace("%2", path)
        )
    if code == ProjectErrorCode.NO_PROJECT_OPEN:
        return tr("There is no open project to save.")
    if code == ProjectErrorCode.NO_PROJECT_DATA:
        return tr("Project data is not available.")
    if code == ProjectErrorCode.DIR_GONE:
        return (
            tr(
                "The project directory no longer exists:\n%1\n\n"
                "The project may have been moved or deleted."
            ).replace("%1", path)
        )
    if code == ProjectErrorCode.WRITE_PERMISSION_DIR:
        return tr(
            "You do not have permission to write to the project directory:\n%1"
        ).replace("%1", path)
    if code == ProjectErrorCode.WRITE_PERMISSION_FILE:
        return tr("You do not have permission to write the project file:\n%1").replace(
            "%1", path
        )
    if code == ProjectErrorCode.SAVE_OS_ERROR:
        return (
            tr("System error while saving the project:\n%1\n\nFile: %2")
            .replace("%1", detail)
            .replace("%2", path)
        )
    if code == ProjectErrorCode.SAVE_UNEXPECTED:
        return (
            tr("Unexpected error saving the project:\n\n%1\n\nDirectory: %2")
            .replace("%1", detail)
            .replace("%2", path)
        )
    if code == ProjectErrorCode.SAVE_INVALID_DATA:
        inner = p.get("inner", detail)
        return tr(
            "Project data is invalid and cannot be saved:\n\n%1"
        ).replace("%1", inner)
    if code == ProjectErrorCode.NOT_A_DICT:
        return tr(
            "The project file does not contain valid data (not a JSON object)."
        )
    if code == ProjectErrorCode.MISSING_VERSION:
        return tr(
            "The project file has no version information.\n"
            "The project may be corrupt or from a very old version."
        )
    if code == ProjectErrorCode.INVALID_VERSION:
        if detail:
            return (
                tr("Invalid project version format: %1\nError: %2")
                .replace("%1", version)
                .replace("%2", detail)
            )
        return tr("Invalid project version format: %1").replace("%1", version)
    if code == ProjectErrorCode.VERSION_TOO_OLD:
        return (
            tr(
                "Project version (%1) is too old.\n"
                "Minimum supported version: %2\n\n"
                "The project needs to be migrated or updated."
            )
            .replace("%1", version)
            .replace("%2", min_version)
        )
    if code == ProjectErrorCode.MISSING_NAME:
        return tr("The project file does not contain a project name.")
    if code == ProjectErrorCode.INVALID_NAME:
        return tr("The project name has an invalid format.")
    if code == ProjectErrorCode.INVALID_BLOCKS:
        return tr("Lyric blocks have an invalid format (must be a list).")
    if code == ProjectErrorCode.INVALID_GROUPS:
        return tr("Groups have an invalid format (must be an object).")
    if code == ProjectErrorCode.INVALID_GLOBAL_STYLES:
        return tr("Global styles have an invalid format (must be an object).")

    return tr("Unknown error") + f" ({code.value})"
