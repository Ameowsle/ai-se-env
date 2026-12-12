"""Find the code behind a trace node (no LLM), for C5: from a requirement to the class in the code and to its test."""
from __future__ import annotations

import ast
from pathlib import Path


def _source(path: Path, node: ast.AST, text: str) -> str:
    lines = text.splitlines()
    start = min([node.lineno] + [d.lineno for d in getattr(node, "decorator_list", [])])
    return "\n".join(lines[start - 1:node.end_lineno])


def find_definition(root: Path, files: list[str], name: str, kind: type = ast.ClassDef) -> tuple[str, int, str] | None:
    """(file, first line, source) of the first class (or function) called `name` in the given files."""
    for f in files:
        path = root / f
        try:
            text = path.read_text(encoding="utf-8")
            tree = ast.parse(text)
        except (SyntaxError, FileNotFoundError, UnicodeDecodeError):
            continue
        for node in ast.walk(tree):
            if isinstance(node, kind) and node.name == name:
                return f, node.lineno, _source(path, node, text)
    return None


def find_test(root: Path, test_id: str) -> tuple[str, int, str] | None:
    """Source of a test node `tests/test_x.py::test_req_1_name`."""
    file, _, name = test_id.partition("::")
    return find_definition(root, [file], name, (ast.FunctionDef, ast.AsyncFunctionDef))
