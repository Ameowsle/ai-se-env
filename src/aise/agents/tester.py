"""P5: tests derived from requirements and sequence diagrams, plus failure analysis."""
from __future__ import annotations

from typing import Literal

from agents import Agent
from pydantic import BaseModel, Field

from ..llm import get_model
from .coder import SourceFile
from .platform import PLATFORM, Gap


class TestFile(BaseModel):
    __test__ = False
    path: str = Field(description="tests/test_<topic>.py")
    content: str
    verifies: list[str] = Field(description="REQ IDs verified by this file")


class TestSuite(BaseModel):
    __test__ = False
    files: list[TestFile]
    gaps: list[Gap] = Field(default_factory=list, description="Requirements you could not test, or only partly, "
                            "each with the reason; empty if every requirement is tested")
    resolved: list[str] = Field(default_factory=list, description="Ids from 'Declared gaps' that these tests now "
                                "cover completely")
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
- If a requirement cannot be tested here, or only partly (behaviour in a browser, real timing, a real network),
  declare it in `gaps` with the reason. Such a requirement does not count as verified, even if a test passes.
  "Declared gaps" lists earlier ones; they stay until you name their id in `resolved`, which you do only when the
  tests now cover the requirement completely.
""" + PLATFORM

ANALYSIS_INSTRUCTIONS = """You are the TestAnalyst. You get failing pytest output, the code, the failing test
files and the conftest files: everything you need, so answer right away. Find the root cause and decide whether the
code, the test or the requirement is wrong. Several failures often share one cause, e.g. a missing fixture.
Propose a minimal fix: for every file you change, its complete new content (the whole file, never an excerpt or a
placeholder). Explain it in two sentences for the developer. The fix is applied only if the tests get better.
"""


def build_agent() -> Agent:
    return Agent(name="TesterAgent", instructions=TEST_INSTRUCTIONS, model=get_model(), output_type=TestSuite)


def build_analyst() -> Agent:
    # No read tool: with a tool and a structured answer, DeepSeek kept calling the tool until the turn limit or
    # answered with text that was not the expected JSON (third real runs, D37). The prompt carries the files instead.
    # The orchestrator adds the submit tool `submit_analysis`, which runs the tests with the proposed fix (D40).
    return Agent(name="TestAnalyst", instructions=ANALYSIS_INSTRUCTIONS, model=get_model(), output_type=FailureAnalysis)
