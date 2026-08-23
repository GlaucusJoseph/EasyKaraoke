"""Manual synchronization dialog for EasyKaraoke."""

import logging
from typing import Optional

from PyQt6.QtCore import QEvent, Qt, QTimer, QUrl, pyqtSignal
from PyQt6.QtGui import QColor, QKeyEvent
from PyQt6.QtMultimedia import QAudioOutput, QMediaPlayer
from PyQt6.QtWidgets import (
    QDialog,
    QGraphicsDropShadowEffect,
    QHBoxLayout,
    QLabel,
    QMessageBox,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from src.models import LyricBlock, LyricsModel, WordTiming
from src.ui.components.speed_control import SpeedControl
from src.ui.components.timeline_widget.timeline_widget import TimelineWidget
from src.utils.theme import get_color

logger = logging.getLogger(__name__)


class ManualSyncDialog(QDialog):
    """Dialog for manual synchronization of lyrics with audio."""

    # Signal emitted when synchronization is complete
    sync_completed = pyqtSignal(LyricsModel)

    def __init__(
        self,
        parent=None,
        blocks_model: Optional[LyricsModel] = None,
        audio_file: Optional[str] = None,
    ):
        """Initialize the manual sync dialog."""
        super().__init__(parent)
        self.setWindowTitle(self.tr("Manual Synchronization"))
        self.setModal(True)
        self.setMinimumSize(
            1000, 800
        )  # Increased height to accommodate timeline in word mode

        self.blocks_model = blocks_model
        self.audio_file = audio_file
        self.blocks = blocks_model.get_blocks() if blocks_model else []

        # Find the first block without timing, or start at the beginning
        self.current_block_index = self._find_first_unsynced_block()

        # Timing state
        self.current_start_time: Optional[float] = None
        self.current_end_time: Optional[float] = None

        # Sync state for unified button
        self.sync_state = "idle"  # idle, waiting, mark_start, mark_end
        self.sync_wait_timer = QTimer()
        self.sync_wait_timer.setSingleShot(True)
        self.sync_wait_timer.timeout.connect(self._on_sync_wait_complete)

        # Countdown timer for visual countdown
        self.countdown_timer = QTimer()
        self.countdown_timer.timeout.connect(self._update_countdown)
        self.countdown_seconds = 3

        # Word-by-word sync state
        self.word_sync_mode = False
        self.words: list[str] = []
        self.current_word_index = 0
        self.word_timings: list[WordTiming] = []
        self.current_word_start: Optional[float] = None
        self.current_word_end: Optional[float] = None
        self.saved_playback_rate = 1.0  # Save original playback rate
        self.word_blocks_model: Optional[LyricsModel] = (
            None  # Temporary model for word blocks
        )
        # Word sync state for unified button (same as block sync)
        self.word_sync_state = "idle"  # idle, waiting, mark_start, mark_end, synced
        self.word_sync_wait_timer = QTimer()
        self.word_sync_wait_timer.setSingleShot(True)
        self.word_sync_wait_timer.timeout.connect(self._on_word_sync_wait_complete)
        self.word_countdown_seconds = 3

        # Media player - COMPLETELY INDEPENDENT from main window timeline
        # VERIFIED: ManualSyncDialog has its own QMediaPlayer instance
        # - No conflicts with main window's timeline widget media player
        # - Each component (dialog, main timeline) operates independently
        # - Dialog's media_player handles audio playback for sync process
        self.media_player = QMediaPlayer()
        self.audio_output = QAudioOutput()
        self.media_player.setAudioOutput(self.audio_output)
        self.playback_rate = 1.0
        self._playing_block_only = (
            False  # Flag to indicate if playing only current block
        )

        # Timer for position updates
        self.position_timer = QTimer()
        self.position_timer.timeout.connect(self._update_position)
        self.position_timer.setInterval(50)  # Update every 50ms

        self._setup_ui()
        self._connect_signals()

        # Load audio file
        if audio_file:
            self._load_audio(audio_file)

        # Set blocks model to timeline widget
        if self.blocks_model:
            self.timeline_widget.update_blocks(self.blocks_model)

        # Load previously synced blocks into timeline
        self._load_existing_timings()

        # Show current block (might not be the first one)
        self._show_current_block()

    def _setup_ui(self):
        """Set up the user interface."""
        layout = QVBoxLayout()
        self.setLayout(layout)

        # Progress indicator (shared)
        self.progress_label = QLabel()
        self.progress_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.progress_label.setStyleSheet(
            f"font-size: 14px; font-weight: bold; padding: 10px; color: {get_color('text_primary')};"
        )
        layout.addWidget(self.progress_label)

        # ===== BLOCK SYNC MODE UI =====
        self.block_mode_widget = QWidget()
        block_layout = QVBoxLayout()
        self.block_mode_widget.setLayout(block_layout)

        # Current block text
        self.block_text_label = QLabel()
        self.block_text_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.block_text_label.setWordWrap(True)
        self.block_text_label.setStyleSheet(
            f"font-size: 24px; font-weight: bold; padding: 20px; "
            f"background-color: {get_color('background_secondary')}; border-radius: 10px; min-height: 100px; "
            f"color: {get_color('text_on_dark')};"
        )
        # Apply text outline effect using QGraphicsDropShadowEffect
        text_outline = QGraphicsDropShadowEffect()
        text_outline.setColor(QColor(0, 0, 0, 255))
        text_outline.setBlurRadius(1)
        text_outline.setOffset(0, 0)
        self.block_text_label.setGraphicsEffect(text_outline)
        block_layout.addWidget(self.block_text_label)

        # ===== WORD SYNC MODE UI =====
        self.word_mode_widget = QWidget()
        word_layout = QVBoxLayout()
        self.word_mode_widget.setLayout(word_layout)

        # Current word display
        self.current_word_label = QLabel()
        self.current_word_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.current_word_label.setStyleSheet(
            f"font-size: 32px; font-weight: bold; padding: 30px; "
            f"background-color: {get_color('primary')}; border-radius: 10px; min-height: 120px; "
            f"color: {get_color('text_on_dark')};"
        )
        # Apply text outline effect using QGraphicsDropShadowEffect
        text_outline = QGraphicsDropShadowEffect()
        text_outline.setColor(QColor(0, 0, 0, 255))
        text_outline.setBlurRadius(0)
        text_outline.setOffset(1, 1)
        self.current_word_label.setGraphicsEffect(text_outline)
        word_layout.addWidget(self.current_word_label)

        # Block text with highlighted word
        self.word_block_text_label = QLabel()
        self.word_block_text_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.word_block_text_label.setWordWrap(True)
        self.word_block_text_label.setStyleSheet(
            f"font-size: 18px; padding: 15px; "
            f"background-color: {get_color('background_secondary')}; border-radius: 8px; "
            f"color: {get_color('text_on_dark')};"
        )
        # Apply text outline effect using QGraphicsDropShadowEffect
        text_outline = QGraphicsDropShadowEffect()
        text_outline.setColor(QColor(0, 0, 0, 255))
        text_outline.setBlurRadius(0)
        text_outline.setOffset(1, 1)
        self.word_block_text_label.setGraphicsEffect(text_outline)
        word_layout.addWidget(self.word_block_text_label)

        # Add both mode widgets to main layout
        layout.addWidget(self.block_mode_widget)
        layout.addWidget(self.word_mode_widget)
        self.word_mode_widget.hide()  # Hide word mode by default

        # Timeline widget is shared between modes (always visible)
        self.timeline_widget = TimelineWidget()
        self.timeline_widget.setMinimumHeight(
            250
        )  # Increased height for better visibility
        self.timeline_widget.setVisible(True)  # Ensure it's visible
        # Install event filter to restrict editing to current block only
        self.timeline_widget.installEventFilter(self)
        layout.addWidget(self.timeline_widget)

        # ===== SHARED CONTROLS =====
        # Time display
        self.time_label = QLabel("0:00.000 / 0:00.000")
        self.time_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.time_label.setStyleSheet(
            f"font-size: 16px; font-family: monospace; padding: 10px; color: {get_color('text_primary')};"
        )
        layout.addWidget(self.time_label)

        # ===== BLOCK MODE CONTROLS =====
        # Playback controls for block mode
        block_controls_layout = QHBoxLayout()

        # Play/Pause button
        self.play_button = QPushButton("▶ " + self.tr("Play"))
        self.play_button.setMinimumHeight(40)
        self.play_button.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.play_button.clicked.connect(self._toggle_playback)
        block_controls_layout.addWidget(self.play_button)

        # Play block only button
        self.play_block_button = QPushButton("▶ " + self.tr("Play Block"))
        self.play_block_button.setMinimumHeight(40)
        self.play_block_button.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.play_block_button.setStyleSheet("background-color: #3d5f3d;")
        self.play_block_button.clicked.connect(self._play_block_only)
        block_controls_layout.addWidget(self.play_block_button)

        # Speed controls using reusable component
        self.speed_control = SpeedControl(initial_speed=self.playback_rate)
        self.speed_control.speed_changed.connect(self._on_speed_changed)
        block_controls_layout.addWidget(self.speed_control)

        block_layout.addLayout(block_controls_layout)

        # Block marker controls - unified button with states
        block_marker_layout = QHBoxLayout()

        # State: "idle" -> "waiting" -> "mark_start" -> "mark_end"
        self.sync_state = "idle"  # idle, waiting, mark_start, mark_end
        self.sync_wait_timer = QTimer()
        self.sync_wait_timer.setSingleShot(True)
        self.sync_wait_timer.timeout.connect(self._on_sync_wait_complete)

        self.mark_button = QPushButton("▶ " + self.tr("Start Sync (SPACE)"))
        self.mark_button.setMinimumHeight(50)
        self.mark_button.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.mark_button.setStyleSheet(
            "background-color: #3d5f3d; font-size: 14px; font-weight: bold;"
        )
        self.mark_button.clicked.connect(self._on_mark_button_clicked)
        block_marker_layout.addWidget(self.mark_button)

        block_layout.addLayout(block_marker_layout)

        # Block action controls
        block_action_layout = QHBoxLayout()

        self.back_button = QPushButton("← " + self.tr("Back"))
        self.back_button.setMinimumHeight(40)
        self.back_button.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.back_button.clicked.connect(self._go_back)
        block_action_layout.addWidget(self.back_button)

        self.restart_button = QPushButton("⟲ " + self.tr("Restart Block"))
        self.restart_button.setMinimumHeight(40)
        self.restart_button.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.restart_button.clicked.connect(self._restart_block)
        block_action_layout.addWidget(self.restart_button)

        self.skip_button = QPushButton("⤭ " + self.tr("Skip Block"))
        self.skip_button.setMinimumHeight(40)
        self.skip_button.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.skip_button.clicked.connect(self._skip_block)
        block_action_layout.addWidget(self.skip_button)

        # Word sync button (shown when block is positioned)
        self.word_sync_button = QPushButton("🔤 " + self.tr("Sync Words"))
        self.word_sync_button.setMinimumHeight(40)
        self.word_sync_button.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.word_sync_button.setStyleSheet(
            "background-color: #3d5f3d; font-size: 14px; font-weight: bold;"
        )
        self.word_sync_button.clicked.connect(self._toggle_word_sync_mode)
        self.word_sync_button.hide()
        block_action_layout.addWidget(self.word_sync_button)

        self.next_button = QPushButton(self.tr("Save and Next (ENTER)") + " →")
        self.next_button.setMinimumHeight(40)
        self.next_button.setEnabled(False)
        self.next_button.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.next_button.setStyleSheet("font-size: 14px; font-weight: bold;")
        self.next_button.clicked.connect(self._save_and_next)
        block_action_layout.addWidget(self.next_button)

        block_layout.addLayout(block_action_layout)

        # ===== WORD MODE CONTROLS =====
        # Playback controls for word mode
        word_controls_layout = QHBoxLayout()

        # Play/Pause button for word mode
        self.word_play_button = QPushButton("▶ " + self.tr("Play"))
        self.word_play_button.setMinimumHeight(40)
        self.word_play_button.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.word_play_button.clicked.connect(self._toggle_playback)
        word_controls_layout.addWidget(self.word_play_button)

        # Play word only button
        self.play_word_button = QPushButton("▶ " + self.tr("Play Word"))
        self.play_word_button.setMinimumHeight(40)
        self.play_word_button.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.play_word_button.setStyleSheet("background-color: #3d5f3d;")
        self.play_word_button.clicked.connect(self._play_word_only)
        word_controls_layout.addWidget(self.play_word_button)

        # Speed controls for word mode using reusable component
        self.word_speed_control = SpeedControl(initial_speed=self.playback_rate)
        self.word_speed_control.speed_changed.connect(self._on_speed_changed)
        word_controls_layout.addWidget(self.word_speed_control)

        word_layout.addLayout(word_controls_layout)

        # Word marker controls - unified button with states
        word_marker_layout = QHBoxLayout()

        self.word_mark_button = QPushButton("▶ " + self.tr("Start Sync (SPACE)"))
        self.word_mark_button.setMinimumHeight(50)
        self.word_mark_button.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.word_mark_button.setStyleSheet(
            "background-color: #3d5f3d; font-size: 14px; font-weight: bold;"
        )
        self.word_mark_button.clicked.connect(self._on_mark_button_clicked)
        word_marker_layout.addWidget(self.word_mark_button)

        word_layout.addLayout(word_marker_layout)

        # Word action controls
        word_action_layout = QHBoxLayout()

        self.word_back_button = QPushButton("← " + self.tr("Back"))
        self.word_back_button.setMinimumHeight(40)
        self.word_back_button.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.word_back_button.clicked.connect(self._go_back)
        word_action_layout.addWidget(self.word_back_button)

        self.word_restart_button = QPushButton("⟲ " + self.tr("Restart Block"))
        self.word_restart_button.setMinimumHeight(40)
        self.word_restart_button.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.word_restart_button.clicked.connect(self._restart_block)
        word_action_layout.addWidget(self.word_restart_button)

        self.word_sync_done_button = QPushButton(self.tr("Finish Sync"))
        self.word_sync_done_button.setMinimumHeight(40)
        self.word_sync_done_button.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.word_sync_done_button.setStyleSheet(
            "background-color: #5f2d2d; font-size: 14px; font-weight: bold;"
        )
        self.word_sync_done_button.clicked.connect(self._toggle_word_sync_mode)
        word_action_layout.addWidget(self.word_sync_done_button)

        self.word_next_button = QPushButton(self.tr("Save and Next (ENTER)") + " →")
        self.word_next_button.setMinimumHeight(40)
        self.word_next_button.setEnabled(False)
        self.word_next_button.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.word_next_button.setStyleSheet("font-size: 14px; font-weight: bold;")
        self.word_next_button.clicked.connect(self._save_and_next)
        word_action_layout.addWidget(self.word_next_button)

        word_layout.addLayout(word_action_layout)

        # Status message removed to save space
        self.status_label = (
            None  # Keep reference to avoid errors, but don't create widget
        )

        # Keyboard shortcuts help - larger for better visibility
        self.shortcuts_label = QLabel(
            "<b>"
            + self.tr(
                "Keyboard shortcuts: SPACE: Mark | ENTER: Next | P/K: Play/Pause | Backspace: Back | R: Restart | Left/Right: Seek 5s | [/]: Speed"
            )
            + "</b>"
        )
        self.shortcuts_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.shortcuts_label.setWordWrap(True)
        self.shortcuts_label.setStyleSheet(
            f"font-size: 14px; padding: 8px; color: {get_color('text_primary')}; "
            f"background-color: {get_color('background_secondary')}; border-radius: 5px; font-weight: bold;"
        )
        layout.addWidget(self.shortcuts_label)

        # Close buttons
        close_layout = QHBoxLayout()

        self.cancel_button = QPushButton("✖ " + self.tr("Cancel"))
        self.cancel_button.setMinimumWidth(100)
        self.cancel_button.setMinimumHeight(35)
        self.cancel_button.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.cancel_button.setStyleSheet("background-color: #5f2d2d;")
        self.cancel_button.clicked.connect(self._cancel_sync)
        close_layout.addWidget(self.cancel_button)

        close_layout.addStretch()

        self.close_button = QPushButton("💾 " + self.tr("Save and Close"))
        self.close_button.setMinimumWidth(150)
        self.close_button.setMinimumHeight(35)
        self.close_button.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.close_button.clicked.connect(self._close_dialog)
        close_layout.addWidget(self.close_button)

        layout.addLayout(close_layout)

    def _connect_signals(self):
        """Connect signals."""
        self.media_player.durationChanged.connect(self._on_duration_changed)
        self.timeline_widget.seek_requested.connect(self._seek_to)
        self.timeline_widget.timeline_clicked.connect(self._on_timeline_clicked)
        self.timeline_widget.block_timing_changed.connect(self._on_block_timing_changed)
        self.timeline_widget.block_selected.connect(self._on_block_selected)

    def changeEvent(self, event: QEvent):
        """Handle language change events."""
        if event.type() == QEvent.Type.LanguageChange:
            self._retranslate_ui()
        super().changeEvent(event)

    def _retranslate_ui(self):
        """Retranslate UI elements when language changes."""
        self.setWindowTitle(self.tr("Manual Synchronization"))
        if hasattr(self, "play_button"):
            self.play_button.setText("▶ " + self.tr("Play"))
        if hasattr(self, "play_block_button"):
            self.play_block_button.setText("▶ " + self.tr("Play Block"))
        if hasattr(self, "mark_button"):
            self.mark_button.setText("▶ " + self.tr("Start Sync (SPACE)"))
        if hasattr(self, "back_button"):
            self.back_button.setText("← " + self.tr("Back"))
        if hasattr(self, "restart_button"):
            self.restart_button.setText("⟲ " + self.tr("Restart Block"))
        if hasattr(self, "skip_button"):
            self.skip_button.setText("⤭ " + self.tr("Skip Block"))
        if hasattr(self, "word_sync_button"):
            self.word_sync_button.setText("🔤 " + self.tr("Sync Words"))
        if hasattr(self, "next_button"):
            self.next_button.setText(self.tr("Save and Next (ENTER)") + " →")
        if hasattr(self, "word_play_button"):
            self.word_play_button.setText("▶ " + self.tr("Play"))
        if hasattr(self, "play_word_button"):
            self.play_word_button.setText("▶ " + self.tr("Play Word"))
        if hasattr(self, "word_mark_button"):
            self.word_mark_button.setText("▶ " + self.tr("Start Sync (SPACE)"))
        if hasattr(self, "word_back_button"):
            self.word_back_button.setText("← " + self.tr("Back"))
        if hasattr(self, "word_restart_button"):
            self.word_restart_button.setText("⟲ " + self.tr("Restart Block"))
        if hasattr(self, "word_sync_done_button"):
            self.word_sync_done_button.setText(self.tr("Finish Sync"))
        if hasattr(self, "word_next_button"):
            self.word_next_button.setText(self.tr("Save and Next (ENTER)") + " →")
        if hasattr(self, "cancel_button"):
            self.cancel_button.setText("✖ " + self.tr("Cancel"))
        if hasattr(self, "close_button"):
            self.close_button.setText("💾 " + self.tr("Save and Close"))
        if hasattr(self, "shortcuts_label"):
            self.shortcuts_label.setText(
                "<b>"
                + self.tr(
                    "Keyboard shortcuts: SPACE: Mark | ENTER: Next | P/K: Play/Pause | Backspace: Back | R: Restart | Left/Right: Seek 5s | [/]: Speed"
                )
                + "</b>"
            )
        # Refresh button state texts (mark_button, word_mark_button) so they use new language
        if hasattr(self, "_update_button_states"):
            self._update_button_states()
        if hasattr(self, "_update_word_button_states"):
            self._update_word_button_states()

    def _load_audio(self, file_path: str):
        """Load audio file.

        NOTE: ManualSyncDialog has its own independent QMediaPlayer.
        - The dialog's media_player handles audio playback
        - The timeline_widget only needs waveform for visualization (not playback)
        - This ensures no conflicts with the main window's timeline widget
        - Each component (dialog, main timeline) has independent media players
        """
        # Load audio for playback using dialog's own media player
        self.media_player.setSource(QUrl.fromLocalFile(file_path))

        # Load waveform to timeline widget (it handles loading in background)
        # NOTE: We use load_waveform() not load_audio_file() because:
        # - The dialog's media_player handles playback
        # - The timeline only needs waveform for visualization
        # - Duration and position are synced manually via signals
        self.timeline_widget.load_waveform(file_path)

    def _on_duration_changed(self, duration_ms: int):
        """Handle duration change."""
        duration_sec = duration_ms / 1000.0
        self.timeline_widget.set_duration(duration_sec)

    def _update_initial_status(self):
        """Update status to initial message based on current block state."""
        if not self.blocks or self.current_block_index >= len(self.blocks):
            return

        block = self.blocks[self.current_block_index]

        # Status message removed to save space

    def _update_position(self):
        """Update current position."""
        position_ms = self.media_player.position()
        position_sec = position_ms / 1000.0

        # In word sync mode, clamp position to block range and auto-pause at block end
        if self.word_sync_mode and self.current_block_index < len(self.blocks):
            block = self.blocks[self.current_block_index]
            if block.is_positioned():
                # Clamp position to block range
                if position_sec < block.start_time:
                    self._seek_to(block.start_time)
                    return
                elif position_sec >= block.end_time:
                    # Auto-pause when reaching block end
                    if (
                        self.media_player.playbackState()
                        == QMediaPlayer.PlaybackState.PlayingState
                    ):
                        self.media_player.pause()
                        self.position_timer.stop()
                        self.word_play_button.setText("▶ " + self.tr("Play"))
                        self.word_play_button.setStyleSheet("")
                        # Seek back to block start for next play
                        self._seek_to(block.start_time)
                    return
                # Clamp position to block range
                position_sec = max(block.start_time, min(position_sec, block.end_time))
        elif self._playing_block_only and self.current_block_index < len(self.blocks):
            # Only auto-pause if we're specifically playing the block
            block = self.blocks[self.current_block_index]
            if block.is_positioned():
                # Auto-pause when reaching block end (block sync mode)
                if position_sec >= block.end_time:
                    if (
                        self.media_player.playbackState()
                        == QMediaPlayer.PlaybackState.PlayingState
                    ):
                        self.media_player.pause()
                        self.position_timer.stop()
                        self.play_button.setText("▶ " + self.tr("Play"))
                        self.play_button.setStyleSheet("")
                        # Seek back to block start for next play
                        self._seek_to(block.start_time)
                        self._playing_block_only = False

        # Update timeline widget position
        self.timeline_widget.set_position(position_sec)

        # Update time label
        duration_ms = self.media_player.duration()
        duration_sec = duration_ms / 1000.0

        self.time_label.setText(
            f"{self._format_time(position_sec)} / {self._format_time(duration_sec)}"
        )

    def _format_time(self, seconds: float) -> str:
        """Format time as M:SS.mmm."""
        minutes = int(seconds // 60)
        secs = int(seconds % 60)
        milliseconds = int((seconds % 1) * 1000)
        return f"{minutes}:{secs:02d}.{milliseconds:03d}"

    def _find_first_unsynced_block(self) -> int:
        """Find the index of the first block without timing.

        Returns:
            Index of first unsynced block, or 0 if all are synced or no blocks exist.
        """
        if not self.blocks:
            return 0

        for index, block in enumerate(self.blocks):
            if not block.is_positioned():
                return index

        # All blocks are synced, start from beginning
        return 0

    def _load_existing_timings(self):
        """Load previously synced blocks into the timeline visualization."""
        # Timeline widget already has the blocks model, it will display them automatically
        pass

    def _flash_block_text(self):
        """Flash the block text to give visual feedback."""
        # Store original style
        original_style = self.block_text_label.styleSheet()

        # Flash to bright color
        self.block_text_label.setStyleSheet(
            "font-size: 24px; font-weight: bold; padding: 20px; "
            "background-color: #4d6d6d; border-radius: 10px; min-height: 100px; "
            "border: 3px solid #0f0;"
        )

        # Reset after 200ms
        QTimer.singleShot(
            200, lambda: self.block_text_label.setStyleSheet(original_style)
        )

    def _show_current_block(self):
        """Show the current block."""
        if not self.blocks or self.current_block_index >= len(self.blocks):
            return

        block = self.blocks[self.current_block_index]

        # Update progress label with block number, total words, and synced words
        synced_count = sum(1 for b in self.blocks if b.is_positioned())
        total_blocks = len(self.blocks)

        # Count words in current block
        words = block.get_words()
        total_words = len(words)
        synced_words = len(block.word_timings) if block.word_timings else 0

        if synced_count == total_blocks:
            # All blocks are synced
            self.progress_label.setText(
                self.tr("Block %1 of %2 - Words: %3/%4 synced")
                .replace("%1", str(self.current_block_index + 1))
                .replace("%2", str(total_blocks))
                .replace("%3", str(synced_words))
                .replace("%4", str(total_words))
            )
        else:
            # Some blocks are not synced
            self.progress_label.setText(
                self.tr("Block %1 of %2 - Words: %3/%4 synced")
                .replace("%1", str(self.current_block_index + 1))
                .replace("%2", str(total_blocks))
                .replace("%3", str(synced_words))
                .replace("%4", str(total_words))
            )

        # Update block text
        self.block_text_label.setText(block.text)

        # Update timeline widget to show current block
        self.timeline_widget.update_blocks(self.blocks_model)

        # Store original timing for all blocks (to revert if edited)
        for b in self.blocks:
            if b.is_positioned():
                b._original_start_time = b.start_time
                b._original_end_time = b.end_time

        # Set current block as selected and active in timeline
        self.timeline_widget._selected_block_id = block.id
        self.timeline_widget._active_block_id = (
            block.id if block.is_positioned() else None
        )
        self.timeline_widget.update()

        # Check if this block already has timing
        if block.is_positioned():
            # Show existing timing (but allow re-syncing if user wants)
            self.current_start_time = block.start_time
            self.current_end_time = block.end_time
            # Set sync state to "synced" to show as synchronized
            # User can press "Reiniciar bloque" to change to "idle" and re-sync
            self.sync_state = "synced"

            # Show word sync button if block is positioned
            self.word_sync_button.show()

            # Status message removed to save space
        else:
            # Hide word sync button if block is not positioned
            self.word_sync_button.hide()
            # Reset timing state for new block
            self.current_start_time = None
            self.current_end_time = None
            self.sync_state = "idle"

            # Status message removed

        # Update button states
        self._update_button_states()

    def _update_button_states(self):
        """Update button enabled/disabled states."""
        has_start = self.current_start_time is not None
        has_end = self.current_end_time is not None

        # Check if block is already fully synced (has both start and end saved in block)
        # Only check this if we're not in the process of re-syncing (sync_state != "idle")
        block_synced = False
        if self.current_block_index < len(self.blocks):
            block = self.blocks[self.current_block_index]
            block_synced = block.is_positioned()

        # Update unified mark button based on state
        # Priority: sync_state first, then check block_synced only if state is not explicitly set
        if self.sync_state == "idle":
            # In idle state, always allow starting sync (even if block has timing - means we're re-syncing)
            self.mark_button.setText("▶ " + self.tr("Start Sync (SPACE)"))
            self.mark_button.setStyleSheet(
                f"background-color: {get_color('primary')}; font-size: 14px; font-weight: bold;"
            )
            self.mark_button.setEnabled(True)
        elif self.sync_state == "synced":
            # Explicitly synced state - block is synchronized
            self.mark_button.setText("✓ " + self.tr("Synced"))
            self.mark_button.setStyleSheet(
                f"background-color: {get_color('primary')}; font-size: 14px; font-weight: bold; "
                f"color: {get_color('text_on_dark')};"
            )
            self.mark_button.setEnabled(False)
        elif self.sync_state == "waiting":
            # Update button text with current countdown
            self.mark_button.setText(
                "⏳ "
                + self.tr("Waiting... (%1s)").replace("%1", str(self.countdown_seconds))
            )
            self.mark_button.setStyleSheet(
                f"background-color: {get_color('alert_warning')}; font-size: 14px; font-weight: bold;"
            )
            self.mark_button.setEnabled(False)
        elif self.sync_state == "mark_start":
            self.mark_button.setText("⬤ " + self.tr("Mark Start (SPACE)"))
            self.mark_button.setStyleSheet(
                "background-color: #2d5f2d; font-size: 14px; font-weight: bold;"
            )
            self.mark_button.setEnabled(True)
        elif self.sync_state == "mark_end":
            self.mark_button.setText("⬤ " + self.tr("Mark End (SPACE)"))
            self.mark_button.setStyleSheet(
                "background-color: #5f2d2d; font-size: 14px; font-weight: bold;"
            )
            self.mark_button.setEnabled(True)
        elif block_synced and not has_start and not has_end:
            # Block has timing but we're not in any sync state - show as synced
            # This happens when showing a block that was already synced
            self.mark_button.setText("✓ " + self.tr("Synced"))
            self.mark_button.setStyleSheet(
                f"background-color: {get_color('primary')}; font-size: 14px; font-weight: bold; "
                f"color: {get_color('text_on_dark')};"
            )
            self.mark_button.setEnabled(False)
            self.sync_state = "synced"
        else:
            # Fallback: should not happen, but set to idle if state is unclear
            self.sync_state = "idle"
            self.mark_button.setText("▶ " + self.tr("Start Sync (SPACE)"))
            self.mark_button.setStyleSheet(
                f"background-color: {get_color('primary')}; font-size: 14px; font-weight: bold;"
            )
            self.mark_button.setEnabled(True)

        self.next_button.setEnabled(has_start and has_end)

        if has_start and has_end:
            self.next_button.setStyleSheet(
                f"font-size: 14px; font-weight: bold; background-color: {get_color('primary')};"
            )
        else:
            self.next_button.setStyleSheet("font-size: 14px; font-weight: bold;")

        # Status message removed

    def _toggle_playback(self):
        """Toggle play/pause - plays independently of block timing."""
        play_button = self.word_play_button if self.word_sync_mode else self.play_button

        if self.media_player.playbackState() == QMediaPlayer.PlaybackState.PlayingState:
            self.media_player.pause()
            self.position_timer.stop()
            play_button.setText("▶ " + self.tr("Play"))
            play_button.setStyleSheet("")
            self._playing_block_only = False
        else:
            # Play from current position, independent of block timing
            self._playing_block_only = False  # Normal playback, not block-only
            self.media_player.play()
            self.position_timer.start()
            play_button.setText("⏸ " + self.tr("Pause"))
            play_button.setStyleSheet("background-color: #2d5f2d;")

    def _play_block_only(self):
        """Play only the current block."""
        if self.current_block_index >= len(self.blocks):
            return

        block = self.blocks[self.current_block_index]
        if not block.is_positioned():
            QMessageBox.warning(
                self,
                self.tr("Error"),
                self.tr("Block must have start and end timings to play it."),
            )
            return

        # Stop current playback
        if self.media_player.playbackState() == QMediaPlayer.PlaybackState.PlayingState:
            self.media_player.pause()
            self.position_timer.stop()

        # Seek to block start
        self._seek_to(block.start_time)

        # Set flag to indicate we're playing block only
        self._playing_block_only = True

        # Play (will auto-pause at block end via _update_position)
        self.media_player.play()
        self.position_timer.start()
        self.play_button.setText("⏸ " + self.tr("Pause"))
        self.play_button.setStyleSheet("background-color: #2d5f2d;")

    def _play_word_only(self):
        """Play only the current word."""
        if not self.word_sync_mode or self.current_word_index >= len(self.words):
            return

        if self.current_word_index < len(self.word_timings):
            word_timing = self.word_timings[self.current_word_index]
            # Stop current playback
            if (
                self.media_player.playbackState()
                == QMediaPlayer.PlaybackState.PlayingState
            ):
                self.media_player.pause()
                self.position_timer.stop()

            # Seek to word start
            self._seek_to(word_timing.start_time)

            # Play
            self.media_player.play()
            self.position_timer.start()
            self.word_play_button.setText("⏸ " + self.tr("Pause"))
            self.word_play_button.setStyleSheet("background-color: #2d5f2d;")
        else:
            # Word doesn't have timing yet
            QMessageBox.warning(
                self, self.tr("Error"), self.tr("Word must have timings to play it.")
            )

    def _on_timeline_clicked(self, position: float):
        """Handle timeline click - pause playback."""
        if self.media_player.playbackState() == QMediaPlayer.PlaybackState.PlayingState:
            self.media_player.pause()
            self.position_timer.stop()
            play_button = (
                self.word_play_button if self.word_sync_mode else self.play_button
            )
            play_button.setText("▶ " + self.tr("Play"))
            play_button.setStyleSheet("")

    def _seek_to(self, position: float):
        """Seek to position in seconds."""
        # In word sync mode, clamp position to block range
        if self.word_sync_mode and self.current_block_index < len(self.blocks):
            block = self.blocks[self.current_block_index]
            if block.is_positioned():
                position = max(block.start_time, min(position, block.end_time))

        self.media_player.setPosition(int(position * 1000))

        # Update timeline position immediately (even if paused)
        self.timeline_widget.set_position(position)

        # Update time label immediately
        duration_ms = self.media_player.duration()
        duration_sec = duration_ms / 1000.0
        self.time_label.setText(
            f"{self._format_time(position)} / {self._format_time(duration_sec)}"
        )

    def _on_block_timing_changed(
        self, block_id: int, start_time: float, end_time: float
    ):
        """Handle when block timing is changed via timeline drag/resize."""
        # If in word sync mode, handle word block changes
        if self.word_sync_mode and self.word_blocks_model:
            word_block = self.word_blocks_model.get_block(block_id)
            if word_block:
                # Find which word this corresponds to
                word_blocks = self.word_blocks_model.get_blocks()
                word_index = None
                for i, wb in enumerate(word_blocks):
                    if wb.id == block_id:
                        word_index = i
                        break

                if word_index is not None and word_index < len(self.words):
                    # Validate timing is within block range
                    if self.current_block_index < len(self.blocks):
                        block = self.blocks[self.current_block_index]
                        if start_time < block.start_time or end_time > block.end_time:
                            # Revert change - outside block range
                            if word_index < len(self.word_timings):
                                existing = self.word_timings[word_index]
                                self.word_blocks_model.update_block(
                                    block_id,
                                    start_time=existing.start_time,
                                    end_time=existing.end_time,
                                )
                                self.timeline_widget.update()
                            return

                        # Validate timing is valid
                        if start_time >= end_time:
                            # Revert change - invalid timing
                            if word_index < len(self.word_timings):
                                existing = self.word_timings[word_index]
                                self.word_blocks_model.update_block(
                                    block_id,
                                    start_time=existing.start_time,
                                    end_time=existing.end_time,
                                )
                                self.timeline_widget.update()
                            return

                        # Update word timing
                        current_word = self.words[word_index]
                        word_timing = WordTiming(
                            word=current_word,
                            start_time=start_time,
                            end_time=end_time,
                        )

                        # Update or add word timing
                        if word_index < len(self.word_timings):
                            self.word_timings[word_index] = word_timing
                        else:
                            # Extend list if needed
                            while len(self.word_timings) < word_index:
                                # Create placeholder timings for missing words
                                placeholder_word = self.words[len(self.word_timings)]
                                self.word_timings.append(
                                    WordTiming(
                                        word=placeholder_word,
                                        start_time=block.start_time,
                                        end_time=block.start_time + 0.1,
                                    )
                                )
                            self.word_timings.append(word_timing)

                        # Update current word if this is the one being edited
                        if word_index == self.current_word_index:
                            self.current_word_start = start_time
                            self.current_word_end = end_time
                            self._update_word_button_states()

                        # Update block's word timings
                        block.word_timings = self.word_timings.copy()
                return

        # Block sync mode: handle block timing changes
        # Only allow editing the current block
        if self.current_block_index >= len(self.blocks):
            # Revert change - no current block
            block = self.blocks_model.get_block(block_id)
            if block:
                original_start = getattr(
                    block, "_original_start_time", block.start_time
                )
                original_end = getattr(block, "_original_end_time", block.end_time)
                self.blocks_model.update_block(
                    block_id, start_time=original_start, end_time=original_end
                )
                self.timeline_widget.update()
            return

        current_block = self.blocks[self.current_block_index]
        if current_block.id != block_id:
            # Not the current block, revert the change
            block = self.blocks_model.get_block(block_id)
            if block:
                original_start = getattr(
                    block, "_original_start_time", block.start_time
                )
                original_end = getattr(block, "_original_end_time", block.end_time)
                self.blocks_model.update_block(
                    block_id, start_time=original_start, end_time=original_end
                )
                self.timeline_widget.update()
            return

        # Update block timing
        current_block.start_time = start_time
        current_block.end_time = end_time

        # Update our internal state
        self.current_start_time = start_time
        self.current_end_time = end_time

        # Update button states
        self._update_button_states()

    def _on_block_selected(self, block: Optional[LyricBlock]):
        """Handle when a block is selected in the timeline."""
        # In word sync mode, allow selecting any word block
        if self.word_sync_mode and self.word_blocks_model:
            if block:
                # Find which word this corresponds to
                word_blocks = self.word_blocks_model.get_blocks()
                for i, wb in enumerate(word_blocks):
                    if wb.id == block.id:
                        # Switch to this word
                        self.current_word_index = i
                        self._show_current_word()
                        break
            return

        # Block sync mode: Only allow selecting the current block
        if block and self.current_block_index < len(self.blocks):
            current_block = self.blocks[self.current_block_index]
            if block.id != current_block.id:
                # Deselect if not current block and select current block instead
                self.timeline_widget._selected_block_id = current_block.id
                self.timeline_widget.update()
                # Also prevent dragging by clearing drag state
                self.timeline_widget._dragging_block_id = None
                self.timeline_widget._resize_edge = None

    def _on_mark_button_clicked(self):
        """Handle unified mark button click."""
        if self.word_sync_mode:
            # Word sync mode
            if self.word_sync_state == "synced":
                # Word is already synced, do nothing (button should be disabled anyway)
                return
            elif self.word_sync_state == "idle":
                # Start waiting period with visual countdown
                self.word_sync_state = "waiting"
                self.word_countdown_seconds = 3
                self._update_word_button_states()
                self._update_countdown()  # Show initial countdown
                # Start countdown timer (updates every second)
                self.countdown_timer.start(1000)
                # Start 3 second single-shot timer for completion
                self.word_sync_wait_timer.start(3000)
            elif self.word_sync_state == "mark_start":
                self._mark_start()
            elif self.word_sync_state == "mark_end":
                self._mark_end()
        else:
            # Block sync mode
            if self.sync_state == "synced":
                # Block is already synced, do nothing (button should be disabled anyway)
                return
            elif self.sync_state == "idle":
                # Start waiting period with visual countdown
                self.sync_state = "waiting"
                self.countdown_seconds = 3
                self._update_button_states()
                self._update_countdown()  # Show initial countdown
                # Start countdown timer (updates every second)
                self.countdown_timer.start(1000)
                # Start 3 second single-shot timer for completion
                self.sync_wait_timer.start(3000)
            elif self.sync_state == "mark_start":
                self._mark_start()
            elif self.sync_state == "mark_end":
                self._mark_end()

    def _update_countdown(self):
        """Update countdown display."""
        if self.word_sync_mode:
            # Word sync mode countdown
            if self.word_countdown_seconds > 0:
                # Update button text with current countdown
                self.word_mark_button.setText(
                    "⏳ "
                    + self.tr("Waiting... (%1s)").replace(
                        "%1", str(self.word_countdown_seconds)
                    )
                )
                self.word_countdown_seconds -= 1
            else:
                # Countdown finished
                self.countdown_timer.stop()
                self._on_word_sync_wait_complete()
        else:
            # Block sync mode countdown
            if self.countdown_seconds > 0:
                # Update button text with current countdown
                self.mark_button.setText(
                    "⏳ "
                    + self.tr("Waiting... (%1s)").replace(
                        "%1", str(self.countdown_seconds)
                    )
                )
                self.countdown_seconds -= 1
            else:
                # Countdown finished
                self.countdown_timer.stop()
                self._on_sync_wait_complete()

    def _on_sync_wait_complete(self):
        """Handle completion of sync wait period."""
        self.countdown_timer.stop()
        self.sync_state = "mark_start"
        self._update_button_states()

        # Start playback automatically
        if self.media_player.playbackState() != QMediaPlayer.PlaybackState.PlayingState:
            self.media_player.play()
            self.position_timer.start()
            play_button = (
                self.word_play_button if self.word_sync_mode else self.play_button
            )
            play_button.setText("⏸ " + self.tr("Pause"))
            play_button.setStyleSheet("background-color: #2d5f2d;")

    def _on_word_sync_wait_complete(self):
        """Handle completion of word sync wait period."""
        self.countdown_timer.stop()
        self.word_sync_state = "mark_start"
        self._update_word_button_states()

        # Start playback automatically
        if self.media_player.playbackState() != QMediaPlayer.PlaybackState.PlayingState:
            self.media_player.play()
            self.position_timer.start()
            self.word_play_button.setText("⏸ " + self.tr("Pause"))
            self.word_play_button.setStyleSheet("background-color: #2d5f2d;")

    def _mark_start(self):
        """Mark start time."""
        position_ms = self.media_player.position()
        position_sec = position_ms / 1000.0

        if self.word_sync_mode:
            # Word sync mode: mark word start
            if self.current_block_index >= len(self.blocks):
                return

            block = self.blocks[self.current_block_index]

            # Validate: must be within block range
            if position_sec < block.start_time:
                QMessageBox.warning(
                    self,
                    self.tr("Error"),
                    self.tr("Start time must be after block start.")
                    + f" ({self._format_time(block.start_time)}).",
                )
                return

            if position_sec >= block.end_time:
                QMessageBox.warning(
                    self,
                    self.tr("Error"),
                    self.tr("Start time must be before block end.")
                    + f" ({self._format_time(block.end_time)}).",
                )
                return

            self.current_word_start = position_sec
            self.word_sync_state = "mark_end"
            self._update_word_button_states()

            # Status message removed
        else:
            # Block sync mode: mark block start
            self.current_start_time = position_sec
            self.sync_state = "mark_end"
            self._update_button_states()

            # Status message removed

            # Flash the block text to indicate marking
            self._flash_block_text()

        logger.debug("Start marked at %s", position_sec)

    def _mark_end(self):
        """Mark end time."""
        position_ms = self.media_player.position()
        position_sec = position_ms / 1000.0

        if self.word_sync_mode:
            # Word sync mode: mark word end
            if self.current_word_start is None:
                return

            if position_sec <= self.current_word_start:
                QMessageBox.warning(
                    self,
                    self.tr("Error"),
                    self.tr("End time must be greater than start time."),
                )
                return

            if self.current_block_index >= len(self.blocks):
                return

            block = self.blocks[self.current_block_index]

            if position_sec > block.end_time:
                QMessageBox.warning(
                    self,
                    self.tr("Error"),
                    self.tr("End time must be before block end.")
                    + f" ({self._format_time(block.end_time)}).",
                )
                return

            if position_sec - self.current_word_start < 0.05:
                QMessageBox.warning(
                    self,
                    self.tr("Error"),
                    self.tr("Word must be at least 0.05 seconds long."),
                )
                return

            self.current_word_end = position_sec
            self.word_sync_state = "idle"
            self._update_word_button_states()

            # Status message removed

            # Pause playback and rewind a short amount for convenience
            was_playing = (
                self.media_player.playbackState()
                == QMediaPlayer.PlaybackState.PlayingState
            )
            if was_playing:
                self.media_player.pause()
                self.position_timer.stop()
                self.word_play_button.setText("▶ " + self.tr("Play"))
                self.word_play_button.setStyleSheet("")

            # Rewind only 0.5 seconds in word mode (but stay within block range)
            rewind_time = max(block.start_time, self.current_word_end - 0.5)
            self._seek_to(rewind_time)
        else:
            # Block sync mode: mark block end
            self.current_end_time = position_sec

            # Validate: end must be after start
            if self.current_end_time <= self.current_start_time:
                QMessageBox.warning(
                    self,
                    self.tr("Error"),
                    self.tr("End time must be greater than start time."),
                )
                self.current_end_time = None
                return

            # Validate: minimum duration
            if self.current_end_time - self.current_start_time < 0.1:
                QMessageBox.warning(
                    self,
                    self.tr("Error"),
                    self.tr("Block must be at least 0.1 seconds long."),
                )
                self.current_end_time = None
                return

            self.sync_state = "idle"
            self._update_button_states()

            # Update timeline to reflect new timing
            if self.current_block_index < len(self.blocks):
                block = self.blocks[self.current_block_index]
                # Update block in model (timeline will refresh automatically)
                self.blocks_model.update_block(
                    block.id,
                    start_time=self.current_start_time,
                    end_time=self.current_end_time,
                )
                self.timeline_widget.update()

            # Pause playback and rewind 3 seconds for convenience
            was_playing = (
                self.media_player.playbackState()
                == QMediaPlayer.PlaybackState.PlayingState
            )
            if was_playing:
                self.media_player.pause()
                self.position_timer.stop()
                self.play_button.setText("▶ " + self.tr("Play"))
                self.play_button.setStyleSheet("")

            # Rewind 3 seconds
            rewind_time = max(0.0, self.current_end_time - 3.0)
            self._seek_to(rewind_time)

            # Status message removed

            # Flash the block text to indicate marking
            self._flash_block_text()

            # After 2 seconds, show the "ready to continue" message
            QTimer.singleShot(2000, lambda: self._update_button_states())

            time_str = self._format_time(self.current_end_time)
            logger.debug(
                "End marked at %s, rewound to %s",
                time_str,
                self._format_time(rewind_time),
            )

    def _save_and_next(self):
        """Save current block and advance to next."""
        # If in word sync mode, save word instead
        if self.word_sync_mode:
            if (
                self.current_word_start is not None
                and self.current_word_end is not None
            ):
                self._save_current_word()
            return

        if self.current_start_time is None or self.current_end_time is None:
            return

        # Save timing to current block
        block = self.blocks[self.current_block_index]
        was_already_synced = block.is_positioned()

        block.start_time = self.current_start_time
        block.end_time = self.current_end_time

        # Update timeline widget
        self.timeline_widget.update_blocks(self.blocks_model)
        self.timeline_widget.update()

        # Show save confirmation
        saved_index = self.current_block_index + 1
        total = len(self.blocks)
        action = "actualizado" if was_already_synced else "guardado"

        # Show word sync button after saving block
        if block.is_positioned():
            self.word_sync_button.show()

        # Move to next block
        self.current_block_index += 1

        # Ensure playback rate is restored to normal when moving to next block
        # (in case word sync mode was active)
        if self.playback_rate == 0.5:
            self.playback_rate = (
                self.saved_playback_rate if self.saved_playback_rate != 0.5 else 1.0
            )
            self.media_player.setPlaybackRate(self.playback_rate)
            self.speed_control.set_speed(self.playback_rate)

        if self.current_block_index >= len(self.blocks):
            # All blocks completed
            self._finish_sync()
        else:
            # Reset marker state before showing next block
            self.current_start_time = None
            self.current_end_time = None
            self.sync_state = "idle"

            # Show next block
            self._show_current_block()

            # Show progress message after a brief delay to allow _show_current_block to set initial state
            new_synced_count = sum(1 for b in self.blocks if b.is_positioned())

            # Custom message based on sync state
            if new_synced_count == total:
                status_msg = f"✓ Bloque {saved_index}/{total} {action} - Todos los bloques sincronizados"
            else:
                status_msg = f"✓ Bloque {saved_index}/{total} {action} - Ahora: Bloque {saved_index + 1}/{total}"

            # Status message removed

            # After 2 seconds, update to the appropriate message for the next block
            QTimer.singleShot(2000, self._update_status_after_save)

    def _toggle_word_sync_mode(self):
        """Toggle word-by-word synchronization mode."""
        if not self.word_sync_mode:
            self._start_word_sync_mode()
        else:
            self._end_word_sync_mode()

    def _start_word_sync_mode(self):
        """Start word-by-word synchronization mode."""
        if self.current_block_index >= len(self.blocks):
            return

        block = self.blocks[self.current_block_index]
        if not block.is_positioned():
            QMessageBox.warning(
                self,
                self.tr("Error"),
                self.tr("Block must have start and end timings before syncing words."),
            )
            return

        # Enter word sync mode
        self.word_sync_mode = True
        self.words = block.get_words()
        self.current_word_index = 0

        # Load existing word timings if any
        if block.word_timings:
            self.word_timings = block.word_timings.copy()
            # Find first unsynced word
            if len(self.word_timings) < len(self.words):
                self.current_word_index = len(self.word_timings)
            else:
                self.current_word_index = 0
        else:
            self.word_timings = []
            self.current_word_index = 0

        # Reset word timing state
        self.current_word_start = None
        self.current_word_end = None
        self.word_sync_state = "idle"  # Start in idle state

        # Save current playback rate and set to 0.25x
        self.saved_playback_rate = self.playback_rate
        self.playback_rate = 0.25
        self.media_player.setPlaybackRate(0.25)
        self.word_speed_control.set_speed(0.25)

        # Switch UI to word mode
        self.block_mode_widget.hide()
        self.word_mode_widget.show()
        # Timeline is always visible (in main layout)

        # Clear timeline completely before switching to word blocks
        # This ensures no leftover blocks from the text blocks model
        self.timeline_widget.clear_blocks()
        # Process events to ensure the clear is complete before creating new model
        from PyQt6.QtWidgets import QApplication

        QApplication.processEvents()

        # Create temporary model for word blocks
        # This replaces the blocks model with only word blocks
        self._create_word_blocks_model(block)

        # Configure timeline widget for word sync mode:
        # - Restrict time range to block boundaries
        # - Show word blocks with same style as text blocks
        # - Make word blocks selectable (for editing)
        self.timeline_widget.set_restricted_time_range(block.start_time, block.end_time)
        self.timeline_widget.set_word_sync_mode(
            enabled=True, show_word_blocks=True, word_blocks_selectable=True
        )

        # Zoom timeline to block range (no padding needed since we're restricted)
        self.timeline_widget.zoom_to_time_range(
            block.start_time, block.end_time, padding=0.0
        )

        # Ensure timeline is visible and updated
        self.timeline_widget.show()
        self.timeline_widget.update()

        # Seek to block start
        self._seek_to(block.start_time)

        # Show current word
        self._show_current_word()

    def _end_word_sync_mode(self):
        """End word-by-word synchronization mode."""
        if self.current_block_index >= len(self.blocks):
            return

        block = self.blocks[self.current_block_index]

        # Save current progress if any
        if self.current_word_start is not None and self.current_word_end is not None:
            self._save_current_word()

        # Update block with word timings
        block.word_timings = self.word_timings.copy()

        # Restore playback rate
        self.playback_rate = self.saved_playback_rate
        self.media_player.setPlaybackRate(self.playback_rate)
        self.speed_control.set_speed(self.playback_rate)

        # Exit word sync mode
        self.word_sync_mode = False

        # Restore timeline widget settings:
        # - Clear restricted time range
        # - Disable word sync mode
        # - Restore normal block display
        self.timeline_widget.set_restricted_time_range(None, None)
        self.timeline_widget.set_word_sync_mode(
            enabled=False, show_word_blocks=True, word_blocks_selectable=True
        )

        # Restore timeline zoom
        self.timeline_widget.reset_zoom()

        # Clear timeline completely before restoring text blocks
        # This ensures no leftover blocks from the word blocks model
        self.timeline_widget.clear_blocks()
        # Process events to ensure the clear is complete before restoring blocks
        from PyQt6.QtWidgets import QApplication

        QApplication.processEvents()

        # Restore blocks model to timeline
        # This completely replaces the word blocks model, so only text blocks will be shown
        if self.blocks_model:
            self.timeline_widget.update_blocks(self.blocks_model)

        # Switch UI to block mode
        self.word_mode_widget.hide()
        self.block_mode_widget.show()
        # Timeline is always visible (in main layout)

        # Reset word sync state
        self.words = []
        self.current_word_index = 0
        self.word_timings = []
        self.current_word_start = None
        self.current_word_end = None
        self.word_sync_state = "idle"
        self.word_blocks_model = None

        # Refresh display
        self._show_current_block()

    def _create_word_blocks_model(self, block: LyricBlock):
        """Create a temporary LyricsModel with word blocks for timeline visualization."""
        from src.models import LyricsModel

        word_blocks_model = LyricsModel()
        words = block.get_words()

        # Create a block for each word
        for i, word in enumerate(words):
            # Check if word has timing
            if i < len(self.word_timings) and self.word_timings[i] is not None:
                word_timing = self.word_timings[i]
                word_blocks_model.add_block(
                    text=word,
                    start_time=word_timing.start_time,
                    end_time=word_timing.end_time,
                )
            else:
                # Word without timing - place it at block start with default duration
                # Distribute words evenly across block duration as placeholder
                block_duration = block.end_time - block.start_time
                if len(words) > 0:
                    word_duration = max(0.1, block_duration / len(words))
                    word_start = block.start_time + (i * word_duration)
                    word_end = min(block.end_time, word_start + word_duration)
                else:
                    word_start = block.start_time
                    word_end = block.start_time + 0.1

                word_blocks_model.add_block(
                    text=word,
                    start_time=word_start,
                    end_time=word_end,
                )

        # Update timeline with word blocks model
        # This completely replaces the blocks model, so only word blocks will be shown
        self.word_blocks_model = word_blocks_model
        self.timeline_widget.update_blocks(word_blocks_model)
        # Force update to ensure old blocks are cleared
        self.timeline_widget.update()

    def _update_word_blocks_model(self):
        """Update the word blocks model with current word timings."""
        if not self.word_blocks_model or self.current_block_index >= len(self.blocks):
            return

        block = self.blocks[self.current_block_index]
        word_blocks = self.word_blocks_model.get_blocks()

        # Update each word block with its timing
        for i, word_block in enumerate(word_blocks):
            if i < len(self.word_timings):
                word_timing = self.word_timings[i]
                self.word_blocks_model.update_block(
                    word_block.id,
                    start_time=word_timing.start_time,
                    end_time=word_timing.end_time,
                )
            else:
                # Word without timing - keep at block start
                self.word_blocks_model.update_block(
                    word_block.id,
                    start_time=block.start_time,
                    end_time=block.start_time + 0.1,
                )

        # Refresh timeline
        self.timeline_widget.update()

    def _show_current_word(self):
        """Show the current word to synchronize."""
        if not self.word_sync_mode or not self.words:
            return

        if self.current_word_index >= len(self.words):
            # All words synced, end word sync mode
            self._end_word_sync_mode()
            return

        block = self.blocks[self.current_block_index]
        current_word = self.words[self.current_word_index]

        # Update progress
        synced_count = len(self.word_timings)
        total_words = len(self.words)
        self.progress_label.setText(
            self.tr("Word %1 of %2 (%3 synced) - Block %4")
            .replace("%1", str(self.current_word_index + 1))
            .replace("%2", str(total_words))
            .replace("%3", str(synced_count))
            .replace("%4", str(self.current_block_index + 1))
        )

        # Update block text (highlight current word)
        import re

        words_list = re.findall(r"\S+", block.text)
        highlighted_words = []
        for i, word in enumerate(words_list):
            if i == self.current_word_index:
                highlighted_words.append(
                    f'<span style="background-color: #4d6d4d; padding: 2px 5px; border-radius: 3px; color: white; text-shadow: -1px -1px 0 #000, 1px -1px 0 #000, -1px 1px 0 #000, 1px 1px 0 #000;">{word}</span>'
                )
            else:
                highlighted_words.append(word)
        self.word_block_text_label.setText(" ".join(highlighted_words))

        # Update word label
        self.current_word_label.setText(current_word)

        # Check if this word already has timing
        if self.current_word_index < len(self.word_timings):
            existing_timing = self.word_timings[self.current_word_index]
            self.current_word_start = existing_timing.start_time
            self.current_word_end = existing_timing.end_time
            # Word is already synced
            self.word_sync_state = "synced"
        else:
            self.current_word_start = None
            self.current_word_end = None
            # Word is not synced, start in idle state
            self.word_sync_state = "idle"

        # Update button states
        self._update_word_button_states()

        # Update word blocks model in timeline
        self._update_word_blocks_model()

    def _update_word_button_states(self):
        """Update button enabled/disabled states for word sync mode."""
        has_start = self.current_word_start is not None
        has_end = self.current_word_end is not None

        # Update unified word mark button based on state (same logic as block sync)
        if self.word_sync_state == "idle":
            # In idle state, allow starting sync
            self.word_mark_button.setText("▶ " + self.tr("Start Sync (SPACE)"))
            self.word_mark_button.setStyleSheet(
                f"background-color: {get_color('primary')}; font-size: 14px; font-weight: bold;"
            )
            self.word_mark_button.setEnabled(True)
        elif self.word_sync_state == "synced":
            # Explicitly synced state - word is synchronized
            self.word_mark_button.setText("✓ " + self.tr("Word completed"))
            self.word_mark_button.setStyleSheet(
                f"background-color: {get_color('primary')}; font-size: 14px; font-weight: bold; "
                f"color: {get_color('text_on_dark')};"
            )
            self.word_mark_button.setEnabled(False)
        elif self.word_sync_state == "waiting":
            # Update button text with current countdown
            self.word_mark_button.setText(
                f"⏳ Esperando... ({self.word_countdown_seconds}s)"
            )
            self.word_mark_button.setStyleSheet(
                f"background-color: {get_color('alert_warning')}; font-size: 14px; font-weight: bold;"
            )
            self.word_mark_button.setEnabled(False)
        elif self.word_sync_state == "mark_start":
            self.word_mark_button.setText("⬤ " + self.tr("Mark Start (SPACE)"))
            self.word_mark_button.setStyleSheet(
                "background-color: #2d5f2d; font-size: 14px; font-weight: bold;"
            )
            self.word_mark_button.setEnabled(True)
        elif self.word_sync_state == "mark_end":
            self.word_mark_button.setText("⬤ " + self.tr("Mark End (SPACE)"))
            self.word_mark_button.setStyleSheet(
                "background-color: #5f2d2d; font-size: 14px; font-weight: bold;"
            )
            self.word_mark_button.setEnabled(True)
        elif has_start and has_end:
            # Fallback: word has both markers but state is unclear
            self.word_sync_state = "synced"
            self.word_mark_button.setText("✓ " + self.tr("Word completed"))
            self.word_mark_button.setStyleSheet(
                f"background-color: {get_color('primary')}; font-size: 14px; font-weight: bold; "
                f"color: {get_color('text_on_dark')};"
            )
            self.word_mark_button.setEnabled(False)
        else:
            # Fallback: should not happen, but set to idle if state is unclear
            self.word_sync_state = "idle"
            self.word_mark_button.setText("▶ " + self.tr("Start Sync (SPACE)"))
            self.word_mark_button.setStyleSheet(
                f"background-color: {get_color('primary')}; font-size: 14px; font-weight: bold;"
            )
            self.word_mark_button.setEnabled(True)

        self.word_next_button.setEnabled(has_start and has_end)

    def _save_current_word(self):
        """Save current word timing and advance to next."""
        if self.current_word_start is None or self.current_word_end is None:
            return

        current_word = self.words[self.current_word_index]

        word_timing = WordTiming(
            word=current_word,
            start_time=self.current_word_start,
            end_time=self.current_word_end,
        )

        if self.current_word_index < len(self.word_timings):
            self.word_timings[self.current_word_index] = word_timing
        else:
            self.word_timings.append(word_timing)

        # Update word block in timeline
        if self.word_blocks_model:
            word_blocks = self.word_blocks_model.get_blocks()
            if self.current_word_index < len(word_blocks):
                word_block = word_blocks[self.current_word_index]
                self.word_blocks_model.update_block(
                    word_block.id,
                    start_time=self.current_word_start,
                    end_time=self.current_word_end,
                )
                self.timeline_widget.update()

        self.current_word_index += 1
        self.current_word_start = None
        self.current_word_end = None
        # Reset sync state for next word
        self.word_sync_state = "idle"

        self._show_current_word()

    def _update_status_after_save(self):
        """Update status message after saving a block."""
        if not self.blocks or self.current_block_index >= len(self.blocks):
            return

        block = self.blocks[self.current_block_index]

        # Status message removed to save space

    def _go_back(self):
        """Go back to previous action."""
        if self.word_sync_mode:
            # Word sync mode: go back word
            if self.current_word_end is not None:
                # Remove end marker, go back to mark_start state
                self.current_word_end = None
                self.word_sync_state = "mark_start"
                self._update_word_button_states()
            elif self.current_word_start is not None:
                # Remove start marker, go back to idle state
                self.current_word_start = None
                self.word_sync_state = "idle"
                self._update_word_button_states()
            elif self.current_word_index > 0:
                # Go to previous word
                self.current_word_index -= 1
                self._show_current_word()
            return

        if self.current_end_time is not None:
            # Remove end marker
            self.current_end_time = None
            self._update_button_states()
        elif self.current_start_time is not None:
            # Remove start marker
            self.current_start_time = None
            self._update_button_states()
        elif self.current_block_index > 0:
            # Go to previous block
            self.current_block_index -= 1
            self._show_current_block()
        else:
            # Already at first block - no message needed
            pass

    def _restart_block(self):
        """Restart current block."""
        if self.word_sync_mode:
            # Word sync mode: restart current word
            self.current_word_start = None
            self.current_word_end = None
            self.word_sync_state = "idle"  # Reset to idle state

            # Remove word timing if exists
            if self.current_word_index < len(self.word_timings):
                self.word_timings.pop(self.current_word_index)

            # Update word blocks model
            if self.word_blocks_model and self.current_block_index < len(self.blocks):
                block = self.blocks[self.current_block_index]
                word_blocks = self.word_blocks_model.get_blocks()
                if self.current_word_index < len(word_blocks):
                    word_block = word_blocks[self.current_word_index]
                    # Reset word block to block start
                    self.word_blocks_model.update_block(
                        word_block.id,
                        start_time=block.start_time,
                        end_time=block.start_time + 0.1,
                    )
                    self.timeline_widget.update()

            self._update_word_button_states()
            return

        # Check if block had timing before
        current_block = self.blocks[self.current_block_index]
        had_timing = current_block.is_positioned()

        # Clear timing
        self.current_start_time = None
        self.current_end_time = None
        self.sync_state = "idle"

        # Update timeline widget
        if had_timing:
            # Clear block timing in model
            self.blocks_model.update_block(
                current_block.id, start_time=None, end_time=None
            )
            self.timeline_widget.update_blocks(self.blocks_model)
            self.timeline_widget.update()

        self._update_button_states()

        # Pause playback if playing
        if self.media_player.playbackState() == QMediaPlayer.PlaybackState.PlayingState:
            self.media_player.pause()
            self.position_timer.stop()
            play_button = (
                self.word_play_button if self.word_sync_mode else self.play_button
            )
            play_button.setText("▶ " + self.tr("Play"))
            play_button.setStyleSheet("")

        # Move playhead to the start of current block
        if self.current_block_index == 0:
            # First block: go to beginning of song
            self._seek_to(0.0)
        else:
            # Other blocks: go to end of previous block
            previous_block = self.blocks[self.current_block_index - 1]
            if previous_block.is_positioned():
                self._seek_to(previous_block.end_time)
            else:
                # Previous block has no timing, go to beginning
                self._seek_to(0.0)

        # Update progress label to reflect current state
        synced_count = sum(1 for b in self.blocks if b.is_positioned())
        total_blocks = len(self.blocks)

        if synced_count == total_blocks - 1 and had_timing:
            # Was all synced, now one less
            self.progress_label.setText(
                self.tr("Block %1 of %2 (%3 synced)")
                .replace("%1", str(self.current_block_index + 1))
                .replace("%2", str(total_blocks))
                .replace("%3", str(synced_count))
            )

        # Status message removed to save space

    def _skip_block(self):
        """Skip current block without timing."""
        reply = QMessageBox.question(
            self,
            "Saltar Bloque",
            "¿Estás seguro de que quieres saltar este bloque sin asignarle timing?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
        )

        if reply == QMessageBox.StandardButton.Yes:
            # Move to next block without saving
            self.current_block_index += 1

            if self.current_block_index >= len(self.blocks):
                self._finish_sync()
            else:
                self._show_current_block()

    def _on_speed_changed(self, new_speed: float):
        """Handle speed change from speed control component."""
        self.playback_rate = new_speed
        self.media_player.setPlaybackRate(self.playback_rate)

    def _finish_sync(self):
        """Finish synchronization process."""
        # Count synchronized blocks
        synced_count = sum(1 for block in self.blocks if block.is_positioned())

        QMessageBox.information(
            self,
            "Sincronización Completada",
            f"Has sincronizado {synced_count} de {len(self.blocks)} bloques.\n\n"
            "Los timings se han guardado en el proyecto.",
        )

        # Emit signal with updated model (do this before cleanup)
        self.sync_completed.emit(self.blocks_model)

        # Clean up all resources before closing
        self._cleanup_resources()

        self.accept()

    def _cleanup_resources(self):
        """Clean up all resources before closing the dialog."""
        # Stop all timers first to prevent any callbacks - disconnect signals first
        if self.position_timer:
            try:
                self.position_timer.timeout.disconnect()
            except (TypeError, RuntimeError):
                # Signal may already be disconnected, ignore errors
                pass
            if self.position_timer.isActive():
                self.position_timer.stop()

        if self.sync_wait_timer:
            try:
                self.sync_wait_timer.timeout.disconnect()
            except (TypeError, RuntimeError):
                # Signal may already be disconnected, ignore errors
                pass
            if self.sync_wait_timer.isActive():
                self.sync_wait_timer.stop()

        if self.word_sync_wait_timer:
            try:
                self.word_sync_wait_timer.timeout.disconnect()
            except (TypeError, RuntimeError):
                # Signals may already be disconnected, ignore errors
                pass
            if self.word_sync_wait_timer.isActive():
                self.word_sync_wait_timer.stop()

        if self.countdown_timer:
            try:
                self.countdown_timer.timeout.disconnect()
            except (TypeError, RuntimeError):
                # Signal may already be disconnected, ignore errors
                pass
            if self.countdown_timer.isActive():
                self.countdown_timer.stop()

        # Stop media player - disconnect signals first to prevent segfaults
        if self.media_player:
            try:
                # Disconnect all signals before cleanup
                self.media_player.durationChanged.disconnect()
            except (TypeError, RuntimeError):
                # Signals may already be disconnected, ignore errors
                pass

            try:
                if (
                    self.media_player.playbackState()
                    != QMediaPlayer.PlaybackState.StoppedState
                ):
                    self.media_player.stop()
                self.media_player.setSource(QUrl())
            except (RuntimeError, AttributeError):
                # Media player may already be destroyed, ignore errors
                pass

        # Disconnect timeline widget signals
        if self.timeline_widget:
            try:
                self.timeline_widget.seek_requested.disconnect()
                self.timeline_widget.timeline_clicked.disconnect()
                self.timeline_widget.block_timing_changed.disconnect()
                self.timeline_widget.block_selected.disconnect()
            except (TypeError, RuntimeError):
                # Signals may already be disconnected, ignore errors
                pass

        # Clean up waveform loader thread in timeline widget
        # This is critical - the thread might try to emit signals after dialog closes
        if (
            hasattr(self.timeline_widget, "_waveform_loader")
            and self.timeline_widget._waveform_loader
        ):
            loader = self.timeline_widget._waveform_loader
            # Disconnect signals first to prevent callbacks
            try:
                loader.waveform_loaded.disconnect()
                loader.loading_failed.disconnect()
            except (TypeError, RuntimeError):
                # Signals may already be disconnected, ignore errors
                pass

            # Stop the thread if it's running
            if loader.isRunning():
                loader.quit()
                # Wait for thread to finish, but don't block indefinitely
                if not loader.wait(1000):  # Wait up to 1 second
                    # Thread didn't finish in time, terminate it
                    loader.terminate()
                    loader.wait(500)  # Wait a bit more after termination

            # Clean up the thread reference
            loader.deleteLater()
            self.timeline_widget._waveform_loader = None

        # Process events to ensure cleanup completes and thread cleanup happens
        from PyQt6.QtWidgets import QApplication

        QApplication.processEvents()

    def _cancel_sync(self):
        """Cancel synchronization without saving."""
        # Clean up all resources before closing
        self._cleanup_resources()

        # Don't emit signal - just close
        self.reject()

    def _close_dialog(self):
        """Close the dialog with confirmation."""
        if self.current_block_index < len(self.blocks):
            # Count actually synced blocks (not just current index)
            synced_count = sum(1 for block in self.blocks if block.is_positioned())
            reply = QMessageBox.question(
                self,
                "Cerrar Sincronización",
                "¿Estás seguro de que quieres cerrar?\n\n"
                f"Has sincronizado {synced_count} de {len(self.blocks)} bloques.\n"
                "El progreso se guardará.",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            )

            if reply == QMessageBox.StandardButton.No:
                return

        # Emit signal with current state to save progress (do this before cleanup)
        self.sync_completed.emit(self.blocks_model)

        # Clean up all resources before closing
        self._cleanup_resources()

        self.reject()

    def keyPressEvent(self, event: QKeyEvent):
        """Handle key press events."""
        if event.key() == Qt.Key.Key_Space:
            # Space key - mark start or end (only when sync is active)
            if self.word_sync_mode:
                # Word sync mode - ESPACIO works in all stages (same as block mode)
                if self.word_sync_state == "synced":
                    # Word is already synced, ignore space key
                    return
                elif self.word_sync_state == "idle":
                    # Allow space to start sync (same as clicking button)
                    self._on_mark_button_clicked()
                elif self.word_sync_state == "waiting":
                    # Don't allow space during countdown
                    return
                elif self.word_sync_state == "mark_start":
                    self._mark_start()
                elif self.word_sync_state == "mark_end":
                    self._mark_end()
            else:
                # Block sync mode - ESPACIO works in all stages
                if self.sync_state == "synced":
                    # Block is already synced, ignore space key
                    return
                elif self.sync_state == "idle":
                    # Allow space to start sync (same as clicking button)
                    self._on_mark_button_clicked()
                elif self.sync_state == "waiting":
                    # Don't allow space during countdown
                    return
                elif self.sync_state == "mark_start":
                    self._mark_start()
                elif self.sync_state == "mark_end":
                    self._mark_end()
        elif event.key() == Qt.Key.Key_Return or event.key() == Qt.Key.Key_Enter:
            # Enter key - save and next
            if self.word_sync_mode:
                # Word sync mode: save word if both markers are set
                if (
                    self.current_word_start is not None
                    and self.current_word_end is not None
                ):
                    self._save_current_word()
            else:
                # Block sync mode
                if self.next_button.isEnabled():
                    self._save_and_next()
        elif event.key() == Qt.Key.Key_Escape:
            # Escape key - close
            self._close_dialog()
        elif event.key() == Qt.Key.Key_P or event.key() == Qt.Key.Key_K:
            # P or K key - toggle playback
            self._toggle_playback()
        elif event.key() == Qt.Key.Key_Backspace or event.key() == Qt.Key.Key_Z:
            # Backspace or Z key - go back
            self._go_back()
        elif event.key() == Qt.Key.Key_R:
            # R key - restart block
            self._restart_block()
        elif event.key() == Qt.Key.Key_S:
            # S key - skip block
            self._skip_block()
        elif event.key() == Qt.Key.Key_BracketLeft or event.key() == Qt.Key.Key_Minus:
            # [ or - key - decrease speed
            self._decrease_speed()
        elif event.key() == Qt.Key.Key_BracketRight or event.key() == Qt.Key.Key_Plus:
            # ] or + key - increase speed
            self._increase_speed()
        elif event.key() == Qt.Key.Key_Left:
            # Left arrow - seek backward 5 seconds
            current_pos = self.media_player.position() / 1000.0
            self._seek_to(max(0, current_pos - 5.0))
        elif event.key() == Qt.Key.Key_Right:
            # Right arrow - seek forward 5 seconds
            current_pos = self.media_player.position() / 1000.0
            duration = self.media_player.duration() / 1000.0
            self._seek_to(min(duration, current_pos + 5.0))
        else:
            super().keyPressEvent(event)

    def closeEvent(self, event):
        """Handle dialog close event."""
        # Check if there's unsaved progress
        has_unsaved_progress = False
        if self.current_start_time is not None or self.current_end_time is not None:
            # User has marked start or end but hasn't saved
            has_unsaved_progress = True
        elif self.current_block_index < len(self.blocks):
            # Not all blocks are synced
            synced_count = sum(1 for block in self.blocks if block.is_positioned())
            if synced_count > 0:
                has_unsaved_progress = True

        if has_unsaved_progress:
            # Ask user if they want to save progress
            reply = QMessageBox.question(
                self,
                "Cerrar Sincronización",
                "¿Deseas guardar el progreso antes de cerrar?\n\n"
                f"Has sincronizado {sum(1 for b in self.blocks if b.is_positioned())} de {len(self.blocks)} bloques.",
                QMessageBox.StandardButton.Yes
                | QMessageBox.StandardButton.No
                | QMessageBox.StandardButton.Cancel,
                QMessageBox.StandardButton.Yes,
            )

            if reply == QMessageBox.StandardButton.Cancel:
                # User cancelled, don't close
                event.ignore()
                return
            elif reply == QMessageBox.StandardButton.Yes:
                # Save progress before closing
                # Emit signal to save progress (do this before cleanup)
                self.sync_completed.emit(self.blocks_model)

        # Clean up resources
        self._cleanup_resources()

        super().closeEvent(event)

    def eventFilter(self, obj, event):
        """Filter events to restrict timeline editing to current block only."""
        if obj == self.timeline_widget:
            # In word sync mode, allow editing any word block
            if self.word_sync_mode:
                # Allow all word block editing
                return super().eventFilter(obj, event)

            # In block sync mode, only allow editing current block
            if event.type() == QEvent.Type.MouseButtonPress:
                if event.button() == Qt.MouseButton.LeftButton:
                    # Check if clicking on a block
                    x = event.position().x()
                    y = event.position().y()
                    block_info = self.timeline_widget._find_block_at_position(x, y)
                    if block_info:
                        block, _, _, _ = block_info
                        # Only allow editing current block
                        if self.current_block_index < len(self.blocks):
                            current_block = self.blocks[self.current_block_index]
                            if block.id != current_block.id:
                                # Not current block, prevent editing
                                return True  # Consume the event
        return super().eventFilter(obj, event)
