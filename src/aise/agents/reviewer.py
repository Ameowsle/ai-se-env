"""P3: critical review of the design against the requirements."""
from __future__ import annotations

from typing import Literal

from agents import Agent
from pydantic import BaseModel

from ..llm import get_model


class Finding(BaseModel):
    severity: Literal["high", "medium", "low"]
    element: str
    problem: str
    suggestion: str


class DesignReview(BaseModel):
    findings: list[Finding]
    uncovered_requirements: list[str]
    message: str


INSTRUCTIONS = """You are the DesignReviewer. You review UML designs (Mermaid) against requirements.
Look for: requirements not covered, missing classes, unclear responsibilities, inconsistencies between
class diagram and sequence diagrams, methods used in sequences but missing in classes, over-engineering.
Be concrete and short. Do not rewrite the design; suggest changes the developer can accept.
"""


def build_agent() -> Agent:
    return Agent(name="DesignReviewer", instructions=INSTRUCTIONS, model=get_model(), output_type=DesignReview)
