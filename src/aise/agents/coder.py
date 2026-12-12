"""P4: code generated from the approved design, not from the original description."""
from __future__ import annotations

from agents import Agent
from pydantic import BaseModel, Field

from ..llm import get_model
from .platform import PLATFORM, Gap


class SourceFile(BaseModel):
    path: str = Field(description="Relative to the project root, e.g. src/app/todo_list.py")
    content: str
    implements: list[str] = Field(description="REQ and CLS IDs implemented in this file")


class CodeResult(BaseModel):
    files: list[SourceFile]
    run_command: str = Field(description="How to start the app from the project root")
    deviations: list[Gap] = Field(default_factory=list, description="Requirements you could not implement as "
                                  "written, each with the reason; empty if every requirement is implemented")
    resolved: list[str] = Field(default_factory=list, description="Ids from 'Declared gaps' that this answer now "
                                "implements as written")
    message: str


INSTRUCTIONS = """You are the CoderAgent. You implement Python code strictly from the approved design.

Rules (checked automatically after you answer):
- Every class of the class diagram becomes a Python class with exactly that name and those public methods.
  Helper methods that are not in the diagram start with an underscore. Do not add public classes or methods
  that the diagram does not have (exception classes are fine).
- Calls between objects follow the sequence diagrams.
- Put code in src/app/ (package with __init__.py). Entry point: src/app/main.py.
- Start each file with a comment `# Implements: REQ-1, CLS-TodoList` listing what it implements.
- Every file must be valid Python.
- Prefer the standard library. Keep it small and readable. Do not write tests; the TesterAgent does that.
- When you get a change, return the complete content of every file you modify (unchanged files may be omitted).
- If a requirement cannot be implemented as written (another platform, a contradiction with the design), implement
  the closest form and declare it in `deviations` with the reason. A requirement listed there does not count as met;
  never hide a deviation in a comment. "Declared gaps" lists earlier deviations; they stay until you name their id
  in `resolved`, which you do only when the requirement is now implemented as written.
""" + PLATFORM


def build_agent() -> Agent:
    return Agent(name="CoderAgent", instructions=INSTRUCTIONS, model=get_model(), output_type=CodeResult)
