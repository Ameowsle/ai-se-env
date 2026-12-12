"""File access for one showcase project. All paths are relative to the showcase root."""
from __future__ import annotations

import re
import shutil
import tempfile
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

SUBDIRS = ("design", "src", "tests", "deploy", "tickets")
# Not needed to check a proposal, and possibly large: caches, the app's data, logs of the runs.
SANDBOX_IGNORE = shutil.ignore_patterns("__pycache__", ".pytest_cache", "node_modules", ".venv", ".git", "*.db",
                                        "*.sqlite3", "llm_calls.jsonl", "run-log.md")
REQ_LINE = re.compile(r"^- \*\*(REQ-\d+)\*\* \((\w+), (\w+)\): (.+)$")


class Workspace:
    def __init__(self, root: Path):
        self.root = root.resolve()
        for sub in SUBDIRS:
            (self.root / sub).mkdir(parents=True, exist_ok=True)

    requirements_md = property(lambda self: self.root / "requirements.md")
    trace_path = property(lambda self: self.root / "trace.json")
    state_path = property(lambda self: self.root / ".state.json")

    def _resolve(self, rel: str) -> Path:
        path = (self.root / rel).resolve()
        if self.root not in path.parents and path != self.root:
            raise ValueError(f"Path escapes the workspace: {rel}")
        return path

    def read(self, rel: str) -> str:
        path = self._resolve(rel)
        return path.read_text(encoding="utf-8") if path.exists() else ""

    def write(self, rel: str, content: str) -> None:
        path = self._resolve(rel)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")

    def files(self, sub: str, pattern: str = "*") -> list[str]:
        base = self._resolve(sub)
        return sorted(
            str(p.relative_to(self.root)) for p in base.rglob(pattern)
            if p.is_file() and "__pycache__" not in p.parts and p.name != ".gitkeep"
        )

    @contextmanager
    def sandbox(self, files: dict[str, str]) -> Iterator[Path]:
        """A temporary copy of the project with `files` written over it: an agent's proposal can be checked
        (parsed, tested, compared with the design) without changing the project (D40). Deleted afterwards."""
        with tempfile.TemporaryDirectory(prefix="aise-check-") as tmp:
            root = Path(tmp) / self.root.name
            shutil.copytree(self.root, root, ignore=SANDBOX_IGNORE)
            copy = Workspace(root)
            for rel, content in files.items():
                copy.write(rel, content)
            yield copy.root

    def snapshot(self, sub: str, pattern: str = "*") -> str:
        """All files of a subfolder as one text block, for agent prompts."""
        return "\n\n".join(f"### {f}\n```\n{self.read(f)}\n```" for f in self.files(sub, pattern)) or "(none)"


def render_requirements(reqs: list[dict]) -> str:
    lines = ["# Requirements", ""]
    lines += [f"- **{r['id']}** ({r['kind']}, {r['priority']}): {r['text']}" for r in reqs]
    return "\n".join(lines) + "\n"


def parse_requirements(markdown: str) -> list[dict]:
    """Inverse of render_requirements, so developer edits in requirements.md are respected."""
    out = []
    for line in markdown.splitlines():
        if m := REQ_LINE.match(line.strip()):
            out.append({"id": m[1], "kind": m[2], "priority": m[3], "text": m[4]})
    return out
