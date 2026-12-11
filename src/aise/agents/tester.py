"""P5: tests derived from requirements and sequence diagrams, plus failure analysis."""
from __future__ import annotations

from typing import Literal

from agents import Agent, function_tool
from pydantic import BaseModel, Field

from ..llm import get_model
from ..tools.workspace import Workspace
from .coder import SourceFile


class TestFile(BaseModel):
    __test__ = False
    path: str = Field(description="tests/test_<topic>.py")
    content: str
    verifies: list[str] = Field(description="REQ IDs verified by this file")


class TestSuite(BaseModel):
    __test__ = False
    files: list[TestFile]
    message: str


class FailureAnalysis(BaseModel):
    cause: str = Field(description="Why the test fails, in plain words")
    culprit: Literal["code", "test", "requirement"]
    fix: list[SourceFile] = Field(description="Complete new content of the files to change")
    message: str


TEST_INSTRUCTIONS = """You are the TesterAgent. You write pytest tests derived from the REQUIREMENTS and the
SEQUENCE DIAGRAMS, not from the code alone.
- At least one test per functional requirement. Name tests test_req_<n>_<what>, e.g. test_req_3_delete_item.
- Add a docstring with the requirement text.
- Tests import from the package `app` (src is on PYTHONPATH), from the module where each class is defined.
  Use tmp_path for files. Tests need no network and no running server: test the classes behind a server directly.
- Test behaviour that a wrong implementation would break (edge cases, invalid input, exact results).
- Files go to tests/test_<topic>.py. When tests exist already ("Current tests"), keep their names and return the
  complete content of every test file you change; files you leave out stay as they are.
"""

ANALYSIS_INSTRUCTIONS = """You are the TestAnalyst. You get failing pytest output, the code and the failing test
files. Read other files with the read_file tool if you need them. Find the root cause and decide whether the code,
the test or the requirement is wrong. Several failures often share one cause, e.g. a missing fixture.
Propose a minimal fix: for every file you change, its complete new content (the whole file, never an excerpt or a
placeholder). Explain it in two sentences for the developer. The fix is applied only if the tests get better.
"""


def build_agent() -> Agent:
    return Agent(name="TesterAgent", instructions=TEST_INSTRUCTIONS, model=get_model(), output_type=TestSuite)


def build_analyst(ws: Workspace) -> Agent:
    @function_tool
    def read_file(path: str) -> str:
        """Read a file of the project, e.g. src/app/todo_list.py or tests/test_todo.py."""
        return ws.read(path) or f"(file not found: {path})"

    return Agent(name="TestAnalyst", instructions=ANALYSIS_INSTRUCTIONS, model=get_model(),
                 output_type=FailureAnalysis, tools=[read_file])
