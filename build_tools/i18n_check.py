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


def main() -> int:
    strict = "--strict" in sys.argv
    total = 0
    for path in sorted((ROOT / "src").rglob("*.py")):
        for line, text in scan(path):
            total += 1
            print(f"{path.relative_to(ROOT)}:{line}: {text}")
    print(f"{total} untranslated literal(s)")
    return 1 if strict and total else 0


if __name__ == "__main__":
    raise SystemExit(main())
