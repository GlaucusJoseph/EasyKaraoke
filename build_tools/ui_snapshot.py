"""Screenshot the real app for UI review (PLAN_UI_REDISENO U0).

Boots like ``src/main.py`` (stylesheet + translations), opens a project and
saves PNGs of the main states::

    venv/Scripts/python build_tools/ui_snapshot.py projects/OriginalSatireKaraoke4 OUT_DIR --lang es

Needs a desktop session (uses the real Windows platform plugin so media and
fonts render like in normal use).
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("project")
    parser.add_argument("out_dir")
    parser.add_argument("--lang", default="es")
    parser.add_argument("--size", default="1600x950")
    args = parser.parse_args()

    from PyQt6.QtCore import QTimer
    from PyQt6.QtWidgets import QApplication

    from resources.styles import get_main_stylesheet
    from src.utils.translator import TranslationManager

    app = QApplication(sys.argv)
    translations = TranslationManager(app)
    translations.load_translation(args.lang)
    stylesheet = get_main_stylesheet()
    if stylesheet:
        app.setStyleSheet(stylesheet)

    from src.ui.main_window import MainWindow

    out = Path(args.out_dir)
    out.mkdir(parents=True, exist_ok=True)
    window = MainWindow(translation_manager=translations)
    width, height = (int(v) for v in args.size.split("x"))
    window.resize(width, height)
    ok, error = window.project_manager.open_project(Path(args.project))
    if not ok:
        print("open failed:", error)
        return 1
    window.refresh_project_state()
    window.show()

    def save(name: str, widget=None) -> None:
        (widget or window).grab().save(str(out / f"{name}.png"))
        print("saved", name)

    def scene_main():
        window.playback.seek(70.0)
        QTimer.singleShot(800, lambda: (save("1_main"), scene_word()))

    def scene_word():
        model = window.timeline_widget.get_blocks_model()
        if model and model.get_blocks():
            from src.core.review import next_dubious_target

            target = next_dubious_target(model.get_blocks(), 0.0)
            block_id = target.block_id if target else model.get_blocks()[5].id
            window._focus_word(block_id, target.word_index if target else 0)
        QTimer.singleShot(1200, lambda: (save("2_word_detail"), scene_tabs()))

    def scene_tabs():
        tabs = getattr(window, "inspector_tabs", None)
        if tabs is not None:
            for index in range(tabs.count()):
                tabs.setCurrentIndex(index)
                app.processEvents()
                save(f"3_tab_{index}")
            tabs.setCurrentIndex(0)
        scene_prefs()

    def scene_prefs():
        from src.ui.components.menu_bar.preferences_dialog import PreferencesDialog

        dialog = PreferencesDialog(window)
        dialog.show()
        QTimer.singleShot(500, lambda: (save("4_preferences", dialog), app.quit()))

    QTimer.singleShot(4000, scene_main)
    app.exec()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
