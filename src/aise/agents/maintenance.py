"""P7: ticket-based maintenance. Analyses the impact of a ticket across all artefacts."""
from __future__ import annotations

from typing import Literal

from agents import Agent, function_tool
from pydantic import BaseModel, Field

from ..llm import get_model
from ..tools.workspace import Workspace

Artefact = Literal["requirements", "design", "code", "tests", "deployment"]


class ArtefactChange(BaseModel):
    artefact: Artefact
    ids: list[str] = Field(description="Affected REQ / UC / CLS IDs or file paths")
    description: str = Field(description="What has to change in this artefact")


class ImpactAnalysis(BaseModel):
    kind: Literal["bug", "change_request", "new_requirement"]
    summary: str
    changes: list[ArtefactChange] = Field(description="Ordered from requirements to deployment")
    questions: list[str] = Field(description="Questions for the developer before changing anything")
    message: str


INSTRUCTIONS = """You are the MaintenanceAgent. You receive a ticket (bug report, change request or new
requirement) for an existing project. Use the trace tool to see which artefacts are linked to an ID and
read_file to inspect them. Return which artefacts must change, in order requirements → design → code →
tests → deployment, so that all artefacts stay aligned. A bug in the code may need no requirement change,
but always needs a test that reproduces it. Ask questions if the ticket is unclear; the developer's answers
are appended to the ticket as lines starting with "Developer:". Use the exact IDs from the trace (REQ-n, UC-n,
CLS-Name, file paths).
"""


def build_agent(ws: Workspace, trace_lookup) -> Agent:
    @function_tool
    def read_file(path: str) -> str:
        """Read a project file, e.g. requirements.md, design/classes.mmd, src/app/main.py."""
        return ws.read(path) or f"(file not found: {path})"

    @function_tool
    def trace(id: str) -> str:
        """List all artefacts linked to an ID (REQ-1, CLS-TodoList, src/app/x.py, test name),
        including the tests of the requirements it belongs to."""
        return ", ".join(sorted(trace_lookup(id))) or "(no links)"

    return Agent(name="MaintenanceAgent", instructions=INSTRUCTIONS, model=get_model(),
                 output_type=ImpactAnalysis, tools=[read_file, trace])
