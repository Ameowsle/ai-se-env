# Design decisions

Every design decision about the environment, including the ones we changed later. The final report must explain "the design choices you made and the ones you changed along the way", so entries are never deleted: a changed decision gets `Status: superseded by Dn`.

Format: **Dn Title** · Date · Status, then Context / Decision / Why / Consequences.

---

**D1 Own orchestration with the OpenAI Agents SDK** · 2026-12-03 · accepted
- Context: We need a multi-agent system, not "a fixed script with a few prompts" (C4).
- Decision: Own orchestrator + agents built with the OpenAI Agents SDK. Coding agents like Codex or Claude Code are not the core of the environment.
- Why: We can explain every agent, tool and handoff. The SDK is model agnostic (any OpenAI-compatible endpoint) and supports structured outputs and tools.
- Consequences: More own code than wrapping an existing coding agent.

**D2 LLM: DeepSeek v4.1 Flash via OpenRouter** · 2026-12-03 · accepted
- Context: Course disabled the OpenAI keys and provides one OpenRouter key per group with a daily budget.
- Decision: `deepseek/deepseek-v4.1-flash-1017` for all agents.
- Why: Allowed model, 1M context, tool calls and structured outputs, very cheap.
- Consequences: Daily limit can stop development or the demo → D9 (cache + mock mode).

**D3 Agents propose, the orchestrator persists** · 2026-12-03 · accepted
- Decision: Agents return Pydantic objects (structured output). Only the orchestrator writes files and updates the trace graph.
- Why: Deterministic, testable without LLM, every write passes one place where traceability is maintained.
- Consequences: Agents cannot freely edit files; tool use is limited to reading (`read_file`, `trace`) and running tests.

**D4 UML in Mermaid** · 2026-12-03 · accepted
- Why: Text that agents can read and write, rendered directly in the UI, diffable in git.
- Consequences: Mermaid has no native use case diagram → approximated with a flowchart.

**D5 Traceability through IDs and code annotations** · 2026-12-03 · accepted
- Decision: `REQ-n`, `UC-n`, `CLS-Name`, `# Implements:` comments, test names `test_req_<n>_*`. The trace graph is rebuilt from these annotations after every change.
- Why: Hand edits by the developer are picked up automatically (C2, C5).
- Consequences: Relies on the LLM keeping the annotations; missing ones show up as "requirements without tests/classes".

**D6 Deterministic drift detection** · 2026-12-03 · accepted
- Decision: Class diagram vs. Python AST is compared by plain code, not by an LLM.
- Why: Reliable and explainable; the LLM is only used to repair drift, in the direction the developer chooses.
- Consequences: Only classes and public methods, only Python.

**D7 Developer stays in control: approval gate and clarifying questions** · 2026-12-03 · accepted
- Context: Guest lecture 16.11.: "how much do you ask back to the user" and "who decides what is good enough" are design decisions.
- Decision: Every phase ends only on *Approve*. The RequirementsAgent asks up to 5 questions when something changes the design and makes minor assumptions explicit instead of asking.
- Why: Counters vibe coding (C5); the developer decides what is good enough, not the agent.
- Consequences: Slower than full automation; more clicks in the demo.

**D8 Role of the AI: assistant that proposes** · 2026-12-03 · accepted
- Context: Guest lecture: every tool implicitly gives the AI a role (peer, subordinate, expert).
- Decision: Agents propose and explain (rationale, review findings, impact analysis); the developer accepts, edits or rejects.
- Consequences: The UI always shows the agent name and its reasoning next to the artefact.

**D9 Cache every LLM answer, replay in mock mode** · 2026-12-03 · accepted
- Why: Daily budget (D2) and "the demo must not depend on a single fragile API key" (requirements PDF).
- Consequences: Replay only works for the exact same sequence of inputs.

**D10 Attribution: agents as git authors** · 2026-12-03 · accepted (opt-in)
- Context: Guest lecture: can you tell in a commit whether the developer or an agent wrote the code?
- Decision: With `AISE_AUTOCOMMIT=1`, approved artefacts are committed with the producing agent as author and `Approved-by: developer`.
- Consequences: Hand edits by the developer appear as normal commits, so the history shows who wrote what.

**D11 Ticket-based maintenance with impact analysis** · 2026-12-03 · accepted
- Context: Guest lecture: maintenance is usually ticket based; how much the human is involved is a design decision.
- Decision: A ticket first produces an impact analysis (which artefacts change, in which order). Nothing changes until the developer clicks *Apply ticket*; then requirements → design → code → tests → deployment are updated, tests and drift check run.
- Consequences: Mixed human/AI process instead of full automation.

**D12 Streamlit UI** · 2026-12-03 · accepted
- Why: Chat + artefact tabs in pure Python, fast to build; a polished UI is secondary per the requirements.

**D13 Showcases chosen to cover one kind of change each** · 2026-12-03 · accepted (medium still open)
- Context: C2 asks for one change of each kind (requirement, design, code). C6 asks for three projects of increasing size; the larger one should expose limits.
- Decision: small = Putzplan-Roulette (CLI, requirement change, live demo); medium = tbd (design change); larger = Buzzword-Bingo Live (real time, several services; hand edit detected as drift, plus a bug ticket).
- Why: Vague, everyday descriptions force the RequirementsAgent to ask questions; the three maintenance changes together cover C2 instead of repeating the same kind three times.
- Consequences: The generated bingo app must work without an API key (fixed word list), LLM-generated cards are optional.

**D14 Evidence index per grading criterion** · 2026-12-03 · accepted
- Decision: `evidence/README.md` lists, per criterion C1 to C7, what we show, where, and whether it is done. Evidence files are only created from real runs.
- Why: With 11 days left we build towards what can be shown; the index doubles as checklist for demo and report.

**D15 Issues, branches and CI for our own work** · 2026-12-03 · accepted
- Decision: One GitHub issue per task with a criterion label, branch per issue, pull request, GitHub Actions runs the offline tests on every push.
- Why: Two people work in parallel with AI assistants that change many files; issues split the work, CI catches breakage, the history shows who did what for the reports.
- Consequences: Slight overhead; tiny fixes may go straight to `main`.
