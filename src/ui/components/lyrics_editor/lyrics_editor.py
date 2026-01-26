"""Lyrics editor component for the EasyKaraoke application."""

from typing import Optional

from PyQt6.QtCore import pyqtSignal
from PyQt6.QtWidgets import QLabel, QTextEdit, QVBoxLayout, QWidget

from src.core.parser import parse_lyrics_to_model, parse_lyrics_with_preserved_timings
from src.core.project_manager import ProjectManager
from src.models import LyricsModel


class LyricsEditor(QWidget):
    """Text editor for lyrics with auto-save functionality."""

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
        self._setup_ui()
        self._connect_signals()

    def _setup_ui(self):
        """Set up the UI."""
        layout = QVBoxLayout()
        layout.setContentsMargins(5, 5, 5, 5)
        self.setLayout(layout)

        # Title label
        title_label = QLabel("Editor de Letras")
        title_label.setProperty("heading", True)
        title_label.setStyleSheet("padding: 5px;")
        layout.addWidget(title_label)

        # Text editor
        self.text_edit = QTextEdit()
        self.text_edit.setPlaceholderText(
            "Escribe las letras aquí...\n\n"
            "Las letras se guardan automáticamente cuando cambias el texto."
        )
        self.text_edit.setReadOnly(True)  # Disabled until project is open
        self.text_edit.setToolTip(
            "Editor de letras con auto-guardado\n\n"
            "Separa los bloques con líneas en blanco\n"
            "Usa [Grupo] antes de un bloque para agruparlo\n"
            "Ejemplo:\n"
            "[Coro]\n"
            "Este es el coro de la canción"
        )
        layout.addWidget(self.text_edit)

    def _connect_signals(self):
        """Connect signals for auto-save and text change notifications."""
        # Connect textChanged to auto-save and emit signal
        self.text_edit.textChanged.connect(self._on_text_changed)

    def _on_text_changed(self):
        """Handle text changes - save to project, parse blocks, and emit signals."""
        if self._is_loading:
            return  # Don't save or emit during loading

        text = self.text_edit.toPlainText()

        # Save to project manager if available
        if self.project_manager and self.project_manager.is_project_open:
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

        if self.project_manager and self.project_manager.is_project_open:
            project_data = self.project_manager.get_project_data() or {}
            loaded_global_styles = project_data.get("global_styles", {}) or {}
            blocks_model.global_styles = deep_merge(
                DEFAULT_GLOBAL_STYLES, loaded_global_styles
            )
            blocks_model.set_groups(project_data.get("groups", {}) or {})

        # Store this model for next time
        self._previous_blocks_model = blocks_model

        # Save blocks to project (including timings)
        if self.project_manager and self.project_manager.is_project_open:
            blocks_data = blocks_model.to_dict_list()
            self.project_manager.update_project_data({"blocks": blocks_data})

        # Print blocks for debugging (since timeline doesn't exist yet)
        self._print_parsed_blocks(blocks_model)

        # Emit signals for other components (e.g., TimelineWidget)
        self.text_changed.emit(text)
        self.blocks_parsed.emit(blocks_model)

    def set_project_state(self, has_project: bool):
        """Update widget state based on project status."""
        if has_project:
            self.text_edit.setReadOnly(False)
            # Load lyrics from project if available
            self._load_lyrics_from_project()
        else:
            self.text_edit.setReadOnly(True)
            self.text_edit.clear()
            self.text_edit.setPlaceholderText("Abre un proyecto para comenzar")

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
        self._is_loading = False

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
        self._is_loading = False
        # Emit signal and save
        self._on_text_changed()

    def _print_parsed_blocks(self, blocks_model: LyricsModel):
        """Print parsed blocks for debugging purposes."""
        blocks = blocks_model.get_blocks()
        print(f"\n{'=' * 60}")
        print(f"Bloques parseados: {blocks_model.count()}")
        print(f"{'=' * 60}")

        if blocks:
            for i, block in enumerate(blocks, 1):
                print(f"\nBloque {i} (ID: {block.id}):")
                print(f"  Texto: {repr(block.text)}")
                print(f"  Tiempo: {block.start_time:.2f}s - {block.end_time:.2f}s")
                if block.group:
                    print(f"  Grupo: {block.group}")
        else:
            print("  (No hay bloques)")

        print(f"{'=' * 60}\n")
