"""Offline tests of the deterministic tools added for P4 to P7: bug injection, deployment check, per-test results,
code navigation, drift on public names, trace matrix (no LLM calls)."""
import time

from aise.tools import deploy_check, mutation
from aise.tools.code_nav import find_definition, find_test
from aise.tools.drift import classes_from_python, detect_drift
from aise.tools.testing import TestCase, TestReport, clean_env, run_pytest, syntax_errors
from aise.trace.graph import TraceGraph

CODE = '''# Implements: REQ-1, CLS-Counter
import os


class Counter:
    def __init__(self):
        self.n = 0

    def add(self, k):
        if k < 0:  # negative steps are ignored
            return False
        self.n += k
        return True


if __name__ == "__main__":
    print(Counter().add(1))
'''
TESTS = '''from app.counter import Counter


def test_req_1_add_counts():
    c = Counter()
    assert c.add(2) is True
    assert c.n == 2


def test_req_2_negative_is_ignored():
    c = Counter()
    assert c.add(-1) is False
    assert c.n == 0
'''


def project(tmp_path, code=CODE, tests=TESTS):
    (tmp_path / "src/app").mkdir(parents=True)
    (tmp_path / "src/app/__init__.py").write_text("")
    (tmp_path / "src/app/counter.py").write_text(code)
    (tmp_path / "tests").mkdir()
    (tmp_path / "tests/test_counter.py").write_text(tests)
    return tmp_path


# ---------------------------------------------------------------- bug injection
def test_mutants_flip_operators_in_place_and_skip_entry_point_and_imports(tmp_path):
    root = project(tmp_path)
    found = mutation.find_mutants(root, ["src/app/counter.py"])
    assert [(m.line, m.old, m.new) for m in found] == [
        (10, "<", ">="), (11, "False", "True"), (12, "+=", "-="), (13, "True", "False")]
    first = found[0]
    assert first.after == "        if k >= 0:  # negative steps are ignored"     # the comment stays
    changed = first.apply(CODE)
    assert changed.splitlines()[0] == "# Implements: REQ-1, CLS-Counter"
    assert changed.count("\n") == CODE.count("\n")
    assert "-1" not in [m.old for m in found] and "__name__" not in "".join(m.before for m in found)


def test_spread_is_deterministic_and_bounded():
    ms = [mutation.Mutant(path="a.py", line=i, col=0, old="<", new=">=", before="", after="") for i in range(1, 31)]
    picked = mutation.spread(ms, 10)
    assert len(picked) == 10 and picked == mutation.spread(ms, 10)
    assert picked[0].line == 1 and picked[-1].line == 28


def test_injected_bug_is_caught_and_the_file_is_always_restored(tmp_path):
    root = project(tmp_path)
    caught = mutation.find_mutants(root, ["src/app/counter.py"])[0]
    report = mutation.run_with_mutant(root, caught, lambda: run_pytest(root))
    assert not report.ok and "test_req_2_negative_is_ignored" in report.failing()
    assert (root / "src/app/counter.py").read_text() == CODE

    def crash():
        raise RuntimeError("pytest crashed")
    try:
        mutation.run_with_mutant(root, caught, crash)
    except RuntimeError:
        pass
    assert (root / "src/app/counter.py").read_text() == CODE
    text = mutation.report_markdown([(caught, report)])
    assert "1 of 1 caught" in text and "`src/app/counter.py:10" in text


def test_a_bug_counts_as_caught_only_if_another_test_fails():
    # found by review 2026-12-11: with one test red before, every bug was reported as caught
    def report(a, b):
        cases = [TestCase(file="tests/t.py", name="test_req_1_a", outcome=a),
                 TestCase(file="tests/t.py", name="test_req_2_b", outcome=b)]
        return TestReport(passed=[a, b].count("passed"), failed=[a, b].count("failed"), errors=0, output="", cases=cases)
    base, same, new = report("passed", "failed"), report("passed", "failed"), report("failed", "failed")
    m = mutation.Mutant(path="src/app/a.py", line=1, col=0, old="<", new=">=", before="a < b", after="a >= b")
    assert not mutation.caught(same, base) and mutation.caught(new, base) and mutation.caught(new)
    text = mutation.report_markdown([(m, same), (m, new)], base)
    assert "1 of 2 caught" in text and "failed already (test_req_2_b)" in text and "| yes | test_req_1_a |" in text


# ---------------------------------------------------------------- pytest results
def test_pytest_report_lists_each_test_with_its_requirement_and_stable_output(tmp_path):
    root = project(tmp_path, code=CODE.replace("k < 0", "k < -5"))       # a real bug: -1 is counted
    report = run_pytest(root)
    assert (report.passed, report.failed) == (1, 1)
    by_name = {c.name: c for c in report.cases}
    assert by_name["test_req_1_add_counts"].outcome == "passed"
    assert by_name["test_req_2_negative_is_ignored"].outcome == "failed"
    assert by_name["test_req_2_negative_is_ignored"].requirement == "REQ-2"
    assert by_name["test_req_1_add_counts"].file == "tests/test_counter.py"
    assert " in 0." not in report.output                                 # no duration: same prompt every run
    assert str(root) not in report.output                                 # nor the folder: demo copies replay too


def test_generated_code_does_not_see_our_key_or_settings(monkeypatch):
    monkeypatch.setenv("OPENROUTER_API_KEY", "secret")
    monkeypatch.setenv("AISE_MOCK", "1")
    env = clean_env(PYTHONPATH="src")
    assert "OPENROUTER_API_KEY" not in env and "AISE_MOCK" not in env
    assert env["PYTHONPATH"] == "src" and env["PYTHONHASHSEED"] == "0"


def test_syntax_errors_are_named(tmp_path):
    root = project(tmp_path, code="class Broken(:\n    pass\n")
    assert syntax_errors(root, ["src/app/counter.py", "src/app/__init__.py"]) == [
        "src/app/counter.py, line 1: invalid syntax"]


# ---------------------------------------------------------------- deployment
def test_deployment_check_finds_missing_files_and_broken_scripts(tmp_path):
    root = project(tmp_path)
    (root / "deploy").mkdir()
    (root / "deploy/Dockerfile").write_text("FROM python:3.12-slim\nCOPY src/ /app/src/\nCOPY requirements.txt .\n")
    (root / "deploy/run.sh").write_text("#!/bin/bash\nif [ -z \"$1\" ]; then\n  echo missing fi\n")
    (root / "deploy/docker-compose.yml").write_text(
        "services:\n  app:\n    build:\n      context: ..\n      dockerfile: deploy/Dockerfile.web\n")
    problems = deploy_check.check_deployment(root)
    assert "deploy/Dockerfile: COPY source 'requirements.txt' does not exist in the project" in problems
    assert "deploy/Dockerfile: no CMD or ENTRYPOINT, so the container does not start the app" in problems
    assert any(p.startswith("deploy/run.sh: shell syntax error") for p in problems)
    assert any("dockerfile 'deploy/Dockerfile.web' does not exist" in p for p in problems)
    assert len(problems) == 4
    assert all(str(root) not in p for p in problems)                      # stable prompt for the correction


def test_absolute_copy_source_is_read_from_the_build_context(tmp_path):
    root = project(tmp_path)                                              # crashed the Deploy tab before
    (root / "deploy").mkdir()
    (root / "deploy/Dockerfile").write_text("FROM python:3.12-slim\nCOPY /src/app/*.py /app/\nCMD [\"python\"]\n")
    assert deploy_check.check_deployment(root) == []


def test_correct_deployment_passes_and_multi_stage_copies_are_ignored(tmp_path):
    root = project(tmp_path)
    (root / "deploy").mkdir()
    (root / "deploy/Dockerfile").write_text(
        "FROM python:3.12 AS build\nCOPY src/ /app/src/\nFROM python:3.12-slim\n"
        "COPY --from=build /app /app\nCOPY [\"tests\", \"/app/tests\"]\nCMD [\"python\", \"-m\", \"app.main\"]\n")
    (root / "deploy/run.sh").write_text("#!/bin/bash\nPYTHONPATH=src python3 -m app.counter \"$@\"\n")
    (root / "deploy/docker-compose.yml").write_text(
        "services:\n  app:\n    build:\n      context: ..\n      dockerfile: deploy/Dockerfile\n")
    assert deploy_check.check_deployment(root) == []
    assert deploy_check.check_deployment(tmp_path / "nothing") == ["there are no deployment artefacts in deploy/"]


def test_smoke_run_reports_exit_codes_and_stops_servers(tmp_path):
    (tmp_path / "deploy").mkdir()
    (tmp_path / "deploy/run.sh").write_text("echo hello\n")
    ok = deploy_check.smoke_run(tmp_path)
    assert ok.ok and ok.summary == "ran and exited with code 0" and "hello" in ok.output

    (tmp_path / "deploy/run.sh").write_text("echo broken >&2\nexit 3\n")
    bad = deploy_check.smoke_run(tmp_path)
    assert not bad.ok and "exit code 3" in bad.summary and "broken" in bad.output

    (tmp_path / "deploy/run.sh").write_text("echo serving\nsleep 30 &\nwait\n")
    start = time.monotonic()
    server = deploy_check.smoke_run(tmp_path, timeout=1)
    assert server.ok and server.summary.startswith("still running") and time.monotonic() - start < 10

    assert not deploy_check.smoke_run(tmp_path, script="deploy/missing.sh").ok


# ---------------------------------------------------------------- code navigation, drift, trace
def test_find_class_and_test_source(tmp_path):
    root = project(tmp_path)
    file, line, source = find_definition(root, ["src/app/counter.py"], "Counter")
    assert (file, line) == ("src/app/counter.py", 5) and source.startswith("class Counter:")
    assert "if __name__" not in source
    file, line, source = find_test(root, "tests/test_counter.py::test_req_2_negative_is_ignored")
    assert line == 10 and source.startswith("def test_req_2_negative_is_ignored")
    assert find_definition(root, ["src/app/counter.py"], "Missing") is None


def test_drift_compares_public_classes_and_methods_only(tmp_path):
    code = ("class Store:\n    def save(self): ...\n    def _encode(self): ...\n"
            "class StoreError(Exception): ...\nclass _Cache: ...\n")
    root = project(tmp_path, code=code)
    assert classes_from_python(root / "src") == {"Store": {"save"}}
    assert detect_drift("classDiagram\n    class Store {\n        +save()\n        -_encode()\n    }\n", root / "src").in_sync
    # the constructor in Mermaid notation is __init__ in the code (seen in the real Putzplan run, 2026-12-11)
    assert detect_drift("classDiagram\n    class Store {\n        +Store(path)\n        +save()\n    }\n", root / "src").in_sync
    # an exception class in the diagram is ignored as well (D25), or drift would never be in sync
    assert detect_drift("classDiagram\n    class Store {\n        +save()\n    }\n    class StoreError\n",
                        root / "src").in_sync


def test_trace_matrix_and_mermaid_view():
    g = TraceGraph()
    for i, k in [("REQ-10", "requirement"), ("REQ-2", "requirement"), ("CLS-A", "class"),
                 ("src/app/a.py", "file"), ("tests/t.py::test_req_2_x", "test")]:
        g.add(i, k, "label")
    g.link("REQ-2", "CLS-A", "realized_by")
    g.link("CLS-A", "src/app/a.py", "implemented_in")
    g.link("REQ-2", "tests/t.py::test_req_2_x", "verified_by")
    rows = g.matrix()
    assert [r["id"] for r in rows] == ["REQ-2", "REQ-10"]                 # natural order
    assert rows[0] == {"id": "REQ-2", "text": "label", "design": ["CLS-A"], "files": ["src/app/a.py"],
                       "tests": ["tests/t.py::test_req_2_x"]}
    chart = g.to_mermaid("REQ-2", g.trace("REQ-2"))
    assert chart.startswith("flowchart LR") and '["test_req_2_x"]:::k_test' in chart
    assert "-->|realized_by|" in chart and "REQ-10" not in chart
