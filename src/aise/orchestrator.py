"""Phase state machine: runs the agents, persists their artefacts, keeps the trace graph aligned.

Agents only propose (structured outputs). This module decides what is written to disk and when a
phase advances: only on Orchestrator.approve(), i.e. when the developer says so.
"""
from __future__ import annotations

import asyncio
import functools
import hashlib
import json
import re
from enum import StrEnum

from agents import Agent, Runner
from pydantic import BaseModel, Field

from .agents import coder, deployer, design, maintenance, requirements, reviewer, tester
from .config import Settings, get_settings
from .tools.drift import DriftReport, detect_drift
from .tools.git import commit_as_agent
from .tools.testing import TestReport, run_pytest
from .tools.workspace import Workspace, parse_requirements, render_requirements
from .trace.graph import TraceGraph


class Phase(StrEnum):
    REQUIREMENTS = "P1 Requirements"
    DESIGN = "P2 Design"
    REFINEMENT = "P3 Refinement"
    CODE = "P4 Code"
    TEST = "P5 Testing"
    DEPLOY = "P6 Deployment"
    MAINTENANCE = "P7 Maintenance"


PHASES = list(Phase)
PHASE_AGENT = {
    Phase.REQUIREMENTS: "RequirementsAgent", Phase.DESIGN: "DesignAgent", Phase.REFINEMENT: "DesignAgent",
    Phase.CODE: "CoderAgent", Phase.TEST: "TesterAgent", Phase.DEPLOY: "DeployerAgent",
    Phase.MAINTENANCE: "MaintenanceAgent",
}
IMPLEMENTS = re.compile(r"#\s*Implements:\s*(.+)")
TEST_FN = re.compile(r"^\s*def (test_req_(\d+)_\w*)", re.M)


class ChatMessage(BaseModel):
    role: str           # user | assistant
    content: str
    agent: str = ""
    phase: str = ""


class State(BaseModel):
    phase: Phase = Phase.REQUIREMENTS
    approved: list[Phase] = Field(default_factory=list)
    chat: list[ChatMessage] = Field(default_factory=list)
    test_report: TestReport | None = None
    pending_fix: list[dict] = Field(default_factory=list)
    pending_ticket: dict | None = None
    ticket_count: int = 0


def _sec(title: str, body: str) -> str:
    return f"## {title}\n{body.strip() or '(none)'}\n\n"


def action(fn):
    """Log the result of a developer action in the chat and turn exceptions into readable messages."""
    @functools.wraps(fn)
    def wrapper(self: "Orchestrator", *args, **kwargs) -> str:
        try:
            reply = fn(self, *args, **kwargs)
        except Exception as e:  # shown to the developer instead of crashing the UI
            reply = f"⚠️ {type(e).__name__}: {e}"
        self._say("assistant", reply, agent=self._last_agent)
        self.save()
        return reply
    return wrapper


class Orchestrator:
    def __init__(self, showcase: str, settings: Settings | None = None):
        self.showcase = showcase
        self.settings = settings or get_settings()
        self.ws = Workspace(self.settings.showcases_dir / showcase)
        self.state = (State.model_validate_json(self.ws.state_path.read_text())
                      if self.ws.state_path.exists() else State())
        self.graph = TraceGraph.load(self.ws.trace_path)
        self._last_agent = "Orchestrator"

    # ------------------------------------------------------------------ public API
    def save(self) -> None:
        self.ws.state_path.write_text(self.state.model_dump_json(indent=2), encoding="utf-8")
        self.graph.save(self.ws.trace_path)

    def send(self, text: str) -> str:
        """Chat message from the developer, routed to the agent of the current phase."""
        self._say("user", text)
        return self._dispatch(text)

    @action
    def _dispatch(self, text: str) -> str:
        handler = {
            Phase.REQUIREMENTS: self._requirements, Phase.DESIGN: self._design,
            Phase.REFINEMENT: self._design, Phase.CODE: self._code, Phase.TEST: self._tests,
            Phase.DEPLOY: self._deploy, Phase.MAINTENANCE: self._ticket,
        }[self.state.phase]
        return handler(text)

    @action
    def approve(self) -> str:
        phase = self.state.phase
        self._last_agent = "Orchestrator"
        if phase == Phase.REQUIREMENTS:
            self._sync_requirements(parse_requirements(self.ws.read("requirements.md")))
        if phase not in self.state.approved:
            self.state.approved.append(phase)
        note = ""
        if self.settings.autocommit:
            note = " (" + commit_as_agent(self.ws.root, PHASE_AGENT[phase], f"{self.showcase}: {phase} approved") + ")"
        i = PHASES.index(phase)
        if i + 1 < len(PHASES):
            self.state.phase = PHASES[i + 1]
        return f"✅ {phase} approved{note}. Now: {self.state.phase}."

    def update_requirements(self, markdown: str) -> None:
        """Developer edited requirements.md directly in the UI."""
        self.ws.write("requirements.md", markdown)
        self._sync_requirements(parse_requirements(markdown))
        self.save()

    def goto(self, phase: Phase) -> None:
        self.state.phase = phase
        self.save()

    @action
    def review_design(self) -> str:
        r = self._run(reviewer.build_agent(), self._ctx(design=True))
        lines = [f"- **{f.severity}** {f.element}: {f.problem} → {f.suggestion}" for f in r.findings]
        if r.uncovered_requirements:
            lines.append(f"Uncovered requirements: {', '.join(r.uncovered_requirements)}")
        return r.message + "\n\n" + "\n".join(lines)

    @action
    def run_tests(self) -> str:
        return self._run_tests()

    @action
    def analyse_failures(self) -> str:
        report = self.state.test_report
        if not report or report.ok:
            return "No failing tests to analyse."
        a = self._run(tester.build_analyst(self.ws), _sec("pytest output", report.output) + self._ctx())
        self.state.pending_fix = [f.model_dump() for f in a.fix]
        files = ", ".join(f.path for f in a.fix) or "none"
        return f"**Cause ({a.culprit}):** {a.cause}\n\n{a.message}\n\nProposed changes: {files}. Apply the fix to re-run the tests."

    @action
    def apply_fix(self) -> str:
        if not self.state.pending_fix:
            return "No fix pending."
        for f in self.state.pending_fix:
            self.ws.write(f["path"], f["content"])
        self.state.pending_fix = []
        self._relink_code()
        return "Fix applied. " + self._run_tests()

    @action
    def check_drift(self) -> str:
        self._last_agent = "DriftCheck"
        return self._drift().summary()

    @action
    def sync_design_from_code(self) -> str:
        report = self._drift()
        return self._design(f"The code was edited by hand. Update the design so it matches the code.\n"
                            f"Drift:\n{report.summary()}\n\n" + _sec("Code", self.ws.snapshot("src", "*.py")))

    @action
    def sync_code_from_design(self) -> str:
        report = self._drift()
        return self._code(f"The code diverged from the approved design. Change the code to match the design.\n"
                          f"Drift:\n{report.summary()}")

    @action
    def apply_ticket(self) -> str:
        t = self.state.pending_ticket
        if not t:
            return "No ticket pending."
        changes = t["analysis"]["changes"]
        instruction = (f"Apply ticket {t['id']}: {t['text']}\n\nImpact analysis:\n"
                       + "\n".join(f"- {c['artefact']} {c['ids']}: {c['description']}" for c in changes))
        steps = {"requirements": lambda: self._requirements(instruction, history=False),
                 "design": lambda: self._design(instruction), "code": lambda: self._code(instruction),
                 "tests": lambda: self._tests(instruction), "deployment": lambda: self._deploy(instruction)}
        log = []
        for artefact in steps:
            if any(c["artefact"] == artefact for c in changes):
                steps[artefact]()
                log.append(f"✔ {artefact} updated ({self._last_agent})")
        if self.ws.files("tests", "test_*.py"):
            log.append(self._run_tests())
        log.append(self._drift().summary())
        self.ws.write(f"tickets/{t['id']}.md", self.ws.read(f"tickets/{t['id']}.md") + "\n## Resolution\n" + "\n".join(log) + "\n")
        self.state.pending_ticket = None
        self._last_agent = "Orchestrator"
        return f"{t['id']} propagated:\n" + "\n".join(log)

    # ------------------------------------------------------------------ phase handlers
    def _requirements(self, text: str, history: bool = True) -> str:
        convo = "\n".join(f"{m.role}: {m.content}" for m in self.state.chat
                          if m.phase == Phase.REQUIREMENTS) if history else text
        r = self._run(requirements.build_agent(),
                      _sec("Conversation", convo) + _sec("Current requirements.md", self.ws.read("requirements.md")))
        if r.requirements:
            reqs = [q.model_dump() for q in r.requirements]
            self.ws.write("requirements.md", render_requirements(reqs))
            self._sync_requirements(reqs)
        out = [r.message]
        if r.questions:
            out.append("**Questions:**\n" + "\n".join(f"{i}. {q}" for i, q in enumerate(r.questions, 1)))
        if r.assumptions:
            out.append("**Assumptions:**\n" + "\n".join(f"- {a}" for a in r.assumptions))
        return "\n\n".join(out)

    def _design(self, text: str) -> str:
        r = self._run(design.build_agent(), self._ctx(design=True) + _sec("Developer", text))
        if r.diagrams:
            new = {f"design/{d.id}.mmd" for d in r.diagrams}
            for old in set(self.ws.files("design", "*.mmd")) - new:
                (self.ws.root / old).unlink()
            for d in r.diagrams:
                self.ws.write(f"design/{d.id}.mmd", d.mermaid)
            self.ws.write("design/rationale.md", "# Design rationale\n\n" + r.rationale + "\n")
            for kind in ("use_case", "class", "diagram"):
                self.graph.remove_kind(kind)
            for d in r.diagrams:
                self.graph.add(f"DIAG-{d.id}", "diagram", d.title)
            for e in r.elements:
                self.graph.add(e.id, e.kind, e.name)
                for req in e.realizes:
                    if req in self.graph.nodes:
                        self.graph.link(req, e.id, "realized_by")
                for d in r.diagrams:
                    if e.name in d.mermaid:
                        self.graph.link(e.id, f"DIAG-{d.id}", "shown_in")
            self._relink_code()
        return f"{r.message}\n\n**Rationale:**\n{r.rationale}"

    def _code(self, text: str) -> str:
        r = self._run(coder.build_agent(), self._ctx(design=True, code=True) + _sec("Developer", text))
        for f in r.files:
            self.ws.write(f.path, f.content)
        if not self.ws.read("src/app/__init__.py") and (self.ws.root / "src/app").exists():
            self.ws.write("src/app/__init__.py", "")
        self._relink_code()
        return f"{r.message}\n\nFiles: {', '.join(f.path for f in r.files)}\nRun: `{r.run_command}`"

    def _tests(self, text: str) -> str:
        r = self._run(tester.build_agent(), self._ctx(design=True, code=True) + _sec("Developer", text))
        for f in r.files:
            self.ws.write(f.path, f.content)
        self._relink_tests()
        return f"{r.message}\n\n" + self._run_tests()

    def _deploy(self, text: str) -> str:
        r = self._run(deployer.build_agent(), self._ctx(design=True) + _sec("Code files", "\n".join(self.ws.files("src")))
                      + _sec("Developer", text))
        for f in r.files:
            self.ws.write(f.path, f.content)
        return f"{r.message}\n\n**How to run:**\n{r.how_to_run}"

    def _ticket(self, text: str) -> str:
        self.state.ticket_count += 1
        tid = f"TICKET-{self.state.ticket_count}"
        self.graph.add(tid, "ticket", text[:60])
        a = self._run(maintenance.build_agent(self.ws, self.graph.trace),
                      _sec("Ticket", text) + self._ctx(design=True) + _sec("Code files", "\n".join(self.ws.files("src"))))
        for c in a.changes:
            for i in c.ids:
                if i in self.graph.nodes:
                    self.graph.link(tid, i, "changes")
        plan = "\n".join(f"- **{c.artefact}** {', '.join(c.ids)}: {c.description}" for c in a.changes)
        self.ws.write(f"tickets/{tid}.md", f"# {tid} ({a.kind})\n\n{text}\n\n## Impact analysis\n{a.summary}\n\n{plan}\n")
        self.state.pending_ticket = {"id": tid, "text": text, "analysis": a.model_dump()}
        q = ("\n\n**Questions:**\n" + "\n".join(f"- {x}" for x in a.questions)) if a.questions else ""
        return f"{tid}: {a.summary}\n\n{plan}{q}\n\n{a.message}\n\nApply the ticket to propagate the changes."

    # ------------------------------------------------------------------ helpers
    def _ctx(self, design: bool = False, code: bool = False) -> str:
        out = _sec("Approved requirements", self.ws.read("requirements.md"))
        if design:
            out += _sec("Current design", self.ws.snapshot("design", "*.mmd"))
        if code:
            out += _sec("Current code", self.ws.snapshot("src", "*.py"))
        return out

    def _run_tests(self) -> str:
        self._last_agent = "TestRunner"
        report = run_pytest(self.ws.root)
        self.state.test_report = report
        icon = "✅" if report.ok else "❌"
        msg = f"{icon} Tests: {report.passed} passed, {report.failed} failed, {report.errors} errors."
        uncovered = self.graph.uncovered("requirement", "test")
        if uncovered:
            msg += f"\nRequirements without tests: {', '.join(uncovered)}"
        return msg

    def _drift(self) -> DriftReport:
        diagram = next((self.ws.read(f) for f in self.ws.files("design", "*.mmd")
                        if "classDiagram" in self.ws.read(f)), "")
        return detect_drift(diagram, self.ws.root / "src")

    def _sync_requirements(self, reqs: list[dict]) -> None:
        ids = {r["id"] for r in reqs}
        for node in self.graph.of_kind("requirement"):
            if node.id not in ids:
                self.graph.remove(node.id)
        for r in reqs:
            self.graph.add(r["id"], "requirement", r["text"])

    def _relink_code(self) -> None:
        """Code links come from `# Implements:` comments, so hand edits are picked up too."""
        self.graph.remove_kind("file")
        for f in self.ws.files("src", "*.py"):
            self.graph.add(f, "file")
            if m := IMPLEMENTS.search(self.ws.read(f)):
                for i in (x.strip() for x in m[1].split(",")):
                    if i in self.graph.nodes:
                        self.graph.link(i, f, "implemented_in")

    def _relink_tests(self) -> None:
        self.graph.remove_kind("test")
        for f in self.ws.files("tests", "test_*.py"):
            for name, n in TEST_FN.findall(self.ws.read(f)):
                tid = f"{f}::{name}"
                self.graph.add(tid, "test")
                if f"REQ-{n}" in self.graph.nodes:
                    self.graph.link(f"REQ-{n}", tid, "verified_by")

    def _say(self, role: str, content: str, agent: str = "") -> None:
        self.state.chat.append(ChatMessage(role=role, content=content, agent=agent, phase=self.state.phase))

    def _run(self, agent: Agent, prompt: str):
        """Run an agent. Every answer is cached; in mock mode only cached answers are replayed."""
        self._last_agent = agent.name
        key = hashlib.sha256(f"{agent.name}\n{self.settings.model}\n{prompt}".encode()).hexdigest()[:20]
        path = self.settings.cache_dir / f"{agent.name}-{key}.json"
        if self.settings.mock:
            if not path.exists():
                raise RuntimeError(f"Mock mode: no cached answer for {agent.name}. Run once without AISE_MOCK.")
            return agent.output_type.model_validate(json.loads(path.read_text())["output"])
        result = asyncio.run(Runner.run(agent, prompt, max_turns=12))
        output = result.final_output
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps({"agent": agent.name, "prompt": prompt, "output": output.model_dump()}, indent=2))
        return output
