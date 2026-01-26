# 🚀 Guía de Actualizaciones - EasyKaraoke

## 📋 Tabla de Contenidos

1. [Visión General](#visión-general)
2. [Prioridades de Implementación](#prioridades-de-implementación)
3. [Actualización 1: Sincronización Palabra por Palabra](#actualización-1-sincronización-palabra-por-palabra)
4. [Actualización 2: Generación Automática de Posiciones](#actualización-2-generación-automática-de-posiciones)
5. [Actualización 3: Simulación en Vivo de Textos](#actualización-3-simulación-en-vivo-de-textos)
6. [Consideraciones Técnicas](#consideraciones-técnicas)
7. [Testing y Validación](#testing-y-validación)

---

## 🎯 Visión General

Esta guía describe la implementación de tres nuevas funcionalidades críticas para mejorar la experiencia de karaoke:

1. **Sincronización Palabra por Palabra**: Permite sincronizar cada palabra individual dentro de un bloque de texto para efectos de karaoke donde las palabras cambian de color progresivamente.

2. **Generación Automática de Posiciones**: Calcula automáticamente las posiciones verticales (arriba/abajo) para textos que comparten el mismo rango de tiempo, considerando el tamaño del bloque y la letra.

3. **Simulación en Vivo**: Muestra una vista previa en tiempo real de cómo se verán los textos en el video final, sin necesidad de generar un video completo.

---

## 📊 Prioridades de Implementación

El orden de implementación recomendado es:

1. **Sincronización Palabra por Palabra** (Prioridad Alta)
   - Base fundamental para efectos de karaoke
   - Necesaria antes de implementar efectos visuales avanzados
   - Requiere cambios en el modelo de datos

2. **Generación Automática de Posiciones** (Prioridad Media)
   - Mejora significativamente la UX
   - Depende de tener timings de bloques completos
   - Puede implementarse después de la sincronización palabra por palabra

3. **Simulación en Vivo** (Prioridad Media-Alta)
   - Mejora la experiencia de preview
   - Puede desarrollarse en paralelo con la generación automática
   - Requiere reutilizar la lógica de posicionamiento del generador de video

---

## 🔤 Actualización 1: Sincronización Palabra por Palabra

### Objetivo

Permitir que después de sincronizar un bloque de texto completo, el usuario pueda sincronizar cada palabra individual dentro de ese bloque. Esto es esencial para efectos de karaoke donde las palabras cambian de color progresivamente durante su tiempo de duración.

### Requisitos Funcionales

1. Después de sincronizar un bloque, mostrar una opción para sincronizar palabra por palabra
2. Permitir marcar inicio y fin de cada palabra individual
3. Almacenar los timings de cada palabra dentro del bloque
4. Validar que los timings de palabras estén dentro del rango del bloque
5. Permitir editar/ajustar timings de palabras individuales

### Cambios en el Modelo de Datos

#### 1.1. Extender `LyricBlock` para soportar palabras

**Archivo**: `src/models/lyrics.py`

```python
@dataclass
class WordTiming:
    """Represents timing information for a single word."""
    word: str
    start_time: float
    end_time: float

    def duration(self) -> float:
        """Get the duration of the word in seconds."""
        return max(0.0, self.end_time - self.start_time)

    def to_dict(self) -> Dict:
        """Convert to dictionary for serialization."""
        return {
            "word": self.word,
            "start_time": self.start_time,
            "end_time": self.end_time,
        }

    @classmethod
    def from_dict(cls, data: Dict) -> "WordTiming":
        """Create from dictionary."""
        return cls(
            word=data.get("word", ""),
            start_time=data.get("start_time", 0.0),
            end_time=data.get("end_time", 0.0),
        )

@dataclass
class LyricBlock:
    """Represents a single block of lyrics with timing and styling information."""

    id: int
    text: str
    start_time: float = 0.0
    end_time: float = 0.0
    group: Optional[str] = None
    styles: Dict = field(default_factory=dict)
    style_mode: str = "global"
    # NEW: Word-level timings
    word_timings: List[WordTiming] = field(default_factory=list)

    def to_dict(self) -> Dict:
        """Convert block to dictionary for serialization."""
        return {
            "id": self.id,
            "text": self.text,
            "start_time": self.start_time,
            "end_time": self.end_time,
            "group": self.group,
            "styles": self.styles,
            "style_mode": self.style_mode,
            "word_timings": [wt.to_dict() for wt in self.word_timings],  # NEW
        }

    @classmethod
    def from_dict(cls, data: Dict) -> "LyricBlock":
        """Create block from dictionary."""
        word_timings_data = data.get("word_timings", [])
        word_timings = [WordTiming.from_dict(wt) for wt in word_timings_data]

        return cls(
            id=data.get("id", 0),
            text=data.get("text", ""),
            start_time=data.get("start_time", 0.0),
            end_time=data.get("end_time", 0.0),
            group=data.get("group"),
            styles=data.get("styles", {}),
            style_mode=data.get("style_mode", "global"),
            word_timings=word_timings,  # NEW
        )

    def has_word_timings(self) -> bool:
        """Check if block has word-level timings."""
        return len(self.word_timings) > 0

    def get_words(self) -> List[str]:
        """Extract words from block text."""
        # Split by whitespace, preserving punctuation
        import re
        words = re.findall(r'\S+', self.text)
        return words

    def validate_word_timings(self) -> tuple[bool, Optional[str]]:
        """Validate that word timings are within block range and sequential.

        Returns:
            Tuple of (is_valid, error_message)
        """
        if not self.word_timings:
            return True, None

        # Check that all word timings are within block range
        for wt in self.word_timings:
            if wt.start_time < self.start_time:
                return False, f"Word '{wt.word}' starts before block start time"
            if wt.end_time > self.end_time:
                return False, f"Word '{wt.word}' ends after block end time"
            if wt.start_time >= wt.end_time:
                return False, f"Word '{wt.word}' has invalid timing (start >= end)"

        # Check that words are sequential (no overlaps, reasonable gaps)
        for i in range(len(self.word_timings) - 1):
            current = self.word_timings[i]
            next_word = self.word_timings[i + 1]

            # Allow small gaps but not large overlaps
            if next_word.start_time < current.end_time - 0.1:  # Allow 0.1s overlap max
                if next_word.start_time < current.start_time:
                    return False, f"Words are not in sequential order"

        return True, None
```

#### 1.2. Crear Dialog de Sincronización Palabra por Palabra

**Archivo**: `src/ui/dialogs/word_sync_dialog.py`

```python
"""Dialog for word-by-word synchronization of lyrics."""

from typing import Optional
from PyQt6.QtCore import Qt, QTimer, QUrl, pyqtSignal
from PyQt6.QtGui import QKeyEvent
from PyQt6.QtMultimedia import QAudioOutput, QMediaPlayer
from PyQt6.QtWidgets import (
    QDialog,
    QHBoxLayout,
    QLabel,
    QMessageBox,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from src.models import LyricsModel, LyricBlock, WordTiming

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
        self.setWindowTitle(f"Sincronización Palabra por Palabra - Bloque {block.id if block else 'N/A'}")
        self.setModal(True)
        self.setMinimumSize(900, 600)

        if not block or not block.is_positioned():
            QMessageBox.warning(
                self,
                "Error",
                "El bloque debe tener timings de inicio y fin antes de sincronizar palabras."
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
            "background-color: #2b2b2b; border-radius: 8px;"
        )
        layout.addWidget(self.block_text_label)

        # Current word (large and highlighted)
        self.word_label = QLabel()
        self.word_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.word_label.setStyleSheet(
            "font-size: 32px; font-weight: bold; padding: 30px; "
            "background-color: #3d5f3d; border-radius: 10px; min-height: 120px;"
        )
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

        self.play_button = QPushButton("▶ Reproducir")
        self.play_button.setMinimumHeight(40)
        self.play_button.clicked.connect(self._toggle_playback)
        controls_layout.addWidget(self.play_button)

        # Seek to block start button
        self.seek_start_button = QPushButton("⏮ Ir al Inicio del Bloque")
        self.seek_start_button.setMinimumHeight(40)
        self.seek_start_button.clicked.connect(self._seek_to_block_start)
        controls_layout.addWidget(self.seek_start_button)

        layout.addLayout(controls_layout)

        # Marker controls
        marker_layout = QHBoxLayout()

        self.mark_start_button = QPushButton("⬤ Marcar Inicio (ESPACIO)")
        self.mark_start_button.setMinimumHeight(50)
        self.mark_start_button.setStyleSheet(
            "background-color: #2d5f2d; font-size: 14px; font-weight: bold;"
        )
        self.mark_start_button.clicked.connect(self._mark_start)
        marker_layout.addWidget(self.mark_start_button)

        self.mark_end_button = QPushButton("⬤ Marcar Fin (ESPACIO)")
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

        self.back_button = QPushButton("← Regresar")
        self.back_button.setMinimumHeight(40)
        self.back_button.clicked.connect(self._go_back)
        action_layout.addWidget(self.back_button)

        self.restart_word_button = QPushButton("⟲ Reiniciar Palabra")
        self.restart_word_button.setMinimumHeight(40)
        self.restart_word_button.clicked.connect(self._restart_word)
        action_layout.addWidget(self.restart_word_button)

        self.next_button = QPushButton("Guardar y Avanzar (ENTER) →")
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
        shortcuts_label = QLabel(
            "<b>Atajos de teclado:</b> "
            "ESPACIO: Marcar | ENTER: Avanzar | P/K: Play/Pausa | "
            "Backspace/Z: Regresar | R: Reiniciar | ←/→: Retroceder/Avanzar 1s"
        )
        shortcuts_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        shortcuts_label.setWordWrap(True)
        shortcuts_label.setStyleSheet(
            "font-size: 10px; padding: 5px; color: #666; background-color: #1e1e1e; border-radius: 5px;"
        )
        layout.addWidget(shortcuts_label)

        # Close buttons
        close_layout = QHBoxLayout()

        self.cancel_button = QPushButton("✖ Cancelar")
        self.cancel_button.setMinimumWidth(100)
        self.cancel_button.setMinimumHeight(35)
        self.cancel_button.setStyleSheet("background-color: #5f2d2d;")
        self.cancel_button.clicked.connect(self.reject)
        close_layout.addWidget(self.cancel_button)

        close_layout.addStretch()

        self.close_button = QPushButton("💾 Guardar y Cerrar")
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
            if self.media_player.playbackState() == QMediaPlayer.PlaybackState.PlayingState:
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
        block_text_html = self.block.text
        # Simple highlighting: wrap current word in HTML
        words_list = block_text_html.split()
        highlighted_words = []
        for i, word in enumerate(words_list):
            if i == self.current_word_index:
                highlighted_words.append(f'<span style="background-color: #4d6d4d; padding: 2px 5px; border-radius: 3px;">{word}</span>')
            else:
                highlighted_words.append(word)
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
                f"({self._format_time(self.block.start_time)})."
            )
            return

        if position_sec >= self.block.end_time:
            QMessageBox.warning(
                self,
                "Error",
                f"El tiempo de inicio debe ser antes del fin del bloque "
                f"({self._format_time(self.block.end_time)})."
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
                self,
                "Error",
                "El tiempo final debe ser mayor que el tiempo inicial."
            )
            return

        # Validate: must be within block range
        if position_sec > self.block.end_time:
            QMessageBox.warning(
                self,
                "Error",
                f"El tiempo final debe ser antes del fin del bloque "
                f"({self._format_time(self.block.end_time)})."
            )
            return

        # Validate: minimum duration
        if position_sec - self.current_word_start < 0.05:
            QMessageBox.warning(
                self,
                "Error",
                "La palabra debe tener al menos 0.05 segundos de duración."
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
            f"Has sincronizado {len(self.word_timings)} palabras del bloque."
        )

        # Emit signal
        self.word_sync_completed.emit(self.block)
        self.accept()

    def _validate_all_word_timings(self) -> tuple[bool, Optional[str]]:
        """Validate all word timings."""
        if len(self.word_timings) != len(self.words):
            return False, f"Faltan palabras por sincronizar ({len(self.word_timings)}/{len(self.words)})"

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
```

#### 1.3. Integrar Dialog en ManualSyncDialog

**Archivo**: `src/ui/dialogs/manual_sync_dialog.py`

Agregar botón y lógica para abrir el dialog de sincronización palabra por palabra después de guardar un bloque:

```python
# En la clase ManualSyncDialog, después de _save_and_next:

def _save_and_next(self):
    """Save current block and advance to next."""
    # ... código existente ...

    # NEW: After saving block, ask if user wants to sync words
    if block.is_positioned():
        reply = QMessageBox.question(
            self,
            "Sincronización Palabra por Palabra",
            f"¿Deseas sincronizar las palabras de este bloque ahora?\n\n"
            f"Bloque: '{block.text[:50]}...'",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,  # Default to No to not interrupt flow
        )

        if reply == QMessageBox.StandardButton.Yes:
            # Open word sync dialog
            from src.ui.dialogs.word_sync_dialog import WordSyncDialog
            word_dialog = WordSyncDialog(
                parent=self,
                block=block,
                audio_file=self.audio_file,
            )
            word_dialog.word_sync_completed.connect(self._on_word_sync_completed)
            word_dialog.exec()

    # ... resto del código existente ...

def _on_word_sync_completed(self, block: LyricBlock):
    """Handle word synchronization completion."""
    # Block is already updated with word timings
    # Just refresh the display
    self._show_current_block()
```

#### 1.4. Actualizar SubtitleGenerator para usar Word Timings

**Archivo**: `src/core/subtitle_generator.py`

Modificar `_create_dialogue_line` para generar efectos de karaoke palabra por palabra:

```python
def _create_dialogue_line(self, block: LyricBlock) -> str:
    """Create a Dialogue line for a subtitle block."""
    # ... código existente hasta la construcción del texto ...

    # NEW: Apply word-by-word karaoke effect if word timings exist
    if block.has_word_timings() and len(block.word_timings) > 0:
        text = self._apply_karaoke_effect(block)
    else:
        # Original text handling
        text = block.text.replace("\n", "\\N")

    # ... resto del código existente ...

def _apply_karaoke_effect(self, block: LyricBlock) -> str:
    """Apply karaoke effect (word-by-word color change) to block text.

    Uses ASS karaoke tags: {\k<duration>} for each word.
    Duration is in centiseconds (1/100th of a second).

    Args:
        block: LyricBlock with word timings

    Returns:
        ASS formatted text with karaoke tags
    """
    words = block.get_words()
    word_timings = block.word_timings

    if len(words) != len(word_timings):
        # Mismatch, fall back to plain text
        logger.warning(
            f"Word count mismatch for block {block.id}, "
            f"using plain text without karaoke effect"
        )
        return block.text.replace("\n", "\\N")

    # Build text with karaoke tags
    # Format: {\k<duration>}word
    # Duration is the time until the NEXT word starts (or word end if last)
    result_parts = []

    for i, (word, timing) in enumerate(zip(words, word_timings)):
        if i < len(word_timings) - 1:
            # Not the last word: duration until next word starts
            next_timing = word_timings[i + 1]
            duration_cs = int((next_timing.start_time - timing.start_time) * 100)
        else:
            # Last word: duration until word ends
            duration_cs = int((timing.end_time - timing.start_time) * 100)

        # Add karaoke tag and word
        result_parts.append(f"{{\\k{duration_cs}}}{word}")

    # Join words with spaces and handle newlines
    result = " ".join(result_parts)
    result = result.replace("\n", "\\N")

    return result
```

### Pasos de Implementación

1. **Paso 1.1**: Extender el modelo `LyricBlock` con soporte para `WordTiming`
   - Agregar clase `WordTiming`
   - Agregar campo `word_timings` a `LyricBlock`
   - Actualizar métodos `to_dict()` y `from_dict()`
   - Agregar métodos de validación

2. **Paso 1.2**: Crear `WordSyncDialog`
   - Implementar UI similar a `ManualSyncDialog`
   - Agregar lógica de sincronización palabra por palabra
   - Implementar validaciones

3. **Paso 1.3**: Integrar en `ManualSyncDialog`
   - Agregar opción para abrir word sync después de guardar bloque
   - Conectar señales

4. **Paso 1.4**: Actualizar `SubtitleGenerator`
   - Implementar `_apply_karaoke_effect()`
   - Usar tags ASS `{\k<duration>}` para efectos de karaoke

5. **Paso 1.5**: Testing
   - Probar sincronización palabra por palabra
   - Verificar que los efectos se aplican correctamente en el video generado
   - Validar persistencia de datos

---

## 📍 Actualización 2: Generación Automática de Posiciones

### Objetivo

Después de la sincronización manual, generar automáticamente posiciones verticales (arriba/abajo) para textos que comparten el mismo rango de tiempo. Debe considerar:
- Mostrar textos antes de que oficialmente empiecen (para preparación)
- Textos de más de una línea
- Tamaño del bloque y de la letra para posicionar arriba/abajo apropiadamente

### Requisitos Funcionales

1. Detectar bloques que se solapan en tiempo
2. Calcular posiciones verticales automáticamente
3. Considerar tamaño de texto y número de líneas
4. Mostrar textos con anticipación (preview time)
5. Permitir ajuste manual después de la generación automática

### Algoritmo de Posicionamiento

#### 2.1. Crear Módulo de Posicionamiento Automático

**Archivo**: `src/core/auto_positioning.py`

```python
"""Automatic positioning module for overlapping lyric blocks."""

import logging
from typing import Dict, List, Tuple, Optional
from src.models import LyricsModel, LyricBlock

logger = logging.getLogger(__name__)

# Preview time: show text before it officially starts (in seconds)
PREVIEW_TIME = 0.5  # Show text 0.5s before start

# Vertical spacing between text blocks (as percentage of screen height)
VERTICAL_SPACING_PERCENT = 8  # 8% of screen height between blocks

class AutoPositioningEngine:
    """Engine for automatic vertical positioning of overlapping blocks."""

    def __init__(self, lyrics_model: LyricsModel, video_height: int = 1080):
        """Initialize positioning engine.

        Args:
            lyrics_model: LyricsModel with positioned blocks
            video_height: Video height in pixels (for percentage calculations)
        """
        self.lyrics_model = lyrics_model
        self.video_height = video_height

    def calculate_positions(self) -> Dict[int, Dict[str, float]]:
        """Calculate automatic positions for all positioned blocks.

        Returns:
            Dictionary mapping block_id -> {"x": percent, "y": percent}
        """
        blocks = self.lyrics_model.get_positioned_blocks()

        if not blocks:
            return {}

        # Sort blocks by start time
        sorted_blocks = sorted(blocks, key=lambda b: b.start_time)

        # Group blocks by overlapping time ranges
        time_groups = self._group_blocks_by_overlap(sorted_blocks)

        # Calculate positions for each group
        positions = {}

        for group in time_groups:
            group_positions = self._calculate_group_positions(group)
            positions.update(group_positions)

        return positions

    def _group_blocks_by_overlap(self, blocks: List[LyricBlock]) -> List[List[LyricBlock]]:
        """Group blocks that overlap in time.

        Returns:
            List of groups, where each group contains blocks that overlap
        """
        if not blocks:
            return []

        groups = []
        current_group = [blocks[0]]

        for block in blocks[1:]:
            # Check if block overlaps with any block in current group
            overlaps = False
            for existing_block in current_group:
                if self._blocks_overlap(block, existing_block):
                    overlaps = True
                    break

            if overlaps:
                # Add to current group
                current_group.append(block)
            else:
                # Start new group
                groups.append(current_group)
                current_group = [block]

        # Add last group
        if current_group:
            groups.append(current_group)

        return groups

    def _blocks_overlap(self, block1: LyricBlock, block2: LyricBlock) -> bool:
        """Check if two blocks overlap in time (considering preview time).

        Blocks overlap if:
        - block1's preview start < block2's end AND
        - block2's preview start < block1's end
        """
        block1_start = max(0.0, block1.start_time - PREVIEW_TIME)
        block1_end = block1.end_time

        block2_start = max(0.0, block2.start_time - PREVIEW_TIME)
        block2_end = block2.end_time

        return not (block1_end <= block2_start or block2_end <= block1_start)

    def _calculate_group_positions(self, group: List[LyricBlock]) -> Dict[int, Dict[str, float]]:
        """Calculate positions for a group of overlapping blocks.

        Strategy:
        1. Sort blocks by start time
        2. Assign vertical positions (y) based on order and text size
        3. Keep horizontal position (x) from block's style or default to center

        Returns:
            Dictionary mapping block_id -> {"x": percent, "y": percent}
        """
        if not group:
            return {}

        # Sort by start time
        sorted_group = sorted(group, key=lambda b: b.start_time)

        positions = {}

        # Calculate text heights for each block
        block_heights = {}
        for block in sorted_group:
            # Estimate text height based on:
            # - Number of lines
            # - Font size
            # - Some padding
            resolved_styles = self.lyrics_model.resolve_block_styles(block)
            font_size = resolved_styles.get("font_size", 48)
            num_lines = block.text.count("\n") + 1

            # Estimate height: font_size * num_lines * 1.2 (line spacing) + padding
            estimated_height = font_size * num_lines * 1.2 + 20  # 20px padding
            block_heights[block.id] = estimated_height

        # Calculate total height needed for group
        total_height = sum(block_heights.values())
        total_height += (len(sorted_group) - 1) * (self.video_height * VERTICAL_SPACING_PERCENT / 100)

        # Decide if we should position from top or bottom
        # Strategy: Use bottom if total height would exceed middle of screen
        use_bottom = total_height > (self.video_height / 2)

        if use_bottom:
            # Position from bottom (default karaoke style)
            current_y = 85  # Start at 85% from top (near bottom)

            for block in reversed(sorted_group):  # Reverse order for bottom-up
                # Get horizontal position from block style or default to center
                resolved_styles = self.lyrics_model.resolve_block_styles(block)
                position = resolved_styles.get("position", "Abajo")

                x_percent = 50  # Default center
                if isinstance(position, dict):
                    x_percent = position.get("x", 50)

                positions[block.id] = {
                    "x": x_percent,
                    "y": current_y,
                }

                # Move up for next block
                block_height_percent = (block_heights[block.id] / self.video_height) * 100
                current_y -= block_height_percent + VERTICAL_SPACING_PERCENT
                current_y = max(15, current_y)  # Don't go above 15%
        else:
            # Position from top
            current_y = 15  # Start at 15% from top

            for block in sorted_group:
                # Get horizontal position from block style or default to center
                resolved_styles = self.lyrics_model.resolve_block_styles(block)
                position = resolved_styles.get("position", "Arriba")

                x_percent = 50  # Default center
                if isinstance(position, dict):
                    x_percent = position.get("x", 50)

                positions[block.id] = {
                    "x": x_percent,
                    "y": current_y,
                }

                # Move down for next block
                block_height_percent = (block_heights[block.id] / self.video_height) * 100
                current_y += block_height_percent + VERTICAL_SPACING_PERCENT
                current_y = min(85, current_y)  # Don't go below 85%

        return positions

    def apply_positions(self, positions: Dict[int, Dict[str, float]]) -> None:
        """Apply calculated positions to blocks.

        Args:
            positions: Dictionary mapping block_id -> {"x": percent, "y": percent}
        """
        for block_id, pos in positions.items():
            block = self.lyrics_model.get_block(block_id)
            if block:
                # Update block's position in styles
                if "styles" not in block.styles:
                    block.styles = {}

                block.styles["position"] = {
                    "x": pos["x"],
                    "y": pos["y"],
                }

                # Ensure style_mode allows individual overrides
                if block.style_mode == "global":
                    block.style_mode = "individual"

                logger.debug(
                    f"Applied auto-position to block {block_id}: "
                    f"x={pos['x']}%, y={pos['y']}%"
                )
```

#### 2.2. Integrar en ManualSyncDialog

**Archivo**: `src/ui/dialogs/manual_sync_dialog.py`

Agregar opción para generar posiciones automáticamente después de completar la sincronización:

```python
# En _finish_sync o _close_dialog:

def _finish_sync(self):
    """Finish synchronization process."""
    # ... código existente ...

    # NEW: Ask if user wants to auto-generate positions
    reply = QMessageBox.question(
        self,
        "Generación Automática de Posiciones",
        "¿Deseas generar automáticamente las posiciones verticales "
        "para bloques que se solapan en tiempo?",
        QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
        QMessageBox.StandardButton.Yes,  # Default to Yes
    )

    if reply == QMessageBox.StandardButton.Yes:
        self._auto_generate_positions()

    # ... resto del código existente ...

def _auto_generate_positions(self):
    """Generate automatic positions for overlapping blocks."""
    from src.core.auto_positioning import AutoPositioningEngine

    try:
        # Create positioning engine
        engine = AutoPositioningEngine(self.blocks_model, video_height=1080)

        # Calculate positions
        positions = engine.calculate_positions()

        if not positions:
            QMessageBox.information(
                self,
                "Posicionamiento Automático",
                "No se encontraron bloques solapados para posicionar."
            )
            return

        # Apply positions
        engine.apply_positions(positions)

        # Show confirmation
        QMessageBox.information(
            self,
            "Posicionamiento Completado",
            f"Se generaron posiciones automáticas para {len(positions)} bloques.\n\n"
            "Puedes ajustar las posiciones manualmente en el panel de estilos."
        )

        # Emit signal to update UI
        self.sync_completed.emit(self.blocks_model)

    except Exception as e:
        logger.exception("Error generating automatic positions")
        QMessageBox.warning(
            self,
            "Error",
            f"Error al generar posiciones automáticas:\n{str(e)}"
        )
```

### Pasos de Implementación

1. **Paso 2.1**: Crear módulo `auto_positioning.py`
   - Implementar `AutoPositioningEngine`
   - Implementar algoritmo de agrupación por solapamiento
   - Implementar cálculo de posiciones verticales

2. **Paso 2.2**: Integrar en `ManualSyncDialog`
   - Agregar opción después de sincronización
   - Conectar con el engine

3. **Paso 2.3**: Testing
   - Probar con bloques solapados
   - Verificar que las posiciones se calculan correctamente
   - Validar que los textos no se superponen visualmente

---

## 🎬 Actualización 3: Simulación en Vivo de Textos

### Objetivo

Crear una pestaña en el video preview que muestre una simulación en tiempo real de cómo se verán los textos en el video final. Esta simulación debe:
- Mostrar un cuadro con las mismas dimensiones del video generado
- Renderizar textos en tiempo real según el tiempo de reproducción
- Usar la misma lógica de posicionamiento que el generador de video
- Ser ligera y eficiente (no generar video real)

### Requisitos Funcionales

1. Nueva pestaña en `VideoPreview` para "Simulación"
2. Widget que muestre cuadro con dimensiones del video (1920x1080 o escalado)
3. Renderizar textos en tiempo real según posición de reproducción
4. Aplicar estilos (colores, fuentes, tamaños) igual que en el video
5. Mostrar efectos (fade, slide) si están configurados
6. Sincronizar con el tiempo de reproducción del audio/video

### Implementación

#### 3.1. Crear Widget de Simulación

**Archivo**: `src/ui/components/video_preview/text_simulation_widget.py`

```python
"""Widget for real-time text simulation in video preview."""

import logging
from typing import Optional
from PyQt6.QtCore import Qt, QRectF, QTimer
from PyQt6.QtGui import QColor, QFont, QPainter, QPainterPath, QPen
from PyQt6.QtWidgets import QGraphicsScene, QGraphicsView, QWidget

from src.models import LyricsModel, LyricBlock

logger = logging.getLogger(__name__)

# Video reference resolution (same as VideoGenerator)
VIDEO_REFERENCE_WIDTH = 1920
VIDEO_REFERENCE_HEIGHT = 1080

class TextSimulationWidget(QWidget):
    """Widget that simulates text rendering in real-time."""

    def __init__(self, parent=None):
        """Initialize the simulation widget."""
        super().__init__(parent)

        self.lyrics_model: Optional[LyricsModel] = None
        self.current_time: float = 0.0
        self.video_width: int = VIDEO_REFERENCE_WIDTH
        self.video_height: int = VIDEO_REFERENCE_HEIGHT

        # Timer for updates
        self.update_timer = QTimer()
        self.update_timer.timeout.connect(self._update_display)
        self.update_timer.setInterval(33)  # ~30 FPS

        self.setMinimumSize(640, 360)  # 16:9 aspect ratio
        self.setStyleSheet("background-color: black;")

    def set_lyrics_model(self, model: LyricsModel):
        """Set the lyrics model to simulate."""
        self.lyrics_model = model
        self.update()

    def set_current_time(self, time: float):
        """Set current playback time for simulation."""
        self.current_time = time
        self.update()

    def set_video_resolution(self, width: int, height: int):
        """Set video resolution for accurate scaling."""
        if width > 0 and height > 0:
            self.video_width = width
            self.video_height = height
            self.update()

    def start_simulation(self):
        """Start the simulation timer."""
        self.update_timer.start()

    def stop_simulation(self):
        """Stop the simulation timer."""
        self.update_timer.stop()

    def _update_display(self):
        """Update the display (called by timer)."""
        self.update()

    def paintEvent(self, event):
        """Paint the simulation."""
        if not self.lyrics_model:
            return

        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setRenderHint(QPainter.RenderHint.TextAntialiasing)

        # Calculate scale to fit video dimensions in widget
        widget_width = self.width()
        widget_height = self.height()

        scale_x = widget_width / self.video_width
        scale_y = widget_height / self.video_height
        scale = min(scale_x, scale_y)  # Maintain aspect ratio

        # Calculate centered drawing area
        draw_width = self.video_width * scale
        draw_height = self.video_height * scale
        draw_x = (widget_width - draw_width) / 2
        draw_y = (widget_height - draw_height) / 2

        # Set up coordinate system
        painter.translate(draw_x, draw_y)
        painter.scale(scale, scale)

        # Draw black background (video area)
        painter.fillRect(0, 0, self.video_width, self.video_height, QColor(0, 0, 0))

        # Get blocks that should be visible at current time
        visible_blocks = self._get_visible_blocks(self.current_time)

        # Draw each visible block
        for block in visible_blocks:
            self._draw_block(painter, block, self.current_time)

    def _get_visible_blocks(self, current_time: float) -> list[LyricBlock]:
        """Get blocks that should be visible at the given time.

        Includes preview time (show before official start).
        """
        if not self.lyrics_model:
            return []

        PREVIEW_TIME = 0.5  # Show 0.5s before start

        visible = []
        blocks = self.lyrics_model.get_positioned_blocks()

        for block in blocks:
            preview_start = max(0.0, block.start_time - PREVIEW_TIME)

            if preview_start <= current_time <= block.end_time:
                visible.append(block)

        return visible

    def _draw_block(self, painter: QPainter, block: LyricBlock, current_time: float):
        """Draw a single block with styles and effects."""
        # Resolve block styles
        resolved_styles = self.lyrics_model.resolve_block_styles(block)

        # Get style properties
        text_color = QColor(resolved_styles.get("text_color", "#FFFFFF"))
        font_family = resolved_styles.get("font_family", "Arial")
        font_size = resolved_styles.get("font_size", 48)
        position = resolved_styles.get("position", "Abajo")
        effects = resolved_styles.get("effects", {})

        # Calculate position
        x, y = self._calculate_position(position, block, resolved_styles)

        # Calculate opacity (for fade effects)
        opacity = self._calculate_opacity(block, current_time, effects)

        if opacity <= 0:
            return  # Don't draw if fully transparent

        # Set font
        font = QFont(font_family, int(font_size), QFont.Weight.Bold)
        painter.setFont(font)

        # Set opacity
        painter.setOpacity(opacity)

        # Draw text with outline (matching video generator)
        text = block.text
        lines = text.split("\n")

        # Calculate line height
        fm = painter.fontMetrics()
        line_height = fm.lineSpacing()

        # Draw each line
        current_y = y
        for line in lines:
            if not line:
                current_y += line_height
                continue

            # Create text path for outline
            path = QPainterPath()
            path.addText(x, current_y, font, line)

            # Draw outline (2px black stroke)
            painter.setPen(
                QPen(QColor(0, 0, 0), 2, Qt.PenStyle.SolidLine)
            )
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawPath(path)

            # Draw fill (text color)
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(text_color)
            painter.drawPath(path)

            current_y += line_height

        # Reset opacity
        painter.setOpacity(1.0)

    def _calculate_position(
        self, position, block: LyricBlock, styles: dict
    ) -> tuple[int, int]:
        """Calculate pixel position for block text.

        Returns:
            Tuple of (x, y) in pixels (top-left corner)
        """
        # Normalize position to dict format
        if isinstance(position, dict):
            x_percent = max(0, min(100, position.get("x", 50)))
            y_percent = max(0, min(100, position.get("y", 50)))
        elif isinstance(position, (int, float)):
            x_percent = 50
            y_percent = max(0, min(100, position))
        else:
            # Preset name
            position_lower = str(position).lower()
            if "arriba" in position_lower or "top" in position_lower:
                y_percent = 15
            elif "abajo" in position_lower or "bottom" in position_lower:
                y_percent = 85
            else:  # Centro/Center
                y_percent = 50
            x_percent = 50

        # Calculate center position
        center_x = self.video_width * x_percent / 100
        center_y = self.video_height * y_percent / 100

        # Estimate text size (approximate)
        font_size = styles.get("font_size", 48)
        num_lines = block.text.count("\n") + 1
        text_width = len(block.text) * font_size * 0.6  # Rough estimate
        text_height = font_size * num_lines * 1.2

        # Convert to top-left corner
        x = int(center_x - text_width / 2)
        y = int(center_y - text_height / 2)

        # Ensure text fits in frame
        x = max(0, min(x, self.video_width - int(text_width)))
        y = max(0, min(y, self.video_height - int(text_height)))

        return (x, y)

    def _calculate_opacity(self, block: LyricBlock, current_time: float, effects: dict) -> float:
        """Calculate opacity based on fade effects."""
        opacity = 1.0

        # Fade in
        fade_in = effects.get("fade_in", {}) or {}
        if fade_in.get("enabled"):
            fade_duration = float(fade_in.get("duration", 0.5) or 0.5)
            fade_start = block.start_time
            fade_end = fade_start + fade_duration

            if fade_start <= current_time <= fade_end:
                progress = (current_time - fade_start) / fade_duration
                opacity *= max(0.0, min(1.0, progress))
            elif current_time < fade_start:
                opacity = 0.0

        # Fade out
        fade_out = effects.get("fade_out", {}) or {}
        if fade_out.get("enabled"):
            fade_duration = float(fade_out.get("duration", 0.5) or 0.5)
            fade_end = block.end_time
            fade_start = fade_end - fade_duration

            if fade_start <= current_time <= fade_end:
                progress = (fade_end - current_time) / fade_duration
                opacity *= max(0.0, min(1.0, progress))
            elif current_time > fade_end:
                opacity = 0.0

        return opacity
```

#### 3.2. Integrar en VideoPreview

**Archivo**: `src/ui/components/video_preview/video_preview.py`

Agregar pestañas y widget de simulación:

```python
# En la clase VideoPreview, modificar _setup_ui:

from PyQt6.QtWidgets import QTabWidget  # Add import
from src.ui.components.video_preview.text_simulation_widget import TextSimulationWidget

def _setup_ui(self):
    """Set up the UI."""
    layout = QVBoxLayout()
    layout.setContentsMargins(0, 0, 0, 0)
    self.setLayout(layout)

    # Create tab widget
    self.tab_widget = QTabWidget()
    layout.addWidget(self.tab_widget)

    # Tab 1: Video/Audio Preview (existing)
    self.video_tab = QWidget()
    video_tab_layout = QVBoxLayout()
    video_tab_layout.setContentsMargins(0, 0, 0, 0)
    self.video_tab.setLayout(video_tab_layout)

    # Placeholder label (existing code)
    self.placeholder_label = QLabel(
        "Video Preview\n\nCarga un archivo para comenzar"
    )
    self.placeholder_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
    self.placeholder_label.setStyleSheet(
        "color: gray; font-size: 14px; padding: 20px;"
    )
    video_tab_layout.addWidget(self.placeholder_label)

    self.tab_widget.addTab(self.video_tab, "Video")

    # Tab 2: Text Simulation (NEW)
    self.simulation_widget = TextSimulationWidget()
    self.tab_widget.addTab(self.simulation_widget, "Simulación de Textos")

    # Store reference to simulation widget
    self._simulation_widget = self.simulation_widget

# Add methods to update simulation:

def update_blocks(self, blocks_model: LyricsModel):
    """Update the lyrics model for subtitle display."""
    # Update simulation widget
    if self._simulation_widget:
        self._simulation_widget.set_lyrics_model(blocks_model)
        self._simulation_widget.set_video_resolution(*self.video_resolution)

def _on_position_changed(self, position: int):
    """Handle media player position changes."""
    position_seconds = position / 1000.0
    self.position_changed.emit(position_seconds)

    # Update simulation widget
    if self._simulation_widget:
        self._simulation_widget.set_current_time(position_seconds)

def play(self):
    """Start playback."""
    if self.media_player:
        self.media_player.play()
        self._set_play_button_state(False)
        # Start simulation
        if self._simulation_widget:
            self._simulation_widget.start_simulation()

def pause(self):
    """Pause playback."""
    if self.media_player:
        self.media_player.pause()
        self._set_play_button_state(True)
        # Stop simulation
        if self._simulation_widget:
            self._simulation_widget.stop_simulation()

def stop(self):
    """Stop playback."""
    if self.media_player:
        self.media_player.stop()
        self._set_play_button_state(True)
        # Stop simulation
        if self._simulation_widget:
            self._simulation_widget.stop_simulation()
            self._simulation_widget.set_current_time(0.0)
```

### Pasos de Implementación

1. **Paso 3.1**: Crear `TextSimulationWidget`
   - Implementar renderizado de textos
   - Implementar cálculo de posiciones (reutilizar lógica de video generator)
   - Implementar efectos básicos (fade)

2. **Paso 3.2**: Integrar en `VideoPreview`
   - Agregar pestañas
   - Conectar con reproducción
   - Sincronizar tiempo

3. **Paso 3.3**: Testing
   - Probar renderizado en tiempo real
   - Verificar que las posiciones coinciden con el video generado
   - Validar rendimiento

---

## 🔧 Consideraciones Técnicas

### Reutilización de Código

- **Posicionamiento**: Reutilizar lógica de `VideoGenerator._get_moviepy_position()` y `SubtitleGenerator._normalize_position_to_dict()`
- **Estilos**: Usar `LyricsModel.resolve_block_styles()` para consistencia
- **Validación**: Reutilizar validaciones existentes donde sea posible

### Rendimiento

- **Simulación**: Usar QTimer con intervalo de ~33ms (30 FPS) para actualizaciones suaves
- **Caché**: Cachear cálculos de posiciones cuando sea posible
- **Optimización**: Solo renderizar bloques visibles en el tiempo actual

### Compatibilidad

- **Modelo de Datos**: Asegurar que `word_timings` sea opcional para mantener compatibilidad con proyectos existentes
- **Serialización**: Actualizar `to_dict()` y `from_dict()` para incluir word timings
- **Migración**: Considerar migración automática de proyectos antiguos si es necesario

---

## ✅ Testing y Validación

### Tests para Sincronización Palabra por Palabra

1. Sincronizar bloque completo, luego palabras
2. Validar que timings de palabras están dentro del rango del bloque
3. Verificar persistencia en proyecto
4. Probar efectos de karaoke en video generado

### Tests para Posicionamiento Automático

1. Crear bloques solapados y verificar posicionamiento
2. Probar con bloques de diferentes tamaños
3. Verificar que no hay superposición visual
4. Probar con preview time

### Tests para Simulación en Vivo

1. Comparar posiciones en simulación vs video generado
2. Verificar sincronización con tiempo de reproducción
3. Probar con diferentes resoluciones
4. Validar rendimiento con muchos bloques

---

## 📝 Notas Finales

- Esta guía asume que ya existe la infraestructura básica (modelos, UI, generación de video)
- Los pasos pueden implementarse de forma incremental
- Se recomienda hacer commits frecuentes después de cada paso
- Considerar agregar tests unitarios para las nuevas funcionalidades
- Documentar cambios en el código con comentarios claros

---

**Última actualización**: 2026-01-26
