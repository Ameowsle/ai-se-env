"""P6: deployment artefacts consistent with the component diagram."""
from __future__ import annotations

from agents import Agent
from pydantic import BaseModel, Field

from ..llm import get_model
from .platform import PLATFORM


class DeployFile(BaseModel):
    path: str = Field(description="deploy/Dockerfile, deploy/docker-compose.yml, deploy/run.sh, ...")
    content: str


class DeployResult(BaseModel):
    files: list[DeployFile]
    how_to_run: str
    message: str


INSTRUCTIONS = """You are the DeployerAgent. You create artefacts to run the software outside the IDE:
deploy/Dockerfile (build context is the project root, so COPY src/ ...), deploy/docker-compose.yml if there is
more than one component, and deploy/run.sh as a non-Docker alternative. Follow the component diagram: one service
per deployable component. Keep configuration in environment variables. Explain how to run it in `how_to_run`.

Rules (checked automatically after you answer, and the app is started with deploy/run.sh):
- Every file you COPY must exist in the project. If the code imports packages outside the standard library,
  create deploy/requirements.txt and install it; otherwise do not refer to a requirements file.
- The Dockerfile has a CMD or ENTRYPOINT. In docker-compose.yml, `context: ..` is the project root and
  `dockerfile: deploy/Dockerfile`.
- deploy/run.sh is valid bash, runs from the project root, sets PYTHONPATH=src and starts the app with the run
  command of the CoderAgent, passing its arguments on ("$@"). For a command-line app, run.sh without arguments
  shows the app's --help and exits 0; for a server it starts the server. It calls `python3`, never `python`
  (macOS has no `python`).
""" + PLATFORM


def build_agent() -> Agent:
    return Agent(name="DeployerAgent", instructions=INSTRUCTIONS, model=get_model(), output_type=DeployResult)
