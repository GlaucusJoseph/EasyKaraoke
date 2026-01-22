"""Styles module for loading QSS stylesheets."""

from pathlib import Path


def load_stylesheet(name: str = "main") -> str:
    """
    Load a QSS stylesheet file.

    Args:
        name: Name of the stylesheet file (without .qss extension)

    Returns:
        The stylesheet content as a string
    """
    styles_dir = Path(__file__).parent
    stylesheet_path = styles_dir / f"{name}.qss"

    try:
        with open(stylesheet_path, "r", encoding="utf-8") as f:
            return f.read()
    except FileNotFoundError:
        print(f"Warning: Stylesheet '{name}.qss' not found")
        return ""
    except Exception as e:
        print(f"Error loading stylesheet '{name}.qss': {e}")
        return ""


def get_main_stylesheet() -> str:
    """Get the main application stylesheet."""
    return load_stylesheet("main")
