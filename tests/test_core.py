"""Offline tests for trace graph, workspace and drift detection."""
import pytest

from aise.tools.drift import classes_from_mermaid, classes_from_python, detect_drift
from aise.tools.workspace import Workspace, parse_requirements, render_requirements
from aise.trace.graph import TraceGraph

CLASS_DIAGRAM = """classDiagram
    class TodoList {
        +list items
        +add(title) Item
        +remove(item_id)
    }
    class Item {
        +str title
    }
    Item : +mark_done()
    TodoList "1" --> "*" Item : contains
"""


def test_trace_follows_direction_and_ignores_siblings():
    g = TraceGraph()
    for i, k in [("REQ-1", "requirement"), ("REQ-2", "requirement"), ("CLS-TodoList", "class"),
                 ("CLS-Item", "class"), ("DIAG-classes", "diagram"), ("src/app/todo.py", "file"),
                 ("tests/t.py::test_req_1_add", "test")]:
        g.add(i, k)
    g.link("REQ-1", "CLS-TodoList", "realized_by")
    g.link("REQ-2", "CLS-Item", "realized_by")
    g.link("CLS-TodoList", "DIAG-classes", "shown_in")
    g.link("CLS-Item", "DIAG-classes", "shown_in")
    g.link("CLS-TodoList", "src/app/todo.py", "implemented_in")
    g.link("REQ-1", "tests/t.py::test_req_1_add", "verified_by")

    assert g.trace("REQ-1") == {"CLS-TodoList", "DIAG-classes", "src/app/todo.py", "tests/t.py::test_req_1_add"}
    assert g.trace("src/app/todo.py") == {"CLS-TodoList", "REQ-1"}        # back from code to its requirement
    # for maintenance: a file also leads to the tests of its requirement, but not to the other requirement
    assert g.impact("src/app/todo.py") == {"REQ-1", "CLS-TodoList", "DIAG-classes", "tests/t.py::test_req_1_add"}
    # REQ-2 shares a diagram with REQ-1, but that does not give it a test
    assert g.uncovered("requirement", "test") == ["REQ-2"]
    assert g.uncovered("requirement", "use_case", "class") == []
    g.remove_kind("test")
    assert g.uncovered("requirement", "test") == ["REQ-1", "REQ-2"]


def test_trace_roundtrip(tmp_path):
    g = TraceGraph()
    g.add("REQ-1", "requirement", "add items")
    g.save(tmp_path / "trace.json")
    assert TraceGraph.load(tmp_path / "trace.json") == g


def test_requirements_markdown_roundtrip():
    reqs = [{"id": "REQ-1", "kind": "functional", "priority": "must", "text": "The system shall add items."}]
    assert parse_requirements(render_requirements(reqs)) == reqs


def test_workspace_rejects_paths_outside(tmp_path):
    ws = Workspace(tmp_path / "todo")
    with pytest.raises(ValueError):
        ws.write("../evil.txt", "x")


def test_mermaid_class_parsing():
    assert classes_from_mermaid(CLASS_DIAGRAM) == {"TodoList": {"add", "remove"}, "Item": {"mark_done"}}


def test_drift_detects_hand_edits(tmp_path):
    (tmp_path / "todo.py").write_text(
        "class TodoList:\n    def add(self, title): ...\n    def remove(self, i): ...\n    def clear(self): ...\n"
        "class Item:\n    def mark_done(self): ...\n    def __repr__(self): ...\n"
    )
    assert classes_from_python(tmp_path)["Item"] == {"mark_done"}
    report = detect_drift(CLASS_DIAGRAM, tmp_path)
    assert not report.in_sync
    assert report.methods_only_in_code == {"TodoList": ["clear"]}
    assert report.only_in_design == [] and report.only_in_code == []
