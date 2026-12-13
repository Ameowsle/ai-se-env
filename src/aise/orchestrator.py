"""Phase state machine: runs the agents, persists their artefacts, keeps the trace graph aligned.

Agents only propose (structured outputs). This module decides what is written to disk and when a
phase advances: only on Orchestrator.approve(), i.e. when the developer says so.
"""
from __future__ import annotations

import asyncio
import difflib
import functools
import hashlib
import json
import re
import time
from enum import StrEnum
from pathlib import Path
from types import SimpleNamespace

from agents import Agent, AgentsException, ModelBehaviorError, Runner
from pydantic import BaseModel, Field

from .agents import coder, deployer, design, maintenance, requirements, reviewer, selfcheck, tester
from .agents.selfcheck import MAX_SUBMISSIONS, SelfCheck
from .config import Settings, get_settings
from .llm import model_session
from .tools import deploy_check, docker_check, mutation
from .tools.design_check import check_design, shorten
from .tools.drift import DriftReport, detect_drift
from .tools.git import commit_as_agent
from .tools.testing import TestReport, explain, run_pytest, syntax_errors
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
# What each phase is built from: once a phase is approved, a change here makes it out of date (D48)
UPSTREAM = {Phase.DESIGN: ("requirements.md",), Phase.REFINEMENT: ("requirements.md",),
            Phase.CODE: ("requirements.md", "design/"), Phase.TEST: ("requirements.md", "design/", "src/"),
            Phase.DEPLOY: ("design/", "src/")}
IMPLEMENTS = re.compile(r"(?:#|//|/\*|<!--)\s*Implements:\s*(.+)")
TRACE_ID = re.compile(r"\b(?:REQ|UC)-\d+\b|\bCLS-\w+")
# Generated front ends are code too: the trace and the size of a showcase count them.
SOURCE = (".py", ".js", ".mjs", ".ts", ".tsx", ".jsx", ".html", ".css", ".vue", ".svelte")


def implements(text: str) -> list[str]:
    """The ids in a file's `Implements:` comment, in any comment syntax (#, //, /* */, <!-- -->)."""
    m = IMPLEMENTS.search(text)
    return TRACE_ID.findall(m[1]) if m else []


TEST_FN = re.compile(r"^\s*def (test_req_(\d+)_\w*)", re.M)
ANY_TEST_FN = re.compile(r"^\s*def (test_\w+)", re.M)
# The one-click actions of the UI send these fixed texts. The demo runner sends the same ones, so a recorded run
# replays in mock mode whether it was clicked or scripted.
QUICK = {
    Phase.DESIGN: ("Create the design", "Create the design from the approved requirements."),
    Phase.CODE: ("Generate code", "Generate the code from the approved design."),
    Phase.TEST: ("Generate tests", "Generate tests for every functional requirement and the main sequence diagrams."),
    Phase.DEPLOY: ("Generate deployment", "Generate the deployment artefacts: a Dockerfile, a docker-compose "
                                          "file if there is more than one component, and a run script."),
}


class ChatMessage(BaseModel):
    role: str           # user | assistant
    content: str
    agent: str = ""
    phase: str = ""
    # The LLM runs behind an answer, as logged in llm_calls.jsonl, so that the UI can show each step (D51)
    steps: list[dict] = Field(default_factory=list)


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
    run_command: str = ""                                       # how the CoderAgent says the app starts
    how_to_run: str = ""                                        # how the DeployerAgent says to run it (D54)
    injected_bug: dict | None = None                            # a bug the developer injected on purpose (C7)
    smoke: dict | None = None                                   # last start of the app with deploy/run.sh
    docker: dict | None = None                                  # last Docker check (D43)
    basis: dict[str, str] = Field(default_factory=dict)         # phase -> fingerprint of its UPSTREAM (D48)
    code_gaps: list[dict] = Field(default_factory=list)         # requirements the CoderAgent could not meet (D47)
    test_gaps: list[dict] = Field(default_factory=list)         # requirements the TesterAgent could not test (D47)


UNCHANGED = "_Design unchanged._"
BUTTON = "Review decision"   # chat entries written by a button, not typed by the developer
HAND_EDIT = "Hand edit"      # chat entries that record a file the developer changed in the UI
ARTEFACT_DIRS = ("design", "src", "tests", "deploy")
ARTEFACT_AREA = {"requirements": "requirements.md", "design": "design/", "code": "src/", "tests": "tests/",
                 "deployment": "deploy/"}
ARTEFACT_AGENT = {"requirements": "RequirementsAgent", "design": "DesignAgent", "code": "CoderAgent",
                  "tests": "TesterAgent", "deployment": "DeployerAgent"}
# What a ticket's steps may change besides the files; discarding the ticket sets it back (D53)
TICKET_UNDO = {"design_problems", "review", "test_report", "pending_fix", "run_command", "how_to_run", "smoke",
               "docker", "basis", "code_gaps", "test_gaps"}
PLACEHOLDER = re.compile(r"[.…\s]*|placeholder|todo|tbd", re.I)
NUMBERED = re.compile(r"(?:^|\s)\d{1,2}[.)]\s")      # "1. ..." or "2) ..." in a developer's message
REQ_ID = re.compile(r"\bREQ-\d+\b")


def _dropped(old: list[dict], new: list[dict], text: str) -> list[str]:
    """Ids of the current requirements that a new list leaves out although the developer did not name them (D45)."""
    named, ids = set(REQ_ID.findall(text)), {r["id"] for r in new}
    return [o["id"] for o in old if o["id"] not in ids and o["id"] not in named]


def _merge_requirements(old: list[dict], new: list[dict], text: str) -> tuple[list[dict], list[str]]:
    """The new list plus every current requirement it dropped without the developer naming it, sorted by number.
    A duplicated id keeps its last entry. Returns the list and the ids kept from the current list (D45)."""
    kept = _dropped(old, new, text)
    by_id = {r["id"]: r for r in new} | {o["id"]: o for o in old if o["id"] in kept}
    number = lambda r: int(m[1]) if (m := re.fullmatch(r"REQ-(\d+)", r["id"])) else 10**6   # noqa: E731
    return sorted(by_id.values(), key=number), kept
NOT_APPROVED = "⛔ Cannot approve"    # the runner stops here: every later phase would build on nothing


def _gap_list(title: str, gaps: list[dict]) -> str:
    """The gaps an agent declared, for its reply (D47)."""
    return f"\n\n⚠️ {title}:\n" + "\n".join(f"- {g['requirement']}: {g['reason']}" for g in gaps) if gaps else ""


def _gap_sec(gaps: list[dict]) -> str:
    """Earlier gaps for the agent's prompt. Nothing without gaps, so that recorded prompts stay the same (D50)."""
    return _sec("Declared gaps", "\n".join(f"- {g['requirement']}: {g['reason']}" for g in gaps)) if gaps else ""


def _merge_gaps(old: list[dict], declared: list, resolved: list[str]) -> list[dict]:
    """An earlier gap stays until the agent names its id in `resolved`; one declared again gets the new reason. An
    answer about a small change says nothing about the other gaps (D50)."""
    by_id = {g["requirement"]: g for g in old if g["requirement"] not in resolved}
    return list((by_id | {g.requirement: g.model_dump() for g in declared}).values())


def verification_line(verdicts: dict[str, str]) -> str:
    """'Requirements verified: 5 of 8 (2 no test, 1 not met)' (D47)."""
    counts = {v: list(verdicts.values()).count(v) for v in ("failing", "no test", "partly tested", "not met")}
    rest = ", ".join(f"{n} {v}" for v, n in counts.items() if n)
    return (f"Requirements verified: {list(verdicts.values()).count('verified')} of {len(verdicts)}"
            + (f" ({rest})" if rest else ""))


def _sec(title: str, body: str) -> str:
    return f"## {title}\n{body.strip() or '(none)'}\n\n"


def _mentions(source: str, text: str) -> bool:
    """True if `text` appears in `source` as a whole word: UC-1 is not part of UC-10, Item not of TodoItem."""
    return bool(text) and re.search(rf"(?<!\w){re.escape(text)}(?!\w)", source) is not None


def _place(path: str, folder: str) -> str:
    """Where a generated file goes: agents sometimes leave out the folder (`app/main.py`, `Dockerfile`)."""
    p = path.strip().replace("\\", "/").removeprefix("./")
    return p if p.startswith(folder + "/") else f"{folder}/{p}"


def _diagram_id(name: str) -> str:
    return name.strip().replace("\\", "/").split("/")[-1].removesuffix(".mmd")


def _first_line(text: str) -> str:
    line = next((x.strip() for x in text.splitlines() if x.strip()), "")
    return line[:200] + ("…" if len(line) > 200 else "")


def _empty(output) -> bool:
    """An answer whose text is its main result, but the text is empty: the model ran out of steam. Seen with
    DeepSeek in P1, where an empty answer with one invented requirement replaced a detailed description.
    (Answers that carry files, like code, are not asked again for an empty message: they are long and costly.)"""
    if not isinstance(output, (requirements.RequirementsResult, tester.FailureAnalysis, reviewer.DesignReview,
                               maintenance.ImpactAnalysis)):
        return False
    texts = [getattr(output, name, None) for name in ("message", "cause", "summary")]
    return any(t is not None and _blank(str(t)) for t in texts)


def _shorten(text: str, limit: int = 15000) -> str:
    """Long pytest output: its start (the first tracebacks) and its end (the summary of every failure)."""
    if len(text) <= limit:
        return text
    return f"{text[:limit * 2 // 3]}\n\n[... {len(text) - limit} characters left out ...]\n\n{text[-limit // 3:]}"


def _blank(text: str) -> bool:
    """Empty, or a placeholder the model left in: "", "...", "placeholder". All three were seen in real runs."""
    return bool(PLACEHOLDER.fullmatch(text.strip()))


def _worse(after: TestReport, before: TestReport) -> bool:
    """A change made the tests worse: fewer pass, or nothing runs any more."""
    return after.passed < before.passed or (after.broken and not before.broken)


def _check_summary(problems: list[str], corrected: bool) -> str:
    tried = " after one automatic correction" if corrected else ""
    if not problems:
        return f"✅ Design check passed{tried}."
    return (f"⚠️ Design check: {len(problems)} problem(s) remain{tried}. You can ask for a fix or approve anyway.\n"
            + "\n".join(f"- {p}" for p in shorten(problems)))


def explain_error(e: Exception) -> str:
    """An error as the developer sees it: what happened, and what they can do about it."""
    name, text = type(e).__name__, str(e)
    low = text.lower()
    if "budget" in low or "403" in text:
        hint = ("The OpenRouter daily budget of the course is used up; it resets at 00:00 UTC (01:00 in St. Gallen). "
                "Steps that were recorded before still work in mock mode (`AISE_MOCK=1`).")
    elif "OPENROUTER_API_KEY" in text:
        hint = "Add the OpenRouter key to `.env` (see `.env.example`), or start in mock mode (`AISE_MOCK=1`)."
    elif text.startswith("Mock mode"):
        hint = ("Mock mode replays only recorded steps: use the same messages and buttons, in the same order, as "
                "in the recorded run, or run this step once with the real model.")
    elif name == "ModelBehaviorError":
        hint = "The model's answer did not fit the expected structure, twice. Try again, or say it differently."
    elif name == "MaxTurnsExceeded":
        hint = "The agent needed too many tool calls and was stopped. Try a smaller request."
    elif "429" in text or name == "RateLimitError":
        hint = "OpenRouter rate limit: wait a minute and try again."
    elif name in ("APIConnectionError", "APITimeoutError", "ModelTimeoutError", "ConnectError", "TimeoutError"):
        hint = "The model could not be reached. Check the network and try again."
    else:
        hint = ""
    return f"⚠️ {name}: {text[:600]}" + (f"\n\n{hint}" if hint else "")


def action(fn):
    """Log the result of a developer action in the chat and turn exceptions into readable messages."""
    @functools.wraps(fn)
    def wrapper(self: "Orchestrator", *args, **kwargs) -> str:
        try:
            reply = fn(self, *args, **kwargs)
        except Exception as e:  # shown to the developer instead of crashing the UI
            reply = explain_error(e)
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
        self._steps: list[dict] = []        # LLM runs since the last chat message, attached to the next answer (D51)

    # ------------------------------------------------------------------ public API
    def save(self) -> None:
        self.ws.state_path.write_text(self.state.model_dump_json(indent=2), encoding="utf-8")
        self.graph.save(self.ws.trace_path)
        if self.ws.read("requirements.md").strip():
            self.ws.write("README.md", self.readme())

    def readme(self) -> str:
        """README.md of the generated project: what it is, how to start and test it, the requirements with their
        verification, the folders. Written by plain code from the artefacts after every action, no LLM (D54)."""
        name = re.sub(r"^\d+-", "", self.showcase)
        out = [f"# {name}", "", "Generated with aise. This file is written from the project's artefacts after every "
               "step; edit the artefacts, not this file.", ""]
        asked = next((m.content for m in self.state.chat if m.role == "user" and not m.agent
                      and m.phase == Phase.REQUIREMENTS), "")
        if asked:
            first = asked.strip().split("\n\n")[0]
            out += ["## What it is", "", "What the developer asked for:", "",
                    "> " + (first[:600] + " …" if len(first) > 600 else first).replace("\n", "\n> "), ""]
        start = []
        if self.ws.read("deploy/run.sh"):
            start.append("- Without Docker: `./deploy/run.sh`")
        if self.ws.read("deploy/docker-compose.yml"):
            start.append("- With Docker: `docker compose -f deploy/docker-compose.yml up --build`")
        elif self.ws.read("deploy/Dockerfile"):
            start.append(f"- With Docker: `docker build -f deploy/Dockerfile -t {name} .` and then "
                         f"`docker run --rm -it {name}`")
        if self.state.run_command:
            start.append(f"- From the source: `PYTHONPATH=src {self.state.run_command}`")
        if start:
            out += ["## Start", "", "Run these commands from this folder.", "", *start, ""]
            if self.state.how_to_run.strip():
                out += ["What the DeployerAgent says about running it:", "", self.state.how_to_run.strip(), ""]
        if self.ws.files("tests", "test_*.py"):
            report = self.state.test_report
            out += ["## Tests", "", "`PYTHONPATH=src python -m pytest -q tests`", ""]
            if report:
                out += [f"Last run in aise: {report.passed} passed, {report.failed + report.errors} failing, "
                        f"{report.total} in all.", ""]
        if reqs := parse_requirements(self.ws.read("requirements.md")):
            verdicts = self.verification()
            out += ["## Requirements", "", *([verification_line(verdicts), ""] if verdicts else []),
                    "| Id | Priority | Status | Requirement |", "|---|---|---|---|"]
            for r in reqs:
                text = r["text"] if len(r["text"]) <= 140 else r["text"][:140].rsplit(" ", 1)[0] + " …"
                out.append(f"| {r['id']} | {r.get('priority', '')} | {verdicts.get(r['id'], '')} | "
                           f"{text.replace('|', '/')} |")
            out += ["", "The full text is in [requirements.md](requirements.md).", ""]
        folders = [("requirements.md", "the requirements, numbered REQ-1, REQ-2, …"),
                   ("design/", "Mermaid diagrams (use cases, classes, sequences) and the design index"),
                   ("src/", "the code; every file names the requirements it implements in `# Implements:`"),
                   ("tests/", "pytest tests named `test_req_<n>_…` after the requirement they test"),
                   ("deploy/", "start script and Docker files"),
                   ("tickets/", "maintenance tickets with their impact analysis and diff"),
                   ("trace.json", "the trace from each requirement to design, code and tests")]
        out += ["## Folders", ""] + [f"- `{f}`: {what}" for f, what in folders
                                     if (self.ws.root / f).is_file() or self.ws.files(f.rstrip("/"))] + [""]
        return "\n".join(out)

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

    def missing_for_approval(self) -> str:
        """Why the current phase cannot be approved yet ('' if it can). Every later phase builds on this one."""
        phase = self.state.phase
        if phase == Phase.REQUIREMENTS and not parse_requirements(self.ws.read("requirements.md")):
            return ("there are no requirements yet. Answer the agent's questions, or tell it to go ahead "
                    "with its own assumptions")
        if phase in (Phase.DESIGN, Phase.REFINEMENT) and not self._drift_diagrams():
            return "there is no class diagram yet"
        if phase == Phase.CODE and not self.ws.files("src", "*.py"):
            return "there is no code yet"
        if phase == Phase.TEST and not self.ws.files("tests", "test_*.py"):
            return "there are no tests yet"
        if phase == Phase.DEPLOY and not self.ws.files("deploy"):
            return "there are no deployment artefacts yet"
        return ""

    @action
    def approve(self) -> str:
        phase = self.state.phase
        self._last_agent = "Orchestrator"
        if missing := self.missing_for_approval():
            return f"{NOT_APPROVED} {phase}: {missing}."
        if phase == Phase.REQUIREMENTS:
            self._sync_requirements(parse_requirements(self.ws.read("requirements.md")))
        if phase not in self.state.approved:
            self.state.approved.append(phase)
        self._record_basis(phase)
        note = ""
        if self.settings.autocommit:
            note = " (" + commit_as_agent(self.ws.root, PHASE_AGENT[phase], f"{self.showcase}: {phase} approved") + ")"
        i = PHASES.index(phase)
        if i + 1 < len(PHASES):
            self.state.phase = PHASES[i + 1]
        return f"✅ {phase} approved{note}. Now: {self.state.phase}."

    def stale_phases(self) -> list[Phase]:
        """Approved phases whose inputs changed since they were approved or last generated (D48): a later edit of
        the requirements, the design or the code, by an agent, a ticket or the developer's hand."""
        return [p for p in PHASES if p in self.state.approved and p in self.state.basis
                and self.state.basis[p] != self._fingerprint(UPSTREAM[p])]

    def _fingerprint(self, areas: tuple[str, ...]) -> str:
        files = sorted((f, c) for f, c in self._artefacts().items() if f.startswith(areas))
        return hashlib.sha256(json.dumps(files).encode()).hexdigest()[:16]

    def _record_basis(self, *phases: Phase) -> None:
        """The phase is now built from the current state of its inputs: approved again, or generated anew. Writers
        call it only when the agent returned files: an answer with questions only changes nothing (D48)."""
        for p in phases:
            if p in UPSTREAM:
                self.state.basis[p] = self._fingerprint(UPSTREAM[p])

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

    def design_index(self) -> dict:
        return self._design_index()

    def drift_report(self) -> DriftReport:
        """Class diagram against the code, for the UI (no LLM, nothing logged)."""
        return self._drift()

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
        if report.exit_code == 5:                       # nothing collected: no LLM call can explain a missing test
            return "No test was collected, so there is nothing to analyse. Generate the tests first."
        # only files of this project: a report from before D41 may name files relative to the repository
        failing_files = sorted({c.file for c in report.cases if c.outcome in ("failed", "error")
                                and not c.file.startswith("/") and ".." not in c.file
                                and (self.ws.root / c.file).is_file()})
        failing_files += [f for f in self.ws.files("tests", "conftest.py") if f not in failing_files]
        tests = "\n\n".join(f"### {f}\n{self.ws.read(f)}" for f in failing_files if self.ws.read(f))
        a, sc = self._produce(tester.build_analyst(), _sec("pytest output", _shorten(report.output))
                              + self._ctx(code=True) + (_sec("Failing test files and conftest", tests) if tests else ""),
                              "submit_analysis", "runs the tests with the proposed fix in a copy of the project",
                              lambda x: self._fix_problems(x, report))
        if _blank(a.cause) and _blank(a.message):
            self.state.pending_fix = []
            return "⚠️ The TestAnalyst gave no usable answer, even when asked twice. Analyse again, or fix it by hand."
        self.state.pending_fix = [f.model_dump() for f in a.fix if not _blank(f.content)]
        files = ", ".join(f["path"] for f in self.state.pending_fix) or "none"
        return (f"**Cause ({a.culprit}):** {a.cause}\n\n{a.message}\n\nProposed changes: {files}. Apply the fix to "
                "re-run the tests." + (f"\n\n{sc.summary(list_problems=True)}" if sc else ""))

    def _fix_problems(self, a, before: TestReport) -> list[str]:
        """submit_analysis: the proposed fix is applied to a temporary copy of the project and the tests run there,
        so the TestAnalyst sees whether its fix works before the developer does (P5: propose a fix, re-run)."""
        problems = []
        if _blank(a.cause) or _blank(a.message):
            problems.append("`cause` and `message` must explain the failure in plain words")
        fix = {f.path.strip(): f.content for f in a.fix if not _blank(f.content)}
        if not fix:
            if a.culprit != "requirement":
                problems.append(f"you blame the {a.culprit} but propose no change: return the complete new content of "
                                "every file to change")
            return problems
        with self.ws.sandbox(fix) as root:
            after = run_pytest(root)
        if after.broken:
            problems.append(f"with your fix no test runs any more: {explain(after)}")
        elif not after.ok:
            still = after.failing()
            worse = f" (before your fix {before.passed} passed)" if _worse(after, before) else ""
            problems.append(f"with your fix {after.passed} test(s) pass and {len(still)} still fail{worse}: "
                            f"{', '.join(still[:8])}. pytest output:\n{_shorten(after.output, 3000)}")
        return problems

    @action
    def apply_fix(self) -> str:
        if not self.state.pending_fix:
            return "No fix pending."
        before_report = self.state.test_report
        before = {f["path"]: self.ws.read(f["path"]) if (self.ws.root / f["path"]).exists() else None
                  for f in self.state.pending_fix}
        for f in self.state.pending_fix:
            self.ws.write(f["path"], f["content"])
        self.state.pending_fix = []
        self._relink_code()
        self._relink_tests()
        reply = "Fix applied. " + self._run_tests()
        after = self.state.test_report
        if before_report and _worse(after, before_report):
            # The orchestrator checks what an agent proposes: a fix that breaks more than it repairs is undone.
            for path, text in before.items():
                if text is None:
                    (self.ws.root / path).unlink(missing_ok=True)
                else:
                    self.ws.write(path, text)
            self._relink_code()
            self._relink_tests()
            undone = self._run_tests()
            self._last_agent = "TestRunner"
            return (f"⚠️ The proposed fix made the tests worse ({before_report.passed} passed before, "
                    f"{after.passed} passed and {after.failed + after.errors} failing after), so it was undone.\n\n"
                    f"{reply}\n\n**After undoing the fix:** {undone}")
        if self.state.injected_bug and after.ok:
            self.state.injected_bug = None                   # the fix repaired the injected bug
        return reply

    @action
    def check_drift(self) -> str:
        self._last_agent = "DriftCheck"
        return self._drift().summary()

    @action
    def sync_design_from_code(self) -> str:
        report = self._drift()
        reply = self._design(f"The code was edited by hand. Update the design so it matches the code.\n"
                             f"Drift:\n{report.summary()}\n\n" + _sec("Code", self.ws.snapshot("src", "*.py")))
        if self._drift().in_sync:
            self._record_basis(Phase.CODE)          # the design now follows the code, so the code is current (D48)
        return f"{reply}\n\n**Drift check afterwards:** {self._drift().summary()}"

    @action
    def sync_code_from_design(self) -> str:
        report = self._drift()
        reply = self._code(f"The code diverged from the approved design. Change the code to match the design.\n"
                           f"Drift:\n{report.summary()}")
        if self.ws.files("tests", "test_*.py"):
            reply += "\n\n" + self._run_tests()
        return reply

    def edit_file(self, path: str, content: str) -> None:
        """The developer edited an artefact by hand in the UI. The trace graph follows the annotations, so the
        edit is picked up like generated code; drift and the design check show what no longer matches."""
        self.ws.write(path, content)
        if path.startswith("design/"):
            self._relink_design()
        elif path.startswith("src/"):
            self._relink_code()
        elif path.startswith("tests/"):
            self._relink_tests()
        if self.state.phase != Phase.REQUIREMENTS:    # the P1 prompt contains its whole chat (mock replay)
            self._say("user", f"✏️ Edited `{path}` by hand.", agent=HAND_EDIT)
        self.save()

    @action
    def apply_ticket(self) -> str:
        """Every step of the pending ticket that is left, at once (scripts and "Apply all steps")."""
        t, why = self._ticket_to_apply()
        if not t:
            return why
        self._ticket_begin(t)
        while self._ticket_next(t):
            self._ticket_step(t)
        return self._ticket_finish(t)

    @action
    def apply_ticket_step(self) -> str:
        """The next step of the pending ticket only, one artefact in the order of the phases (D53). The developer
        looks at what it changed and then applies the next step, or discards the ticket, which undoes every step."""
        t, why = self._ticket_to_apply()
        if not t:
            return why
        self._ticket_begin(t)
        artefact = self._ticket_next(t)
        log, reply = self._ticket_step(t)
        plan = self._ticket_plan(t)
        if not (nxt := self._ticket_next(t)):
            return self._ticket_finish(t)
        said = f"\n\n**{ARTEFACT_AGENT[artefact]}:** {reply}" if reply and not log[0].startswith("⚠️") else ""
        return (f"{t['id']} step {plan.index(artefact) + 1} of {len(plan)}: {artefact}\n\n" + "\n\n".join(log)
                + said + f"\n\nCheck the change. Next: **{nxt}**. Apply the next step, or discard the ticket "
                "to undo every change it made.")

    def ticket_progress(self) -> tuple[list[str], list[str]]:
        """The steps of the pending ticket and the ones already applied, for the UI."""
        t = self.state.pending_ticket
        return (self._ticket_plan(t), list(t.get("done", []))) if t else ([], [])

    def _ticket_to_apply(self) -> tuple[dict | None, str]:
        t = self.state.pending_ticket
        if not t:
            return None, "No ticket pending."
        if not t["analysis"]["changes"]:
            return None, f"Nothing to apply: {t['id']} has no impact analysis yet. Write more about it, or discard it."
        return t, ""

    @staticmethod
    def _ticket_plan(t: dict) -> list[str]:
        """The artefacts the impact analysis names, in the order of the phases."""
        return [a for a in ARTEFACT_AREA if any(c["artefact"] == a for c in t["analysis"]["changes"])]

    def _ticket_next(self, t: dict) -> str:
        return next((a for a in self._ticket_plan(t) if a not in t.get("done", [])), "")

    def _ticket_begin(self, t: dict) -> None:
        """Before the first step: what the project looks like, to show what the ticket changed and to undo it."""
        if "done" in t:
            return
        t.update(done=[], log=[], design_changed=False, known=sorted(self.graph.nodes),
                 before=self._artefacts(), graph=self.graph.model_dump(mode="json"),
                 state=self.state.model_dump(mode="json", include=TICKET_UNDO))

    def _ticket_step(self, t: dict) -> tuple[list[str], str]:
        """One artefact of the ticket: the agent of its phase changes it. Returns the log lines and its answer."""
        artefact, changes = self._ticket_next(t), t["analysis"]["changes"]
        instruction = (f"Apply ticket {t['id']}: {t['text']}\n\nImpact analysis:\n"
                       + "\n".join(f"- {c['artefact']} {c['ids']}: {c['description']}" for c in changes))
        steps = {"requirements": lambda: self._requirements(instruction, history=False, named=t["text"]),
                 "design": lambda: self._design(instruction),
                 # the code has to follow the design only if this ticket changed the design
                 "code": lambda: self._code(instruction, follow_design=t["design_changed"]),
                 "tests": lambda: self._tests(instruction), "deployment": lambda: self._deploy(instruction)}
        ahead = self._artefacts()
        reply = steps[artefact]()
        now = self._artefacts()
        where = ARTEFACT_AREA[artefact]
        t["done"].append(artefact)
        if not any(ahead.get(f) != now.get(f) for f in ahead.keys() | now.keys() if f.startswith(where)):
            # the agent answered (e.g. with questions) without changing anything: say so, never claim it
            log = [f"⚠️ {artefact} NOT changed: the {ARTEFACT_AGENT[artefact]} changed no file in {where}"
                   + (f". It answered: {_first_line(reply)}" if reply else "")]
        else:
            t["design_changed"] |= artefact == "design"
            log = [f"✔ {artefact} updated ({ARTEFACT_AGENT[artefact]})"]
            if artefact == "design" and self.state.design_problems:
                log.append(f"⚠️ design check: {len(self.state.design_problems)} problem(s) remain")
            changed = sorted(f for f in ahead.keys() | now.keys() if ahead.get(f) != now.get(f))
            log.append("Files changed in this step: " + ", ".join(changed))
        t["log"] += [line for line in log if not line.startswith("Files changed in this step")]
        self._last_agent = "Orchestrator"
        return log, reply

    def _ticket_finish(self, t: dict) -> str:
        """After the last step: checks, tests, drift, trace links, the diff and the resolution of the ticket."""
        log, before, known = list(t["log"]), t["before"], set(t["known"])
        if self.ws.files("design", "*.mmd") and (problems := self._check_design()):
            # e.g. a new requirement that no design element realizes: the propagation stopped somewhere
            log.append(f"⚠️ design check after the ticket: {len(problems)} problem(s): " + "; ".join(shorten(problems, 5)))
        if self.ws.files("tests", "test_*.py"):
            log.append(self._run_tests())
        log.append(self._drift().summary())
        after = self._artefacts()
        changed = sorted(f for f in before.keys() | after.keys() if before.get(f) != after.get(f))
        # Links the analysis could not make yet: what the ticket created (a requirement, use case, test ...) and
        # the source files it changed, which the analysis may not have named
        for i in {i for c in t["analysis"]["changes"] for i in c["ids"]} | set(changed) | (set(self.graph.nodes) - known):
            if i in self.graph.nodes and i != t["id"]:
                self.graph.link(t["id"], i, "changes")
        log.append("**Files changed:** " + (", ".join(changed) or "none"))
        diff = "".join("".join(difflib.unified_diff(before.get(f, "").splitlines(keepends=True),
                                                    after.get(f, "").splitlines(keepends=True), f"a/{f}", f"b/{f}"))
                       for f in changed)
        self.ws.write(f"tickets/{t['id']}.diff", diff)
        self.ws.write(f"tickets/{t['id']}.md", self.ws.read(f"tickets/{t['id']}.md") + "\n## Resolution\n" + "\n\n".join(log) + "\n")
        self.state.pending_ticket = None
        self._last_agent = "Orchestrator"
        return f"{t['id']} propagated:\n\n" + "\n\n".join(log)

    def discard_ticket(self) -> None:
        """Drop the pending ticket. Steps already applied are undone: files, trace and checks as before (D53)."""
        if t := self.state.pending_ticket:
            undone = ""
            if t.get("done"):
                before = t["before"]
                for f in set(self._artefacts()) - set(before):
                    (self.ws.root / f).unlink(missing_ok=True)
                for f, content in before.items():
                    self.ws.write(f, content)
                    if f.endswith(".sh"):
                        (self.ws.root / f).chmod(0o755)
                self.graph = TraceGraph.model_validate(t["graph"])
                restored = State.model_validate({**self.state.model_dump(mode="json"), **t["state"]})
                for field in TICKET_UNDO:
                    setattr(self.state, field, getattr(restored, field))
                undone = f" Undone: {', '.join(t['done'])}."
            self.ws.write(f"tickets/{t['id']}.md", self.ws.read(f"tickets/{t['id']}.md")
                          + f"\n## Discarded by the developer\n{undone.strip()}\n")
            self.state.pending_ticket = None
            self._say("user", f"Discarded {t['id']}.{undone}", agent=BUTTON)
            self.save()

    # ------------------------------------------------------------------ C7: injected bugs
    def bug_candidates(self) -> list[mutation.Mutant]:
        """Places where one flipped operator makes a plausible bug in the generated code (no LLM)."""
        return mutation.find_mutants(self.ws.root, self.ws.files("src", "*.py"))

    @action
    def inject_bug(self, index: int) -> str:
        """Put one deterministic bug into the code and run the tests. The bug stays, so that the developer can
        ask the TestAnalyst for the cause and a fix, or undo it."""
        self._last_agent = "BugInjector"
        if self.state.injected_bug:
            return "A bug is already injected. Fix it or undo it first."
        if not (green := self._green()).ok:
            return f"⚠️ Inject a bug only into green tests, otherwise nothing can be learned from it. {green.text}"
        candidates = self.bug_candidates()
        if not 0 <= index < len(candidates):
            return "No such place for a bug."
        m = candidates[index]
        self.ws.write(m.path, m.apply(self.ws.read(m.path)))
        self.state.injected_bug = m.model_dump()
        report = self._run_tests()
        verdict = (f"The tests catch it: {', '.join(self.state.test_report.failing()[:5]) or 'errors'} fail. "
                   "Analyse the failures to let the TestAnalyst find the cause, or undo the bug."
                   if not self.state.test_report.ok else
                   "⚠️ No test catches this bug: the tests miss this behaviour.")
        self._last_agent = "BugInjector"
        return f"🐞 Injected a bug in `{m.path}` line {m.line}:\n`{m.before.strip()}` → `{m.after.strip()}`\n\n{report}\n\n{verdict}"

    @action
    def undo_bug(self) -> str:
        self._last_agent = "BugInjector"
        if not (b := self.state.injected_bug):
            return "No injected bug to undo."
        m = mutation.Mutant(**b)
        lines = self.ws.read(m.path).splitlines(keepends=True)
        for i, line in enumerate(lines):
            if line.rstrip("\r\n") == m.after:
                lines[i] = line.replace(m.after, m.before, 1)
                break
        else:
            self.state.injected_bug = None
            return "The injected line is no longer in the code; it was already fixed."
        self.ws.write(m.path, "".join(lines))
        self.state.injected_bug = None
        reply = f"Bug removed from `{m.path}` line {m.line}. " + self._run_tests()
        self._last_agent = "BugInjector"
        return reply

    @action
    def mutation_check(self, limit: int = 10) -> str:
        """Inject up to `limit` bugs one at a time (each is undone at once) and count how many the tests catch."""
        self._last_agent = "BugInjector"
        if self.state.injected_bug:
            return "Undo the injected bug first."
        mutants = mutation.spread(self.bug_candidates(), limit)
        if not mutants or not self.ws.files("tests", "test_*.py"):
            return "Needs code and tests first."
        if not (green := self._green()).ok:
            # With failing or uncollectable tests every mutant would look "caught".
            return f"⚠️ The mutation check needs green tests first. {green.text}"
        results = [(m, mutation.run_with_mutant(self.ws.root, m, lambda: run_pytest(self.ws.root))) for m in mutants]
        text = mutation.report_markdown(results)
        self.ws.write("tests/mutation-report.md", text)
        self._run_tests()                                       # the report shown in the UI is the clean code again
        self._last_agent = "BugInjector"
        missed = [m for m, r in results if mutation.verdict(r) == "missed"]
        summary = text.splitlines()[0]
        if missed:
            summary += "\n\nNot caught:\n" + "\n".join(f"- `{m.label}`" for m in missed)
        return summary + "\n\nThe whole report is in the Tests tab (tests/mutation-report.md)."

    # ------------------------------------------------------------------ P6: does the deployment work?
    def deployment_problems(self) -> list[str]:
        """Static check of deploy/ (no LLM, nothing is started). The UI shows it on every render."""
        return deploy_check.check_deployment(self.ws.root)

    @action
    def smoke_test(self) -> str:
        """Start the app with the generated deploy/run.sh, as a user would."""
        self._last_agent = "DeployCheck"
        r = deploy_check.smoke_run(self.ws.root)
        self.state.smoke = r.model_dump()
        icon = "✅" if r.ok else "❌"
        return f"{icon} `deploy/run.sh` {r.summary}.\n\n```\n{r.output[-1500:].strip() or '(no output)'}\n```"

    @action
    def build_image(self) -> str:
        self._last_agent = "DeployCheck"
        r = deploy_check.docker_build(self.ws.root, f"aise-{self.showcase.lower()}")
        return f"{'✅' if r.ok else '❌'} {r.summary}." + (f"\n\n```\n{r.output[-1500:].strip()}\n```" if r.output else "")

    @action
    def check_docker(self) -> str:
        """Build the image, start the stack in Docker and ask the app over HTTP, then remove it all (D43). Runs on
        a copy of the project, so that a container cannot write into it."""
        self._last_agent = "DeployCheck"
        with self.ws.sandbox({}) as root:
            r = docker_check.docker_check(root, self.showcase)
        self.state.docker = r.model_dump()
        icon = "✅" if r.ok else "❌" if r.available else "ℹ️"
        return f"{icon} Docker check: {r.summary}." + (f"\n\n```\n{r.output[-1500:].strip()}\n```" if r.output else "")

    def stats(self) -> dict[str, int]:
        """Size of the showcase and the LLM work it took, for the comparison of the showcases (C6)."""
        calls = [json.loads(line) for line in self.ws.read("llm_calls.jsonl").splitlines() if line.strip()]
        src = self._source_files()
        report = self.state.test_report
        return {
            "requirements": len(self.graph.of_kind("requirement")),
            "use cases": len(self.graph.of_kind("use_case")),
            "classes": len(self.graph.of_kind("class")),
            "diagrams": len(self.ws.files("design", "*.mmd")),
            "source files": len(src),
            "lines of code": sum(len(self.ws.read(f).splitlines()) for f in src),
            "tests": report.total if report else 0,
            "tests passing": report.passed if report else 0,
            "tests linked to a requirement": len(self.graph.of_kind("test")),
            "requirements verified": list(self.verification().values()).count("verified"),     # D47
            "tickets": self.state.ticket_count,
            "phases out of date": len(self.stale_phases()),                       # D48
            "LLM calls": len(calls),
            "failed LLM calls": sum(1 for c in calls if c.get("error")),
            "self-checks": sum(1 for c in calls if c.get("submissions")),          # D40
            "self-checks with a second answer": sum(1 for c in calls if c.get("submissions", 0) >= 2),
            "LLM seconds": round(sum(c.get("seconds", 0) for c in calls)),
            "tokens": sum(c.get("input_tokens", 0) + c.get("output_tokens", 0) for c in calls),
        }

    # ------------------------------------------------------------------ phase handlers
    def _requirements(self, text: str, history: bool = True, named: str | None = None) -> str:
        """P1, also for tickets. `named` is the developer's own text: only a requirement id named there may be
        removed (D45). For a ticket that is the ticket text, not the impact analysis, which lists ids of every
        artefact the ticket touches."""
        named = text if named is None else named
        convo = "\n".join(f"{m.role}: {m.content}" for m in self.state.chat
                          if m.phase == Phase.REQUIREMENTS) if history else text
        agent = requirements.build_agent()
        prompt = _sec("Conversation", convo) + _sec("Current requirements.md", self.ws.read("requirements.md"))
        r, sc = self._produce(agent, prompt, "submit_requirements", "complete list, unique ids",
                              lambda a: self._requirements_problems(a, text, named))
        points = len(NUMBERED.findall(text))
        if self._may_correct(sc) and r.requirements and len(r.requirements) < points:
            # Seen with DeepSeek: "full list below" with 1 requirement for 5 numbered answers. Asked again once.
            r = self._run(agent, prompt + _sec("Check", f"Your list has {len(r.requirements)} requirement(s), but the "
                                               f"developer's last message has {points} numbered points. Return the "
                                               "complete list: every point leads to at least one requirement."))
        kept = []
        if r.requirements:
            reqs, kept = _merge_requirements(parse_requirements(self.ws.read("requirements.md")),
                                             [q.model_dump() for q in r.requirements], named)
            self.ws.write("requirements.md", render_requirements(reqs))
            self._sync_requirements(reqs)
        out = [r.message]
        if kept:
            out.append(f"⚠️ The answer left out {len(kept)} requirement(s) you did not ask to remove; they were kept: "
                       + ", ".join(kept) + ". To remove a requirement, name its id.")
        if r.questions:
            out.append("**Questions:**\n" + "\n".join(f"{i}. {q}" for i, q in enumerate(r.questions, 1)))
        if r.assumptions:
            out.append("**Assumptions:**\n" + "\n".join(f"- {a}" for a in r.assumptions))
        if sc:
            out.append(sc.summary(list_problems=True))
        return "\n\n".join(out)

    def _requirements_problems(self, r, text: str, named: str | None = None) -> list[str]:
        """submit_requirements: a message for the developer, a complete list (D35), unique ids."""
        problems = []
        if _blank(r.message):
            problems.append("`message` is empty: tell the developer in one or two sentences what you did")
        points = len(NUMBERED.findall(text))
        if r.requirements and len(r.requirements) < points:
            problems.append(f"your list has {len(r.requirements)} requirement(s), but the developer's last message has "
                            f"{points} numbered points: return the complete list, every point leads to at least one "
                            "requirement")
        ids = [q.id for q in r.requirements]
        if dup := sorted({i for i in ids if ids.count(i) > 1}):
            problems.append(f"requirement ids used more than once: {', '.join(dup)}")
        if r.requirements and (gone := _dropped(parse_requirements(self.ws.read("requirements.md")),
                                                 [q.model_dump() for q in r.requirements],
                                                 text if named is None else named)):
            problems.append(f"{len(gone)} requirement(s) of the current list are missing: {', '.join(gone[:15])}"
                            + (" ..." if len(gone) > 15 else "") + ". Return the complete list with every current "
                            "requirement; remove one only when the developer names its id")
        return problems

    def _design(self, text: str) -> str:
        """P2/P3. A question changes nothing; a change is written, checked and corrected at most once."""
        agent = design.build_agent()
        before = self._design_files()
        history = _sec("Recent conversation", self._history((Phase.DESIGN, Phase.REFINEMENT), agent.name, text))
        r, sc = self._produce(agent, self._ctx(design=True) + history + _sec("Developer", text), "submit_design",
                              "Mermaid structure, sequence calls against the class diagram, requirement coverage",
                              self._design_proposal_problems)
        if r.action == "answer" or not (r.diagrams or r.removed):
            return f"{r.message}\n\n{UNCHANGED}"

        fresh = r.action == "create"               # a new design replaces the rationale, a change adds to it
        self._write_design(r)
        problems, corrected, failed = self._check_design(), False, ""
        self.state.design_problems = problems      # recorded now: the correction call below may fail
        if problems and self._may_correct(sc):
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
        if sc:
            out.append(sc.summary())
        if failed:
            out.append(failed)
        return "\n\n".join(out)

    def _merged_design(self, r) -> tuple[dict, dict[str, str]]:
        """The design as it is after this answer, without writing it: design/index.json and every diagram's text."""
        for d in r.diagrams:                 # seen in a real run: ids like "design/classes.mmd" -> design/design/...
            d.id = _diagram_id(d.id)
        index = self._design_index()
        old = {d["id"]: d for d in index["diagrams"]}
        new = {d.id: {"id": d.id, "kind": d.kind, "title": d.title} for d in r.diagrams}
        # An update may return only the diagrams it touched: keep the others instead of deleting them.
        merged = {**old, **new} if r.action == "update" else new
        # A dropped or renamed diagram goes only when the agent names it in `removed`.
        for rid in (_diagram_id(x) for x in r.removed):
            if rid not in new:
                merged.pop(rid, None)
        texts = {i: self.ws.read(f"design/{i}.mmd") for i in merged}
        texts.update({d.id: d.mermaid.strip() + "\n" for d in r.diagrams})
        elements = [e.model_dump() for e in r.elements] or index["elements"]
        return {"diagrams": list(merged.values()), "elements": elements}, texts

    def _write_design(self, r) -> None:
        old = {d["id"] for d in self._design_index()["diagrams"]}
        index, texts = self._merged_design(r)
        for gone in old - {d["id"] for d in index["diagrams"]}:
            (self.ws.root / f"design/{gone}.mmd").unlink(missing_ok=True)
        for d in r.diagrams:
            self.ws.write(f"design/{d.id}.mmd", texts[d.id])
        self.ws.write("design/index.json", json.dumps(index, indent=2) + "\n")
        self._relink_design()
        self._record_basis(Phase.DESIGN, Phase.REFINEMENT)

    def _design_proposal_problems(self, r) -> list[str]:
        """submit_design: the design check (D16) on the design as it would be after this answer. A question
        (action answer) changes nothing, so there is nothing to check."""
        if r.action == "answer" or not (r.diagrams or r.removed):
            return []
        index, texts = self._merged_design(r)
        req_ids = [q["id"] for q in parse_requirements(self.ws.read("requirements.md"))]
        return check_design([(d["id"], d["kind"], texts.get(d["id"], "")) for d in index["diagrams"]],
                            index["elements"], req_ids)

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

    def _code(self, text: str, follow_design: bool = True) -> str:
        """P4, also for tickets and drift repair. The deterministic code check (syntax, `# Implements:` lines,
        drift against the class diagram) runs afterwards; problems go back to the CoderAgent once (as in D16).
        Drift counts as a problem only when the code has to follow the design; otherwise the developer chooses
        the direction of the repair (D6)."""
        agent = coder.build_agent()
        what = "syntax, `# Implements:` lines" + (", class diagram" if follow_design else "")
        gaps = _gap_sec(self.state.code_gaps)
        r, sc = self._produce(agent, self._ctx(design=True, code=True) + gaps + _sec("Developer", text), "submit_code",
                              what, lambda a: self._code_proposal_problems(a, follow_design))
        self.state.code_gaps = _merge_gaps(self.state.code_gaps, r.deviations, r.resolved)
        written = self._write_code(r)
        problems, corrected = self._code_problems(written, follow_design), False
        if problems and self._may_correct(sc):
            fix = ("An automatic check found these problems in your code. Fix them and return every file you "
                   "change.\n" + "\n".join(f"- {p}" for p in shorten(problems)))
            try:
                r2 = self._run(agent, self._ctx(design=True, code=True) + gaps + _sec("Developer", text)
                               + _sec("Problems to fix", fix))
            except Exception as e:                 # keep the first code and show its problems
                problems.append(f"the automatic correction could not run ({type(e).__name__})")
            else:
                corrected, r = True, r2
                self.state.code_gaps = _merge_gaps(self.state.code_gaps, r2.deviations, r2.resolved)
                written = sorted(set(written) | set(self._write_code(r2)))
                problems = self._code_problems(written, follow_design)
        tried = " after one automatic correction" if corrected else ""
        check = (f"✅ Code check passed{tried}: the code parses and every file is linked"
                 + (" and follows the class diagram." if follow_design else ".")
                 if not problems else f"⚠️ Code check: {len(problems)} problem(s) remain{tried}.\n"
                 + "\n".join(f"- {p}" for p in shorten(problems)))
        if not follow_design and not (drift := self._drift()).in_sync:
            check += ("\n\n⚠️ Code and class diagram differ; update the design from the code, or the code from "
                      "the design:\n" + drift.summary())
        if sc:
            check += f"\n\n{sc.summary()}"
        check += _gap_list("Not implemented as written, so not counted as met", self.state.code_gaps)
        return f"{r.message}\n\n**Files:** {', '.join(written) or 'none'}\n\n{check}\n\nRun: `{self.state.run_command}`"

    def _write_code(self, r) -> list[str]:
        written = []
        for f in r.files:
            path = _place(f.path, "src")
            self.ws.write(path, f.content)
            written.append(path)
        if not self.ws.read("src/app/__init__.py") and (self.ws.root / "src/app").exists():
            self.ws.write("src/app/__init__.py", "")
        if r.run_command:
            self.state.run_command = r.run_command
        self._relink_code()
        if r.files:
            self._record_basis(Phase.CODE)
        return written

    def _code_problems(self, written: list[str], follow_design: bool, root: Path | None = None) -> list[str]:
        """Plain code, no LLM: does the code parse, is every file linked to the trace, does it match the design?
        `root` is the project, or a temporary copy with an agent's proposal (D40)."""
        root = root or self.ws.root
        py = sorted(p.relative_to(root).as_posix() for p in (root / "src").rglob("*.py") if "__pycache__" not in p.parts)
        problems = syntax_errors(root, py)
        problems += [f"{f} has no `# Implements:` comment, so it is not linked to a requirement or class"
                     for f in written if f.endswith(".py") and not f.endswith("__init__.py")
                     and not IMPLEMENTS.search((root / f).read_text(encoding="utf-8"))]
        drift = detect_drift(self._drift_diagrams(), root / "src")
        if follow_design and not drift.in_sync and self.ws.files("design", "*.mmd"):
            problems += [f"code differs from the class diagram: {line}" for line in drift.summary().splitlines()]
        return problems

    def _code_proposal_problems(self, r, follow_design: bool) -> list[str]:
        """submit_code: the code check (D23) on a temporary copy of the project with the proposed files."""
        files = {_place(f.path, "src"): f.content for f in r.files}
        with self.ws.sandbox(files) as root:
            if (root / "src/app").exists() and not (root / "src/app/__init__.py").exists():
                (root / "src/app/__init__.py").write_text("", encoding="utf-8")     # as _write_code does
            return self._code_problems(sorted(files), follow_design, root)

    def _tests(self, text: str) -> str:
        tests_before = self._fingerprint(("tests/",))
        current = self.ws.snapshot("tests", "test_*.py") if self.ws.files("tests", "test_*.py") else ""
        gaps = _gap_sec(self.state.test_gaps)
        r, sc = self._produce(tester.build_agent(), self._ctx(design=True, code=True)
                              + (_sec("Current tests", current) if current else "") + gaps + _sec("Developer", text),
                              "submit_tests", "test names linked to requirements; pytest collects and starts them",
                              self._test_proposal_problems)
        for f in r.files:
            self.ws.write(_place(f.path, "tests"), f.content)
        if self._may_correct(sc) and not any(TEST_FN.search(self.ws.read(f)) or "def test_" in self.ws.read(f)
                                             for f in self.ws.files("tests", "test_*.py")):
            # Seen with DeepSeek: only a conftest.py. Asked again once, like the other checks.
            agent_note = "Your answer contained no test function in a tests/test_*.py file. Return the test files."
            r = self._run(tester.build_agent(), self._ctx(design=True, code=True)
                          + (_sec("Current tests", current) if current else "") + gaps + _sec("Developer", text)
                          + _sec("Problems to fix", agent_note))
            for f in r.files:
                self.ws.write(_place(f.path, "tests"), f.content)
        self._relink_tests()
        if r.files or self._fingerprint(("tests/",)) != tests_before:
            self._record_basis(Phase.TEST)
        self.state.test_gaps = _merge_gaps(self.state.test_gaps, r.gaps, r.resolved)
        return (f"{r.message}\n\n" + self._run_tests() + (f"\n\n{sc.summary(list_problems=True)}" if sc else "")
                + _gap_list("Not tested, or only partly, so not counted as verified", self.state.test_gaps))

    def _test_proposal_problems(self, suite) -> list[str]:
        """submit_tests: are there tests, do they parse, is every test named after its requirement (the trace links
        tests only by name, D5), has every functional must requirement a test (D49), and can pytest collect and
        start them? A failing assertion is no problem here:
        the test may have found a bug in the code."""
        files = {_place(f.path, "tests"): f.content for f in suite.files}
        with self.ws.sandbox(files) as root:
            tests = sorted(p.relative_to(root).as_posix() for p in (root / "tests").rglob("test_*.py")
                           if "__pycache__" not in p.parts)
            if not any("def test_" in (root / t).read_text(encoding="utf-8") for t in tests):
                return ["there is no test function in a tests/test_*.py file: return the test files"]
            if problems := syntax_errors(root, sorted(files)):
                return problems
            unlinked = [n for path, content in files.items() if path.endswith(".py")
                        for n in ANY_TEST_FN.findall(content) if not TEST_FN.search(f"def {n}")]
            if unlinked:
                problems.append(f"{len(unlinked)} test(s) are not named test_req_<n>_<what>, so they are linked to no "
                                f"requirement: {', '.join(unlinked[:8])}" + (" ..." if len(unlinked) > 8 else ""))
            tested = {f"REQ-{n}" for t in tests for _, n in TEST_FN.findall((root / t).read_text(encoding="utf-8"))}
            declared = ({g.requirement for g in suite.gaps} | {g["requirement"] for g in self.state.test_gaps}) \
                - set(suite.resolved)                                        # a declared gap is no missing test
            untested = [r["id"] for r in parse_requirements(self.ws.read("requirements.md"))
                        if r["kind"] == "functional" and r["priority"] == "must" and r["id"] not in tested | declared]
            if untested:                                                     # D49
                problems.append(f"{len(untested)} functional must requirement(s) have no test named test_req_<n>_<what>: "
                                + ", ".join(untested[:10]) + (" ..." if len(untested) > 10 else "")
                                + ". Add at least one test for each")
            report = run_pytest(root)
            if report.broken:
                problems.append(f"pytest cannot run the tests: {explain(report)}")
            elif errored := [c.name for c in report.cases if c.outcome == "error"]:
                problems.append(f"{len(errored)} test(s) cannot start (an error in a fixture, the setup or an import, "
                                f"not a failed assertion): {', '.join(errored[:8])}")
        return problems

    def _deploy(self, text: str) -> str:
        """P6. The static deployment check runs afterwards; problems go back to the DeployerAgent once."""
        agent = deployer.build_agent()
        ctx = (self._ctx(design=True, code=True) + _sec("Run command from the CoderAgent", self.state.run_command)
               + _sec("Current deployment", self.ws.snapshot("deploy")))
        r, sc = self._produce(agent, ctx + _sec("Developer", text), "submit_deployment",
                              "COPY sources and compose paths exist, scripts parse, a start command",
                              self._deploy_proposal_problems)
        self._write_deploy(r)
        problems, corrected = self.deployment_problems(), False
        if problems and self._may_correct(sc):
            fix = "An automatic check found these problems. Fix them and return all files.\n" + "\n".join(
                f"- {p}" for p in problems)
            try:
                r2 = self._run(agent, ctx + _sec("Developer", text) + _sec("Problems to fix", fix))
            except Exception as e:
                problems.append(f"the automatic correction could not run ({type(e).__name__})")
            else:
                corrected, r = True, r2
                self._write_deploy(r2)
                problems = self.deployment_problems()
        tried = " after one automatic correction" if corrected else ""
        check = (f"✅ Deployment check passed{tried}. Start the app to see it run." if not problems else
                 f"⚠️ Deployment check: {len(problems)} problem(s) remain{tried}.\n" + "\n".join(f"- {p}" for p in problems))
        if sc:
            check += f"\n\n{sc.summary()}"
        return f"{r.message}\n\n**How to run:**\n{r.how_to_run}\n\n{check}"

    def _deploy_proposal_problems(self, r) -> list[str]:
        """submit_deployment: the deployment check (D23) on a temporary copy of the project with the proposed files."""
        with self.ws.sandbox({_place(f.path, "deploy"): f.content for f in r.files}) as root:
            return deploy_check.check_deployment(root)

    def _write_deploy(self, r) -> None:
        for f in r.files:
            path = _place(f.path, "deploy")
            self.ws.write(path, f.content)
            if path.endswith(".sh"):
                (self.ws.root / path).chmod(0o755)
        if r.files:
            self._record_basis(Phase.DEPLOY)
        if r.how_to_run.strip():
            self.state.how_to_run = r.how_to_run

    def _ticket(self, text: str) -> str:
        """P7. A new ticket gets an impact analysis. While a ticket is pending, a message answers its questions:
        the same ticket is analysed again with the answer, instead of opening a second ticket."""
        if (pending := self.state.pending_ticket) and pending.get("done"):
            return (f"{pending['id']} is being applied step by step ({', '.join(pending['done'])} done). Apply the "
                    "next step, or discard the ticket to undo it, before you write about it again.")
        if pending:
            tid, full = pending["id"], f"{pending['text']}\n\nDeveloper: {text}"
            self.graph.remove(tid)                             # its old impact links
        else:
            self.state.ticket_count += 1
            tid, full = f"TICKET-{self.state.ticket_count}", text
        self.graph.add(tid, "ticket", full[:60])
        a, sc = self._produce(maintenance.build_agent(), _sec("Ticket", full) + self._ctx(design=True, code=True)
                              + _sec("Traceability matrix", self._matrix_text()), "submit_impact_analysis",
                              "a plan or a question, no placeholders", self._impact_problems)
        a.changes = [c for c in a.changes if not _blank(c.description)]
        if _blank(a.summary) or not (a.changes or a.questions):
            self.state.pending_ticket = {"id": tid, "text": full, "analysis": {**a.model_dump(), "changes": []}}
            self.ws.write(f"tickets/{tid}.md", f"# {tid}\n\n{full}\n\n## Impact analysis\nNone: the MaintenanceAgent "
                          "gave no usable answer.\n")
            return (f"⚠️ {tid}: the MaintenanceAgent gave no usable impact analysis, even when asked twice. "
                    "Write more about the ticket here to analyse it again, or discard it.")
        for c in a.changes:
            for i in c.ids:
                if i in self.graph.nodes:
                    self.graph.link(tid, i, "changes")
        plan = "\n".join(f"- **{c.artefact}** {', '.join(c.ids)}: {c.description}" for c in a.changes)
        self.ws.write(f"tickets/{tid}.md", f"# {tid} ({a.kind})\n\n{full}\n\n## Impact analysis\n{a.summary}\n\n{plan}\n")
        self.state.pending_ticket = {"id": tid, "text": full, "analysis": a.model_dump()}
        q = ("\n\n**Questions:**\n" + "\n".join(f"- {x}" for x in a.questions)) if a.questions else ""
        nxt = "Answer the questions here, or apply the ticket" if a.questions else "Apply the ticket"
        checked = f"\n\n{sc.summary(list_problems=True)}" if sc else ""
        return f"{tid}: {a.summary}\n\n{plan}{q}\n\n{a.message}{checked}\n\n{nxt} to propagate the changes."

    def _impact_problems(self, a) -> list[str]:
        """submit_impact_analysis: a plan or a question, and no placeholders (seen in real runs: "..." as the
        whole analysis, "REQ-..." as ids, D35)."""
        problems = []
        if _blank(a.summary) or _blank(a.message):
            problems.append("`summary` and `message` must say in plain words what the ticket changes")
        if not (a.changes or a.questions):
            problems.append("name the artefacts that change (requirements, design, code, tests, deployment, in this "
                            "order), or ask the developer a question")
        if empty := [c.artefact for c in a.changes if _blank(c.description)]:
            problems.append(f"changes without a description: {', '.join(empty)}")
        if bad := [i for c in a.changes for i in c.ids if _blank(i) or "..." in i or "…" in i]:
            problems.append(f"placeholder ids: {', '.join(bad)}. Use the exact ids from the traceability matrix, or "
                            "the id a new element will get")
        return problems

    # ------------------------------------------------------------------ helpers
    def _ctx(self, design: bool = False, code: bool = False) -> str:
        out = _sec("Approved requirements", self.ws.read("requirements.md"))
        if design:
            out += _sec("Current design", self.ws.snapshot("design", "*.mmd"))
            out += _sec("Current design elements", "\n".join(
                f"- {e['id']} ({e['kind']}) {e['name']}: realizes {', '.join(e['realizes']) or 'nothing'}"
                for e in self._design_index()["elements"]))
        if code:      # every source file, the front end too: an agent that never saw app.js rewrites it (D38)
            out += _sec("Current code", "\n\n".join(f"### {f}\n```\n{self.ws.read(f)}\n```"
                                                      for f in self._source_files()))
        return out

    def _matrix_text(self) -> str:
        """The traceability matrix as text, one requirement per line, for the MaintenanceAgent."""
        return "\n".join(f"- {r['id']}: design {', '.join(r['design']) or '-'}; files {', '.join(r['files']) or '-'}; "
                         f"tests {', '.join(t.split('::')[-1] for t in r['tests']) or '-'}" for r in self.graph.matrix())

    def _green(self) -> SimpleNamespace:
        """Run the tests now; ok if they all pass. Bug injection and the mutation check need this baseline."""
        text = self._run_tests()
        return SimpleNamespace(ok=self.state.test_report.ok, text=f"Current state: {text}")

    def _drift_diagrams(self) -> str:
        return "\n".join(text for f in self.ws.files("design", "*.mmd") if "classDiagram" in (text := self.ws.read(f)))

    def _run_tests(self) -> str:
        self._last_agent = "TestRunner"
        report = run_pytest(self.ws.root)
        self.state.test_report = report
        icon = "✅" if report.ok else "❌"
        msg = f"{icon} Tests: {report.passed} passed, {report.failed} failed, {report.errors} errors."
        if report.broken:
            msg += f"\n\nNo test ran: {explain(report)}."
        if failing := report.failing():
            msg += "\n\nFailing: " + ", ".join(failing[:6]) + (f" and {len(failing) - 6} more" if len(failing) > 6 else "")
        uncovered = self.graph.uncovered("requirement", "test")
        if uncovered:
            msg += f"\n\nRequirements without tests: {', '.join(uncovered)}"
        if verdicts := self.verification():
            msg += "\n\n" + verification_line(verdicts)
        return msg

    def verification(self) -> dict[str, str]:
        """Per requirement: verified (it has tests and all of them pass), failing, no test, partly tested (the
        TesterAgent declared a gap) or not met (the CoderAgent declared a deviation). Only verified counts (D47)."""
        report = self.state.test_report
        outcomes: dict[str, list[str]] = {}
        for c in report.cases if report else []:
            if c.requirement and c.outcome != "skipped":     # a skipped test shows nothing either way
                outcomes.setdefault(c.requirement, []).append(c.outcome)
        not_met = {g["requirement"] for g in self.state.code_gaps}
        partly = {g["requirement"] for g in self.state.test_gaps}
        verdicts = {}
        for node in self.graph.of_kind("requirement"):
            got = outcomes.get(node.id, [])
            verdicts[node.id] = ("not met" if node.id in not_met else "partly tested" if node.id in partly
                                 else "no test" if not got else "verified" if all(o == "passed" for o in got)
                                 else "failing")
        return verdicts

    def _drift(self) -> DriftReport:
        return detect_drift(self._drift_diagrams(), self.ws.root / "src")

    def _artefacts(self) -> dict[str, str]:
        """Every text artefact of the project, to show what a ticket changed."""
        out = {"requirements.md": self.ws.read("requirements.md")}
        for sub in ARTEFACT_DIRS:
            for f in self.ws.files(sub):
                try:
                    out[f] = self.ws.read(f)
                except UnicodeDecodeError:              # e.g. a database file the app created
                    pass
        return out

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
        for f in self._source_files():
            self.graph.add(f, "file")
            for i in implements(self.ws.read(f)):
                if i in self.graph.nodes:
                    self.graph.link(i, f, "implemented_in")
        self._restore(tickets)

    def _source_files(self) -> list[str]:
        return [f for f in self.ws.files("src") if f.endswith(SOURCE)]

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
        steps, self._steps = (self._steps if role == "assistant" else []), []
        self.state.chat.append(ChatMessage(role=role, content=content, agent=agent, phase=self.state.phase,
                                           steps=steps))

    def _replayed(self, agent: str) -> None:
        """A step that mock mode replays from the cache: no model call, nothing in llm_calls.jsonl (D51)."""
        self._steps.append({"agent": agent, "phase": str(self.state.phase), "replayed": True})

    def _run(self, agent: Agent, prompt: str):
        """Run an agent. Every answer is cached; in mock mode only cached answers are replayed."""
        self._last_agent = agent.name
        key = hashlib.sha256(f"{agent.name}\n{self.settings.model}\n{prompt}".encode()).hexdigest()[:20]
        path = self.settings.cache_dir / f"{agent.name}-{key}.json"
        if self.settings.mock:
            if not path.exists():
                raise RuntimeError(f"Mock mode: no cached answer for {agent.name}. Run once without AISE_MOCK.")
            self._replayed(agent.name)
            return agent.output_type.model_validate(json.loads(path.read_text())["output"])
        start = time.monotonic()

        async def once():
            async with model_session() as model:      # a fresh client for this event loop, closed afterwards
                return await Runner.run(agent.clone(model=model), prompt, max_turns=12)

        def attempt():
            began = time.monotonic()
            try:
                return asyncio.run(once())
            except AgentsException as e:              # a failed call costs tokens too: count it, keep its answer
                run = e.run_data
                self._log_call(agent.name, began, run.context_wrapper.usage if run else None, type(e).__name__)
                self._keep_failed(agent.name, key, e)
                raise

        try:
            result = attempt()
        except ModelBehaviorError:                    # an answer that does not parse: ask once more
            result = attempt()
        if _empty(result.final_output):               # parsed, but nothing in it: also asked once more
            retry = attempt()
            retry.context_wrapper.usage.add(result.context_wrapper.usage)
            result = retry
        output = result.final_output
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps({"agent": agent.name, "prompt": prompt, "output": output.model_dump()}, indent=2))
        self._log_call(agent.name, start, result.context_wrapper.usage)
        return output

    def _produce(self, agent: Agent, prompt: str, tool: str, what: str, check) -> tuple:
        """An agent's answer and its self-check. With self-checks on (D40), the agent hands its answer in through
        `tool`, which runs `check` on it and gives the problems back, and the agent may answer once more. When that
        run gives nothing usable (an error, plain text, an empty answer), or self-checks are off, the agent
        answers without a tool (D37), and the caller corrects once as before. Returns (answer, SelfCheck or None)."""
        if self.settings.self_check and (sc := self._run_checked(agent, prompt, tool, what, check)):
            return sc.answer, sc
        return self._run(agent, prompt), None

    @staticmethod
    def _may_correct(sc: SelfCheck | None) -> bool:
        """At most MAX_SUBMISSIONS checked answers per artefact: in the agent's own tool loop, or, when that did not
        run, one answer and the orchestrator's one correction (D16, D23)."""
        return sc is None or sc.attempts < MAX_SUBMISSIONS

    def _run_checked(self, agent: Agent, prompt: str, tool: str, what: str, check) -> SelfCheck | None:
        """Run an agent that hands in its answer through a submit tool (D40). Cached like _run; None when the run
        gave no usable answer, so that the caller falls back to a plain run."""
        self._last_agent = agent.name
        key = hashlib.sha256(f"{agent.name}\n{self.settings.model}\n{prompt}\n{tool}".encode()).hexdigest()[:20]
        path = self.settings.cache_dir / f"{agent.name}-{key}-checked.json"
        if self.settings.mock:          # not recorded with a self-check: _run replays the plain answer, if any
            if not path.exists():
                return None
            self._replayed(agent.name)
            return SelfCheck.replay(json.loads(path.read_text())["self_check"], agent.output_type, check, tool, what)
        sc = SelfCheck(check=check, tool=tool, what=what)
        checked = selfcheck.with_submit_tool(agent, tool, what)
        start = time.monotonic()

        async def once():
            async with model_session() as model:
                return await Runner.run(checked.clone(model=model), prompt, context=sc, max_turns=MAX_SUBMISSIONS + 2)

        usage, error = None, ""
        try:
            result = asyncio.run(once())
            usage = result.context_wrapper.usage
            if not sc.submissions and isinstance(result.final_output, str):
                selfcheck.accept_text(sc, agent.output_type, result.final_output)   # answered without the tool
        except Exception as e:  # noqa: BLE001  any failure: the plain run is the fallback, so nothing is lost
            error = type(e).__name__
            run = getattr(e, "run_data", None)
            usage = run.context_wrapper.usage if run else None
            if isinstance(e, AgentsException):
                self._keep_failed(agent.name, key, e)
        self._log_call(agent.name, start, usage, error, submissions=sc.attempts)
        if not sc.submissions or _empty(sc.answer):
            return None
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps({"agent": agent.name, "prompt": prompt, "self_check": sc.record()}, indent=2))
        return sc

    def _log_call(self, agent: str, start: float, usage, error: str = "", submissions: int | None = None) -> None:
        """One line per LLM call in llm_calls.jsonl, for the comparison of the showcases (C6)."""
        call = {"time": time.strftime("%Y-%m-%dT%H:%M:%S"), "agent": agent, "phase": str(self.state.phase),
                "seconds": round(time.monotonic() - start, 1), "requests": getattr(usage, "requests", 0),
                "input_tokens": getattr(usage, "input_tokens", 0), "output_tokens": getattr(usage, "output_tokens", 0)}
        if submissions is not None:
            call["submissions"] = submissions       # answers handed in through the submit tool (D40)
        if error:
            call["error"] = error
        with (self.ws.root / "llm_calls.jsonl").open("a", encoding="utf-8") as log:
            log.write(json.dumps(call) + "\n")
        self._steps.append(call)

    def _keep_failed(self, agent: str, key: str, e: Exception) -> None:
        """The model's raw answers of a failed run, to see why it failed (.cache is not committed)."""
        raw = [item.model_dump() for r in (e.run_data.raw_responses if e.run_data else []) for item in r.output]
        path = self.settings.cache_dir / "failed" / f"{agent}-{key}-{time.strftime('%H%M%S')}.json"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps({"error": str(e), "raw": raw}, indent=2, default=str))
