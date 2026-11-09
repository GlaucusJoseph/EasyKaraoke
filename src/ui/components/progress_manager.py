"""Progress manager for smooth progress bar updates with visual effects.

This module provides a ProgressManager class that handles:
- Estimated progress based on elapsed time when real progress stalls
- Visual effects (pulse animation) to show activity
- Smooth progress transitions
"""

import logging
import time
from typing import Callable, Optional

from PyQt6.QtCore import QObject, QTimer, pyqtSignal

logger = logging.getLogger(__name__)


class ProgressManager(QObject):
    """Manages progress bar updates with smooth transitions and visual effects.

    This class provides:
    - Real progress updates from callbacks
    - Estimated progress when real updates stall
    - Visual pulse effect when progress is slow
    - Smooth transitions between progress values
    """

    # Signal emitted when progress should be updated
    progress_updated = pyqtSignal(float, str)  # progress (0.0-1.0), status

    def __init__(
        self,
        progress_callback: Optional[Callable[[float, str], None]] = None,
        estimated_duration: Optional[float] = None,
    ):
        """Initialize progress manager.

        Args:
            progress_callback: Optional callback function(progress: float, status: str)
            estimated_duration: Optional estimated total duration in seconds
        """
        super().__init__()
        self.progress_callback = progress_callback
        self.estimated_duration = estimated_duration

        # Progress tracking
        self.last_real_progress: float = 0.0
        self.last_progress_time: float = time.time()
        self.start_time: float = time.time()
        self.current_status: str = self.tr("Starting...")

        # Estimated progress settings
        self.stall_threshold: float = 2.0  # Seconds before estimating progress
        self.estimation_rate: float = 0.01  # Progress increment per second when stalled
        self.max_estimated_progress: float = 0.95  # Never estimate beyond this

        # Smooth progress settings
        self.target_progress: float = 0.0
        self.current_display_progress: float = 0.0
        self.smooth_transition_speed: float = 0.05  # Progress units per update

        # Timer for smooth updates
        self.update_timer = QTimer()
        self.update_timer.timeout.connect(self._update_progress)
        self.update_timer.setInterval(50)  # Update every 50ms for smooth animation

        # Pulse effect timer
        self.pulse_timer = QTimer()
        self.pulse_timer.timeout.connect(self._pulse_effect)
        self.pulse_active: bool = False

    def start(self):
        """Start progress tracking and timers."""
        self.start_time = time.time()
        self.last_progress_time = self.start_time
        self.last_real_progress = 0.0
        self.current_display_progress = 0.0
        self.target_progress = 0.0
        self.update_timer.start()
        logger.debug("ProgressManager started")

    def stop(self):
        """Stop progress tracking and timers."""
        self.update_timer.stop()
        self.pulse_timer.stop()
        self.pulse_active = False
        logger.debug("ProgressManager stopped")

    def update_progress(self, progress: float, status: str):
        """Update progress with real value from source.

        Args:
            progress: Real progress value from 0.0 to 1.0
            status: Status message string
        """
        # Clamp progress to valid range
        progress = max(0.0, min(1.0, progress))

        # Update tracking
        self.last_real_progress = progress
        self.last_progress_time = time.time()
        self.target_progress = progress
        self.current_status = status

        # If progress jumped significantly, update display immediately
        if abs(progress - self.current_display_progress) > 0.1:
            self.current_display_progress = progress
            self._emit_progress(progress, status)
        else:
            # Otherwise, let smooth transition handle it
            pass

        logger.debug(f"Progress updated: {progress:.2%} - {status}")

    def _update_progress(self):
        """Internal method to update progress smoothly."""
        current_time = time.time()
        elapsed = current_time - self.start_time
        time_since_last_update = current_time - self.last_progress_time

        # Check if we should use estimated progress
        if time_since_last_update > self.stall_threshold:
            # Progress has stalled, estimate based on time
            if self.estimated_duration:
                # Estimate based on elapsed time vs estimated duration
                estimated = min(
                    self.max_estimated_progress,
                    elapsed / self.estimated_duration,
                )
            else:
                # Estimate based on slow increment
                estimated = min(
                    self.max_estimated_progress,
                    self.last_real_progress
                    + (time_since_last_update * self.estimation_rate),
                )

            # Use the higher of estimated or last real progress
            self.target_progress = max(self.last_real_progress, estimated)

            # Activate pulse effect if not already active
            if not self.pulse_active:
                self._start_pulse_effect()
        else:
            # Real progress is updating, use real value
            self.target_progress = self.last_real_progress
            if self.pulse_active:
                self._stop_pulse_effect()

        # Smooth transition towards target
        diff = self.target_progress - self.current_display_progress
        if abs(diff) > 0.001:  # Only update if difference is significant
            # Move towards target smoothly
            step = min(abs(diff), self.smooth_transition_speed)
            if diff > 0:
                self.current_display_progress += step
            else:
                self.current_display_progress -= step

            self.current_display_progress = max(
                0.0, min(1.0, self.current_display_progress)
            )
            self._emit_progress(self.current_display_progress, self.current_status)

    def _emit_progress(self, progress: float, status: str):
        """Emit progress signal and call callback."""
        if self.progress_callback:
            try:
                self.progress_callback(progress, status)
            except Exception as e:  # noqa: BLE001 - a faulty progress callback must not abort the job
                logger.warning(f"Error in progress callback: {e}")

        self.progress_updated.emit(progress, status)

    def _start_pulse_effect(self):
        """Start visual pulse effect."""
        if not self.pulse_active:
            self.pulse_active = True
            self.pulse_timer.start(100)  # Pulse every 100ms
            logger.debug("Pulse effect started")

    def _stop_pulse_effect(self):
        """Stop visual pulse effect."""
        if self.pulse_active:
            self.pulse_active = False
            self.pulse_timer.stop()
            logger.debug("Pulse effect stopped")

    def _pulse_effect(self):
        """Handle pulse effect animation."""
        # Emit a signal that can be used to update visual style
        # The actual visual update is handled by the UI component

    def finish(self, success: bool = True, final_message: str | None = None):
        """Finish progress tracking and set to 100%.

        Args:
            success: Whether the operation succeeded
            final_message: Final status message
        """
        self.stop()
        self.current_display_progress = 1.0 if success else self.current_display_progress
        self.target_progress = 1.0 if success else self.target_progress
        if final_message is None:
            final_message = self.tr("Done")
        self._emit_progress(self.current_display_progress, final_message)
        logger.debug(f"Progress finished: {success} - {final_message}")
