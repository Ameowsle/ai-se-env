"""Run the generated tests of a showcase with pytest."""
from __future__ import annotations

import os
import re
import subprocess
import sys
from pathlib import Path

from pydantic import BaseModel


class TestReport(BaseModel):
    __test__ = False  # not a pytest test class
    passed: int
    failed: int
    errors: int
    output: str

    @property
    def ok(self) -> bool:
        return self.failed == 0 and self.errors == 0 and self.passed > 0


def _count(word: str, text: str) -> int:
    m = re.search(rf"(\d+) {word}", text)
    return int(m[1]) if m else 0


def run_pytest(showcase_root: Path, timeout: int = 120) -> TestReport:
    env = {**os.environ, "PYTHONPATH": str(showcase_root / "src")}
    try:
        proc = subprocess.run(
            [sys.executable, "-m", "pytest", "-q", "--tb=short", "-p", "no:cacheprovider", "tests"],
            cwd=showcase_root, env=env, capture_output=True, text=True, timeout=timeout,
        )
        out = proc.stdout + proc.stderr
    except subprocess.TimeoutExpired:
        return TestReport(passed=0, failed=0, errors=1, output=f"Timeout after {timeout}s")
    return TestReport(
        passed=_count("passed", out),
        failed=_count("failed", out),
        errors=_count("errors?", out),
        output=out[-6000:],
    )
