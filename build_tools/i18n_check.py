"""List user-visible string literals in src/ that bypass ``tr()`` (PLAN_UI_REDISENO U6).

    venv/Scripts/python build_tools/i18n_check.py          # report
    venv/Scripts/python build_tools/i18n_check.py --strict # exit 1 if any

Flags literal (or f-string) arguments of Qt text APIs that are not wrapped in
``tr``/``translate``. Message boxes, labels, buttons, tooltips, titles, items.
"""

from __future__ import annotations

import ast
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

TEXT_CALLS = {
    "setText", "setToolTip", "setWindowTitle", "setPlaceholderText", "addItem",
    "information", "warning", "question", "critical", "setLabelText", "setTabText",
    "addAction", "addMenu", "setStatusTip", "showMessage", "setTitle",
    "QLabel", "QPushButton", "QGroupBox", "QCheckBox", "QAction", "QRadioButton",
    "QProgressDialog", "QMessageBox",
}
WORDS = re.compile(r"[A-Za-zÁÉÍÓÚáéíóúñ]{3,}")


def _is_tr(node: ast.AST) -> bool:
    return (
        isinstance(node, ast.Call)
        and isinstance(node.func, (ast.Attribute, ast.Name))
        and getattr(node.func, "attr", getattr(node.func, "id", "")) in ("tr", "translate")
    )


def _literal_text(node: ast.AST) -> str | None:
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return node.value
    if isinstance(node, ast.JoinedStr):
        return "".join(
            v.value for v in node.values if isinstance(v, ast.Constant) and isinstance(v.value, str)
        )
    if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Add):
        left, right = _literal_text(node.left), _literal_text(node.right)
        return (left or "") + (right or "") if (left or right) else None
    return None


def scan(path: Path) -> list[tuple[int, str]]:
    tree = ast.parse(path.read_text(encoding="utf-8"))
    found = []
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call):
            continue
        name = getattr(node.func, "attr", getattr(node.func, "id", ""))
        if name not in TEXT_CALLS:
            continue
        owner = getattr(node.func, "value", None)
        owner_name = getattr(owner, "id", getattr(owner, "attr", ""))
        if owner_name in ("logger", "logging", "_logger", "log"):
            continue
        args = node.args[:1] if name == "addItem" else node.args
        for arg in args:
            if _is_tr(arg):
                continue
            text = _literal_text(arg)
            if (
                text
                and WORDS.search(text)
                and not text.lstrip().startswith(("#", "background", "color:", "<"))
            ):
                found.append((arg.lineno, text.replace("\n", "\\n")[:90]))
    return found


def scan_tr_misuse(path: Path) -> list[tuple[int, str]]:
    """``tr`` calls that can never be translated at runtime.

    * the source is not a plain literal (f-string, variable): pylupdate cannot
      extract it, so it is never in the catalog;
    * ``other.tr`` (``window.tr``, ``page.tr``): the runtime context is the
      other object's class, but pylupdate files it under the enclosing class
      (or skips it at module level);
    * ``self.tr`` inside a class without Qt bases (a mixin): PyQt looks the
      string up under the *instance's* class name, not the mixin's, so the
      catalog entry is never found. Use ``QCoreApplication.translate`` there.
    """
    tree = ast.parse(path.read_text(encoding="utf-8"))
    found = []
    for node in ast.walk(tree):
        if not (isinstance(node, ast.Call) and getattr(node.func, "attr", None) == "tr"):
            continue
        if node.args and not (
            isinstance(node.args[0], ast.Constant) and isinstance(node.args[0].value, str)
        ):
            found.append((node.lineno, "tr() source is not a string literal"))
        if getattr(node.func.value, "id", "") != "self":
            # Looked up under the other object's class, extracted under ours.
            found.append((node.lineno, "tr() called on another object"))
    for cls in (n for n in ast.walk(tree) if isinstance(n, ast.ClassDef)):
        if cls.bases:
            continue
        for node in ast.walk(cls):
            if (
                isinstance(node, ast.Call)
                and isinstance(node.func, ast.Attribute)
                and node.func.attr == "tr"
                and getattr(node.func.value, "id", "") == "self"
            ):
                found.append((node.lineno, f"self.tr() in mixin {cls.name}"))
    return found


def user_facing_error_classes(root: Path = ROOT / "src") -> set[str]:
    """Names of every class deriving (directly or not) from ``UserFacingError``."""
    bases: dict[str, set[str]] = {}
    for path in root.rglob("*.py"):
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if isinstance(node, ast.ClassDef):
                bases.setdefault(node.name, set()).update(
                    getattr(b, "id", getattr(b, "attr", "")) for b in node.bases
                )
    found = {"UserFacingError"}
    changed = True
    while changed:
        changed = False
        for name, parents in bases.items():
            if name not in found and parents & found:
                found.add(name)
                changed = True
    return found


def scan_untranslatable_errors(path: Path, classes: set[str]) -> list[tuple[int, str]]:
    """``SomeUserFacingError(...)`` built with a message that is not a marked template.

    The message must be ``QT_TRANSLATE_NOOP("CoreErrors", "<literal>")`` with the
    variable parts passed as keyword parameters, so the UI can translate it.
    """
    found = []
    for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
        if not isinstance(node, ast.Call):
            continue
        name = getattr(node.func, "id", getattr(node.func, "attr", ""))
        if name not in classes or not node.args:
            continue
        arg = node.args[0]
        ok = (
            isinstance(arg, ast.Call)
            and getattr(arg.func, "id", "") == "QT_TRANSLATE_NOOP"
            and len(arg.args) == 2
            and all(isinstance(a, ast.Constant) and isinstance(a.value, str) for a in arg.args)
            and arg.args[0].value == "CoreErrors"
        )
        if not ok:
            found.append((node.lineno, f"{name} message is not a CoreErrors template"))
    return found


def main() -> int:
    strict = "--strict" in sys.argv
    total = 0
    error_classes = user_facing_error_classes()
    for path in sorted((ROOT / "src").rglob("*.py")):
        problems = (
            scan(path) + scan_tr_misuse(path) + scan_untranslatable_errors(path, error_classes)
        )
        for line, text in problems:
            total += 1
            print(f"{path.relative_to(ROOT)}:{line}: {text}")
    print(f"{total} untranslated literal(s)")
    return 1 if strict and total else 0


if __name__ == "__main__":
    raise SystemExit(main())
