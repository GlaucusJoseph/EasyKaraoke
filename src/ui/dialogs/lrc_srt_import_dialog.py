"""Diálogo de import/export de archivos LRC/SRT con word timing.

Fase 4 (PLAN_FFMPEG_ASS_SYSTEM.md):
- Import de archivos LRC con timestamp automático
- Import de archivos SRT con conversión a word timing
- Export de word timing a formatos LRC/SRT
- Preview de timing importado
- Configuración de métodos de generación automática
"""

import logging
from pathlib import Path
from typing import TYPE_CHECKING, List, Optional

from PySide6.QtCore import Qt, QThread, Signal, Slot
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QDoubleSpinBox,
    QFileDialog,
    QGroupBox,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from src.models.lyrics import LyricBlock, LyricsModel, WordTiming
from src.utils.word_timing_utils import (
    LRCParser,
    SRTParser,
    WordTimingData,
    WordTimingExporter,
    WordTimingGenerator,
)

if TYPE_CHECKING:
    pass

logger = logging.getLogger(__name__)


class ImportWorkerThread(QThread):
    """Worker thread para import de archivos LRC/SRT."""

    progress = Signal(int)  # 0-100
    finished = Signal(bool, str, list)  # success, error_message, blocks

    def __init__(self, file_path: str, file_type: str, timing_method: str, parent=None):
        """
        Initialize import worker.

        Args:
            file_path: Ruta del archivo a importar
            file_type: "lrc" o "srt"
            timing_method: Método de generación ("even", "syllable", "adaptive")
            parent: Parent object
        """
        super().__init__(parent)
        self.file_path = file_path
        self.file_type = file_type.lower()
        self.timing_method = timing_method

    def run(self) -> None:
        """Execute import process."""
        try:
            blocks = []

            if self.file_type == "lrc":
                blocks = self._import_lrc()
            elif self.file_type == "srt":
                blocks = self._import_srt()
            else:
                raise ValueError(f"Unsupported file type: {self.file_type}")

            self.finished.emit(True, "", blocks)

        except Exception as e:
            logger.error(f"Error importing {self.file_type.upper()} file: {e}")
            self.finished.emit(False, str(e), [])

    def _import_lrc(self) -> List[LyricBlock]:
        """Import LRC file and convert to LyricBlocks."""
        parser = LRCParser()
        timing_generator = WordTimingGenerator()

        self.progress.emit(20)

        # Parse LRC file
        lrc_lines = parser.parse_file(self.file_path)

        self.progress.emit(40)

        # Generate word timings for each line
        enhanced_lines = parser.generate_word_timings_from_lrc(
            lrc_lines, timing_generator
        )

        self.progress.emit(70)

        # Convert to LyricBlocks
        blocks = []

        for i, lrc_line in enumerate(enhanced_lines):
            # Calculate end time (next line start or estimated duration)
            if i + 1 < len(enhanced_lines):
                end_time = enhanced_lines[i + 1].timestamp
            else:
                # For last line, estimate duration
                estimated_duration = max(2.0, len(lrc_line.text.split()) * 0.5)
                end_time = lrc_line.timestamp + estimated_duration

            # Convert WordTimingData to WordTiming
            word_timings = []
            if lrc_line.word_timings:
                for word_data in lrc_line.word_timings:
                    word_timing = WordTiming(
                        word=word_data.word,
                        start_time=word_data.start_offset,
                        end_time=word_data.end_offset,
                        effects={},
                    )
                    word_timings.append(word_timing)

            # Create LyricBlock
            block = LyricBlock(
                text=lrc_line.text,
                start_time=lrc_line.timestamp,
                end_time=end_time,
                styles={},
                word_timings=word_timings,
                enable_word_effects=len(word_timings) > 0,
            )

            blocks.append(block)

            # Update progress
            progress = 70 + int((i / len(enhanced_lines)) * 25)
            self.progress.emit(progress)

        self.progress.emit(100)
        return blocks

    def _import_srt(self) -> List[LyricBlock]:
        """Import SRT file and convert to LyricBlocks."""
        parser = SRTParser()
        timing_generator = WordTimingGenerator()

        self.progress.emit(20)

        # Parse SRT file
        srt_entries = parser.parse_file(self.file_path)

        self.progress.emit(40)

        # Generate word timings for each entry
        enhanced_entries = parser.generate_word_timings_from_srt(
            srt_entries, timing_generator
        )

        self.progress.emit(70)

        # Convert to LyricBlocks
        blocks = []

        for i, srt_entry in enumerate(enhanced_entries):
            # Convert WordTimingData to WordTiming
            word_timings = []
            if srt_entry.word_timings:
                for word_data in srt_entry.word_timings:
                    word_timing = WordTiming(
                        word=word_data.word,
                        start_time=word_data.start_offset,
                        end_time=word_data.end_offset,
                        effects={},
                    )
                    word_timings.append(word_timing)

            # Create LyricBlock
            block = LyricBlock(
                text=srt_entry.text,
                start_time=srt_entry.start_time,
                end_time=srt_entry.end_time,
                styles={},
                word_timings=word_timings,
                enable_word_effects=len(word_timings) > 0,
            )

            blocks.append(block)

            # Update progress
            progress = 70 + int((i / len(enhanced_entries)) * 25)
            self.progress.emit(progress)

        self.progress.emit(100)
        return blocks


class TimingPreviewWidget(QWidget):
    """Widget para preview de timing importado."""

    def __init__(self, parent=None):
        """Initialize timing preview widget."""
        super().__init__(parent)

        self.blocks: List[LyricBlock] = []
        self._setup_ui()

    def _setup_ui(self) -> None:
        """Setup preview UI."""
        layout = QVBoxLayout()
        layout.setContentsMargins(5, 5, 5, 5)

        # Header
        header = QLabel("Preview de Timing Importado")
        header.setStyleSheet("font-size: 14px; font-weight: bold; color: #333;")
        layout.addWidget(header)

        # Table for timing data
        self.table = QTableWidget()
        self.table.setColumnCount(4)
        self.table.setHorizontalHeaderLabels(["Texto", "Inicio", "Fin", "Palabras"])

        # Configure table
        header = self.table.horizontalHeader()
        header.setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)  # Texto column
        header.setSectionResizeMode(1, QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(2, QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(3, QHeaderView.ResizeMode.ResizeToContents)

        self.table.setAlternatingRowColors(True)
        self.table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)

        layout.addWidget(self.table)

        # Statistics
        self.stats_label = QLabel("No hay datos para mostrar")
        self.stats_label.setStyleSheet("color: #666; font-size: 11px;")
        layout.addWidget(self.stats_label)

        self.setLayout(layout)

    def set_blocks(self, blocks: List[LyricBlock]) -> None:
        """Set blocks to preview."""
        self.blocks = blocks
        self._update_table()
        self._update_statistics()

    def _update_table(self) -> None:
        """Update table with block data."""
        self.table.setRowCount(len(self.blocks))

        for i, block in enumerate(self.blocks):
            # Texto
            text_item = QTableWidgetItem(
                block.text[:50] + "..." if len(block.text) > 50 else block.text
            )
            text_item.setToolTip(block.text)
            self.table.setItem(i, 0, text_item)

            # Inicio
            start_item = QTableWidgetItem(f"{block.start_time:.2f}s")
            self.table.setItem(i, 1, start_item)

            # Fin
            end_item = QTableWidgetItem(f"{block.end_time:.2f}s")
            self.table.setItem(i, 2, end_item)

            # Palabras
            word_count = len(block.word_timings) if block.word_timings else 0
            words_item = QTableWidgetItem(f"{word_count}")
            if word_count > 0:
                words_item.setBackground(Qt.GlobalColor.lightGreen)
            self.table.setItem(i, 3, words_item)

    def _update_statistics(self) -> None:
        """Update statistics display."""
        if not self.blocks:
            self.stats_label.setText("No hay datos para mostrar")
            return

        total_blocks = len(self.blocks)
        blocks_with_words = sum(1 for b in self.blocks if b.word_timings)
        total_words = sum(len(b.word_timings) for b in self.blocks if b.word_timings)
        total_duration = max(b.end_time for b in self.blocks) if self.blocks else 0

        avg_block_duration = sum(b.end_time - b.start_time for b in self.blocks) / len(
            self.blocks
        )

        self.stats_label.setText(
            f"📊 Estadísticas: {total_blocks} bloques | "
            f"{blocks_with_words} con timing de palabras | "
            f"{total_words} palabras total | "
            f"Duración: {total_duration:.1f}s | "
            f"Promedio por bloque: {avg_block_duration:.1f}s"
        )


class LrcSrtImportDialog(QDialog):
    """Diálogo para import/export de archivos LRC/SRT con word timing."""

    def __init__(self, parent=None):
        """Initialize import/export dialog."""
        super().__init__(parent)

        # Data
        self.imported_blocks: List[LyricBlock] = []
        self.current_lyrics_model: Optional[LyricsModel] = None

        # Worker thread
        self.import_thread: Optional[ImportWorkerThread] = None

        self._setup_ui()
        self._connect_signals()

        self.setWindowTitle("Import/Export LRC/SRT con Word Timing")
        self.setModal(True)
        self.resize(800, 600)

    def _setup_ui(self) -> None:
        """Setup dialog UI."""
        layout = QVBoxLayout()
        layout.setContentsMargins(10, 10, 10, 10)

        # Title
        title = QLabel("🎵 Import/Export LRC/SRT con Word Timing")
        title.setStyleSheet(
            "font-size: 18px; font-weight: bold; color: #333; margin-bottom: 10px;"
        )
        layout.addWidget(title)

        # Tab widget
        self.tab_widget = QTabWidget()

        # Tab 1: Import
        import_tab = self._create_import_tab()
        self.tab_widget.addTab(import_tab, "📥 Import")

        # Tab 2: Export
        export_tab = self._create_export_tab()
        self.tab_widget.addTab(export_tab, "📤 Export")

        layout.addWidget(self.tab_widget)

        # Progress bar
        self.progress_bar = QProgressBar()
        self.progress_bar.setVisible(False)
        layout.addWidget(self.progress_bar)

        # Button box
        button_layout = QHBoxLayout()

        self.help_btn = QPushButton("❓ Ayuda")
        button_layout.addWidget(self.help_btn)

        button_layout.addStretch()

        self.cancel_btn = QPushButton("Cancelar")
        button_layout.addWidget(self.cancel_btn)

        self.apply_btn = QPushButton("Aplicar")
        self.apply_btn.setStyleSheet(
            "background-color: #4CAF50; color: white; font-weight: bold;"
        )
        self.apply_btn.setEnabled(False)
        button_layout.addWidget(self.apply_btn)

        layout.addLayout(button_layout)

        self.setLayout(layout)

    def _create_import_tab(self) -> QWidget:
        """Create import tab."""
        tab = QWidget()
        layout = QVBoxLayout()
        layout.setContentsMargins(10, 10, 10, 10)

        # File selection
        file_group = QGroupBox("Selección de Archivo")
        file_layout = QVBoxLayout()

        # File path
        path_layout = QHBoxLayout()
        self.file_path_label = QLabel("No hay archivo seleccionado")
        self.file_path_label.setStyleSheet("color: #666; font-style: italic;")
        path_layout.addWidget(self.file_path_label)

        path_layout.addStretch()

        self.browse_btn = QPushButton("📁 Examinar...")
        path_layout.addWidget(self.browse_btn)

        file_layout.addLayout(path_layout)

        # File type detection
        self.file_type_label = QLabel("")
        file_layout.addWidget(self.file_type_label)

        file_group.setLayout(file_layout)
        layout.addWidget(file_group)

        # Import options
        options_group = QGroupBox("Opciones de Import")
        options_layout = QVBoxLayout()

        # Timing generation method
        method_layout = QHBoxLayout()
        method_layout.addWidget(QLabel("Método de generación de timing:"))

        self.timing_method_combo = QComboBox()
        self.timing_method_combo.addItems(
            ["Adaptativo (Recomendado)", "Uniforme", "Por Sílabas"]
        )
        method_layout.addWidget(self.timing_method_combo)
        method_layout.addStretch()

        options_layout.addLayout(method_layout)

        # Padding options
        padding_layout = QHBoxLayout()
        padding_layout.addWidget(QLabel("Padding inicio/fin (s):"))

        self.padding_start_spin = QDoubleSpinBox()
        self.padding_start_spin.setRange(0.0, 2.0)
        self.padding_start_spin.setSingleStep(0.05)
        self.padding_start_spin.setValue(0.1)
        padding_layout.addWidget(self.padding_start_spin)

        padding_layout.addWidget(QLabel(" / "))

        self.padding_end_spin = QDoubleSpinBox()
        self.padding_end_spin.setRange(0.0, 2.0)
        self.padding_end_spin.setSingleStep(0.05)
        self.padding_end_spin.setValue(0.1)
        padding_layout.addWidget(self.padding_end_spin)

        padding_layout.addStretch()
        options_layout.addLayout(padding_layout)

        # Additional options
        self.merge_with_current = QCheckBox("Fusionar con modelo actual")
        self.merge_with_current.setToolTip(
            "Añadir bloques importados al modelo existente"
        )
        options_layout.addWidget(self.merge_with_current)

        self.enable_word_effects = QCheckBox(
            "Habilitar efectos de palabras automáticamente"
        )
        self.enable_word_effects.setChecked(True)
        options_layout.addWidget(self.enable_word_effects)

        options_group.setLayout(options_layout)
        layout.addWidget(options_group)

        # Import button
        self.import_btn = QPushButton("🔄 Importar y Generar Timing")
        self.import_btn.setStyleSheet(
            "background-color: #2196F3; color: white; font-weight: bold; padding: 10px;"
        )
        self.import_btn.setEnabled(False)
        layout.addWidget(self.import_btn)

        # Preview widget
        self.preview_widget = TimingPreviewWidget()
        layout.addWidget(self.preview_widget)

        tab.setLayout(layout)
        return tab

    def _create_export_tab(self) -> QWidget:
        """Create export tab."""
        tab = QWidget()
        layout = QVBoxLayout()
        layout.setContentsMargins(10, 10, 10, 10)

        # Export format selection
        format_group = QGroupBox("Formato de Export")
        format_layout = QVBoxLayout()

        self.export_format_combo = QComboBox()
        self.export_format_combo.addItems(
            ["LRC (Lyrics with timestamps)", "SRT (SubRip subtitles)"]
        )
        format_layout.addWidget(self.export_format_combo)

        format_group.setLayout(format_layout)
        layout.addWidget(format_group)

        # Export options
        export_options_group = QGroupBox("Opciones de Export")
        export_options_layout = QVBoxLayout()

        # Include word timing
        self.include_word_timing = QCheckBox(
            "Incluir timing de palabras (si está disponible)"
        )
        self.include_word_timing.setChecked(True)
        export_options_layout.addWidget(self.include_word_timing)

        # Only blocks with timing
        self.only_timed_blocks = QCheckBox("Solo exportar bloques con timing")
        export_options_layout.addWidget(self.only_timed_blocks)

        # Simplify text
        self.simplify_text = QCheckBox("Simplificar texto (eliminar formato)")
        self.simplify_text.setChecked(True)
        export_options_layout.addWidget(self.simplify_text)

        export_options_group.setLayout(export_options_layout)
        layout.addWidget(export_options_group)

        # Current model info
        info_group = QGroupBox("Información del Modelo Actual")
        info_layout = QVBoxLayout()

        self.model_info_label = QLabel("No hay modelo cargado")
        self.model_info_label.setStyleSheet("color: #666;")
        info_layout.addWidget(self.model_info_label)

        info_group.setLayout(info_layout)
        layout.addWidget(info_group)

        # Export button
        self.export_btn = QPushButton("💾 Exportar a Archivo")
        self.export_btn.setStyleSheet(
            "background-color: #FF9800; color: white; font-weight: bold; padding: 10px;"
        )
        layout.addWidget(self.export_btn)

        layout.addStretch()

        tab.setLayout(layout)
        return tab

    def _connect_signals(self) -> None:
        """Connect UI signals."""
        # Import tab
        self.browse_btn.clicked.connect(self._browse_file)
        self.import_btn.clicked.connect(self._import_file)

        # Export tab
        self.export_btn.clicked.connect(self._export_file)

        # Buttons
        self.cancel_btn.clicked.connect(self.reject)
        self.apply_btn.clicked.connect(self.accept)
        self.help_btn.clicked.connect(self._show_help)

    def set_lyrics_model(self, lyrics_model: Optional[LyricsModel]) -> None:
        """Set current lyrics model for export."""
        self.current_lyrics_model = lyrics_model
        self._update_model_info()

    def get_imported_blocks(self) -> List[LyricBlock]:
        """Get imported blocks."""
        return self.imported_blocks[:]

    @Slot()
    def _browse_file(self) -> None:
        """Browse for file to import."""
        file_dialog = QFileDialog(self)
        file_dialog.setWindowTitle("Seleccionar Archivo LRC/SRT")
        file_dialog.setFileMode(QFileDialog.FileMode.ExistingFile)
        file_dialog.setNameFilters(
            [
                "Archivos de letras (*.lrc *.srt)",
                "Archivos LRC (*.lrc)",
                "Archivos SRT (*.srt)",
                "Todos los archivos (*.*)",
            ]
        )

        if file_dialog.exec() == QFileDialog.DialogCode.Accepted:
            selected_files = file_dialog.selectedFiles()
            if selected_files:
                file_path = selected_files[0]
                self._set_import_file(file_path)

    def _set_import_file(self, file_path: str) -> None:
        """Set file to import."""
        path = Path(file_path)

        if not path.exists():
            QMessageBox.warning(self, "Error", "El archivo seleccionado no existe.")
            return

        # Update UI
        self.file_path_label.setText(str(path))
        self.file_path_label.setStyleSheet("color: #333;")

        # Detect file type
        suffix = path.suffix.lower()
        if suffix == ".lrc":
            file_type = "LRC"
            icon = "🎵"
        elif suffix == ".srt":
            file_type = "SRT"
            icon = "📄"
        else:
            file_type = "Desconocido"
            icon = "❓"

        self.file_type_label.setText(f"{icon} Tipo detectado: {file_type}")
        self.import_btn.setEnabled(suffix in [".lrc", ".srt"])

    @Slot()
    def _import_file(self) -> None:
        """Import selected file."""
        file_path = self.file_path_label.text()
        if file_path == "No hay archivo seleccionado":
            return

        # Get import options
        method_map = {0: "adaptive", 1: "even", 2: "syllable"}
        timing_method = method_map.get(
            self.timing_method_combo.currentIndex(), "adaptive"
        )

        # Detect file type
        suffix = Path(file_path).suffix.lower()
        if suffix not in [".lrc", ".srt"]:
            QMessageBox.warning(self, "Error", "Formato de archivo no soportado.")
            return

        file_type = suffix[1:]  # Remove dot

        # Start import process
        self.import_thread = ImportWorkerThread(
            file_path, file_type, timing_method, self
        )
        self.import_thread.progress.connect(self.progress_bar.setValue)
        self.import_thread.finished.connect(self._on_import_finished)

        # Update UI
        self.progress_bar.setVisible(True)
        self.progress_bar.setValue(0)
        self.import_btn.setEnabled(False)
        self.import_btn.setText("🔄 Importando...")

        self.import_thread.start()

    @Slot(bool, str, list)
    def _on_import_finished(
        self, success: bool, error_message: str, blocks: List[LyricBlock]
    ) -> None:
        """Handle import completion."""
        # Update UI
        self.progress_bar.setVisible(False)
        self.import_btn.setEnabled(True)
        self.import_btn.setText("🔄 Importar y Generar Timing")

        if success and blocks:
            self.imported_blocks = blocks
            self.preview_widget.set_blocks(blocks)
            self.apply_btn.setEnabled(True)

            QMessageBox.information(
                self,
                "Import Completado",
                f"Se importaron {len(blocks)} bloques con timing exitosamente.\n\n"
                f"Revisa el preview y haz clic en 'Aplicar' para confirmar.",
            )

        else:
            QMessageBox.critical(
                self,
                "Error de Import",
                f"No se pudo importar el archivo:\n\n{error_message}",
            )

        # Cleanup thread
        self.import_thread = None

    @Slot()
    def _export_file(self) -> None:
        """Export current model to file."""
        if not self.current_lyrics_model:
            QMessageBox.warning(self, "Error", "No hay modelo de letras para exportar.")
            return

        # Get positioned blocks
        blocks = self.current_lyrics_model.get_positioned_blocks()
        if not blocks:
            QMessageBox.warning(
                self, "Error", "No hay bloques posicionados para exportar."
            )
            return

        # Filter blocks if needed
        if self.only_timed_blocks.isChecked():
            timed_blocks = [b for b in blocks if b.word_timings]
            if not timed_blocks:
                QMessageBox.warning(
                    self,
                    "Sin Timing",
                    "No hay bloques con timing de palabras para exportar.",
                )
                return
            blocks = timed_blocks

        # Get export format
        format_index = self.export_format_combo.currentIndex()
        if format_index == 0:  # LRC
            file_extension = "lrc"
            file_filter = "Archivos LRC (*.lrc)"
        else:  # SRT
            file_extension = "srt"
            file_filter = "Archivos SRT (*.srt)"

        # File dialog
        file_dialog = QFileDialog(self)
        file_dialog.setWindowTitle(f"Guardar como {file_extension.upper()}")
        file_dialog.setFileMode(QFileDialog.FileMode.AnyFile)
        file_dialog.setAcceptMode(QFileDialog.AcceptMode.AcceptSave)
        file_dialog.setNameFilter(file_filter)
        file_dialog.setDefaultSuffix(file_extension)

        if file_dialog.exec() == QFileDialog.DialogCode.Accepted:
            selected_files = file_dialog.selectedFiles()
            if selected_files:
                output_path = selected_files[0]
                self._perform_export(blocks, output_path, format_index)

    def _perform_export(
        self, blocks: List[LyricBlock], output_path: str, format_type: int
    ) -> None:
        """Perform the actual export."""
        try:
            exporter = WordTimingExporter()

            if format_type == 0:  # LRC
                # Prepare data for LRC export
                lrc_data = []
                for block in blocks:
                    word_timings = []
                    if block.word_timings and self.include_word_timing.isChecked():
                        for wt in block.word_timings:
                            word_data = WordTimingData(
                                word=wt.word,
                                start_offset=wt.start_time,
                                duration=wt.duration,
                            )
                            word_timings.append(word_data)

                    text = block.text
                    if self.simplify_text.isChecked():
                        # Remove basic formatting
                        import re

                        text = re.sub(r"<[^>]+>", "", text)  # Remove HTML-like tags

                    lrc_data.append((block.start_time, text, word_timings))

                exporter.export_to_lrc(lrc_data, output_path)

            else:  # SRT
                # Prepare data for SRT export
                srt_data = []
                for block in blocks:
                    word_timings = []
                    if block.word_timings and self.include_word_timing.isChecked():
                        for wt in block.word_timings:
                            word_data = WordTimingData(
                                word=wt.word,
                                start_offset=wt.start_time,
                                duration=wt.duration,
                            )
                            word_timings.append(word_data)

                    text = block.text
                    if self.simplify_text.isChecked():
                        import re

                        text = re.sub(r"<[^>]+>", "", text)

                    srt_data.append(
                        (block.start_time, block.end_time, text, word_timings)
                    )

                exporter.export_to_srt(srt_data, output_path)

            QMessageBox.information(
                self,
                "Export Completado",
                f"Se exportaron {len(blocks)} bloques a:\n{output_path}",
            )

        except Exception as e:
            logger.error(f"Error during export: {e}")
            QMessageBox.critical(
                self, "Error de Export", f"No se pudo exportar el archivo:\n\n{str(e)}"
            )

    def _update_model_info(self) -> None:
        """Update model information display."""
        if not self.current_lyrics_model:
            self.model_info_label.setText("No hay modelo cargado")
            self.export_btn.setEnabled(False)
            return

        blocks = self.current_lyrics_model.get_positioned_blocks()
        blocks_with_timing = sum(1 for b in blocks if b.word_timings)
        total_words = sum(len(b.word_timings) for b in blocks if b.word_timings)

        self.model_info_label.setText(
            f"📊 {len(blocks)} bloques total | "
            f"{blocks_with_timing} con timing de palabras | "
            f"{total_words} palabras con timing"
        )

        self.export_btn.setEnabled(len(blocks) > 0)

    @Slot()
    def _show_help(self) -> None:
        """Show help dialog."""
        help_text = """
🎵 **Import/Export LRC/SRT con Word Timing**

**IMPORT:**
• **LRC**: Archivos de letras con timestamps [mm:ss.xx]texto
• **SRT**: Archivos SubRip con tiempo de inicio y fin
• **Timing automático**: Genera timing palabra-por-palabra usando IA

**Métodos de Timing:**
• **Adaptativo**: Considera longitud y complejidad de palabras (recomendado)
• **Uniforme**: Distribución temporal igual para todas las palabras
• **Por Sílabas**: Tiempo proporcional al número de sílabas

**EXPORT:**
• Exporta modelo actual a formato LRC o SRT
• Incluye timing de palabras si está disponible
• Opción de filtrar solo bloques con timing

**Consejos:**
• Los archivos LRC son ideales para karaoke
• Los archivos SRT son compatibles con reproductores de video
• El timing generado puede editarse en el editor visual
"""

        QMessageBox.information(self, "Ayuda - Import/Export LRC/SRT", help_text)
