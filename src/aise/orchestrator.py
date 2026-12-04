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
from .tools.design_check import check_design, shorten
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
    design_problems: list[str] = Field(default_factory=list)   # left over after the automatic correction
    review: list[dict] = Field(default_factory=list)            # open findings of the DesignReviewer
    test_report: TestReport | None = None
    pending_fix: list[dict] = Field(default_factory=list)
    pending_ticket: dict | None = None
    ticket_count: int = 0


UNCHANGED = "_Design unchanged._"
BUTTON = "Review decision"   # chat entries written by a button, not typed by the developer


def _sec(title: str, body: str) -> str:
    return f"## {title}\n{body.strip() or '(none)'}\n\n"


def _mentions(source: str, text: str) -> bool:
    """True if `text` appears in `source` as a whole word: UC-1 is not part of UC-10, Item not of TodoItem."""
    return bool(text) and re.search(rf"(?<!\w){re.escape(text)}(?!\w)", source) is not None


def _check_summary(problems: list[str], corrected: bool) -> str:
    tried = " after one automatic correction" if corrected else ""
    if not problems:
        return f"✅ Design check passed{tried}."
    return (f"⚠️ Design check: {len(problems)} problem(s) remain{tried}. You can ask for a fix or approve anyway.\n"
            + "\n".join(f"- {p}" for p in shorten(problems)))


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
        self.state.review = [f.model_dump() for f in r.findings]
        lines = [f"{i}. **{f.severity}** {f.element}: {f.problem} → {f.suggestion}"
                 for i, f in enumerate(r.findings, 1)]
        if r.uncovered_requirements:
            lines.append(f"Uncovered requirements: {', '.join(r.uncovered_requirements)}")
        hint = "\n\nAccept a finding to apply it to the design, or dismiss it." if r.findings else ""
        return r.message + "\n\n" + "\n".join(lines) + hint

    @action
    def accept_finding(self, number: int) -> str:
        """The developer accepts a review finding: the DesignAgent applies it to all affected diagrams."""
        if not 1 <= number <= len(self.state.review):
            return "No such review finding."
        f = self.state.review[number - 1]
        self._say("user", f"Accepted review finding {number}: {f['element']}: {f['suggestion']}", agent=BUTTON)
        reply = self._design(f"Apply this review finding. {f['element']}: {f['problem']} "
                             f"Suggested change: {f['suggestion']}")
        if UNCHANGED not in reply:
            self.state.review.pop(number - 1)
        return reply

    def dismiss_finding(self, number: int) -> None:
        if 1 <= number <= len(self.state.review):
            f = self.state.review.pop(number - 1)
            self._say("user", f"Dismissed review finding: {f['element']}: {f['problem']}", agent=BUTTON)
            self.save()

    @action
    def run_design_check(self) -> str:
        """Re-run the deterministic design check without calling the LLM."""
        self._last_agent = "DesignCheck"
        self.state.design_problems = self._check_design()
        return _check_summary(self.state.design_problems, corrected=False)

    def current_design_problems(self) -> list[str]:
        """The design check on the files as they are right now (no LLM). The UI shows this, so its
        banner is also right after the requirements or a diagram were edited by hand."""
        return self._check_design()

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
                reply = steps[artefact]()
                if artefact == "design" and UNCHANGED in reply:      # the agent answered without changing anything
                    log.append("⚠️ design NOT changed: the DesignAgent returned no change")
                    continue
                log.append(f"✔ {artefact} updated ({self._last_agent})")
                if artefact == "design" and self.state.design_problems:
                    log.append(f"⚠️ design check: {len(self.state.design_problems)} problem(s) remain")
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
        """P2/P3. A question changes nothing; a change is written, checked and corrected at most once."""
        agent = design.build_agent()
        before = self._design_files()
        history = _sec("Recent conversation", self._history((Phase.DESIGN, Phase.REFINEMENT), agent.name, text))
        r = self._run(agent, self._ctx(design=True) + history + _sec("Developer", text))
        if r.action == "answer" or not (r.diagrams or r.removed):
            return f"{r.message}\n\n{UNCHANGED}"

        fresh = r.action == "create"               # a new design replaces the rationale, a change adds to it
        self._write_design(r)
        problems, corrected, failed = self._check_design(), False, ""
        self.state.design_problems = problems      # recorded now: the correction call below may fail
        if problems:
            fix = ("An automatic check found these problems in your design. Fix them and return the "
                   "complete design (action update).\n" + "\n".join(f"- {p}" for p in shorten(problems)))
            try:
                r2 = self._run(agent, self._ctx(design=True) + _sec("Developer", text) + _sec("Problems to fix", fix))
            except Exception as e:                 # e.g. daily budget used up: keep the first design and its warnings
                failed = f"The automatic correction could not run ({type(e).__name__}: {e})."
            else:
                corrected = True
                if r2.action != "answer" and (r2.diagrams or r2.removed):
                    r = r2
                    self._write_design(r)
                    problems = self.state.design_problems = self._check_design()
        self._write_rationale(r.rationale, fresh)   # once, for the answer that was kept

        after = self._design_files()
        changed = sorted(f for f in before.keys() | after.keys() if before.get(f) != after.get(f))
        out = [r.message, "**Changed diagrams:** " + (", ".join(changed) or "none")]
        if r.changes:
            out.append("**Changes:**\n" + "\n".join(f"- {c}" for c in r.changes))
        out += [f"**Rationale:**\n{r.rationale}", _check_summary(problems, corrected)]
        if failed:
            out.append(failed)
        return "\n\n".join(out)

    def _write_design(self, r) -> None:
        index = self._design_index()
        old = {d["id"]: d for d in index["diagrams"]}
        new = {d.id: {"id": d.id, "kind": d.kind, "title": d.title} for d in r.diagrams}
        # An update may return only the diagrams it touched: keep the others instead of deleting them.
        merged = {**old, **new} if r.action == "update" else new
        # A dropped or renamed diagram goes only when the agent names it in `removed`.
        for rid in (x.removeprefix("design/").removesuffix(".mmd") for x in r.removed):
            if rid not in new:
                merged.pop(rid, None)
        for gone in old.keys() - merged.keys():
            (self.ws.root / f"design/{gone}.mmd").unlink(missing_ok=True)
        for d in r.diagrams:
            self.ws.write(f"design/{d.id}.mmd", d.mermaid.strip() + "\n")
        elements = [e.model_dump() for e in r.elements] or index["elements"]
        self.ws.write("design/index.json",
                      json.dumps({"diagrams": list(merged.values()), "elements": elements}, indent=2) + "\n")
        self._relink_design()

    def _write_rationale(self, rationale: str, fresh: bool) -> None:
        old = "" if fresh else self.ws.read("design/rationale.md")
        text = old + f"\n## Change\n{rationale}\n" if old else f"# Design rationale\n\n{rationale}\n"
        self.ws.write("design/rationale.md", text)

    def _design_index(self) -> dict:
        """design/index.json: kind and title of every diagram, and the elements with their requirement links."""
        return json.loads(self.ws.read("design/index.json") or '{"diagrams": [], "elements": []}')

    def _design_files(self) -> dict[str, str]:
        return {f: self.ws.read(f) for f in self.ws.files("design", "*.mmd")}

    def _check_design(self) -> list[str]:
        index = self._design_index()
        diagrams = [(d["id"], d["kind"], self.ws.read(f"design/{d['id']}.mmd")) for d in index["diagrams"]]
        req_ids = [r["id"] for r in parse_requirements(self.ws.read("requirements.md"))]
        return check_design(diagrams, index["elements"], req_ids)

    def _relink_design(self) -> None:
        index = self._design_index()
        tickets = self._ticket_links()
        for kind in ("use_case", "class", "diagram"):
            self.graph.remove_kind(kind)
        sources = {d["id"]: self.ws.read(f"design/{d['id']}.mmd") for d in index["diagrams"]}
        for d in index["diagrams"]:
            self.graph.add(f"DIAG-{d['id']}", "diagram", d["title"])
        for e in index["elements"]:
            self.graph.add(e["id"], e["kind"], e["name"])
            for req in e["realizes"]:
                if req in self.graph.nodes:
                    self.graph.link(req, e["id"], "realized_by")
            for did, source in sources.items():
                if _mentions(source, e["name"]) or _mentions(source, e["id"]):
                    self.graph.link(e["id"], f"DIAG-{did}", "shown_in")
        self._restore(tickets)
        self._relink_code()

    def _ticket_links(self) -> list:
        """Links from a ticket to what it changes. Saved before a part of the graph is rebuilt."""
        return [link for link in self.graph.links if link.relation == "changes"]

    def _restore(self, links: list) -> None:
        for link in links:
            if link.source in self.graph.nodes and link.target in self.graph.nodes:
                self.graph.link(link.source, link.target, link.relation)

    def _history(self, phases: tuple[Phase, ...], agent: str, current: str, limit: int = 8) -> str:
        """The last messages between the developer and this agent, so that 'yes, do that' has something to
        refer to. Results of buttons (check, review, approve) are left out: they would change the prompt,
        and with it the cache key that mock mode needs to replay a recorded run."""
        msgs = [m for m in self.state.chat if m.phase in phases
                and (m.agent == agent or (m.role == "user" and not m.agent))]
        if msgs and msgs[-1].role == "user" and msgs[-1].content == current:
            msgs = msgs[:-1]
        return "\n".join(f"{m.agent or m.role}: {m.content[:1200]}" for m in msgs[-limit:])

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
        a = self._run(maintenance.build_agent(self.ws, self.graph.impact),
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
            out += _sec("Current design elements", "\n".join(
                f"- {e['id']} ({e['kind']}) {e['name']}: realizes {', '.join(e['realizes']) or 'nothing'}"
                for e in self._design_index()["elements"]))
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
        tickets = self._ticket_links()
        self.graph.remove_kind("file")
        for f in self.ws.files("src", "*.py"):
            self.graph.add(f, "file")
            if m := IMPLEMENTS.search(self.ws.read(f)):
                for i in (x.strip() for x in m[1].split(",")):
                    if i in self.graph.nodes:
                        self.graph.link(i, f, "implemented_in")
        self._restore(tickets)

    def _relink_tests(self) -> None:
        tickets = self._ticket_links()
        self.graph.remove_kind("test")
        for f in self.ws.files("tests", "test_*.py"):
            for name, n in TEST_FN.findall(self.ws.read(f)):
                tid = f"{f}::{name}"
                self.graph.add(tid, "test")
                if f"REQ-{n}" in self.graph.nodes:
                    self.graph.link(f"REQ-{n}", tid, "verified_by")
        self._restore(tickets)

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
