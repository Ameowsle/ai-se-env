"""Deterministic bug injection (no LLM), for C7: do the generated tests catch a broken program?

A "bug" flips one operator or constant in the generated code, e.g. `<` to `>=` or `True` to `False`.
Tokens are replaced in place, so comments and formatting (and the `# Implements:` lines) stay as they are.
"""
from __future__ import annotations

import io
import tokenize
from pathlib import Path
from typing import Callable

from pydantic import BaseModel

from .testing import TestReport

SWAPS = {
    "==": "!=", "!=": "==", "<": ">=", ">=": "<", ">": "<=", "<=": ">",
    "+": "-", "-": "+", "+=": "-=", "-=": "+=",
    "and": "or", "or": "and", "True": "False", "False": "True",
}
SKIP_LINES = ("__name__", "import ")   # the entry point guard and imports are not program logic


class Mutant(BaseModel):
    path: str           # src/app/rotation.py
    line: int           # 1-based
    col: int
    old: str
    new: str
    before: str         # the line as it is
    after: str          # the line with the bug

    @property
    def label(self) -> str:
        return f"{self.path}:{self.line}  {self.before.strip()}  →  {self.after.strip()}"

    def apply(self, source: str) -> str:
        lines = source.splitlines(keepends=True)
        line = lines[self.line - 1]
        if line[self.col:self.col + len(self.old)] != self.old:
            raise ValueError(f"{self.path}:{self.line} changed since the bug was chosen")
        lines[self.line - 1] = line[:self.col] + self.new + line[self.col + len(self.old):]
        return "".join(lines)


def find_mutants(root: Path, files: list[str]) -> list[Mutant]:
    """Every place in the given Python files where one swap makes a plausible bug, in file and line order."""
    out = []
    for f in files:
        source = (root / f).read_text(encoding="utf-8")
        lines = source.splitlines()
        try:
            tokens = list(tokenize.generate_tokens(io.StringIO(source).readline))
        except (tokenize.TokenError, SyntaxError, IndentationError):
            continue
        for tok in tokens:
            if tok.type not in (tokenize.OP, tokenize.NAME) or tok.string not in SWAPS:
                continue
            (row, col), (end_row, _) = tok.start, tok.end
            text = lines[row - 1]
            if row != end_row or any(s in text for s in SKIP_LINES) or text.lstrip().startswith(("def ", "@")):
                continue
            new = SWAPS[tok.string]
            out.append(Mutant(path=f, line=row, col=col, old=tok.string, new=new, before=text,
                              after=text[:col] + new + text[col + len(tok.string):]))
    return out


def spread(mutants: list[Mutant], limit: int) -> list[Mutant]:
    """At most `limit` mutants, spread evenly over the code (deterministic, so a run can be repeated)."""
    if len(mutants) <= limit:
        return mutants
    step = len(mutants) / limit
    return [mutants[int(i * step)] for i in range(limit)]


def run_with_mutant(root: Path, mutant: Mutant, run_tests: Callable[[], TestReport]) -> TestReport:
    """Run the tests with the bug in place; the original file is always restored."""
    path = root / mutant.path
    original = path.read_text(encoding="utf-8")
    try:
        path.write_text(mutant.apply(original), encoding="utf-8")
        return run_tests()
    finally:
        path.write_text(original, encoding="utf-8")


def new_failures(r: TestReport, base: TestReport | None) -> list[str]:
    """Tests that fail with the bug but not without it. Tests that failed before prove nothing."""
    before = set(base.failing()) if base else set()
    return [t for t in r.failing() if t not in before]


def caught(r: TestReport, base: TestReport | None = None) -> bool:
    if base is None:
        return not r.ok
    return bool(new_failures(r, base)) or r.failed > base.failed or r.errors > base.errors


def report_markdown(results: list[tuple[Mutant, TestReport]], base: TestReport | None = None) -> str:
    """Mutation report for the developer and for evidence/C7: which injected bugs the tests caught. `base` is the
    run on the unchanged code: a test that fails there already does not count."""
    killed = sum(1 for _, r in results if caught(r, base))
    lines = [f"**Injected bugs: {killed} of {len(results)} caught by the generated tests**", ""]
    if base and not base.ok:
        lines += [f"Before any bug was injected, {base.failed + base.errors} test(s) failed already "
                  f"({', '.join(base.failing()[:4])}). A bug counts as caught only if another test fails.", ""]
    lines += ["| Bug | Caught | Failing tests |", "|---|---|---|"]
    for m, r in results:
        failing = ", ".join(new_failures(r, base)[:4]) or ("(errors)" if r.errors else "")
        lines.append(f"| `{m.label.replace('|', '¦')}` | {'yes' if caught(r, base) else '**no**'} | {failing} |")
    if killed < len(results):
        lines += ["", "A bug that no test catches points to a missing or too weak test."]
    return "\n".join(lines) + "\n"
