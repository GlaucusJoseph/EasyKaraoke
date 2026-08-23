"""Project management for EasyKaraoke application."""

import json
import logging
import os
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, Optional

from packaging.version import InvalidVersion, Version
from PyQt6.QtCore import QObject

from src.utils.config import (
    save_last_project,
)
from src.utils.style_utils import DEFAULT_GLOBAL_STYLES

logger = logging.getLogger(__name__)


def parse_project_version(version: str) -> Version:
    """Parse a project.json version string (PEP 440 / packaging semantics).

    Examples: ``Version("1.10") > Version("1.2")`` is True (unlike string compare).
    """
    return Version(version)


class ProjectManager(QObject):
    """Manages project state and operations."""

    PROJECT_FILE = "project.json"
    # Format written on save / new projects. Bump when the on-disk schema changes.
    CURRENT_VERSION = "1.0"
    # Refuse to open projects below this (even if a migrator exists). Keep ≤ CURRENT.
    MIN_SUPPORTED_VERSION = "1.0"

    def __init__(self):
        """Initialize the project manager."""
        super().__init__()
        self.current_project_path: Optional[Path] = None
        self.is_project_open = False
        self._has_unsaved_changes = False
        self._project_data: Optional[Dict[str, Any]] = None

    @staticmethod
    def version_needs_migration(version: str, current: str) -> bool:
        """True if ``version`` is strictly older than ``current`` (semantic)."""
        return parse_project_version(version) < parse_project_version(current)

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

            with open(project_file, "w", encoding="utf-8") as f:
                json.dump(project_data, f, indent=2, ensure_ascii=False)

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

    def open_project(self, project_dir: Path) -> tuple[bool, Optional[str]]:
        """
        Open an existing project.

        Args:
            project_dir: Path to the project directory.

        Returns:
            Tuple of (success: bool, error_message: Optional[str])
            If success is False, error_message contains a user-friendly error description.
        """
        try:
            # Validate project directory
            if not project_dir.exists():
                return False, f"El directorio del proyecto no existe:\n{project_dir}"

            if not project_dir.is_dir():
                return (
                    False,
                    f"La ruta especificada no es un directorio:\n{project_dir}",
                )

            project_file = project_dir / self.PROJECT_FILE

            if not project_file.exists():
                return (
                    False,
                    f"No se encontró el archivo de proyecto:\n{project_file}\n\n"
                    "Asegúrate de que el directorio contenga un archivo project.json válido.",
                )

            # Check if file is readable
            try:
                with open(project_file, "r", encoding="utf-8") as f:
                    # Try to read first few bytes to check if file is readable
                    f.read(1)
                    f.seek(0)
            except PermissionError:
                return (
                    False,
                    f"No tienes permisos para leer el archivo de proyecto:\n{project_file}",
                )
            except Exception as e:
                return (
                    False,
                    f"Error al acceder al archivo de proyecto:\n{str(e)}",
                )

            # Load and validate project
            try:
                with open(project_file, "r", encoding="utf-8") as f:
                    project_data = json.load(f)
            except json.JSONDecodeError as e:
                return (
                    False,
                    f"El archivo de proyecto está corrupto o tiene formato inválido:\n\n"
                    f"Error: {str(e)}\n\n"
                    f"Archivo: {project_file}\n\n"
                    "El archivo puede haber sido modificado manualmente o dañado. "
                    "Intenta restaurar desde una copia de seguridad.",
                )

            # Validate project structure and version
            validation_error = self._validate_project(project_data)
            if validation_error:
                return False, validation_error

            # Migrate if necessary
            try:
                project_data = self._migrate_project(project_data)
            except Exception as e:
                return (
                    False,
                    f"Error al migrar el proyecto a la versión actual:\n\n{str(e)}\n\n"
                    "El proyecto puede ser incompatible con esta versión de la aplicación.",
                )

            # Validate migrated project
            validation_error = self._validate_project(project_data)
            if validation_error:
                return (
                    False,
                    f"Error después de la migración:\n{validation_error}",
                )

            # Set as current project
            self.current_project_path = project_dir
            self.is_project_open = True
            self._project_data = project_data
            # Don't mark as changed yet - we'll check if normalization actually changed anything

            # Save the project automatically after migration/normalization
            # This ensures the project file is in sync with the current format
            # We do this silently to avoid prompting the user
            success, error_message = self.save_project(silent=True)
            if not success:
                # Log warning but don't fail to open
                import logging

                logger = logging.getLogger(__name__)
                logger.warning(f"Failed to save normalized project: {error_message}")

            # After saving, mark as no unsaved changes
            self._has_unsaved_changes = False

            # Save as last project
            save_last_project(str(project_dir))

            return True, None

        except Exception as e:
            return (
                False,
                f"Error inesperado al abrir el proyecto:\n\n{str(e)}\n\n"
                f"Directorio: {project_dir}",
            )

    def save_project(self, silent: bool = False) -> tuple[bool, Optional[str]]:
        """
        Save the current project.

        Args:
            silent: If True, don't update modified timestamp (for autosave).

        Returns:
            Tuple of (success: bool, error_message: Optional[str])
            If success is False, error_message contains a user-friendly error description.
        """
        if not self.is_project_open or self.current_project_path is None:
            return False, "No hay un proyecto abierto para guardar."

        if self._project_data is None:
            return False, "Los datos del proyecto no están disponibles."

        try:
            # Validate project directory exists
            if not self.current_project_path.exists():
                return (
                    False,
                    f"El directorio del proyecto ya no existe:\n{self.current_project_path}\n\n"
                    "El proyecto puede haber sido movido o eliminado.",
                )

            project_file = self.current_project_path / self.PROJECT_FILE

            # Check if directory is writable
            if not os.access(self.current_project_path, os.W_OK):
                return (
                    False,
                    f"No tienes permisos para escribir en el directorio del proyecto:\n{self.current_project_path}",
                )

            # Validate project data before saving
            validation_error = self._validate_project(self._project_data)
            if validation_error:
                return (
                    False,
                    f"Los datos del proyecto no son válidos y no se pueden guardar:\n\n{validation_error}",
                )

            # Update modified timestamp if not silent
            if not silent:
                self._project_data["modified"] = datetime.now().isoformat()

            # Ensure version is current
            self._project_data["version"] = self.CURRENT_VERSION

            # Save project data
            try:
                with open(project_file, "w", encoding="utf-8") as f:
                    json.dump(self._project_data, f, indent=2, ensure_ascii=False)
            except PermissionError:
                return (
                    False,
                    f"No tienes permisos para escribir el archivo de proyecto:\n{project_file}",
                )
            except OSError as e:
                return (
                    False,
                    f"Error del sistema al guardar el proyecto:\n{str(e)}\n\n"
                    f"Archivo: {project_file}",
                )

            self._has_unsaved_changes = False
            return True, None

        except Exception as e:
            return (
                False,
                f"Error inesperado al guardar el proyecto:\n\n{str(e)}\n\n"
                f"Directorio: {self.current_project_path}",
            )

    def save_project_as(self, new_project_dir: Path) -> bool:
        """
        Save the current project to a new location.

        Args:
            new_project_dir: Path to the new project directory.

        Returns:
            True if project was saved successfully, False otherwise.
        """
        if not self.is_project_open or self.current_project_path is None:
            return False

        if self._project_data is None:
            return False

        try:
            # Create new directory
            new_project_dir.mkdir(parents=True, exist_ok=True)

            # Copy project data
            project_data = self._project_data.copy()

            # Update name and modified timestamp
            project_data["name"] = new_project_dir.name
            project_data["modified"] = datetime.now().isoformat()

            # Preserve created date from original
            if "created" not in project_data:
                project_data["created"] = datetime.now().isoformat()

            # Save to new location
            new_project_file = new_project_dir / self.PROJECT_FILE
            with open(new_project_file, "w", encoding="utf-8") as f:
                json.dump(project_data, f, indent=2, ensure_ascii=False)

            # Update current project
            self.current_project_path = new_project_dir
            self._project_data = project_data
            self._has_unsaved_changes = False

            # Save as last project
            save_last_project(str(new_project_dir))

            return True

        except (json.JSONDecodeError, IOError, OSError):
            return False

    def close_project(self) -> bool:
        """
        Close the current project.

        Returns:
            True if project was closed, False if user cancelled.
        """
        if self.is_project_open:
            # Check for unsaved changes (caller should handle confirmation dialog)
            if self._has_unsaved_changes:
                # Return False to indicate user should confirm
                return False

            self.current_project_path = None
            self.is_project_open = False
            self._project_data = None
            self._has_unsaved_changes = False

        return True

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

    def update_project_data(self, data: Dict[str, Any]) -> None:
        """Update project data and mark as changed only if values actually changed."""
        if self._project_data:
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
            "lyrics_text": "",  # Full lyrics text
            "blocks": [],  # List of lyric blocks with timings, groups, styles
            "global_styles": {},  # Default styles for the project
            "groups": {},  # Group configurations (includes group styles)
            "settings": {},  # Application settings
        }

    def _validate_project(self, project_data: Dict[str, Any]) -> Optional[str]:
        """
        Validate project structure and integrity.

        Args:
            project_data: The project data dictionary to validate

        Returns:
            Error message if validation fails, None if valid
        """
        # Check if project_data is a dictionary
        if not isinstance(project_data, dict):
            return "El archivo de proyecto no contiene datos válidos (no es un objeto JSON)."

        # Check required fields
        if "version" not in project_data:
            return (
                "El archivo de proyecto no contiene información de versión.\n"
                "El proyecto puede estar corrupto o ser de una versión muy antigua."
            )

        # Check version compatibility (semantic, not lexicographic)
        version = project_data.get("version", "0.0")
        if not isinstance(version, str):
            return f"La versión del proyecto tiene un formato inválido: {version}"

        try:
            project_ver = parse_project_version(version)
            min_ver = parse_project_version(self.MIN_SUPPORTED_VERSION)
        except InvalidVersion as e:
            return (
                f"La versión del proyecto tiene un formato inválido: {version}\n"
                f"Error: {str(e)}"
            )

        if project_ver < min_ver:
            return (
                f"La versión del proyecto ({version}) es demasiado antigua.\n"
                f"Versión mínima soportada: {self.MIN_SUPPORTED_VERSION}\n\n"
                "El proyecto necesita ser migrado o actualizado."
            )

        # Check for required structure (basic validation)
        if "name" not in project_data:
            return "El archivo de proyecto no contiene un nombre de proyecto."

        if not isinstance(project_data.get("name"), str):
            return "El nombre del proyecto tiene un formato inválido."

        # Validate optional but important fields
        if "blocks" in project_data and not isinstance(project_data["blocks"], list):
            return (
                "Los bloques de letra tienen un formato inválido (debe ser una lista)."
            )

        if "groups" in project_data and not isinstance(project_data["groups"], dict):
            return "Los grupos tienen un formato inválido (debe ser un objeto)."

        if "global_styles" in project_data and not isinstance(
            project_data["global_styles"], dict
        ):
            return (
                "Los estilos globales tienen un formato inválido (debe ser un objeto)."
            )

        return None  # Project is valid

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
            if "lyrics_text" in project_data:
                migrated_data["lyrics_text"] = project_data["lyrics_text"]
            if "blocks" in project_data:
                migrated_data["blocks"] = project_data["blocks"]
            if "groups" in project_data:
                migrated_data["groups"] = project_data["groups"]
            if "settings" in project_data:
                migrated_data["settings"] = project_data["settings"]

            # Preserve modified date if exists
            if "modified" in project_data:
                migrated_data["modified"] = project_data["modified"]

            project_data = migrated_data

        # Even if version is current, ensure style fields exist / are normalized
        return self._ensure_style_fields(project_data)

    def _ensure_style_fields(self, project_data: Dict[str, Any]) -> Dict[str, Any]:
        """
        Ensure style-related fields exist and are compatible with the
        Global/Group/Individual hierarchy.

        - Adds `global_styles` with defaults if missing/empty.
        - Normalizes `groups` so each group is a dict with a `styles` dict.
        - Infers `style_mode` on blocks when missing (compatibility rule).
        """
        # global_styles defaults
        gs = project_data.get("global_styles")
        if not isinstance(gs, dict) or not gs:
            project_data["global_styles"] = DEFAULT_GLOBAL_STYLES.copy()

        # groups normalization
        groups = project_data.get("groups", {})
        if not isinstance(groups, dict):
            groups = {}
        normalized_groups: Dict[str, Any] = {}
        for name, cfg in groups.items():
            if isinstance(cfg, dict):
                if "styles" in cfg:
                    styles = cfg.get("styles", {})
                    cfg["styles"] = styles if isinstance(styles, dict) else {}
                    normalized_groups[name] = cfg
                else:
                    # Back-compat: treat old dict as styles dict
                    normalized_groups[name] = {"styles": cfg}
            else:
                normalized_groups[name] = {"styles": {}}
        project_data["groups"] = normalized_groups

        # blocks compatibility: infer style_mode if missing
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

        return project_data
