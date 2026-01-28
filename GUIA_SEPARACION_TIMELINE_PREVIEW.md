# Guía: Separación del Timeline Widget del Video Preview

## Objetivo

Separar completamente el componente `TimelineWidget` del `VideoPreview`, permitiendo que cada uno funcione de manera independiente con sus propios controles de reproducción de audio. El timeline debe cargar el audio del archivo subido directamente (no depender del video preview) y tener una barra de controles compacta arriba del timeline, usando exactamente la misma lógica de reproducción que `ManualSyncDialog`.

---

## FASE 1: Infraestructura de Reproducción en TimelineWidget

**Objetivo**: Agregar la capacidad de reproducir audio independientemente en el TimelineWidget, sin depender del VideoPreview. Esta fase establece la base técnica para la reproducción de audio.

**Archivo**: `src/ui/components/timeline_widget/timeline_widget.py`

### Tarea 1: Importar dependencias necesarias

**Qué hacer**: Agregar los imports necesarios al inicio del archivo, después de los imports existentes.

**Por qué**: Necesitamos `QMediaPlayer` y `QAudioOutput` para reproducir audio, `QTimer` para actualizar la posición periódicamente, y `QUrl` para cargar archivos.

**Cómo hacerlo**:
- Buscar la sección de imports en la parte superior del archivo
- Agregar después de los imports existentes de PyQt6:
  ```python
  from PyQt6.QtMultimedia import QAudioOutput, QMediaPlayer
  from PyQt6.QtCore import QTimer, QUrl
  ```

**Dónde**: Al inicio del archivo, junto con los otros imports de PyQt6.

**Qué esperar**: El código puede importar las clases necesarias sin errores.

---

### Tarea 2: Agregar atributos de instancia en `__init__()`

**Qué hacer**: Agregar nuevos atributos de instancia en el método `__init__()` del `TimelineWidget`, después de los atributos existentes.

**Por qué**: Necesitamos almacenar referencias al media player, audio output, timer y estado de reproducción para poder controlar la reproducción de audio.

**Cómo hacerlo**:
- Buscar el método `__init__()` de la clase `TimelineWidget`
- Buscar donde se inicializan los atributos (después de `super().__init__(parent)`)
- Agregar después de los atributos existentes (como `self._waveform_data`, `self._duration`, etc.):
  ```python
  # Media player para reproducción de audio independiente
  self.media_player: Optional[QMediaPlayer] = None
  self.audio_output: Optional[QAudioOutput] = None

  # Timer para actualizar posición durante reproducción
  # Usamos 50ms igual que ManualSyncDialog para consistencia
  self.position_timer = QTimer()
  self.position_timer.timeout.connect(self._update_position)
  self.position_timer.setInterval(50)  # 50ms para actualización suave

  # Control de velocidad de reproducción
  # Mismas velocidades que ManualSyncDialog para consistencia
  self._playback_speed = 1.0
  self._available_speeds = [0.5, 0.75, 1.0, 1.25, 1.5, 2.0]

  # Estado de reproducción para control interno
  self._is_playing = False
  ```

**Dónde**: Dentro del método `__init__()`, después de la inicialización de otros atributos.

**Qué esperar**: Los atributos están inicializados y listos para usar en otros métodos.

---

### Tarea 3: Inicializar media player en `_setup_ui()`

**Qué hacer**: Crear e inicializar el `QMediaPlayer` y `QAudioOutput` en el método `_setup_ui()`, y conectar sus señales.

**Por qué**: Necesitamos crear el media player y configurarlo antes de poder cargar y reproducir archivos de audio. Las señales nos permitirán reaccionar a cambios de duración, posición y errores.

**Cómo hacerlo**:
- Buscar el método `_setup_ui()` de la clase `TimelineWidget`
- Agregar al final del método, antes de `self._update_minimum_height()`:
  ```python
  # Inicializar media player para reproducción de audio
  self.audio_output = QAudioOutput()
  self.media_player = QMediaPlayer()
  self.media_player.setAudioOutput(self.audio_output)

  # Conectar señales del media player
  # durationChanged: se emite cuando se carga la duración del archivo
  self.media_player.durationChanged.connect(self._on_duration_changed)
  # positionChanged: se emite cuando cambia la posición (pero usaremos el timer)
  # errorOccurred: se emite si hay un error al cargar/reproducir
  self.media_player.errorOccurred.connect(self._on_media_error)
  ```
- Crear el método `_on_duration_changed(duration_ms: int)` que:
  - Convierte milisegundos a segundos: `duration_sec = duration_ms / 1000.0`
  - Actualiza `self._duration = duration_sec`
  - Llama a `self.set_duration(duration_sec)` para actualizar la visualización
- Crear el método `_on_media_error(error, error_string)` que:
  - Imprime el error en consola: `print(f"Error en media player: {error_string}")`
  - Opcionalmente deshabilita los controles si están creados

**Dónde**: Al final del método `_setup_ui()`, después de crear el layout pero antes de cualquier otra configuración.

**Qué esperar**: El media player está creado y configurado, listo para cargar archivos cuando se necesite.

---

### Tarea 4: Crear método `load_audio_file(file_path: str)`

**Qué hacer**: Crear un nuevo método que cargue el archivo de audio en el media player y también cargue el waveform para visualización.

**Por qué**: Necesitamos un método que cargue tanto el audio para reproducción como el waveform para visualización. Este método será llamado cuando se carga un archivo desde el control panel.

**Cómo hacerlo**:
- Buscar el método `load_waveform()` existente en la clase
- Crear un nuevo método `load_audio_file(file_path: str)` después de `load_waveform()`:
  ```python
  def load_audio_file(self, file_path: str):
      """
      Cargar archivo de audio para reproducción y visualización.

      Este método carga el archivo tanto en el media player (para reproducción)
      como en el waveform loader (para visualización).

      Args:
          file_path: Ruta al archivo de audio/video
      """
      # Primero cargar el waveform para visualización (mantiene funcionalidad existente)
      self.load_waveform(file_path)

      # Luego cargar el archivo en el media player para reproducción
      if file_path and Path(file_path).exists():
          url = QUrl.fromLocalFile(file_path)
          self.media_player.setSource(url)
          # La duración se establecerá cuando durationChanged se emita
      else:
          # Si el archivo no existe, limpiar el media player
          self.media_player.setSource(QUrl())
          self._duration = 0.0
  ```
- Importar `Path` de `pathlib` si no está importado ya

**Dónde**: Después del método `load_waveform()`, en la misma clase.

**Qué esperar**: Cuando se llama a este método, el archivo se carga tanto para visualización (waveform) como para reproducción (media player).

---

### Tarea 5: Implementar métodos básicos de reproducción

**Qué hacer**: Crear los métodos `play()`, `pause()`, `stop()` y modificar `set_position()` para que también actualice el media player.

**Por qué**: Estos métodos son la interfaz básica para controlar la reproducción. Necesitamos que `set_position()` también actualice el media player para que cuando el usuario haga seek en el timeline, el audio también se mueva.

**Cómo hacerlo**:

**5.1. Crear método `play()`**:
- Crear después de `load_audio_file()`:
  ```python
  def play(self):
      """Iniciar reproducción de audio."""
      if self.media_player and self._duration > 0:
          self.media_player.play()
          self.position_timer.start()  # Iniciar actualización de posición
          self._is_playing = True
  ```

**5.2. Crear método `pause()`**:
- Crear después de `play()`:
  ```python
  def pause(self):
      """Pausar reproducción de audio."""
      if self.media_player:
          self.media_player.pause()
          self.position_timer.stop()  # Detener actualización de posición
          self._is_playing = False
  ```

**5.3. Crear método `stop()`**:
- Crear después de `pause()`:
  ```python
  def stop(self):
      """Detener reproducción y resetear posición."""
      if self.media_player:
          self.media_player.stop()
          self.position_timer.stop()
          self._is_playing = False
          # Resetear posición a 0
          self.set_position(0.0)
  ```

**5.4. Modificar método `set_position()` existente**:
- Buscar el método `set_position(position: float)` existente
- Agregar al inicio del método, después de validar `position`:
  ```python
  # Actualizar posición del media player si está cargado
  # Esto permite que cuando se hace seek en el timeline, el audio también se mueva
  if self.media_player and self.media_player.source().isValid():
      # Convertir segundos a milisegundos para QMediaPlayer
      position_ms = int(position * 1000)
      # Solo actualizar si es diferente para evitar loops
      if abs(self.media_player.position() - position_ms) > 50:  # 50ms de tolerancia
          self.media_player.setPosition(position_ms)
  ```
- Mantener toda la funcionalidad existente del método (actualizar `_current_position`, `_update_active_block()`, `update()`)

**Dónde**: Los métodos `play()`, `pause()`, `stop()` después de `load_audio_file()`. La modificación de `set_position()` en el método existente.

**Qué esperar**: Podemos controlar la reproducción programáticamente, y cuando se cambia la posición visual en el timeline, el audio también se mueve.

---

**Resultado Esperado de la Fase 1**: El TimelineWidget puede cargar y reproducir audio programáticamente (llamando a `play()`, `pause()`, `stop()`), pero aún no tiene controles visibles en la UI. El audio se reproduce y la posición visual se puede actualizar, pero el usuario no puede interactuar aún.

---

## FASE 2: Creación de Barra de Controles

**Objetivo**: Crear una barra de controles compacta arriba del timeline con todos los controles necesarios para que el usuario pueda reproducir el audio. La barra debe ser pequeña (~40-50px) y tener el mismo estilo que los controles del video preview.

**Archivo**: `src/ui/components/timeline_widget/timeline_widget.py`

**Estructura Visual de la Barra**:
```
┌─────────────────────────────────────────────────────────────┐
│ [▶ Play] [⏹ Stop] [◀] [1.0x] [▶]  [00:00 / 03:45]        │
└─────────────────────────────────────────────────────────────┘
│                                                               │
│                    Timeline Widget                           │
│                    (Waveform + Blocks)                       │
│                                                               │
└─────────────────────────────────────────────────────────────┘
```

### Tarea 1: Crear método `_create_playback_controls()`

**Qué hacer**: Crear un método que construya la barra de controles con todos los botones y labels necesarios.

**Por qué**: Necesitamos un método dedicado que cree y configure todos los controles de una vez, manteniendo el código organizado y reutilizable.

**Cómo hacerlo**:
- Crear un nuevo método `_create_playback_controls()` después de `_setup_ui()`:
  ```python
  def _create_playback_controls(self):
      """Crear barra de controles de reproducción compacta."""
      # Crear widget contenedor para la barra
      controls_widget = QWidget()
      controls_layout = QHBoxLayout()
      controls_layout.setContentsMargins(5, 5, 5, 5)  # Márgenes mínimos
      controls_layout.setSpacing(5)  # Espaciado compacto entre controles
      controls_widget.setLayout(controls_layout)
      controls_widget.setMinimumHeight(45)  # Altura compacta
      controls_widget.setMaximumHeight(50)  # Máximo también compacto

      # Los controles se agregarán en la siguiente tarea
      # Por ahora retornamos el widget vacío
      return controls_widget
  ```
- Agregar import de `QWidget` y `QHBoxLayout` si no están importados

**Dónde**: Después del método `_setup_ui()`, en la misma clase.

**Qué esperar**: Tenemos un método que crea un widget contenedor listo para agregar controles.

---

### Tarea 2: Agregar botones y controles a la barra

**Qué hacer**: Agregar todos los botones y labels necesarios dentro de `_create_playback_controls()`, guardándolos como atributos de instancia.

**Por qué**: Necesitamos referencias a los controles para poder actualizarlos durante la reproducción (cambiar texto del botón play/pause, actualizar label de tiempo, etc.).

**Cómo hacerlo**:
- Modificar `_create_playback_controls()` para agregar los controles:
  ```python
  def _create_playback_controls(self):
      """Crear barra de controles de reproducción compacta."""
      controls_widget = QWidget()
      controls_layout = QHBoxLayout()
      controls_layout.setContentsMargins(5, 5, 5, 5)
      controls_layout.setSpacing(5)
      controls_widget.setLayout(controls_layout)
      controls_widget.setMinimumHeight(45)
      controls_widget.setMaximumHeight(50)

      # Play/Pause button (toggle)
      self.play_button = QPushButton("▶ Play")
      self.play_button.setMinimumHeight(35)
      self.play_button.setToolTip("Reproducir/Pausar (Espacio)")
      controls_layout.addWidget(self.play_button)

      # Stop button
      self.stop_button = QPushButton("⏹ Stop")
      self.stop_button.setMinimumHeight(35)
      self.stop_button.setToolTip("Detener reproducción")
      controls_layout.addWidget(self.stop_button)

      # Speed decrease button
      self.speed_decrease_button = QPushButton("◀")
      self.speed_decrease_button.setMinimumWidth(30)
      self.speed_decrease_button.setMinimumHeight(35)
      self.speed_decrease_button.setToolTip("Disminuir velocidad de reproducción")
      controls_layout.addWidget(self.speed_decrease_button)

      # Speed label
      self.speed_label = QLabel("1.0x")
      self.speed_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
      self.speed_label.setMinimumWidth(50)
      self.speed_label.setStyleSheet(
          "background-color: rgba(0, 0, 0, 0.3); "
          "color: white; padding: 5px; font-weight: bold;"
      )
      self.speed_label.setToolTip("Velocidad de reproducción actual")
      controls_layout.addWidget(self.speed_label)

      # Speed increase button
      self.speed_increase_button = QPushButton("▶")
      self.speed_increase_button.setMinimumWidth(30)
      self.speed_increase_button.setMinimumHeight(35)
      self.speed_increase_button.setToolTip("Aumentar velocidad de reproducción")
      controls_layout.addWidget(self.speed_increase_button)

      # Spacer para empujar el time label a la derecha
      controls_layout.addStretch()

      # Time label
      self.time_label = QLabel("00:00 / 00:00")
      self.time_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
      self.time_label.setStyleSheet(
          "background-color: rgba(0, 0, 0, 0.7); "
          "color: white; padding: 5px; font-weight: bold; font-family: monospace;"
      )
      self.time_label.setToolTip("Tiempo actual / Duración total")
      controls_layout.addWidget(self.time_label)

      # Inicialmente deshabilitar controles (se habilitarán cuando se cargue audio)
      self._enable_playback_controls(False)

      return controls_widget
  ```
- Agregar import de `QPushButton` y `QLabel` si no están importados
- Crear método auxiliar `_enable_playback_controls(enabled: bool)` que habilite/deshabilite todos los controles:
  ```python
  def _enable_playback_controls(self, enabled: bool):
      """Habilitar o deshabilitar controles de reproducción."""
      if hasattr(self, 'play_button'):
          self.play_button.setEnabled(enabled)
      if hasattr(self, 'stop_button'):
          self.stop_button.setEnabled(enabled)
      if hasattr(self, 'speed_decrease_button'):
          self.speed_decrease_button.setEnabled(enabled)
      if hasattr(self, 'speed_increase_button'):
          self.speed_increase_button.setEnabled(enabled)
  ```

**Dónde**: Dentro del método `_create_playback_controls()`, agregando los controles al layout.

**Qué esperar**: La barra de controles tiene todos los elementos visuales, pero aún no están conectados a funciones.

---

### Tarea 3: Conectar señales de los controles

**Qué hacer**: Conectar los eventos de click de los botones a los métodos correspondientes.

**Por qué**: Necesitamos que cuando el usuario haga click en los botones, se ejecuten las acciones correspondientes (reproducir, pausar, cambiar velocidad, etc.).

**Cómo hacerlo**:
- Agregar al final de `_create_playback_controls()`, antes del `return`:
  ```python
  # Conectar señales de los controles
  self.play_button.clicked.connect(self._toggle_playback)
  self.stop_button.clicked.connect(self.stop)
  self.speed_decrease_button.clicked.connect(self._decrease_speed)
  self.speed_increase_button.clicked.connect(self._increase_speed)
  ```

**Dónde**: Al final del método `_create_playback_controls()`, después de crear todos los controles.

**Qué esperar**: Los botones están conectados, pero los métodos aún no existen (se crearán en la siguiente tarea).

---

### Tarea 4: Integrar barra en el layout principal

**Qué hacer**: Modificar `_setup_ui()` para cambiar el layout a vertical y agregar la barra de controles arriba del timeline.

**Por qué**: Actualmente el timeline tiene un layout simple. Necesitamos un layout vertical para poner la barra arriba y el timeline abajo.

**Cómo hacerlo**:
- Buscar el método `_setup_ui()` existente
- Encontrar donde se crea el layout (probablemente `layout = QVBoxLayout()`)
- Si el layout ya es `QVBoxLayout`, está bien. Si no, cambiarlo a `QVBoxLayout`
- Agregar después de crear el layout y antes de `self.setLayout(layout)`:
  ```python
  # Crear y agregar barra de controles arriba del timeline
  self.controls_widget = self._create_playback_controls()
  layout.addWidget(self.controls_widget)
  ```
- El resto del código del timeline (scrollbar, etc.) se mantiene igual
- Asegurar que el timeline tenga `stretch` para que ocupe el espacio restante:
  ```python
  layout.addStretch()  # Si es necesario para que el timeline se expanda
  ```

**Dónde**: En el método `_setup_ui()`, después de crear el layout principal.

**Qué esperar**: La barra de controles aparece arriba del timeline cuando se ejecuta la aplicación.

---

### Tarea 5: Implementar métodos de control

**Qué hacer**: Crear todos los métodos que son llamados por los botones: `_toggle_playback()`, `_decrease_speed()`, `_increase_speed()`, `set_playback_speed()`, y `_update_time_label()`.

**Por qué**: Estos métodos implementan la lógica que se ejecuta cuando el usuario interactúa con los controles.

**Cómo hacerlo**:

**5.1. Crear método `_toggle_playback()`**:
- Crear después de `stop()`:
  ```python
  def _toggle_playback(self):
      """Alternar entre reproducir y pausar."""
      if self._is_playing:
          self.pause()
          if hasattr(self, 'play_button'):
              self.play_button.setText("▶ Play")
      else:
          self.play()
          if hasattr(self, 'play_button'):
              self.play_button.setText("⏸ Pause")
  ```

**5.2. Crear método `_decrease_speed()`**:
- Crear después de `_toggle_playback()`:
  ```python
  def _decrease_speed(self):
      """Disminuir velocidad de reproducción."""
      try:
          current_idx = self._available_speeds.index(self._playback_speed)
          if current_idx > 0:
              new_speed = self._available_speeds[current_idx - 1]
              self.set_playback_speed(new_speed)
      except ValueError:
          # Si la velocidad actual no está en la lista, usar la más cercana
          self.set_playback_speed(self._available_speeds[0])
  ```

**5.3. Crear método `_increase_speed()`**:
- Crear después de `_decrease_speed()`:
  ```python
  def _increase_speed(self):
      """Aumentar velocidad de reproducción."""
      try:
          current_idx = self._available_speeds.index(self._playback_speed)
          if current_idx < len(self._available_speeds) - 1:
              new_speed = self._available_speeds[current_idx + 1]
              self.set_playback_speed(new_speed)
      except ValueError:
          # Si la velocidad actual no está en la lista, usar la más cercana
          self.set_playback_speed(self._available_speeds[-1])
  ```

**5.4. Crear método `set_playback_speed(speed: float)`**:
- Crear después de `_increase_speed()`:
  ```python
  def set_playback_speed(self, speed: float):
      """Establecer velocidad de reproducción."""
      self._playback_speed = speed
      if self.media_player:
          self.media_player.setPlaybackRate(speed)

      # Actualizar label de velocidad
      if hasattr(self, 'speed_label'):
          if speed == int(speed):
              self.speed_label.setText(f"{int(speed)}x")
          elif speed * 10 == int(speed * 10):
              self.speed_label.setText(f"{speed:.1f}x")
          else:
              self.speed_label.setText(f"{speed:.2f}x")

      # Actualizar estado de botones de velocidad
      if hasattr(self, 'speed_decrease_button') and hasattr(self, 'speed_increase_button'):
          try:
              current_idx = self._available_speeds.index(speed)
              self.speed_decrease_button.setEnabled(current_idx > 0)
              self.speed_increase_button.setEnabled(current_idx < len(self._available_speeds) - 1)
          except ValueError:
              self.speed_decrease_button.setEnabled(True)
              self.speed_increase_button.setEnabled(True)
  ```

**5.5. Crear método `_update_time_label()`**:
- Crear después de `set_playback_speed()`:
  ```python
  def _update_time_label(self):
      """Actualizar label de tiempo actual / duración."""
      if not hasattr(self, 'time_label'):
          return

      current_pos = self._current_position
      duration = self._duration

      # Formatear tiempo (MM:SS)
      current_str = self._format_time_display(current_pos)
      duration_str = self._format_time_display(duration)

      self.time_label.setText(f"{current_str} / {duration_str}")

  def _format_time_display(self, seconds: float) -> str:
      """Formatear tiempo para display (MM:SS)."""
      if seconds < 0:
          seconds = 0
      minutes = int(seconds // 60)
      secs = int(seconds % 60)
      return f"{minutes:02d}:{secs:02d}"
  ```

**5.6. Modificar `play()` y `pause()` para actualizar botón**:
- Modificar el método `play()` existente para actualizar el texto del botón:
  ```python
  def play(self):
      """Iniciar reproducción de audio."""
      if self.media_player and self._duration > 0:
          self.media_player.play()
          self.position_timer.start()
          self._is_playing = True
          if hasattr(self, 'play_button'):
              self.play_button.setText("⏸ Pause")
  ```
- Modificar el método `pause()` existente:
  ```python
  def pause(self):
      """Pausar reproducción de audio."""
      if self.media_player:
          self.media_player.pause()
          self.position_timer.stop()
          self._is_playing = False
          if hasattr(self, 'play_button'):
              self.play_button.setText("▶ Play")
  ```

**Dónde**: Todos estos métodos después de los métodos de reproducción básicos creados en la Fase 1.

**Qué esperar**: Los controles funcionan cuando el usuario hace click, cambiando velocidad, reproduciendo, pausando, etc.

---

**Resultado Esperado de la Fase 2**: La barra de controles es visible arriba del timeline, todos los botones están conectados y funcionan. El usuario puede reproducir, pausar, detener, y cambiar la velocidad de reproducción. El label de tiempo se actualiza cuando cambia la posición.

---

## FASE 3: Sincronización Visual y Actualización de Posición

**Objetivo**: Sincronizar la posición visual del timeline con la reproducción del audio en tiempo real, actualizando el indicador de posición y los bloques activos cada 50ms durante la reproducción.

**Archivo**: `src/ui/components/timeline_widget/timeline_widget.py`

### Tarea 1: Implementar `_update_position()`

**Qué hacer**: Crear el método que se ejecuta cada 50ms durante la reproducción para actualizar la posición visual en el timeline.

**Por qué**: Necesitamos actualizar la posición visual del timeline en tiempo real mientras el audio se reproduce. Este método se llama automáticamente por el timer cada 50ms.

**Cómo hacerlo**:
- Crear el método `_update_position()` después de `_update_time_label()`:
  ```python
  def _update_position(self):
      """Actualizar posición visual durante reproducción."""
      if not self.media_player or not self._is_playing:
          return

      # Obtener posición actual del media player (en milisegundos)
      position_ms = self.media_player.position()
      position_sec = position_ms / 1000.0

      # Actualizar posición visual en timeline
      # Esto actualiza _current_position, _update_active_block(), y llama a update()
      self.set_position(position_sec)

      # Actualizar label de tiempo
      self._update_time_label()

      # Verificar si llegamos al final
      duration_ms = self.media_player.duration()
      if duration_ms > 0 and position_ms >= duration_ms - 100:  # 100ms de tolerancia
          # Llegamos al final, pausar automáticamente
          self.pause()
  ```

**Dónde**: Después de los métodos de control creados en la Fase 2.

**Qué esperar**: Durante la reproducción, la posición visual se actualiza suavemente cada 50ms, moviendo el indicador de posición y resaltando el bloque activo.

---

### Tarea 2: Modificar `set_position()` para evitar loops

**Qué hacer**: Modificar el método `set_position()` existente para evitar que se cree un loop infinito cuando el media player actualiza la posición y el timeline actualiza el media player.

**Por qué**: Si no tenemos cuidado, puede haber un loop: el media player emite `positionChanged` → actualizamos el timeline → el timeline actualiza el media player → el media player emite `positionChanged` → etc. Necesitamos un flag para evitar esto.

**Cómo hacerlo**:
- Buscar el método `set_position(position: float)` existente
- Agregar un atributo de instancia en `__init__()` (Fase 1, Tarea 2):
  ```python
  self._updating_from_player = False  # Flag para evitar loops
  ```
- Modificar `set_position()` para usar el flag:
  ```python
  def set_position(self, position: float):
      """Set the current playback position."""
      # Clamp position to restricted range if set
      if self._restricted_time_range:
          min_time, max_time = self._restricted_time_range
          self._current_position = max(min_time, min(position, max_time))
      else:
          self._current_position = max(0.0, min(position, self._duration))

      # Update active block based on current position
      self._update_active_block(self._current_position)

      # Actualizar posición del media player SOLO si no viene del player
      # Esto evita loops infinitos
      if (self.media_player
          and self.media_player.source().isValid()
          and not self._updating_from_player):
          position_ms = int(self._current_position * 1000)
          current_ms = self.media_player.position()
          # Solo actualizar si hay diferencia significativa (más de 50ms)
          if abs(current_ms - position_ms) > 50:
              self.media_player.setPosition(position_ms)

      self.update()  # Trigger repaint
  ```
- Modificar `_update_position()` para usar el flag:
  ```python
  def _update_position(self):
      """Actualizar posición visual durante reproducción."""
      if not self.media_player or not self._is_playing:
          return

      # Marcar que estamos actualizando desde el player
      self._updating_from_player = True

      try:
          position_ms = self.media_player.position()
          position_sec = position_ms / 1000.0

          # Actualizar posición visual (esto NO actualizará el player por el flag)
          self.set_position(position_sec)

          # Actualizar label de tiempo
          self._update_time_label()

          # Verificar si llegamos al final
          duration_ms = self.media_player.duration()
          if duration_ms > 0 and position_ms >= duration_ms - 100:
              self.pause()
      finally:
          # Siempre resetear el flag
          self._updating_from_player = False
  ```

**Dónde**: Modificar el método `set_position()` existente y el método `_update_position()` creado en la Tarea 1.

**Qué esperar**: No hay loops infinitos, y la posición se actualiza correctamente tanto cuando viene del player como cuando el usuario hace seek.

---

### Tarea 3: Verificar conexión del timer

**Qué hacer**: Verificar que el timer está correctamente configurado y se activa/desactiva en los momentos correctos.

**Por qué**: El timer debe estar activo solo durante la reproducción para evitar actualizaciones innecesarias cuando el audio está pausado.

**Cómo hacerlo**:
- Verificar que en `play()` se inicia el timer: `self.position_timer.start()`
- Verificar que en `pause()` se detiene el timer: `self.position_timer.stop()`
- Verificar que en `stop()` se detiene el timer: `self.position_timer.stop()`
- El timer ya está conectado en `__init__()` (Fase 1, Tarea 2): `self.position_timer.timeout.connect(self._update_position)`

**Dónde**: Revisar los métodos `play()`, `pause()`, y `stop()` creados en la Fase 1.

**Qué esperar**: El timer solo está activo durante la reproducción, actualizando la posición cada 50ms.

---

### Tarea 4: Mejorar manejo de señales del media player

**Qué hacer**: Mejorar los métodos `_on_duration_changed()` y `_on_media_error()` creados en la Fase 1 para habilitar controles y manejar errores correctamente.

**Por qué**: Cuando se carga la duración, debemos habilitar los controles. Cuando hay un error, debemos informar al usuario y deshabilitar controles.

**Cómo hacerlo**:
- Modificar `_on_duration_changed()` creado en Fase 1, Tarea 3:
  ```python
  def _on_duration_changed(self, duration_ms: int):
      """Handle duration change from media player."""
      duration_sec = duration_ms / 1000.0
      if duration_sec > 0:
          self._duration = duration_sec
          self.set_duration(duration_sec)  # Actualizar visualización
          # Habilitar controles cuando tenemos duración válida
          self._enable_playback_controls(True)
          # Actualizar label de tiempo
          self._update_time_label()
  ```
- Modificar `_on_media_error()` creado en Fase 1, Tarea 3:
  ```python
  def _on_media_error(self, error, error_string):
      """Handle media player errors."""
      print(f"Error en media player del timeline: {error_string}")
      # Deshabilitar controles si hay error
      self._enable_playback_controls(False)
      # Detener reproducción si está reproduciendo
      if self._is_playing:
          self.pause()
  ```

**Dónde**: Modificar los métodos `_on_duration_changed()` y `_on_media_error()` creados en la Fase 1.

**Qué esperar**: Los controles se habilitan cuando se carga el audio correctamente, y se deshabilitan si hay un error.

---

### Tarea 5: Verificar actualización de bloques activos

**Qué hacer**: Verificar que los bloques activos se actualizan correctamente durante la reproducción.

**Por qué**: El método `_update_active_block()` ya se llama dentro de `set_position()`, así que debería funcionar automáticamente. Solo necesitamos verificar que funciona.

**Cómo hacerlo**:
- Verificar que `set_position()` llama a `_update_active_block(self._current_position)`
- Verificar que `_update_active_block()` existe y funciona correctamente (ya está implementado)
- Verificar que `_draw_blocks()` resalta el bloque activo con borde verde (ya está implementado)

**Dónde**: Revisar el método `set_position()` y verificar que llama a `_update_active_block()`.

**Qué esperar**: Durante la reproducción, el bloque que contiene la posición actual se resalta con borde verde brillante.

---

**Resultado Esperado de la Fase 3**: La posición visual se actualiza suavemente durante la reproducción (cada 50ms), el label de tiempo se actualiza, los bloques activos se resaltan correctamente, y no hay loops infinitos. Todo funciona en tiempo real.

---

## FASE 4: Integración con Carga de Archivos y Desconexión de VideoPreview

**Objetivo**: Hacer que el timeline cargue audio automáticamente cuando se carga un archivo desde el control panel, y desconectar completamente las dependencias con VideoPreview en MainWindow.

**Archivos**:
- `src/ui/components/timeline_widget/timeline_widget.py`
- `src/ui/main_window.py`

### Tarea 1: Verificar método `load_audio_file()`

**Qué hacer**: Verificar que el método `load_audio_file()` creado en la Fase 1 funciona correctamente y mantiene compatibilidad con `load_waveform()`.

**Por qué**: Este método es el punto de entrada cuando se carga un archivo. Debe cargar tanto el waveform como el audio para reproducción.

**Cómo hacerlo**:
- Revisar el método `load_audio_file()` creado en Fase 1, Tarea 4
- Asegurar que llama a `load_waveform()` para mantener compatibilidad
- Asegurar que carga el archivo en el media player
- Verificar que maneja correctamente archivos que no existen

**Dónde**: Revisar el método `load_audio_file()` en `timeline_widget.py`.

**Qué esperar**: El método carga correctamente el waveform y el audio cuando se llama.

---

### Tarea 2: Actualizar conexiones en MainWindow

**Qué hacer**: Modificar `MainWindow._connect_signals()` para eliminar las conexiones entre preview y timeline, y conectar la carga de archivos al timeline.

**Por qué**: Necesitamos desconectar el timeline del video preview para que sean independientes. El timeline debe cargar el audio directamente cuando se carga un archivo.

**Cómo hacerlo**:
- Abrir `src/ui/main_window.py`
- Buscar el método `_connect_signals()`
- **ELIMINAR** estas líneas (comentarlas o borrarlas):
  ```python
  # ELIMINAR estas conexiones:
  self.preview.duration_changed.connect(self.timeline_widget.set_duration)
  self.preview.position_changed.connect(self.timeline_widget.set_position)
  self.timeline_widget.seek_requested.connect(self.preview.set_position)
  ```
- **MODIFICAR** esta línea:
  ```python
  # Antes:
  self.control_panel.file_loaded.connect(self.timeline_widget.load_waveform)

  # Después:
  self.control_panel.file_loaded.connect(self.timeline_widget.load_audio_file)
  ```
- Mantener todas las demás conexiones intactas

**Dónde**: En el método `_connect_signals()` de la clase `MainWindow` en `main_window.py`.

**Qué esperar**: El timeline ya no depende del video preview para obtener duración o posición, y carga el audio automáticamente cuando se carga un archivo.

---

### Tarea 3: Verificar carga independiente

**Qué hacer**: Verificar que el timeline carga el audio independientemente del video preview, incluso si el video preview no está cargado o no existe.

**Por qué**: El objetivo es que el timeline funcione completamente independiente, cargando el archivo de audio original directamente.

**Cómo hacerlo**:
- Verificar que `load_audio_file()` no depende de ninguna señal del video preview
- Verificar que el timeline puede cargar audio incluso si `preview.mp4` no existe
- Verificar que el timeline funciona correctamente cuando el video preview está en estado "sin preview"

**Dónde**: Probar manualmente cargando un archivo de audio y verificando que el timeline funciona sin el video preview.

**Qué esperar**: El timeline carga y reproduce audio correctamente incluso si no hay video preview.

---

### Tarea 4: Verificar compatibilidad con ManualSyncDialog

**Qué hacer**: Verificar que la sincronización manual sigue funcionando correctamente.

**Por qué**: El `ManualSyncDialog` tiene su propio `QMediaPlayer` independiente, así que no debería verse afectado. Pero debemos verificar que sigue funcionando.

**Cómo hacerlo**:
- Abrir el diálogo de sincronización manual
- Verificar que reproduce audio correctamente
- Verificar que los controles funcionan
- Verificar que no hay conflictos con el timeline

**Dónde**: Probar manualmente la funcionalidad de sincronización manual.

**Qué esperar**: La sincronización manual funciona exactamente igual que antes, sin cambios.

---

### Tarea 5: Limpiar recursos en `set_project_state()`

**Qué hacer**: Modificar el método `set_project_state()` existente para limpiar el media player y detener la reproducción cuando se cierra el proyecto.

**Por qué**: Cuando se cierra un proyecto, debemos limpiar todos los recursos para evitar memory leaks y estados inconsistentes.

**Cómo hacerlo**:
- Buscar el método `set_project_state(has_project: bool)` existente en `timeline_widget.py`
- Modificar para agregar limpieza del media player:
  ```python
  def set_project_state(self, has_project: bool):
      """Update widget state based on project status."""
      if not has_project:
          # Detener reproducción si está reproduciendo
          if self._is_playing:
              self.stop()

          # Limpiar media player
          if self.media_player:
              self.media_player.stop()
              self.media_player.setSource(QUrl())

          # Detener timer
          if self.position_timer.isActive():
              self.position_timer.stop()

          # Resetear estado
          self._is_playing = False
          self._playback_speed = 1.0

          # Deshabilitar controles
          self._enable_playback_controls(False)

          # Limpieza existente del waveform y bloques
          if self._waveform_loader and self._waveform_loader.isRunning():
              self._waveform_loader.quit()
              self._waveform_loader.wait()
              self._waveform_loader = None

          self._duration = 0.0
          self._current_position = 0.0
          self._blocks_model = None
          self._waveform_data = None
          self._current_file_path = None
          self._waveform_max_amplitude = None
          self._active_block_id = None
          self.update()
  ```

**Dónde**: Modificar el método `set_project_state()` existente en `timeline_widget.py`.

**Qué esperar**: Cuando se cierra un proyecto, el media player se limpia correctamente, el timer se detiene, y los controles se deshabilitan.

---

**Resultado Esperado de la Fase 4**: El timeline carga audio automáticamente cuando se carga un archivo, funciona completamente independiente del VideoPreview, limpia recursos correctamente al cerrar el proyecto, y la sincronización manual sigue funcionando.

---

## FASE 5: Refinamiento y Pruebas

**Objetivo**: Asegurar que todo funciona correctamente, sin conflictos, con buena experiencia de usuario, y sin memory leaks.

**Archivos**: Todos los modificados

### Tarea 1: Pruebas de funcionalidad básica

**Qué hacer**: Probar todas las funcionalidades básicas del timeline con controles de reproducción.

**Por qué**: Necesitamos verificar que todo lo implementado funciona correctamente antes de considerar la tarea completa.

**Cómo hacerlo**:
- ✅ **Timeline carga audio independientemente**: Cargar un archivo de audio y verificar que el timeline muestra el waveform y puede reproducir, sin necesidad de que exista un video preview
- ✅ **Controles funcionan**: Probar play, pause, stop - verificar que los botones cambian de estado correctamente
- ✅ **Posición se actualiza**: Reproducir audio y verificar que el indicador de posición se mueve suavemente cada 50ms
- ✅ **Bloques activos se resaltan**: Verificar que durante la reproducción, el bloque que contiene la posición actual se resalta con borde verde
- ✅ **Velocidad funciona**: Probar cambiar la velocidad de 0.5x a 2.0x, verificar que el audio se reproduce a la velocidad correcta y el label se actualiza
- ✅ **Stop resetea posición**: Presionar stop y verificar que la posición vuelve a 0:00
- ✅ **Time label se actualiza**: Verificar que el label muestra "MM:SS / MM:SS" correctamente y se actualiza durante la reproducción

**Dónde**: Probar manualmente en la aplicación.

**Qué esperar**: Todas las funcionalidades básicas funcionan correctamente.

---

### Tarea 2: Pruebas de independencia

**Qué hacer**: Verificar que el timeline y el video preview funcionan completamente independientes.

**Por qué**: El objetivo principal es que sean independientes, así que debemos verificar que no hay conflictos ni dependencias.

**Cómo hacerlo**:
- ✅ **Video preview funciona normalmente**: Verificar que el video preview sigue funcionando con sus propios controles
- ✅ **Reproducción simultánea**: Reproducir audio en el timeline y video en el preview al mismo tiempo, verificar que no hay conflictos
- ✅ **Controles independientes**: Verificar que los botones del timeline solo afectan al timeline, y los del preview solo al preview
- ✅ **Timeline sin preview**: Cargar un archivo de audio sin generar preview, verificar que el timeline funciona correctamente

**Dónde**: Probar manualmente en la aplicación.

**Qué esperar**: El timeline y el video preview funcionan completamente independientes, sin conflictos.

---

### Tarea 3: Pruebas de compatibilidad

**Qué hacer**: Verificar que no se rompió ninguna funcionalidad existente.

**Por qué**: Es importante asegurar que los cambios no afectaron negativamente otras funcionalidades.

**Cómo hacerlo**:
- ✅ **Sincronización manual funciona**: Abrir el diálogo de sincronización manual y verificar que funciona igual que antes
- ✅ **Edición de bloques funciona**: Hacer drag & drop de bloques en el timeline, verificar que se actualizan los timings
- ✅ **Resize de bloques funciona**: Redimensionar bloques arrastrando los bordes, verificar que funciona
- ✅ **Zoom y scroll funcionan**: Usar Ctrl+rueda para zoom, rueda para scroll, verificar que funciona
- ✅ **Click para seek funciona**: Hacer click en el timeline para cambiar posición, verificar que pausa la reproducción si está reproduciendo (según `timeline_clicked` signal)

**Dónde**: Probar manualmente en la aplicación.

**Qué esperar**: Todas las funcionalidades existentes siguen funcionando correctamente.

---

### Tarea 4: Pruebas de gestión de recursos

**Qué hacer**: Verificar que no hay memory leaks y que los recursos se limpian correctamente.

**Por qué**: Es importante para la estabilidad de la aplicación a largo plazo.

**Cómo hacerlo**:
- ✅ **Media player se limpia**: Cerrar un proyecto y verificar que el media player se limpia (no reproduce audio residual)
- ✅ **Timer se detiene**: Cerrar un proyecto y verificar que el timer se detiene (no hay actualizaciones residuales)
- ✅ **No hay memory leaks**: Usar herramientas de profiling (como `memory_profiler` o el profiler de PyQt) para verificar que no hay memory leaks después de abrir/cerrar varios proyectos
- ✅ **Señales se desconectan**: Verificar que cuando se cierra el proyecto, las señales se desconectan correctamente (no hay callbacks residuales)

**Dónde**: Probar manualmente y con herramientas de profiling.

**Qué esperar**: No hay memory leaks y los recursos se limpian correctamente.

---

### Tarea 5: Ajustes finales de UX

**Qué hacer**: Verificar y ajustar la experiencia de usuario para que sea óptima.

**Por qué**: Una buena UX es importante para que la aplicación sea fácil de usar.

**Cómo hacerlo**:
- ✅ **Barra compacta**: Verificar que la barra de controles tiene ~40-50px de altura y no ocupa mucho espacio
- ✅ **Tooltips descriptivos**: Pasar el mouse sobre los botones y verificar que tienen tooltips claros
- ✅ **Feedback inmediato**: Hacer click en los botones y verificar que el feedback visual es inmediato (botones cambian de estado al instante)
- ✅ **Estilo consistente**: Verificar que los controles tienen el mismo estilo que los del video preview (colores, fuentes, tamaños)
- ✅ **Responsive**: Redimensionar la ventana y verificar que la barra se adapta al ancho del timeline
- ✅ **Formato de tiempo**: Verificar que el formato de tiempo es consistente (MM:SS) y legible

**Dónde**: Probar manualmente en la aplicación y hacer ajustes visuales si es necesario.

**Qué esperar**: La experiencia de usuario es óptima, con controles claros, feedback inmediato, y estilo consistente.

---

**Resultado Esperado de la Fase 5**: Todo funciona correctamente, sin errores, con buena UX, sin conflictos entre componentes, sin memory leaks, y todas las funcionalidades existentes siguen funcionando.

---

## Notas de Implementación

- **Lógica de reproducción**: Debe ser idéntica a `ManualSyncDialog` para consistencia (mismo intervalo de timer: 50ms, mismas velocidades: [0.5, 0.75, 1.0, 1.25, 1.5, 2.0])
- **Estilo**: Los controles deben tener el mismo estilo que los del video preview (referencia: `VideoPreview._create_playback_controls()`)
- **Referencias**: Usar `ManualSyncDialog` como referencia para lógica de reproducción, y `VideoPreview` como referencia para estilo de controles
