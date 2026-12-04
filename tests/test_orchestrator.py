"""Flows of the orchestrator with scripted agent outputs (no LLM calls)."""
from collections import defaultdict

import pytest

from aise.agents.coder import CodeResult, SourceFile
from aise.agents.design import DesignElement, DesignResult, Diagram
from aise.agents.maintenance import ArtefactChange, ImpactAnalysis
from aise.agents.requirements import RequirementItem, RequirementsResult
from aise.agents.reviewer import DesignReview, Finding
from aise.agents.tester import TestFile, TestSuite
from aise.config import Settings
from aise.orchestrator import Orchestrator, Phase, _check_summary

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
