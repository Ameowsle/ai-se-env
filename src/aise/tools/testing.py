"""Run the generated tests of a showcase with pytest, and check generated Python files for syntax errors."""
from __future__ import annotations

import ast
import os
import re
import shutil
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET
from pathlib import Path

from pydantic import BaseModel, Field

REQ_OF_TEST = re.compile(r"test_req_(\d+)_")


class TestCase(BaseModel):
    """One test function and its outcome, read from pytest's JUnit XML report."""
    __test__ = False  # not a pytest test class
    file: str           # tests/test_todo.py
    name: str           # test_req_1_add_item
    outcome: str        # passed | failed | error | skipped
    message: str = ""

    @property
    def requirement(self) -> str:
        m = REQ_OF_TEST.match(self.name)
        return f"REQ-{m[1]}" if m else ""


class TestReport(BaseModel):
    __test__ = False  # not a pytest test class
    passed: int
    failed: int
    errors: int
    output: str
    cases: list[TestCase] = Field(default_factory=list)
    exit_code: int = 0

    @property
    def total(self) -> int:
        return self.passed + self.failed + self.errors

    @property
    def broken(self) -> bool:
        """pytest could not even collect the tests (import error in a conftest, no tests found, ...)."""
        return self.exit_code not in (0, 1) and not self.cases

    @property
    def ok(self) -> bool:
        return self.failed == 0 and self.errors == 0 and self.passed > 0

    def failing(self) -> list[str]:
        return [c.name for c in self.cases if c.outcome in ("failed", "error")]


def clean_env(**extra: str) -> dict[str, str]:
    """Environment for generated code (tests, run.sh): without our API key and settings, so that it cannot spend
    the LLM budget or depend on how aise is configured. A fixed hash seed keeps the order of sets stable."""
    env = {k: v for k, v in os.environ.items() if not k.startswith(("OPENROUTER_", "AISE_"))}
    return {**env, "PYTHONHASHSEED": "0", **extra}


def _stable(out: str, root: Path | None = None) -> str:
    """pytest output without what changes from run to run or machine to machine (duration, temp dirs, object
    addresses, the project folder, the Python install). The output goes into the TestAnalyst's prompt, and mock
    mode can replay a prompt only if it is the same as when recorded."""
    places = [(str(root.resolve()), "<project>"), (str(root), "<project>")] if root else []
    places += [(sys.base_prefix, "<python>"), (sys.prefix, "<python>")]
    for path, name in sorted(places, key=lambda p: -len(p[0])):
        out = out.replace(path, name)
    out = re.sub(r" in \d+(?:\.\d+)?s\b", "", out)
    out = re.sub(r"\S*pytest-of-[^/\s]+/pytest-\d+/", "<tmp>/", out)
    return re.sub(r"0x[0-9a-fA-F]{6,}", "0x…", out)


def _count(word: str, text: str) -> int:
    m = re.search(rf"(\d+) {word}", text)
    return int(m[1]) if m else 0


def _cases(junit: Path) -> list[TestCase]:
    """Per-test outcomes from the JUnit XML file that pytest writes with --junitxml."""
    try:
        root = ET.parse(junit).getroot()
    except (ET.ParseError, FileNotFoundError):
        return []
    cases = []
    for tc in root.iter("testcase"):
        outcome, message = "passed", ""
        for tag in ("failure", "error", "skipped"):
            if (child := tc.find(tag)) is not None:
                outcome = {"failure": "failed"}.get(tag, tag)
                message = (child.get("message") or "")[:300]
                break
        module = [part for part in tc.get("classname", "").split(".") if part]
        # classname is tests.test_todo or tests.test_todo.TestClass: the file is the part up to the test_ module
        parts = []
        for part in module:
            parts.append(part)
            if part.startswith("test_") or part.endswith("_test"):
                break
        cases.append(TestCase(file="/".join(parts) + ".py", name=tc.get("name", ""), outcome=outcome, message=message))
    return cases


def run_pytest(showcase_root: Path, timeout: int = 120) -> TestReport:
    # No bytecode of the project itself: Python trusts a .pyc while the source has the same size and the same mtime
    # in whole seconds, which a flipped `==`/`!=` written within a second has. The old code would be tested.
    for sub in ("src", "tests"):
        for cache in (showcase_root / sub).rglob("__pycache__"):
            shutil.rmtree(cache, ignore_errors=True)
    env = clean_env(PYTHONPATH=str(showcase_root / "src"), PYTHONDONTWRITEBYTECODE="1")
    with tempfile.TemporaryDirectory() as tmp:
        junit = Path(tmp) / "junit.xml"
        # The project is the root, with an empty configuration: otherwise pytest takes the first pytest config it
        # finds above the project (our own pyproject.toml), makes the repository the root, and every test file is
        # reported as showcases/<name>/tests/... instead of tests/... (D41).
        ini = Path(tmp) / "pytest.ini"
        ini.write_text("[pytest]\n", encoding="utf-8")
        try:
            proc = subprocess.run(
                [sys.executable, "-m", "pytest", "-q", "--tb=short", "-p", "no:cacheprovider", "-c", str(ini),
                 f"--rootdir={showcase_root}", f"--junitxml={junit}", "tests"],
                cwd=showcase_root, env=env, capture_output=True, text=True, timeout=timeout,
            )
            out = _stable(proc.stdout + proc.stderr, showcase_root)
        except subprocess.TimeoutExpired:
            return TestReport(passed=0, failed=0, errors=1, output=f"Timeout after {timeout}s", exit_code=-1)
        cases = _cases(junit)
    errors = _count("errors?", out)
    if proc.returncode not in (0, 1) and not errors:
        errors = 1                  # nothing ran (exit 2 to 5): show it as an error, never as "0 failed"
    return TestReport(
        passed=_count("passed", out),
        failed=_count("failed", out),
        errors=errors,
        output=out[-6000:],
        cases=cases,
        exit_code=proc.returncode,
    )


def explain(report: TestReport) -> str:
    """One line on why no test ran, from pytest's exit code and the end of its output."""
    reason = {2: "test collection was interrupted", 3: "pytest crashed", 4: "pytest could not start",
              5: "no tests were collected", -1: "the tests timed out"}.get(report.exit_code, "the tests did not run")
    lines = [line.strip() for line in report.output.splitlines() if line.strip()]
    hint = next((line for line in reversed(lines) if "Error" in line or "error" in line), lines[-1] if lines else "")
    return f"{reason} (pytest exit code {report.exit_code})" + (f": {hint[:200]}" if hint else "")


def syntax_errors(root: Path, files: list[str]) -> list[str]:
    """Generated Python files that do not parse. The drift check skips such files silently, so they are named here."""
    problems = []
    for f in files:
        if not f.endswith(".py"):
            continue
        try:
            ast.parse((root / f).read_text(encoding="utf-8"))
        except SyntaxError as e:
            problems.append(f"{f}, line {e.lineno}: {e.msg}")
    return problems
