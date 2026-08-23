"""Lyrics editor component for the EasyKaraoke application."""

import logging
from typing import Optional

from PyQt6.QtCore import QEvent, pyqtSignal
from PyQt6.QtGui import QColor, QSyntaxHighlighter, QTextCharFormat
from PyQt6.QtWidgets import (
    QHBoxLayout,
    QLabel,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QToolTip,
    QVBoxLayout,
    QWidget,
)

from src.core.parser import parse_lyrics_to_model, parse_lyrics_with_preserved_timings
from src.core.project_manager import ProjectManager
from src.models import LyricsModel

logger = logging.getLogger(__name__)


class LineLengthHighlighter(QSyntaxHighlighter):
    """Highlighter to underline text when a line exceeds a maximum length."""

    def __init__(self, document, max_length: int = 35):
        super().__init__(document)
        self.max_length = max_length
        self._format = QTextCharFormat()
        self._format.setUnderlineColor(QColor("red"))
        # Wave underline is typically used to indicate a warning
        self._format.setUnderlineStyle(QTextCharFormat.UnderlineStyle.WaveUnderline)

    def highlightBlock(self, text: str):
        """Underline the overflow part of a line when it exceeds max_length."""
        length = len(text)
        if length > self.max_length:
            overflow_start = self.max_length
            overflow_length = length - self.max_length
            self.setFormat(overflow_start, overflow_length, self._format)


class LyricsEditor(QWidget):
    """Text editor for lyrics with manual save functionality."""

    # Signal emitted when text changes (for updating TimelineWidget)
    text_changed = pyqtSignal(str)  # Emits the new text content
    # Signal emitted when blocks are parsed from text
    blocks_parsed = pyqtSignal(LyricsModel)  # Emits the parsed blocks model

    def __init__(self, parent=None, project_manager: Optional[ProjectManager] = None):
        """Initialize the lyrics editor widget."""
        super().__init__(parent)
        self.project_manager = project_manager
        self._is_loading = False  # Flag to prevent feedback loop during loading
        self._previous_blocks_model: Optional[LyricsModel] = (
            None  # For preserving timings
        )
        self._saved_text: str = ""  # Track saved text to detect unsaved changes
        # Máxima longitud recomendada por línea antes de avisar
        self._max_line_length: int = 35
        self._setup_ui()
        self._connect_signals()

    def _setup_ui(self):
        """Set up the UI."""
        layout = QVBoxLayout()
        layout.setContentsMargins(5, 5, 5, 5)
        self.setLayout(layout)

        # Title label with unsaved changes indicator
        title_layout = QHBoxLayout()
        self.title_label = QLabel(self.tr("Lyrics Editor"))
        self.title_label.setProperty("heading", True)
        self.title_label.setStyleSheet("padding: 5px;")
        title_layout.addWidget(self.title_label)

        # Unsaved changes indicator (next to title, always takes space)
        self.unsaved_label = QLabel("")  # Empty by default
        from src.utils.theme import get_color

        self.unsaved_label.setStyleSheet(
            f"color: {get_color('alert_warning')}; font-style: italic; padding: 5px;"
        )
        # Set minimum width to prevent layout shifts when text appears/disappears
        # Calculate width based on expected text "Cambios sin guardar"
        self.unsaved_label.setText(self.tr("Unsaved Changes"))  # Temporary to measure
        self.unsaved_label.adjustSize()
        min_width = self.unsaved_label.width()
        self.unsaved_label.setText("")  # Clear for now
        self.unsaved_label.setMinimumWidth(min_width)
        title_layout.addWidget(self.unsaved_label)
        title_layout.addStretch()  # Push title to left, indicator to right
        layout.addLayout(title_layout)

        # Text editor (plain text only, no formatting)
        self.text_edit = QPlainTextEdit()
        self.text_edit.setPlaceholderText(
            self.tr("Write the lyrics here...")
            + "\n\n"
            + self.tr("Plain text only. Click 'Save Lyrics' to process.")
        )
        self.text_edit.setReadOnly(True)  # Disabled until project is open
        self.text_edit.setToolTip(
            self.tr(
                "Lyrics editor (plain text). Separate blocks with blank lines. Use [Group] before a block. Lines over %1 characters may not fit on screen."
            ).replace("%1", str(self._max_line_length))
        )

        # Highlighter para marcar en rojo las partes de líneas demasiado largas
        self._line_length_highlighter = LineLengthHighlighter(
            self.text_edit.document(), max_length=self._max_line_length
        )

        # Event filter para mostrar tooltip contextual al pasar el ratón
        self.text_edit.viewport().installEventFilter(self)

        layout.addWidget(self.text_edit)

        # Save button and discard button
        button_layout = QHBoxLayout()

        self.save_button = QPushButton(self.tr("Save Lyrics"))
        self.save_button.setEnabled(False)  # Disabled until project is open
        self.save_button.clicked.connect(self._on_save_clicked)
        button_layout.addWidget(self.save_button)

        # Discard changes button
        self.discard_button = QPushButton(self.tr("Discard Changes"))
        self.discard_button.setEnabled(False)  # Disabled until project is open
        self.discard_button.clicked.connect(self._on_discard_clicked)
        self.discard_button.setVisible(
            False
        )  # Hidden by default, shown when there are unsaved changes
        button_layout.addWidget(self.discard_button)

        button_layout.addStretch()  # Push items to the left
        layout.addLayout(button_layout)

    def changeEvent(self, event: QEvent):
        """Handle language change events."""
        if event.type() == QEvent.Type.LanguageChange:
            self._retranslate_ui()
        super().changeEvent(event)

    def _retranslate_ui(self):
        """Retranslate UI elements when language changes."""
        if hasattr(self, "title_label"):
            self.title_label.setText(self.tr("Lyrics Editor"))
        if hasattr(self, "save_button"):
            self.save_button.setText(self.tr("Save Lyrics"))
        if hasattr(self, "discard_button"):
            self.discard_button.setText(self.tr("Discard Changes"))
        if hasattr(self, "text_edit"):
            self.text_edit.setPlaceholderText(
                self.tr("Write the lyrics here...")
                + "\n\n"
                + self.tr("Plain text only. Click 'Save Lyrics' to process.")
            )
            self.text_edit.setToolTip(
                self.tr(
                    "Lyrics editor (plain text). Separate blocks with blank lines. Use [Group] before a block. Lines over %1 characters may not fit on screen."
                ).replace("%1", str(self._max_line_length))
            )
        current = getattr(self, "unsaved_label", None)
        if current and current.text():
            self.unsaved_label.setText(self.tr("Unsaved Changes"))

    def eventFilter(self, obj, event):
        """Show a tooltip when hovering over text that exceeds the recommended length."""
        if obj is self.text_edit.viewport() and event.type() == QEvent.Type.ToolTip:
            # Posición local dentro del editor
            help_event = event
            cursor = self.text_edit.cursorForPosition(help_event.pos())
            block = cursor.block()
            text = block.text()

            if len(text) > self._max_line_length:
                QToolTip.showText(
                    help_event.globalPos(),
                    self.tr(
                        "This line has more than %1 characters. Text may not fit on video."
                    ).replace("%1", str(self._max_line_length)),
                    self.text_edit,
                )
            else:
                QToolTip.hideText()
            return True

        return super().eventFilter(obj, event)

    def _connect_signals(self):
        """Connect signals for text change notifications."""
        # Connect textChanged to detect unsaved changes
        self.text_edit.textChanged.connect(self._on_text_changed)

    def _on_text_changed(self):
        """Handle text changes to detect unsaved modifications."""
        if self._is_loading:
            return  # Don't check during loading

        # Only check if project is open
        if not self.project_manager or not self.project_manager.is_project_open:
            return

        current_text = self.text_edit.toPlainText()
        self._update_unsaved_indicator(current_text)

    def _update_unsaved_indicator(self, current_text: str):
        """Update the unsaved changes indicator and discard button visibility."""
        has_unsaved_changes = current_text != self._saved_text
        # Update text instead of visibility to prevent layout shifts
        if has_unsaved_changes:
            self.unsaved_label.setText(self.tr("Unsaved Changes"))
        else:
            self.unsaved_label.setText("")  # Empty but still takes space
        self.discard_button.setVisible(has_unsaved_changes)

    def _on_save_clicked(self):
        """Handle save button click - show confirmation dialog and save if confirmed."""
        text = self.text_edit.toPlainText().strip()

        if not text:
            QMessageBox.warning(
                self,
                self.tr("No content"),
                self.tr("No text to save. Please write the lyrics first."),
            )
            return

        # Calcular cuántos bloques sincronizados se verán afectados realmente
        # (es decir, dejarán de tener timings de bloque después de aplicar la lógica
        # de preservación en parse_lyrics_with_preserved_timings), y cuántos
        # se mantendrán iguales.
        updated_synced_blocks = 0
        total_synced_before = 0
        total_synced_after = 0
        if self._previous_blocks_model:
            # Modelo hipotético después del guardado, con preservación de tiempos
            from src.core.parser import parse_lyrics_with_preserved_timings

            previous_blocks = self._previous_blocks_model.get_blocks()
            # Total de bloques que HOY están sincronizados (tienen timings de bloque)
            total_synced_before = sum(1 for b in previous_blocks if b.is_positioned())

            simulated_model = parse_lyrics_with_preserved_timings(
                text, self._previous_blocks_model
            )

            # Total de bloques que seguirán sincronizados después de aplicar la lógica
            total_synced_after = sum(
                1 for b in simulated_model.get_blocks() if b.is_positioned()
            )

            # Bloques sincronizados que pierden sus tiempos de bloque
            updated_synced_blocks = max(total_synced_before - total_synced_after, 0)

        # Build confirmation message: solo hablar de bloques sincronizados afectados / preservados
        if self._previous_blocks_model and total_synced_before > 0:
            preserved_blocks = max(total_synced_after, 0)
            line1 = (
                f"⚠️ {updated_synced_blocks} bloque(s) sincronizado(s) "
                f"necesitarán ser resincronizados."
            )
            line2 = (
                f"✅ {preserved_blocks} bloque(s) sincronizado(s) "
                f"mantendrán sus tiempos actuales."
            )
            message = f"{line1}\n{line2}"
        else:
            # No había bloques sincronizados antes (primer guardado)
            message = (
                "Se generarán los bloques de la letra.\n"
                "Aún no hay bloques sincronizados que puedan verse afectados."
            )
        message += "\n\n¿Deseas continuar?"

        # Show confirmation dialog
        reply = QMessageBox.question(
            self,
            "Guardar letra",
            message,
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.Yes,
        )

        if reply == QMessageBox.StandardButton.Yes:
            self._save_lyrics(text)

    def _on_discard_clicked(self):
        """Handle discard button click - restore saved text."""
        current_text = self.text_edit.toPlainText()

        # If there are no changes, do nothing
        if current_text == self._saved_text:
            return

        # Ask for confirmation
        reply = QMessageBox.question(
            self,
            "Descartar cambios",
            "¿Estás seguro de que deseas descartar los cambios?\n\n"
            "Se restaurará el texto guardado y se perderán todas las modificaciones.",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )

        if reply == QMessageBox.StandardButton.Yes:
            # Restore saved text
            self._is_loading = True
            self.text_edit.setPlainText(self._saved_text)
            self._is_loading = False
            # Update indicator (should hide now)
            self._update_unsaved_indicator(self._saved_text)

    def _save_lyrics(self, text: str):
        """Save lyrics to project, parse blocks, and emit signals."""
        if not self.project_manager or not self.project_manager.is_project_open:
            return

        # Save to project manager
        self.project_manager.update_project_data({"lyrics_text": text})

        # Parse text into blocks, preserving timings from previous blocks
        if self._previous_blocks_model:
            # Use preserved timings if we have a previous model
            blocks_model = parse_lyrics_with_preserved_timings(
                text, self._previous_blocks_model
            )
        else:
            # No previous model, parse normally
            blocks_model = parse_lyrics_to_model(text)

        # Inject project-level style configuration into the model (if any)
        # Merge with defaults to ensure all required fields exist
        from src.utils.style_utils import DEFAULT_GLOBAL_STYLES, deep_merge

        project_data = self.project_manager.get_project_data() or {}
        loaded_global_styles = project_data.get("global_styles", {}) or {}
        blocks_model.global_styles = deep_merge(
            DEFAULT_GLOBAL_STYLES, loaded_global_styles
        )
        blocks_model.set_groups(project_data.get("groups", {}) or {})
        # Load global color if present
        if "global_color" in project_data:
            blocks_model.set_global_color(project_data["global_color"])

        # Store this model for next time
        self._previous_blocks_model = blocks_model

        # Save blocks to project (including timings)
        blocks_data = blocks_model.to_dict_list()
        self.project_manager.update_project_data({"blocks": blocks_data})

        # Print blocks for debugging
        self._print_parsed_blocks(blocks_model)

        # Emit signals for other components (e.g., TimelineWidget)
        self.text_changed.emit(text)
        self.blocks_parsed.emit(blocks_model)

        # Update saved text reference
        self._saved_text = text
        self._update_unsaved_indicator(text)

        # Show success message
        QMessageBox.information(
            self,
            "Letra guardada",
            f"La letra se ha guardado correctamente.\n\n"
            f"Se generaron {blocks_model.count()} bloque(s) de texto.",
        )

    def set_project_state(self, has_project: bool):
        """Update widget state based on project status."""
        if has_project:
            self.text_edit.setReadOnly(False)
            self.save_button.setEnabled(True)
            self.discard_button.setEnabled(True)
            # Load lyrics from project if available
            self._load_lyrics_from_project()
        else:
            self.text_edit.setReadOnly(True)
            self.save_button.setEnabled(False)
            self.discard_button.setEnabled(False)
            self.text_edit.clear()
            self.text_edit.setPlaceholderText(self.tr("Open a project to begin"))
            self._saved_text = ""
            self.unsaved_label.setText("")  # Clear text
            self.discard_button.setVisible(False)

    def _load_lyrics_from_project(self):
        """Load lyrics text and blocks from project data."""
        if not self.project_manager or not self.project_manager.is_project_open:
            return

        project_data = self.project_manager.get_project_data()
        if not project_data:
            return

        lyrics_text = project_data.get("lyrics_text", "")

        # Set loading flag to prevent auto-save during load
        self._is_loading = True
        self.text_edit.setPlainText(lyrics_text)
        # Update saved text reference
        self._saved_text = lyrics_text
        self._is_loading = False
        # Update indicator after loading
        self._update_unsaved_indicator(lyrics_text)

        # Try to load blocks from project data (includes timings)
        blocks_data = project_data.get("blocks", [])
        if blocks_data:
            # Load blocks from saved data
            blocks_model = LyricsModel()
            blocks_model.from_dict_list(blocks_data)
        else:
            # No saved blocks, parse from text
            blocks_model = parse_lyrics_to_model(lyrics_text)

        # Load project-level style configuration into the model
        # Merge with defaults to ensure all required fields exist
        from src.utils.style_utils import DEFAULT_GLOBAL_STYLES, deep_merge

        loaded_global_styles = project_data.get("global_styles", {}) or {}
        blocks_model.global_styles = deep_merge(
            DEFAULT_GLOBAL_STYLES, loaded_global_styles
        )
        blocks_model.set_groups(project_data.get("groups", {}) or {})

        # Store this model for future edits
        self._previous_blocks_model = blocks_model

        # Print blocks for debugging
        self._print_parsed_blocks(blocks_model)

        # Emit signals with loaded data
        self.text_changed.emit(lyrics_text)
        self.blocks_parsed.emit(blocks_model)

    def get_text(self) -> str:
        """Get the current lyrics text."""
        return self.text_edit.toPlainText()

    def set_text(self, text: str):
        """Set the lyrics text (programmatically)."""
        self._is_loading = True
        self.text_edit.setPlainText(text)
        self._saved_text = text  # Update saved text reference
        self._is_loading = False
        # Update indicator after setting text
        self._update_unsaved_indicator(text)
        # Note: We don't auto-save anymore, user must click save button

    def _print_parsed_blocks(self, blocks_model: LyricsModel):
        """Log parsed blocks for debugging purposes."""
        if not logger.isEnabledFor(logging.DEBUG):
            return

        blocks = blocks_model.get_blocks()
        logger.debug("Bloques parseados: %d", blocks_model.count())
        if not blocks:
            logger.debug("  (No hay bloques)")
            return

        for i, block in enumerate(blocks, 1):
            logger.debug(
                "Bloque %d (ID: %s): text=%r time=%.2f-%.2fs group=%s",
                i,
                block.id,
                block.text,
                block.start_time,
                block.end_time,
                block.group or "-",
            )
