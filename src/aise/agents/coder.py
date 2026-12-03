"""P4: code generated from the approved design, not from the original description."""
from __future__ import annotations

from agents import Agent
from pydantic import BaseModel, Field

from ..llm import get_model


class SourceFile(BaseModel):
    path: str = Field(description="Relative to the project root, e.g. src/app/todo_list.py")
    content: str
    implements: list[str] = Field(description="REQ and CLS IDs implemented in this file")


class CodeResult(BaseModel):
    files: list[SourceFile]
    run_command: str = Field(description="How to start the app from the project root")
    message: str


INSTRUCTIONS = """You are the CoderAgent. You implement Python code strictly from the approved design.

Rules:
- Every class of the class diagram becomes a Python class with exactly that name and those public methods.
- Calls between objects follow the sequence diagrams.
- Put code in src/app/ (package with __init__.py). Entry point: src/app/main.py.
- Start each file with a comment `# Implements: REQ-1, CLS-TodoList` listing what it implements.
- Prefer the standard library. Keep it small and readable.
- When you get a change, return the complete content of every file you modify (unchanged files may be omitted).
"""


def build_agent() -> Agent:
    return Agent(name="CoderAgent", instructions=INSTRUCTIONS, model=get_model(), output_type=CodeResult)
