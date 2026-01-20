"""Information dialog for manual synchronization process."""

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import (
    QDialog,
    QDialogButtonBox,
    QLabel,
    QVBoxLayout,
)


class ManualSyncInfoDialog(QDialog):
    """Dialog that explains the manual synchronization process to the user."""

    def __init__(self, parent=None):
        """Initialize the manual sync info dialog."""
        super().__init__(parent)
        self.setWindowTitle("Sincronización Manual")
        self.setModal(True)
        self.setMinimumWidth(500)
        self._setup_ui()

    def _setup_ui(self):
        """Set up the user interface."""
        layout = QVBoxLayout()
        self.setLayout(layout)

        # Title
        title_label = QLabel("<h2>Sincronización Manual de Letra</h2>")
        title_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(title_label)

        # Explanation text
        explanation_text = """
        <p>Estás a punto de iniciar el proceso de sincronización manual de la letra con el audio.</p>

        <p><b>¿Cómo funciona?</b></p>
        <ul>
            <li>Escucharás el audio mientras ves cada bloque de texto de la letra.</li>
            <li>Deberás marcar el <b>inicio</b> y el <b>fin</b> de cada bloque presionando la tecla <b>ESPACIO</b>.</li>
            <li>El primer ESPACIO marca el inicio del bloque.</li>
            <li>El segundo ESPACIO marca el fin del bloque y avanza al siguiente.</li>
        </ul>

        <p><b>Controles disponibles:</b></p>
        <ul>
            <li><b>ESPACIO:</b> Marcar inicio/fin de bloque</li>
            <li><b>Regresar:</b> Deshacer última acción</li>
            <li><b>Reiniciar:</b> Reiniciar bloque actual</li>
            <li><b>Velocidad:</b> Ajustar velocidad de reproducción</li>
        </ul>

        <p><b>Consejo:</b> Puedes pausar el audio en cualquier momento para tomar tu tiempo.</p>
        """

        info_label = QLabel(explanation_text)
        info_label.setWordWrap(True)
        info_label.setTextFormat(Qt.TextFormat.RichText)
        info_label.setAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop)
        layout.addWidget(info_label)

        # Button box with OK and Cancel
        button_box = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        button_box.accepted.connect(self.accept)
        button_box.rejected.connect(self.reject)
        layout.addWidget(button_box)

        # Change button text to Spanish
        ok_button = button_box.button(QDialogButtonBox.StandardButton.Ok)
        cancel_button = button_box.button(QDialogButtonBox.StandardButton.Cancel)
        if ok_button:
            ok_button.setText("Comenzar")
        if cancel_button:
            cancel_button.setText("Cancelar")
