"""P2 + P3: UML design in Mermaid, derived from the approved requirements and refined on feedback."""
from __future__ import annotations

from typing import Literal

from agents import Agent
from pydantic import BaseModel, Field

from ..llm import get_model


class Diagram(BaseModel):
    id: str = Field(description="File name without extension, e.g. use_cases, classes, seq_add_item, components")
    kind: Literal["use_case", "class", "sequence", "activity", "component", "deployment"]
    title: str
    mermaid: str = Field(description="Valid Mermaid source without ``` fences")


class DesignElement(BaseModel):
    id: str = Field(description="UC-n for use cases, CLS-<ClassName> for classes")
    kind: Literal["use_case", "class"]
    name: str
    realizes: list[str] = Field(description="REQ IDs this element realizes")


class DesignResult(BaseModel):
    diagrams: list[Diagram]
    elements: list[DesignElement]
    rationale: str = Field(description="Key design decisions and why, as short bullet points")
    message: str = Field(description="Two sentences for the developer")


INSTRUCTIONS = """You are the DesignAgent of a software engineering environment.
You create UML design documents in Mermaid from approved requirements.

Always return the COMPLETE design with these diagrams:
- use_cases: use case diagram as Mermaid `flowchart LR` (actors as ((Actor)), use cases as ([UC-n: name])).
- classes: Mermaid `classDiagram`. Class names are exact Python class names. List public methods with ().
- one `sequenceDiagram` per main use case (id seq_<name>), using the classes and methods of the class diagram.
- components: Mermaid `flowchart` showing components / deployment units.

Rules:
- Every requirement must be realized by at least one element (UC-n or CLS-Name). Fill `realizes`.
- Keep it as simple as the requirements allow. No speculative classes.
- When the developer gives feedback or a change, update ALL affected diagrams so they stay consistent
  (a renamed class or method changes the class diagram AND every sequence diagram using it).
- When asked "why", answer in `message` and return the design unchanged.
"""


def build_agent() -> Agent:
    return Agent(name="DesignAgent", instructions=INSTRUCTIONS, model=get_model(), output_type=DesignResult)
