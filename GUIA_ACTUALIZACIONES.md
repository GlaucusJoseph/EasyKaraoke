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

**Explicación detallada:**

Necesitamos extender el modelo de datos para almacenar timings palabra por palabra. Esto implica:

1. **Nueva clase `WordTiming`**: Representa el timing de una sola palabra con su inicio, fin y duración.
2. **Campo `word_timings` en `LyricBlock`**: Lista de `WordTiming` que corresponde a cada palabra del texto del bloque.
3. **Validación**: Asegurar que los timings de palabras estén dentro del rango del bloque y sean secuenciales.
4. **Serialización**: Incluir word timings en `to_dict()` y `from_dict()` para persistencia.

**Importante**: El campo `word_timings` debe ser opcional (lista vacía por defecto) para mantener compatibilidad con proyectos existentes que no tienen sincronización palabra por palabra.

**Relación entre palabras y timings:**
- El orden de `word_timings` debe corresponder al orden de las palabras en `block.text`
- Cada `WordTiming` contiene la palabra exacta (para validación)
- Los timings deben estar dentro del rango `[block.start_time, block.end_time]`
- Se permite un pequeño solapamiento (hasta 0.1s) entre palabras consecutivas para casos donde una palabra termina justo cuando empieza la siguiente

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
        """Extract words from block text.

        IMPORTANTE: Este método debe extraer palabras de la misma manera que
        se mostrarán en el video. Usa regex para encontrar secuencias de
        caracteres no-espacio (\S+), lo que preserva la puntuación adjunta
        a las palabras.

        Ejemplo:
            Texto: "¡Hola, mundo!"
            Resultado: ["¡Hola,", "mundo!"]

        Esto es importante porque los timings deben corresponder exactamente
        a cómo se muestran las palabras en pantalla.
        """
        # Split by whitespace, preserving punctuation
        import re
        # \S+ encuentra cualquier secuencia de caracteres no-espacio
        # Esto incluye letras, números y puntuación adjunta
        words = re.findall(r'\S+', self.text)
        return words

    def validate_word_timings(self) -> tuple[bool, Optional[str]]:
        """Validate that word timings are within block range and sequential.

        Este método valida:
        1. Que todos los timings estén dentro del rango del bloque
        2. Que cada palabra tenga un timing válido (start < end)
        3. Que las palabras sean secuenciales (no se solapen demasiado)
        4. Que el orden de timings corresponda al orden de las palabras

        Reglas de validación:
        - start_time de palabra >= start_time del bloque
        - end_time de palabra <= end_time del bloque
        - start_time < end_time para cada palabra
        - Palabras consecutivas pueden tener un solapamiento máximo de 0.1s
        - La siguiente palabra no puede empezar antes que la anterior

        Returns:
            Tuple of (is_valid, error_message)
        """
        if not self.word_timings:
            # Sin timings es válido (bloque sin sincronización palabra por palabra)
            return True, None

        # Validación 1: Verificar que todos los timings estén dentro del rango del bloque
        for wt in self.word_timings:
            if wt.start_time < self.start_time:
                return False, f"Word '{wt.word}' starts before block start time"
            if wt.end_time > self.end_time:
                return False, f"Word '{wt.word}' ends after block end time"
            if wt.start_time >= wt.end_time:
                return False, f"Word '{wt.word}' has invalid timing (start >= end)"

        # Validación 2: Verificar que las palabras sean secuenciales
        # Esto previene que palabras se solapen demasiado o estén en orden incorrecto
        for i in range(len(self.word_timings) - 1):
            current = self.word_timings[i]
            next_word = self.word_timings[i + 1]

            # Permitir un pequeño solapamiento (hasta 0.1s) para casos donde
            # una palabra termina justo cuando empieza la siguiente
            # Pero no permitir que la siguiente palabra empiece antes que la anterior
            if next_word.start_time < current.end_time - 0.1:  # Allow 0.1s overlap max
                if next_word.start_time < current.start_time:
                    return False, f"Words are not in sequential order"

        return True, None
```

#### 1.2. Crear Dialog de Sincronización Palabra por Palabra

**Archivo**: `src/ui/dialogs/word_sync_dialog.py`

**Explicación detallada:**

Este dialog permite al usuario sincronizar cada palabra individual dentro de un bloque. El flujo de trabajo es:

1. **Inicialización**:
   - Verificar que el bloque tenga timings de inicio y fin (requisito previo)
   - Extraer palabras del texto del bloque
   - Cargar timings existentes si el bloque ya fue sincronizado parcialmente
   - Posicionar en la primera palabra sin timing

2. **Flujo de sincronización por palabra**:
   - Mostrar la palabra actual en grande
   - Mostrar el contexto del bloque completo con la palabra actual resaltada
   - Permitir reproducir audio desde el inicio del bloque
   - Marcar inicio cuando el usuario escucha el inicio de la palabra (ESPACIO)
   - Marcar fin cuando el usuario escucha el fin de la palabra (ESPACIO)
   - Validar que los timings estén dentro del rango del bloque
   - Guardar y avanzar a la siguiente palabra (ENTER)

3. **Validaciones en tiempo real**:
   - El inicio de la palabra debe estar >= inicio del bloque
   - El fin de la palabra debe estar <= fin del bloque
   - El fin debe ser > inicio (duración mínima 0.05s)
   - Auto-pausar cuando se alcanza el fin del bloque

4. **Navegación**:
   - Regresar: Elimina el último marcador o va a la palabra anterior
   - Reiniciar: Elimina los timings de la palabra actual
   - Guardar y cerrar: Guarda el progreso actual y cierra el dialog

**Consideraciones importantes**:
- El dialog debe mantener el estado si el usuario cierra y vuelve a abrir
- Los timings se guardan en el bloque inmediatamente al cerrar
- Si hay un desajuste entre número de palabras y timings, se debe manejar graciosamente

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
        # IMPORTANTE: Usar el mismo método de extracción de palabras que get_words()
        # para asegurar que el índice corresponda correctamente
        import re
        words_list = re.findall(r'\S+', self.block.text)
        highlighted_words = []
        for i, word in enumerate(words_list):
            if i == self.current_word_index:
                # Resaltar la palabra actual con HTML
                highlighted_words.append(f'<span style="background-color: #4d6d4d; padding: 2px 5px; border-radius: 3px;">{word}</span>')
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

**Explicación detallada:**

El formato ASS (Advanced SubStation Alpha) soporta efectos de karaoke usando el tag `{\k<duration>}`. Este tag controla cuánto tiempo tarda una palabra en cambiar de color (del color secundario al primario).

**Cómo funciona el efecto de karaoke en ASS:**
- Cada palabra puede tener un tag `{\k<duration>}` antes de ella
- `duration` está en centisegundos (1/100 de segundo)
- El tag controla el tiempo hasta que la palabra cambia de color secundario a primario
- Para karaoke, normalmente el color secundario es el color "no cantado" y el primario es el color "cantado"

**Algoritmo de aplicación:**
1. Si el bloque tiene word timings, aplicar efecto de karaoke
2. Para cada palabra, calcular la duración hasta la siguiente palabra (o fin de palabra si es la última)
3. Convertir duración a centisegundos
4. Agregar tag `{\k<duration>}` antes de cada palabra
5. Si no hay word timings, usar texto normal sin efectos

**Ejemplo de salida ASS:**
```
{\k50}Hola {\k75}mundo {\k100}hermoso
```
Esto significa:
- "Hola" tarda 0.5s en cambiar de color
- "mundo" tarda 0.75s en cambiar de color (desde que empieza "mundo")
- "hermoso" tarda 1.0s en cambiar de color (desde que empieza "hermoso")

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

    Este método genera el texto ASS con tags de karaoke para que las palabras
    cambien de color progresivamente durante su tiempo de duración.

    Algoritmo:
    1. Verificar que el número de palabras coincida con el número de timings
    2. Para cada palabra:
       - Si NO es la última: duración = tiempo hasta que empieza la siguiente palabra
       - Si es la última: duración = tiempo de duración de la palabra misma
    3. Convertir duración a centisegundos (multiplicar por 100)
    4. Agregar tag {\k<duration>} antes de cada palabra
    5. Unir palabras con espacios y convertir newlines a \N

    Ejemplo:
        Palabras: ["Hola", "mundo"]
        Timings: [WordTiming("Hola", 0.0, 0.5), WordTiming("mundo", 0.5, 1.0)]
        Resultado: "{\k50}Hola {\k50}mundo"

        Explicación:
        - "Hola" tiene duración 0.5s hasta que empieza "mundo" -> {\k50}
        - "mundo" tiene duración 0.5s (1.0 - 0.5) -> {\k50}

    Uses ASS karaoke tags: {\k<duration>} for each word.
    Duration is in centiseconds (1/100th of a second).

    Args:
        block: LyricBlock with word timings

    Returns:
        ASS formatted text with karaoke tags
    """
    words = block.get_words()
    word_timings = block.word_timings

    # Validación: número de palabras debe coincidir con número de timings
    if len(words) != len(word_timings):
        # Mismatch: puede ocurrir si el usuario editó el texto después de sincronizar
        # En este caso, no podemos aplicar el efecto de karaoke de manera segura
        logger.warning(
            f"Word count mismatch for block {block.id}: "
            f"{len(words)} words but {len(word_timings)} timings. "
            f"Using plain text without karaoke effect"
        )
        return block.text.replace("\n", "\\N")

    # Construir texto con tags de karaoke
    # Formato: {\k<duration>}word
    # Para cada palabra, la duración es el tiempo hasta que la SIGUIENTE palabra
    # empieza (o hasta que la palabra actual termina si es la última)
    result_parts = []

    for i, (word, timing) in enumerate(zip(words, word_timings)):
        if i < len(word_timings) - 1:
            # NO es la última palabra: duración = tiempo hasta que empieza la siguiente
            # Esto hace que el color cambie justo cuando empieza la siguiente palabra
            next_timing = word_timings[i + 1]
            duration_seconds = next_timing.start_time - timing.start_time
            duration_cs = int(duration_seconds * 100)
        else:
            # Es la última palabra: duración = tiempo de duración de la palabra misma
            # Esto hace que el color cambie durante toda la duración de la palabra
            duration_seconds = timing.end_time - timing.start_time
            duration_cs = int(duration_seconds * 100)

        # Agregar tag de karaoke y palabra
        # Nota: Los backslashes se duplican porque estamos en un string Python
        # y ASS requiere backslashes en los tags
        result_parts.append(f"{{\\k{duration_cs}}}{word}")

    # Unir palabras con espacios (preservando el formato original)
    result = " ".join(result_parts)

    # Convertir newlines a formato ASS (\N)
    result = result.replace("\n", "\\N")

    return result
```

### Pasos de Implementación Detallados

#### Paso 1.1: Extender el modelo `LyricBlock` con soporte para `WordTiming`

**Tareas específicas:**
1. Agregar clase `WordTiming` antes de `LyricBlock` en `src/models/lyrics.py`
   - Campos: `word`, `start_time`, `end_time`
   - Métodos: `duration()`, `to_dict()`, `from_dict()`

2. Modificar `LyricBlock`:
   - Agregar campo `word_timings: List[WordTiming] = field(default_factory=list)`
   - Actualizar `to_dict()`: incluir `"word_timings": [wt.to_dict() for wt in self.word_timings]`
   - Actualizar `from_dict()`: cargar word_timings desde dict
   - Agregar método `has_word_timings() -> bool`
   - Agregar método `get_words() -> List[str]` (usar regex `r'\S+'`)
   - Agregar método `validate_word_timings() -> tuple[bool, Optional[str]]`

3. **Testing del modelo:**
   - Crear bloque sin word timings (debe funcionar normalmente)
   - Agregar word timings y verificar serialización
   - Probar validación con timings inválidos
   - Verificar que proyectos antiguos sin word_timings se carguen correctamente

#### Paso 1.2: Crear `WordSyncDialog`

**Tareas específicas:**
1. Crear archivo `src/ui/dialogs/word_sync_dialog.py`
2. Implementar clase `WordSyncDialog(QDialog)`:
   - UI similar a `ManualSyncDialog` pero enfocada en palabras
   - Campos: `block`, `words`, `current_word_index`, `word_timings`
   - Media player para reproducir audio
   - Timer para actualizar posición

3. Implementar métodos clave:
   - `_setup_ui()`: Crear interfaz con palabra actual resaltada
   - `_show_current_word()`: Mostrar palabra actual y su estado
   - `_mark_start()`: Marcar inicio de palabra (validar dentro del bloque)
   - `_mark_end()`: Marcar fin de palabra (validar > inicio y dentro del bloque)
   - `_save_and_next()`: Guardar timing y avanzar a siguiente palabra
   - `_validate_all_word_timings()`: Validar todos los timings antes de cerrar

4. **Testing del dialog:**
   - Abrir dialog con bloque sin timings
   - Sincronizar algunas palabras y cerrar (verificar que se guardan)
   - Reabrir dialog (debe continuar desde donde se quedó)
   - Probar validaciones (timings fuera de rango, etc.)

#### Paso 1.3: Integrar en `ManualSyncDialog`

**Tareas específicas:**
1. Modificar `_save_and_next()` en `src/ui/dialogs/manual_sync_dialog.py`:
   - Después de guardar bloque, mostrar QMessageBox preguntando si desea sincronizar palabras
   - Si el usuario acepta, abrir `WordSyncDialog`
   - Conectar señal `word_sync_completed` a método `_on_word_sync_completed`

2. Agregar método `_on_word_sync_completed()`:
   - El bloque ya está actualizado con word timings
   - Solo refrescar la visualización

3. **Testing de integración:**
   - Sincronizar bloque completo
   - Aceptar sincronización palabra por palabra
   - Verificar que los timings se guardan en el proyecto

#### Paso 1.4: Actualizar `SubtitleGenerator`

**Tareas específicas:**
1. Modificar `_create_dialogue_line()` en `src/core/subtitle_generator.py`:
   - Antes de construir el texto, verificar si el bloque tiene word timings
   - Si tiene: llamar a `_apply_karaoke_effect(block)`
   - Si no tiene: usar texto normal con `replace("\n", "\\N")`

2. Implementar `_apply_karaoke_effect()`:
   - Validar que número de palabras = número de timings
   - Para cada palabra, calcular duración hasta siguiente palabra (o fin si es última)
   - Convertir duración a centisegundos (multiplicar por 100)
   - Construir string con formato `{\k<duration>}word`
   - Unir palabras con espacios y convertir newlines a `\N`

3. **Testing del generador:**
   - Generar ASS file con bloque sin word timings (debe ser normal)
   - Generar ASS file con bloque con word timings (debe tener tags `\k`)
   - Verificar que el archivo ASS generado se vea correctamente en un reproductor

#### Paso 1.5: Testing Completo

**Checklist de testing:**
- [ ] Sincronizar bloque completo
- [ ] Sincronizar palabras del bloque
- [ ] Verificar que timings se guardan en proyecto
- [ ] Cerrar y reabrir proyecto (verificar persistencia)
- [ ] Generar video y verificar efecto de karaoke
- [ ] Probar con bloque de una palabra
- [ ] Probar con bloque de muchas palabras
- [ ] Probar validaciones (timings inválidos)
- [ ] Probar con bloque que tiene newlines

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

**Explicación del algoritmo:**

El algoritmo de posicionamiento automático tiene los siguientes pasos:

1. **Agrupación por solapamiento temporal**:
   - Ordenar todos los bloques por tiempo de inicio
   - Agrupar bloques que se solapan en tiempo (considerando preview time)
   - Dos bloques se solapan si sus rangos de tiempo (con preview) se intersectan

2. **Cálculo de posiciones por grupo**:
   - Para cada grupo de bloques solapados:
     a. Calcular altura estimada de cada bloque (basada en tamaño de fuente y número de líneas)
     b. Calcular altura total necesaria para el grupo
     c. Decidir si posicionar desde arriba o desde abajo:
        - Si altura total > mitad de pantalla: posicionar desde abajo (estilo karaoke)
        - Si altura total <= mitad de pantalla: posicionar desde arriba
     d. Asignar posiciones verticales (y) espaciadas uniformemente
     e. Mantener posición horizontal (x) del estilo del bloque o centrar por defecto

3. **Aplicación de posiciones**:
   - Actualizar el campo `position` en los estilos de cada bloque
   - Cambiar `style_mode` a "individual" si era "global" para permitir override

**Consideraciones importantes**:
- Preview time (0.5s): Los textos se muestran 0.5s antes de su inicio oficial para preparación
- Espaciado vertical: 8% de altura de pantalla entre bloques para evitar superposición
- Límites: No posicionar bloques fuera del rango 15%-85% de altura (márgenes de seguridad)
- Bloques no solapados: Mantienen su posición original o usan posición por defecto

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

        Algoritmo de agrupación:
        1. Ordenar bloques por tiempo de inicio (ya están ordenados)
        2. Crear grupos donde cada grupo contiene bloques que se solapan
        3. Un bloque se agrega a un grupo si se solapa con CUALQUIER bloque del grupo
        4. Si no se solapa con ningún grupo existente, crear nuevo grupo

        Ejemplo:
            Bloque A: 0.0s - 2.0s
            Bloque B: 1.5s - 3.0s  (se solapa con A)
            Bloque C: 2.5s - 4.0s  (se solapa con B, no con A directamente)
            Bloque D: 5.0s - 6.0s  (no se solapa con ninguno)

            Resultado:
            Grupo 1: [A, B, C]  (A y B se solapan, B y C se solapan)
            Grupo 2: [D]         (D no se solapa con nadie)

        Returns:
            List of groups, where each group contains blocks that overlap
        """
        if not blocks:
            return []

        groups = []
        current_group = [blocks[0]]

        for block in blocks[1:]:
            # Verificar si el bloque se solapa con algún bloque del grupo actual
            overlaps = False
            for existing_block in current_group:
                if self._blocks_overlap(block, existing_block):
                    overlaps = True
                    break

            if overlaps:
                # El bloque se solapa con al menos uno del grupo actual
                # Agregarlo al grupo (transitividad: si A se solapa con B y B con C,
                # entonces A, B y C deben estar en el mismo grupo)
                current_group.append(block)
            else:
                # El bloque no se solapa con ningún bloque del grupo actual
                # Guardar el grupo actual y empezar uno nuevo
                groups.append(current_group)
                current_group = [block]

        # Agregar el último grupo (no se agregó en el loop)
        if current_group:
            groups.append(current_group)

        return groups

    def _blocks_overlap(self, block1: LyricBlock, block2: LyricBlock) -> bool:
        """Check if two blocks overlap in time (considering preview time).

        Dos bloques se solapan si sus rangos de tiempo (incluyendo preview time)
        se intersectan. El preview time hace que un bloque se considere "activo"
        desde 0.5s antes de su inicio oficial.

        Lógica:
        - Bloque 1 activo desde: max(0, start_time - PREVIEW_TIME) hasta end_time
        - Bloque 2 activo desde: max(0, start_time - PREVIEW_TIME) hasta end_time
        - Se solapan si: NO (bloque1 termina antes de que bloque2 empiece O
                           bloque2 termina antes de que bloque1 empiece)

        Ejemplo:
            Bloque A: start=2.0s, end=4.0s, preview_start=1.5s
            Bloque B: start=3.5s, end=5.0s, preview_start=3.0s
            Se solapan porque: 1.5s < 5.0s Y 3.0s < 4.0s

        Args:
            block1: Primer bloque
            block2: Segundo bloque

        Returns:
            True si los bloques se solapan, False en caso contrario
        """
        # Calcular rango de tiempo de cada bloque incluyendo preview
        block1_start = max(0.0, block1.start_time - PREVIEW_TIME)
        block1_end = block1.end_time

        block2_start = max(0.0, block2.start_time - PREVIEW_TIME)
        block2_end = block2.end_time

        # Dos rangos se solapan si NO están completamente separados
        # Están separados si: bloque1 termina antes de que bloque2 empiece
        #                  O bloque2 termina antes de que bloque1 empiece
        are_separated = (block1_end <= block2_start) or (block2_end <= block1_start)

        return not are_separated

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

        # Calcular altura estimada de cada bloque
        # Esto es importante para espaciar correctamente los bloques verticalmente
        block_heights = {}
        for block in sorted_group:
            # Obtener estilos resueltos del bloque (global + group + individual)
            resolved_styles = self.lyrics_model.resolve_block_styles(block)
            font_size = resolved_styles.get("font_size", 48)

            # Contar número de líneas (newlines + 1)
            num_lines = block.text.count("\n") + 1

            # Estimar altura:
            # - font_size * num_lines: altura base del texto
            # - * 1.2: factor de espaciado entre líneas (line spacing)
            # - + 20: padding adicional para evitar que el texto se corte
            estimated_height = font_size * num_lines * 1.2 + 20  # 20px padding
            block_heights[block.id] = estimated_height

        # Calcular altura total necesaria para el grupo
        # Incluye: altura de todos los bloques + espaciado entre bloques
        total_height = sum(block_heights.values())
        # Espaciado entre bloques: (número de espacios) * (espaciado en píxeles)
        spacing_pixels = self.video_height * VERTICAL_SPACING_PERCENT / 100
        total_height += (len(sorted_group) - 1) * spacing_pixels

        # Decidir si posicionar desde arriba o desde abajo
        # Estrategia:
        # - Si la altura total > mitad de pantalla: usar abajo (estilo karaoke tradicional)
        # - Si la altura total <= mitad de pantalla: usar arriba (más espacio disponible)
        # Esto evita que los textos se amontonen en el centro de la pantalla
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

### Pasos de Implementación Detallados

#### Paso 2.1: Crear módulo `auto_positioning.py`

**Tareas específicas:**
1. Crear archivo `src/core/auto_positioning.py`
2. Definir constantes:
   - `PREVIEW_TIME = 0.5` (segundos antes del inicio oficial)
   - `VERTICAL_SPACING_PERCENT = 8` (porcentaje de altura entre bloques)

3. Implementar clase `AutoPositioningEngine`:
   - `__init__()`: Recibir `lyrics_model` y `video_height`
   - `calculate_positions()`: Método principal que orquesta el proceso
   - `_group_blocks_by_overlap()`: Agrupar bloques solapados
   - `_blocks_overlap()`: Verificar si dos bloques se solapan
   - `_calculate_group_positions()`: Calcular posiciones para un grupo
   - `apply_positions()`: Aplicar posiciones calculadas a los bloques

4. **Lógica detallada de `_calculate_group_positions()`:**
   - Calcular altura estimada de cada bloque
   - Calcular altura total del grupo
   - Decidir si usar arriba o abajo
   - Asignar posiciones y espaciado
   - Mantener posición horizontal del estilo o centrar

5. **Testing del engine:**
   - Probar con bloques no solapados (no deben agruparse)
   - Probar con 2 bloques solapados
   - Probar con 3+ bloques solapados
   - Probar con bloques de diferentes alturas
   - Verificar que las posiciones están en rango válido (15%-85%)

#### Paso 2.2: Integrar en `ManualSyncDialog`

**Tareas específicas:**
1. Modificar `_finish_sync()` o `_close_dialog()` en `src/ui/dialogs/manual_sync_dialog.py`:
   - Después de sincronizar todos los bloques, mostrar QMessageBox
   - Preguntar si desea generar posiciones automáticas
   - Si acepta, llamar a `_auto_generate_positions()`

2. Implementar `_auto_generate_positions()`:
   - Crear instancia de `AutoPositioningEngine`
   - Llamar a `calculate_positions()`
   - Si hay posiciones, llamar a `apply_positions()`
   - Mostrar mensaje de confirmación
   - Emitir señal `sync_completed` para actualizar UI

3. **Manejo de errores:**
   - Capturar excepciones y mostrar mensaje de error
   - Loggear errores para debugging

4. **Testing de integración:**
   - Sincronizar varios bloques solapados
   - Generar posiciones automáticas
   - Verificar que las posiciones se aplican correctamente
   - Verificar que se pueden ajustar manualmente después

#### Paso 2.3: Testing Completo

**Checklist de testing:**
- [ ] Probar con 2 bloques que se solapan exactamente
- [ ] Probar con 3 bloques solapados
- [ ] Probar con bloques de diferentes alturas (1 línea vs múltiples líneas)
- [ ] Probar con bloques que no se solapan (no deben cambiar posición)
- [ ] Verificar que preview time se considera correctamente
- [ ] Verificar que los textos no se superponen visualmente
- [ ] Probar con bloques muy altos (múltiples líneas)
- [ ] Verificar que las posiciones se guardan en el proyecto
- [ ] Probar ajuste manual después de generación automática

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

**Explicación detallada:**

La simulación en vivo debe mostrar exactamente cómo se verán los textos en el video final, pero sin generar un video real. Esto requiere:

1. **Renderizado en tiempo real**:
   - Usar QPainter para dibujar textos directamente en el widget
   - Actualizar el widget según el tiempo de reproducción (sincronizado con el media player)
   - Usar un QTimer para actualizaciones suaves (~30 FPS)

2. **Coordenadas y escalado**:
   - El widget puede tener cualquier tamaño, pero debe mostrar el contenido como si fuera 1920x1080
   - Calcular escala para mantener aspect ratio 16:9
   - Centrar el área de dibujo en el widget
   - Usar transformaciones de QPainter para escalar correctamente

3. **Lógica de posicionamiento**:
   - Reutilizar la misma lógica que `VideoGenerator` y `SubtitleGenerator`
   - Convertir posiciones porcentuales a coordenadas de píxeles
   - Calcular posición del texto basándose en el centro (como en el generador de video)

4. **Efectos visuales**:
   - Aplicar fade in/out basado en el tiempo actual
   - Renderizar texto con outline (stroke) igual que en el video
   - Aplicar colores y fuentes según los estilos resueltos

5. **Optimización**:
   - Solo renderizar bloques visibles en el tiempo actual
   - Considerar preview time (mostrar textos 0.5s antes de su inicio)
   - No renderizar bloques completamente transparentes (opacity = 0)

**Importante**: La simulación debe ser 100% consistente con el video generado. Cualquier diferencia en posicionamiento o renderizado será confusa para el usuario.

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
        """Paint the simulation.

        Este método se llama automáticamente por Qt cuando el widget necesita
        ser redibujado. Renderiza los textos en tiempo real según el tiempo actual.

        Proceso:
        1. Calcular escala para mantener aspect ratio 16:9
        2. Configurar sistema de coordenadas con transformaciones
        3. Dibujar fondo negro (área del video)
        4. Obtener bloques visibles en el tiempo actual
        5. Dibujar cada bloque con sus estilos y efectos
        """
        if not self.lyrics_model:
            return

        painter = QPainter(self)
        # Habilitar antialiasing para renderizado suave
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setRenderHint(QPainter.RenderHint.TextAntialiasing)

        # Calcular escala para ajustar dimensiones del video al widget
        # Mantener aspect ratio 16:9 para que no se deforme
        widget_width = self.width()
        widget_height = self.height()

        scale_x = widget_width / self.video_width
        scale_y = widget_height / self.video_height
        # Usar la escala menor para que el contenido quepa sin deformarse
        scale = min(scale_x, scale_y)

        # Calcular área de dibujo centrada
        # Esto deja márgenes si el widget no tiene exactamente 16:9
        draw_width = self.video_width * scale
        draw_height = self.video_height * scale
        draw_x = (widget_width - draw_width) / 2
        draw_y = (widget_height - draw_height) / 2

        # Configurar sistema de coordenadas
        # translate: mueve el origen al área de dibujo
        # scale: escala todas las coordenadas para que 1920x1080 quepa en el widget
        painter.translate(draw_x, draw_y)
        painter.scale(scale, scale)

        # Dibujar fondo negro (simula el área del video)
        painter.fillRect(0, 0, self.video_width, self.video_height, QColor(0, 0, 0))

        # Obtener bloques que deben ser visibles en el tiempo actual
        # Incluye preview time (mostrar 0.5s antes del inicio)
        visible_blocks = self._get_visible_blocks(self.current_time)

        # Dibujar cada bloque visible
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

        IMPORTANTE: Este método debe usar la MISMA lógica que VideoGenerator
        y SubtitleGenerator para garantizar que las posiciones coincidan exactamente.

        Proceso:
        1. Normalizar posición a formato dict con x e y en porcentajes
        2. Convertir porcentajes a coordenadas de píxeles (centro del texto)
        3. Estimar tamaño del texto (ancho y alto)
        4. Convertir de posición de centro a esquina superior izquierda
        5. Asegurar que el texto quepa en el frame (clamping)

        Args:
            position: Posición como dict, porcentaje, o nombre de preset
            block: Bloque de letra
            styles: Estilos resueltos del bloque

        Returns:
            Tuple of (x, y) in pixels (top-left corner)
        """
        # Normalizar posición a formato dict con porcentajes
        # Esto maneja los diferentes formatos que puede tener position
        if isinstance(position, dict):
            # Formato nuevo: dict con 'x' y 'y' en porcentajes (0-100)
            x_percent = max(0, min(100, position.get("x", 50)))
            y_percent = max(0, min(100, position.get("y", 50)))
        elif isinstance(position, (int, float)):
            # Formato legacy: solo porcentaje vertical, horizontal centrado
            x_percent = 50
            y_percent = max(0, min(100, position))
        else:
            # Preset name: "Arriba", "Abajo", "Centro"
            position_lower = str(position).lower()
            if "arriba" in position_lower or "top" in position_lower:
                y_percent = 15  # 15% desde arriba
            elif "abajo" in position_lower or "bottom" in position_lower:
                y_percent = 85  # 85% desde arriba (cerca del fondo)
            else:  # Centro/Center
                y_percent = 50  # Centro vertical
            x_percent = 50  # Siempre centrado horizontalmente para presets

        # Convertir porcentajes a coordenadas de píxeles (posición del CENTRO del texto)
        center_x = self.video_width * x_percent / 100
        center_y = self.video_height * y_percent / 100

        # Estimar tamaño del texto (aproximado)
        # Esto es necesario para convertir de posición de centro a esquina superior izquierda
        font_size = styles.get("font_size", 48)
        num_lines = block.text.count("\n") + 1

        # Estimación de ancho: longitud del texto * factor de ancho de carácter
        # Factor 0.6 es una aproximación razonable para la mayoría de fuentes
        text_width = len(block.text) * font_size * 0.6

        # Estimación de alto: tamaño de fuente * número de líneas * factor de espaciado
        text_height = font_size * num_lines * 1.2

        # Convertir de posición de centro a esquina superior izquierda
        # (Qt y MoviePy usan esquina superior izquierda como origen)
        x = int(center_x - text_width / 2)
        y = int(center_y - text_height / 2)

        # Asegurar que el texto quepa en el frame (clamping)
        # Esto previene que el texto se salga de los bordes de la pantalla
        x = max(0, min(x, self.video_width - int(text_width)))
        y = max(0, min(y, self.video_height - int(text_height)))

        return (x, y)

    def _calculate_opacity(self, block: LyricBlock, current_time: float, effects: dict) -> float:
        """Calculate opacity based on fade effects.

        Calcula la opacidad del texto basándose en los efectos de fade in/out
        configurados para el bloque. La opacidad va de 0.0 (transparente) a 1.0 (opaco).

        Algoritmo:
        1. Empezar con opacity = 1.0 (completamente opaco)
        2. Si hay fade in:
           - Antes del fade in: opacity = 0.0
           - Durante el fade in: opacity aumenta linealmente de 0.0 a 1.0
           - Después del fade in: opacity = 1.0
        3. Si hay fade out:
           - Antes del fade out: opacity = 1.0 (o resultado del fade in)
           - Durante el fade out: opacity disminuye linealmente de 1.0 a 0.0
           - Después del fade out: opacity = 0.0

        Si ambos efectos están activos, se aplican secuencialmente:
        - Fade in al inicio del bloque
        - Opacidad completa durante el medio
        - Fade out al final del bloque

        Args:
            block: Bloque de letra
            current_time: Tiempo actual de reproducción en segundos
            effects: Diccionario de efectos del bloque

        Returns:
            Opacidad entre 0.0 y 1.0
        """
        opacity = 1.0  # Opacidad inicial (completamente opaco)

        # Aplicar fade in
        fade_in = effects.get("fade_in", {}) or {}
        if fade_in.get("enabled"):
            fade_duration = float(fade_in.get("duration", 0.5) or 0.5)
            fade_start = block.start_time
            fade_end = fade_start + fade_duration

            if fade_start <= current_time <= fade_end:
                # Durante el fade in: calcular progreso lineal
                progress = (current_time - fade_start) / fade_duration
                opacity *= max(0.0, min(1.0, progress))
            elif current_time < fade_start:
                # Antes del fade in: completamente transparente
                opacity = 0.0

        # Aplicar fade out
        fade_out = effects.get("fade_out", {}) or {}
        if fade_out.get("enabled"):
            fade_duration = float(fade_out.get("duration", 0.5) or 0.5)
            fade_end = block.end_time
            fade_start = fade_end - fade_duration

            if fade_start <= current_time <= fade_end:
                # Durante el fade out: calcular progreso lineal inverso
                progress = (fade_end - current_time) / fade_duration
                opacity *= max(0.0, min(1.0, progress))
            elif current_time > fade_end:
                # Después del fade out: completamente transparente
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

### Pasos de Implementación Detallados

#### Paso 3.1: Crear `TextSimulationWidget`

**Tareas específicas:**
1. Crear archivo `src/ui/components/video_preview/text_simulation_widget.py`
2. Implementar clase `TextSimulationWidget(QWidget)`:
   - Campos: `lyrics_model`, `current_time`, `video_width`, `video_height`
   - QTimer para actualizaciones (~30 FPS)

3. Implementar métodos clave:
   - `set_lyrics_model()`: Establecer modelo de letras
   - `set_current_time()`: Actualizar tiempo de reproducción
   - `set_video_resolution()`: Establecer resolución del video
   - `start_simulation()` / `stop_simulation()`: Controlar timer
   - `paintEvent()`: Renderizar textos (método principal)
   - `_get_visible_blocks()`: Obtener bloques visibles en tiempo actual
   - `_draw_block()`: Dibujar un bloque con estilos y efectos
   - `_calculate_position()`: Calcular posición de texto (reutilizar lógica)
   - `_calculate_opacity()`: Calcular opacidad por efectos de fade

4. **Detalles de implementación de `paintEvent()`:**
   - Calcular escala para mantener aspect ratio
   - Configurar transformaciones de QPainter
   - Dibujar fondo negro
   - Iterar sobre bloques visibles y dibujarlos

5. **Testing del widget:**
   - Crear widget y establecer modelo
   - Verificar que se renderiza correctamente
   - Probar con diferentes tiempos de reproducción
   - Verificar que los textos aparecen/desaparecen correctamente

#### Paso 3.2: Integrar en `VideoPreview`

**Tareas específicas:**
1. Modificar `_setup_ui()` en `src/ui/components/video_preview/video_preview.py`:
   - Crear `QTabWidget` en lugar de layout directo
   - Tab 1: Video/Audio preview (código existente)
   - Tab 2: `TextSimulationWidget` (nuevo)
   - Guardar referencia a `_simulation_widget`

2. Modificar métodos existentes:
   - `update_blocks()`: También actualizar simulation widget
   - `_on_position_changed()`: Actualizar tiempo en simulation widget
   - `play()`: Iniciar simulación cuando se reproduce
   - `pause()`: Detener simulación cuando se pausa
   - `stop()`: Detener simulación y resetear tiempo a 0

3. **Consideraciones:**
   - El simulation widget debe recibir el mismo `lyrics_model` que el video preview
   - La resolución del video debe sincronizarse con `video_resolution` del preview
   - El tiempo debe actualizarse en tiempo real durante la reproducción

4. **Testing de integración:**
   - Abrir proyecto con bloques sincronizados
   - Cambiar a pestaña "Simulación de Textos"
   - Reproducir audio/video y verificar que los textos se muestran
   - Verificar que las posiciones coinciden con el video generado

#### Paso 3.3: Testing Completo y Validación

**Checklist de testing:**
- [ ] Renderizado básico: textos aparecen en tiempo correcto
- [ ] Posicionamiento: comparar con video generado (debe coincidir exactamente)
- [ ] Efectos de fade: verificar que fade in/out funcionan
- [ ] Preview time: textos aparecen 0.5s antes del inicio
- [ ] Múltiples bloques: verificar que se muestran todos los bloques visibles
- [ ] Bloques solapados: verificar que se muestran correctamente
- [ ] Sincronización: verificar que el tiempo se actualiza correctamente
- [ ] Rendimiento: verificar que no hay lag con muchos bloques
- [ ] Resolución: probar con diferentes tamaños de widget
- [ ] Aspect ratio: verificar que se mantiene 16:9

---

## 🔧 Consideraciones Técnicas

### Reutilización de Código

**Importante**: Para garantizar consistencia entre el video generado y la simulación, es CRÍTICO reutilizar la misma lógica de posicionamiento.

- **Posicionamiento**:
  - Reutilizar lógica de `VideoGenerator._get_moviepy_position()` y `SubtitleGenerator._normalize_position_to_dict()`
  - Crear función helper compartida si es necesario para evitar duplicación
  - La simulación DEBE usar exactamente la misma lógica que el generador de video

- **Estilos**:
  - Siempre usar `LyricsModel.resolve_block_styles()` para obtener estilos resueltos
  - Esto garantiza que la jerarquía de estilos (global -> group -> individual) se respete

- **Validación**:
  - Reutilizar validaciones existentes donde sea posible
  - Mantener consistencia en mensajes de error

### Rendimiento

- **Simulación**:
  - Usar QTimer con intervalo de ~33ms (30 FPS) para actualizaciones suaves
  - Esto es suficiente para una experiencia fluida sin sobrecargar el CPU
  - Considerar reducir FPS si hay problemas de rendimiento (máximo 20 FPS aceptable)

- **Caché**:
  - Cachear cálculos de posiciones cuando sea posible
  - Los estilos resueltos pueden cachearse mientras no cambien

- **Optimización**:
  - Solo renderizar bloques visibles en el tiempo actual
  - No renderizar bloques con opacity = 0
  - Considerar usar QGraphicsView si el rendimiento es un problema (más complejo pero más eficiente)

### Compatibilidad

- **Modelo de Datos**:
  - Asegurar que `word_timings` sea opcional (lista vacía por defecto)
  - Esto mantiene compatibilidad con proyectos existentes que no tienen sincronización palabra por palabra
  - Los métodos deben manejar graciosamente bloques sin word timings

- **Serialización**:
  - Actualizar `to_dict()` y `from_dict()` para incluir word timings
  - Usar `data.get("word_timings", [])` para compatibilidad hacia atrás
  - Proyectos antiguos sin word_timings se cargarán correctamente con lista vacía

- **Migración**:
  - No se requiere migración automática (word_timings es opcional)
  - Los proyectos antiguos funcionarán normalmente sin word timings
  - Los usuarios pueden agregar word timings cuando lo deseen

### Casos Edge y Manejo de Errores

#### Sincronización Palabra por Palabra

1. **Bloque editado después de sincronizar palabras**:
   - Si el usuario edita el texto del bloque después de sincronizar palabras, puede haber un desajuste
   - Solución: Validar en `_apply_karaoke_effect()` y usar texto normal si hay desajuste
   - Considerar mostrar advertencia al usuario si detecta desajuste

2. **Palabras con puntuación**:
   - Las palabras pueden incluir puntuación (ej: "¡Hola,")
   - El método `get_words()` usa regex `\S+` que preserva la puntuación
   - Los timings deben corresponder a las palabras tal como se extraen

3. **Bloques con newlines**:
   - Los bloques pueden tener múltiples líneas (`\n`)
   - Los word timings deben corresponder a todas las palabras, sin importar las líneas
   - El efecto de karaoke funcionará igual en todas las líneas

#### Generación Automática de Posiciones

1. **Muchos bloques solapados**:
   - Si hay muchos bloques solapados, pueden no caber en pantalla
   - Solución: El algoritmo limita posiciones entre 15% y 85% de altura
   - Si no caben, algunos bloques pueden superponerse (el usuario puede ajustar manualmente)

2. **Bloques de altura muy diferente**:
   - Bloques con 1 línea vs múltiples líneas tienen alturas muy diferentes
   - El algoritmo estima altura basándose en font_size y número de líneas
   - La estimación puede no ser perfecta, pero es suficiente para evitar superposiciones graves

3. **Bloques sin posición definida**:
   - Bloques que no tienen posición en sus estilos usan posición por defecto
   - El algoritmo usa posición por defecto basada en si se posiciona desde arriba o abajo

#### Simulación en Vivo

1. **Estimación de tamaño de texto**:
   - La estimación de ancho (`len(text) * font_size * 0.6`) es aproximada
   - Puede no ser exacta para todas las fuentes
   - Para mayor precisión, usar `QFontMetrics` para medir texto real (más costoso)

2. **Sincronización de tiempo**:
   - El tiempo se actualiza desde el media player (milisegundos)
   - Convertir a segundos para la simulación
   - Pequeñas diferencias de timing son aceptables (< 50ms)

3. **Rendimiento con muchos bloques**:
   - Si hay muchos bloques visibles simultáneamente, el renderizado puede ser lento
   - Considerar limitar el número de bloques renderizados o reducir FPS
   - Optimizar `_draw_block()` para ser lo más eficiente posible

---

## ✅ Testing y Validación

### Tests para Sincronización Palabra por Palabra

**Tests Funcionales:**
1. **Flujo básico**:
   - Sincronizar bloque completo (inicio y fin)
   - Abrir dialog de sincronización palabra por palabra
   - Sincronizar todas las palabras
   - Verificar que se guardan en el proyecto

2. **Validación de timings**:
   - Intentar marcar inicio antes del inicio del bloque (debe rechazar)
   - Intentar marcar fin después del fin del bloque (debe rechazar)
   - Intentar marcar fin antes del inicio (debe rechazar)
   - Verificar que duración mínima es 0.05s

3. **Persistencia**:
   - Sincronizar palabras
   - Guardar proyecto
   - Cerrar y reabrir proyecto
   - Verificar que los word timings se cargan correctamente

4. **Efectos de karaoke**:
   - Generar video con bloque que tiene word timings
   - Verificar que las palabras cambian de color progresivamente
   - Comparar con video sin word timings (debe ser diferente)

5. **Casos edge**:
   - Bloque con una sola palabra
   - Bloque con muchas palabras (20+)
   - Bloque con newlines
   - Bloque con puntuación en palabras

### Tests para Posicionamiento Automático

**Tests Funcionales:**
1. **Agrupación básica**:
   - Crear 2 bloques que se solapan
   - Generar posiciones automáticas
   - Verificar que se agrupan juntos
   - Verificar que tienen posiciones diferentes (no se superponen)

2. **Múltiples grupos**:
   - Crear 4 bloques: A y B solapados, C y D solapados, pero A/B no solapan con C/D
   - Generar posiciones
   - Verificar que se crean 2 grupos
   - Verificar que bloques de diferentes grupos pueden tener la misma posición Y

3. **Diferentes alturas**:
   - Crear bloque de 1 línea y bloque de 3 líneas que se solapan
   - Generar posiciones
   - Verificar que el espaciado es apropiado
   - Verificar que no se superponen

4. **Preview time**:
   - Crear bloque A: 2.0s - 4.0s
   - Crear bloque B: 3.5s - 5.0s
   - Con preview time 0.5s, A es activo desde 1.5s
   - Verificar que se detectan como solapados

5. **Límites de pantalla**:
   - Crear muchos bloques solapados que no caben en pantalla
   - Generar posiciones
   - Verificar que las posiciones están entre 15% y 85%
   - Verificar que el algoritmo maneja graciosamente el desbordamiento

### Tests para Simulación en Vivo

**Tests Funcionales:**
1. **Renderizado básico**:
   - Abrir proyecto con bloques sincronizados
   - Cambiar a pestaña "Simulación de Textos"
   - Verificar que se muestra fondo negro
   - Reproducir audio y verificar que los textos aparecen

2. **Sincronización de tiempo**:
   - Reproducir audio
   - Verificar que los textos aparecen en el tiempo correcto
   - Verificar que desaparecen cuando terminan
   - Verificar preview time (aparecen 0.5s antes)

3. **Posicionamiento**:
   - Generar video con bloques en posiciones específicas
   - Comparar posiciones en simulación vs video generado
   - Deben coincidir exactamente (o muy cerca, considerando estimación de tamaño)

4. **Efectos visuales**:
   - Crear bloque con fade in
   - Verificar que aparece gradualmente en la simulación
   - Crear bloque con fade out
   - Verificar que desaparece gradualmente

5. **Rendimiento**:
   - Crear proyecto con 50+ bloques
   - Reproducir y verificar que no hay lag
   - Verificar que la simulación se actualiza suavemente (~30 FPS)

6. **Casos edge**:
   - Probar con widget de diferentes tamaños
   - Verificar que mantiene aspect ratio 16:9
   - Probar con bloques muy largos (múltiples líneas)
   - Probar con bloques solapados (deben mostrarse todos)

### Checklist de Validación Final

Antes de considerar completada la implementación, verificar:

- [ ] Todas las funcionalidades básicas funcionan
- [ ] Los casos edge se manejan correctamente
- [ ] No hay errores en la consola durante uso normal
- [ ] Los datos se persisten correctamente
- [ ] La UI es intuitiva y fácil de usar
- [ ] El rendimiento es aceptable
- [ ] La documentación del código está completa
- [ ] Los tests pasan correctamente

---

## 📝 Notas Finales

- Esta guía asume que ya existe la infraestructura básica (modelos, UI, generación de video)
- Los pasos pueden implementarse de forma incremental
- Se recomienda hacer commits frecuentes después de cada paso
- Considerar agregar tests unitarios para las nuevas funcionalidades
- Documentar cambios en el código con comentarios claros

---

**Última actualización**: 2026-01-26
