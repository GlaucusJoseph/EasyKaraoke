"""Reusable speed control component for playback speed adjustment."""

from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtWidgets import QHBoxLayout, QLabel, QPushButton, QWidget

from src.utils.theme import get_color


class SpeedControl(QWidget):
    """Reusable widget for controlling playback speed."""

    # Signal emitted when speed changes
    speed_changed = pyqtSignal(float)  # Emits new speed value

    def __init__(self, parent=None, available_speeds=None, initial_speed=1.0):
        """Initialize the speed control widget.

        Args:
            parent: Parent widget
            available_speeds: List of available speed values (default: [0.25, 0.5, 0.75, 1.0, 1.25, 1.5, 2.0])
            initial_speed: Initial playback speed (default: 1.0)
        """
        super().__init__(parent)

        # Default speeds if not provided
        if available_speeds is None:
            self._available_speeds = [0.25, 0.5, 0.75, 1.0, 1.25, 1.5, 2.0]
        else:
            self._available_speeds = available_speeds

        self._current_speed = initial_speed

        self._setup_ui()

    def _setup_ui(self):
        """Set up the user interface."""
        layout = QHBoxLayout()
        layout.setContentsMargins(0, 0, 0, 0)
        self.setLayout(layout)

        # Decrease speed button
        self.decrease_button = QPushButton("◀")
        self.decrease_button.setToolTip(self.tr("Decrease playback speed"))
        self.decrease_button.clicked.connect(self._decrease_speed)
        self.decrease_button.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        layout.addWidget(self.decrease_button)

        # Speed label
        self.speed_label = QLabel(self._format_speed(self._current_speed))
        self.speed_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.speed_label.setStyleSheet(
            f"background-color: {get_color('background_secondary')}; "
            f"color: {get_color('text_primary')}; "
            "padding: 5px; font-weight: bold; min-width: 50px;"
        )
        self.speed_label.setToolTip(self.tr("Current playback speed"))
        layout.addWidget(self.speed_label)

        # Increase speed button
        self.increase_button = QPushButton("▶")
        self.increase_button.setToolTip(self.tr("Increase playback speed"))
        self.increase_button.clicked.connect(self._increase_speed)
        self.increase_button.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        layout.addWidget(self.increase_button)

        # Update button states
        self._update_button_states()

    def _format_speed(self, speed: float) -> str:
        """Format speed value for display."""
        if speed == int(speed):
            return f"{int(speed)}x"
        elif speed * 10 == int(speed * 10):
            return f"{speed:.1f}x"
        else:
            return f"{speed:.2f}x"

    def _increase_speed(self):
        """Increase playback speed."""
        current_idx = (
            self._available_speeds.index(self._current_speed)
            if self._current_speed in self._available_speeds
            else 2
        )

        if current_idx < len(self._available_speeds) - 1:
            new_speed = self._available_speeds[current_idx + 1]
            self.set_speed(new_speed)

    def _decrease_speed(self):
        """Decrease playback speed."""
        current_idx = (
            self._available_speeds.index(self._current_speed)
            if self._current_speed in self._available_speeds
            else 2
        )

        if current_idx > 0:
            new_speed = self._available_speeds[current_idx - 1]
            self.set_speed(new_speed)

    def _update_button_states(self):
        """Update the enabled state of speed control buttons."""
        current_idx = (
            self._available_speeds.index(self._current_speed)
            if self._current_speed in self._available_speeds
            else 2
        )

        # Enable/disable buttons based on current speed
        self.decrease_button.setEnabled(current_idx > 0)
        self.increase_button.setEnabled(current_idx < len(self._available_speeds) - 1)

    def set_speed(self, speed: float):
        """Set the playback speed.

        Args:
            speed: Playback speed multiplier
        """
        # Clamp to available speeds
        if speed in self._available_speeds:
            self._current_speed = speed
        else:
            # Find closest available speed
            closest = min(self._available_speeds, key=lambda x: abs(x - speed))
            self._current_speed = closest

        # Update UI
        self.speed_label.setText(self._format_speed(self._current_speed))
        self._update_button_states()

        # Emit signal
        self.speed_changed.emit(self._current_speed)

    def get_speed(self) -> float:
        """Get the current playback speed.

        Returns:
            Current playback speed multiplier
        """
        return self._current_speed

    def setEnabled(self, enabled: bool):
        """Enable or disable the speed control.

        Args:
            enabled: Whether to enable the control
        """
        super().setEnabled(enabled)
        self.decrease_button.setEnabled(
            enabled and self._current_speed > min(self._available_speeds)
        )
        self.increase_button.setEnabled(
            enabled and self._current_speed < max(self._available_speeds)
        )
        self.speed_label.setEnabled(enabled)
