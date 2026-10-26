"""Centralized theme management for EasyKaraoke.

This module provides a centralized way to manage colors and styles,
allowing easy switching between dark and light themes.
"""

from dataclasses import dataclass


@dataclass
class ThemeColors:
    """Color palette for a theme."""

    # Background colors
    background: str
    background_secondary: str
    background_tertiary: str

    # Text colors
    text_primary: str
    text_secondary: str
    text_tertiary: str
    text_on_dark: str  # Text color for dark backgrounds (usually white)

    # Border colors
    border: str
    border_secondary: str

    # Button colors
    button_background: str
    button_background_hover: str
    button_background_pressed: str
    button_background_disabled: str
    button_text: str
    button_text_disabled: str

    # Primary action colors (green)
    primary: str
    primary_hover: str
    primary_pressed: str

    # Danger/error colors (red)
    danger: str
    danger_hover: str
    danger_pressed: str

    # Input/control colors
    input_background: str
    input_border: str
    input_border_focus: str
    input_text: str

    # GroupBox colors
    groupbox_background: str
    groupbox_border: str
    groupbox_title: str

    # Menu bar colors
    menubar_background: str
    menubar_text: str
    menubar_hover: str
    menubar_pressed: str
    menubar_border: str

    # Menu colors
    menu_background: str
    menu_border: str
    menu_item_hover: str
    menu_item_text: str

    # Dialog colors
    dialog_background: str

    # Status bar colors
    statusbar_background: str
    statusbar_text: str
    statusbar_border: str

    # Alert/Info colors
    alert_info: str
    alert_warning: str
    alert_success: str
    alert_error: str

    # Scrollbar colors
    scrollbar_background: str
    scrollbar_handle: str
    scrollbar_handle_hover: str

    # Progress bar colors
    progress_background: str
    progress_chunk: str
    progress_text: str

    # Tooltip colors
    tooltip_background: str
    tooltip_text: str
    tooltip_border: str

    # Redesign tokens (PLAN_UI_REDISENO U1)
    app_background: str = "#121317"
    surface: str = "#18191e"
    surface_raised: str = "#202128"
    surface_hover: str = "#2a2b33"
    accent: str = "#7c6cff"
    accent_hover: str = "#8f81ff"
    accent_pressed: str = "#6a59f0"
    accent_soft: str = "#2b2650"
    on_accent: str = "#ffffff"
    warning_soft: str = "#3a2f17"
    timeline_track: str = "#1b1c22"
    timeline_ruler: str = "#8b8e99"
    waveform: str = "#34405c"
    playhead: str = "#ff4f6d"


# Dark theme colors
DARK_THEME = ThemeColors(
    # Background colors
    background="#16171c",
    background_secondary="#1d1e24",
    background_tertiary="#26272f",
    # Text colors
    text_primary="#e7e8ec",
    text_secondary="#b4b6bf",
    text_tertiary="#7d808b",
    text_on_dark="#ffffff",
    # Border colors
    border="#2f313a",
    border_secondary="#262830",
    # Button colors
    button_background="#26272f",
    button_background_hover="#30323b",
    button_background_pressed="#1f2026",
    button_background_disabled="#1d1e24",
    button_text="#e7e8ec",
    button_text_disabled="#5c5f6a",
    # Primary action colors
    primary="#7c6cff",
    primary_hover="#8f81ff",
    primary_pressed="#6a59f0",
    # Danger/error colors
    danger="#e5484d",
    danger_hover="#ec5d62",
    danger_pressed="#c93c41",
    # Input/control colors
    input_background="#1d1e24",
    input_border="#2f313a",
    input_border_focus="#7c6cff",
    input_text="#e7e8ec",
    # GroupBox colors
    groupbox_background="#1d1e24",
    groupbox_border="#2a2c34",
    groupbox_title="#b4b6bf",
    # Menu bar colors
    menubar_background="#121317",
    menubar_text="#b4b6bf",
    menubar_hover="#26272f",
    menubar_pressed="#1f2026",
    menubar_border="#22232a",
    # Menu colors
    menu_background="#1d1e24",
    menu_border="#2f313a",
    menu_item_hover="#2b2650",
    menu_item_text="#e7e8ec",
    # Dialog colors
    dialog_background="#16171c",
    # Status bar colors
    statusbar_background="#121317",
    statusbar_text="#b4b6bf",
    statusbar_border="#22232a",
    # Alert/Info colors
    alert_info="#4aa8ff",
    alert_warning="#f5b544",
    alert_success="#3ecf8e",
    alert_error="#e5484d",
    # Scrollbar colors
    scrollbar_background="#16171c",
    scrollbar_handle="#33353f",
    scrollbar_handle_hover="#454856",
    # Progress bar colors
    progress_background="#1d1e24",
    progress_chunk="#7c6cff",
    progress_text="#e7e8ec",
    # Tooltip colors
    tooltip_background="#26272f",
    tooltip_text="#e7e8ec",
    tooltip_border="#3a3c46",
)



class ThemeManager:
    """Manages the application theme."""

    def __init__(self, theme: ThemeColors = DARK_THEME):
        """Initialize theme manager with a theme.

        Args:
            theme: ThemeColors instance to use
        """
        self._theme = theme

    @property
    def theme(self) -> ThemeColors:
        """Get the current theme."""
        return self._theme


    def get_color(self, color_name: str) -> str:
        """Get a color value by name.

        Args:
            color_name: Name of the color (e.g., 'background', 'text_primary')

        Returns:
            Color hex string (e.g., '#ffffff')
        """
        return getattr(self._theme, color_name, "#000000")

    def get_stylesheet_snippet(self, widget_type: str) -> str:
        """Get a stylesheet snippet for a widget type.

        Args:
            widget_type: Type of widget ('button', 'input', 'menubar', etc.)

        Returns:
            QSS stylesheet snippet
        """
        snippets = {
            "button": f"""
                background-color: {self._theme.button_background};
                color: {self._theme.button_text};
                border: 1px solid {self._theme.border};
            """,
            "button_hover": f"""
                background-color: {self._theme.button_background_hover};
                border-color: {self._theme.border_secondary};
            """,
            "button_pressed": f"""
                background-color: {self._theme.button_background_pressed};
            """,
            "button_disabled": f"""
                background-color: {self._theme.button_background_disabled};
                color: {self._theme.button_text_disabled};
            """,
            "input": f"""
                background-color: {self._theme.input_background};
                color: {self._theme.input_text};
                border: 1px solid {self._theme.input_border};
            """,
            "input_focus": f"""
                border: 2px solid {self._theme.input_border_focus};
            """,
            "label": f"""
                color: {self._theme.text_primary};
            """,
            "label_secondary": f"""
                color: {self._theme.text_secondary};
            """,
            "groupbox": f"""
                background-color: {self._theme.groupbox_background};
                border: 1px solid {self._theme.groupbox_border};
                color: {self._theme.groupbox_title};
            """,
        }
        return snippets.get(widget_type, "")


# Global theme manager instance (defaults to dark theme)
_theme_manager = ThemeManager(DARK_THEME)




def theme_tokens() -> dict[str, str]:
    """All theme colors by name (for ``@token`` substitution in QSS)."""
    from dataclasses import asdict

    return asdict(_theme_manager.theme)


def get_color(color_name: str) -> str:
    """Get a color value by name.

    Args:
        color_name: Name of the color (e.g., 'background', 'text_primary')

    Returns:
        Color hex string (e.g., '#ffffff')
    """
    return _theme_manager.get_color(color_name)
