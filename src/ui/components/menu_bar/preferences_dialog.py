"""Preferences dialog for EasyKaraoke application."""

from PyQt6.QtCore import QEvent, Qt
from PyQt6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QLabel,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from src.core.project_manager import ProjectManager
from src.utils.config import (
    get_auto_generate_preview,
    get_auto_save_enabled,
    get_auto_save_interval,
    get_language,
    save_auto_generate_preview,
    save_auto_save_enabled,
    save_auto_save_interval,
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

        # Auto-save section
        auto_save_label = QLabel(self.tr("Auto-save"))
        auto_save_label.setProperty("subheading", True)
        auto_save_label.setAlignment(Qt.AlignmentFlag.AlignLeft)
        form_layout.addRow(auto_save_label)

        # Enable auto-save checkbox
        self.auto_save_checkbox = QCheckBox(self.tr("Enable auto-save"))
        self.auto_save_checkbox.setToolTip(
            self.tr(
                "Habilita el guardado automático del proyecto\npara evitar pérdida de datos"
            )
        )
        self.auto_save_checkbox.stateChanged.connect(self._on_auto_save_toggled)
        form_layout.addRow(self.auto_save_checkbox)

        # Auto-save interval
        self.auto_save_interval_spinbox = QSpinBox()
        self.auto_save_interval_spinbox.setMinimum(5)
        self.auto_save_interval_spinbox.setMaximum(300)
        self.auto_save_interval_spinbox.setSuffix(self.tr(" segundos"))
        self.auto_save_interval_spinbox.setToolTip(
            self.tr(
                "Intervalo de tiempo entre cada guardado automático\n"
                "Valores recomendados: 30-60 segundos"
            )
        )
        self.auto_save_interval_spinbox.valueChanged.connect(self._on_interval_changed)
        form_layout.addRow(
            self.tr("Intervalo de auto-guardado:"), self.auto_save_interval_spinbox
        )

        # Info label
        info_label = QLabel(
            self.tr(
                "El auto-guardado guarda automáticamente tu proyecto a intervalos regulares "
                "para prevenir la pérdida de datos."
            )
        )
        info_label.setWordWrap(True)
        info_label.setStyleSheet("color: gray; font-size: 9pt;")
        form_layout.addRow("", info_label)

        # Preview section
        preview_label = QLabel(self.tr("Preview"))
        preview_label.setProperty("subheading", True)
        preview_label.setAlignment(Qt.AlignmentFlag.AlignLeft)
        form_layout.addRow(preview_label)

        # Enable auto-generate preview checkbox
        self.auto_generate_preview_checkbox = QCheckBox(
            self.tr("Auto-generate preview when styles change")
        )
        self.auto_generate_preview_checkbox.setToolTip(
            self.tr(
                "Habilita la generación automática de preview cuando se editan estilos.\n"
                "Si está deshabilitado, puedes generar el preview manualmente con el botón."
            )
        )
        self.auto_generate_preview_checkbox.stateChanged.connect(
            self._on_auto_generate_preview_toggled
        )
        form_layout.addRow(self.auto_generate_preview_checkbox)

        # Preview info label
        preview_info_label = QLabel(
            self.tr(
                "El preview se genera automáticamente cuando cambias estilos. "
                "Puedes deshabilitarlo si prefieres generarlo manualmente."
            )
        )
        preview_info_label.setWordWrap(True)
        preview_info_label.setStyleSheet("color: gray; font-size: 9pt;")
        form_layout.addRow("", preview_info_label)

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

        # Load auto-save settings
        auto_save_enabled = get_auto_save_enabled()
        auto_save_interval = get_auto_save_interval()

        self.auto_save_checkbox.setChecked(auto_save_enabled)
        self.auto_save_interval_spinbox.setValue(auto_save_interval)
        self._update_interval_enabled()

        # Load auto-generate preview setting
        auto_generate_preview = get_auto_generate_preview()
        self.auto_generate_preview_checkbox.setChecked(auto_generate_preview)

    def _on_auto_save_toggled(self, state: int):
        """Handle auto-save checkbox toggle."""
        self._update_interval_enabled()

    def _on_interval_changed(self, value: int):
        """Handle interval spinbox change."""
        pass  # No action needed during editing

    def _on_auto_generate_preview_toggled(self, state: int):
        """Handle auto-generate preview checkbox toggle."""
        pass  # No action needed during editing

    def _update_interval_enabled(self):
        """Update enabled state of interval spinbox based on checkbox."""
        enabled = self.auto_save_checkbox.isChecked()
        self.auto_save_interval_spinbox.setEnabled(enabled)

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

        # Save auto-save settings
        auto_save_enabled = self.auto_save_checkbox.isChecked()
        auto_save_interval = self.auto_save_interval_spinbox.value()

        save_auto_save_enabled(auto_save_enabled)
        save_auto_save_interval(auto_save_interval)

        # Update project manager if available
        if self.project_manager:
            self.project_manager.set_auto_save_enabled(auto_save_enabled)
            self.project_manager.set_auto_save_interval(auto_save_interval)

        # Save auto-generate preview setting
        auto_generate_preview = self.auto_generate_preview_checkbox.isChecked()
        save_auto_generate_preview(auto_generate_preview)

        # Update MainWindow if available
        from src.ui.main_window import MainWindow

        parent = self.parent()
        while parent:
            if isinstance(parent, MainWindow):
                parent._auto_generate_preview = auto_generate_preview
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
                        elif text in ["Auto-save", "Auto-guardado"]:
                            child.setText(self.tr("Auto-save"))
                        elif text in ["Preview"]:
                            child.setText(self.tr("Preview"))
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
                        elif label_text in [
                            "Intervalo de auto-guardado:",
                            "Auto-save interval:",
                        ]:
                            label.widget().setText(self.tr("Auto-save interval:"))
        # Update checkboxes and buttons
        if hasattr(self, "auto_save_checkbox"):
            self.auto_save_checkbox.setText(self.tr("Enable auto-save"))
            self.auto_save_checkbox.setToolTip(
                self.tr(
                    "Habilita el guardado automático del proyecto\npara evitar pérdida de datos"
                )
            )
        if hasattr(self, "auto_save_interval_spinbox"):
            self.auto_save_interval_spinbox.setSuffix(self.tr(" segundos"))
            self.auto_save_interval_spinbox.setToolTip(
                self.tr(
                    "Intervalo de tiempo entre cada guardado automático\n"
                    "Valores recomendados: 30-60 segundos"
                )
            )
        if hasattr(self, "language_combo"):
            self.language_combo.setToolTip(
                self.tr("Selecciona el idioma de la interfaz de usuario")
            )
        if hasattr(self, "auto_generate_preview_checkbox"):
            self.auto_generate_preview_checkbox.setText(
                self.tr("Auto-generate preview when styles change")
            )
            self.auto_generate_preview_checkbox.setToolTip(
                self.tr(
                    "Habilita la generación automática de preview cuando se editan estilos.\n"
                    "Si está deshabilitado, puedes generar el preview manualmente con el botón."
                )
            )
