"""Project management for EasyKaraoke application."""

import json
import logging
import os
from copy import deepcopy
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, Optional

from packaging.version import InvalidVersion, Version

from src.core.project_errors import ProjectError, ProjectErrorCode
from src.core.stems import StemSet
from src.utils.config import (
    save_last_project,
)
from src.utils.layout import DEFAULT_LAYOUT, normalize_layout
from src.utils.style_utils import DEFAULT_GLOBAL_STYLES, canonicalize_position

logger = logging.getLogger(__name__)

# Placeholder labels that an old style-panel bug saved as real group names.
GHOST_GROUP_NAMES = frozenset({"(No groups)", "(Sin grupos)"})

# Copy of project.json taken before an open rewrites it (migration/normalization).
BACKUP_SUFFIX = ".bak"


def write_json_atomic(path: Path, data: Any) -> None:
    """Write ``data`` as JSON to ``path`` without ever leaving it truncated.

    The JSON is serialized first (a TypeError leaves the file untouched), then
    written to ``<name>.tmp``, flushed to disk and swapped in with
    ``os.replace``. A crash mid-write leaves the previous file intact.
    """
    payload = json.dumps(data, indent=2, ensure_ascii=False)
    tmp = path.with_name(path.name + ".tmp")
    try:
        with open(tmp, "w", encoding="utf-8") as f:
            f.write(payload)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, path)
    except BaseException:
        tmp.unlink(missing_ok=True)
        raise


def parse_project_version(version: str) -> Version:
    """Parse a project.json version string (PEP 440 / packaging semantics).

    Examples: ``Version("1.10") > Version("1.2")`` is True (unlike string compare).
    """
    return Version(version)


class ProjectManager:
    """Manages project state and operations (no Qt dependency)."""

    PROJECT_FILE = "project.json"
    SYNC_REPORTS_DIR = "sync_reports"
    # Format written on save / new projects. Bump when the on-disk schema changes.
    CURRENT_VERSION = "1.0"
    # Refuse to open projects below this (even if a migrator exists). Keep ≤ CURRENT.
    MIN_SUPPORTED_VERSION = "1.0"

    def __init__(self):
        """Initialize the project manager."""
        self.current_project_path: Optional[Path] = None
        self.is_project_open = False
        self._has_unsaved_changes = False
        self._project_data: Optional[Dict[str, Any]] = None
        # Version of the last opened project when a newer app wrote it (shown
        # once to the user through take_newer_version_notice()).
        self._newer_version_notice: Optional[str] = None

    @classmethod
    def newer_than_current(cls, version: Any) -> bool:
        """True if ``version`` was written by a newer EasyKaraoke."""
        if not isinstance(version, str):
            return False
        try:
            return parse_project_version(version) > parse_project_version(cls.CURRENT_VERSION)
        except InvalidVersion:
            return False

    def take_newer_version_notice(self) -> Optional[str]:
        """Project version to warn about (newer app), once per open; else None."""
        version, self._newer_version_notice = self._newer_version_notice, None
        return version

    @staticmethod
    def version_needs_migration(version: str, current: str) -> bool:
        """True if ``version`` is strictly older than ``current`` (semantic)."""
        return parse_project_version(version) < parse_project_version(current)

    def _ensure_sync_reports_dir(self, project_dir: Path) -> Path:
        """Create ``<project_dir>/sync_reports/`` if missing. Does not touch project.json."""
        reports_dir = Path(project_dir) / self.SYNC_REPORTS_DIR
        reports_dir.mkdir(parents=True, exist_ok=True)
        return reports_dir

    def create_new_project(self, project_dir: Path) -> bool:
        """
        Create a new project in the specified directory.

        Args:
            project_dir: Path to the directory where the project will be created.

        Returns:
            True if project was created successfully, False otherwise.
        """
        try:
            # Create project directory if it doesn't exist
            project_dir.mkdir(parents=True, exist_ok=True)

            # Create basic project.json
            project_file = project_dir / self.PROJECT_FILE
            if project_file.exists():
                return False  # Project already exists

            now = datetime.now().isoformat()
            project_data = self._create_default_project_data(project_dir.name, now)

            write_json_atomic(project_file, project_data)

            self._ensure_sync_reports_dir(project_dir)

            # Set as current project
            self.current_project_path = project_dir
            self.is_project_open = True
            self._project_data = project_data
            self._has_unsaved_changes = False

            # Save as last project
            save_last_project(str(project_dir))

            return True

        except (IOError, OSError):
            return False

    def open_project(self, project_dir: Path) -> tuple[bool, Optional[ProjectError]]:
        """
        Open an existing project.

        Args:
            project_dir: Path to the project directory.

        Returns:
            Tuple of (success, error). On failure, ``error`` is a ProjectError
            for the UI to translate; on success, error is None.
        """
        try:
            if not project_dir.exists():
                return False, ProjectError(
                    ProjectErrorCode.DIR_NOT_FOUND, {"path": str(project_dir)}
                )

            if not project_dir.is_dir():
                return False, ProjectError(
                    ProjectErrorCode.NOT_A_DIRECTORY, {"path": str(project_dir)}
                )

            project_file = project_dir / self.PROJECT_FILE

            if not project_file.exists():
                return False, ProjectError(
                    ProjectErrorCode.PROJECT_FILE_MISSING, {"path": str(project_file)}
                )

            try:
                with open(project_file, "r", encoding="utf-8") as f:
                    f.read(1)
                    f.seek(0)
            except PermissionError:
                return False, ProjectError(
                    ProjectErrorCode.READ_PERMISSION, {"path": str(project_file)}
                )
            except Exception as e:  # noqa: BLE001 - boundary: unexpected errors become a typed ProjectError
                return False, ProjectError(
                    ProjectErrorCode.FILE_ACCESS,
                    {"path": str(project_file), "detail": str(e)},
                )

            try:
                with open(project_file, "r", encoding="utf-8") as f:
                    raw_text = f.read()
                project_data = json.loads(raw_text)
            except json.JSONDecodeError as e:
                return False, ProjectError(
                    ProjectErrorCode.JSON_CORRUPT,
                    {"path": str(project_file), "detail": str(e)},
                )

            validation_error = self._validate_project(project_data)
            if validation_error:
                return False, validation_error

            original_data = deepcopy(project_data)
            stored_version = project_data.get("version")
            from_newer_app = self.newer_than_current(stored_version)
            try:
                project_data = self._migrate_project(project_data)
            except Exception as e:  # noqa: BLE001 - boundary: unexpected errors become a typed ProjectError
                return False, ProjectError(
                    ProjectErrorCode.MIGRATE_FAILED, {"detail": str(e)}
                )

            validation_error = self._validate_project(project_data)
            if validation_error:
                return False, validation_error

            self.current_project_path = project_dir
            self.is_project_open = True
            self._project_data = project_data

            self._ensure_sync_reports_dir(project_dir)

            self._newer_version_notice = stored_version if from_newer_app else None
            if from_newer_app:
                # Written by a newer app: leave the file alone until the user
                # saves (the UI warns that saving converts it to this version).
                logger.warning(
                    "Project version %s is newer than %s", stored_version, self.CURRENT_VERSION
                )
            else:
                if project_data != original_data:
                    # Opening is about to rewrite project.json: keep what was on disk.
                    self._write_backup(project_file, raw_text)

                success, error = self.save_project(silent=True)
                if not success:
                    logger.warning("Failed to save normalized project: %s", error)

            self._has_unsaved_changes = False
            save_last_project(str(project_dir))
            return True, None

        except Exception as e:  # noqa: BLE001 - boundary: unexpected errors become a typed ProjectError
            return False, ProjectError(
                ProjectErrorCode.OPEN_UNEXPECTED,
                {"detail": str(e), "path": str(project_dir)},
            )

    def save_project(
        self, silent: bool = False
    ) -> tuple[bool, Optional[ProjectError]]:
        """
        Save the current project.

        Args:
            silent: If True, don't update modified timestamp (for autosave).

        Returns:
            Tuple of (success, error). On failure, ``error`` is a ProjectError
            for the UI to translate; on success, error is None.
        """
        if not self.is_project_open or self.current_project_path is None:
            return False, ProjectError(ProjectErrorCode.NO_PROJECT_OPEN)

        if self._project_data is None:
            return False, ProjectError(ProjectErrorCode.NO_PROJECT_DATA)

        try:
            if not self.current_project_path.exists():
                return False, ProjectError(
                    ProjectErrorCode.DIR_GONE,
                    {"path": str(self.current_project_path)},
                )

            project_file = self.current_project_path / self.PROJECT_FILE

            if not os.access(self.current_project_path, os.W_OK):
                return False, ProjectError(
                    ProjectErrorCode.WRITE_PERMISSION_DIR,
                    {"path": str(self.current_project_path)},
                )

            validation_error = self._validate_project(self._project_data)
            if validation_error:
                return False, validation_error

            if not silent:
                self._project_data["modified"] = datetime.now().isoformat()

            self._project_data["version"] = self.CURRENT_VERSION

            try:
                write_json_atomic(project_file, self._project_data)
            except PermissionError:
                return False, ProjectError(
                    ProjectErrorCode.WRITE_PERMISSION_FILE,
                    {"path": str(project_file)},
                )
            except OSError as e:
                return False, ProjectError(
                    ProjectErrorCode.SAVE_OS_ERROR,
                    {"detail": str(e), "path": str(project_file)},
                )

            self._has_unsaved_changes = False
            return True, None

        except Exception as e:  # noqa: BLE001 - boundary: unexpected errors become a typed ProjectError
            return False, ProjectError(
                ProjectErrorCode.SAVE_UNEXPECTED,
                {
                    "detail": str(e),
                    "path": str(self.current_project_path),
                },
            )

    @staticmethod
    def _write_backup(project_file: Path, raw_text: str) -> None:
        """Save the pre-open text of ``project_file`` next to it (best effort)."""
        backup = project_file.with_name(project_file.name + BACKUP_SUFFIX)
        try:
            backup.write_text(raw_text, encoding="utf-8")
        except OSError as e:
            logger.warning("Could not write project backup %s: %s", backup, e)

    def get_project_path(self) -> Optional[Path]:
        """Get the path of the current project."""
        return self.current_project_path

    def get_project_name(self) -> Optional[str]:
        """Get the name of the current project."""
        if not self.is_project_open or self.current_project_path is None:
            return None

        if self._project_data:
            return self._project_data.get("name", self.current_project_path.name)
        return self.current_project_path.name

    def has_unsaved_changes(self) -> bool:
        """Check if there are unsaved changes."""
        return self._has_unsaved_changes

    def mark_as_changed(self) -> None:
        """Mark the project as having unsaved changes."""
        if not self._has_unsaved_changes:
            self._has_unsaved_changes = True

    def get_project_data(self) -> Optional[Dict[str, Any]]:
        """Get the current project data."""
        return self._project_data.copy() if self._project_data else None

    def get_stems(self) -> StemSet:
        """Get the current project's StemSet."""
        if not self._project_data:
            return StemSet()
        stems_dict = self._project_data.get("stems")
        if isinstance(stems_dict, dict):
            return StemSet.from_dict(stems_dict)
        return StemSet(
            mix=self._project_data.get("media_file"),
            vocals=self._project_data.get("vocals_file"),
            music=self._project_data.get("music_file"),
        )

    def set_stems(self, stems: StemSet) -> None:
        """Update stems and synchronize legacy keys."""
        if not self._project_data:
            return
        stems_dict = stems.to_dict()
        self.update_project_data({
            "stems": stems_dict,
            "media_file": stems.mix,
            "vocals_file": stems.vocals,
            "music_file": stems.music,
        })

    def update_project_data(self, data: Dict[str, Any]) -> None:
        """Update project data and mark as changed only if values actually changed."""
        if self._project_data:
            # Synchronize stems and legacy media keys if either is modified
            if "stems" in data and isinstance(data["stems"], dict):
                stems = data["stems"]
                if "mix" in stems and "media_file" not in data:
                    data["media_file"] = stems["mix"]
                if "vocals" in stems and "vocals_file" not in data:
                    data["vocals_file"] = stems["vocals"]
                if "music" in stems and "music_file" not in data:
                    data["music_file"] = stems["music"]
            elif "media_file" in data or "vocals_file" in data or "music_file" in data:
                current_stems = (
                    dict(self._project_data.get("stems") or {})
                    if isinstance(self._project_data.get("stems"), dict)
                    else {}
                )
                if "media_file" in data:
                    current_stems["mix"] = data["media_file"]
                if "vocals_file" in data:
                    current_stems["vocals"] = data["vocals_file"]
                if "music_file" in data:
                    current_stems["music"] = data["music_file"]
                data["stems"] = current_stems

            # Check if any values actually changed before marking as modified
            has_changes = False
            for key, new_value in data.items():
                old_value = self._project_data.get(key)
                # Compare values (handle different types)
                if old_value != new_value:
                    has_changes = True
                    break

            # Only update and mark as changed if there are actual changes
            if has_changes:
                self._project_data.update(data)
                self.mark_as_changed()

    def _create_default_project_data(
        self, name: str, created_time: str
    ) -> Dict[str, Any]:
        """Create default project data structure."""
        return {
            "version": self.CURRENT_VERSION,
            "name": name,
            "created": created_time,
            "modified": created_time,
            "media_file": None,  # Path to audio/video file (relative to project)
            "stems": {
                "mix": None,
                "vocals": None,
                "music": None,
            },
            "lyrics_text": "",  # Full lyrics text
            "blocks": [],  # List of lyric blocks with timings, groups, styles
            "global_styles": {},  # Default styles for the project
            "groups": {},  # Group configurations (includes group styles)
            "layout": dict(DEFAULT_LAYOUT),  # Vertical slot positions
            "settings": {},  # Application settings
            # Auto-Sync models: "auto" (from the lyrics), "ja" or "multi".
            "song_language": "auto",
        }

    def _validate_project(
        self, project_data: Dict[str, Any]
    ) -> Optional[ProjectError]:
        """
        Validate project structure and integrity.

        Returns:
            ProjectError if validation fails, None if valid.
        """
        if not isinstance(project_data, dict):
            return ProjectError(ProjectErrorCode.NOT_A_DICT)

        if "version" not in project_data:
            return ProjectError(ProjectErrorCode.MISSING_VERSION)

        version = project_data.get("version", "0.0")
        if not isinstance(version, str):
            return ProjectError(
                ProjectErrorCode.INVALID_VERSION, {"version": str(version)}
            )

        try:
            project_ver = parse_project_version(version)
            min_ver = parse_project_version(self.MIN_SUPPORTED_VERSION)
        except InvalidVersion as e:
            return ProjectError(
                ProjectErrorCode.INVALID_VERSION,
                {"version": str(version), "detail": str(e)},
            )

        if project_ver < min_ver:
            return ProjectError(
                ProjectErrorCode.VERSION_TOO_OLD,
                {
                    "version": version,
                    "min_version": self.MIN_SUPPORTED_VERSION,
                },
            )

        if "name" not in project_data:
            return ProjectError(ProjectErrorCode.MISSING_NAME)

        if not isinstance(project_data.get("name"), str):
            return ProjectError(ProjectErrorCode.INVALID_NAME)

        if "blocks" in project_data and not isinstance(project_data["blocks"], list):
            return ProjectError(ProjectErrorCode.INVALID_BLOCKS)

        if "groups" in project_data and not isinstance(project_data["groups"], dict):
            return ProjectError(ProjectErrorCode.INVALID_GROUPS)

        if "global_styles" in project_data and not isinstance(
            project_data["global_styles"], dict
        ):
            return ProjectError(ProjectErrorCode.INVALID_GLOBAL_STYLES)

        return None

    def _migrate_project(self, project_data: Dict[str, Any]) -> Dict[str, Any]:
        """Migrate project to current version if necessary.

        Migration runs only when the project version is semantically older than
        ``CURRENT_VERSION`` (e.g. ``1.2`` < ``1.10``). Lexicographic string
        compare must not be used (``"1.10" < "1.2"`` is True as strings).
        """
        version = project_data.get("version", "0.0")
        if not isinstance(version, str):
            version = "0.0"

        try:
            needs_migration = self.version_needs_migration(
                version, self.CURRENT_VERSION
            )
        except InvalidVersion:
            logger.warning(
                "Unparseable project version %r; attempting structural migration",
                version,
            )
            needs_migration = True

        if needs_migration:
            logger.info(
                "Migrating project from version %s to %s",
                version,
                self.CURRENT_VERSION,
            )
            # Migration from older schema to CURRENT_VERSION template + preserved fields
            migrated_data = self._create_default_project_data(
                project_data.get("name", "Unnamed Project"),
                project_data.get("created", datetime.now().isoformat()),
            )

            # Preserve existing data
            if "media_file" in project_data:
                migrated_data["media_file"] = project_data["media_file"]
            if "vocals_file" in project_data:
                migrated_data["vocals_file"] = project_data["vocals_file"]
            if "music_file" in project_data:
                migrated_data["music_file"] = project_data["music_file"]
            if "stems" in project_data:
                migrated_data["stems"] = project_data["stems"]
            if "lyrics_text" in project_data:
                migrated_data["lyrics_text"] = project_data["lyrics_text"]
            if "blocks" in project_data:
                migrated_data["blocks"] = project_data["blocks"]
            if "groups" in project_data:
                migrated_data["groups"] = project_data["groups"]
            if "settings" in project_data:
                migrated_data["settings"] = project_data["settings"]
            if "song_language" in project_data:
                migrated_data["song_language"] = project_data["song_language"]

            # Preserve modified date if exists
            if "modified" in project_data:
                migrated_data["modified"] = project_data["modified"]

            project_data = migrated_data

        # Even if version is current, ensure style and stem fields exist / are normalized
        project_data = self._ensure_style_fields(project_data)
        return self._ensure_stems(project_data)

    def _ensure_stems(self, project_data: Dict[str, Any]) -> Dict[str, Any]:
        """Ensure stems dictionary exists and is consistent with legacy media/vocals/music keys."""
        raw_stems = project_data.get("stems")
        stems = raw_stems if isinstance(raw_stems, dict) else {}

        mix = stems.get("mix") or project_data.get("media_file")
        vocals = stems.get("vocals") or project_data.get("vocals_file")
        music = stems.get("music") or project_data.get("music_file")

        project_data["stems"] = {
            "mix": mix,
            "vocals": vocals,
            "music": music,
        }
        project_data["media_file"] = mix
        project_data["vocals_file"] = vocals
        project_data["music_file"] = music
        return project_data

    def _ensure_style_fields(self, project_data: Dict[str, Any]) -> Dict[str, Any]:
        """
        Ensure style-related fields exist and are compatible with the
        Global/Group/Individual hierarchy.

        - Adds `global_styles` with defaults if missing/empty.
        - Normalizes `groups` so each group is a dict with a `styles` dict.
        - Infers `style_mode` on blocks when missing (compatibility rule).
        """
        # global_styles defaults + canonicalize position keys
        gs = project_data.get("global_styles")
        if not isinstance(gs, dict) or not gs:
            project_data["global_styles"] = deepcopy(DEFAULT_GLOBAL_STYLES)
        else:
            self._canonicalize_styles_position(gs)

        # groups normalization
        groups = project_data.get("groups", {})
        if not isinstance(groups, dict):
            groups = {}
        normalized_groups: Dict[str, Any] = {}
        for name, cfg in groups.items():
            if name in GHOST_GROUP_NAMES:
                # Created by an old style-panel bug from a placeholder label
                continue
            if isinstance(cfg, dict):
                if "styles" in cfg:
                    styles = cfg.get("styles", {})
                    cfg["styles"] = styles if isinstance(styles, dict) else {}
                    self._canonicalize_styles_position(cfg["styles"])
                    normalized_groups[name] = cfg
                else:
                    # Back-compat: treat old dict as styles dict
                    styles = cfg if isinstance(cfg, dict) else {}
                    self._canonicalize_styles_position(styles)
                    normalized_groups[name] = {"styles": styles}
            else:
                normalized_groups[name] = {"styles": {}}
        project_data["groups"] = normalized_groups
        project_data["layout"] = normalize_layout(project_data.get("layout"))

        # blocks compatibility: infer style_mode if missing; canonicalize positions
        blocks = project_data.get("blocks", [])
        if isinstance(blocks, list):
            for b in blocks:
                if not isinstance(b, dict):
                    continue
                if "style_mode" not in b:
                    styles = b.get("styles", {})
                    if isinstance(styles, dict) and len(styles) > 0:
                        b["style_mode"] = "individual"
                    else:
                        b["style_mode"] = "global"
                styles = b.get("styles")
                if isinstance(styles, dict):
                    self._canonicalize_styles_position(styles)

        return project_data

    @staticmethod
    def _canonicalize_styles_position(styles: Dict[str, Any]) -> None:
        """Rewrite legacy position strings (e.g. Abajo) to stable keys / dicts."""
        if "position" not in styles:
            return
        styles["position"] = canonicalize_position(styles["position"])
