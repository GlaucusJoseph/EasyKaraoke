"""Non-modal editor for the word timings of one lyric block."""

from __future__ import annotations

import re
from typing import Optional

from PyQt6.QtCore import QEvent, QSize, Qt, pyqtSignal
from PyQt6.QtWidgets import (
    QHBoxLayout,
    QLabel,
    QPushButton,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from src.core.review import accept_word, is_dubious
from src.core.timing_ops import distribute_syllables_evenly, distribute_words_evenly
from src.core.word_blocks import (
    build_word_blocks_model,
    word_timings_from_block_model,
)
from src.models import LyricBlock, WordTiming
from src.ui.components.timeline_widget.timeline_widget import TimelineWidget
from src.utils.theme import get_color


def _tool(icon_name: str, *, text_beside: bool = False) -> QToolButton:
    from src.ui.icons import icon

    button = QToolButton()
    button.setIcon(icon(icon_name))
    button.setIconSize(QSize(16, 16))
    if text_beside:
        button.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
    else:
        button.setProperty("iconButton", True)
    return button


def highlight_word_in_block_html(block_text: str, current_word_index: int) -> str:
    """Return HTML with the current word highlighted."""
    words = re.findall(r"\S+", block_text)
    highlighted = []
    for index, word in enumerate(words):
        if index == current_word_index:
            highlighted.append(
                f'<span style="background-color: #4d6d4d; padding: 2px 5px; '
                f'border-radius: 3px; color: white; text-shadow: -1px -1px 0 #000, '
                f'1px -1px 0 #000, -1px 1px 0 #000, 1px 1px 0 #000;">{word}</span>'
            )
        else:
            highlighted.append(word)
    return " ".join(highlighted)


def format_word_time(seconds: float) -> str:
    """Format seconds as ``mm:ss.mmm`` for the panel header."""
    total_milliseconds = max(0, round(float(seconds) * 1000))
    minutes, remainder = divmod(total_milliseconds, 60_000)
    seconds_part, milliseconds = divmod(remainder, 1000)
    return f"{minutes:02d}:{seconds_part:02d}.{milliseconds:03d}"


def word_count_mismatch(block: LyricBlock) -> bool:
    """Return whether existing word timings violate invariant I4."""
    return bool(block.word_timings) and len(block.word_timings) != len(block.get_words())


class WordTimingsPanel(QWidget):
    """Non-modal word-level editor for a single block (plan 8.2).

    Shares the app PlaybackCoordinator; owns no media player. Emits an intent
    signal and lets MainWindow persist through the undo stack.
    """

    word_timings_committed = pyqtSignal(int, object)
    # block id, word index: Auto-Sync that word's syllables.
    word_syllables_resync_requested = pyqtSignal(int, int)
    next_dubious_requested = pyqtSignal()
    closed = pyqtSignal()

    def __init__(self, *, playback, parent=None) -> None:
        super().__init__(parent)
        self.playback = playback
        self._block: Optional[LyricBlock] = None
        self._media_duration = 0.0
        self._auto_snapshot: Optional[tuple[WordTiming, ...]] = None
        self._range_playback_requested = False
        self._saved_playback_rate: Optional[float] = None

        self._build_ui()
        self._connect_playback()

    def _build_ui(self) -> None:
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(4)

        top_row = QHBoxLayout()
        self.header_label = QLabel()
        self.header_label.setProperty("muted", True)
        top_row.addWidget(self.header_label, 1)
        layout.addLayout(top_row)

        self.warning_label = QLabel()
        self.warning_label.setStyleSheet(f"color: {get_color('alert_warning')};")
        self.warning_label.setWordWrap(True)
        self.warning_label.hide()
        layout.addWidget(self.warning_label)

        self.timeline_widget = TimelineWidget(
            parent=self,
            show_word_blocks=True,
            word_blocks_selectable=True,
        )
        # One transport only: the main player. The phrase button replays the block.
        self.timeline_widget.controls_widget.hide()
        layout.addWidget(self.timeline_widget, 1)

        self.play_phrase_button = _tool("play", text_beside=True)
        self.next_dubious_button = _tool("next_alert", text_beside=True)
        self.accept_button = _tool("check", text_beside=True)
        self.distribute_button = _tool("distribute")
        self.reset_button = _tool("reset")
        self.clear_button = _tool("trash")
        # The surrounding panel has its own close (X); kept for API compatibility.
        self.close_button = QPushButton(self.tr("Close"))
        self.close_button.hide()
        top_row.addWidget(self.play_phrase_button)
        top_row.addWidget(self.next_dubious_button)
        top_row.addWidget(self.accept_button)
        top_row.addSpacing(8)
        for button in (self.distribute_button, self.reset_button, self.clear_button):
            top_row.addWidget(button)
        self.play_phrase_button.setText(self.tr("Play phrase"))
        self.next_dubious_button.setText(self.tr("Next dubious word (F8)"))
        self.accept_button.setText(self.tr("Accept word"))
        self.distribute_button.setText(self.tr("Distribute evenly"))
        self.reset_button.setText(self.tr("Restore (Auto-sync)"))
        self.clear_button.setText(self.tr("Clear word timings"))
        for button in (self.distribute_button, self.reset_button, self.clear_button):
            button.setToolTip(button.text())
        self.play_phrase_button.clicked.connect(self._play_block)

        self.next_dubious_button.clicked.connect(self.next_dubious_requested.emit)
        self.accept_button.clicked.connect(self._accept_words)
        self.distribute_button.clicked.connect(self._distribute_words)
        self.reset_button.clicked.connect(self._restore_auto_snapshot)
        self.clear_button.clicked.connect(self._clear_word_timings)
        self.close_button.clicked.connect(self._close_requested)
        self.timeline_widget.block_timing_committed.connect(
            self._on_timeline_timing_committed
        )
        self.timeline_widget.word_syllables_resync_requested.connect(
            self._on_word_syllables_resync_requested
        )
        self.timeline_widget.word_syllables_even_requested.connect(
            self._on_word_syllables_even_requested
        )

    def changeEvent(self, event: QEvent) -> None:
        """Retranslate persistent panel labels when the app language changes."""
        if event.type() == QEvent.Type.LanguageChange:
            self._retranslate_ui()
        super().changeEvent(event)

    def _retranslate_ui(self) -> None:
        """Refresh button and current-block labels after a language change."""
        self.next_dubious_button.setText(self.tr("Next dubious word (F8)"))
        self.accept_button.setText(self.tr("Accept word"))
        self.distribute_button.setText(self.tr("Distribute evenly"))
        self.reset_button.setText(self.tr("Restore (Auto-sync)"))
        self.clear_button.setText(self.tr("Clear word timings"))
        self.close_button.setText(self.tr("Close"))
        for button in (self.distribute_button, self.reset_button, self.clear_button):
            button.setToolTip(button.text())
        play_phrase = self.__dict__.get("play_phrase_button")
        if play_phrase is not None:
            play_phrase.setText(self.tr("Play phrase"))
        self._update_block_labels()

    def _connect_playback(self) -> None:
        self.playback.position_changed.connect(self.timeline_widget.set_playhead_position)
        self.playback.duration_changed.connect(self.timeline_widget.set_duration)
        self.playback.position_changed.connect(self._on_playback_position_changed)
        self.timeline_widget.seek_requested.connect(self._seek_in_block)
        self.timeline_widget.transport_play_requested.connect(self._play_block)
        self.timeline_widget.transport_pause_requested.connect(self._pause_block)
        self.timeline_widget.transport_stop_requested.connect(self._stop_block)
        self.timeline_widget.transport_rate_requested.connect(self.playback.set_rate)

    def open_for_block(
        self,
        block: LyricBlock,
        *,
        media_duration: float,
        focus_word_index: Optional[int] = None,
    ) -> None:
        """Show the supplied block without mutating its persisted timings."""
        self._block = block
        self._media_duration = max(0.0, float(media_duration))
        self._range_playback_requested = False
        # Slow playback is only a starting point when the panel opens; refreshes
        # after each edit (or switching blocks) keep the speed the user picked.
        just_opened = self._saved_playback_rate is None
        if just_opened:
            self._saved_playback_rate = self.playback.rate()
        self._auto_snapshot = (
            tuple(block.word_timings) if block.timing_source == "auto" else None
        )

        self._update_block_labels()
        self.reset_button.setEnabled(self._auto_snapshot is not None)
        self.clear_button.setEnabled(bool(block.word_timings))

        self.timeline_widget.set_duration(self._media_duration)
        self.timeline_widget.set_word_sync_mode(
            enabled=True,
            show_word_blocks=True,
            word_blocks_selectable=True,
        )
        self.timeline_widget.set_restricted_time_range(
            block.start_time, block.end_time
        )
        self.timeline_widget.zoom_to_time_range(
            block.start_time, block.end_time, padding=0.0
        )
        self.timeline_widget.update_blocks(
            build_word_blocks_model(block, list(block.word_timings))
        )
        # update_blocks recalculates the timeline's minimum and may otherwise
        # clip the positioned word row below the drawing area's controls.
        self.timeline_widget.setMinimumHeight(170)
        if just_opened:
            self.timeline_widget.set_playback_speed(0.25)
        if focus_word_index is not None:
            word_model = self.timeline_widget.get_blocks_model()
            word_blocks = word_model.get_blocks() if word_model else []
            if 0 <= int(focus_word_index) < len(word_blocks):
                self.timeline_widget.select_block(word_blocks[int(focus_word_index)].id)

    def _update_block_labels(self) -> None:
        """Refresh the header and warning for the currently edited block."""
        if self._block is None:
            self.header_label.clear()
            self.warning_label.clear()
            return
        words = self._block.get_words()
        count_label = self.tr("Words: %1/%2").replace("%1", str(len(self._block.word_timings)))
        count_label = count_label.replace("%2", str(len(words)))
        self.header_label.setText(
            f"{self._elided_text(self._block.text)}    "
            f"{format_word_time(self._block.start_time)} – "
            f"{format_word_time(self._block.end_time)}    {count_label}"
        )
        self.warning_label.setText(
            self.tr(
                "The text and word timings do not match. "
                "Use “Distribute evenly” to repair them."
            )
        )
        self.warning_label.setVisible(word_count_mismatch(self._block))

    def clear(self) -> None:
        """Clear the panel state and its temporary word model."""
        self._block = None
        self._auto_snapshot = None
        self._range_playback_requested = False
        if self._saved_playback_rate is not None:
            self.playback.set_rate(self._saved_playback_rate)
            self._saved_playback_rate = None
        self.warning_label.hide()
        self.header_label.clear()
        self.reset_button.setEnabled(False)
        self.clear_button.setEnabled(False)
        self.timeline_widget.clear_blocks()
        self.timeline_widget.set_restricted_time_range(None, None)
        self.timeline_widget.set_word_sync_mode(
            enabled=False,
            show_word_blocks=True,
            word_blocks_selectable=True,
        )

    def current_block_id(self) -> Optional[int]:
        """Return the block currently edited by the panel."""
        return self._block.id if self._block is not None else None

    def _elided_text(self, text: str) -> str:
        metrics = self.header_label.fontMetrics()
        return metrics.elidedText(text, Qt.TextElideMode.ElideRight, 360)

    def _seek_in_block(self, position: float) -> None:
        if self._block is None:
            return
        clamped = max(
            self._block.start_time,
            min(float(position), self._block.end_time),
        )
        self.playback.seek(clamped)

    def _play_block(self) -> None:
        if self._block is None:
            return
        self._range_playback_requested = True
        self.playback.seek(self._block.start_time)
        self.playback.play()

    def _pause_block(self) -> None:
        self._range_playback_requested = False
        self.playback.pause()

    def _stop_block(self) -> None:
        self._range_playback_requested = False
        self.playback.pause()
        if self._block is not None:
            self.playback.seek(self._block.start_time)

    def _on_playback_position_changed(self, position: float) -> None:
        if (
            self._block is not None
            and self._range_playback_requested
            and position >= self._block.end_time
        ):
            self._range_playback_requested = False
            self.playback.pause()

    def _emit_timings(self, timings: tuple[WordTiming, ...]) -> None:
        if self._block is None:
            return
        self.word_timings_committed.emit(self._block.id, timings)

    def _on_timeline_timing_committed(
        self, _word_block_id: int, _start_time: float, _end_time: float
    ) -> None:
        if self._block is None:
            return
        model = self.timeline_widget.get_blocks_model()
        if model is None:
            return
        timings = word_timings_from_block_model(
            model, self._block.get_words(), tuple(self._block.word_timings)
        )
        self._emit_timings(timings)

    def _accept_words(self) -> None:
        """Confirm the selected word (or every dubious word of the block)."""
        if self._block is None or not self._block.word_timings:
            return
        timings = tuple(self._block.word_timings)
        selected = self.timeline_widget.get_selected_block_id()
        word_model = self.timeline_widget.get_blocks_model()
        word_ids = [b.id for b in word_model.get_blocks()] if word_model else []
        if selected in word_ids:
            indices = [word_ids.index(selected)]
        else:
            indices = [i for i, w in enumerate(timings) if is_dubious(w)]
        for index in indices:
            if index < len(timings):
                timings = accept_word(timings, index)
        self._emit_timings(timings)

    def _word_index(self, word_block_id: int) -> Optional[int]:
        """Index in the block of the word drawn as ``word_block_id``."""
        if self._block is None:
            return None
        word_model = self.timeline_widget.get_blocks_model()
        word_ids = [b.id for b in word_model.get_blocks()] if word_model else []
        if word_block_id not in word_ids:
            return None
        index = word_ids.index(word_block_id)
        return index if index < len(self._block.word_timings) else None

    def _on_word_syllables_resync_requested(self, word_block_id: int) -> None:
        index = self._word_index(word_block_id)
        if index is not None:
            self.word_syllables_resync_requested.emit(self._block.id, index)

    def _on_word_syllables_even_requested(self, word_block_id: int) -> None:
        index = self._word_index(word_block_id)
        if index is None:
            return
        timings = list(self._block.word_timings)
        timings[index] = distribute_syllables_evenly(timings[index])
        self._emit_timings(tuple(timings))

    def _distribute_words(self) -> None:
        if self._block is None:
            return
        self._emit_timings(
            distribute_words_evenly(
                self._block.get_words(),
                start=self._block.start_time,
                end=self._block.end_time,
            )
        )

    def _restore_auto_snapshot(self) -> None:
        if self._auto_snapshot is not None:
            self._emit_timings(self._auto_snapshot)

    def _clear_word_timings(self) -> None:
        if self._block is not None:
            self._emit_timings(())

    def _close_requested(self) -> None:
        self.closed.emit()
