"""The demo runner drives the orchestrator like the UI does (scripted agent outputs, no LLM calls)."""
import json

import pytest

from aise import runner
from aise.config import Settings
from aise.orchestrator import Orchestrator, Phase
from test_orchestrator import CODE_RESULT, QUESTION, REQUIREMENTS, Script, design_result


@pytest.fixture
def setup(tmp_path, monkeypatch):
    script = Script()
    settings = Settings(api_key="test-key", base_url="http://localhost", model="m", mock=False, autocommit=False,
                        showcases_dir=tmp_path / "showcases", cache_dir=tmp_path / ".cache" / "llm")
    monkeypatch.setenv("OPENROUTER_API_KEY", "test-key")
    monkeypatch.setattr(runner, "get_settings", lambda: settings)

    def fake_run(self, agent, prompt):
        self._last_agent = agent.name
        output = script.run(agent, prompt)
        with (self.ws.root / "llm_calls.jsonl").open("a") as log:     # as the real _run does after a call
            log.write(json.dumps({"agent": agent.name, "seconds": 1.0}) + "\n")
        return output

    monkeypatch.setattr(Orchestrator, "_run", fake_run)
    yield script, settings, tmp_path
    assert not script.unexpected, f"unexpected extra LLM calls: {script.unexpected}"


def test_parse_script_skips_comments():
    assert runner.parse_script("# c\n\nsay Hello world\n  approve  \n") == [("say", "Hello world"), ("approve", "")]


def test_runner_records_each_step_and_stops_at_an_error(setup):
    script, settings, tmp = setup
    demo = tmp / "todo.txt"
    demo.write_text("say A to-do app\napprove\ngo\ngoto P4\ngo\nhand-edit clear\ndrift\nsay add a feature\napprove\n")
    script.add("RequirementsAgent", REQUIREMENTS)
    script.add("DesignAgent", design_result())
    script.add("CoderAgent", CODE_RESULT, RuntimeError("Workspace daily budget of $10.00 exceeded"))
    lines = []
    assert runner.run(demo, out=lines.append) == 8                      # the step that failed
    o = Orchestrator("todo", settings)
    assert o.state.phase == Phase.CODE                                  # step 9 (approve) did not run
    log = o.ws.read("run-log.md")
    assert "## Step 3 · P2 Design · `go` · " in log and "1 LLM call(s)" in log
    assert "Added `TodoList.clear()` by hand" in log and "TodoList: methods only in code: clear" in log
    assert "daily budget" in log and "Stopped at step 8. Continue later with --from 8." in lines
    assert json.loads(o.ws.read("stats.json"))["LLM calls"] == 3

    script.add("CoderAgent", CODE_RESULT)                               # the next day: resume at step 8
    assert runner.run(demo, start=8, out=lines.append) == 0
    assert Orchestrator("todo", settings).state.phase == Phase.TEST



def test_runner_stops_when_a_phase_cannot_be_approved(setup):
    script, settings, tmp = setup
    demo = tmp / "todo.txt"
    demo.write_text("say A to-do app\napprove\ngo\n")
    script.add("RequirementsAgent", QUESTION)                        # questions only, no requirements
    lines = []
    assert runner.run(demo, out=lines.append) == 2
    assert "Stopped at step 2. Continue later with --from 2." in lines
    o = Orchestrator("todo", settings)
    assert o.state.phase == Phase.REQUIREMENTS and "⛔ Cannot approve P1 Requirements" in o.ws.read("run-log.md")

def test_fresh_run_keeps_the_old_showcase(setup):
    script, settings, tmp = setup
    demo = tmp / "todo.txt"
    demo.write_text("say A to-do app\n")
    script.add("RequirementsAgent", REQUIREMENTS, REQUIREMENTS)
    runner.run(demo, out=lambda _: None)
    (settings.showcases_dir / "todo" / ".gitkeep").touch()          # tracked by git in the repo
    runner.run(demo, fresh=True, out=lambda _: None)
    [old] = (tmp / ".cache" / "old-showcases").iterdir()
    assert old.name.startswith("todo-") and (old / "requirements.md").exists()
    assert (settings.showcases_dir / "todo" / ".gitkeep").exists()
    assert Orchestrator("todo", settings).state.chat[0].content == "A to-do app"   # a new run, one message
    assert len(Orchestrator("todo", settings).state.chat) == 2
    with pytest.raises(ValueError):
        runner.run(demo, fresh=True, start=2)


def test_demo_scripts_use_known_steps():
    from pathlib import Path
    known = {"say", "go", "approve", "goto", "review", "accept", "dismiss", "check", "run-tests", "analyse", "fix",
             "inject-bug", "undo-bug", "mutation", "deploy-check", "smoke", "docker", "drift", "hand-edit",
             "sync-design", "sync-code", "apply", "discard"}
    scripts = sorted((Path(__file__).resolve().parents[1] / "demo").glob("*.txt"))
    assert len(scripts) == 3
    for s in scripts:
        steps = runner.parse_script(s.read_text())
        assert {c for c, _ in steps} <= known, s.name
        assert sum(c == "approve" for c, _ in steps) == 6, s.name      # P1 to P6, then P7 stays open


def test_the_three_demo_scripts_run_end_to_end_with_stand_in_agents(tmp_path, monkeypatch):
    """Every step of every demo script works with plausible stand-in answers: no step errors, and the summary,
    the mutation report and a ticket diff are written. (The real model's answers are of course different.)"""
    from pathlib import Path

    from aise.agents.coder import CodeResult, SourceFile
    from aise.agents.deployer import DeployFile, DeployResult
    from aise.agents.maintenance import ArtefactChange, ImpactAnalysis
    from aise.agents.reviewer import DesignReview, Finding
    from aise.agents.tester import FailureAnalysis
    from test_orchestrator import BUGGY, TEST_RESULT

    code = CodeResult(files=[SourceFile(path="src/app/todo.py", content=BUGGY, implements=["REQ-1"])],
                      run_command="python -m app.todo", message="Code ready.")
    answers = {
        "RequirementsAgent": REQUIREMENTS, "DesignAgent": design_result(action="update"), "CoderAgent": code,
        "TesterAgent": TEST_RESULT,
        "DesignReviewer": DesignReview(message="One finding.", uncovered_requirements=[], findings=[
            Finding(severity="low", element="TodoList", problem="Vague.", suggestion="Name it clearly.")]),
        "TestAnalyst": FailureAnalysis(cause="Flipped comparison.", culprit="code", fix=code.files, message="Fix."),
        "DeployerAgent": DeployResult(files=[DeployFile(path="deploy/run.sh", content="#!/bin/bash\necho started\n"),
                                             DeployFile(path="deploy/Dockerfile", content="FROM python:3.12\n"
                                                        "COPY src/ /app/src/\nCMD python -m app.todo\n")],
                                      how_to_run="bash deploy/run.sh", message="Ready."),
        "MaintenanceAgent": ImpactAnalysis(kind="change_request", summary="Change.", questions=[], message="ok", changes=[
            ArtefactChange(artefact=a, ids=["REQ-1"], description="update") for a in ("design", "code", "tests")]),
    }

    def stand_in(self, agent, prompt):
        self._last_agent = agent.name
        return answers[agent.name]

    monkeypatch.setenv("OPENROUTER_API_KEY", "test-key")
    monkeypatch.setattr(Orchestrator, "_run", stand_in)
    settings = Settings(api_key="test-key", base_url="http://localhost", model="m", mock=False, autocommit=False,
                        showcases_dir=tmp_path / "showcases", cache_dir=tmp_path / ".cache" / "llm")
    monkeypatch.setattr(runner, "get_settings", lambda: settings)
    for script in sorted((Path(__file__).resolve().parents[1] / "demo").glob("*.txt")):
        lines = []
        assert runner.run(script, out=lines.append) == 0, (script.name, lines[-3:])
        o = Orchestrator(script.stem, settings)
        assert o.state.phase == Phase.MAINTENANCE and o.ws.read("tickets/TICKET-1.diff"), script.name
        assert "caught by the generated tests" in o.ws.read("tests/mutation-report.md")
        assert "## Summary" in o.ws.read("run-log.md")
