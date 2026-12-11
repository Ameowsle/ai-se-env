"""P7: ticket-based maintenance. Analyses the impact of a ticket across all artefacts."""
from __future__ import annotations

from typing import Literal

from agents import Agent
from pydantic import BaseModel, Field

from ..llm import get_model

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
requirement) for an existing project, with its requirements, design, design elements, code and test names.
Return which artefacts must change, in order requirements → design → code →
tests → deployment, so that all artefacts stay aligned. A bug in the code may need no requirement change,
but always needs a test that reproduces it. Ask questions if the ticket is unclear; the developer's answers
are appended to the ticket as lines starting with "Developer:". Use the exact IDs you are given (REQ-n, UC-n,
CLS-Name, file paths). Unless you ask questions, never return an empty list of changes: every ticket changes
at least the tests.
"""


def build_agent() -> Agent:
    return Agent(name="MaintenanceAgent", instructions=INSTRUCTIONS, model=get_model(), output_type=ImpactAnalysis)
