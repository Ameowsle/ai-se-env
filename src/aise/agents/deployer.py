"""P6: deployment artefacts consistent with the component diagram."""
from __future__ import annotations

from agents import Agent
from pydantic import BaseModel, Field

from ..llm import get_model


class DeployFile(BaseModel):
    path: str = Field(description="deploy/Dockerfile, deploy/docker-compose.yml, deploy/run.sh, ...")
    content: str


class DeployResult(BaseModel):
    files: list[DeployFile]
    how_to_run: str
    message: str


INSTRUCTIONS = """You are the DeployerAgent. You create artefacts to run the software outside the IDE:
a Dockerfile (build context is the project root, so COPY src/ ...), a docker-compose.yml if there is more
than one component, and a run.sh as a non-Docker alternative. Follow the component diagram: one service per
deployable component. Keep configuration in environment variables. Explain how to run it in `how_to_run`.
"""


def build_agent() -> Agent:
    return Agent(name="DeployerAgent", instructions=INSTRUCTIONS, model=get_model(), output_type=DeployResult)
