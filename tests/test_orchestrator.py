"""Flows of the orchestrator with scripted agent outputs (no LLM calls)."""
import dataclasses
import json
import os
import time
from collections import defaultdict
from types import SimpleNamespace

import pytest
from agents import ModelBehaviorError
from agents.usage import Usage

from aise.agents.coder import CodeResult, SourceFile
from aise.agents.deployer import DeployFile, DeployResult
from aise.agents.design import DesignElement, DesignResult, Diagram
from aise.agents.maintenance import ArtefactChange, ImpactAnalysis
from aise.agents.requirements import RequirementItem, RequirementsResult
from aise.agents.reviewer import DesignReview, Finding
from aise.agents import maintenance, tester
from aise.agents.tester import FailureAnalysis, TestFile, TestSuite
from aise.config import Settings
from aise.orchestrator import HAND_EDIT, QUICK, Orchestrator, Phase, _check_summary

USE_CASES = 'flowchart LR\n    U((User)) --> UC1(["UC-1: Add item"])\n'
CLASSES = "classDiagram\n    class TodoList {\n        +add(title)\n        +count()\n    }\n"
SEQUENCE = "sequenceDiagram\n    actor User\n    participant TodoList\n    User->>TodoList: add(title)\n    TodoList-->>User: ok\n"
COMPONENTS = "flowchart TB\n    CLI[Command line] --> Core[Todo logic]\n"
CODE = ("# Implements: REQ-1, CLS-TodoList\nclass TodoList:\n    def __init__(self):\n        self.items = []\n"
        "    def add(self, title):\n        self.items.append(title)\n    def count(self):\n        return len(self.items)\n")
TEST = ("from app.todo import TodoList\n\ndef test_req_1_add_item():\n    t = TodoList()\n    t.add('milk')\n"
        "    assert t.count() == 1\n")

QUESTION = RequirementsResult(questions=["CLI or web?"], requirements=[], assumptions=[], message="Need info.")
REQUIREMENTS = RequirementsResult(questions=[], assumptions=[], message="Done.", requirements=[
    RequirementItem(id="REQ-1", text="The system shall add items.", kind="functional", priority="must")])
CODE_RESULT = CodeResult(files=[SourceFile(path="src/app/todo.py", content=CODE, implements=["REQ-1"])],
                         run_command="python -m app.main", message="Code ready.")
TEST_RESULT = TestSuite(files=[TestFile(path="tests/test_todo.py", content=TEST, verifies=["REQ-1"])],
                        message="Tests ready.")


def design_result(action="create", cls="TodoList", sequence=SEQUENCE, only=None, message="Design ready."):
    """A consistent design for class `cls`; `only` limits the returned diagrams (a partial update)."""
    diagrams = [
        Diagram(id="use_cases", kind="use_case", title="Use cases", mermaid=USE_CASES),
        Diagram(id="classes", kind="class", title="Classes", mermaid=CLASSES.replace("TodoList", cls)),
        Diagram(id="seq_add", kind="sequence", title="Add item", mermaid=sequence.replace("TodoList", cls)),
        Diagram(id="components", kind="component", title="Components", mermaid=COMPONENTS),
    ]
    return DesignResult(
        action=action, message=message, rationale="- one class", changes=[] if action == "create" else ["renamed"],
        removed=[],
        diagrams=[d for d in diagrams if only is None or d.id in only],
        elements=[DesignElement(id="UC-1", kind="use_case", name="Add item", realizes=["REQ-1"]),
                  DesignElement(id=f"CLS-{cls}", kind="class", name=cls, realizes=["REQ-1"])])


class Script:
    """Stands in for the LLM: hands out the queued outputs per agent, in order, and records the prompts."""

    def __init__(self):
        self.queue = defaultdict(list)
        self.prompts = []
        self.unexpected = []                    # calls nobody scripted; the fixture fails the test on them

    def add(self, agent: str, *outputs):
        self.queue[agent] += outputs

    def run(self, agent, prompt):
        self.prompts.append((agent.name, prompt))
        if not self.queue[agent.name]:
            self.unexpected.append(agent.name)
            raise AssertionError(f"unexpected extra call to {agent.name}")
        out = self.queue[agent.name].pop(0)
        if isinstance(out, Exception):          # a scripted failure, e.g. the daily budget is used up
            raise out
        return out

    def calls(self, agent: str) -> list[str]:
        return [p for name, p in self.prompts if name == agent]


@pytest.fixture
def script():
    s = Script()
    yield s
    # the orchestrator turns every exception into a chat reply, so an extra call has to fail the test here
    assert not s.unexpected, f"unexpected extra LLM calls: {s.unexpected}"


@pytest.fixture
def orch(tmp_path, monkeypatch, script):
    monkeypatch.setenv("OPENROUTER_API_KEY", "test-key")
    def fake_run(self, agent, prompt):
        self._last_agent = agent.name           # as the real _run does
        return script.run(agent, prompt)

    monkeypatch.setattr(Orchestrator, "_run", fake_run)
    settings = Settings(api_key="test-key", base_url="http://localhost", model="m", mock=False,
                        autocommit=False, showcases_dir=tmp_path, cache_dir=tmp_path / ".cache")
    return Orchestrator("todo", settings)


@pytest.fixture
def designed(orch, script):
    """An orchestrator in P2 with approved requirements and a consistent first design."""
    script.add("RequirementsAgent", REQUIREMENTS)
    orch.send("A to-do app for the command line")
    orch.approve()
    script.add("DesignAgent", design_result())
    orch.send("go")
    return orch


def test_full_flow_with_traceability_and_drift(orch, script):
    # P1: asks first, then writes requirements
    script.add("RequirementsAgent", QUESTION, REQUIREMENTS)
    assert "CLI or web?" in orch.send("I want a to-do app")
    assert orch.ws.read("requirements.md") == ""
    orch.send("CLI")
    assert "REQ-1" in orch.ws.read("requirements.md")
    orch.approve()
    assert orch.state.phase == Phase.DESIGN

    # P2: diagrams on disk, checked without a second LLM call, requirement linked to class
    script.add("DesignAgent", design_result())
    reply = orch.send("go")
    assert "Design check passed." in reply
    assert len(orch.ws.files("design", "*.mmd")) == 4
    assert len(script.calls("DesignAgent")) == 1
    assert {"UC-1", "CLS-TodoList", "DIAG-classes"} <= orch.graph.trace("REQ-1")
    assert orch.graph.uncovered("requirement", "use_case", "class") == []

    # P4 + P5: code and tests linked, tests really run
    script.add("CoderAgent", CODE_RESULT)
    script.add("TesterAgent", TEST_RESULT)
    orch.goto(Phase.CODE)
    orch.send("generate")
    orch.goto(Phase.TEST)
    assert "1 passed" in orch.send("generate")
    assert {"src/app/todo.py", "tests/test_todo.py::test_req_1_add_item"} <= orch.graph.trace("REQ-1")
    assert orch.graph.trace("src/app/todo.py") == {"REQ-1", "CLS-TodoList"}

    # P7: a hand edit is detected as drift
    assert "in sync" in orch.check_drift()
    orch.ws.write("src/app/todo.py", CODE + "    def clear(self):\n        self.items = []\n")
    assert "clear" in orch.check_drift()


def test_errors_are_reported_not_raised(orch, monkeypatch):
    def boom(self, agent, prompt):
        raise RuntimeError("budget exhausted")
    monkeypatch.setattr(Orchestrator, "_run", boom)
    assert "budget exhausted" in orch.send("hello")


# ---------------------------------------------------------------- P2 / P3
def test_question_never_changes_the_design(designed, script):
    before = {f: designed.ws.read(f) for f in designed.ws.files("design")}
    # even if the agent sends diagrams along with its answer, nothing is written
    script.add("DesignAgent", design_result(action="answer", cls="Sneaky", message="Because one class is enough."))
    reply = designed.send("Why is there only one class?")
    assert "Because one class is enough." in reply and "Design unchanged" in reply
    assert {f: designed.ws.read(f) for f in designed.ws.files("design")} == before
    assert "CLS-TodoList" in designed.graph.nodes


def test_follow_up_sees_the_previous_answer(designed, script):
    script.add("DesignAgent", design_result(action="answer", message="Alternative: split storage into TodoStore."),
               design_result(action="update"))
    designed.send("Is there an alternative?")
    designed.send("Yes, do that")
    assert "Alternative: split storage into TodoStore." in script.calls("DesignAgent")[-1]


def test_inconsistent_design_is_corrected_once(designed, script):
    broken = design_result(action="update", sequence=SEQUENCE.replace("add(title)", "remove(id)"))
    script.add("DesignAgent", broken, design_result(action="update"))
    reply = designed.send("Let the user remove items")
    assert len(script.calls("DesignAgent")) == 3            # first design, change, one correction
    assert "TodoList.remove() is called but is not a method in the class diagram" in script.calls("DesignAgent")[-1]
    assert "Design check passed after one automatic correction." in reply
    assert designed.state.design_problems == []
    # the rationale of the rejected first answer is not kept
    assert designed.ws.read("design/rationale.md").count("## Change") == 1


def test_remaining_problems_are_shown_and_the_developer_decides(designed, script):
    broken = design_result(action="update", sequence=SEQUENCE.replace("add(title)", "remove(id)"))
    script.add("DesignAgent", broken, broken)               # the correction fails too: no third attempt
    reply = designed.send("Let the user remove items")
    assert "1 problem(s) remain after one automatic correction" in reply
    assert designed.state.design_problems == [
        "seq_add: TodoList.remove() is called but is not a method in the class diagram"]
    designed.approve()                                      # a warning, not a gate
    assert designed.state.phase == Phase.REFINEMENT


def test_rename_changes_every_diagram_and_the_trace(designed, script):
    script.add("DesignAgent", design_result(action="update", cls="TaskList"))
    reply = designed.send("Rename TodoList to TaskList")
    assert "**Changed diagrams:** design/classes.mmd, design/seq_add.mmd" in reply
    assert "TaskList" in designed.ws.read("design/seq_add.mmd")
    assert "CLS-TaskList" in designed.graph.trace("REQ-1")
    assert "CLS-TodoList" not in designed.graph.nodes


def test_partial_update_keeps_other_diagrams_and_is_caught(designed, script):
    # the agent returns only the class diagram: the sequence diagram still uses the old name
    script.add("DesignAgent", design_result(action="update", cls="TaskList", only={"classes"}),
               design_result(action="update", cls="TaskList"))
    reply = designed.send("Rename TodoList to TaskList")
    assert len(designed.ws.files("design", "*.mmd")) == 4   # nothing was deleted
    assert "participant 'TodoList' is neither a class" in script.calls("DesignAgent")[-1]
    assert "passed after one automatic correction" in reply


def test_review_findings_are_accepted_or_dismissed_by_the_developer(designed, script):
    script.add("DesignReviewer", DesignReview(message="Two findings.", uncovered_requirements=[], findings=[
        Finding(severity="high", element="TodoList", problem="No way to delete items.", suggestion="Add remove(id)."),
        Finding(severity="low", element="components", problem="Core is vague.", suggestion="Name it TodoService.")]))
    assert "1. **high** TodoList" in designed.review_design()
    assert len(designed.state.review) == 2

    # an agent that only answers does not resolve the finding
    script.add("DesignAgent", design_result(action="answer", message="Not sure."))
    designed.accept_finding(1)
    assert len(designed.state.review) == 2

    script.add("DesignAgent", design_result(action="update"))
    designed.accept_finding(1)
    assert "No way to delete items." in script.calls("DesignAgent")[-1]
    assert [f["element"] for f in designed.state.review] == ["components"]

    designed.dismiss_finding(1)
    assert designed.state.review == []


def test_design_check_can_be_rerun_without_llm(designed, script):
    designed.ws.write("design/seq_add.mmd", SEQUENCE.replace("add(title)", "drop(id)"))
    assert "TodoList.drop()" in designed.run_design_check()
    assert len(script.calls("DesignAgent")) == 1


# ---------------------------------------------------------------- found in the code review of 2026-12-04
def test_update_removes_a_diagram_only_when_the_agent_names_it(designed, script):
    renamed = design_result(action="update")
    renamed.diagrams[2].id = "seq_add_item"                 # the sequence diagram gets a new id
    renamed.removed = ["design/seq_add.mmd"]                # id, with or without folder and extension
    script.add("DesignAgent", renamed)
    reply = designed.send("Call the sequence diagram seq_add_item")
    assert designed.ws.files("design", "*.mmd") == [
        "design/classes.mmd", "design/components.mmd", "design/seq_add_item.mmd", "design/use_cases.mmd"]
    assert "DIAG-seq_add" not in designed.graph.nodes
    assert "design/seq_add.mmd" in reply and "Design check passed." in reply


def test_failed_correction_keeps_the_first_design_and_its_problems(designed, script):
    broken = design_result(action="update", sequence=SEQUENCE.replace("add(title)", "remove(id)"))
    script.add("DesignAgent", broken, RuntimeError("daily budget exceeded"))
    reply = designed.send("Let the user remove items")
    assert "1 problem(s) remain." in reply
    assert "The automatic correction could not run (RuntimeError: daily budget exceeded)." in reply
    assert designed.state.design_problems == [
        "seq_add: TodoList.remove() is called but is not a method in the class diagram"]


def test_ticket_log_says_when_the_design_did_not_change(designed, script):
    designed.goto(Phase.MAINTENANCE)
    script.add("MaintenanceAgent", ImpactAnalysis(
        kind="change_request", summary="Rename the class.", questions=[], message="Ready.",
        changes=[ArtefactChange(artefact="design", ids=["CLS-TodoList"], description="Rename TodoList to TaskList")]))
    designed.send("Rename TodoList to TaskList")
    script.add("DesignAgent", design_result(action="answer", message="Why should I?"))
    reply = designed.apply_ticket()
    assert "design NOT changed" in reply and "design updated" not in reply
    assert "design NOT changed" in designed.ws.read("tickets/TICKET-1.md")



def test_ticket_log_says_when_a_new_requirement_was_not_written(designed, script):
    designed.goto(Phase.MAINTENANCE)
    script.add("MaintenanceAgent", ImpactAnalysis(
        kind="new_requirement", summary="Swap chores.", questions=[], message="Ready.",
        changes=[ArtefactChange(artefact="requirements", ids=["REQ-2"], description="Add the swap requirement")]))
    designed.send("New requirement: swap chores")
    script.add("RequirementsAgent", QUESTION)                  # asks back instead of writing REQ-2
    reply = designed.apply_ticket()
    assert ("⚠️ requirements NOT changed: the RequirementsAgent changed no file in requirements.md. "
            "It answered: Need info.") in reply
    assert "requirements updated" not in reply


def test_placeholder_answers_are_not_taken_as_a_plan(designed, script):
    """Seen in the second real runs: an impact analysis made of "..." and a TestAnalyst answer without text."""
    designed.goto(Phase.MAINTENANCE)
    dots = ImpactAnalysis(kind="new_requirement", summary="...", questions=["..."], message="...", changes=[
        ArtefactChange(artefact="requirements", ids=["REQ-..."], description="...")])
    script.add("MaintenanceAgent", dots)
    reply = designed.send("New requirement: swap chores")
    assert reply.startswith("⚠️ TICKET-1: the MaintenanceAgent gave no usable impact analysis")
    assert designed.apply_ticket().startswith("Nothing to apply: TICKET-1 has no impact analysis yet")
    assert designed.state.pending_ticket["analysis"]["changes"] == []          # a next message analyses it again


def test_diagram_ids_that_look_like_paths_are_normalised(designed, script):
    """Seen in the second real runs: ids like "design/classes.mmd" were written to design/design/classes.mmd.mmd."""
    r = design_result(action="update", message="Renamed.")
    for d in r.diagrams:
        d.id = f"design/{d.id}.mmd"
    script.add("DesignAgent", r)
    designed.send("Rename nothing, just rewrite the diagrams")
    assert not (designed.ws.root / "design/design").exists()
    assert sorted(d["id"] for d in designed.design_index()["diagrams"]) == ["classes", "components", "seq_add", "use_cases"]

def test_buttons_do_not_change_the_design_prompt(designed, script):
    # check, review and dismiss write to the chat, but must not reach the DesignAgent:
    # the prompt is the cache key that mock mode replays
    designed.run_design_check()
    script.add("DesignReviewer", DesignReview(message="One finding.", uncovered_requirements=[], findings=[
        Finding(severity="low", element="components", problem="Core is vague.", suggestion="Name it TodoService.")]))
    designed.review_design()
    designed.dismiss_finding(1)
    script.add("DesignAgent", design_result(action="answer", message="Because one class is enough."))
    designed.send("Why is there only one class?")
    history = script.calls("DesignAgent")[-1].split("## Recent conversation")[1].split("## Developer")[0]
    assert "user: go" in history and "DesignAgent: Design ready." in history
    for button_output in ("DesignCheck", "DesignReviewer", "Core is vague", "approved"):
        assert button_output not in history


def test_trace_links_match_whole_ids_and_names(designed, script):
    r = design_result(action="update")
    r.diagrams.append(Diagram(id="uc_export", kind="use_case", title="Export",
                              mermaid='flowchart LR\n    U((User)) --> UC10(["UC-10: Export list"])\n'))
    r.elements.append(DesignElement(id="UC-10", kind="use_case", name="Export list", realizes=["REQ-1"]))
    script.add("DesignAgent", r)
    designed.send("Add an export use case")
    assert "DIAG-uc_export" in designed.graph.downstream("UC-10")
    assert "DIAG-uc_export" not in designed.graph.downstream("UC-1")    # UC-1 is not part of UC-10


def test_design_check_for_the_ui_follows_edited_requirements(designed):
    assert designed.current_design_problems() == []
    designed.update_requirements(designed.ws.read("requirements.md")
                                 + "- **REQ-2** (functional, must): The system shall remove items.\n")
    assert designed.current_design_problems() == ["REQ-2 is not realized by any design element"]


def test_ticket_links_survive_a_design_change(designed, script):
    designed.goto(Phase.MAINTENANCE)
    script.add("MaintenanceAgent", ImpactAnalysis(
        kind="change_request", summary="Add remove.", questions=[], message="Ready.",
        changes=[ArtefactChange(artefact="design", ids=["CLS-TodoList"], description="Add remove(id)")]))
    designed.send("Let the user remove items")
    assert "CLS-TodoList" in designed.graph.downstream("TICKET-1")
    script.add("DesignAgent", design_result(action="update"))
    assert "design updated" in designed.apply_ticket()
    assert "CLS-TodoList" in designed.graph.downstream("TICKET-1")     # the design nodes were rebuilt in between


def test_check_summary_states_the_real_number_of_problems():
    text = _check_summary([f"problem {n}" for n in range(27)], corrected=False)
    assert "27 problem(s) remain" in text
    assert "and 7 more (not listed)" in text and "problem 20" not in text


# ---------------------------------------------------------------- P4 to P7, added 2026-12-10
@pytest.fixture
def tested(designed, script):
    """P5 with code and green tests, both generated with the one-click texts of the UI."""
    script.add("CoderAgent", CODE_RESULT)
    script.add("TesterAgent", TEST_RESULT)
    designed.goto(Phase.CODE)
    designed.send(QUICK[Phase.CODE][1])
    designed.goto(Phase.TEST)
    designed.send(QUICK[Phase.TEST][1])
    assert designed.state.test_report.ok
    return designed


BUGGY = CODE.replace("return len(self.items)", "return len(self.items) if self.items != [] else 0")


def test_generated_files_land_in_their_folder(designed, script):
    script.add("CoderAgent", CodeResult(files=[SourceFile(path="app/todo.py", content=CODE, implements=["REQ-1"])],
                                        run_command="python -m app.main", message="ok"))
    designed.goto(Phase.CODE)
    reply = designed.send("generate")
    assert designed.ws.files("src", "*.py") == ["src/app/__init__.py", "src/app/todo.py"]
    assert "Code check passed" in reply and "follows the class diagram" in reply
    script.add("TesterAgent", TestSuite(files=[TestFile(path="test_todo.py", content=TEST, verifies=["REQ-1"])],
                                        message="ok"))
    designed.goto(Phase.TEST)
    assert "1 passed" in designed.send("generate")
    assert designed.ws.files("tests", "*.py") == ["tests/test_todo.py"]


def test_code_check_sends_problems_back_once(designed, script):
    broken = CodeResult(files=[SourceFile(path="src/app/todo.py", content="class TodoList(:\n", implements=[])],
                        run_command="x", message="first")
    unlinked = CodeResult(files=[SourceFile(path="src/app/todo.py", implements=[],
                                            content=CODE.replace("# Implements: REQ-1, CLS-TodoList\n", ""))],
                          run_command="x", message="second")
    script.add("CoderAgent", broken, unlinked)
    designed.goto(Phase.CODE)
    reply = designed.send("generate")
    assert "src/app/todo.py, line 1" in script.calls("CoderAgent")[-1]        # the syntax error went back
    assert "1 problem(s) remain after one automatic correction" in reply
    assert "has no `# Implements:` comment" in reply


def test_code_follows_the_design_in_p4_but_drift_in_a_ticket_is_the_developers_choice(designed, script):
    extra = CodeResult(files=[SourceFile(path="src/app/todo.py", implements=[],
                                         content=CODE + "    def clear(self):\n        self.items = []\n")],
                       run_command="x", message="m")
    script.add("CoderAgent", extra, CODE_RESULT)
    designed.goto(Phase.CODE)
    reply = designed.send("generate")
    assert "TodoList: methods only in code: clear" in script.calls("CoderAgent")[-1]
    assert "Code check passed after one automatic correction" in reply

    designed.goto(Phase.MAINTENANCE)
    script.add("MaintenanceAgent", ImpactAnalysis(
        kind="change_request", summary="Add clear.", questions=[], message="ok",
        changes=[ArtefactChange(artefact="code", ids=["src/app/todo.py"], description="add clear()")]))
    designed.send("Add a clear command")
    script.add("CoderAgent", extra)
    reply = designed.apply_ticket()
    assert len(script.calls("CoderAgent")) == 3                               # no correction towards the design
    assert "TodoList: methods only in code: clear" in reply


def test_tester_sees_the_existing_tests(tested, script):
    script.add("TesterAgent", TEST_RESULT)
    tested.send("Add a test for an empty title")
    prompt = script.calls("TesterAgent")[-1]
    assert "## Current tests" in prompt and "def test_req_1_add_item" in prompt


def test_deployment_check_sends_problems_back_once_and_the_app_starts(tested, script):
    run_sh = DeployFile(path="deploy/run.sh", content="#!/bin/bash\ncd \"$(dirname \"$0\")/..\"\necho started\n")
    bad = DeployResult(files=[DeployFile(path="Dockerfile", content="FROM python:3.12\nCOPY requirements.txt .\n"
                                                                    "CMD python -m app.main\n"), run_sh],
                       how_to_run="docker", message="first")
    good = DeployResult(files=[DeployFile(path="deploy/Dockerfile", content="FROM python:3.12\nCOPY src/ /app/src/\n"
                                                                            "CMD python -m app.main\n"), run_sh],
                        how_to_run="docker", message="second")
    script.add("DeployerAgent", bad, good)
    tested.goto(Phase.DEPLOY)
    reply = tested.send(QUICK[Phase.DEPLOY][1])
    assert "COPY source 'requirements.txt' does not exist" in script.calls("DeployerAgent")[-1]
    assert "Deployment check passed after one automatic correction" in reply
    assert os.access(tested.ws.root / "deploy/run.sh", os.X_OK)
    assert "ran and exited with code 0" in tested.smoke_test() and tested.state.smoke["ok"]


def test_generated_project_gets_a_readme(tested, script):
    """D54: written by plain code from the artefacts, so it follows every step."""
    readme = tested.ws.read("README.md")
    assert "./deploy/run.sh" not in readme and "- From the source: `PYTHONPATH=src python -m app.main`" in readme
    assert "`PYTHONPATH=src python -m pytest -q tests`" in readme and "Last run in aise: 1 passed" in readme
    assert "Requirements verified: 1 of 1" in readme and "| REQ-1 | must | verified |" in readme
    script.add("DeployerAgent", DeployResult(
        files=[DeployFile(path="deploy/run.sh", content="#!/bin/bash\ncd \"$(dirname \"$0\")/..\"\necho started\n"),
               DeployFile(path="deploy/Dockerfile", content="FROM python:3.12\nCOPY src/ /app/src/\n"
                                                            "CMD python -m app.main\n")],
        how_to_run="Run `./deploy/run.sh`.", message="Ready."))
    tested.goto(Phase.DEPLOY)
    tested.send(QUICK[Phase.DEPLOY][1])
    readme = tested.ws.read("README.md")
    assert "- Without Docker: `./deploy/run.sh`" in readme and "docker build -f deploy/Dockerfile" in readme
    assert "Run `./deploy/run.sh`." in readme and "- `deploy/`: start script and Docker files" in readme
    assert "README.md" not in tested._artefacts()                               # not an artefact of a ticket


def test_injected_bug_is_caught_explained_and_fixed(tested, script):
    tested.edit_file("src/app/todo.py", BUGGY)
    assert tested.run_tests().startswith("✅")
    [bug] = tested.bug_candidates()
    reply = tested.inject_bug(0)
    assert "!=" in bug.before and "The tests catch it: test_req_1_add_item fail" in reply
    assert tested.inject_bug(0) == "A bug is already injected. Fix it or undo it first."

    script.add("TestAnalyst", FailureAnalysis(cause="Inverted comparison.", culprit="code", message="Restore it.",
                                              fix=[SourceFile(path="src/app/todo.py", content=BUGGY, implements=[])]))
    assert "Inverted comparison." in tested.analyse_failures()
    assert " in 0." not in script.calls("TestAnalyst")[-1]                   # stable prompt for mock replay
    assert "1 passed" in tested.apply_fix()
    assert tested.state.injected_bug is None



def test_the_analyst_gets_the_conftest_in_its_prompt_and_has_no_tool(tested, script):
    # Third real runs: with a read_file tool, DeepSeek called it until the turn limit, or answered with text that
    # was not the expected JSON. The analyst now gets everything in the prompt.
    assert tester.build_analyst().tools == []
    tested.edit_file("src/app/todo.py", BUGGY)
    tested.ws.write("tests/conftest.py", "import pytest\n\n\n@pytest.fixture\ndef shared_store(tmp_path):\n"
                                         "    return tmp_path\n")
    assert tested.run_tests().startswith("✅")
    tested.inject_bug(0)
    script.add("TestAnalyst", FailureAnalysis(cause="Inverted comparison.", culprit="code", message="Restore it.", fix=[]))
    assert "Inverted comparison." in tested.analyse_failures()
    assert "def shared_store" in script.calls("TestAnalyst")[-1]


def test_the_maintenance_agent_sees_all_code_and_the_matrix_and_has_no_tool(tested, script):
    # Third real runs: the MaintenanceAgent (tools plus a structured answer) gave an empty analysis twice. And no
    # agent saw the front end: the Bingo ticket rewrote app.js from scratch.
    assert maintenance.build_agent().tools == []
    tested.edit_file("src/app/static/app.js", "// Implements: REQ-1\nfunction addItem() {}\n")
    tested.goto(Phase.MAINTENANCE)
    script.add("MaintenanceAgent", ImpactAnalysis(kind="bug", summary="Items get lost.", questions=["Which?"],
                                                  message="Tell me more.", changes=[]))
    tested.send("Items get lost")
    prompt = script.calls("MaintenanceAgent")[-1]
    assert "function addItem()" in prompt and "class TodoList" in prompt
    assert "- REQ-1: design " in prompt and "test_req_1_add_item" in prompt and "src/app/static/app.js" in prompt


def test_a_phase_without_its_artefacts_cannot_be_approved(orch, script):
    script.add("RequirementsAgent", QUESTION, REQUIREMENTS)
    orch.send("I want a to-do app")
    reply = orch.approve()
    assert reply.startswith("⛔ Cannot approve") and "no requirements yet" in reply
    assert orch.state.phase == Phase.REQUIREMENTS and not orch.state.approved
    orch.send("CLI")
    assert orch.approve().startswith("✅") and orch.state.phase == Phase.DESIGN
    assert "no class diagram yet" in orch.approve()


def test_a_fix_that_breaks_the_tests_is_undone(tested, script):
    tested.edit_file("src/app/todo.py", BUGGY)
    tested.inject_bug(0)
    broken_conftest = SourceFile(path="tests/conftest.py", content="import missing_module\n", implements=[])
    script.add("TestAnalyst", FailureAnalysis(cause="placeholder", culprit="test", message="Fix the setup.",
                                              fix=[broken_conftest]))
    tested.analyse_failures()
    reply = tested.apply_fix()
    assert reply.startswith("⚠️ The proposed fix made the tests worse") and "so it was undone" in reply
    assert "No test ran: pytest could not start (pytest exit code 4)" in reply
    assert not (tested.ws.root / "tests/conftest.py").exists()
    assert tested.state.test_report.failed == 1 and tested.state.injected_bug     # back to the state before



def test_incomplete_requirements_are_asked_for_once(orch, script):
    """Seen in the second real runs: "full list below" with 1 requirement for 5 numbered answers."""
    three = RequirementsResult(questions=[], assumptions=[], message="Done.", requirements=[
        RequirementItem(id=f"REQ-{i}", text=f"The system shall do {i}.", kind="functional", priority="must")
        for i in (1, 2, 3)])
    script.add("RequirementsAgent", REQUIREMENTS, three)
    orch.send("1. Items have a title. 2) They can be deleted. 3. They are stored in a file.")
    assert "numbered points" in script.calls("RequirementsAgent")[-1]
    assert "REQ-3" in orch.ws.read("requirements.md")


def test_a_test_answer_without_tests_is_asked_for_once(designed, script):
    """Seen in the second real runs: the TesterAgent returned only a conftest.py."""
    script.add("CoderAgent", CODE_RESULT)
    designed.goto(Phase.CODE)
    designed.send(QUICK[Phase.CODE][1])
    only_conftest = TestSuite(files=[TestFile(path="tests/conftest.py", content="import pytest\n", verifies=[])],
                              message="Here are the tests.")
    script.add("TesterAgent", only_conftest, TEST_RESULT)
    designed.goto(Phase.TEST)
    assert "1 passed" in designed.send(QUICK[Phase.TEST][1])
    assert "no test function" in script.calls("TesterAgent")[-1]


def test_nothing_collected_is_not_sent_to_the_analyst(tested):
    tested.ws.write("tests/test_todo.py", "X = 1\n")
    tested.run_tests()
    assert tested.analyse_failures().startswith("No test was collected")      # no scripted TestAnalyst call

def test_bugs_and_mutants_only_go_into_green_tests(tested):
    tested.edit_file("src/app/todo.py", BUGGY)
    tested.ws.write("tests/test_todo.py", TEST.replace("== 1", "== 2"))
    reply = tested.inject_bug(0)
    assert reply.startswith("⚠️ Inject a bug only into green tests") and "0 passed, 1 failed" in reply
    assert tested.state.injected_bug is None and tested.ws.read("src/app/todo.py") == BUGGY
    tested.ws.write("tests/conftest.py", "import missing_module\n")
    reply = tested.mutation_check()
    assert reply.startswith("⚠️ The mutation check needs green tests first") and "No test ran" in reply
    assert not (tested.ws.root / "tests/mutation-report.md").exists()

def test_undo_bug_and_mutation_report(tested):
    tested.edit_file("src/app/todo.py", BUGGY)
    tested.inject_bug(0)
    assert "1 passed" in tested.undo_bug()
    assert tested.ws.read("src/app/todo.py") == BUGGY and tested.state.injected_bug is None
    summary = tested.mutation_check()
    assert "1 of 1 caught" in summary and "Not caught" not in summary
    assert "| yes | test_req_1_add_item |" in tested.ws.read("tests/mutation-report.md")
    assert tested.state.test_report.ok and tested.ws.read("src/app/todo.py") == BUGGY


def test_answers_to_ticket_questions_stay_in_the_same_ticket(designed, script):
    designed.goto(Phase.MAINTENANCE)
    ask = ImpactAnalysis(kind="change_request", summary="Unclear.", questions=["Per list or global?"], message="?",
                         changes=[])
    plan = ImpactAnalysis(kind="change_request", summary="Global limit.", questions=[], message="ok",
                          changes=[ArtefactChange(artefact="requirements", ids=["REQ-1"], description="limit")])
    script.add("MaintenanceAgent", ask, plan)
    assert "Answer the questions here" in designed.send("Limit the number of items")
    assert designed.send("Global, 100 items").startswith("TICKET-1: Global limit.")
    assert designed.state.ticket_count == 1
    assert "Limit the number of items\n\nDeveloper: Global, 100 items" in script.calls("MaintenanceAgent")[-1]
    assert "REQ-1" in designed.graph.downstream("TICKET-1")
    designed.discard_ticket()
    assert designed.state.pending_ticket is None and "Discarded" in designed.ws.read("tickets/TICKET-1.md")


def test_ticket_keeps_a_diff_and_shows_where_the_propagation_stopped(designed, script):
    designed.goto(Phase.MAINTENANCE)
    script.add("MaintenanceAgent", ImpactAnalysis(
        kind="new_requirement", summary="Remove items.", questions=[], message="ok",
        changes=[ArtefactChange(artefact="requirements", ids=["REQ-1"], description="add REQ-2")]))
    designed.send("New requirement: remove items")
    script.add("RequirementsAgent", RequirementsResult(questions=[], assumptions=[], message="Added.", requirements=[
        REQUIREMENTS.requirements[0],
        RequirementItem(id="REQ-2", text="The system shall remove items.", kind="functional", priority="must")]))
    reply = designed.apply_ticket()
    assert "REQ-2 is not realized by any design element" in reply           # the plan left out the design
    assert "**Files changed:** requirements.md" in reply
    assert "+- **REQ-2** (functional, must): The system shall remove items." in designed.ws.read("tickets/TICKET-1.diff")
    assert "TICKET-1" in designed.graph.upstream("REQ-2")        # the trace says where the new requirement came from


def test_ticket_is_applied_step_by_step_and_discarding_undoes_it(designed, script):
    """D53: one artefact per step, in the order of the phases; discarding undoes the steps already applied."""
    designed.goto(Phase.MAINTENANCE)
    plan = ImpactAnalysis(kind="new_requirement", summary="Remove items.", questions=[], message="ok", changes=[
        ArtefactChange(artefact="design", ids=["CLS-TodoList"], description="add remove()"),
        ArtefactChange(artefact="requirements", ids=["REQ-1"], description="add REQ-2")])
    added = RequirementsResult(questions=[], assumptions=[], message="Added.", requirements=[
        REQUIREMENTS.requirements[0],
        RequirementItem(id="REQ-2", text="The system shall remove items.", kind="functional", priority="must")])
    script.add("MaintenanceAgent", plan, plan)
    script.add("RequirementsAgent", added, added)
    script.add("DesignAgent", design_result(action="answer", message="Nothing to change."))
    requirements_before, chat_before = designed.ws.read("requirements.md"), len(designed.state.chat)

    designed.send("New requirement: remove items")
    assert designed.ticket_progress() == (["requirements", "design"], [])
    reply = designed.apply_ticket_step()
    assert reply.startswith("TICKET-1 step 1 of 2: requirements") and "Next: **design**" in reply
    assert "Files changed in this step: requirements.md" in reply
    assert "REQ-2" in designed.ws.read("requirements.md") and designed.state.pending_ticket
    assert designed.ticket_progress() == (["requirements", "design"], ["requirements"])
    assert "being applied step by step" in designed.send("Also sort them")      # no new analysis in between
    designed.discard_ticket()
    assert designed.ws.read("requirements.md") == requirements_before
    assert "REQ-2" not in designed.graph.nodes and designed.state.pending_ticket is None
    assert "Undone: requirements." in designed.ws.read("tickets/TICKET-1.md")
    assert len(designed.state.chat) > chat_before

    designed.send("New requirement: remove items")
    assert designed.apply_ticket_step().startswith("TICKET-2 step 1 of 2")
    reply = designed.apply_ticket_step()                                       # the last step closes the ticket
    assert reply.startswith("TICKET-2 propagated:") and "✔ requirements updated" in reply
    assert "⚠️ design NOT changed" in reply and "**Files changed:** requirements.md" in reply
    assert designed.state.pending_ticket is None and "TICKET-2" in designed.graph.upstream("REQ-2")
    assert not script.unexpected


def test_hand_edits_are_linked_and_logged(tested):
    tested.edit_file("src/app/extra.py", "# Implements: REQ-1\nclass Helper:\n    def run(self):\n        pass\n")
    assert "src/app/extra.py" in tested.graph.trace("REQ-1")
    assert tested.state.chat[-1].agent == HAND_EDIT and "src/app/extra.py" in tested.state.chat[-1].content
    assert tested.drift_report().only_in_code == ["Helper"]


def test_front_end_files_are_in_the_trace_and_the_size(tested):
    # The Bingo ticket fixed a bug in app.js, which the trace did not show: only `#` comments in .py were read.
    before = tested.stats()["source files"]
    tested.edit_file("src/app/static/app.js", "// Implements: REQ-1, CLS-TodoList\nfetch('/items');\n")
    tested.edit_file("src/app/static/index.html", "<!-- Implements: REQ-1 -->\n<ul id='items'></ul>\n")
    tested.edit_file("src/app/static/style.css", "/* Implements: REQ-1 - list without scrolling */\nul {}\n")
    trace = tested.graph.trace("REQ-1")
    assert {"src/app/static/app.js", "src/app/static/index.html", "src/app/static/style.css"} <= trace
    assert "src/app/static/app.js" in tested.graph.downstream("CLS-TodoList")
    assert tested.stats()["source files"] == before + 3


def test_budget_error_tells_the_developer_what_to_do(orch, monkeypatch):
    def boom(self, agent, prompt):
        raise RuntimeError("Error code: 403 - Workspace daily budget of $10.00 exceeded")
    monkeypatch.setattr(Orchestrator, "_run", boom)
    reply = orch.send("hello")
    assert "daily budget" in reply and "AISE_MOCK=1" in reply


def test_stats_count_artefacts_and_llm_calls(tested):
    tested.ws.write("llm_calls.jsonl", '{"seconds": 2.4, "input_tokens": 100, "output_tokens": 20}\n'
                                       '{"seconds": 1.2, "input_tokens": 50, "output_tokens": 5}\n'
                                       '{"seconds": 9.0, "input_tokens": 0, "output_tokens": 0, "error": "MaxTurnsExceeded"}\n')
    s = tested.stats()
    assert (s["requirements"], s["classes"], s["tests"], s["tests passing"]) == (1, 1, 1, 1)
    assert s["tests linked to a requirement"] == 1
    assert (s["LLM calls"], s["failed LLM calls"], s["LLM seconds"], s["tokens"]) == (3, 1, 13, 175)



def test_each_agent_run_has_its_own_client_and_an_empty_answer_is_asked_again(tmp_path, monkeypatch):
    """Seen in the real runs: a client reused in a second event loop failed with 'Event loop is closed', and
    DeepSeek once answered a detailed P1 message with an empty message and one invented requirement."""
    monkeypatch.setenv("OPENROUTER_API_KEY", "test-key")
    empty = RequirementsResult(questions=[], assumptions=[], message=" ", requirements=[
        RequirementItem(id="REQ-1", text="Kein KI-Check.", kind="functional", priority="must")])
    models, closed = [], []

    async def fake_runner(agent, prompt, max_turns):
        models.append(agent.model)
        return SimpleNamespace(final_output=empty if len(models) == 1 else REQUIREMENTS,
                               context_wrapper=SimpleNamespace(usage=Usage(requests=1, input_tokens=10, output_tokens=2)))

    async def fake_close(client):
        closed.append(client)

    monkeypatch.setattr("aise.orchestrator.Runner.run", fake_runner)
    monkeypatch.setattr("openai.AsyncOpenAI.close", fake_close)
    settings = Settings(api_key="test-key", base_url="http://localhost", model="m", mock=False, autocommit=False,
                        showcases_dir=tmp_path, cache_dir=tmp_path / ".cache")
    live = Orchestrator("todo", settings)
    live.send("A to-do app for the command line, with these five details ...")
    assert "The system shall add items." in live.ws.read("requirements.md") and "Kein" not in live.ws.read("requirements.md")
    assert len(models) == 2 and models[0] is not models[1] and len(closed) == 2
    [call] = [json.loads(line) for line in live.ws.read("llm_calls.jsonl").splitlines()]
    assert (call["requests"], call["input_tokens"], call["output_tokens"]) == (2, 20, 4)

def test_real_run_is_logged_retried_once_and_replayed_in_mock_mode(tmp_path, monkeypatch):
    monkeypatch.setenv("OPENROUTER_API_KEY", "test-key")
    calls = []

    async def fake_runner(agent, prompt, max_turns):
        calls.append(prompt)
        if len(calls) == 1:
            raise ModelBehaviorError("Invalid JSON")
        return SimpleNamespace(final_output=QUESTION,
                               context_wrapper=SimpleNamespace(usage=Usage(requests=1, input_tokens=50, output_tokens=7)))

    monkeypatch.setattr("aise.orchestrator.Runner.run", fake_runner)
    settings = Settings(api_key="test-key", base_url="http://localhost", model="m", mock=False, autocommit=False,
                        showcases_dir=tmp_path, cache_dir=tmp_path / ".cache")
    live = Orchestrator("todo", settings)
    assert "CLI or web?" in live.send("I want a to-do app")
    assert len(calls) == 2
    failed, call = [json.loads(line) for line in live.ws.read("llm_calls.jsonl").splitlines()]
    assert (failed["agent"], failed["error"]) == ("RequirementsAgent", "ModelBehaviorError")   # failed calls count
    assert (call["agent"], call["input_tokens"], call["output_tokens"]) == ("RequirementsAgent", 50, 7)
    assert "error" not in call and len(list((tmp_path / ".cache" / "failed").glob("RequirementsAgent-*.json"))) == 1

    replay = Orchestrator("again", dataclasses.replace(settings, mock=True))
    assert "CLI or web?" in replay.send("I want a to-do app") and len(calls) == 2
    assert "replays only recorded steps" in replay.send("something that was never recorded")


def test_every_functional_must_requirement_needs_a_test(tested):
    """D49: before, a must requirement without a test was only listed after the run."""
    reqs = tested.ws.read("requirements.md")
    assert not tested._test_proposal_problems(TEST_RESULT)
    tested.update_requirements(reqs + "- **REQ-2** (functional, must): The system shall delete items.\n"
                               "- **REQ-3** (functional, should): The system shall sort items.\n"
                               "- **REQ-4** (non_functional, must): The code shall use the standard library only.\n")
    assert tested._test_proposal_problems(TEST_RESULT) == [
        "1 functional must requirement(s) have no test named test_req_<n>_<what>: REQ-2. Add at least one test for each"]
    with_test = TEST + "\n\ndef test_req_2_delete_item():\n    assert True\n"
    suite = TestSuite(files=[TestFile(path="tests/test_todo.py", content=with_test, verifies=["REQ-1", "REQ-2"])],
                      message="Tests ready.")
    assert not tested._test_proposal_problems(suite)
def test_later_phases_go_out_of_date_when_an_earlier_artefact_changes(designed, script):
    """D48: before, an approval stayed forever, also after the requirements or the design changed."""
    designed.approve()                                  # P2
    designed.approve()                                  # P3
    assert designed.stale_phases() == [] and designed.stats()["phases out of date"] == 0
    designed.update_requirements(designed.ws.read("requirements.md").replace("add items", "add items with a title"))
    assert designed.stale_phases() == [Phase.DESIGN, Phase.REFINEMENT]

    designed.goto(Phase.DESIGN)
    script.add("DesignAgent", design_result(action="update", message="Titles added."))
    designed.send("Items have a title now; update the design.")
    assert designed.stale_phases() == []                # generated again from the new requirements

    script.add("CoderAgent", CODE_RESULT)
    designed.goto(Phase.CODE)
    designed.send(QUICK[Phase.CODE][1])
    designed.approve()
    designed.edit_file("design/classes.mmd", designed.ws.read("design/classes.mmd") + "    class Extra\n")
    assert designed.stale_phases() == [Phase.CODE]      # a hand edit of the design
    designed.goto(Phase.CODE)
    designed.approve()                                  # still fits: approved again
    assert designed.stale_phases() == []
def test_a_green_test_does_not_verify_a_requirement_with_a_declared_gap(tested, script):
    """D47: seen in a real run: the requirements asked for a browser app, the code was Python with a JSON file, and
    all tests passed, so the trace showed the requirement as covered."""
    assert "Requirements verified: 1 of 1" in tested.run_tests() and tested.stats()["requirements verified"] == 1

    from aise.agents.platform import Gap
    script.add("CoderAgent", CODE_RESULT.model_copy(update={"deviations": [
        Gap(requirement="REQ-1", reason="localStorage in a browser is not possible; items go to a JSON file")]}))
    tested.goto(Phase.CODE)
    reply = tested.send(QUICK[Phase.CODE][1])
    assert "Not implemented as written" in reply and "REQ-1: localStorage" in reply
    assert tested.run_tests().endswith("Requirements verified: 0 of 1 (1 not met)")

    script.add("CoderAgent", CODE_RESULT.model_copy(update={"resolved": ["REQ-1"]}))
    tested.send(QUICK[Phase.CODE][1])
    script.add("TesterAgent", TEST_RESULT.model_copy(update={"gaps": [Gap(requirement="REQ-1", reason="no browser")]}))
    tested.goto(Phase.TEST)
    assert "1 partly tested" in tested.send(QUICK[Phase.TEST][1])
    assert tested.verification() == {"REQ-1": "partly tested"} and tested.stats()["requirements verified"] == 0


def test_every_planning_agent_is_told_the_target_platform():
    from aise.agents import coder, deployer, design, requirements
    from aise.agents.platform import PLATFORM
    for module, attr in ((requirements, "INSTRUCTIONS"), (design, "INSTRUCTIONS"), (coder, "INSTRUCTIONS"),
                         (tester, "TEST_INSTRUCTIONS"), (deployer, "INSTRUCTIONS")):
        assert getattr(module, attr).endswith(PLATFORM)
    assert "iPhone app" in requirements.INSTRUCTIONS
def _reqs(*items):
    return RequirementsResult(questions=[], assumptions=[], message="Done.", requirements=[
        RequirementItem(id=f"REQ-{i}", text=t, kind="functional", priority="must") for i, t in items])


def test_an_update_cannot_drop_requirements_nobody_named(orch, script):
    """Seen in a real ticket: the RequirementsAgent returned only the changed REQ-1, and 30 of 31 requirements
    were gone from requirements.md (D45)."""
    script.add("RequirementsAgent", _reqs((1, "Add items."), (2, "Delete items."), (3, "Store items.")))
    orch.send("1. Add items. 2. Delete items. 3. Store items.")
    script.add("RequirementsAgent", _reqs((2, "Delete items after a confirmation.")))
    reply = orch.send("Change REQ-2: deleting needs a confirmation.")
    text = orch.ws.read("requirements.md")
    assert "Add items." in text and "Store items." in text and "after a confirmation" in text
    assert text.count("REQ-2") == 1 and "were kept: REQ-1, REQ-3" in reply
    assert orch._requirements_problems(_reqs((2, "x")), "Change REQ-2") == [
        "2 requirement(s) of the current list are missing: REQ-1, REQ-3. Return the complete list with every "
        "current requirement; remove one only when the developer names its id"]

    script.add("RequirementsAgent", _reqs((1, "Add items."), (2, "Delete items after a confirmation.")))
    reply = orch.send("Remove REQ-3, we keep everything in memory.")
    assert "REQ-3" not in orch.ws.read("requirements.md") and "were kept" not in reply
    assert "REQ-3" not in orch.graph.nodes


def test_a_declared_gap_stays_until_the_agent_says_it_is_resolved(tested, script):
    """D50: before, every answer replaced the list, so a gap was gone after the next small change and the
    requirement counted as verified."""
    from aise.agents.platform import Gap
    gap = [Gap(requirement="REQ-1", reason="no browser here")]
    for phase, agent, result, field in ((Phase.CODE, "CoderAgent", CODE_RESULT, "deviations"),
                                        (Phase.TEST, "TesterAgent", TEST_RESULT, "gaps")):
        tested.goto(phase)
        script.add(agent, result.model_copy(update={field: gap}))
        tested.send(QUICK[phase][1])
        assert "Declared gaps" not in script.prompts[-1][1]        # no gaps, same prompt as in recorded runs
        script.add(agent, result)
        reply = tested.send("Rename a variable.")
        assert "## Declared gaps\n- REQ-1: no browser here" in script.prompts[-1][1]      # the agent knows about it
        assert "REQ-1: no browser here" in reply and "verified: 0 of 1" in tested.run_tests()
        script.add(agent, result.model_copy(update={"resolved": ["REQ-1"]}))
        assert "no browser here" not in tested.send("REQ-1 works now.").split("Files")[-1]
        assert "verified: 1 of 1" in tested.run_tests()


def test_generated_tests_go_out_of_date_with_the_code(tested, script):
    """D48 and D47 both changed the end of the test step: the tests are current after generating them, and out of
    date after a hand edit of the code."""
    script.add("TesterAgent", TEST_RESULT)
    tested.send(QUICK[Phase.TEST][1])
    tested.approve()
    assert tested.stale_phases() == []
    tested.edit_file("src/app/todo.py", tested.ws.read("src/app/todo.py") + "# edited\n")
    assert Phase.TEST in tested.stale_phases()
    script.add("TesterAgent", TEST_RESULT)
    tested.goto(Phase.TEST)
    tested.send(QUICK[Phase.TEST][1])
    assert Phase.TEST not in tested.stale_phases()


def test_an_answer_carries_the_llm_runs_behind_it(orch):
    """D51: the UI shows the steps behind an answer, so each answer keeps the runs logged since the last message."""
    orch._say("user", "Write the requirements.")
    orch._log_call("RequirementsAgent", time.monotonic(), None, submissions=2)
    orch._replayed("DesignAgent")
    orch._say("assistant", "Done.", "RequirementsAgent")
    steps = orch.state.chat[-1].steps
    assert [s["agent"] for s in steps] == ["RequirementsAgent", "DesignAgent"]
    assert steps[0]["submissions"] == 2 and steps[1]["replayed"]
    orch._say("assistant", "✅ approved.", "Orchestrator")
    assert orch.state.chat[-1].steps == []


def test_edge_cases_of_the_checks_d45_d47_d48_d49(tested, script):
    """Found in review: a ticket's impact analysis named every id, so D45 let requirements vanish; an answer without
    files made a stale phase current (D48); a declared gap still counted as a missing test (D49); a skipped test
    counted as failing (D47)."""
    from aise.agents.platform import Gap
    from aise.tools.testing import TestCase
    reqs = tested.ws.read("requirements.md") + "- **REQ-2** (functional, must): The system shall delete items.\n"
    tested.update_requirements(reqs)
    # D45: the impact analysis lists REQ-2 under code, but the developer's ticket text names no id
    from aise.agents.requirements import RequirementItem, RequirementsResult
    answer = RequirementsResult(questions=[], assumptions=[], message="Renamed.", requirements=[
        RequirementItem(id="REQ-1", text="The system shall add items.", kind="functional", priority="must")])
    analysis = "Apply ticket TICKET-1: rename items\n\nImpact analysis:\n- code ['REQ-1', 'REQ-2']: rename"
    assert not tested._requirements_problems(answer, analysis, analysis)            # the old behaviour
    assert "missing: REQ-2" in tested._requirements_problems(answer, analysis, "rename items")[-1]

    # D48: an answer without files leaves a stale phase stale
    tested.goto(Phase.CODE)
    tested.approve()
    tested.edit_file("design/classes.mmd", tested.ws.read("design/classes.mmd") + "    class Extra\n")
    assert Phase.CODE in tested.stale_phases()
    question = CODE_RESULT.model_copy(update={"files": [], "message": "Which name?"})
    script.add("CoderAgent", question)
    script.add("CoderAgent", question)                  # the drift to the new class asks once more
    tested.goto(Phase.CODE)
    tested.send("Rename the class.")
    assert Phase.CODE in tested.stale_phases()

    # D49: a declared gap is not a missing test
    suite = TEST_RESULT.model_copy(update={"gaps": [Gap(requirement="REQ-2", reason="browser only")]})
    assert not any("must requirement" in p for p in tested._test_proposal_problems(suite))
    assert any("REQ-2" in p for p in tested._test_proposal_problems(TEST_RESULT))

    # D47: a skipped test is no evidence either way
    report = tested.state.test_report
    tested.state.test_report = report.model_copy(update={"cases": [
        TestCase(file="tests/test_todo.py", name="test_req_2_delete_item", outcome="skipped"), *report.cases]})
    assert tested.verification()["REQ-2"] == "no test"
