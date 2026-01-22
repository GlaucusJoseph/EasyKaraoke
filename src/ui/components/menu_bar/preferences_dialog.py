"""Preferences dialog for EasyKaraoke application."""

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import (
    QCheckBox,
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
    get_auto_save_enabled,
    get_auto_save_interval,
    save_auto_save_enabled,
    save_auto_save_interval,
)


class PreferencesDialog(QDialog):
    """Dialog for application preferences/settings."""

    def __init__(self, parent=None, project_manager: ProjectManager = None):
        """Initialize the preferences dialog."""
        super().__init__(parent)
        self.project_manager = project_manager
        self._setup_ui()
        self._load_settings()

    def _setup_ui(self):
        """Set up the dialog UI."""
        self.setWindowTitle("Preferences")
        self.setMinimumWidth(400)

        # Main layout
        layout = QVBoxLayout()
        self.setLayout(layout)

        # Create form layout for settings
        form_widget = QWidget()
        form_layout = QFormLayout()
        form_widget.setLayout(form_layout)

        # Auto-save section
        auto_save_label = QLabel("Auto-save")
        auto_save_label.setProperty("subheading", True)
        auto_save_label.setAlignment(Qt.AlignmentFlag.AlignLeft)
        form_layout.addRow(auto_save_label)

        # Enable auto-save checkbox
        self.auto_save_checkbox = QCheckBox("Enable auto-save")
        self.auto_save_checkbox.setToolTip(
            "Habilita el guardado automático del proyecto\npara evitar pérdida de datos"
        )
        self.auto_save_checkbox.stateChanged.connect(self._on_auto_save_toggled)
        form_layout.addRow(self.auto_save_checkbox)

        # Auto-save interval
        self.auto_save_interval_spinbox = QSpinBox()
        self.auto_save_interval_spinbox.setMinimum(5)
        self.auto_save_interval_spinbox.setMaximum(300)
        self.auto_save_interval_spinbox.setSuffix(" segundos")
        self.auto_save_interval_spinbox.setToolTip(
            "Intervalo de tiempo entre cada guardado automático\n"
            "Valores recomendados: 30-60 segundos"
        )
        self.auto_save_interval_spinbox.valueChanged.connect(self._on_interval_changed)
        form_layout.addRow(
            "Intervalo de auto-guardado:", self.auto_save_interval_spinbox
        )

        # Info label
        info_label = QLabel(
            "El auto-guardado guarda automáticamente tu proyecto a intervalos regulares "
            "para prevenir la pérdida de datos."
        )
        info_label.setWordWrap(True)
        info_label.setStyleSheet("color: gray; font-size: 9pt;")
        form_layout.addRow("", info_label)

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
        # Load auto-save settings
        auto_save_enabled = get_auto_save_enabled()
        auto_save_interval = get_auto_save_interval()

        self.auto_save_checkbox.setChecked(auto_save_enabled)
        self.auto_save_interval_spinbox.setValue(auto_save_interval)
        self._update_interval_enabled()

    def _on_auto_save_toggled(self, state: int):
        """Handle auto-save checkbox toggle."""
        self._update_interval_enabled()

    def _on_interval_changed(self, value: int):
        """Handle interval spinbox change."""
        pass  # No action needed during editing

    def _update_interval_enabled(self):
        """Update enabled state of interval spinbox based on checkbox."""
        enabled = self.auto_save_checkbox.isChecked()
        self.auto_save_interval_spinbox.setEnabled(enabled)

    def _save_and_accept(self):
        """Save settings and accept the dialog."""
        # Save auto-save settings
        auto_save_enabled = self.auto_save_checkbox.isChecked()
        auto_save_interval = self.auto_save_interval_spinbox.value()

        save_auto_save_enabled(auto_save_enabled)
        save_auto_save_interval(auto_save_interval)

        # Update project manager if available
        if self.project_manager:
            self.project_manager.set_auto_save_enabled(auto_save_enabled)
            self.project_manager.set_auto_save_interval(auto_save_interval)

        self.accept()
