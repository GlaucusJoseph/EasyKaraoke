"""Preferences dialog for EasyKaraoke application."""

from PyQt6.QtCore import QEvent, Qt
from PyQt6.QtWidgets import (
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QLabel,
    QVBoxLayout,
    QWidget,
)

from src.core.project_manager import ProjectManager
from src.utils.config import (
    get_language,
    save_language,
)
from src.utils.translator import TranslationManager


class PreferencesDialog(QDialog):
    """Dialog for application preferences/settings."""

    def __init__(
        self,
        parent=None,
        project_manager: ProjectManager = None,
        translation_manager: TranslationManager = None,
    ):
        """Initialize the preferences dialog."""
        super().__init__(parent)
        self.project_manager = project_manager
        self.translation_manager = translation_manager
        self._setup_ui()
        self._load_settings()

    def _setup_ui(self):
        """Set up the dialog UI."""
        self.setWindowTitle(self.tr("Preferences"))
        self.setMinimumWidth(400)

        # Main layout
        layout = QVBoxLayout()
        self.setLayout(layout)

        # Create form layout for settings
        form_widget = QWidget()
        form_layout = QFormLayout()
        form_widget.setLayout(form_layout)

        # Language section
        language_label = QLabel(self.tr("Language"))
        language_label.setProperty("subheading", True)
        language_label.setAlignment(Qt.AlignmentFlag.AlignLeft)
        form_layout.addRow(language_label)

        # Language selector
        self.language_combo = QComboBox()
        self.language_combo.addItem("Español", "es")
        self.language_combo.addItem("English", "en")
        self.language_combo.setToolTip(
            self.tr("Selecciona el idioma de la interfaz de usuario")
        )
        form_layout.addRow(self.tr("Idioma:"), self.language_combo)

        # Add form to main layout
        layout.addWidget(form_widget)

        # Add stretch to push buttons to bottom
        layout.addStretch()

        # Dialog buttons
        button_box = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        button_box.accepted.connect(self._save_and_accept)
        button_box.rejected.connect(self.reject)
        layout.addWidget(button_box)

    def _load_settings(self):
        """Load current settings into the dialog."""
        # Load language setting
        current_language = get_language()
        if current_language:
            index = self.language_combo.findData(current_language)
            if index >= 0:
                self.language_combo.setCurrentIndex(index)
        else:
            # Default to first item (Español)
            self.language_combo.setCurrentIndex(0)

    def _save_and_accept(self):
        """Save settings and accept the dialog."""
        # Save language setting
        selected_language = self.language_combo.currentData()
        language_changed = False
        if selected_language:
            current_language = get_language()
            if current_language != selected_language:
                language_changed = True
            save_language(selected_language)
            # Update translation if manager is available
            if self.translation_manager:
                # set_language already emits LanguageChange events
                self.translation_manager.set_language(selected_language)
                # Force update of main window and all widgets
                # Find the main window by traversing parent chain
                from src.ui.main_window import MainWindow

                parent = self.parent()
                while parent:
                    if isinstance(parent, MainWindow):
                        # Found MainWindow, update it and all its children
                        parent._retranslate_ui()
                        break
                    try:
                        parent = parent.parent()
                    except AttributeError:
                        break
                    if not parent:
                        break

        self.accept()

    def changeEvent(self, event: QEvent):
        """Handle language change events."""
        if event.type() == QEvent.Type.LanguageChange:
            self._retranslate_ui()
        super().changeEvent(event)

    def _retranslate_ui(self):
        """Retranslate UI elements when language changes."""
        self.setWindowTitle(self.tr("Preferences"))
        # Update all labels and texts
        # Language section
        language_label = None
        for i in range(self.layout().count()):
            widget = self.layout().itemAt(i).widget()
            if isinstance(widget, QWidget):
                for child in widget.findChildren(QLabel):
                    if child.property("subheading"):
                        text = child.text()
                        if text in ["Language", "Idioma"]:
                            child.setText(self.tr("Language"))
        # Update form labels
        form_widget = self.findChild(QWidget)
        if form_widget:
            form_layout = form_widget.layout()
            if isinstance(form_layout, QFormLayout):
                for i in range(form_layout.rowCount()):
                    label = form_layout.itemAt(i, QFormLayout.ItemRole.LabelRole)
                    field = form_layout.itemAt(i, QFormLayout.ItemRole.FieldRole)
                    if label and label.widget():
                        label_text = label.widget().text()
                        if label_text in ["Idioma:", "Language:"]:
                            label.widget().setText(self.tr("Language:"))
        # Update combo box
        if hasattr(self, "language_combo"):
            self.language_combo.setToolTip(
                self.tr("Selecciona el idioma de la interfaz de usuario")
            )
