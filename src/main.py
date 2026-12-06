"""Main entry point for the EasyKaraoke application."""

import os
import subprocess
import sys
import time
from pathlib import Path

from PyQt6.QtCore import QCoreApplication, Qt
from PyQt6.QtWidgets import QApplication, QMessageBox

from resources.styles import get_main_stylesheet
from src.core.project_manager import ProjectManager
from src.ui.main_window import MainWindow
from src.ui.project_error_messages import format_project_error
from src.utils.app_mutex import hold_app_mutex
from src.utils.config import get_last_project
from src.utils.fonts import register_app_fonts
from src.utils.hidden_console import install as hide_child_consoles
from src.utils.translator import TranslationManager

translate = QCoreApplication.translate


def main():
    """Initialize and run the PyQt6 application."""
    # Check if hot reload is enabled
    if "--reload" in sys.argv:
        _run_with_hot_reload()
        return

    # Installed GUI build has no console: keep FFmpeg & co. from flashing windows.
    hide_child_consoles()

    hold_app_mutex()
    app = QApplication(sys.argv)
    register_app_fonts()

    # Load translations
    translation_manager = TranslationManager(app)
    translation_manager.load_translation()

    # Apply global stylesheet
    stylesheet = get_main_stylesheet()
    if stylesheet:
        app.setStyleSheet(stylesheet)

    window = MainWindow(translation_manager=translation_manager)

    # Show window first
    window.show()

    # Process events to ensure window is rendered
    app.processEvents()

    _start_model_update_check()

    # Check for last project and ask user if they want to open it
    last_project_path = get_last_project()
    if last_project_path:
        project_path = Path(last_project_path)
        if (
            project_path.exists()
            and (project_path / ProjectManager.PROJECT_FILE).exists()
        ):
            reply = QMessageBox.question(
                window,
                translate("Main", "Open Last Project"),
                f"{translate('Main', 'Do you want to open the last project?')}\n\n{project_path}",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.Yes,
            )

            if reply == QMessageBox.StandardButton.Yes:
                success, error = window.project_manager.open_project(
                    project_path
                )
                if success:
                    window.project_ready.connect(
                        lambda: QMessageBox.information(
                            window,
                            translate("Main", "Success"),
                            f"{translate('Main', 'Project opened successfully:')}\n{project_path}",
                        ),
                        Qt.ConnectionType.SingleShotConnection,
                    )
                    window.refresh_project_state()
                else:
                    QMessageBox.warning(
                        window,
                        translate("Main", "Error"),
                        f"{translate('Main', 'Failed to open the last project.')}\n\n"
                        f"{format_project_error(error)}",
                    )

    sys.exit(app.exec())


def _start_model_update_check() -> None:
    """Background check for newer pinned-model revisions; notice in the terminal.

    The app has no logging config, so a small stderr handler is attached to the
    checker's logger only (other loggers keep their current behaviour).
    """
    import logging

    from src.utils.config import get_check_model_updates

    if not get_check_model_updates():
        return
    from src.core import model_updates

    checker = logging.getLogger(model_updates.__name__)
    if not checker.handlers:
        handler = logging.StreamHandler()
        handler.setFormatter(logging.Formatter("[EasyKaraoke] %(message)s"))
        checker.addHandler(handler)
        checker.setLevel(logging.INFO)
        checker.propagate = False
    model_updates.start_background_check()


def _run_with_hot_reload():
    """Run the application with hot reload enabled using watchdog."""
    try:
        from watchdog.events import FileSystemEventHandler
        from watchdog.observers import Observer
    except ImportError:
        print("❌ watchdog no está instalado. Instálalo con: pip install watchdog")
        sys.exit(1)

    class ReloadHandler(FileSystemEventHandler):
        """Handler for file system events that triggers app reload."""

        def __init__(self, script_path):
            self.script_path = script_path
            self.process = None
            self.last_reload = 0
            self.reload_delay = 1.0  # Minimum seconds between reloads

        def on_modified(self, event):
            """Handle file modification events."""
            if event.is_directory:
                return

            # Only watch Python files
            if not event.src_path.endswith(".py"):
                return

            # Ignore changes in __pycache__ and .pyc files
            if "__pycache__" in event.src_path or event.src_path.endswith(".pyc"):
                return

            current_time = time.time()
            if current_time - self.last_reload < self.reload_delay:
                return

            self.last_reload = current_time
            print(f"\n🔄 Cambio detectado en: {event.src_path}")
            print("🔄 Reiniciando aplicación...\n")
            self._restart_app()

        def _restart_app(self):
            """Restart the application process."""
            if self.process:
                try:
                    self.process.terminate()
                    self.process.wait(timeout=2)
                except Exception:  # noqa: BLE001 - dev hot-reload: fall back to kill on any failure
                    self.process.kill()

            # Start new process
            env = os.environ.copy()
            env["PYTHONPATH"] = str(Path(__file__).parent.parent)
            self.process = subprocess.Popen(
                [sys.executable, str(self.script_path)],
                env=env,
            )

    # Get project root and source directory
    project_root = Path(__file__).parent.parent
    src_dir = project_root / "src"

    # Create event handler
    handler = ReloadHandler(Path(__file__))

    # Create observer
    observer = Observer()
    observer.schedule(handler, path=str(src_dir), recursive=True)
    observer.start()

    print("🔥 Hot Reload activado - Monitoreando cambios en src/")
    print("💡 Guarda cualquier archivo .py para recargar automáticamente\n")

    # Start initial app
    handler._restart_app()

    try:
        while True:
            time.sleep(1)
    except KeyboardInterrupt:
        print("\n🛑 Deteniendo hot reload...")
        observer.stop()
        if handler.process:
            handler.process.terminate()
    finally:
        observer.join()


if __name__ == "__main__":
    main()
