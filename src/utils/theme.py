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


# Dark theme colors
DARK_THEME = ThemeColors(
    # Background colors
    background="#1e1e1e",
    background_secondary="#2b2b2b",
    background_tertiary="#3d3d3d",
    # Text colors
    text_primary="#ffffff",
    text_secondary="#cccccc",
    text_tertiary="#999999",
    text_on_dark="#ffffff",
    # Border colors
    border="#555555",
    border_secondary="#444444",
    # Button colors
    button_background="#3d3d3d",
    button_background_hover="#4d4d4d",
    button_background_pressed="#2d2d2d",
    button_background_disabled="#2b2b2b",
    button_text="#ffffff",
    button_text_disabled="#666666",
    # Primary action colors
    primary="#4CAF50",
    primary_hover="#45a049",
    primary_pressed="#3d8b40",
    # Danger/error colors
    danger="#f44336",
    danger_hover="#da190b",
    danger_pressed="#c1170a",
    # Input/control colors
    input_background="#2b2b2b",
    input_border="#555555",
    input_border_focus="#4CAF50",
    input_text="#ffffff",
    # GroupBox colors
    groupbox_background="#2b2b2b",
    groupbox_border="#444444",
    groupbox_title="#ffffff",
    # Menu bar colors
    menubar_background="#252525",
    menubar_text="#ffffff",
    menubar_hover="#3d3d3d",
    menubar_pressed="#2d2d2d",
    menubar_border="#444444",
    # Menu colors
    menu_background="#2b2b2b",
    menu_border="#555555",
    menu_item_hover="#4CAF50",
    menu_item_text="#ffffff",
    # Dialog colors
    dialog_background="#1e1e1e",
    # Status bar colors
    statusbar_background="#252525",
    statusbar_text="#ffffff",
    statusbar_border="#444444",
    # Alert/Info colors
    alert_info="#2196F3",
    alert_warning="#ff9800",
    alert_success="#4CAF50",
    alert_error="#f44336",
    # Scrollbar colors
    scrollbar_background="#2b2b2b",
    scrollbar_handle="#555555",
    scrollbar_handle_hover="#666666",
    # Progress bar colors
    progress_background="#2b2b2b",
    progress_chunk="#4CAF50",
    progress_text="#ffffff",
    # Tooltip colors
    tooltip_background="#2b2b2b",
    tooltip_text="#ffffff",
    tooltip_border="#555555",
)

# Light theme colors (for future use)
LIGHT_THEME = ThemeColors(
    # Background colors
    background="#ffffff",
    background_secondary="#f8f9fa",
    background_tertiary="#f0f0f0",
    # Text colors
    text_primary="#333333",
    text_secondary="#666666",
    text_tertiary="#999999",
    text_on_dark="#ffffff",
    # Border colors
    border="#cccccc",
    border_secondary="#dee2e6",
    # Button colors
    button_background="#f0f0f0",
    button_background_hover="#e5e5e5",
    button_background_pressed="#d9d9d9",
    button_background_disabled="#f5f5f5",
    button_text="#333333",
    button_text_disabled="#999999",
    # Primary action colors
    primary="#4CAF50",
    primary_hover="#45a049",
    primary_pressed="#3d8b40",
    # Danger/error colors
    danger="#f44336",
    danger_hover="#da190b",
    danger_pressed="#c1170a",
    # Input/control colors
    input_background="#ffffff",
    input_border="#cccccc",
    input_border_focus="#4CAF50",
    input_text="#333333",
    # GroupBox colors
    groupbox_background="#ffffff",
    groupbox_border="#dee2e6",
    groupbox_title="#2c3e50",
    # Menu bar colors
    menubar_background="#f8f9fa",
    menubar_text="#333333",
    menubar_hover="#e9ecef",
    menubar_pressed="#dee2e6",
    menubar_border="#dee2e6",
    # Menu colors
    menu_background="#ffffff",
    menu_border="#cccccc",
    menu_item_hover="#4CAF50",
    menu_item_text="#333333",
    # Dialog colors
    dialog_background="#f8f9fa",
    # Status bar colors
    statusbar_background="#f8f9fa",
    statusbar_text="#333333",
    statusbar_border="#dee2e6",
    # Alert/Info colors
    alert_info="#2196F3",
    alert_warning="#ff9800",
    alert_success="#4CAF50",
    alert_error="#f44336",
    # Scrollbar colors
    scrollbar_background="#f0f0f0",
    scrollbar_handle="#cccccc",
    scrollbar_handle_hover="#b3b3b3",
    # Progress bar colors
    progress_background="#e0e0e0",
    progress_chunk="#4CAF50",
    progress_text="#333333",
    # Tooltip colors
    tooltip_background="#2c3e50",
    tooltip_text="#ffffff",
    tooltip_border="#34495e",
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

    def set_theme(self, theme: ThemeColors):
        """Set the current theme.

        Args:
            theme: ThemeColors instance to use
        """
        self._theme = theme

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


def get_theme() -> ThemeColors:
    """Get the current theme colors.

    Returns:
        ThemeColors instance
    """
    return _theme_manager.theme


def set_theme(theme: ThemeColors):
    """Set the current theme.

    Args:
        theme: ThemeColors instance to use
    """
    _theme_manager.set_theme(theme)


def get_color(color_name: str) -> str:
    """Get a color value by name.

    Args:
        color_name: Name of the color (e.g., 'background', 'text_primary')

    Returns:
        Color hex string (e.g., '#ffffff')
    """
    return _theme_manager.get_color(color_name)
