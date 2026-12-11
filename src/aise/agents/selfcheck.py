"""Agents check their own answer with a tool before they hand it in (D40).

An agent that produces an artefact gets one tool, `submit_<artefact>`. The tool's arguments are the agent's complete
answer, the same Pydantic model it used to return directly. The tool runs the deterministic check of the phase on
that proposal (in memory, or in a temporary copy of the project) and answers with the problems it found. The agent
fixes them and submits again, at most MAX_SUBMISSIONS times; then the run ends with its last submission.

The tool writes nothing to the project: the orchestrator writes the accepted answer and checks it again (D3).
There is no other tool, so the agent cannot wander off reading files (the failure of D37 and D38), and no
structured output next to a tool: the answer comes only through the tool.
"""
from __future__ import annotations

import re
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

from agents import (Agent, AgentOutputSchema, FunctionTool, ModelBehaviorError, ModelSettings, RunContextWrapper,
                    ToolsToFinalOutputResult)
from pydantic import BaseModel

MAX_SUBMISSIONS = 2
SHOWN_PROBLEMS = 20

NOTE = """

How to hand in your answer: call the tool `{tool}` with your complete answer as its arguments. It runs the
automatic checks on it{what} and tells you what is wrong. If it reports problems, fix them and call `{tool}`
again with the complete answer (not only the changed parts). You have {n} attempts. Never answer with plain text.
"""


@dataclass
class Submission:
    answer: BaseModel
    problems: list[str]


@dataclass
class SelfCheck:
    """What one agent run handed in through its submit tool. It is the run context, so the tool can fill it."""
    check: Callable[[Any], list[str]]
    tool: str
    what: str = ""             # what the check does, in a few words, for the developer
    submissions: list[Submission] = field(default_factory=list)
    attempts: int = 0          # calls of the tool, including answers that did not fit the structure
    check_error: str = ""      # a check that crashed (a defect of ours, not of the agent)

    @property
    def answer(self) -> BaseModel | None:
        return self.submissions[-1].answer if self.submissions else None

    @property
    def problems(self) -> list[str]:
        return self.submissions[-1].problems if self.submissions else []

    @property
    def done(self) -> bool:
        return bool(self.submissions and not self.problems) or self.attempts >= MAX_SUBMISSIONS

    def submit(self, answer: BaseModel) -> list[str]:
        """Check one answer and record it. A check that crashes must not cost the agent's answer: the
        orchestrator checks again after writing, and that check reports the problem."""
        try:
            problems = self.check(answer)
        except Exception as e:  # noqa: BLE001
            problems = []
            self.check_error = f"{type(e).__name__}: {e}"
        self.submissions.append(Submission(answer, problems))
        return problems

    def summary(self, list_problems: bool = False) -> str:
        """For the developer: that the agent checked its own answer, with what, and how it went."""
        if not self.submissions:
            return ""
        first, n = self.submissions[0].problems, len(self.submissions)
        head = f"🔁 **Self-check** with `{self.tool}`" + (f" ({self.what})" if self.what else "") + ": "
        if n == 1 and not first:
            text = head + "the agent's first answer passed."
        elif not self.problems:
            text = head + f"{len(first)} problem(s) in the first answer; the agent fixed them and the second passed."
        else:
            text = head + f"{len(self.problems)} problem(s) remain after {n} answer(s)."
            if list_problems:
                text += "\n" + _listing(self.problems)
        if self.check_error:
            text += f"\n(The check itself failed: {self.check_error})"
        return text

    def record(self) -> dict:
        """For the cache, so that mock mode can replay the self-check without the model."""
        return {"attempts": self.attempts,
                "submissions": [{"answer": s.answer.model_dump(), "problems": s.problems} for s in self.submissions]}

    @classmethod
    def replay(cls, data: dict, output_type: type[BaseModel], check: Callable, tool: str,
               what: str = "") -> "SelfCheck":
        sc = cls(check=check, tool=tool, what=what, attempts=data["attempts"])
        sc.submissions = [Submission(output_type.model_validate(s["answer"]), s["problems"])
                          for s in data["submissions"]]
        return sc


def _listing(problems: list[str]) -> str:
    more = f"\n- ... and {len(problems) - SHOWN_PROBLEMS} more" if len(problems) > SHOWN_PROBLEMS else ""
    return "\n".join(f"- {p}" for p in problems[:SHOWN_PROBLEMS]) + more


def submit_tool(output_type: type[BaseModel], name: str, description: str) -> FunctionTool:
    """The tool through which the agent hands in its answer. Its parameters are the agent's output model."""
    schema = AgentOutputSchema(output_type)

    async def invoke(ctx: RunContextWrapper[SelfCheck], args: str) -> str:
        sc = ctx.context
        sc.attempts += 1
        last = sc.attempts >= MAX_SUBMISSIONS
        try:
            answer = schema.validate_json(args)
        except ModelBehaviorError as e:
            return (f"Your answer does not fit the expected structure: {str(e)[:300]}"
                    + ("" if last else f"\nCall `{name}` again with the complete answer."))
        problems = sc.submit(answer)
        if not problems:
            return "Accepted: the automatic check found no problems."
        if last:
            return f"Received. These problems remain and are shown to the developer:\n{_listing(problems)}"
        return (f"The automatic check found {len(problems)} problem(s):\n{_listing(problems)}\n"
                f"Fix them and call `{name}` again with the complete answer.")

    # strict_json_schema=False: the schema is the strict one of the output model, but providers differ in what
    # they accept for strict tools; the answer is validated here anyway.
    return FunctionTool(name=name, description=description, params_json_schema=schema.json_schema(),
                        on_invoke_tool=invoke, strict_json_schema=False)


def _stop_when_done(ctx: RunContextWrapper[SelfCheck], results) -> ToolsToFinalOutputResult:
    """Ends the run after an accepted answer or the last attempt, without another model call."""
    done = ctx.context.done
    return ToolsToFinalOutputResult(is_final_output=done, final_output="submitted" if done else None)


def with_submit_tool(agent: Agent, tool: str, what: str = "") -> Agent:
    """The same agent, but it hands in its answer through `tool` instead of returning it."""
    return agent.clone(
        instructions=agent.instructions + NOTE.format(tool=tool, what=f" ({what})" if what else "",
                                                       n=MAX_SUBMISSIONS),
        tools=[submit_tool(agent.output_type, tool,
                           f"Hand in your complete answer. Runs the automatic checks{f' ({what})' if what else ''} "
                           "and returns the problems found.")],
        output_type=None,
        tool_use_behavior=_stop_when_done,
        model_settings=ModelSettings(tool_choice="required"),
        reset_tool_choice=False,     # keep requiring the tool after a rejected answer: no plain-text way out
    )


FENCE = re.compile(r"^```(?:json)?\s*|\s*```$")


def accept_text(sc: SelfCheck, output_type: type[BaseModel], text: str) -> None:
    """The model answered with plain text instead of calling the tool. If the text is the answer as JSON, it is
    checked like a submission; otherwise nothing is recorded and the orchestrator falls back to a plain run."""
    try:
        answer = AgentOutputSchema(output_type).validate_json(FENCE.sub("", text.strip()))
    except ModelBehaviorError:
        return
    sc.attempts += 1
    sc.submit(answer)
