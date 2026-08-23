"""Stable error codes for ProjectManager (no user-facing language)."""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Mapping


class ProjectErrorCode(str, Enum):
    """Machine-readable project open/save/validation failures."""

    DIR_NOT_FOUND = "dir_not_found"
    NOT_A_DIRECTORY = "not_a_directory"
    PROJECT_FILE_MISSING = "project_file_missing"
    READ_PERMISSION = "read_permission"
    FILE_ACCESS = "file_access"
    JSON_CORRUPT = "json_corrupt"
    MIGRATE_FAILED = "migrate_failed"
    OPEN_UNEXPECTED = "open_unexpected"
    NO_PROJECT_OPEN = "no_project_open"
    NO_PROJECT_DATA = "no_project_data"
    DIR_GONE = "dir_gone"
    WRITE_PERMISSION_DIR = "write_permission_dir"
    WRITE_PERMISSION_FILE = "write_permission_file"
    SAVE_OS_ERROR = "save_os_error"
    SAVE_UNEXPECTED = "save_unexpected"
    SAVE_INVALID_DATA = "save_invalid_data"
    # Validation
    NOT_A_DICT = "not_a_dict"
    MISSING_VERSION = "missing_version"
    INVALID_VERSION = "invalid_version"
    VERSION_TOO_OLD = "version_too_old"
    MISSING_NAME = "missing_name"
    INVALID_NAME = "invalid_name"
    INVALID_BLOCKS = "invalid_blocks"
    INVALID_GROUPS = "invalid_groups"
    INVALID_GLOBAL_STYLES = "invalid_global_styles"


@dataclass(frozen=True)
class ProjectError:
    """Structured error returned by ProjectManager (UI translates ``code``)."""

    code: ProjectErrorCode
    params: Mapping[str, str] = field(default_factory=dict)

    def with_params(self, **extra: str) -> ProjectError:
        merged = {**dict(self.params), **extra}
        return ProjectError(self.code, merged)
