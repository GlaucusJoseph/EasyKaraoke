"""Configuration management for EasyKaraoke application."""

import json
import os
from pathlib import Path
from typing import Optional


def get_config_dir() -> Path:
    """Get the configuration directory path according to OS."""
    if os.name == "nt":  # Windows
        config_dir = Path(
            os.environ.get("APPDATA", Path.home() / "AppData" / "Roaming")
        )
    elif os.name == "posix":  # macOS/Linux
        config_dir = Path.home() / ".config"
    else:
        config_dir = Path.home()

    # Create EasyKaraoke config directory
    easykaraoke_dir = config_dir / "EasyKaraoke"
    easykaraoke_dir.mkdir(parents=True, exist_ok=True)

    return easykaraoke_dir


def get_config_file() -> Path:
    """Get the path to the configuration file."""
    return get_config_dir() / "config.json"


def load_config() -> dict:
    """Load configuration from file."""
    config_file = get_config_file()

    if not config_file.exists():
        return {}

    try:
        with open(config_file, "r", encoding="utf-8") as f:
            return json.load(f)
    except (json.JSONDecodeError, IOError):
        return {}


def save_config(config: dict) -> None:
    """Save configuration to file."""
    config_file = get_config_file()

    try:
        with open(config_file, "w", encoding="utf-8") as f:
            json.dump(config, f, indent=2, ensure_ascii=False)
    except IOError as e:
        raise IOError(f"Error saving configuration: {e}")


def get_last_project() -> Optional[str]:
    """Get the path of the last opened project."""
    config = load_config()
    return config.get("last_project")


def save_last_project(project_path: str) -> None:
    """Save the path of the last opened project."""
    config = load_config()
    config["last_project"] = project_path
    save_config(config)
