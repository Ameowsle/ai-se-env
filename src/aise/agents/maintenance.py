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
requirement) for an existing project, together with its requirements, design, code and traceability matrix:
everything you need, so answer right away. Return which artefacts must change, in order requirements → design →
code → tests → deployment, so that all artefacts stay aligned. A bug in the code may need no requirement change,
but always needs a test that reproduces it. Ask questions if the ticket is unclear; the developer's answers
are appended to the ticket as lines starting with "Developer:". Use the exact IDs from the matrix (REQ-n, UC-n,
CLS-Name, file paths). Unless you ask questions, never return an empty list of changes: every ticket
changes at least the tests.
"""


def build_agent() -> Agent:
    # No read tools, as for the TestAnalyst (D37): with tools and a structured answer, DeepSeek sometimes answered
    # with nothing usable (D38). The prompt carries the code and the traceability matrix instead. The orchestrator
    # adds the submit tool `submit_impact_analysis`, which checks the analysis for placeholders (D40).
    return Agent(name="MaintenanceAgent", instructions=INSTRUCTIONS, model=get_model(), output_type=ImpactAnalysis)
