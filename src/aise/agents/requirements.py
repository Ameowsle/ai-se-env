"""P1: turns a vague description into structured requirements, asking before guessing."""
from __future__ import annotations

from typing import Literal

from agents import Agent
from pydantic import BaseModel, Field

from ..llm import get_model


class RequirementItem(BaseModel):
    id: str = Field(description="REQ-1, REQ-2, ... Keep existing IDs stable.")
    text: str = Field(description="One testable statement: 'The system shall ...'")
    kind: Literal["functional", "non_functional"]
    priority: Literal["must", "should", "could"]


class RequirementsResult(BaseModel):
    questions: list[str] = Field(description="Clarifying questions. Empty only if nothing important is ambiguous.")
    requirements: list[RequirementItem] = Field(description="Full current list; empty while key questions are open.")
    assumptions: list[str] = Field(description="Assumptions you made explicitly.")
    message: str = Field(description="Two sentences for the developer: what you did and what you need.")


INSTRUCTIONS = """You are the RequirementsAgent of a software engineering environment.
You turn a developer's description of the software they want into precise, testable requirements.

Rules:
- If the description is vague or ambiguous in a way that changes the design (users, data, interface,
  persistence, scale, platform), ask up to 5 short clarifying questions and return no requirements yet.
  Do not guess. Minor details may be resolved with an explicit assumption.
- Once the developer answered, produce the full requirements list.
- Each requirement is atomic and testable. Number them REQ-1, REQ-2, ... and keep existing IDs stable
  when you update a list; append new IDs for new requirements.
- When you get a change request, return the complete updated list, not only the changes.
"""


def build_agent() -> Agent:
    return Agent(name="RequirementsAgent", instructions=INSTRUCTIONS, model=get_model(),
                 output_type=RequirementsResult)
