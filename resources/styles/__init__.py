"""Styles module for loading QSS stylesheets."""

import re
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
    except (OSError, UnicodeDecodeError) as e:
        print(f"Error loading stylesheet '{name}.qss': {e}")
        return ""


def render_stylesheet(template: str, tokens: dict[str, str]) -> str:
    """Replace ``@token`` placeholders with theme colors; unknown tokens stay."""
    return re.sub(
        r"@([a-z_]+)",
        lambda match: tokens.get(match.group(1), match.group(0)),
        template,
    )


def get_main_stylesheet() -> str:
    """Get the main application stylesheet with theme colors applied."""
    from src.utils.theme import theme_tokens

    return render_stylesheet(load_stylesheet("main"), theme_tokens())
