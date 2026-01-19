"""Main entry point for the EasyKaraoke application."""

import os
import subprocess
import sys
import time
from pathlib import Path

from PyQt6.QtWidgets import QApplication

from src.ui.main_window import MainWindow


def main():
    """Initialize and run the PyQt6 application."""
    # Check if hot reload is enabled
    if "--reload" in sys.argv:
        _run_with_hot_reload()
        return

    app = QApplication(sys.argv)

    window = MainWindow()
    window.show()

    sys.exit(app.exec())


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
                except Exception:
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
