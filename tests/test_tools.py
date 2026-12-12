"""Offline tests of the deterministic tools added for P4 to P7: bug injection, deployment check, per-test results,
code navigation, drift on public names, trace matrix (no LLM calls)."""
import time
import urllib.request

import pytest

from aise.tools import deploy_check, mutation
from aise.tools.code_nav import find_definition, find_test
from aise.tools.drift import classes_from_python, detect_drift
from aise.tools.testing import TestReport, explain, run_pytest, syntax_errors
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
        (10, "<", "<="), (11, "False", "True"), (12, "+=", "-="), (13, "True", "False")]
    first = found[0]
    assert first.after == "        if k <= 0:  # negative steps are ignored"     # the comment stays
    changed = first.apply(CODE)
    assert changed.splitlines()[0] == "# Implements: REQ-1, CLS-Counter"
    assert changed.count("\n") == CODE.count("\n")
    assert "-1" not in [m.old for m in found] and "__name__" not in "".join(m.before for m in found)


def test_spread_is_deterministic_and_bounded():
    ms = [mutation.Mutant(path="a.py", line=i, col=0, old="<", new=">=", before="", after="") for i in range(1, 31)]
    picked = mutation.spread(ms, 10)
    assert len(picked) == 10 and picked == mutation.spread(ms, 10)
    assert picked[0].line == 1 and picked[-1].line == 28


def test_a_boundary_bug_needs_a_test_of_the_edge_and_the_file_is_always_restored(tmp_path):
    """D46: `k < 0` to `k <= 0` passes tests of 2 and -1; only a test of 0 catches it."""
    root = project(tmp_path)
    caught = mutation.find_mutants(root, ["src/app/counter.py"])[0]
    report = mutation.run_with_mutant(root, caught, lambda: run_pytest(root))
    assert report.ok and mutation.verdict(report) == "missed"
    edge = "\n\ndef test_req_1_zero_is_a_step():\n    assert Counter().add(0) is True\n"
    (root / "tests/test_counter.py").write_text(TESTS + edge)
    report = mutation.run_with_mutant(root, caught, lambda: run_pytest(root))
    assert mutation.verdict(report) == "caught" and report.failing() == ["test_req_1_zero_is_a_step"]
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


def test_a_timeout_or_a_crash_is_not_counted_as_caught(tmp_path):
    """D46: before, any run that was not green counted as caught, a timeout too."""
    root = project(tmp_path)
    m = mutation.find_mutants(root, ["src/app/counter.py"])[0]
    timeout = TestReport(passed=0, failed=0, errors=1, output="Timeout after 120s", exit_code=-1)
    crashed = TestReport(passed=0, failed=0, errors=1, output="ImportError", exit_code=2)
    green = run_pytest(root)
    assert [mutation.verdict(r) for r in (timeout, crashed, green)] == ["not counted", "not counted", "missed"]
    text = mutation.report_markdown([(m, timeout), (m, crashed), (m, green)])
    assert text.startswith("**Injected bugs: 0 of 1 caught by the generated tests** (2 more not counted")
    assert "| not counted | timeout |" in text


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


def test_test_files_are_named_from_the_project_even_inside_a_repository_with_a_pytest_config(tmp_path):
    """Seen in a real run (D41): inside our repository pytest took the repository's pyproject.toml as its config
    and the repository as its root, so a test file came back as showcases/<name>/tests/..., which does not exist
    in the project, and under .cache/ as /cache/..., which the workspace refused as a path outside the project."""
    (tmp_path / "pyproject.toml").write_text('[tool.pytest.ini_options]\ntestpaths = ["tests"]\n')
    root = project(tmp_path / ".cache" / "demo-showcases", code=CODE.replace("k < 0", "k < -5"))
    report = run_pytest(root)
    assert {c.file for c in report.cases} == {"tests/test_counter.py"}
    assert "FAILED tests/test_counter.py::test_req_2_negative_is_ignored" in report.output



def test_tests_that_cannot_run_count_as_an_error_not_as_zero_failures(tmp_path):
    root = project(tmp_path)
    (root / "tests/conftest.py").write_text("import missing_module\n")
    report = run_pytest(root)
    assert (report.passed, report.failed, report.errors) == (0, 0, 1) and report.broken and not report.ok
    assert explain(report).startswith("pytest could not start (pytest exit code 4): ")
    assert "missing_module" in explain(report)
    (root / "tests/conftest.py").write_text("")
    (root / "tests/test_counter.py").write_text("X = 1\n")
    report = run_pytest(root)
    assert report.broken and report.errors == 1 and "no tests were collected" in explain(report)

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



def test_run_script_must_not_call_bare_python(tmp_path):
    root = project(tmp_path)
    (root / "deploy").mkdir()
    (root / "deploy/run.sh").write_text("#!/bin/bash\n# start it with python\nPYTHONPATH=src python -m app.counter \"$@\"\n")
    assert deploy_check.check_deployment(root) == [
        "deploy/run.sh: calls `python`, which macOS and many Linux systems do not have; use `python3` "
        "(or `${PYTHON:-python3}`)"]
    (root / "deploy/run.sh").write_text("#!/bin/bash\nPYTHONPATH=src exec \"${PYTHON:-python3}\" -m app.counter\n")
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



def test_exception_classes_in_diagram_and_code_are_in_sync(tmp_path):
    """Before, exceptions were skipped only in the code, so the diagram's ChoresError was reported as missing."""
    root = project(tmp_path, code="class ChoresError(Exception):\n    pass\n\nclass Counter:\n    def add(self):\n        pass\n")
    diagram = "classDiagram\n    class Counter {\n        +add()\n    }\n    class ChoresError\n    class MissingError\n"
    report = detect_drift(diagram, root / "src")
    assert report.only_in_design == ["MissingError"] and not report.only_in_code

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


# ---------------------------------------------------------------- run the app and keep it running (D42)
SERVER = 'export APP_PORT="${APP_PORT:-%d}"\nexec python3 -m http.server "$APP_PORT" --bind 127.0.0.1\n'


@pytest.fixture
def server(tmp_path):
    """A project whose run script starts a web server on a free port; every app is stopped afterwards."""
    port = deploy_check.free_port()
    (tmp_path / "deploy").mkdir()
    (tmp_path / "deploy/run.sh").write_text(SERVER % port)
    yield tmp_path, port
    deploy_check.stop_live()


def test_the_port_comes_from_the_run_script_the_compose_file_or_the_dockerfile(tmp_path):
    (tmp_path / "deploy").mkdir()
    run = tmp_path / "deploy/run.sh"
    run.write_text('export FLATSHARE_PORT="${FLATSHARE_PORT:-8000}"\nexec python3 src/app/main.py "$@"\n')
    assert deploy_check.port_setting(tmp_path) == ("FLATSHARE_PORT", 8000)
    run.write_text("exec python3 src/app/main.py\n")
    assert deploy_check.port_setting(tmp_path) == ("", None)
    (tmp_path / "deploy/Dockerfile").write_text("FROM python:3.12\nEXPOSE 9000\n")
    assert deploy_check.port_setting(tmp_path) == ("", 9000)
    (tmp_path / "deploy/docker-compose.yml").write_text('services:\n  app:\n    ports:\n      - "8080:9000"\n')
    assert deploy_check.port_setting(tmp_path) == ("", 8080)


def test_the_app_keeps_running_until_it_is_stopped_and_then_frees_its_port(server):
    root, port = server
    app = deploy_check.start_live(root, tag="P6 Deployment")
    assert app.running and app.url() == f"http://localhost:{port}/"
    assert urllib.request.urlopen(app.url(), timeout=5).status == 200
    assert deploy_check.live_app(root) is app
    deploy_check.stop_live(root)
    assert not app.running and not deploy_check.port_open(port) and deploy_check.live_app(root) is None


def test_a_taken_port_is_replaced_by_a_free_one(server):
    root, port = server
    with __import__("socket").socket() as busy:
        busy.bind(("127.0.0.1", port))
        busy.listen()
        app = deploy_check.start_live(root)
        assert app.port != port and f"Port {port} was taken" in app.note and "APP_PORT=" in app.note
        assert app.url() == f"http://localhost:{app.port}/"


def test_moving_to_another_phase_or_project_stops_the_app(server):
    root, port = server
    deploy_check.start_live(root, tag="P6 Deployment")
    deploy_check.stop_live_except(root, "P6 Deployment")
    assert deploy_check.port_open(port)                       # still where it was started
    deploy_check.stop_live_except(root, "P7 Maintenance")
    assert not deploy_check.port_open(port) and deploy_check.live_app(root) is None


def test_a_command_line_app_ends_and_its_output_is_kept(tmp_path):
    (tmp_path / "deploy").mkdir()
    (tmp_path / "deploy/run.sh").write_text("echo 'Usage: deploy/run.sh <command>'\n")
    app = deploy_check.start_live(tmp_path, wait=5)
    assert not app.running and app.exit_code == 0 and app.url() == "" and "Usage" in app.output()
    deploy_check.stop_live()


def test_generated_code_cannot_read_our_api_key(tmp_path, monkeypatch):
    """D44: tests and run scripts are written by a model; they run without our key and our settings."""
    monkeypatch.setenv("OPENROUTER_API_KEY", "sk-secret")
    monkeypatch.setenv("AISE_MOCK", "auto")
    (tmp_path / "src").mkdir()
    (tmp_path / "tests").mkdir()
    (tmp_path / "tests" / "test_env.py").write_text(
        "import os\n\ndef test_req_1_no_key():\n"
        "    assert 'OPENROUTER_API_KEY' not in os.environ and 'AISE_MOCK' not in os.environ\n")
    assert run_pytest(tmp_path).ok
    (tmp_path / "deploy").mkdir()
    (tmp_path / "deploy" / "run.sh").write_text('test -z "$OPENROUTER_API_KEY"\n')
    assert deploy_check.smoke_run(tmp_path).ok
