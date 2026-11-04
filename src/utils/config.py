"""Configuration management for EasyKaraoke application."""

import json
import os
from pathlib import Path
from typing import Optional


def get_config_dir() -> Path:
    """Get the configuration directory path according to OS."""
    if os.name == "nt":  # Windows
        appdata = os.environ.get("APPDATA")
        if appdata:
            config_dir = Path(appdata)
        else:
            config_dir = Path.home() / "AppData" / "Roaming"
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


MAX_RECENT_PROJECTS = 10


def _same_path(a: str, b: str) -> bool:
    return os.path.normcase(os.path.normpath(a)) == os.path.normcase(os.path.normpath(b))


def save_last_project(project_path: str) -> None:
    """Save the path of the last opened project and move it to the top of recents."""
    config = load_config()
    config["last_project"] = project_path
    recent = [p for p in config.get("recent_projects", []) if not _same_path(p, project_path)]
    config["recent_projects"] = [project_path, *recent][:MAX_RECENT_PROJECTS]
    save_config(config)


def get_recent_projects() -> list[str]:
    """Most recently opened project paths, newest first.

    Configs written before the recents list existed fall back to ``last_project``.
    """
    config = load_config()
    recent = config.get("recent_projects")
    if isinstance(recent, list):
        return [p for p in recent if isinstance(p, str)]
    last = config.get("last_project")
    return [last] if last else []


def remove_recent_project(project_path: str) -> None:
    """Drop one path from the recents list (e.g. the folder no longer exists)."""
    config = load_config()
    config["recent_projects"] = [
        p for p in get_recent_projects() if not _same_path(p, project_path)
    ]
    save_config(config)


def clear_recent_projects() -> None:
    """Empty the recents list (``last_project`` is kept for startup reopen)."""
    config = load_config()
    config["recent_projects"] = []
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




# --- Auto-sync (WhisperX) preferences ---

# Legacy ASR model names (migrated → quality_mode). Kept for old configs.
WHISPER_MODELS = ("base", "small", "medium")

AUTO_SYNC_QUALITY_MODES = ("fast", "balanced", "max")
_DEFAULT_QUALITY_MODE = "balanced"

# Map legacy openai-whisper model preference → quality mode.
_LEGACY_MODEL_TO_QUALITY = {
    "base": "fast",
    "small": "balanced",
    "medium": "max",
    "large": "max",
    "large-v2": "max",
    "large-v3": "max",
}


def get_whisper_audio_language() -> Optional[str]:
    """Get audio language for WhisperX align; None/'auto' → core defaults to es."""
    config = load_config()
    return config.get("whisper_audio_language")


def save_whisper_audio_language(language_code: Optional[str]) -> None:
    """Save audio language (None or 'auto' for auto → treated as es in core)."""
    config = load_config()
    config["whisper_audio_language"] = language_code
    save_config(config)


def get_auto_sync_quality_mode() -> str:
    """Return fast|balanced|max; default balanced (not a large Whisper ASR model)."""
    config = load_config()
    mode = config.get("auto_sync_quality_mode")
    if mode in AUTO_SYNC_QUALITY_MODES:
        return mode
    # Migrate from legacy whisper_model if present
    legacy = config.get("whisper_model")
    if legacy in _LEGACY_MODEL_TO_QUALITY:
        return _LEGACY_MODEL_TO_QUALITY[legacy]
    return _DEFAULT_QUALITY_MODE


def save_auto_sync_quality_mode(mode: str) -> None:
    """Persist quality mode; invalid values fall back to balanced."""
    if mode not in AUTO_SYNC_QUALITY_MODES:
        mode = _DEFAULT_QUALITY_MODE
    config = load_config()
    config["auto_sync_quality_mode"] = mode
    save_config(config)


def get_whisper_model() -> str:
    """Deprecated alias: map quality mode back to a legacy label for old callers."""
    mode = get_auto_sync_quality_mode()
    return {"fast": "base", "balanced": "small", "max": "medium"}.get(mode, "small")


def save_whisper_model(model_name: str) -> None:
    """Deprecated: store as quality_mode via legacy mapping."""
    save_auto_sync_quality_mode(
        _LEGACY_MODEL_TO_QUALITY.get(model_name, _DEFAULT_QUALITY_MODE)
    )


AUTO_SYNC_ALIGN_ENGINES = ("karaoke", "grapheme", "mms_fa", "phoneme_ipa")
_DEFAULT_ALIGN_ENGINE = "karaoke"
RECOMMENDED_VOCALS_ALIGN_ENGINE = "karaoke"


def get_auto_sync_align_engine(
    config_override: Optional[dict] = None,
    *,
    has_vocals: bool = False,
) -> str:
    """Return karaoke|grapheme|mms_fa|phoneme_ipa.

    ``karaoke`` (hybrid multi-model engine) is the default with or without a
    vocals stem (it separates vocals itself). An explicit saved choice wins.
    """
    config = config_override if config_override is not None else load_config()
    engine = config.get("auto_sync_align_engine")
    if engine in AUTO_SYNC_ALIGN_ENGINES:
        return engine
    if engine == "phonetic":
        return "mms_fa"
    if engine in ("phoneme", "ipa"):
        return "phoneme_ipa"
    if has_vocals:
        return RECOMMENDED_VOCALS_ALIGN_ENGINE
    return _DEFAULT_ALIGN_ENGINE


def save_auto_sync_align_engine(engine: str) -> None:
    """Persist alignment engine preference; invalid values fall back to grapheme."""
    if engine not in AUTO_SYNC_ALIGN_ENGINES:
        if engine == "phonetic":
            engine = "mms_fa"
        elif engine in ("phoneme", "ipa"):
            engine = "phoneme_ipa"
        else:
            engine = _DEFAULT_ALIGN_ENGINE
    config = load_config()
    config["auto_sync_align_engine"] = engine
    save_config(config)


EXPORT_DEFAULT_KEYS = (
    "mode",
    "audio",
    "profile",
    "size",
    "fps",
    "bitrate",
    "preset",
    # Background video effects
    "bg_dim",
    "bg_blur",
    "bg_flip",
    "bg_color",
    "bg_zoom",
)


def get_export_defaults() -> dict[str, str]:
    """Last export options the user exported with (option keys, any project)."""
    saved = load_config().get("export_defaults")
    if not isinstance(saved, dict):
        return {}
    return {
        key: value
        for key, value in saved.items()
        if key in EXPORT_DEFAULT_KEYS and isinstance(value, str)
    }


def save_export_defaults(options: dict[str, str]) -> None:
    """Remember export options as the defaults for the next export."""
    config = load_config()
    config["export_defaults"] = {
        key: options[key] for key in EXPORT_DEFAULT_KEYS if isinstance(options.get(key), str)
    }
    save_config(config)
