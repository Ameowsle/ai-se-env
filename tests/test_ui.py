"""Smoke tests of the Streamlit UI with prepared project state (no LLM calls, no browser)."""
from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

from aise.config import get_settings
from aise.orchestrator import Orchestrator, Phase
from aise.tools.testing import TestReport

APP = str(Path(__file__).resolve().parents[1] / "src" / "aise" / "ui" / "app.py")


@pytest.fixture
def project(tmp_path, monkeypatch):
    monkeypatch.setenv("AISE_SHOWCASES_DIR", str(tmp_path))
    monkeypatch.setenv("OPENROUTER_API_KEY", "test-key")
    monkeypatch.setenv("AISE_MOCK", "0")
    monkeypatch.setenv("AISE_SELF_CHECK", "0")      # the scripted agents stand in for plain answers (D40 has its own tests)
    monkeypatch.setenv("AISE_OPEN_BROWSER", "0")    # "Run and open" must not open a browser during the tests
    return Orchestrator("demo", get_settings())


def test_empty_project_starts_in_p1_and_cannot_be_approved_yet(project):
    at = AppTest.from_file(APP, default_timeout=30).run()
    assert not at.exception
    # Nothing to approve and no button: the approval card is left out and the chat says what to do (D51)
    assert "Approve P1 Requirements" not in [b.label for b in at.button]
    assert any("What should we build?" in m.value for m in at.markdown)
    assert project.missing_for_approval()

    project.update_requirements("# Requirements\n\n- **REQ-1** (functional, must): The system shall add items.\n")
    at = AppTest.from_file(APP, default_timeout=30).run()
    assert not next(b for b in at.button if b.label == "Approve P1 Requirements").disabled
    # The requirements are shown to read; the editor and its Save button only after "Edit requirements by hand"
    assert "Save requirements" not in [b.label for b in at.button]
    next(t for t in at.toggle if t.label == "Edit requirements by hand").set_value(True).run()
    assert "Save requirements" in [b.label for b in at.button]


def test_diagrams_tab_shows_check_result_and_review_findings(project):
    project.ws.write("design/classes.mmd", "classDiagram\n    class A\n")
    project.state.phase = Phase.DESIGN
    project.state.review = [{"severity": "high", "element": "A", "problem": "Too vague.", "suggestion": "Rename it."}]
    project.save()

    at = AppTest.from_file(APP, default_timeout=30).run()
    assert not at.exception
    assert any("there is no use case diagram" in w.value for w in at.warning)
    labels = [b.label for b in at.button]
    assert {"Check design", "Review design", "Accept and apply", "Dismiss"} <= set(labels)

    next(b for b in at.button if b.label == "Dismiss").click().run()
    assert not at.exception
    assert Orchestrator("demo", get_settings()).state.review == []


# ---------------------------------------------------------------- added 2026-12-10: every phase with a full project
from aise.agents.deployer import DeployFile, DeployResult  # noqa: E402
from aise.agents.maintenance import ArtefactChange, ImpactAnalysis  # noqa: E402
from aise.agents.coder import CodeResult, SourceFile  # noqa: E402
from aise.orchestrator import PHASES, QUICK  # noqa: E402
from test_orchestrator import (CODE, CODE_RESULT, REQUIREMENTS, TEST_RESULT, Script,  # noqa: E402
                               design_result)


@pytest.fixture
def full(project, monkeypatch):
    """A project that went through P1 to P7 with scripted agents: one resolved ticket, one pending, a bug injected."""
    script = Script()

    def fake_run(self, agent, prompt):
        self._last_agent = agent.name
        return script.run(agent, prompt)
    monkeypatch.setattr(Orchestrator, "_run", fake_run)
    o = project
    script.add("RequirementsAgent", REQUIREMENTS)
    script.add("DesignAgent", design_result())
    script.add("CoderAgent", CODE_RESULT)
    script.add("TesterAgent", TEST_RESULT)
    script.add("DeployerAgent", DeployResult(files=[
        DeployFile(path="deploy/run.sh", content="#!/bin/bash\necho ok\n"),
        DeployFile(path="deploy/Dockerfile", content="FROM python:3.12\nCOPY src/ /app/src/\nCMD python -m app\n")],
        how_to_run="bash deploy/run.sh", message="Deployment ready."))
    o.send("A to-do app")
    o.approve()
    o.send(QUICK[Phase.DESIGN][1])
    o.approve()
    o.approve()
    o.send(QUICK[Phase.CODE][1])
    o.approve()
    o.send(QUICK[Phase.TEST][1])
    o.approve()
    o.send(QUICK[Phase.DEPLOY][1])
    o.smoke_test()
    o.approve()
    plan = ImpactAnalysis(kind="change_request", summary="Rename.", questions=["Sure?"], message="ok",
                          changes=[ArtefactChange(artefact="code", ids=["src/app/todo.py"], description="x")])
    script.add("MaintenanceAgent", plan, plan)
    script.add("CoderAgent", CodeResult(files=[SourceFile(path="src/app/todo.py", implements=["REQ-1"],
                                                          content=CODE + "    # count is the size\n")],
                                        run_command="python -m app", message="Renamed."))
    o.send("Rename count to size")
    o.apply_ticket()
    o.send("Another change")
    o.edit_file("src/app/todo.py", CODE.replace("return len(self.items)", "return len(self.items) if self.items != [] else 0"))
    o.inject_bug(0)
    assert not script.unexpected
    return o


def test_every_phase_renders_with_a_full_project(full):
    for phase in PHASES:
        full.goto(phase)
        at = AppTest.from_file(APP, default_timeout=30).run()
        assert not at.exception, (phase, at.exception)
        labels = [b.label for b in at.button]
        assert f"Approve {phase}" in labels
        if phase in QUICK:
            assert QUICK[phase][0] in labels
    # P7: the pending ticket can be applied, the resolved one shows its diff, the injected bug is visible
    assert {"Apply code", "Apply all steps", "Discard ticket"} <= set(labels)       # the pending ticket changes code (D53)
    assert any("TICKET-2 is waiting" in i.value for i in at.info)
    assert any("Injected bug" in e.value for e in at.error)
    assert any(c.language == "diff" for c in at.code)


def test_trace_tab_shows_the_matrix_and_the_code_behind_a_requirement(full):
    at = AppTest.from_file(APP, default_timeout=30).run()
    assert not at.exception
    matrix = at.dataframe[-1].value
    assert list(matrix["requirement"]) == ["REQ-1"] and matrix["tests"][0] == 1
    picker = next(s for s in at.selectbox if s.label.startswith("Follow"))
    picker.set_value("REQ-1").run()
    assert not at.exception
    assert any(e.label.startswith("Code of class TodoList") for e in at.expander)
    assert any(e.label.startswith("Test test_req_1_add_item") for e in at.expander)


def test_hand_edit_of_the_code_shows_drift(full):
    full.goto(Phase.CODE)
    at = AppTest.from_file(APP, default_timeout=30).run()
    next(t for t in at.toggle if t.label == "Edit by hand").set_value(True).run()
    area = next(t for t in at.text_area if t.label == "Source")
    area.set_value(area.value + "    def clear(self):\n        self.items = []\n").run()
    next(b for b in at.button if b.label == "Save file").click().run()
    assert not at.exception
    assert any("methods only in code: clear" in w.value for w in at.warning)
    assert Orchestrator("demo", get_settings()).state.chat[-1].content == "✏️ Edited `src/app/todo.py` by hand."


def test_new_showcase_from_an_empty_folder(tmp_path, monkeypatch):
    monkeypatch.setenv("AISE_SHOWCASES_DIR", str(tmp_path / "showcases"))
    at = AppTest.from_file(APP, default_timeout=30).run()
    assert not at.exception and "Welcome to aise" in [t.value for t in at.title]
    at.text_input[0].input("2-wg-kasse").run()
    next(b for b in at.button if b.label == "Create showcase").click().run()
    assert not at.exception
    assert at.selectbox[0].value == "2-wg-kasse"
    assert any("What should we build?" in m.value for m in at.markdown)


def test_run_and_open_keeps_the_app_running_until_the_developer_moves_on(full):
    """D42: the smoke test stops the app after 20 s; "Run and open" keeps it running and shows where it is."""
    from aise.tools import deploy_check
    full.goto(Phase.DEPLOY)
    at = AppTest.from_file(APP, default_timeout=30).run()
    next(b for b in at.button if b.label == "Run and open").click().run()      # run.sh only echoes: a CLI app
    assert not at.exception
    assert any("ended with exit code 0" in w.value for w in at.warning)

    port = deploy_check.free_port()
    full.ws.write("deploy/run.sh", f'exec python3 -m http.server {port} --bind 127.0.0.1\n')
    at = AppTest.from_file(APP, default_timeout=30).run()
    next(b for b in at.button if b.label == "Run and open").click().run()
    assert not at.exception
    assert any(f"http://localhost:{port}/" in s.value for s in at.success)
    assert "Stop the app" in [b.label for b in at.button] and deploy_check.port_open(port)

    full.goto(Phase.MAINTENANCE)            # moving on stops the app and frees its port
    at = AppTest.from_file(APP, default_timeout=30).run()
    assert not at.exception and not deploy_check.port_open(port)
    assert "Run and open" in [b.label for b in at.button]                     # P7 can start it again


def test_docker_check_button_shows_its_result_in_the_deploy_tab(full, monkeypatch):
    """D43: only in P6 and P7. In P1 its chat message would end up in the RequirementsAgent's prompt."""
    from aise.tools import docker_check
    results = [docker_check.DockerResult(ok=True, summary="`app` answered", output="app-1 | serving"),
               docker_check.DockerResult(ok=False, available=False, summary="Docker is installed but not running")]
    monkeypatch.setattr(docker_check, "docker_check", lambda root, name: results.pop(0))
    full.goto(Phase.DEPLOY)
    at = AppTest.from_file(APP, default_timeout=30).run()
    next(b for b in at.button if b.label == "Run Docker check").click().run()
    assert not at.exception
    assert any(s.value == "Last Docker check: `app` answered." for s in at.success)
    assert any(c.value == "app-1 | serving" for c in at.code)
    next(b for b in at.button if b.label == "Run Docker check").click().run()
    assert any("not running" in i.value for i in at.info)            # a hint, not a failed deployment

    full.goto(Phase.REQUIREMENTS)
    at = AppTest.from_file(APP, default_timeout=30).run()
    assert "Run Docker check" not in [b.label for b in at.button]


def test_the_badge_is_not_ready_while_a_check_fails(full):
    """A failing check turns the badge red, but the developer can still approve."""
    full.goto(Phase.TEST)
    full.undo_bug()
    full.state.test_report = TestReport(passed=3, failed=0, errors=0, output="")
    full.save()
    at = AppTest.from_file(APP, default_timeout=30).run()
    assert not any("Checks failing" in m.value for m in at.markdown)

    full.state.test_report = TestReport(passed=2, failed=1, errors=0, output="")
    full.save()
    at = AppTest.from_file(APP, default_timeout=30).run()
    assert not at.exception
    assert any("Checks failing" in m.value for m in at.markdown)
    assert not any("Ready for your approval" in m.value for m in at.markdown)
    assert not next(b for b in at.button if b.label == "Approve P5 Testing").disabled
