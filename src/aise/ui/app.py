"""Streamlit UI: chat with the agent of the current phase, all artefacts visible and editable next to it.

Start from the repo root:  streamlit run src/aise/ui/app.py
"""
from __future__ import annotations

import html
import sys
from pathlib import Path

import streamlit as st
import streamlit.components.v1 as components

# Make `aise` importable without relying on the editable install (see CLAUDE.md, Commands).
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from aise.config import get_settings  # noqa: E402
from aise.orchestrator import PHASES, Orchestrator, Phase  # noqa: E402
from aise.tools.design_check import shorten  # noqa: E402

st.set_page_config(page_title="aise", layout="wide")
# Every folder below showcases/ is a showcase project.
SHOWCASES = sorted(p.name for p in get_settings().showcases_dir.iterdir() if p.is_dir())
HINTS = {
    Phase.REQUIREMENTS: "Describe the software you want, or answer the questions…",
    Phase.DESIGN: "Ask why, or request changes to the design…",
    Phase.REFINEMENT: "Comment on a diagram or point out a problem…",
    Phase.CODE: "Generate the code, or ask for changes…",
    Phase.TEST: "Generate tests (optionally: what to focus on)…",
    Phase.DEPLOY: "Generate deployment artefacts (e.g. 'Docker + run script')…",
    Phase.MAINTENANCE: "Paste a ticket: bug report, change request or new requirement…",
}


def mermaid(code: str, height: int = 420) -> None:
    components.html(
        f"""<pre class="mermaid">{html.escape(code)}</pre>
<script type="module">
import mermaid from 'https://cdn.jsdelivr.net/npm/mermaid@11.4.1/dist/mermaid.esm.min.mjs';
mermaid.initialize({{ startOnLoad: true, theme: 'neutral' }});
</script>""",
        height=height, scrolling=True,
    )


def act(label: str, fn, disabled: bool = False) -> None:
    if st.button(label, disabled=disabled):
        with st.spinner(f"{label}…"):
            fn()
        st.rerun()


# ---------------------------------------------------------------- sidebar: phases and actions
with st.sidebar:
    st.title("aise")
    orch = Orchestrator(st.selectbox("Showcase", SHOWCASES))
    phase = orch.state.phase
    if orch.settings.mock:
        st.info("Mock mode: replaying cached LLM answers")

    for p in PHASES:
        mark = "✅" if p in orch.state.approved else ("▶️" if p == phase else "▫️")
        st.write(f"{mark} {'**' + p + '**' if p == phase else p}")

    st.divider()
    act(f"Approve {phase}", orch.approve)
    if phase in (Phase.DESIGN, Phase.REFINEMENT):
        act("Review design", orch.review_design)
        act("Check design", orch.run_design_check)
    if phase == Phase.TEST:
        act("Run tests", orch.run_tests)
        act("Analyse failures", orch.analyse_failures,
            disabled=not orch.state.test_report or orch.state.test_report.ok)
        act("Apply proposed fix", orch.apply_fix, disabled=not orch.state.pending_fix)
    if phase in (Phase.CODE, Phase.TEST, Phase.MAINTENANCE):
        act("Check drift", orch.check_drift)
        act("Update design from code", orch.sync_design_from_code)
        act("Update code from design", orch.sync_code_from_design)
    if phase == Phase.MAINTENANCE:
        act("Apply ticket", orch.apply_ticket, disabled=not orch.state.pending_ticket)

    with st.expander("Jump to phase"):
        target = st.selectbox("Phase", PHASES, index=PHASES.index(phase), label_visibility="collapsed")
        if st.button("Go"):
            orch.goto(target)
            st.rerun()

# ---------------------------------------------------------------- main: chat | artefacts
chat_col, art_col = st.columns([2, 3])

with chat_col:
    st.subheader(phase)
    for m in orch.state.chat:
        with st.chat_message(m.role):
            if m.agent:
                st.caption(f"{m.agent} · {m.phase}")
            st.markdown(m.content)

if prompt := st.chat_input(HINTS[phase]):
    with st.spinner("Agents at work…"):
        orch.send(prompt)
    st.rerun()

with art_col:
    ws = orch.ws
    tabs = st.tabs(["Requirements", "Diagrams", "Code", "Tests", "Deploy", "Tickets", "Trace"])

    with tabs[0]:
        text = st.text_area("requirements.md (editable)", ws.read("requirements.md"), height=420)
        if st.button("Save requirements"):
            orch.update_requirements(text)
            st.rerun()

    with tabs[1]:
        # The deterministic design check (no LLM), run on the files as they are now: the banner cannot be stale.
        if ws.files("design", "*.mmd"):
            if problems := orch.current_design_problems():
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

        for f in ws.files("design", "*.mmd"):
            code = ws.read(f)
            st.markdown(f"**{f}**")
            mermaid(code)
            with st.expander("Mermaid source"):
                st.code(code, language="text")
        if rationale := ws.read("design/rationale.md"):
            st.markdown(rationale)

    with tabs[2]:
        files = ws.files("src", "*.py")
        if files:
            f = st.selectbox("File", files)
            st.code(ws.read(f), language="python")
        else:
            st.caption("No code yet.")

    with tabs[3]:
        if r := orch.state.test_report:
            st.metric("Tests", f"{r.passed} passed", f"-{r.failed + r.errors} failing" if not r.ok else "all green")
            st.code(r.output, language="text")
        for f in ws.files("tests", "*.py"):
            with st.expander(f):
                st.code(ws.read(f), language="python")

    with tabs[4]:
        for f in ws.files("deploy"):
            with st.expander(f, expanded=True):
                st.code(ws.read(f))

    with tabs[5]:
        for f in reversed(ws.files("tickets", "*.md")):
            with st.expander(f):
                st.markdown(ws.read(f))

    with tabs[6]:
        g = orch.graph
        ids = sorted(g.nodes)
        if ids:
            sel = st.selectbox("Navigate from", ids, format_func=lambda i: f"{i}  {g.nodes[i].label[:50]}")
            linked = g.trace(sel)
            for kind in ("requirement", "use_case", "class", "diagram", "file", "test", "ticket"):
                hits = sorted(i for i in linked if g.nodes.get(i) and g.nodes[i].kind == kind)
                if hits:
                    st.markdown(f"**{kind}**: " + ", ".join(f"`{h}`" for h in hits))
            st.divider()
            st.caption("Requirements without design element: "
                       + (", ".join(g.uncovered("requirement", "use_case", "class")) or "none"))
            st.caption("Requirements without tests: " + (", ".join(g.uncovered("requirement", "test")) or "none"))
        else:
            st.caption("Trace graph is empty. Start with P1.")
