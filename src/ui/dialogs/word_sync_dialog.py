"""Dialog for word-by-word synchronization of lyrics."""

import re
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
)

from src.models import LyricBlock, WordTiming


class WordSyncDialog(QDialog):
    """Dialog for synchronizing words within a block."""

    # Signal emitted when word synchronization is complete
    word_sync_completed = pyqtSignal(LyricBlock)

    def __init__(
        self,
        parent=None,
        block: Optional[LyricBlock] = None,
        audio_file: Optional[str] = None,
    ):
        """Initialize the word sync dialog.

        Args:
            parent: Parent widget
            block: The block to synchronize words for
            audio_file: Path to audio file for playback
        """
        super().__init__(parent)
        self.setWindowTitle(
            self.tr("Word-by-Word Sync - Block %1").replace("%1", str(block.id if block else "N/A"))
        )
        self.setModal(True)
        self.setMinimumSize(900, 600)

        if not block or not block.is_positioned():
            QMessageBox.warning(
                self,
                self.tr("Error"),
                self.tr("Block must have start and end timings before syncing words."),
            )
            self.reject()
            return

        self.block = block
        self.audio_file = audio_file
        self.words = self.block.get_words()
        self.current_word_index = 0

        # Word timings state
        self.word_timings: list[WordTiming] = []
        self.current_word_start: Optional[float] = None
        self.current_word_end: Optional[float] = None

        # Media player
        self.media_player = QMediaPlayer()
        self.audio_output = QAudioOutput()
        self.media_player.setAudioOutput(self.audio_output)

        # Timer for position updates
        self.position_timer = QTimer()
        self.position_timer.timeout.connect(self._update_position)
        self.position_timer.setInterval(50)  # Update every 50ms

        self._setup_ui()
        self._connect_signals()

        # Load audio file
        if audio_file:
            self._load_audio(audio_file)

        # Load existing word timings if any
        if self.block.word_timings:
            self.word_timings = self.block.word_timings.copy()
            # Find first unsynced word
            if len(self.word_timings) < len(self.words):
                self.current_word_index = len(self.word_timings)
            else:
                self.current_word_index = 0

        # Show current word
        self._show_current_word()

    def _setup_ui(self):
        """Set up the user interface."""
        layout = QVBoxLayout()
        self.setLayout(layout)

        # Progress indicator
        self.progress_label = QLabel()
        self.progress_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.progress_label.setStyleSheet(
            "font-size: 14px; font-weight: bold; padding: 10px;"
        )
        layout.addWidget(self.progress_label)

        # Current block text (for context)
        self.block_text_label = QLabel()
        self.block_text_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.block_text_label.setWordWrap(True)
        self.block_text_label.setStyleSheet(
            "font-size: 18px; padding: 15px; "
            "background-color: #2b2b2b; border-radius: 8px; "
            "color: white;"
        )
        # Apply text outline effect using QGraphicsDropShadowEffect
        text_outline = QGraphicsDropShadowEffect()
        text_outline.setColor(QColor(0, 0, 0, 255))
        text_outline.setBlurRadius(1)
        text_outline.setOffset(0, 0)
        self.block_text_label.setGraphicsEffect(text_outline)
        layout.addWidget(self.block_text_label)

        # Current word (large and highlighted)
        self.word_label = QLabel()
        self.word_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.word_label.setStyleSheet(
            "font-size: 32px; font-weight: bold; padding: 30px; "
            "background-color: #3d5f3d; border-radius: 10px; min-height: 120px; "
            "color: white;"
        )
        # Apply text outline effect using QGraphicsDropShadowEffect
        text_outline = QGraphicsDropShadowEffect()
        text_outline.setColor(QColor(0, 0, 0, 255))
        text_outline.setBlurRadius(1)
        text_outline.setOffset(0, 0)
        self.word_label.setGraphicsEffect(text_outline)
        layout.addWidget(self.word_label)

        # Time display
        self.time_label = QLabel("0:00.000 / 0:00.000")
        self.time_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.time_label.setStyleSheet(
            "font-size: 16px; font-family: monospace; padding: 10px;"
        )
        layout.addWidget(self.time_label)

        # Playback controls
        controls_layout = QHBoxLayout()

        self.play_button = QPushButton("▶ " + self.tr("Play"))
        self.play_button.setMinimumHeight(40)
        self.play_button.clicked.connect(self._toggle_playback)
        controls_layout.addWidget(self.play_button)

        # Seek to block start button
        self.seek_start_button = QPushButton("⏮ " + self.tr("Go to Block Start"))
        self.seek_start_button.setMinimumHeight(40)
        self.seek_start_button.clicked.connect(self._seek_to_block_start)
        controls_layout.addWidget(self.seek_start_button)

        layout.addLayout(controls_layout)

        # Marker controls
        marker_layout = QHBoxLayout()

        self.mark_start_button = QPushButton("⬤ " + self.tr("Mark Start (SPACE)"))
        self.mark_start_button.setMinimumHeight(50)
        self.mark_start_button.setStyleSheet(
            "background-color: #2d5f2d; font-size: 14px; font-weight: bold;"
        )
        self.mark_start_button.clicked.connect(self._mark_start)
        marker_layout.addWidget(self.mark_start_button)

        self.mark_end_button = QPushButton("⬤ " + self.tr("Mark End (SPACE)"))
        self.mark_end_button.setMinimumHeight(50)
        self.mark_end_button.setEnabled(False)
        self.mark_end_button.setStyleSheet(
            "background-color: #5f2d2d; font-size: 14px; font-weight: bold;"
        )
        self.mark_end_button.clicked.connect(self._mark_end)
        marker_layout.addWidget(self.mark_end_button)

        layout.addLayout(marker_layout)

        # Action controls
        action_layout = QHBoxLayout()

        self.back_button = QPushButton("← " + self.tr("Back"))
        self.back_button.setMinimumHeight(40)
        self.back_button.clicked.connect(self._go_back)
        action_layout.addWidget(self.back_button)

        self.restart_word_button = QPushButton("⟲ " + self.tr("Restart Word"))
        self.restart_word_button.setMinimumHeight(40)
        self.restart_word_button.clicked.connect(self._restart_word)
        action_layout.addWidget(self.restart_word_button)

        self.next_button = QPushButton(self.tr("Save and Next (ENTER)") + " →")
        self.next_button.setMinimumHeight(40)
        self.next_button.setEnabled(False)
        self.next_button.setStyleSheet("font-size: 14px; font-weight: bold;")
        self.next_button.clicked.connect(self._save_and_next)
        action_layout.addWidget(self.next_button)

        layout.addLayout(action_layout)

        # Status message
        self.status_label = QLabel()
        self.status_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.status_label.setStyleSheet("font-size: 12px; padding: 10px; color: #888;")
        layout.addWidget(self.status_label)

        # Keyboard shortcuts help
        self.shortcuts_label = QLabel(
            "<b>" + self.tr("Keyboard shortcuts: SPACE: Mark | ENTER: Next | P/K: Play/Pause | Backspace: Back | R: Restart | Left/Right: Seek 1s") + "</b>"
        )
        self.shortcuts_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.shortcuts_label.setWordWrap(True)
        self.shortcuts_label.setStyleSheet(
            "font-size: 10px; padding: 5px; color: #666; background-color: #1e1e1e; border-radius: 5px;"
        )
        layout.addWidget(self.shortcuts_label)

        # Close buttons
        close_layout = QHBoxLayout()

        self.cancel_button = QPushButton("✖ " + self.tr("Cancel"))
        self.cancel_button.setMinimumWidth(100)
        self.cancel_button.setMinimumHeight(35)
        self.cancel_button.setStyleSheet("background-color: #5f2d2d;")
        self.cancel_button.clicked.connect(self.reject)
        close_layout.addWidget(self.cancel_button)

        close_layout.addStretch()

        self.close_button = QPushButton("💾 " + self.tr("Save and Close"))
        self.close_button.setMinimumWidth(150)
        self.close_button.setMinimumHeight(35)
        self.close_button.clicked.connect(self._close_dialog)
        close_layout.addWidget(self.close_button)

        layout.addLayout(close_layout)

    def _connect_signals(self):
        """Connect signals."""
        self.media_player.durationChanged.connect(self._on_duration_changed)

    def _load_audio(self, file_path: str):
        """Load audio file."""
        self.media_player.setSource(QUrl.fromLocalFile(file_path))

    def _on_duration_changed(self, duration_ms: int):
        """Handle duration change."""
        pass

    def _update_position(self):
        """Update current position."""
        position_ms = self.media_player.position()
        position_sec = position_ms / 1000.0

        # Update time label
        duration_ms = self.media_player.duration()
        duration_sec = duration_ms / 1000.0

        self.time_label.setText(
            f"{self._format_time(position_sec)} / {self._format_time(duration_sec)}"
        )

        # Auto-pause when reaching block end
        if position_sec >= self.block.end_time:
            if (
                self.media_player.playbackState()
                == QMediaPlayer.PlaybackState.PlayingState
            ):
                self.media_player.pause()
                self.position_timer.stop()
                self.play_button.setText("▶ Reproducir")

    def _format_time(self, seconds: float) -> str:
        """Format time as M:SS.mmm."""
        minutes = int(seconds // 60)
        secs = int(seconds % 60)
        milliseconds = int((seconds % 1) * 1000)
        return f"{minutes}:{secs:02d}.{milliseconds:03d}"

    def _show_current_word(self):
        """Show the current word to synchronize."""
        if not self.words or self.current_word_index >= len(self.words):
            # All words synced
            self._finish_sync()
            return

        current_word = self.words[self.current_word_index]

        # Update progress
        synced_count = len(self.word_timings)
        total_words = len(self.words)
        self.progress_label.setText(
            f"Palabra {self.current_word_index + 1} de {total_words} "
            f"({synced_count} sincronizadas)"
        )

        # Update block text (highlight current word)
        # IMPORTANTE: Usar el mismo método de extracción de palabras que get_words()
        # para asegurar que el índice corresponda correctamente
        words_list = re.findall(r"\S+", self.block.text)
        highlighted_words = []
        for i, word in enumerate(words_list):
            if i == self.current_word_index:
                # Resaltar la palabra actual con HTML
                highlighted_words.append(
                    f'<span style="background-color: #4d6d4d; padding: 2px 5px; border-radius: 3px; color: white; text-shadow: -1px -1px 0 #000, 1px -1px 0 #000, -1px 1px 0 #000, 1px 1px 0 #000;">{word}</span>'
                )
            else:
                highlighted_words.append(word)
        # Usar setText con HTML habilitado (Qt automáticamente detecta HTML)
        self.block_text_label.setText(" ".join(highlighted_words))

        # Update word label
        self.word_label.setText(current_word)

        # Check if this word already has timing
        if self.current_word_index < len(self.word_timings):
            # Word already synced
            existing_timing = self.word_timings[self.current_word_index]
            self.current_word_start = existing_timing.start_time
            self.current_word_end = existing_timing.end_time
            self.status_label.setText(
                f"ℹ️ Esta palabra ya tiene timing ({self._format_time(existing_timing.start_time)} - "
                f"{self._format_time(existing_timing.end_time)}) - "
                "Presiona 'Reiniciar' para re-sincronizar"
            )
            self.status_label.setStyleSheet(
                "font-size: 12px; padding: 10px; color: #fa0; font-weight: bold;"
            )
        else:
            # Reset timing state for new word
            self.current_word_start = None
            self.current_word_end = None
            self.status_label.setText(
                "Presiona ESPACIO para marcar el inicio cuando escuches la palabra"
            )
            self.status_label.setStyleSheet(
                "font-size: 12px; padding: 10px; color: #888;"
            )

        # Update button states
        self._update_button_states()

    def _update_button_states(self):
        """Update button enabled/disabled states."""
        has_start = self.current_word_start is not None
        has_end = self.current_word_end is not None

        self.mark_start_button.setEnabled(not has_start)
        self.mark_end_button.setEnabled(has_start and not has_end)
        self.next_button.setEnabled(has_start and has_end)

    def _toggle_playback(self):
        """Toggle play/pause."""
        if self.media_player.playbackState() == QMediaPlayer.PlaybackState.PlayingState:
            self.media_player.pause()
            self.position_timer.stop()
            self.play_button.setText("▶ Reproducir")
        else:
            self.media_player.play()
            self.position_timer.start()
            self.play_button.setText("⏸ Pausa")

    def _seek_to_block_start(self):
        """Seek to the start of the current block."""
        self._seek_to(self.block.start_time)

    def _seek_to(self, position: float):
        """Seek to position in seconds."""
        self.media_player.setPosition(int(position * 1000))

    def _mark_start(self):
        """Mark start time for current word."""
        position_ms = self.media_player.position()
        position_sec = position_ms / 1000.0

        # Validate: must be within block range
        if position_sec < self.block.start_time:
            QMessageBox.warning(
                self,
                "Error",
                f"El tiempo de inicio debe ser después del inicio del bloque "
                f"({self._format_time(self.block.start_time)}).",
            )
            return

        if position_sec >= self.block.end_time:
            QMessageBox.warning(
                self,
                "Error",
                f"El tiempo de inicio debe ser antes del fin del bloque "
                f"({self._format_time(self.block.end_time)}).",
            )
            return

        self.current_word_start = position_sec
        self._update_button_states()

        time_str = self._format_time(self.current_word_start)
        self.status_label.setText(f"✓ Inicio marcado en {time_str}")
        self.status_label.setStyleSheet(
            "font-size: 12px; padding: 10px; color: #0f0; font-weight: bold;"
        )

    def _mark_end(self):
        """Mark end time for current word."""
        position_ms = self.media_player.position()
        position_sec = position_ms / 1000.0

        # Validate: must be after start
        if self.current_word_start is None:
            return

        if position_sec <= self.current_word_start:
            QMessageBox.warning(
                self, "Error", "El tiempo final debe ser mayor que el tiempo inicial."
            )
            return

        # Validate: must be within block range
        if position_sec > self.block.end_time:
            QMessageBox.warning(
                self,
                "Error",
                f"El tiempo final debe ser antes del fin del bloque "
                f"({self._format_time(self.block.end_time)}).",
            )
            return

        # Validate: minimum duration
        if position_sec - self.current_word_start < 0.05:
            QMessageBox.warning(
                self,
                "Error",
                "La palabra debe tener al menos 0.05 segundos de duración.",
            )
            return

        self.current_word_end = position_sec
        self._update_button_states()

        duration = self.current_word_end - self.current_word_start
        time_str = self._format_time(self.current_word_end)
        self.status_label.setText(
            f"✓ Fin marcado en {time_str} (duración: {duration:.2f}s)"
        )
        self.status_label.setStyleSheet(
            "font-size: 12px; padding: 10px; color: #f55; font-weight: bold;"
        )

    def _save_and_next(self):
        """Save current word timing and advance to next."""
        if self.current_word_start is None or self.current_word_end is None:
            return

        current_word = self.words[self.current_word_index]

        # Create or update word timing
        word_timing = WordTiming(
            word=current_word,
            start_time=self.current_word_start,
            end_time=self.current_word_end,
        )

        # Update or insert word timing
        if self.current_word_index < len(self.word_timings):
            # Update existing
            self.word_timings[self.current_word_index] = word_timing
        else:
            # Add new
            self.word_timings.append(word_timing)

        # Move to next word
        self.current_word_index += 1

        # Reset timing state
        self.current_word_start = None
        self.current_word_end = None

        # Show next word
        self._show_current_word()

    def _go_back(self):
        """Go back to previous action."""
        if self.current_word_end is not None:
            # Remove end marker
            self.current_word_end = None
            self._update_button_states()
        elif self.current_word_start is not None:
            # Remove start marker
            self.current_word_start = None
            self._update_button_states()
        elif self.current_word_index > 0:
            # Go to previous word
            self.current_word_index -= 1
            self._show_current_word()

    def _restart_word(self):
        """Restart current word synchronization."""
        self.current_word_start = None
        self.current_word_end = None

        # Remove word timing if exists
        if self.current_word_index < len(self.word_timings):
            self.word_timings.pop(self.current_word_index)

        self._update_button_states()
        self.status_label.setText(
            "Palabra reiniciada - Presiona ESPACIO para marcar el inicio"
        )
        self.status_label.setStyleSheet("font-size: 12px; padding: 10px; color: #fa0;")

    def _finish_sync(self):
        """Finish word synchronization."""
        # Validate all word timings
        is_valid, error_msg = self._validate_all_word_timings()

        if not is_valid:
            QMessageBox.warning(self, "Error de Validación", error_msg)
            # Go back to first invalid word
            return

        # Update block with word timings
        self.block.word_timings = self.word_timings.copy()

        QMessageBox.information(
            self,
            "Sincronización Completada",
            f"Has sincronizado {len(self.word_timings)} palabras del bloque.",
        )

        # Emit signal
        self.word_sync_completed.emit(self.block)
        self.accept()

    def _validate_all_word_timings(self) -> tuple[bool, Optional[str]]:
        """Validate all word timings."""
        if len(self.word_timings) != len(self.words):
            return (
                False,
                f"Faltan palabras por sincronizar ({len(self.word_timings)}/{len(self.words)})",
            )

        # Use block's validation method
        self.block.word_timings = self.word_timings
        is_valid, error_msg = self.block.validate_word_timings()
        return is_valid, error_msg

    def _close_dialog(self):
        """Close dialog and save word timings."""
        # Save current progress
        if self.current_word_start is not None and self.current_word_end is not None:
            # Save current word before closing
            self._save_and_next()

        # Update block with word timings
        self.block.word_timings = self.word_timings.copy()

        # Emit signal
        self.word_sync_completed.emit(self.block)
        self.accept()

    def keyPressEvent(self, event: QKeyEvent):
        """Handle key press events."""
        if event.key() == Qt.Key.Key_Space:
            if self.current_word_start is None:
                self._mark_start()
            elif self.current_word_end is None:
                self._mark_end()
        elif event.key() == Qt.Key.Key_Return or event.key() == Qt.Key.Key_Enter:
            if self.next_button.isEnabled():
                self._save_and_next()
        elif event.key() == Qt.Key.Key_P or event.key() == Qt.Key.Key_K:
            self._toggle_playback()
        elif event.key() == Qt.Key.Key_Backspace or event.key() == Qt.Key.Key_Z:
            self._go_back()
        elif event.key() == Qt.Key.Key_R:
            self._restart_word()
        elif event.key() == Qt.Key.Key_Left:
            current_pos = self.media_player.position() / 1000.0
            self._seek_to(max(self.block.start_time, current_pos - 1.0))
        elif event.key() == Qt.Key.Key_Right:
            current_pos = self.media_player.position() / 1000.0
            self._seek_to(min(self.block.end_time, current_pos + 1.0))
        else:
            super().keyPressEvent(event)

    def closeEvent(self, event):
        """Handle dialog close event - ensure proper cleanup to prevent segfaults."""
        # Stop timer - disconnect signal first
        if self.position_timer:
            try:
                self.position_timer.timeout.disconnect()
            except (TypeError, RuntimeError):
                # Signal may already be disconnected, ignore errors
                pass
            if self.position_timer.isActive():
                self.position_timer.stop()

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

        # Process any pending events to ensure cleanup completes
        from PyQt6.QtWidgets import QApplication

        QApplication.processEvents()

        # Accept the close event
        super().closeEvent(event)
