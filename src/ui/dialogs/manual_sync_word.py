"""Word-sync helpers and mixin for ManualSyncDialog.

Pure model/HTML helpers are unit-tested; UI mode enter/exit lives in the mixin.
"""

from __future__ import annotations

import re

from PyQt6.QtMultimedia import QMediaPlayer
from PyQt6.QtWidgets import QApplication, QMessageBox

from src.models import LyricBlock, LyricsModel, WordTiming
from src.utils.theme import get_color


def build_word_blocks_model(
    block: LyricBlock, word_timings: list[WordTiming]
) -> LyricsModel:
    """Build a temporary LyricsModel with one block per word for timeline UI."""
    word_blocks_model = LyricsModel()
    words = block.get_words()

    for i, word in enumerate(words):
        if i < len(word_timings) and word_timings[i] is not None:
            word_timing = word_timings[i]
            word_blocks_model.add_block(
                text=word,
                start_time=word_timing.start_time,
                end_time=word_timing.end_time,
            )
        else:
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

    return word_blocks_model


def apply_timings_to_word_blocks_model(
    word_blocks_model: LyricsModel,
    block: LyricBlock,
    word_timings: list[WordTiming],
) -> None:
    """Update word-block timings in-place from ``word_timings``."""
    word_blocks = word_blocks_model.get_blocks()
    for i, word_block in enumerate(word_blocks):
        if i < len(word_timings):
            word_timing = word_timings[i]
            word_blocks_model.update_block(
                word_block.id,
                start_time=word_timing.start_time,
                end_time=word_timing.end_time,
            )
        else:
            word_blocks_model.update_block(
                word_block.id,
                start_time=block.start_time,
                end_time=block.start_time + 0.1,
            )


def highlight_word_in_block_html(block_text: str, current_word_index: int) -> str:
    """Return HTML with the current word highlighted."""
    words_list = re.findall(r"\S+", block_text)
    highlighted_words = []
    for i, word in enumerate(words_list):
        if i == current_word_index:
            highlighted_words.append(
                f'<span style="background-color: #4d6d4d; padding: 2px 5px; border-radius: 3px; color: white; text-shadow: -1px -1px 0 #000, 1px -1px 0 #000, -1px 1px 0 #000, 1px 1px 0 #000;">{word}</span>'
            )
        else:
            highlighted_words.append(word)
    return " ".join(highlighted_words)


def upsert_word_timing(
    word_timings: list[WordTiming],
    index: int,
    word: str,
    start_time: float,
    end_time: float,
) -> list[WordTiming]:
    """Insert or replace a WordTiming at ``index``; returns the same list."""
    word_timing = WordTiming(word=word, start_time=start_time, end_time=end_time)
    if index < len(word_timings):
        word_timings[index] = word_timing
    else:
        word_timings.append(word_timing)
    return word_timings


class WordSyncMixin:
    """Word-by-word sync mode for ManualSyncDialog."""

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
        word_blocks_model = build_word_blocks_model(block, self.word_timings)
        self.word_blocks_model = word_blocks_model
        self.timeline_widget.update_blocks(word_blocks_model)
        self.timeline_widget.update()

    def _update_word_blocks_model(self):
        """Update the word blocks model with current word timings."""
        if not self.word_blocks_model or self.current_block_index >= len(self.blocks):
            return

        block = self.blocks[self.current_block_index]
        apply_timings_to_word_blocks_model(
            self.word_blocks_model, block, self.word_timings
        )
        self.timeline_widget.update()

    def _show_current_word(self):
        """Show the current word to synchronize."""
        if not self.word_sync_mode or not self.words:
            return

        if self.current_word_index >= len(self.words):
            self._end_word_sync_mode()
            return

        block = self.blocks[self.current_block_index]
        current_word = self.words[self.current_word_index]

        synced_count = len(self.word_timings)
        total_words = len(self.words)
        self.progress_label.setText(
            self.tr("Word %1 of %2 (%3 synced) - Block %4")
            .replace("%1", str(self.current_word_index + 1))
            .replace("%2", str(total_words))
            .replace("%3", str(synced_count))
            .replace("%4", str(self.current_block_index + 1))
        )

        self.word_block_text_label.setText(
            highlight_word_in_block_html(block.text, self.current_word_index)
        )
        self.current_word_label.setText(current_word)

        if self.current_word_index < len(self.word_timings):
            existing_timing = self.word_timings[self.current_word_index]
            self.current_word_start = existing_timing.start_time
            self.current_word_end = existing_timing.end_time
            self.word_sync_state = "synced"
        else:
            self.current_word_start = None
            self.current_word_end = None
            self.word_sync_state = "idle"

        self._update_word_button_states()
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
        upsert_word_timing(
            self.word_timings,
            self.current_word_index,
            current_word,
            self.current_word_start,
            self.current_word_end,
        )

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
        self.word_sync_state = "idle"

        self._show_current_word()

