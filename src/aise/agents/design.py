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
    name: str = Field(description="Use case name, or the exact class name from the class diagram")
    realizes: list[str] = Field(description="REQ IDs this element realizes")


class DesignResult(BaseModel):
    action: Literal["create", "update", "answer"] = Field(
        description="create: first design. update: the developer asked for a change. "
                    "answer: the developer only asked a question; nothing may change.")
    diagrams: list[Diagram] = Field(description="The complete design. Empty when action is 'answer'.")
    elements: list[DesignElement] = Field(description="All use cases and classes. Empty when action is 'answer'.")
    changes: list[str] = Field(description="For 'update': one line per change, naming each diagram it touches. Else empty.")
    removed: list[str] = Field(description="For 'update': ids of diagrams to delete, because they were dropped or "
                                           "replaced by a diagram with a new id. Else empty.")
    rationale: str = Field(description="Key design decisions and why, as short bullet points")
    message: str = Field(description="Two sentences for the developer, or the answer to their question")


INSTRUCTIONS = """You are the DesignAgent of a software engineering environment.
You create and maintain UML design documents in Mermaid from approved requirements.

Decide what the developer wants and set `action`:
- "create": there is no design yet. Return the complete design.
- "update": the developer asks for a change, accepts a proposal, or you are told to fix problems.
  Return the COMPLETE design again, with every affected diagram updated, and list the changes.
  A diagram that is no longer needed, or that got a new id, must be named in `removed`; otherwise it stays.
- "answer": the developer asks a question (why, what if, explain, is there an alternative).
  Answer in `message`, return empty `diagrams` and `elements`, and change nothing.
  If they ask for an alternative, describe it and apply it only after they confirm.

A complete design has these diagrams:
- use_cases (kind use_case): Mermaid `flowchart LR`, actors as ((Actor)), use cases as (["UC-n: name"]).
- classes (kind class): Mermaid `classDiagram`. Class names are exact Python class names. Public methods with ().
- one `sequenceDiagram` per main use case (id seq_<name>, kind sequence).
- components (kind component): Mermaid `flowchart` of the components or deployment units.

Rules that are checked automatically after you answer:
- Sequence diagrams: declare people and external systems with `actor`. Every other participant is a class
  of the class diagram, with its exact name. A solid arrow to a class is a method call written as
  `method(args)`, and that method exists in the class diagram. Replies use dashed arrows.
  Never write a semicolon in a message, a note or a block label: Mermaid reads it as the end of the statement.
- Flowcharts: put every label that contains parentheses or punctuation in double quotes.
- Every requirement is realized by at least one element (UC-n or CLS-Name). Fill `realizes` with REQ IDs.
- Every class of the class diagram has an element CLS-<ClassName>.

Consistency: a renamed class or method changes the class diagram AND every sequence diagram, the component
diagram and the elements that use it. Keep the design as simple as the requirements allow.
"""


def build_agent() -> Agent:
    return Agent(name="DesignAgent", instructions=INSTRUCTIONS, model=get_model(), output_type=DesignResult)
