"""Deterministic drift detection: Mermaid class diagram vs. Python code (AST)."""
from __future__ import annotations

import ast
import re
from pathlib import Path

from pydantic import BaseModel

CLASS_BLOCK = re.compile(r"^\s*class\s+(\w+)(?:~\w+~)?\s*\{([^{}]*)\}", re.M)   # body on one line or many
CLASS_LINE = re.compile(r"^\s*class\s+(\w+)\s*$", re.M)
MEMBER_LINE = re.compile(r"^\s*(\w+)\s*:\s*(.+)$", re.M)   # Name : +method()
METHOD = re.compile(r"[+\-#~]?\s*(\w+)\s*\(")


def classes_from_mermaid(text: str) -> dict[str, set[str]]:
    classes: dict[str, set[str]] = {}
    for name, body in CLASS_BLOCK.findall(text):
        classes[name] = {m for line in body.splitlines() if (m := _method(line))}
    for name in CLASS_LINE.findall(text):
        classes.setdefault(name, set())
    # `Name : +method()` lines live outside class blocks; inside a block `x: int()` is an attribute.
    for name, member in MEMBER_LINE.findall(CLASS_BLOCK.sub("", text)):
        if m := _method(member):
            classes.setdefault(name, set()).add(m)
    return classes


def _method(line: str) -> str | None:
    """Method name of a member line. `created: now()` and `count = len(x)` are attributes with a default."""
    before_call = line.split("(", 1)[0]
    if ":" in before_call or "=" in before_call:
        return None
    m = METHOD.search(line)
    return m[1] if m else None


def _is_exception(node: ast.ClassDef) -> bool:
    """Exception classes are error handling, not part of the class diagram."""
    names = [b.id if isinstance(b, ast.Name) else b.attr if isinstance(b, ast.Attribute) else "" for b in node.bases]
    return any(n.endswith(("Error", "Exception")) for n in names)


def _class_nodes(src_dir: Path):
    for file in src_dir.rglob("*.py"):
        try:
            tree = ast.parse(file.read_text(encoding="utf-8"))
        except SyntaxError:
            continue
        yield from (node for node in ast.walk(tree) if isinstance(node, ast.ClassDef))


def exception_classes(src_dir: Path) -> set[str]:
    return {node.name for node in _class_nodes(src_dir) if _is_exception(node)}


def classes_from_python(src_dir: Path) -> dict[str, set[str]]:
    """Public classes and their public methods. `_helpers` and `__dunders__` are implementation details (D6)."""
    classes: dict[str, set[str]] = {}
    for node in _class_nodes(src_dir):
        if not node.name.startswith("_") and not _is_exception(node):
            classes[node.name] = {
                f.name for f in node.body
                if isinstance(f, (ast.FunctionDef, ast.AsyncFunctionDef)) and not f.name.startswith("_")
            }
    return classes


class DriftReport(BaseModel):
    only_in_design: list[str]
    only_in_code: list[str]
    methods_only_in_design: dict[str, list[str]]
    methods_only_in_code: dict[str, list[str]]

    @property
    def in_sync(self) -> bool:
        return not (self.only_in_design or self.only_in_code
                    or self.methods_only_in_design or self.methods_only_in_code)

    def summary(self) -> str:
        if self.in_sync:
            return "Design and code are in sync."
        parts = []
        if self.only_in_design:
            parts.append(f"Classes only in design: {', '.join(self.only_in_design)}")
        if self.only_in_code:
            parts.append(f"Classes only in code: {', '.join(self.only_in_code)}")
        for cls, ms in self.methods_only_in_design.items():
            parts.append(f"{cls}: methods only in design: {', '.join(ms)}")
        for cls, ms in self.methods_only_in_code.items():
            parts.append(f"{cls}: methods only in code: {', '.join(ms)}")
        return "\n".join(parts)


def detect_drift(class_diagram: str, src_dir: Path) -> DriftReport:
    # An exception class drawn in the diagram and defined in the code is in sync. Before, it was ignored only on
    # the code side, so the check reported "ChoresError only in design", and a CoderAgent hid the base class to pass.
    # A method named like its class is the constructor (`+StateStore(path)`), i.e. __init__ in the code.
    errors = exception_classes(src_dir)
    design = {c: {m for m in ms if not m.startswith("_") and m != c}
              for c, ms in classes_from_mermaid(class_diagram).items() if c not in errors and not c.startswith("_")}
    code = classes_from_python(src_dir)
    shared = design.keys() & code.keys()
    return DriftReport(
        only_in_design=sorted(design.keys() - code.keys()),
        only_in_code=sorted(code.keys() - design.keys()),
        methods_only_in_design={c: sorted(design[c] - code[c]) for c in sorted(shared) if design[c] - code[c]},
        methods_only_in_code={c: sorted(code[c] - design[c]) for c in sorted(shared) if code[c] - design[c]},
    )
