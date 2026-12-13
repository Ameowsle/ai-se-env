"""The look of the UI (D51): dark theme, phase stepper, agent map, decision card and the steps behind an answer.

Only HTML and CSS built from the orchestrator's state; nothing here runs an agent or writes a file.
"""
from __future__ import annotations

import html
import json

from aise.orchestrator import PHASES, ChatMessage, Orchestrator, Phase

# Left and right of the orchestrator in the agent map, in the order of the phases
AGENTS = [
    ("RequirementsAgent", "RQ", "asks, then writes REQ-n", (Phase.REQUIREMENTS,)),
    ("DesignAgent", "DS", "UML in Mermaid", (Phase.DESIGN, Phase.REFINEMENT)),
    ("DesignReviewer", "RV", "finds design problems", (Phase.DESIGN, Phase.REFINEMENT)),
    ("CoderAgent", "CD", "code from the design", (Phase.CODE,)),
    ("TesterAgent", "TS", "a test per requirement", (Phase.TEST,)),
    ("TestAnalyst", "TA", "explains failures, proposes a fix", (Phase.TEST,)),
    ("DeployerAgent", "DP", "Dockerfile and run script", (Phase.DEPLOY,)),
    ("MaintenanceAgent", "MT", "tickets through all artefacts", (Phase.MAINTENANCE,)),
]
# The first message in an empty chat: what to type, with an example (the editor on the right is not the place)
FIRST = {
    Phase.REQUIREMENTS: "**What should we build?** Describe it in a sentence or two in the field below, for example: "
                        "*A command-line to-do app for my flat share.* The RequirementsAgent asks a few questions "
                        "first, then writes the numbered requirements.",
}
CHECKS = {"DesignCheck", "TestRunner", "DriftCheck", "DeployCheck", "BugInjector", "Orchestrator"}   # no LLM

CSS = """<style>
:root{--bg:#0E1116;--surface:#16191E;--pop:#24282E;--fg:#FCFDFF;--muted:#9AA3B2;--dim:#6E7686;
 --line:rgba(255,255,255,.08);--violet:#7B5CFF;--violet-hi:#A895FF;--glow:#E8834A;
 --ok:#4ADE80;--warn:#F5B342;--bad:#F06A6A;
 --serif:'Source Serif 4',Georgia,serif;--ui:'Geist',Inter,system-ui,sans-serif}
.stApp{font-variant-numeric:tabular-nums}
.stApp{background:
  radial-gradient(1100px 480px at 88% 112%,rgba(232,131,74,.16),transparent 62%),
  radial-gradient(900px 520px at 18% 118%,rgba(123,92,255,.20),transparent 62%),var(--bg);
  background-attachment:fixed}
[data-testid="stHeader"]{background:transparent !important;pointer-events:none}
[data-testid="stHeader"] button,[data-testid="stHeader"] a{pointer-events:auto}
[data-testid="stAppDeployButton"]{display:none}
.block-container,[data-testid="stMainBlockContainer"]{padding-top:1.1rem !important;padding-bottom:1rem !important;
 max-width:1560px;box-sizing:border-box !important}
html.aise-locked,
html.aise-locked body,
html.aise-locked .stApp,
html.aise-locked [data-testid="stAppViewContainer"],
html.aise-locked [data-testid="stMain"],
html.aise-locked [data-testid="stMainBlockContainer"]{
 height:100dvh !important;max-height:100dvh !important;
 overflow:hidden !important;overflow:clip !important}
h1,h2,h3,h4{font-family:var(--serif) !important;letter-spacing:-.01em}

/* buttons: the main action glows violet, the approval glows warm */
[data-testid="stBaseButton-primary"]{background:linear-gradient(135deg,#8B6CFF,#5B3BE0) !important;
 border:1px solid rgba(168,149,255,.55) !important;color:#fff !important;box-shadow:0 0 18px rgba(123,92,255,.40)}
[data-testid="stBaseButton-primary"]:hover{box-shadow:0 0 28px rgba(123,92,255,.70)}
[data-testid="stBaseButton-primary"]:disabled{background:rgba(123,92,255,.12) !important;color:rgba(252,253,255,.40) !important;
 border-color:rgba(123,92,255,.22) !important;box-shadow:none !important}
[data-testid="stBaseButton-secondary"]{background:rgba(255,255,255,.03) !important;border:1px solid rgba(255,255,255,.10) !important}
[data-testid="stBaseButton-secondary"]:hover{border-color:rgba(168,149,255,.55) !important}
[class*="st-key-act-Approve"] button:not(:disabled){background:linear-gradient(135deg,#8B6CFF 0%,#C0628F 55%,#E8834A 100%) !important;
 border:1px solid rgba(255,190,150,.45) !important;color:#fff !important;font-weight:600 !important;
 box-shadow:0 0 22px rgba(232,131,74,.35),0 0 30px rgba(123,92,255,.35)}

/* cards and panels */
.st-key-decision{background:linear-gradient(180deg,rgba(36,40,46,.78),rgba(22,25,30,.88));
 border:1px solid rgba(168,149,255,.22);border-radius:18px;padding:.85rem 1.1rem .8rem;
 box-shadow:0 18px 50px rgba(0,0,0,.35),0 0 40px rgba(123,92,255,.08)}
/* the chat box fits the window; when chat input grows, it expands upward and shrinks the history in the same frame */
html:not(.aise-locked) div:not([data-testid="stVerticalBlock"]):not([data-testid="stColumn"]):has(> .st-key-chatbox){
 height:var(--aise-chat,clamp(260px,calc(100dvh - 470px),640px)) !important;
 max-height:var(--aise-chat,clamp(260px,calc(100dvh - 470px),640px)) !important;
 flex:0 0 auto !important;overscroll-behavior:contain}
html.aise-locked [data-testid="stColumn"]:has(.aise-chat-col){
 overflow-y:clip !important;overflow-x:visible !important}
html.aise-locked .aise-chat-col{
 display:flex !important;flex-direction:column !important;justify-content:flex-end !important;
 height:var(--aise-chatcol,clamp(320px,calc(100dvh - 410px),720px)) !important;
 max-height:var(--aise-chatcol,clamp(320px,calc(100dvh - 410px),720px)) !important;
 min-height:0 !important;overflow-x:visible !important;overflow-y:clip !important;
 padding-bottom:6px !important;box-sizing:border-box !important}
html.aise-locked .aise-chat-slot:not(.st-key-chatbox){
 flex:1 1 0% !important;height:0 !important;min-height:80px !important;max-height:none !important;
 overflow:hidden !important;display:flex !important;flex-direction:column !important;box-sizing:border-box !important}
html.aise-locked .aise-chat-inner{
 flex:1 1 0% !important;height:100% !important;min-height:0 !important;
 display:flex !important;flex-direction:column !important}
html.aise-locked .st-key-chatbox{
 flex:1 1 0% !important;height:100% !important;max-height:100% !important;min-height:0 !important;
 overflow-y:auto !important;overflow-x:hidden !important;overscroll-behavior:contain !important;
 box-sizing:border-box !important}
html.aise-locked .aise-chat-slot.st-key-chatbox{
 height:0 !important;min-height:80px !important;max-height:none !important}
html.aise-locked .st-key-chatbox > *{flex-shrink:0 !important}
html.aise-locked .aise-input-slot{flex:0 0 auto !important;margin-top:0 !important}
html.aise-locked [data-testid="stChatInput"] textarea{
 max-height:min(40dvh,calc(var(--aise-chatcol,500px) - 140px)) !important;
 overflow-y:auto !important}
.st-key-fit,
div:not([data-testid="stVerticalBlock"]):not([data-testid="stColumn"]):not([data-testid="stHorizontalBlock"]):not([data-testid="stMainBlockContainer"]):has(> .st-key-fit){
 position:absolute !important;width:0 !important;height:0 !important;overflow:hidden !important;
 margin:0 !important;padding:0 !important;pointer-events:none !important}
[data-testid="stChatInput"]{border:1px solid rgba(168,149,255,.55) !important;border-radius:14px !important;
 box-shadow:0 0 0 3px rgba(123,92,255,.12),0 0 26px rgba(123,92,255,.28) !important}
[data-testid="stChatInput"]:focus-within{border-color:rgba(232,131,74,.75) !important;
 box-shadow:0 0 0 3px rgba(232,131,74,.15),0 0 30px rgba(232,131,74,.30) !important}
/* on a narrow window the actions move below the title instead of being squeezed */
.st-key-decision [data-testid="stHorizontalBlock"]:has(>[data-testid="stColumn"]){flex-wrap:wrap;row-gap:.6rem}
.st-key-decision [data-testid="stColumn"]{min-width:min(100%,360px)}
.st-key-decision [data-testid="stColumn"] [data-testid="stColumn"]{min-width:0}
[data-testid="stChatMessage"]{background:rgba(22,25,30,.72);border:1px solid var(--line);border-radius:14px;padding:.6rem .8rem;gap:.6rem}
/* chat text a size smaller than the page, so that a whole answer fits in the box */
[data-testid="stChatMessage"] [data-testid="stMarkdownContainer"] p,
[data-testid="stChatMessage"] [data-testid="stMarkdownContainer"] li{font-size:.92rem;line-height:1.5}
[data-testid="stChatMessage"] [data-testid="stMarkdownContainer"] h1,[data-testid="stChatMessage"] [data-testid="stMarkdownContainer"] h2,
[data-testid="stChatMessage"] [data-testid="stMarkdownContainer"] h3,[data-testid="stChatMessage"] [data-testid="stMarkdownContainer"] h4{font-size:.98rem}
[data-testid="stChatMessage"]:has([aria-label="Chat message from user"]){background:rgba(123,92,255,.10);border-color:rgba(123,92,255,.28)}
[data-testid="stExpander"] details{border-color:var(--line) !important;background:rgba(22,25,30,.55);border-radius:12px}
[data-baseweb="tab-highlight"]{background:var(--violet) !important;box-shadow:0 0 10px var(--violet)}
/* all seven artefact tabs fit next to the chat on a 1280 px wide screen, without the scroll arrow */
[data-testid="stTabs"] [role="tablist"]{gap:.5rem !important}
/* size each tab's native scroll container the same way as chatbox */
div:not([data-testid="stVerticalBlock"]):not([data-testid="stColumn"]):has(> [class*="st-key-tabbody-"]){
 height:var(--aise-tabbody,clamp(260px,calc(100dvh - 515px),660px)) !important;
 max-height:var(--aise-tabbody,clamp(260px,calc(100dvh - 515px),660px)) !important;
 flex:0 0 auto !important;overflow:hidden !important}
[data-testid="stVerticalBlockBorderWrapper"]:has(> div > [class*="st-key-tabbody-"]){
 height:var(--aise-tabbody,clamp(260px,calc(100dvh - 515px),660px)) !important;
 max-height:var(--aise-tabbody,clamp(260px,calc(100dvh - 515px),660px)) !important;
 overflow:hidden !important}
[class*="st-key-tabbody-"]{
 height:var(--aise-tabbody,clamp(260px,calc(100dvh - 515px),660px)) !important;
 max-height:var(--aise-tabbody,clamp(260px,calc(100dvh - 515px),660px)) !important;
 overflow-y:auto !important;overflow-x:hidden !important;
 overscroll-behavior:contain;padding:0 .4rem 1rem .1rem;box-sizing:border-box}
[class*="st-key-tabbody-"] > *{flex-shrink:0 !important}
[data-testid="stMetricValue"]{font-family:var(--serif)}

/* phase stepper */
.ai-stepper{display:flex;align-items:flex-start;margin:.1rem 0 1.1rem}
.ai-step{display:flex;flex-direction:column;align-items:center;width:118px;flex:0 0 auto;text-align:center;cursor:default}
.ai-dot{width:34px;height:34px;border-radius:50%;display:grid;place-items:center;font:600 .8rem var(--ui);
 border:1.5px solid #3A3F4B;color:var(--dim);background:var(--surface)}
.ai-step.done .ai-dot{background:linear-gradient(135deg,#8B6CFF,#5B3BE0);border-color:transparent;color:#fff;box-shadow:0 0 14px rgba(123,92,255,.55)}
.ai-step.now .ai-dot{border:2px solid var(--violet-hi);color:#fff;background:#1d1838;animation:aiPulse 2.4s ease-in-out infinite}
.ai-step.stale .ai-dot{background:rgba(245,179,66,.14);border-color:var(--warn);color:var(--warn);box-shadow:0 0 12px rgba(245,179,66,.35)}
.ai-lbl{margin-top:.45rem;font-size:.78rem;color:var(--muted);line-height:1.25}
.ai-lbl b{display:block;font:500 .66rem var(--ui);color:var(--dim);letter-spacing:.05em}
.ai-step.now .ai-lbl{color:var(--fg);font-weight:600}
.ai-step.stale .ai-lbl{color:var(--warn)}
.ai-who{margin-top:.35rem;display:flex;flex-direction:column;align-items:center;gap:.2rem}
.ai-who span{font:500 .7rem var(--ui);color:var(--dim);line-height:1.25;padding:.06rem .45rem;border-radius:999px;
 border:1px solid transparent;white-space:nowrap}
.ai-step.done .ai-who span{color:#8F84C9}
.ai-step.now .ai-who span{color:#EDE8FF;background:rgba(123,92,255,.20);border-color:rgba(168,149,255,.45);
 box-shadow:0 0 12px rgba(123,92,255,.40)}
.ai-bar{flex:1;height:2px;margin-top:17px;background:#2A2F3A;border-radius:2px;min-width:12px}
.ai-bar.done{background:linear-gradient(90deg,#7B5CFF,#A895FF);box-shadow:0 0 8px rgba(123,92,255,.6)}
.ai-bar.next{background:linear-gradient(90deg,#A895FF,#2A2F3A)}
@media (max-width:1400px){   /* the phases share the width instead of running over the edge */
 .ai-step{flex:0 1 118px;min-width:0}
 .ai-bar{min-width:6px}
 .ai-who span{font-size:.64rem;padding:.06rem .25rem}}
@keyframes aiPulse{0%,100%{box-shadow:0 0 0 4px rgba(123,92,255,.12),0 0 16px rgba(123,92,255,.45)}
 50%{box-shadow:0 0 0 8px rgba(123,92,255,.05),0 0 30px rgba(123,92,255,.85)}}

/* agent map: the orchestrator in the middle, light lines to the agents */
.ai-map{position:relative;display:grid;grid-template-columns:1fr 170px 1fr;height:236px;
 background:radial-gradient(420px 220px at 50% 50%,rgba(123,92,255,.16),transparent 70%),rgba(16,18,23,.55);
 border:1px solid var(--line);border-radius:18px;padding:12px 14px;overflow:hidden}
.ai-map svg{position:absolute;inset:12px 14px;width:calc(100% - 28px);height:calc(100% - 24px);z-index:0}
.ai-map path{fill:none;vector-effect:non-scaling-stroke}
.ai-map .ln-idle{stroke:rgba(255,255,255,.16);stroke-width:1;stroke-dasharray:3 5}
.ai-map .ln-done{stroke:rgba(168,149,255,.62);stroke-width:1.5;filter:drop-shadow(0 0 3px rgba(123,92,255,.6))}
.ai-map .ln-now{stroke:url(#aiGlow);stroke-width:2.4;filter:drop-shadow(0 0 4px rgba(168,149,255,.9))}
.ai-map .ln-flow{stroke:#fff;stroke-width:3;stroke-dasharray:6 94;stroke-linecap:round;
 filter:drop-shadow(0 0 6px #E8834A);animation:aiFlow 2.2s linear infinite}
@keyframes aiFlow{from{stroke-dashoffset:100}to{stroke-dashoffset:0}}
.ai-col{display:grid;grid-template-rows:repeat(4,1fr);z-index:1}
.ai-col.l{justify-items:end}.ai-col.r{justify-items:start}
.ai-agent{align-self:center;display:flex;gap:.55rem;align-items:center;width:min(86%,230px);padding:.38rem .6rem;
 border-radius:12px;background:rgba(22,25,30,.94);border:1px solid var(--line)}
.ai-agent .ic{font:600 .66rem var(--ui);color:var(--violet-hi);width:1.7rem;height:1.7rem;display:grid;place-items:center;border-radius:8px;
 background:rgba(123,92,255,.10);border:1px solid rgba(123,92,255,.25)}
.ai-agent b{display:block;font-size:.8rem;font-weight:600;color:var(--fg)}
.ai-agent>div{min-width:0}
.ai-agent small{display:block;font-size:.7rem;color:var(--dim);white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.ai-agent.done small{color:#B9AEFF}
.ai-agent.bad small{color:var(--bad)}
.ai-agent.now{border-color:rgba(232,131,74,.65);background:linear-gradient(135deg,rgba(60,40,110,.95),rgba(40,26,30,.95));
 box-shadow:0 0 18px rgba(232,131,74,.30),0 0 26px rgba(123,92,255,.35)}
.ai-agent.now small{color:#FFD2B0}
.ai-core{z-index:1;display:flex;flex-direction:column;align-items:center;justify-content:center;position:relative}
.ai-orb{width:86px;height:86px;border-radius:50%;position:relative;
 background:radial-gradient(circle at 34% 30%,#fff 0%,#d9ceff 9%,#8B6CFF 36%,#3d2296 68%,#160d30 100%);
 box-shadow:0 0 28px rgba(123,92,255,.75),0 0 70px rgba(232,131,74,.28),inset 0 0 18px rgba(255,255,255,.25);
 animation:aiOrb 4s ease-in-out infinite}
.ai-ring{position:absolute;top:50%;left:50%;width:132px;height:44px;margin:-34px 0 0 -66px;border-radius:50%;
 border:1px solid rgba(200,185,255,.40);border-top-color:rgba(255,200,160,.75);animation:aiSpin 9s linear infinite}
.ai-core .t{margin-top:.75rem;font:600 .8rem var(--serif);color:var(--fg)}
.ai-core .s{font-size:.62rem;color:var(--dim);font-family:var(--ui);white-space:nowrap}
@keyframes aiOrb{0%,100%{transform:scale(1)}50%{transform:scale(1.045)}}
@keyframes aiSpin{from{transform:rotate(-16deg) rotateX(0)}to{transform:rotate(344deg)}}
.ai-foot{display:flex;gap:1.1rem;flex-wrap:wrap;margin:.45rem .2rem 0;font-size:.72rem;color:var(--dim);font-family:var(--ui)}
.ai-foot b{color:var(--fg);font-weight:500}

/* decision card */
.ai-badge{display:inline-flex;align-items:center;gap:.45rem;font-size:.74rem;font-weight:600;padding:.25rem .7rem;border-radius:999px}
.ai-badge i{width:7px;height:7px;border-radius:50%;background:currentColor;box-shadow:0 0 8px currentColor}
.ai-badge.ready{color:#BFF5D2;background:rgba(74,222,128,.12);border:1px solid rgba(74,222,128,.35)}
.ai-badge.wait{color:#FFD9A0;background:rgba(245,179,66,.12);border:1px solid rgba(245,179,66,.35)}
.ai-badge.bad{color:#FFB0B0;background:rgba(240,106,106,.12);border:1px solid rgba(240,106,106,.45)}
.ai-badge.stale{color:#FFD9A0;background:rgba(245,179,66,.12);border:1px solid rgba(245,179,66,.35)}
.ai-title{font-family:var(--serif);font-size:1.45rem;font-weight:600;margin:.4rem 0 0;color:var(--fg);line-height:1.15}
.ai-title span{font-family:var(--ui);font-size:.8rem;color:var(--violet-hi);font-weight:500;margin-left:.4rem}
.ai-next{font-size:1.02rem;color:var(--fg);margin:.5rem 0 .1rem;line-height:1.45}
.ai-info{font-style:normal;font-size:.85rem;color:var(--dim);margin-left:.45rem;cursor:help}
.ai-chips{display:flex;flex-wrap:wrap;gap:.4rem;margin:.55rem 0 .35rem}
.ai-chip{font-size:.76rem;padding:.2rem .6rem;border-radius:999px;border:1px solid var(--line);background:rgba(255,255,255,.03);color:#D6DAE3}
.ai-chip.ok{border-color:rgba(74,222,128,.35);color:#A8F0C4;background:rgba(74,222,128,.07)}
.ai-chip.warn{border-color:rgba(245,179,66,.40);color:#FFD59A;background:rgba(245,179,66,.08)}
.ai-chip.bad{border-color:rgba(240,106,106,.45);color:#FFB0B0;background:rgba(240,106,106,.08)}

/* who answered, and the steps behind an answer */
.ai-head{display:flex;flex-wrap:wrap;align-items:center;gap:.45rem;margin-bottom:.25rem;font-size:.75rem}
.ai-head b{color:var(--fg);font-weight:600}
.ai-head .tag{font:500 .64rem var(--ui);padding:.08rem .45rem;border-radius:6px;letter-spacing:.03em}
.ai-head .tag.llm{color:#CFC4FF;background:rgba(123,92,255,.18);border:1px solid rgba(123,92,255,.35)}
.ai-head .tag.det{color:#A8F0C4;background:rgba(74,222,128,.10);border:1px solid rgba(74,222,128,.30)}
.ai-head .tag.rep{color:#FFD59A;background:rgba(245,179,66,.10);border:1px solid rgba(245,179,66,.30)}
.ai-head .m{color:var(--dim);font-family:var(--ui);font-size:.68rem}
ol.ai-tl{list-style:none;margin:.2rem 0 .1rem;padding:0 0 0 .2rem;border-left:1px solid rgba(168,149,255,.25)}
ol.ai-tl li{position:relative;padding:.15rem 0 .55rem 1.15rem;font-size:.82rem;color:#D6DAE3}
ol.ai-tl li::before{content:"";position:absolute;left:-5px;top:.42rem;width:9px;height:9px;border-radius:50%;
 background:var(--violet);box-shadow:0 0 8px var(--violet)}
ol.ai-tl li.bad::before{background:var(--bad);box-shadow:0 0 8px var(--bad)}
ol.ai-tl li.rep::before{background:var(--warn);box-shadow:0 0 8px var(--warn)}
ol.ai-tl li small{display:block;color:var(--dim);font-family:var(--ui);font-size:.7rem;margin-top:.1rem}

/* thinking indicator while an agent is computing a reply */
[data-testid="stChatMessage"]:has(.ai-think){
 border-color:rgba(168,149,255,.45);
 background:linear-gradient(135deg,rgba(123,92,255,.12),rgba(232,131,74,.06),rgba(22,25,30,.78));
 animation:aiThinkGlow 2s ease-in-out infinite}
.ai-think{display:flex;align-items:center;gap:.65rem;color:var(--muted);font-size:.9rem;padding:.15rem 0}
.ai-dots{display:inline-flex;gap:.28rem;align-items:center}
.ai-dots i{display:block;width:6px;height:6px;border-radius:50%;background:var(--violet-hi);
 box-shadow:0 0 8px rgba(123,92,255,.75);animation:aiBounce 1.2s ease-in-out infinite}
.ai-dots i:nth-child(2){animation-delay:.16s;background:#C79BFF}
.ai-dots i:nth-child(3){animation-delay:.32s;background:var(--glow);box-shadow:0 0 8px rgba(232,131,74,.75)}
@keyframes aiBounce{0%,80%,100%{transform:translateY(0);opacity:.35}40%{transform:translateY(-4px);opacity:1}}
@keyframes aiThinkGlow{0%,100%{box-shadow:0 0 0 0 rgba(123,92,255,.10)}50%{box-shadow:0 0 18px rgba(123,92,255,.25)}}
</style>"""


def esc(text: object) -> str:
    return html.escape(str(text))


def tokens(n: int) -> str:
    return f"{n / 1000:.1f}k" if n >= 1000 else str(n)


def duration(seconds: float) -> str:
    return f"{seconds / 60:.1f} min" if seconds >= 120 else f"{seconds:.0f} s" if seconds >= 10 else f"{seconds:.1f} s"


# ---------------------------------------------------------------- stepper
def stepper(orch: Orchestrator) -> str:
    stale, now, approved = orch.stale_phases(), orch.state.phase, orch.state.approved
    parts = []
    for i, p in enumerate(PHASES):
        number, name = str(p).split(" ", 1)
        if p == now:
            cls, mark = "now", str(i + 1)
        elif p in approved:
            cls, mark = ("stale", "!") if p in stale else ("done", "✓")
        else:
            cls, mark = "", str(i + 1)
        agents = [a for a in AGENTS if p in a[3]]
        tip = "; ".join(f"{a[0]}: {a[2]}" for a in agents)
        if cls == "stale":
            tip = "Out of date: something it is built from changed. " + tip
        who = "".join(f'<span>{esc(a[0])}</span>' for a in agents)   # each agent by its full name: eight in all
        parts.append(f'<div class="ai-step {cls}" title="{esc(tip)}"><div class="ai-dot">{mark}</div>'
                     f'<div class="ai-lbl"><b>{esc(number)}</b>{esc(name)}</div><div class="ai-who">{who}</div></div>')
        if i + 1 < len(PHASES):
            nxt = PHASES[i + 1]
            bar = "done" if p in approved and (nxt in approved or nxt == now) else "next" if p == now else ""
            parts.append(f'<div class="ai-bar {bar}"></div>')
    return '<div class="ai-stepper">' + "".join(parts) + "</div>"


# ---------------------------------------------------------------- agent map
def llm_calls(orch: Orchestrator) -> list[dict]:
    return [json.loads(line) for line in orch.ws.read("llm_calls.jsonl").splitlines() if line.strip()]


def agent_map(orch: Orchestrator) -> str:
    calls, phase, approved = llm_calls(orch), orch.state.phase, orch.state.approved
    cards, lines = {"l": [], "r": []}, []
    for k, (name, icon, role, phases) in enumerate(AGENTS):
        mine = [c for c in calls if c.get("agent") == name]
        seconds = sum(c.get("seconds", 0) for c in mine)
        tok = sum(c.get("input_tokens", 0) + c.get("output_tokens", 0) for c in mine)
        if phase in phases:
            state, line = "now", f"in charge of {str(phase).split(' ', 1)[0]} · " + (
                f"{len(mine)} runs" if mine else "your turn")
        elif mine and mine[-1].get("error"):
            state, line = "bad", f"last run failed: {mine[-1]['error']}"
        elif mine:
            state, line = "done", f"✓ {len(mine)} run{'s' * (len(mine) != 1)} · {duration(seconds)} · {tokens(tok)} tok"
        elif any(p in approved for p in phases):
            state, line = "done", "✓ done"
        else:
            state, line = "", role
        side, row = ("l", k) if k < 4 else ("r", k - 4)
        y = 12.5 + 25 * row
        x0, x1 = (50, 22) if side == "l" else (50, 78)
        d = f"M{x0} 50 C {x0 + (x1 - x0) * 0.35} 50, {x0 + (x1 - x0) * 0.55} {y}, {x1} {y}"
        lines.append(f'<path class="ln-{"now" if state == "now" else "done" if state == "done" else "idle"}" d="{d}"/>')
        if state == "now":
            lines.append(f'<path class="ln-flow" pathLength="100" d="{d}"/>')
        cards[side].append(f'<div class="ai-agent {state}" title="{esc(role)}"><span class="ic">{icon}</span>'
                           f'<div><b>{esc(name)}</b><small>{esc(line)}</small></div></div>')
    svg = ('<svg viewBox="0 0 100 100" preserveAspectRatio="none"><defs><linearGradient id="aiGlow" x1="0" x2="1">'
           '<stop offset="0" stop-color="#A895FF"/><stop offset="1" stop-color="#E8834A"/></linearGradient></defs>'
           + "".join(lines) + "</svg>")
    core = ('<div class="ai-core"><div class="ai-orb"></div><div class="ai-ring"></div>'
            f'<div class="t">Orchestrator</div><div class="s">writes · checks · asks you</div></div>')
    total = sum(c.get("input_tokens", 0) + c.get("output_tokens", 0) for c in calls)
    seconds = sum(c.get("seconds", 0) for c in calls)
    foot = (f'<div class="ai-foot"><span><b>{len(calls)}</b> LLM runs</span><span><b>{duration(seconds)}</b> model time</span>'
            f'<span><b>{tokens(total)}</b> tokens</span><span>checks without LLM: design · code · drift · pytest · deploy</span></div>')
    return (f'<div class="ai-map">{svg}<div class="ai-col l">{"".join(cards["l"])}</div>{core}'
            f'<div class="ai-col r">{"".join(cards["r"])}</div></div>{foot}')


# ---------------------------------------------------------------- decision card
def chip(text: str, kind: str = "") -> str:
    return f'<span class="ai-chip {kind}">{esc(text)}</span>'


def next_step(orch: Orchestrator) -> str:
    """One sentence: what the developer does now, from the state of the phase."""
    phase, ws, report = orch.state.phase, orch.ws, orch.state.test_report
    if phase == Phase.REQUIREMENTS:
        if not orch.graph.of_kind("requirement"):
            return "Describe your software in the chat on the left, then answer the agent's questions."
        return "Check the requirements on the right, change them in the chat or by hand, then approve."
    if phase == Phase.DESIGN:
        if not ws.files("design", "*.mmd"):
            return "Press Create the design."
        return "Look at the diagrams, ask why in the chat, let the reviewer look, then approve."
    if phase == Phase.REFINEMENT:
        return "Comment on a diagram in the chat, or approve if the design fits."
    if phase == Phase.CODE:
        return "Press Generate code." if not ws.files("src") else "Read the code, check the drift, then approve."
    if phase == Phase.TEST:
        if orch.state.injected_bug:
            return "A bug is injected: analyse the failures, or undo it."
        if not ws.files("tests", "test_*.py"):
            return "Press Generate tests."
        if not report:
            return "Press Run tests."
        if not report.ok:
            return "Tests fail: press Analyse failures, then Apply proposed fix."
        return "All tests pass. Inject a bug in the Tests tab to see that they catch it, then approve."
    if phase == Phase.DEPLOY:
        return "Press Generate deployment." if not ws.files("deploy") else "Start the app to see that it runs, then approve."
    if t := orch.state.pending_ticket:
        return f"Answer the questions of {t['id']} in the chat, then press Apply ticket."
    return "Paste a ticket in the chat: a bug report, a change request or a new requirement."


def decision_head(orch: Orchestrator, guide: str, *, missing: str, design_problems, drift) -> str:
    phase, ws, g, report = orch.state.phase, orch.ws, orch.graph, orch.state.test_report
    stale = orch.stale_phases()
    chips = []
    reqs = len(g.of_kind("requirement"))
    if phase == Phase.REQUIREMENTS:
        if reqs:
            chips.append(chip(f"{reqs} requirements", "ok"))
    if phase in (Phase.DESIGN, Phase.REFINEMENT):
        n = len(ws.files("design", "*.mmd"))
        chips.append(chip(f"{n} diagrams", "ok" if n else ""))
        if design_problems is not None:
            chips.append(chip("design check passed", "ok") if not design_problems
                         else chip(f"design check: {len(design_problems)} problems", "bad"))
        if orch.state.review:
            chips.append(chip(f"{len(orch.state.review)} review findings open", "warn"))
    if phase == Phase.CODE:
        n = len(ws.files("src", "*.py"))
        chips.append(chip(f"{n} source files", "ok" if n else ""))
    if drift is not None and phase in (Phase.CODE, Phase.TEST, Phase.MAINTENANCE):
        chips.append(chip("code and class diagram in sync", "ok") if drift.in_sync else chip("drift: code ≠ diagram", "bad"))
    if phase == Phase.TEST:
        if report:
            chips.append(chip(f"{report.passed} passed · {report.failed + report.errors} failing",
                              "ok" if report.ok else "bad"))
        else:
            chips.append(chip("tests not run yet"))
        if orch.state.injected_bug:
            chips.append(chip("injected bug active", "bad"))
        if untested := g.uncovered("requirement", "test"):
            chips.append(chip(f"{len(untested)} requirements without tests", "warn"))
    if phase == Phase.DEPLOY:
        if ws.files("deploy"):
            chips.append(chip("deployment check passed", "ok") if not orch.deployment_problems()
                         else chip("deployment check: problems", "bad"))
        if smoke := orch.state.smoke:
            chips.append(chip("app started", "ok") if smoke["ok"] else chip("app failed to start", "bad"))
        if docker := orch.state.docker:
            chips.append(chip("Docker check passed", "ok") if docker["ok"] else
                         chip("Docker check failed", "bad") if docker["available"] else chip("Docker not running"))
    if phase == Phase.MAINTENANCE:
        if report and not report.ok:
            chips.append(chip(f"{report.failed + report.errors} tests failing", "bad"))
        if t := orch.state.pending_ticket:
            chips.append(chip(f"{t['id']} waiting for apply", "warn"))
        chips.append(chip(f"{orch.state.ticket_count} tickets"))
    if stale:
        chips.append(chip("out of date: " + ", ".join(str(p).split(" ", 1)[0] for p in stale), "warn"))

    if missing:
        kind, text = "wait", "Your turn"
    elif any("ai-chip bad" in c for c in chips):   # a failing check does not lock Approve, but it is not "ready"
        kind, text = "bad", "Checks failing – review before approving"
    elif stale:
        kind, text = "stale", "Ready, but earlier phases are out of date"
    else:
        kind, text = "ready", "Ready for your approval"
    badge = f'<span class="ai-badge {kind}"><i></i>{text}</span>'
    return (f'{badge}<div class="ai-next">{esc(next_step(orch))}<i class="ai-info" title="{esc(guide)}">ⓘ</i></div>'
            + (f'<div class="ai-chips">{"".join(chips)}</div>' if chips else ""))


# ---------------------------------------------------------------- chat: who answered, and how
def runs(steps: list[dict]) -> list[dict]:
    return [s for s in steps if not s.get("replayed")]


def message_head(m: ChatMessage) -> str:
    real = runs(m.steps)
    if real:
        tag = '<span class="tag llm">LLM</span>'
        seconds = sum(s.get("seconds", 0) for s in real)
        tok = sum(s.get("input_tokens", 0) + s.get("output_tokens", 0) for s in real)
        meta = f"{esc(m.phase)} · {duration(seconds)} · {tokens(tok)} tokens"
    elif m.steps:
        tag, meta = '<span class="tag rep">replayed</span>', f"{esc(m.phase)} · from the cache, no model call"
    elif m.role == "assistant" and m.agent in CHECKS:
        tag, meta = '<span class="tag det">no LLM</span>', esc(m.phase)
    elif m.role == "assistant":
        tag, meta = '<span class="tag llm">LLM</span>', esc(m.phase)
    else:
        tag, meta = "", esc(m.phase)
    return f'<div class="ai-head"><b>{esc(m.agent)}</b>{tag}<span class="m">{meta}</span></div>'


def steps_label(steps: list[dict]) -> str:
    real = runs(steps)
    if not real:
        return f"↺ {len(steps)} step{'s' * (len(steps) != 1)} replayed from the cache"
    seconds = sum(s.get("seconds", 0) for s in real)
    failed = sum(1 for s in real if s.get("error"))
    agents = list(dict.fromkeys(s["agent"] for s in steps))
    what = ", ".join(agents[:3]) + (f" +{len(agents) - 3}" if len(agents) > 3 else "")
    return (f"{len(steps)} step{'s' * (len(steps) != 1)} · {what} · {duration(seconds)}"
            + (f" · {failed} failed" if failed else ""))


def steps_html(steps: list[dict]) -> str:
    items = []
    for s in steps:
        agent = esc(s.get("agent", ""))
        if s.get("replayed"):
            items.append(f'<li class="rep"><b>{agent}</b> answer replayed from the cache'
                         "<small>mock mode: no model call</small></li>")
            continue
        requests = s.get("requests", 0)
        meta = (f"{requests} request{'s' * (requests != 1)} · {duration(s.get('seconds', 0))} · "
                f"{tokens(s.get('input_tokens', 0))} in · {tokens(s.get('output_tokens', 0))} out")
        if s.get("error"):
            items.append(f'<li class="bad"><b>{agent}</b> failed: {esc(s["error"])}<small>{meta}</small></li>')
            continue
        items.append(f"<li><b>{agent}</b> answered<small>{meta}</small></li>")
        if (n := s.get("submissions")) is not None:
            text = ("handed in no answer through its submit tool; the orchestrator checked the answer" if n == 0 else
                    "handed in 1 answer through its submit tool, which ran the check" if n == 1 else
                    f"handed in {n} answers: the check sent the first one back with its problems")
            items.append(f"<li><b>Self-check</b> {text}<small>deterministic check, no LLM (D40)</small></li>")
    return '<ol class="ai-tl">' + "".join(items) + "</ol>"


def thinking(agent: str, text: str) -> str:
    return (f'<div class="ai-head"><b>{esc(agent)}</b><span class="tag llm">LLM</span>'
            '<span class="m">working…</span></div>'
            f'<div class="ai-think"><span class="ai-dots"><i></i><i></i><i></i></span>'
            f'<span>{esc(text)}</span></div>')


# Locks the outer viewport and gives the left chat column (--aise-chatcol) and the right native tab containers
# (--aise-tabbody) the exact remaining height below the dynamic header.
FIT_CHAT = """<script>
const win = window.parent;
const doc = win.document;

if (typeof win.__aiseFitCleanup === 'function') {
  win.__aiseFitCleanup();
}

const BOTTOM_PAD = 10;       // + 6px padding-bottom in .aise-chat-col = 16px
const TABS_BOTTOM_PAD = 16;  // matches padding-bottom: 1rem on stMainBlockContainer
let raf = 0;
let timer = 0;
let trackedBox = null;
let lastBoxH = 0;
let stickBottom = true;

function setVar(name, value) {
  const root = doc.documentElement;
  if (root.style.getPropertyValue(name) !== value) {
    root.style.setProperty(name, value);
  }
}

function setOnlyClass(cls, targets) {
  const want = new Set(targets.filter(Boolean));
  doc.querySelectorAll('.' + cls).forEach((el) => {
    if (!want.has(el)) el.classList.remove(cls);
  });
  want.forEach((el) => {
    if (!el.classList.contains(cls)) el.classList.add(cls);
  });
}

function tagChatFlex(box, input) {
  let colBlock = box.parentElement;
  while (colBlock && !colBlock.contains(input)) {
    colBlock = colBlock.parentElement;
  }
  if (!colBlock) return null;

  let chatSlot = box;
  while (chatSlot.parentElement && chatSlot.parentElement !== colBlock) {
    chatSlot = chatSlot.parentElement;
  }
  let inputSlot = input;
  while (inputSlot.parentElement && inputSlot.parentElement !== colBlock) {
    inputSlot = inputSlot.parentElement;
  }
  const inners = [];
  let cur = box.parentElement;
  while (cur && cur !== chatSlot) {
    inners.push(cur);
    cur = cur.parentElement;
  }

  setOnlyClass('aise-chat-col', [colBlock]);
  setOnlyClass('aise-chat-slot', [chatSlot]);
  setOnlyClass('aise-chat-inner', inners);
  setOnlyClass('aise-input-slot', [inputSlot]);
  return colBlock;
}

function resetOuterScroll(colBlock) {
  const root = doc.documentElement;
  const els = [
    root,
    doc.body,
    doc.querySelector('.stApp'),
    doc.querySelector('[data-testid="stAppViewContainer"]'),
    doc.querySelector('[data-testid="stMain"], section.main'),
    doc.querySelector('[data-testid="stMainBlockContainer"]'),
    colBlock,
    colBlock && colBlock.closest('[data-testid="stColumn"]'),
  ];
  for (const el of els) {
    if (el && el.scrollTop) el.scrollTop = 0;
  }
  if (win.scrollY) win.scrollTo(0, 0);
}

function fit() {
  raf = 0;
  const root = doc.documentElement;
  const box = doc.querySelector('.st-key-chatbox');
  const input = doc.querySelector('[data-testid="stChatInput"]');
  const tabs = doc.querySelector('[data-testid="stTabs"]');
  if (!box || !input || !tabs) {
    root.classList.remove('aise-locked');
    return;
  }

  const colBlock = tagChatFlex(box, input);
  if (!colBlock) return;

  const main = doc.querySelector('[data-testid="stMain"], section.main') || root;
  const locked = root.classList.contains('aise-locked');
  if (locked) resetOuterScroll(colBlock);

  const scrollTop = locked ? 0 : (main.scrollTop || 0);
  const colTop = colBlock.getBoundingClientRect().top + scrollTop;
  const tabsTop = tabs.getBoundingClientRect().top + scrollTop;

  const bodies = Array.from(tabs.querySelectorAll('[class*="st-key-tabbody-"]'));
  const activeBody = bodies.find((el) => !el.closest('[hidden]') && el.getBoundingClientRect().width > 0);
  const tabList = tabs.querySelector('[role="tablist"]');
  const bodyTop = activeBody
    ? activeBody.getBoundingClientRect().top + scrollTop
    : (tabList ? Math.ceil(tabList.getBoundingClientRect().bottom + scrollTop + 16) : tabsTop + 56);

  const vh = win.innerHeight;
  const chatColH = Math.floor(vh - colTop - BOTTOM_PAD);
  const tabBodyH = Math.floor(vh - bodyTop - TABS_BOTTOM_PAD);
  const sideBySide = Math.abs(colTop - tabsTop) < 40;

  if (sideBySide && chatColH >= 260 && tabBodyH >= 200) {
    root.classList.add('aise-locked');
    setVar('--aise-chatcol', chatColH + 'px');
    setVar('--aise-tabbody', tabBodyH + 'px');
    resetOuterScroll(colBlock);
  } else {
    root.classList.remove('aise-locked');
    setVar('--aise-chat', '420px');
    setVar('--aise-tabbody', Math.max(420, Math.floor(vh * 0.65)) + 'px');
  }
}

function schedule(delayed = false) {
  if (!raf) raf = win.requestAnimationFrame(fit);
  if (delayed) {
    win.clearTimeout(timer);
    timer = win.setTimeout(() => schedule(false), 220);
  }
}

const onBoxScroll = () => {
  if (!trackedBox || trackedBox.clientHeight !== lastBoxH) return;
  stickBottom = trackedBox.scrollHeight - trackedBox.clientHeight - trackedBox.scrollTop < 28;
};

const boxRo = new win.ResizeObserver(() => {
  if (!trackedBox) return;
  const h = trackedBox.clientHeight;
  if (h < lastBoxH && stickBottom) {
    trackedBox.scrollTop = trackedBox.scrollHeight - h;
  }
  lastBoxH = h;
});

const mainBlock = doc.querySelector('[data-testid="stMainBlockContainer"]') || doc.body;
const ro = new win.ResizeObserver(() => schedule(false));
ro.observe(mainBlock);
const observed = new Set([mainBlock]);

function syncTargets() {
  for (const el of observed) {
    if (el !== mainBlock && !el.isConnected) {
      ro.unobserve(el);
      observed.delete(el);
    }
  }
  for (const sel of ['.st-key-decision', '.ai-map']) {
    const el = doc.querySelector(sel);
    if (el && !observed.has(el)) {
      ro.observe(el);
      observed.add(el);
    }
  }
  const box = doc.querySelector('.st-key-chatbox');
  if (box !== trackedBox) {
    if (trackedBox) {
      trackedBox.removeEventListener('scroll', onBoxScroll);
      boxRo.unobserve(trackedBox);
    }
    trackedBox = box;
    if (trackedBox) {
      lastBoxH = trackedBox.clientHeight;
      stickBottom = trackedBox.scrollHeight - trackedBox.clientHeight - trackedBox.scrollTop < 28;
      trackedBox.addEventListener('scroll', onBoxScroll, { passive: true });
      boxRo.observe(trackedBox);
    }
  }
}

const mo = new win.MutationObserver((records) => {
  syncTargets();
  const toggled = records.some((r) => r.type === 'attributes');
  schedule(toggled);
});
mo.observe(mainBlock, {
  childList: true,
  subtree: true,
  attributes: true,
  attributeFilter: ['open', 'hidden', 'aria-selected', 'aria-hidden'],
});

const onResize = () => schedule(true);
const onClick = (e) => {
  if (e.target && e.target.closest('[role="tab"]')) schedule(true);
};
win.addEventListener('resize', onResize);
mainBlock.addEventListener('click', onClick);
syncTargets();
fit();

win.__aiseFitCleanup = () => {
  if (raf) win.cancelAnimationFrame(raf);
  win.clearTimeout(timer);
  if (trackedBox) trackedBox.removeEventListener('scroll', onBoxScroll);
  boxRo.disconnect();
  ro.disconnect();
  mo.disconnect();
  win.removeEventListener('resize', onResize);
  mainBlock.removeEventListener('click', onClick);
};
</script>"""
