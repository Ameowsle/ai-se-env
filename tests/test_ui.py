"""Smoke tests of the Streamlit UI with prepared project state (no LLM calls, no browser)."""
from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

from aise.config import get_settings
from aise.orchestrator import Orchestrator, Phase

APP = str(Path(__file__).resolve().parents[1] / "src" / "aise" / "ui" / "app.py")


@pytest.fixture
def project(tmp_path, monkeypatch):
    monkeypatch.setenv("AISE_SHOWCASES_DIR", str(tmp_path))
    monkeypatch.setenv("OPENROUTER_API_KEY", "test-key")
    monkeypatch.setenv("AISE_MOCK", "0")
    return Orchestrator("demo", get_settings())


def test_empty_project_starts_in_p1(project):
    at = AppTest.from_file(APP, default_timeout=30).run()
    assert not at.exception
    assert "Approve P1 Requirements" in [b.label for b in at.button]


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
