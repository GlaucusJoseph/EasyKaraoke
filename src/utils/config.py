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


def get_auto_save_enabled() -> bool:
    """Get whether auto-save is enabled."""
    config = load_config()
    return config.get("auto_save_enabled", True)  # Default: enabled


def save_auto_save_enabled(enabled: bool) -> None:
    """Save auto-save enabled setting."""
    config = load_config()
    config["auto_save_enabled"] = enabled
    save_config(config)


def get_auto_save_interval() -> int:
    """Get auto-save interval in seconds."""
    config = load_config()
    return config.get("auto_save_interval", 30)  # Default: 30 seconds


def save_auto_save_interval(interval: int) -> None:
    """Save auto-save interval setting."""
    config = load_config()
    config["auto_save_interval"] = interval
    save_config(config)


def get_language() -> Optional[str]:
    """Get the selected language code."""
    config = load_config()
    return config.get("language")


def save_language(language_code: str) -> None:
    """Save the selected language code."""
    config = load_config()
    config["language"] = language_code
    save_config(config)


def get_auto_generate_preview() -> bool:
    """Get whether auto-generate preview is enabled."""
    config = load_config()
    return config.get("auto_generate_preview", True)  # Default: enabled


def save_auto_generate_preview(enabled: bool) -> None:
    """Save auto-generate preview enabled setting."""
    config = load_config()
    config["auto_generate_preview"] = enabled
    save_config(config)


# --- Auto-sync (Whisper) preferences ---

WHISPER_MODELS = ("base", "small", "medium")


def get_whisper_audio_language() -> Optional[str]:
    """Get Whisper audio language code; None or 'auto' means auto-detect."""
    config = load_config()
    return config.get("whisper_audio_language")


def save_whisper_audio_language(language_code: Optional[str]) -> None:
    """Save Whisper audio language (None or 'auto' for auto-detect)."""
    config = load_config()
    config["whisper_audio_language"] = language_code
    save_config(config)


def get_whisper_model() -> str:
    """Get Whisper model name; default 'base' for speed."""
    config = load_config()
    return config.get("whisper_model", "base")


def save_whisper_model(model_name: str) -> None:
    """Save Whisper model name (base, small, medium)."""
    config = load_config()
    config["whisper_model"] = model_name
    save_config(config)
