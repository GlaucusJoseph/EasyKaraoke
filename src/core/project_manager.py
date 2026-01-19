"""Project management for EasyKaraoke application."""

import json
from pathlib import Path
from typing import Optional

from src.utils.config import save_last_project


class ProjectManager:
    """Manages project state and operations."""

    PROJECT_FILE = "project.json"

    def __init__(self):
        """Initialize the project manager."""
        self.current_project_path: Optional[Path] = None
        self.is_project_open = False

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

            project_data = {
                "version": "1.0",
                "name": project_dir.name,
                "created": None,  # Will be set by full implementation
                "modified": None,  # Will be set by full implementation
            }

            with open(project_file, "w", encoding="utf-8") as f:
                json.dump(project_data, f, indent=2, ensure_ascii=False)

            # Set as current project
            self.current_project_path = project_dir
            self.is_project_open = True

            # Save as last project
            save_last_project(str(project_dir))

            return True

        except (IOError, OSError):
            return False

    def open_project(self, project_dir: Path) -> bool:
        """
        Open an existing project.

        Args:
            project_dir: Path to the project directory.

        Returns:
            True if project was opened successfully, False otherwise.
        """
        try:
            project_file = project_dir / self.PROJECT_FILE

            if not project_file.exists():
                return False  # Invalid project

            # Validate project.json is valid JSON
            with open(project_file, "r", encoding="utf-8") as f:
                json.load(f)  # Just validate, don't store yet

            # Set as current project
            self.current_project_path = project_dir
            self.is_project_open = True

            # Save as last project
            save_last_project(str(project_dir))

            return True

        except (json.JSONDecodeError, IOError, OSError):
            return False

    def save_project(self) -> bool:
        """
        Save the current project.

        Returns:
            True if project was saved successfully, False otherwise.
        """
        if not self.is_project_open or self.current_project_path is None:
            return False

        try:
            project_file = self.current_project_path / self.PROJECT_FILE

            # Load existing project data or create new
            if project_file.exists():
                with open(project_file, "r", encoding="utf-8") as f:
                    project_data = json.load(f)
            else:
                project_data = {
                    "version": "1.0",
                    "name": self.current_project_path.name,
                }

            # Update project data (minimal for now)
            # Full implementation will update modified date, etc.

            with open(project_file, "w", encoding="utf-8") as f:
                json.dump(project_data, f, indent=2, ensure_ascii=False)

            return True

        except (json.JSONDecodeError, IOError, OSError):
            return False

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

        try:
            # Create new directory
            new_project_dir.mkdir(parents=True, exist_ok=True)

            # Load current project data
            old_project_file = self.current_project_path / self.PROJECT_FILE
            if old_project_file.exists():
                with open(old_project_file, "r", encoding="utf-8") as f:
                    project_data = json.load(f)
            else:
                project_data = {
                    "version": "1.0",
                    "name": new_project_dir.name,
                }

            # Update name
            project_data["name"] = new_project_dir.name

            # Save to new location
            new_project_file = new_project_dir / self.PROJECT_FILE
            with open(new_project_file, "w", encoding="utf-8") as f:
                json.dump(project_data, f, indent=2, ensure_ascii=False)

            # Update current project
            self.current_project_path = new_project_dir

            # Save as last project
            save_last_project(str(new_project_dir))

            return True

        except (json.JSONDecodeError, IOError, OSError):
            return False

    def close_project(self) -> None:
        """Close the current project."""
        self.current_project_path = None
        self.is_project_open = False

    def get_project_path(self) -> Optional[Path]:
        """Get the path of the current project."""
        return self.current_project_path

    def get_project_name(self) -> Optional[str]:
        """Get the name of the current project."""
        if not self.is_project_open or self.current_project_path is None:
            return None

        try:
            project_file = self.current_project_path / self.PROJECT_FILE
            if project_file.exists():
                with open(project_file, "r", encoding="utf-8") as f:
                    project_data = json.load(f)
                    return project_data.get("name", self.current_project_path.name)
            return self.current_project_path.name
        except (json.JSONDecodeError, IOError):
            return self.current_project_path.name
