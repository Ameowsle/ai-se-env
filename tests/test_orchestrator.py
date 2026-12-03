"""End-to-end flow of the orchestrator with fake agent outputs (no LLM calls)."""
import pytest

from aise.agents.coder import CodeResult, SourceFile
from aise.agents.design import DesignElement, DesignResult, Diagram
from aise.agents.requirements import RequirementItem, RequirementsResult
from aise.agents.tester import TestFile, TestSuite
from aise.config import Settings
from aise.orchestrator import Orchestrator, Phase

CLASSES = "classDiagram\n    class TodoList {\n        +add(title)\n        +count()\n    }\n"
CODE = ("# Implements: REQ-1, CLS-TodoList\nclass TodoList:\n    def __init__(self):\n        self.items = []\n"
        "    def add(self, title):\n        self.items.append(title)\n    def count(self):\n        return len(self.items)\n")
TEST = ("from app.todo import TodoList\n\ndef test_req_1_add_item():\n    t = TodoList()\n    t.add('milk')\n"
        "    assert t.count() == 1\n")


def fake_outputs(asked: list[bool]):
    def run(self, agent, prompt):
        if agent.name == "RequirementsAgent":
            if not asked[0]:
                asked[0] = True
                return RequirementsResult(questions=["CLI or web?"], requirements=[], assumptions=[], message="Need info.")
            return RequirementsResult(questions=[], assumptions=[], message="Done.", requirements=[
                RequirementItem(id="REQ-1", text="The system shall add items.", kind="functional", priority="must")])
        if agent.name == "DesignAgent":
            return DesignResult(diagrams=[Diagram(id="classes", kind="class", title="Classes", mermaid=CLASSES)],
                                elements=[DesignElement(id="CLS-TodoList", kind="class", name="TodoList", realizes=["REQ-1"])],
                                rationale="- one class", message="Design ready.")
        if agent.name == "CoderAgent":
            return CodeResult(files=[SourceFile(path="src/app/todo.py", content=CODE, implements=["REQ-1"])],
                              run_command="python -m app.main", message="Code ready.")
        if agent.name == "TesterAgent":
            return TestSuite(files=[TestFile(path="tests/test_todo.py", content=TEST, verifies=["REQ-1"])],
                             message="Tests ready.")
        raise AssertionError(agent.name)
    return run


@pytest.fixture
def orch(tmp_path, monkeypatch):
    monkeypatch.setenv("OPENROUTER_API_KEY", "test-key")
    monkeypatch.setattr(Orchestrator, "_run", fake_outputs([False]))
    settings = Settings(api_key="test-key", base_url="http://localhost", model="m", mock=False,
                        autocommit=False, showcases_dir=tmp_path, cache_dir=tmp_path / ".cache")
    return Orchestrator("todo", settings)


def test_full_flow_with_traceability_and_drift(orch):
    # P1: asks first, then writes requirements
    assert "CLI or web?" in orch.send("I want a to-do app")
    assert orch.ws.read("requirements.md") == ""
    orch.send("CLI")
    assert "REQ-1" in orch.ws.read("requirements.md")
    orch.approve()
    assert orch.state.phase == Phase.DESIGN

    # P2: diagrams on disk, requirement linked to class
    orch.send("go")
    assert "classDiagram" in orch.ws.read("design/classes.mmd")
    assert "CLS-TodoList" in orch.graph.trace("REQ-1")

    # P4 + P5: code and tests linked, tests really run
    orch.goto(Phase.CODE)
    orch.send("generate")
    orch.goto(Phase.TEST)
    reply = orch.send("generate")
    assert "1 passed" in reply
    assert {"src/app/todo.py", "tests/test_todo.py::test_req_1_add_item"} <= orch.graph.trace("REQ-1")

    # P7: a hand edit is detected as drift
    assert "in sync" in orch.check_drift()
    orch.ws.write("src/app/todo.py", CODE + "    def clear(self):\n        self.items = []\n")
    assert "clear" in orch.check_drift()


def test_errors_are_reported_not_raised(orch, monkeypatch):
    def boom(self, agent, prompt):
        raise RuntimeError("budget exhausted")
    monkeypatch.setattr(Orchestrator, "_run", boom)
    assert "budget exhausted" in orch.send("hello")
