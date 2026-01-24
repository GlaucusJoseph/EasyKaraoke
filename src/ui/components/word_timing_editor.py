"""Editor visual para timing palabra-por-palabra.

Fase 4 (PLAN_FFMPEG_ASS_SYSTEM.md):
- Timeline editor para ajustar timing de palabras individuales
- Interface gráfica para sincronización palabra-por-palabra
- Preview en tiempo real de efectos karaoke
- Configuración de efectos por palabra
- Auto-generación de timing inteligente
"""

import logging
from typing import TYPE_CHECKING, List, Optional

from PySide6.QtCore import QPointF, QRectF, Qt, Signal, Slot
from PySide6.QtGui import (
    QBrush,
    QColor,
    QFont,
    QFontMetrics,
    QKeyEvent,
    QMouseEvent,
    QPainter,
    QPaintEvent,
    QPen,
    QWheelEvent,
)
from PySide6.QtWidgets import (
    QButtonGroup,
    QCheckBox,
    QComboBox,
    QDoubleSpinBox,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QMessageBox,
    QPushButton,
    QSlider,
    QSpinBox,
    QSplitter,
    QTextEdit,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from src.core.ass_subtitle_generator import KaraokeEffectType, WordEffectConfig
from src.models.lyrics import LyricBlock, WordTiming
from src.utils.word_timing_utils import (
    WordTimingGenerator,
    auto_generate_word_timings,
    detect_words_in_text,
)

if TYPE_CHECKING:
    pass

logger = logging.getLogger(__name__)


class WordTimingBar(QWidget):
    """Barra visual de timeline para una palabra."""

    # Señales
    timing_changed = Signal(int, float, float)  # word_index, start_offset, duration
    word_selected = Signal(int)  # word_index
    context_menu_requested = Signal(int, QPointF)  # word_index, position

    def __init__(self, word_index: int, word_timing: WordTiming, parent=None):
        """
        Initialize word timing bar.

        Args:
            word_index: Índice de la palabra
            word_timing: Datos de timing de la palabra
            parent: Widget padre
        """
        super().__init__(parent)
        self.word_index = word_index
        self.word_timing = word_timing
        self.is_selected = False
        self.is_hovered = False

        # Estado de edición
        self.is_dragging = False
        self.drag_mode = None  # "move", "resize_left", "resize_right"
        self.drag_start_pos = QPointF()

        # Configuración visual
        self.setMinimumHeight(30)
        self.setMaximumHeight(30)
        self.setMouseTracking(True)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)

        # Colores
        self.normal_color = QColor(100, 150, 200)
        self.selected_color = QColor(255, 165, 0)
        self.hover_color = QColor(120, 170, 220)
        self.text_color = QColor(255, 255, 255)

    def set_timing(self, start_offset: float, duration: float) -> None:
        """Actualiza el timing de la palabra."""
        self.word_timing.start_offset = start_offset
        self.word_timing.duration = duration
        self.update()

    def set_selected(self, selected: bool) -> None:
        """Establece si la palabra está seleccionada."""
        if self.is_selected != selected:
            self.is_selected = selected
            self.update()

    def paintEvent(self, event: QPaintEvent) -> None:
        """Pinta la barra de timing."""
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)

        rect = self.rect()

        # Color de fondo según estado
        if self.is_selected:
            bg_color = self.selected_color
        elif self.is_hovered:
            bg_color = self.hover_color
        else:
            bg_color = self.normal_color

        # Dibujar fondo con bordes redondeados
        painter.setBrush(QBrush(bg_color))
        painter.setPen(QPen(bg_color.darker(120), 1))
        painter.drawRoundedRect(rect, 4, 4)

        # Dibujar texto de la palabra
        painter.setPen(QPen(self.text_color))
        font = QFont("Arial", 9, QFont.Weight.Bold)
        painter.setFont(font)

        # Calcular posición del texto centrado
        fm = QFontMetrics(font)
        text = self.word_timing.word
        text_rect = fm.boundingRect(text)

        # Truncar texto si es muy largo
        if text_rect.width() > rect.width() - 10:
            text = fm.elidedText(text, Qt.TextElideMode.ElideRight, rect.width() - 10)

        text_x = rect.x() + (rect.width() - fm.horizontalAdvance(text)) // 2
        text_y = rect.y() + (rect.height() + fm.height()) // 2 - fm.descent()

        painter.drawText(text_x, text_y, text)

        # Dibujar indicadores de resize si está seleccionada
        if self.is_selected:
            handle_size = 6

            # Handle izquierdo
            left_handle = QRectF(
                rect.x() + 1,
                rect.y() + (rect.height() - handle_size) // 2,
                handle_size,
                handle_size,
            )
            painter.setBrush(QBrush(QColor(255, 255, 255, 180)))
            painter.setPen(QPen(QColor(0, 0, 0), 1))
            painter.drawRect(left_handle)

            # Handle derecho
            right_handle = QRectF(
                rect.right() - handle_size - 1,
                rect.y() + (rect.height() - handle_size) // 2,
                handle_size,
                handle_size,
            )
            painter.drawRect(right_handle)

    def mousePressEvent(self, event: QMouseEvent) -> None:
        """Maneja click del mouse."""
        if event.button() == Qt.MouseButton.LeftButton:
            self.word_selected.emit(self.word_index)

            # Determinar modo de arrastre
            handle_size = 6
            if event.position().x() <= handle_size + 2:
                self.drag_mode = "resize_left"
            elif event.position().x() >= self.width() - handle_size - 2:
                self.drag_mode = "resize_right"
            else:
                self.drag_mode = "move"

            self.is_dragging = True
            self.drag_start_pos = event.position()

        elif event.button() == Qt.MouseButton.RightButton:
            self.context_menu_requested.emit(self.word_index, event.position())

    def mouseMoveEvent(self, event: QMouseEvent) -> None:
        """Maneja movimiento del mouse."""
        if self.is_dragging and self.drag_mode:
            delta_x = event.position().x() - self.drag_start_pos.x()

            # Convertir delta a tiempo (simplificado - necesita coordenadas del timeline)
            # La implementación completa requiere conocer la escala temporal del timeline padre
            pass

        # Actualizar cursor según posición
        handle_size = 6
        if (
            event.position().x() <= handle_size + 2
            or event.position().x() >= self.width() - handle_size - 2
        ):
            self.setCursor(Qt.CursorShape.SizeHorCursor)
        else:
            self.setCursor(Qt.CursorShape.OpenHandCursor)

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:
        """Maneja release del mouse."""
        if self.is_dragging:
            self.is_dragging = False
            self.drag_mode = None
            self.setCursor(Qt.CursorShape.ArrowCursor)

    def enterEvent(self, event) -> None:
        """Mouse entra en el widget."""
        self.is_hovered = True
        self.update()

    def leaveEvent(self, event) -> None:
        """Mouse sale del widget."""
        self.is_hovered = False
        if not self.is_dragging:
            self.setCursor(Qt.CursorShape.ArrowCursor)
        self.update()


class WordTimelineWidget(QWidget):
    """Widget de timeline para edición visual de word timing."""

    # Señales
    timing_changed = Signal()  # Timing cambió
    word_selected = Signal(int)  # Palabra seleccionada
    duration_changed = Signal(float)  # Duración total cambió

    def __init__(self, parent=None):
        """Initialize word timeline widget."""
        super().__init__(parent)

        # Datos
        self.word_timings: List[WordTiming] = []
        self.total_duration = 5.0  # Duración por defecto
        self.selected_word_index = -1

        # Configuración de escala
        self.pixels_per_second = 100  # 100 píxeles por segundo
        self.min_pixels_per_second = 20
        self.max_pixels_per_second = 500

        # Estado de scroll
        self.scroll_offset = 0

        # Configuración visual
        self.setMinimumHeight(100)
        self.setMouseTracking(True)

        # Colores
        self.bg_color = QColor(45, 45, 45)
        self.grid_color = QColor(70, 70, 70)
        self.ruler_color = QColor(200, 200, 200)
        self.playhead_color = QColor(255, 0, 0)

        # Playhead (indicador de posición actual)
        self.playhead_position = 0.0  # Posición en segundos

        # Barras de palabras
        self.word_bars: List[WordTimingBar] = []
        self._create_word_bars()

    def set_word_timings(
        self, word_timings: List[WordTiming], total_duration: float
    ) -> None:
        """
        Establece los word timings a editar.

        Args:
            word_timings: Lista de timings de palabras
            total_duration: Duración total del bloque
        """
        self.word_timings = word_timings[:]
        self.total_duration = total_duration
        self.selected_word_index = -1

        # Recrear barras de palabras
        self._create_word_bars()
        self.update()

    def get_word_timings(self) -> List[WordTiming]:
        """Obtiene los word timings actuales."""
        return self.word_timings[:]

    def set_playhead_position(self, position: float) -> None:
        """Establece posición del playhead."""
        if self.playhead_position != position:
            self.playhead_position = position
            self.update()

    def zoom_in(self) -> None:
        """Aumenta zoom del timeline."""
        self.pixels_per_second = min(
            self.pixels_per_second * 1.5, self.max_pixels_per_second
        )
        self.update()

    def zoom_out(self) -> None:
        """Disminuye zoom del timeline."""
        self.pixels_per_second = max(
            self.pixels_per_second / 1.5, self.min_pixels_per_second
        )
        self.update()

    def _create_word_bars(self) -> None:
        """Crea barras de timing para cada palabra."""
        # Limpiar barras existentes
        for bar in self.word_bars:
            bar.setParent(None)
        self.word_bars.clear()

        # Crear nuevas barras
        for i, word_timing in enumerate(self.word_timings):
            bar = WordTimingBar(i, word_timing, self)
            bar.timing_changed.connect(self._on_word_timing_changed)
            bar.word_selected.connect(self._on_word_selected)
            bar.context_menu_requested.connect(self._on_context_menu_requested)

            self.word_bars.append(bar)

        self._update_word_bar_positions()

    def _update_word_bar_positions(self) -> None:
        """Actualiza posiciones de las barras según timing."""
        timeline_y = 50  # Y position for word bars
        bar_height = 30

        for i, (bar, word_timing) in enumerate(zip(self.word_bars, self.word_timings)):
            # Calcular posición y tamaño en píxeles
            start_x = (
                int(word_timing.start_offset * self.pixels_per_second)
                - self.scroll_offset
            )
            width = int(word_timing.duration * self.pixels_per_second)

            # Posicionar barra
            bar.setGeometry(start_x, timeline_y, max(width, 20), bar_height)
            bar.setVisible(start_x + width > 0 and start_x < self.width())

    def paintEvent(self, event: QPaintEvent) -> None:
        """Pinta el timeline."""
        painter = QPainter(self)
        painter.fillRect(self.rect(), self.bg_color)

        # Dibujar grid temporal
        self._draw_time_grid(painter)

        # Dibujar ruler
        self._draw_ruler(painter)

        # Dibujar playhead
        self._draw_playhead(painter)

        # Actualizar posiciones de barras
        self._update_word_bar_positions()

    def _draw_time_grid(self, painter: QPainter) -> None:
        """Dibuja grid temporal de fondo."""
        painter.setPen(QPen(self.grid_color, 1))

        # Líneas verticales cada segundo
        for second in range(int(self.total_duration) + 1):
            x = int(second * self.pixels_per_second) - self.scroll_offset
            if 0 <= x <= self.width():
                painter.drawLine(x, 0, x, self.height())

        # Líneas verticales cada 0.1 segundo (más tenues)
        painter.setPen(QPen(self.grid_color.lighter(130), 1))
        for tenth in range(int(self.total_duration * 10) + 1):
            x = int((tenth * 0.1) * self.pixels_per_second) - self.scroll_offset
            if 0 <= x <= self.width() and tenth % 10 != 0:  # Skip full seconds
                painter.drawLine(x, 20, x, self.height())

    def _draw_ruler(self, painter: QPainter) -> None:
        """Dibuja ruler temporal superior."""
        painter.setPen(QPen(self.ruler_color))
        painter.drawLine(0, 20, self.width(), 20)

        # Marcas de tiempo
        font = QFont("Arial", 8)
        painter.setFont(font)

        for second in range(int(self.total_duration) + 1):
            x = int(second * self.pixels_per_second) - self.scroll_offset
            if 0 <= x <= self.width():
                painter.drawLine(x, 15, x, 25)
                painter.drawText(x + 2, 12, f"{second}s")

    def _draw_playhead(self, painter: QPainter) -> None:
        """Dibuja playhead (indicador de posición)."""
        x = int(self.playhead_position * self.pixels_per_second) - self.scroll_offset

        if 0 <= x <= self.width():
            painter.setPen(QPen(self.playhead_color, 2))
            painter.drawLine(x, 0, x, self.height())

            # Triángulo superior
            painter.setBrush(QBrush(self.playhead_color))
            triangle = [QPointF(x, 0), QPointF(x - 5, 10), QPointF(x + 5, 10)]
            painter.drawPolygon(triangle)

    def wheelEvent(self, event: QWheelEvent) -> None:
        """Maneja zoom con rueda del mouse."""
        if event.modifiers() & Qt.KeyboardModifier.ControlModifier:
            # Zoom
            delta = event.angleDelta().y()
            if delta > 0:
                self.zoom_in()
            else:
                self.zoom_out()
        else:
            # Scroll horizontal
            delta = event.angleDelta().y()
            self.scroll_offset -= delta // 4
            self.scroll_offset = max(0, self.scroll_offset)
            self.update()

    def keyPressEvent(self, event: QKeyEvent) -> None:
        """Maneja teclas."""
        if event.key() == Qt.Key.Key_Left:
            self.scroll_offset = max(0, self.scroll_offset - 20)
            self.update()
        elif event.key() == Qt.Key.Key_Right:
            self.scroll_offset += 20
            self.update()
        elif event.key() == Qt.Key.Key_Plus or event.key() == Qt.Key.Key_Equal:
            self.zoom_in()
        elif event.key() == Qt.Key.Key_Minus:
            self.zoom_out()

    @Slot(int, float, float)
    def _on_word_timing_changed(
        self, word_index: int, start_offset: float, duration: float
    ) -> None:
        """Maneja cambio de timing de palabra."""
        if 0 <= word_index < len(self.word_timings):
            self.word_timings[word_index].start_offset = start_offset
            self.word_timings[word_index].duration = duration
            self.timing_changed.emit()

    @Slot(int)
    def _on_word_selected(self, word_index: int) -> None:
        """Maneja selección de palabra."""
        # Deseleccionar palabra anterior
        if 0 <= self.selected_word_index < len(self.word_bars):
            self.word_bars[self.selected_word_index].set_selected(False)

        # Seleccionar nueva palabra
        self.selected_word_index = word_index
        if 0 <= word_index < len(self.word_bars):
            self.word_bars[word_index].set_selected(True)

        self.word_selected.emit(word_index)

    @Slot(int, QPointF)
    def _on_context_menu_requested(self, word_index: int, position: QPointF) -> None:
        """Maneja menú contextual en palabra."""
        # TODO: Implementar menú contextual
        pass


class WordEffectPanel(QWidget):
    """Panel de configuración de efectos karaoke."""

    # Señales
    effect_changed = Signal()

    def __init__(self, parent=None):
        """Initialize effect configuration panel."""
        super().__init__(parent)

        # Configuración actual
        self.current_config = WordEffectConfig()

        self._setup_ui()
        self._connect_signals()

    def _setup_ui(self) -> None:
        """Configura la interfaz de usuario."""
        layout = QVBoxLayout()
        layout.setContentsMargins(10, 10, 10, 10)
        layout.setSpacing(10)

        # Título
        title = QLabel("Efectos Karaoke")
        title.setStyleSheet("font-size: 14px; font-weight: bold; color: #333;")
        layout.addWidget(title)

        # Tipo de efecto
        effect_group = QGroupBox("Tipo de Efecto")
        effect_layout = QVBoxLayout()

        self.effect_combo = QComboBox()
        self.effect_combo.addItems(
            [
                "Highlight (Classic)",
                "Fill (Progressive)",
                "Bounce (Rebote)",
                "Typewriter (Secuencial)",
                "Glow (Brillo)",
                "Zoom (Escalado)",
                "Outline (Contorno)",
            ]
        )
        effect_layout.addWidget(self.effect_combo)

        # Presets rápidos
        preset_layout = QHBoxLayout()
        preset_label = QLabel("Presets:")
        preset_layout.addWidget(preset_label)

        self.preset_buttons = QButtonGroup()
        presets = [
            ("Classic", "karaoke_classic"),
            ("Fill", "karaoke_fill"),
            ("Bouncy", "bouncy_karaoke"),
            ("Glow", "glowing_karaoke"),
            ("Zoom", "zoom_karaoke"),
        ]

        for name, preset_id in presets:
            btn = QToolButton()
            btn.setText(name)
            btn.setCheckable(True)
            btn.setProperty("preset_id", preset_id)
            self.preset_buttons.addButton(btn)
            preset_layout.addWidget(btn)

        effect_layout.addLayout(preset_layout)
        effect_group.setLayout(effect_layout)
        layout.addWidget(effect_group)

        # Configuración de colores
        color_group = QGroupBox("Colores")
        color_layout = QVBoxLayout()

        # Color activo
        active_color_layout = QHBoxLayout()
        active_color_layout.addWidget(QLabel("Color Activo:"))
        self.active_color_btn = QPushButton("#FFFF00")
        self.active_color_btn.setStyleSheet("background-color: #FFFF00; color: black;")
        active_color_layout.addWidget(self.active_color_btn)
        color_layout.addLayout(active_color_layout)

        # Color inactivo
        inactive_color_layout = QHBoxLayout()
        inactive_color_layout.addWidget(QLabel("Color Inactivo:"))
        self.inactive_color_btn = QPushButton("#FFFFFF")
        self.inactive_color_btn.setStyleSheet(
            "background-color: #FFFFFF; color: black;"
        )
        inactive_color_layout.addWidget(self.inactive_color_btn)
        color_layout.addLayout(inactive_color_layout)

        # Color de relleno
        fill_color_layout = QHBoxLayout()
        fill_color_layout.addWidget(QLabel("Color Relleno:"))
        self.fill_color_btn = QPushButton("#FF6600")
        self.fill_color_btn.setStyleSheet("background-color: #FF6600; color: white;")
        fill_color_layout.addWidget(self.fill_color_btn)
        color_layout.addLayout(fill_color_layout)

        color_group.setLayout(color_layout)
        layout.addWidget(color_group)

        # Configuración de animación
        anim_group = QGroupBox("Animación")
        anim_layout = QVBoxLayout()

        # Duración de transición
        transition_layout = QHBoxLayout()
        transition_layout.addWidget(QLabel("Transición (s):"))
        self.transition_spin = QDoubleSpinBox()
        self.transition_spin.setRange(0.05, 2.0)
        self.transition_spin.setSingleStep(0.05)
        self.transition_spin.setValue(0.1)
        transition_layout.addWidget(self.transition_spin)
        anim_layout.addLayout(transition_layout)

        # Altura de rebote
        bounce_layout = QHBoxLayout()
        bounce_layout.addWidget(QLabel("Altura Rebote (px):"))
        self.bounce_spin = QSpinBox()
        self.bounce_spin.setRange(5, 100)
        self.bounce_spin.setValue(20)
        bounce_layout.addWidget(self.bounce_spin)
        anim_layout.addLayout(bounce_layout)

        # Factor de zoom
        zoom_layout = QHBoxLayout()
        zoom_layout.addWidget(QLabel("Factor Zoom:"))
        self.zoom_spin = QDoubleSpinBox()
        self.zoom_spin.setRange(1.0, 3.0)
        self.zoom_spin.setSingleStep(0.1)
        self.zoom_spin.setValue(1.2)
        zoom_layout.addWidget(self.zoom_spin)
        anim_layout.addLayout(zoom_layout)

        anim_group.setLayout(anim_layout)
        layout.addWidget(anim_group)

        # Efectos adicionales
        fx_group = QGroupBox("Efectos Adicionales")
        fx_layout = QVBoxLayout()

        self.fade_in_check = QCheckBox("Fade In")
        self.fade_in_check.setChecked(True)
        fx_layout.addWidget(self.fade_in_check)

        self.fade_out_check = QCheckBox("Fade Out")
        self.fade_out_check.setChecked(True)
        fx_layout.addWidget(self.fade_out_check)

        fx_group.setLayout(fx_layout)
        layout.addWidget(fx_group)

        # Botones de acción
        buttons_layout = QHBoxLayout()

        self.preview_btn = QPushButton("🎬 Preview")
        self.preview_btn.setStyleSheet(
            "background-color: #4CAF50; color: white; padding: 8px;"
        )
        buttons_layout.addWidget(self.preview_btn)

        self.reset_btn = QPushButton("↺ Reset")
        buttons_layout.addWidget(self.reset_btn)

        layout.addLayout(buttons_layout)

        layout.addStretch()
        self.setLayout(layout)

    def _connect_signals(self) -> None:
        """Conecta señales de los controles."""
        self.effect_combo.currentIndexChanged.connect(self._update_effect_type)
        self.transition_spin.valueChanged.connect(self._update_config)
        self.bounce_spin.valueChanged.connect(self._update_config)
        self.zoom_spin.valueChanged.connect(self._update_config)
        self.fade_in_check.toggled.connect(self._update_config)
        self.fade_out_check.toggled.connect(self._update_config)

        # Presets
        self.preset_buttons.buttonClicked.connect(self._apply_preset)

        # Botones de acción
        self.reset_btn.clicked.connect(self._reset_config)

    def get_effect_config(self) -> WordEffectConfig:
        """Obtiene configuración actual de efectos."""
        return self.current_config

    def set_effect_config(self, config: WordEffectConfig) -> None:
        """Establece configuración de efectos."""
        self.current_config = config
        self._update_ui_from_config()

    @Slot()
    def _update_effect_type(self) -> None:
        """Actualiza tipo de efecto."""
        effect_types = [
            KaraokeEffectType.HIGHLIGHT,
            KaraokeEffectType.FILL,
            KaraokeEffectType.BOUNCE,
            KaraokeEffectType.TYPEWRITER,
            KaraokeEffectType.GLOW,
            KaraokeEffectType.ZOOM,
            KaraokeEffectType.OUTLINE,
        ]

        index = self.effect_combo.currentIndex()
        if 0 <= index < len(effect_types):
            self.current_config.effect_type = effect_types[index]
            self.effect_changed.emit()

    @Slot()
    def _update_config(self) -> None:
        """Actualiza configuración desde controles UI."""
        self.current_config.transition_duration = self.transition_spin.value()
        self.current_config.bounce_height = self.bounce_spin.value()
        self.current_config.zoom_scale = self.zoom_spin.value()
        self.current_config.fade_in = self.fade_in_check.isChecked()
        self.current_config.fade_out = self.fade_out_check.isChecked()

        self.effect_changed.emit()

    @Slot()
    def _apply_preset(self, button) -> None:
        """Aplica preset seleccionado."""
        preset_id = button.property("preset_id")
        if preset_id:
            self.current_config = WordEffectConfig.get_preset(preset_id)
            self._update_ui_from_config()
            self.effect_changed.emit()

    @Slot()
    def _reset_config(self) -> None:
        """Resetea configuración a valores por defecto."""
        self.current_config = WordEffectConfig()
        self._update_ui_from_config()
        self.effect_changed.emit()

    def _update_ui_from_config(self) -> None:
        """Actualiza UI desde configuración actual."""
        # Actualizar controles sin emitir señales
        self.effect_combo.blockSignals(True)
        self.transition_spin.blockSignals(True)
        self.bounce_spin.blockSignals(True)
        self.zoom_spin.blockSignals(True)
        self.fade_in_check.blockSignals(True)
        self.fade_out_check.blockSignals(True)

        # Establecer valores
        effect_index = list(KaraokeEffectType).index(self.current_config.effect_type)
        self.effect_combo.setCurrentIndex(effect_index)

        self.transition_spin.setValue(self.current_config.transition_duration)
        self.bounce_spin.setValue(self.current_config.bounce_height)
        self.zoom_spin.setValue(self.current_config.zoom_scale)
        self.fade_in_check.setChecked(self.current_config.fade_in)
        self.fade_out_check.setChecked(self.current_config.fade_out)

        # Reactivar señales
        self.effect_combo.blockSignals(False)
        self.transition_spin.blockSignals(False)
        self.bounce_spin.blockSignals(False)
        self.zoom_spin.blockSignals(False)
        self.fade_in_check.blockSignals(False)
        self.fade_out_check.blockSignals(False)


class WordTimingEditor(QWidget):
    """Editor completo de word timing con timeline y configuración de efectos."""

    # Señales
    timing_changed = Signal()
    preview_requested = Signal()

    def __init__(self, parent=None):
        """Initialize word timing editor."""
        super().__init__(parent)

        # Datos
        self.current_block: Optional[LyricBlock] = None
        self.timing_generator = WordTimingGenerator()

        self._setup_ui()
        self._connect_signals()

    def _setup_ui(self) -> None:
        """Configura la interfaz principal."""
        layout = QVBoxLayout()
        layout.setContentsMargins(5, 5, 5, 5)
        layout.setSpacing(5)

        # Header con controles principales
        header_layout = QHBoxLayout()

        # Título
        title = QLabel("Editor de Word Timing")
        title.setStyleSheet("font-size: 16px; font-weight: bold; color: #333;")
        header_layout.addWidget(title)

        header_layout.addStretch()

        # Controles de generación automática
        auto_gen_label = QLabel("Auto-generar:")
        header_layout.addWidget(auto_gen_label)

        self.auto_method_combo = QComboBox()
        self.auto_method_combo.addItems(["Uniforme", "Por Sílabas", "Adaptativo"])
        self.auto_method_combo.setCurrentIndex(2)  # Adaptativo por defecto
        header_layout.addWidget(self.auto_method_combo)

        self.auto_generate_btn = QPushButton("🔄 Generar")
        self.auto_generate_btn.setToolTip("Generar timing automático")
        header_layout.addWidget(self.auto_generate_btn)

        layout.addLayout(header_layout)

        # Splitter principal
        splitter = QSplitter(Qt.Orientation.Horizontal)

        # Panel izquierdo - Timeline
        timeline_widget = QWidget()
        timeline_layout = QVBoxLayout()
        timeline_layout.setContentsMargins(0, 0, 0, 0)

        # Controles de timeline
        timeline_controls = QHBoxLayout()

        # Info de duración
        self.duration_label = QLabel("Duración: 0.0s")
        timeline_controls.addWidget(self.duration_label)

        timeline_controls.addStretch()

        # Controles de zoom
        zoom_layout = QHBoxLayout()
        zoom_layout.addWidget(QLabel("Zoom:"))

        self.zoom_out_btn = QPushButton("−")
        self.zoom_out_btn.setMaximumWidth(30)
        zoom_layout.addWidget(self.zoom_out_btn)

        self.zoom_slider = QSlider(Qt.Orientation.Horizontal)
        self.zoom_slider.setRange(20, 500)
        self.zoom_slider.setValue(100)
        self.zoom_slider.setMaximumWidth(100)
        zoom_layout.addWidget(self.zoom_slider)

        self.zoom_in_btn = QPushButton("+")
        self.zoom_in_btn.setMaximumWidth(30)
        zoom_layout.addWidget(self.zoom_in_btn)

        timeline_controls.addLayout(zoom_layout)

        timeline_layout.addLayout(timeline_controls)

        # Timeline widget
        self.timeline = WordTimelineWidget()
        timeline_layout.addWidget(self.timeline)

        # Texto del bloque
        text_group = QGroupBox("Texto del Bloque")
        text_layout = QVBoxLayout()

        self.text_edit = QTextEdit()
        self.text_edit.setMaximumHeight(60)
        self.text_edit.setPlaceholderText("Texto del bloque de lyrics...")
        text_layout.addWidget(self.text_edit)

        text_group.setLayout(text_layout)
        timeline_layout.addWidget(text_group)

        timeline_widget.setLayout(timeline_layout)
        splitter.addWidget(timeline_widget)

        # Panel derecho - Configuración de efectos
        self.effect_panel = WordEffectPanel()
        splitter.addWidget(self.effect_panel)

        # Configurar proporciones del splitter
        splitter.setSizes([600, 300])

        layout.addWidget(splitter)

        # Panel inferior - Controles de acción
        actions_layout = QHBoxLayout()

        # Información de la palabra seleccionada
        self.word_info_label = QLabel("Selecciona una palabra para editar")
        self.word_info_label.setStyleSheet("color: #666; font-style: italic;")
        actions_layout.addWidget(self.word_info_label)

        actions_layout.addStretch()

        # Botones de acción
        self.preview_btn = QPushButton("🎬 Preview Karaoke")
        self.preview_btn.setStyleSheet(
            "background-color: #2196F3; color: white; padding: 8px 16px;"
        )
        actions_layout.addWidget(self.preview_btn)

        self.export_btn = QPushButton("💾 Aplicar Cambios")
        self.export_btn.setStyleSheet(
            "background-color: #4CAF50; color: white; padding: 8px 16px;"
        )
        actions_layout.addWidget(self.export_btn)

        layout.addLayout(actions_layout)

        self.setLayout(layout)

    def _connect_signals(self) -> None:
        """Conecta señales entre componentes."""
        # Timeline
        self.timeline.timing_changed.connect(self._on_timing_changed)
        self.timeline.word_selected.connect(self._on_word_selected)

        # Controles de zoom
        self.zoom_in_btn.clicked.connect(self.timeline.zoom_in)
        self.zoom_out_btn.clicked.connect(self.timeline.zoom_out)
        self.zoom_slider.valueChanged.connect(self._on_zoom_changed)

        # Auto-generación
        self.auto_generate_btn.clicked.connect(self._auto_generate_timing)

        # Texto
        self.text_edit.textChanged.connect(self._on_text_changed)

        # Efectos
        self.effect_panel.effect_changed.connect(self.timing_changed)

        # Botones de acción
        self.preview_btn.clicked.connect(self.preview_requested)
        self.export_btn.clicked.connect(self._apply_changes)

    def set_lyric_block(self, block: LyricBlock) -> None:
        """
        Establece el bloque de lyrics a editar.

        Args:
            block: Bloque de lyrics con word timings
        """
        self.current_block = block

        if block:
            # Actualizar texto
            self.text_edit.blockSignals(True)
            self.text_edit.setPlainText(block.text)
            self.text_edit.blockSignals(False)

            # Calcular duración total
            duration = block.end_time - block.start_time
            self.duration_label.setText(f"Duración: {duration:.2f}s")

            # Si no hay word timings, generar automáticamente
            if not block.word_timings:
                self._auto_generate_timing()
            else:
                # Actualizar timeline con timings existentes
                self.timeline.set_word_timings(block.word_timings, duration)

        else:
            self.text_edit.clear()
            self.duration_label.setText("Duración: 0.0s")
            self.timeline.set_word_timings([], 0.0)

    def get_lyric_block(self) -> Optional[LyricBlock]:
        """Obtiene el bloque actual con timing actualizado."""
        if not self.current_block:
            return None

        # Actualizar word timings desde timeline
        word_timings = self.timeline.get_word_timings()
        self.current_block.word_timings = word_timings
        self.current_block.enable_word_effects = len(word_timings) > 0

        return self.current_block

    def get_effect_config(self) -> WordEffectConfig:
        """Obtiene configuración de efectos karaoke."""
        return self.effect_panel.get_effect_config()

    @Slot()
    def _auto_generate_timing(self) -> None:
        """Genera timing automático para las palabras."""
        if not self.current_block:
            return

        text = self.text_edit.toPlainText().strip()
        if not text:
            return

        # Determinar método de generación
        method_map = {0: "even", 1: "syllable", 2: "adaptive"}
        method = method_map.get(self.auto_method_combo.currentIndex(), "adaptive")

        # Generar timing
        duration = self.current_block.end_time - self.current_block.start_time

        try:
            word_timings_data = auto_generate_word_timings(
                text, duration, method=method, padding_start=0.1, padding_end=0.1
            )

            # Convertir a WordTiming objects
            word_timings = []
            for word_data in word_timings_data:
                word_timing = WordTiming(
                    word=word_data.word,
                    start_time=word_data.start_offset,
                    end_time=word_data.end_offset,
                    effects={},
                )
                word_timings.append(word_timing)

            # Actualizar timeline
            self.timeline.set_word_timings(word_timings, duration)

            logger.info(
                f"Generated {len(word_timings)} word timings using {method} method"
            )

        except Exception as e:
            logger.error(f"Error generating automatic timing: {e}")
            QMessageBox.warning(
                self,
                "Error de Generación",
                f"No se pudo generar timing automático: {str(e)}",
            )

    @Slot()
    def _on_timing_changed(self) -> None:
        """Maneja cambio de timing en el timeline."""
        self.timing_changed.emit()

    @Slot(int)
    def _on_word_selected(self, word_index: int) -> None:
        """Maneja selección de palabra en timeline."""
        word_timings = self.timeline.get_word_timings()

        if 0 <= word_index < len(word_timings):
            word_timing = word_timings[word_index]
            self.word_info_label.setText(
                f"Palabra: '{word_timing.word}' | "
                f"Inicio: {word_timing.start_time:.2f}s | "
                f"Duración: {word_timing.duration:.2f}s"
            )
        else:
            self.word_info_label.setText("Selecciona una palabra para editar")

    @Slot(int)
    def _on_zoom_changed(self, value: int) -> None:
        """Maneja cambio de zoom desde slider."""
        self.timeline.pixels_per_second = value
        self.timeline.update()

    @Slot()
    def _on_text_changed(self) -> None:
        """Maneja cambio en el texto del bloque."""
        if self.current_block:
            new_text = self.text_edit.toPlainText()
            self.current_block.text = new_text

            # Si el texto cambió significativamente, preguntar si regenerar timing
            current_words = [wt.word for wt in self.timeline.get_word_timings()]
            new_words = detect_words_in_text(new_text)

            if current_words != new_words:
                reply = QMessageBox.question(
                    self,
                    "Texto Modificado",
                    "El texto ha cambiado. ¿Deseas regenerar el timing automáticamente?",
                    QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                    QMessageBox.StandardButton.Yes,
                )

                if reply == QMessageBox.StandardButton.Yes:
                    self._auto_generate_timing()

    @Slot()
    def _apply_changes(self) -> None:
        """Aplica cambios al bloque actual."""
        if self.current_block:
            # Actualizar word timings
            word_timings = self.timeline.get_word_timings()
            self.current_block.word_timings = word_timings
            self.current_block.enable_word_effects = len(word_timings) > 0

            self.timing_changed.emit()

            QMessageBox.information(
                self,
                "Cambios Aplicados",
                f"Se aplicaron los cambios a {len(word_timings)} palabras.",
            )
