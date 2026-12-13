"""Streamlit UI: chat with the agent of the current phase, all artefacts visible and editable next to it.

Start from the repo root:  streamlit run src/aise/ui/app.py
"""
from __future__ import annotations

import html
import inspect
import os
import re
import sys
import webbrowser
from pathlib import Path

import pandas as pd
import streamlit as st
import streamlit.components.v1 as components

# Make `aise` importable without relying on the editable install (see CLAUDE.md, Commands).
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from aise.config import get_settings  # noqa: E402
from aise.orchestrator import BUTTON, HAND_EDIT, PHASES, QUICK, Orchestrator, Phase, implements  # noqa: E402
from aise.tools import deploy_check  # noqa: E402
from aise.tools.code_nav import find_definition, find_test  # noqa: E402
from aise.tools.design_check import shorten  # noqa: E402
from aise.ui import look  # noqa: E402

st.set_page_config(page_title="aise", page_icon=":material/hub:", layout="wide")
st.markdown(look.CSS, unsafe_allow_html=True)

TABS = ["Requirements", "Design", "Code", "Tests", "Deploy", "Tickets", "Trace"]
# What the developer does in each phase, and which artefact view belongs to it.
GUIDE = {
    Phase.REQUIREMENTS: ("Describe the software you want in a sentence or two. The RequirementsAgent asks before it "
                         "guesses: answer its questions, edit requirements.md if you like, then approve.", "Requirements"),
    Phase.DESIGN: ("Create the design, then ask why a choice was made or request an alternative. A question never "
                   "changes the design. Approve when the diagrams look right.", "Design"),
    Phase.REFINEMENT: ("Comment on a diagram, ask for a change, edit the Mermaid source, or let the DesignReviewer "
                       "look for problems. Every change is checked against all diagrams.", "Design"),
    Phase.CODE: ("Generate the code from the approved design. The code check shows whether it parses, is linked to "
                 "the requirements and follows the class diagram.", "Code"),
    Phase.TEST: ("Generate tests from the requirements and run them. Inject a bug to see whether the tests catch it, "
                 "and let the TestAnalyst explain a failure and propose a fix.", "Tests"),
    Phase.DEPLOY: ("Generate the deployment artefacts, then start the app with the generated run script to see that "
                   "it works outside the environment.", "Deploy"),
    Phase.MAINTENANCE: ("Paste a ticket: bug report, change request or new requirement. Read the impact analysis, "
                        "answer its questions, then apply it; every artefact is updated and the diff is kept. "
                        "Hand edits of the code show up as drift.", "Tickets"),
}
HINTS = {
    Phase.REQUIREMENTS: "Describe your software here, or answer the agent's questions…",
    Phase.DESIGN: "Ask why, or request changes to the design…",
    Phase.REFINEMENT: "Comment on a diagram or point out a problem…",
    Phase.CODE: "Ask for changes to the code…",
    Phase.TEST: "Ask for more or different tests…",
    Phase.DEPLOY: "Ask for changes to the deployment (e.g. 'only a run script')…",
    Phase.MAINTENANCE: "Paste a ticket: bug report, change request or new requirement…",
}
AVATARS = {   # line icons, no emojis (D51)
    "RequirementsAgent": ":material/description:", "DesignAgent": ":material/architecture:",
    "DesignReviewer": ":material/rate_review:", "DesignCheck": ":material/rule:", "CoderAgent": ":material/code:",
    "TesterAgent": ":material/science:", "TestRunner": ":material/play_circle:", "TestAnalyst": ":material/troubleshoot:",
    "BugInjector": ":material/bug_report:", "DeployerAgent": ":material/rocket_launch:", "DeployCheck": ":material/task_alt:",
    "MaintenanceAgent": ":material/build:", "DriftCheck": ":material/compare_arrows:", "Orchestrator": ":material/hub:",
}
BUSY = {  # spinner text: which agent is working on what
    Phase.REQUIREMENTS: "RequirementsAgent reads your description…", Phase.DESIGN: "DesignAgent works on the diagrams…",
    Phase.REFINEMENT: "DesignAgent works on the diagrams…", Phase.CODE: "CoderAgent writes the code…",
    Phase.TEST: "TesterAgent writes and runs the tests…", Phase.DEPLOY: "DeployerAgent writes the deployment…",
    Phase.MAINTENANCE: "MaintenanceAgent analyses the impact of the ticket…",
}
LANG = {".py": "python", ".sh": "bash", ".yml": "yaml", ".yaml": "yaml", ".json": "json", ".md": "markdown",
        ".html": "html", ".js": "javascript", ".css": "css", ".toml": "toml", ".txt": "text"}
NAME = re.compile(r"^[\w][\w.-]*$")
# Mermaid on the dark theme: violet borders, light text (D51)
MERMAID_THEME = """{darkMode: true, background: 'transparent', fontFamily: 'Geist, Inter, system-ui, sans-serif', fontSize: '14px',
 primaryColor: '#1E2030', primaryTextColor: '#FCFDFF', primaryBorderColor: '#7B5CFF', secondaryColor: '#24282E',
 tertiaryColor: '#16191E', lineColor: '#A895FF', textColor: '#E6E8EE', mainBkg: '#1E2030', nodeBorder: '#7B5CFF',
 clusterBkg: '#16191E', clusterBorder: '#3A3F4B', titleColor: '#FCFDFF', edgeLabelBackground: '#16191E',
 actorBkg: '#1E2030', actorBorder: '#7B5CFF', actorTextColor: '#FCFDFF', actorLineColor: '#5B6275',
 signalColor: '#C9BEFF', signalTextColor: '#E6E8EE', labelBoxBkgColor: '#24282E', labelBoxBorderColor: '#7B5CFF',
 labelTextColor: '#FCFDFF', loopTextColor: '#E6E8EE', noteBkgColor: '#2A2440', noteTextColor: '#FCFDFF',
 noteBorderColor: '#7B5CFF', activationBkgColor: '#2A2440', activationBorderColor: '#A895FF', classText: '#FCFDFF'}"""


def call(fn, *args, **kwargs):
    """Leave out keyword arguments that an older Streamlit does not know (pyproject allows >= 1.40)."""
    params = inspect.signature(fn).parameters
    return fn(*args, **{k: v for k, v in kwargs.items() if k in params})


def mermaid(code: str, height: int | None = None) -> None:
    """Render Mermaid in the browser. The source is escaped, and Mermaid's strict mode sanitizes the labels."""
    # Mermaid measures text while drawing, so a diagram in a hidden tab comes out broken. It is drawn only once
    # its frame has a size, i.e. when the developer opens the tab.
    page = f"""<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Geist:wght@400;500;600&display=swap">
<style>body{{margin:0;background:transparent;color:#FCFDFF;font-family:Geist,Inter,system-ui,sans-serif}}
.mermaid{{margin:0;padding:14px;border-radius:14px;background:rgba(22,25,30,.65);border:1px solid rgba(255,255,255,.08)}}</style>
<pre class="mermaid">{html.escape(code)}</pre>
<script type="module">
import mermaid from 'https://cdn.jsdelivr.net/npm/mermaid@11.4.1/dist/mermaid.esm.min.mjs';
mermaid.initialize({{ startOnLoad: false, securityLevel: 'strict', theme: 'base', themeVariables: {MERMAID_THEME} }});
const visible = () => document.documentElement.clientWidth > 0;
const draw = async () => {{ await document.fonts.ready; mermaid.run({{ querySelector: '.mermaid' }}); }};   // measure in Geist
if (visible()) draw();
else {{ const timer = setInterval(() => {{ if (visible()) {{ clearInterval(timer); draw(); }} }}, 200); }}
</script>"""
    if hasattr(st, "iframe"):          # newer Streamlit: the frame grows with the rendered diagram
        st.iframe(page, height=height or "content")
    else:
        components.html(page, height=height or min(900, 180 + 26 * (code.count("\n") + 1)), scrolling=True)


@st.dialog("Trace graph", width="large")
def large_graph(code: str) -> None:
    """The trace graph in a large window: next to the chat its labels are too small to present."""
    mermaid(code)


def colored(rows: list[dict]):
    """Test results with a red "failed", so that a failure is seen at once."""
    colors = {"passed": "color: #4ADE80", "failed": "color: #F06A6A", "error": "color: #F06A6A"}
    return pd.DataFrame(rows).style.map(lambda r: colors.get(r, ""), subset=["result"])


def demote(markdown: str) -> str:
    """Headings of an artefact file, three levels smaller, so that a ticket does not shout inside its box."""
    return re.sub(r"^(#{1,3}) ", lambda m: "#" * (len(m[1]) + 3) + " ", markdown, flags=re.M)


def button_row(n: int) -> list:
    """Buttons side by side, each as wide as its label (newer Streamlit), else in equal columns."""
    if "horizontal" in inspect.signature(st.container).parameters:
        return [st.container(horizontal=True)] * n
    return st.columns(n)


def language(path: str) -> str:
    return "docker" if Path(path).name.startswith("Dockerfile") else LANG.get(Path(path).suffix, "text")


def act(col, label: str, fn, *, disabled: bool = False, primary: bool = False, busy: str = "", why: str = "") -> None:
    """A button that runs one developer action, then shows the new state."""
    if col.button(label, disabled=disabled, type="primary" if primary else "secondary", key=f"act-{label}",
                  help=why or None):
        with st.spinner(busy or f"{label}…"):
            fn()
        st.rerun()


def run_and_open(root: Path, tag: str) -> None:
    """Start the generated app in the background and open it in the browser once it answers (D42)."""
    app = deploy_check.start_live(root, tag=tag)
    if (url := app.url()) and os.getenv("AISE_OPEN_BROWSER", "1") == "1":
        webbrowser.open(url)


def live_status(app: deploy_check.LiveApp) -> None:
    """Where the running app can be opened, or why it is not running."""
    if url := app.url():
        st.success(f"The app runs at [{url}]({url}). It stops when you press *Stop the app*, switch phase or "
                   "showcase, or quit aise.", icon=":material/rocket_launch:")
    elif app.running:
        wait = f"port {app.port}" if app.port else "an address in its output"
        st.info(f"The app is starting; waiting for {wait}.", icon=":material/hourglass_top:")
        st.button("Refresh", key="live-refresh")
    else:
        cli = (" A command-line app runs one command and ends: try `deploy/run.sh` with arguments in a terminal."
               if app.exit_code == 0 else "")
        st.warning(f"The app ended with exit code {app.exit_code}.{cli}")
    if app.note:
        st.caption(app.note)
    with st.expander("Output of the running app"):
        st.code(app.output() or "(no output yet)", language="text")


def showcases() -> list[str]:
    root = get_settings().showcases_dir
    root.mkdir(parents=True, exist_ok=True)
    return sorted(p.name for p in root.iterdir() if p.is_dir() and not p.name.startswith((".", "_")))


# ---------------------------------------------------------------- sidebar: project and phases
if pending := st.session_state.pop("new_showcase", None):
    st.session_state["showcase"] = pending          # select the folder created in the previous run

with st.sidebar:
    st.title("aise")
    st.caption("AI-assisted software engineering · the developer approves every phase")
    names = showcases()
    name = st.selectbox("Showcase", names, key="showcase") if names else None
    with st.expander("New showcase", expanded=not names):
        new = st.text_input("Folder name", placeholder="4-my-project", help="Letters, digits, - and _ only")
        if st.button("Create showcase", disabled=not NAME.match(new or "") or new in names):
            (get_settings().showcases_dir / new).mkdir(parents=True)
            st.session_state["new_showcase"] = new
            st.rerun()

if name is None:
    st.title("Welcome to aise")
    st.markdown("Create a showcase in the sidebar, then describe the software you want. Agents take it through "
                "requirements, design, code, tests, deployment and maintenance; you see, discuss and approve "
                "every step.")
    st.stop()

orch = Orchestrator(name)
phase = orch.state.phase
# A started app runs only while the developer stays in the showcase and phase where it was started (D42).
deploy_check.stop_live_except(orch.ws.root, str(phase))
live = deploy_check.live_app(orch.ws.root)

with st.sidebar:
    if orch.settings.mock:
        st.info("Mock mode: replaying recorded LLM answers. Only recorded steps work.", icon=":material/replay:")
    else:
        st.caption(f"Model: `{orch.settings.model}`")
    # The agent map takes room and repeats the stepper; it is there to explain the agents and their LLM use (D51)
    show_map = st.toggle("Show the agent map", key="agent-map")
    everything = st.toggle("Show the chat of all phases", key="all-phases")
    with st.expander("Jump to phase"):
        target = st.selectbox("Phase", PHASES, index=PHASES.index(phase), label_visibility="collapsed")
        if st.button("Go"):
            orch.goto(target)
            st.rerun()
    with st.expander("Project size and LLM use"):
        st.table({"": list(orch.stats().keys()), "value": list(orch.stats().values())})

# ---------------------------------------------------------------- header: where am I, what can I do
st.markdown(look.stepper(orch), unsafe_allow_html=True)
if stale := orch.stale_phases():
    st.warning(f"Out of date: {', '.join(stale)}. Something they are built from changed after they were approved. "
               "Generate them again, or jump there and approve them again if they still fit (D48).", icon=":material/warning:")

report = orch.state.test_report
# The deterministic checks (no LLM) on the files as they are now, shown in the decision card and in the tabs
design_problems = orch.current_design_problems() if orch.ws.files("design", "*.mmd") else None
drift = orch.drift_report() if orch.ws.files("src") and orch.ws.files("design", "*.mmd") else None
actions = []   # (label, function, disabled, busy text)
nxt = ""       # the next step of a pending ticket (D53)
if phase in QUICK:
    actions.append((QUICK[phase][0], lambda: orch.send(QUICK[phase][1]), False, BUSY[phase]))
if phase in (Phase.DESIGN, Phase.REFINEMENT):
    actions += [("Review design", orch.review_design, not orch.ws.files("design", "*.mmd"), "DesignReviewer reviews…"),
                ("Check design", orch.run_design_check, False, "")]
if phase == Phase.TEST:
    actions += [("Run tests", orch.run_tests, not orch.ws.files("tests", "test_*.py"), "Running pytest…"),
                ("Analyse failures", orch.analyse_failures, not report or report.ok, "TestAnalyst reads the failures…"),
                ("Apply proposed fix", orch.apply_fix, not orch.state.pending_fix, "Applying the fix and re-running…")]
    if orch.state.injected_bug:
        actions.append(("Undo injected bug", orch.undo_bug, False, ""))
if phase == Phase.DEPLOY:
    actions += [("Start the app", orch.smoke_test, not orch.ws.files("deploy"), "Starting deploy/run.sh…"),
                ("Build Docker image", orch.build_image, not orch.ws.read("deploy/Dockerfile"), "docker build…")]
if phase == Phase.MAINTENANCE:
    ticket = orch.state.pending_ticket
    plan, done = orch.ticket_progress()
    nxt = next((a for a in plan if a not in done), "")
    # One step per artefact, in the order of the phases: the developer checks each before the next (D53)
    actions += [(f"Apply {nxt}" if nxt else "Apply ticket", orch.apply_ticket_step, not nxt,
                 f"Applying {ticket['id']}: {nxt}…" if nxt else ""),
                ("Apply all steps", orch.apply_ticket, not nxt, "Propagating the ticket through all artefacts…"),
                ("Discard ticket", orch.discard_ticket, not ticket, "")]
if phase in (Phase.DEPLOY, Phase.MAINTENANCE) and orch.ws.files("deploy"):
    # The smoke test above stops the app after 20 s; this one keeps it running for the developer to try (D42).
    if live and live.running:
        actions.append(("Stop the app", lambda: deploy_check.stop_live(orch.ws.root), False, "Stopping the app…"))
    else:
        actions.append(("Run and open", lambda: run_and_open(orch.ws.root, str(phase)),
                        not orch.ws.read("deploy/run.sh"), "Starting deploy/run.sh and waiting for the app…"))
drift_actions = [("Check drift", orch.check_drift, False, ""),
                 ("Update design from code", orch.sync_design_from_code, False, "DesignAgent follows the code…"),
                 ("Update code from design", orch.sync_code_from_design, False, "CoderAgent follows the design…")]
with_drift = phase in (Phase.CODE, Phase.TEST, Phase.MAINTENANCE)
missing = orch.missing_for_approval()     # e.g. no requirements yet: every later phase would build on nothing

if show_map:   # who works on the project: the orchestrator and its agents, the one in charge glows (D51)
    st.markdown(look.agent_map(orch), unsafe_allow_html=True)
# The card holds the phase's buttons and the approval. With no button and nothing to approve yet (P1 before the
# first requirement) it would only repeat the chat, so the chat alone tells the developer what to do (D51).
show_card = bool(actions) or with_drift or not missing
if show_card:
    with st.container(key="decision"):   # what the developer decides now, the checks behind it, the actions
        info_col, act_col = call(st.columns, [5, 4], gap="medium", vertical_alignment="center")
        info_col.markdown(look.decision_head(orch, GUIDE[phase][0], missing=missing,
                                             design_problems=design_problems, drift=drift), unsafe_allow_html=True)
        with act_col:
            cols = button_row(len(actions) + 2)
            for col, (label, fn, disabled, busy) in zip(cols, actions):
                act(col, label, fn, disabled=disabled, primary=label in (QUICK.get(phase, ("",))[0], f"Apply {nxt}"),
                    busy=busy)
            if with_drift:   # design and code compared by plain code; the developer picks the direction of a repair
                with call(cols[-2].popover, "Drift", icon=":material/compare_arrows:"):
                    for label, fn, disabled, busy in drift_actions:
                        act(st, label, fn, disabled=disabled, busy=busy)
            act(cols[-1], f"Approve {phase}", orch.approve, primary=not actions, disabled=bool(missing),
                why=f"Not yet: {missing}." if missing else "")
if live:
    live_status(live)

# ---------------------------------------------------------------- main: chat | artefacts
chat_col, art_col = st.columns([1, 1], gap="medium")   # the chat is where the developer works: half the width

with chat_col:
    # The chat of this phase (design and refinement belong together); the whole history on request.
    group = (Phase.DESIGN, Phase.REFINEMENT) if phase in (Phase.DESIGN, Phase.REFINEMENT) else (phase,)
    messages = [m for m in orch.state.chat if everything or m.phase in group]
    box = call(st.container, height=560, border=True, autoscroll=True, key="chatbox")   # height fits the window (CSS)
    with box:
        if not messages:
            with st.chat_message("assistant", avatar=":material/hub:"):
                st.markdown(look.FIRST.get(phase, GUIDE[phase][0]))
        for m in messages:
            if m.role == "user":
                avatar = (":material/edit:" if m.agent == HAND_EDIT else ":material/touch_app:" if m.agent == BUTTON
                          else ":material/person:")
            else:
                avatar = AVATARS.get(m.agent, ":material/smart_toy:")
            with st.chat_message(m.role, avatar=avatar):
                if m.agent:
                    st.markdown(look.message_head(m), unsafe_allow_html=True)
                st.markdown(demote(m.content))
                if m.steps:      # the LLM runs behind this answer (D51)
                    with call(st.expander, look.steps_label(m.steps), icon=":material/timeline:"):
                        st.markdown(look.steps_html(m.steps), unsafe_allow_html=True)

    # Inside the column, not pinned to the bottom of the page: a pinned input makes Streamlit keep the page
    # scrolled to the bottom, which hides the phase header and its buttons on a small screen.
    hint = HINTS[phase]
    if phase == Phase.MAINTENANCE and orch.state.pending_ticket:
        hint = f"Answer the questions of {orch.state.pending_ticket['id']}, or apply it with the button above…"
    if prompt := st.chat_input(hint):
        agent = BUSY[phase].split()[0]
        with box:
            with st.chat_message("user", avatar=":material/person:"):
                st.markdown(demote(prompt))
            pending = st.empty()
            with pending.container():
                with st.chat_message("assistant", avatar=AVATARS.get(agent, ":material/smart_toy:")):
                    st.markdown(look.thinking(agent, BUSY[phase]), unsafe_allow_html=True)
        try:
            orch.send(prompt)
        finally:
            pending.empty()
        st.rerun()

with art_col:
    ws = orch.ws
    tabs = {}
    for t, tab in zip(TABS, call(st.tabs, TABS, default=GUIDE[phase][1], key=f"tabs-{phase}")):
        with tab:
            tabs[t] = call(st.container, height=560, border=False, key=f"tabbody-{t}")

    # -------------------------------------------------------------- requirements
    with tabs["Requirements"]:
        reqs = orch.graph.of_kind("requirement")
        # Read, not edit, by default: an open editor with its own Save button was mistaken for the way to approve
        if not reqs:
            st.info("The RequirementsAgent writes the numbered requirements here, once you have described your "
                    "software in the chat on the left.", icon=":material/chat:")
        else:
            st.caption(f"{len(reqs)} requirements. Change them in the chat or by hand; approve above when they fit.")
        if st.toggle("Edit requirements by hand", key="edit-requirements"):
            st.caption("One per line: `- **REQ-n** (functional, must): The system shall …`. "
                       "Keep the IDs: they carry the trace links.")
            text = st.text_area("requirements.md", ws.read("requirements.md"), height=440)
            if st.button("Save requirements", type="primary"):
                orch.update_requirements(text)
                st.rerun()
        elif reqs:
            st.markdown(demote(ws.read("requirements.md")))

    # -------------------------------------------------------------- design
    with tabs["Design"]:
        diagrams = orch.design_index()["diagrams"] or [{"id": f.removeprefix("design/").removesuffix(".mmd"),
                                                       "kind": "", "title": f} for f in ws.files("design", "*.mmd")]
        # The deterministic design check (no LLM), run on the files as they are now: the banner cannot be stale.
        if design_problems is not None:
            if problems := design_problems:
                st.warning("Design check: these problems remain. Ask for a fix in the chat, or approve anyway.\n\n"
                           + "\n".join(f"- {p}" for p in shorten(problems)))
            else:
                st.success("Design check passed: diagrams are consistent and every requirement is covered.")

        # Open findings of the DesignReviewer: the developer decides per finding.
        for n, finding in enumerate(orch.state.review, 1):
            with st.container(border=True):
                st.markdown(f"**Review finding {n} ({finding['severity']})** · {finding['element']}\n\n"
                            f"{finding['problem']}\n\n*Suggestion:* {finding['suggestion']}")
                accept, dismiss = st.columns(2)
                if accept.button("Accept and apply", key=f"accept-{n}"):
                    with st.spinner("DesignAgent applies the finding…"):
                        orch.accept_finding(n)
                    st.rerun()
                if dismiss.button("Dismiss", key=f"dismiss-{n}"):
                    orch.dismiss_finding(n)
                    st.rerun()

        if diagrams:
            pick = st.radio("Diagram", [d["id"] for d in diagrams], horizontal=True,
                            format_func=lambda i: next(d["title"] for d in diagrams if d["id"] == i))
            path = f"design/{pick}.mmd"
            source = ws.read(path)
            mermaid(source)
            with st.expander("Edit the Mermaid source"):
                st.caption("A hand edit is checked like a generated one. After a class change, the drift check "
                           "shows what the code is missing; 'Update code from design' repairs it.")
                edited = st.text_area("Mermaid", source, height=320, key=f"mmd-{pick}", label_visibility="collapsed")
                if st.button("Save diagram", key=f"save-{pick}", disabled=edited == source):
                    orch.edit_file(path, edited.rstrip() + "\n")
                    st.rerun()
            if elements := orch.design_index()["elements"]:
                with st.expander("Design elements and the requirements they realize"):
                    st.dataframe([{"id": e["id"], "kind": e["kind"], "name": e["name"],
                                   "realizes": ", ".join(e["realizes"])} for e in elements],
                                 hide_index=True)
            if rationale := ws.read("design/rationale.md"):
                with st.expander("Design rationale"):
                    st.markdown(demote(rationale))
        else:
            st.caption("No design yet. Approve the requirements, then create the design.")

    # -------------------------------------------------------------- code
    with tabs["Code"]:
        files = sorted(ws.files("src"), key=lambda f: f.endswith("__init__.py"))   # empty package files last
        if files:
            if drift is not None:
                if drift.in_sync:
                    st.success("Code and class diagram are in sync.")
                else:
                    st.warning("Code and class diagram differ (drift):\n\n"
                               + "\n".join(f"- {line}" for line in drift.summary().splitlines()))
            f = st.selectbox("File", files)
            content = ws.read(f)
            if ids := implements(content):
                st.markdown("**Implements:** " + " · ".join(
                    f"`{i}` {orch.graph.nodes[i].label[:70]}" if i in orch.graph.nodes else f"`{i}` (unknown)" for i in ids))
            if st.toggle("Edit by hand", key=f"edit-{f}"):
                edited = st.text_area("Source", content, height=480, key=f"src-{f}", label_visibility="collapsed")
                if st.button("Save file", disabled=edited == content):
                    orch.edit_file(f, edited)
                    st.rerun()
            else:
                st.code(content, language=language(f), line_numbers=True)
            if orch.state.run_command:
                st.caption(f"Run from the project folder: `PYTHONPATH=src {orch.state.run_command}`")
        else:
            st.caption("No code yet.")

    # -------------------------------------------------------------- tests
    with tabs["Tests"]:
        if bug := orch.state.injected_bug:
            st.error(f"Injected bug in `{bug['path']}` line {bug['line']}: `{bug['before'].strip()}` → "
                     f"`{bug['after'].strip()}`. Analyse the failures, or undo it.", icon=":material/bug_report:")
        if report:
            a, b, c = st.columns(3)
            a.metric("Passed", report.passed)
            b.metric("Failed", report.failed)
            c.metric("Errors", report.errors)
            if report.cases:
                st.dataframe(colored([{"result": t.outcome, "requirement": t.requirement, "test": t.name,
                                       "file": t.file, "message": t.message} for t in report.cases]),
                             hide_index=True)
            with st.expander("pytest output"):
                st.code(report.output, language="text")
        tests = ws.files("tests", "*.py")
        if tests and ws.files("src", "*.py"):
            with call(st.expander, "Inject a bug: do the tests catch it?", icon=":material/bug_report:"):
                candidates = orch.bug_candidates()
                if candidates:
                    i = st.selectbox("Where", range(len(candidates)), format_func=lambda k: candidates[k].label)
                    left, right = st.columns(2)
                    act(left, "Inject and run tests", lambda: orch.inject_bug(i), disabled=bool(orch.state.injected_bug),
                        busy="Injecting the bug and running pytest…")
                    act(right, "Try 10 bugs (mutation check)", orch.mutation_check,
                        disabled=bool(orch.state.injected_bug), busy="Running the tests against 10 injected bugs…")
                else:
                    st.caption("No operator in the code that could be flipped.")
            if mutation_report := ws.read("tests/mutation-report.md"):
                with st.expander("Last mutation check"):
                    st.markdown(mutation_report)
        for f in tests:
            with st.expander(f):
                st.code(ws.read(f), language="python", line_numbers=True)
        if not tests:
            st.caption("No tests yet.")

    # -------------------------------------------------------------- deploy
    with tabs["Deploy"]:
        deploy_files = ws.files("deploy")
        if deploy_files:
            if problems := orch.deployment_problems():
                st.warning("Deployment check:\n\n" + "\n".join(f"- {p}" for p in problems))
            else:
                st.success("Deployment check passed: every referenced file exists and the scripts parse.")
            if smoke := orch.state.smoke:
                (st.success if smoke["ok"] else st.error)(f"Last start with deploy/run.sh: {smoke['summary']}.")
                with st.expander("Output of the app"):
                    st.code(smoke["output"] or "(no output yet)", language="text")
            # Only in P6 and P7: the result goes to the chat, and the P1 chat is part of the RequirementsAgent's prompt.
            if phase in (Phase.DEPLOY, Phase.MAINTENANCE):
                act(st, "Run Docker check", orch.check_docker,
                    busy="Building the image, starting the container and asking the app…",
                    why="Builds deploy/Dockerfile (or the compose stack), starts it on a free port, checks that the "
                        "app answers, then removes the containers, images and volumes of the check.")
            if docker := orch.state.docker:
                show = st.success if docker["ok"] else st.error if docker["available"] else st.info
                show(f"Last Docker check: {docker['summary']}.")
                if docker["output"]:
                    with st.expander("Container log"):
                        st.code(docker["output"], language="text")
        for f in deploy_files:
            with st.expander(f, expanded=len(deploy_files) <= 3):
                st.code(ws.read(f), language=language(f))
        if not deploy_files:
            st.caption("No deployment artefacts yet.")

    # -------------------------------------------------------------- tickets
    with tabs["Tickets"]:
        if t := orch.state.pending_ticket:
            plan, done = orch.ticket_progress()
            if done:
                steps = " → ".join(f"✔ {a}" if a in done else a for a in plan)
                st.info(f"{t['id']} is applied step by step: {steps}. Check the last change in its tab, then apply "
                        "the next step, or discard the ticket to undo every step.")
            else:
                st.info(f"{t['id']} is waiting: answer its questions in the chat, then apply it step by step "
                        f"({' → '.join(plan) or 'no plan yet'}) or discard it.")
        tickets = sorted(ws.files("tickets", "*.md"), key=lambda f: int(re.sub(r"\D", "", f) or 0), reverse=True)
        for f in tickets:
            body = ws.read(f)
            status = ("pending" if t and f.endswith(f"/{t['id']}.md") else "discarded" if "## Discarded" in body
                      else "resolved" if "## Resolution" in body else "open")
            with st.expander(f"{Path(f).stem} · {status} · {body.splitlines()[2][:70] if len(body.splitlines()) > 2 else ''}",
                             expanded=f == (tickets[0] if tickets else None)):
                st.markdown(demote(body))
                if diff := ws.read(f.removesuffix(".md") + ".diff"):
                    st.markdown("**What changed**")
                    st.code(diff, language="diff")
                elif status == "resolved":
                    st.caption("No file changed.")
        if not tickets:
            st.caption("No tickets yet. In P7 Maintenance, paste a bug report, change request or new requirement.")

    # -------------------------------------------------------------- trace
    with tabs["Trace"]:
        g = orch.graph
        if g.nodes:
            outcome = {t.name: t.outcome for t in report.cases} if report else {}

            def verdict(tests: list[str]) -> str:
                results = [outcome.get(x.split("::")[-1]) for x in tests]
                if not tests:
                    return "no test"
                if None in results:
                    return "not run"
                return "passed" if all(r == "passed" for r in results) else "failed"

            st.markdown("**Traceability matrix**: every requirement and what realizes, implements and verifies it")
            st.dataframe([{"requirement": r["id"], "text": r["text"], "design": ", ".join(r["design"]),
                           "code": ", ".join(Path(x).name for x in r["files"]),
                           "tests": len(r["tests"]), "result": verdict(r["tests"])} for r in g.matrix()],
                         hide_index=True)

            order = {"requirement": 0, "use_case": 1, "class": 2, "file": 3, "test": 4, "ticket": 5, "diagram": 6}
            ids = sorted(g.nodes, key=lambda i: (order.get(g.nodes[i].kind, 9), i))
            sel = st.selectbox("Follow a requirement, class, file or test", ids,
                               format_func=lambda i: f"{i}  {g.nodes[i].label[:60]}")
            linked = g.trace(sel)
            graph = g.to_mermaid(sel, linked)
            if call(st.button, "Enlarge the graph", icon=":material/open_in_full:"):
                large_graph(graph)
            mermaid(graph)
            for kind in ("requirement", "use_case", "class", "diagram", "file", "test", "ticket"):
                hits = sorted(i for i in linked if g.nodes.get(i) and g.nodes[i].kind == kind)
                if hits:
                    st.markdown(f"**{kind}**: " + ", ".join(f"`{h}`" for h in hits))
            # Into the code: the class definitions and the test functions behind the selected node
            src_files = ws.files("src", "*.py")
            classes = [g.nodes[i].label or i.removeprefix("CLS-") for i in sorted(linked | {sel})
                       if g.nodes.get(i) and g.nodes[i].kind == "class"]
            for c in classes[:3]:
                if hit := find_definition(ws.root, src_files, c):
                    with st.expander(f"Code of class {c} · {hit[0]}:{hit[1]}"):
                        st.code(hit[2], language="python")
            for x in sorted(i for i in linked | {sel} if g.nodes.get(i) and g.nodes[i].kind == "test")[:3]:
                if hit := find_test(ws.root, x):
                    with st.expander(f"Test {x.split('::')[-1]} · {hit[0]}:{hit[1]}"):
                        st.code(hit[2], language="python")
            st.divider()
            st.caption("Requirements without design element: "
                       + (", ".join(g.uncovered("requirement", "use_case", "class")) or "none"))
            st.caption("Requirements without tests: " + (", ".join(g.uncovered("requirement", "test")) or "none"))
        else:
            st.caption("Trace graph is empty. Start with P1.")

with st.container(key="fit"):   # sizes the chat column and tab bodies so the outer viewport stays fixed
    components.html(look.FIT_CHAT, height=0)
