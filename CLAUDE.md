# CLAUDE.md

Instructions for AI coding assistants (Claude Code, Codex) working on this repo.

## What this is
`aise` is a multi-agent environment that guides a developer through P1 Requirements, P2 Design, P3 Refinement, P4 Code, P5 Testing, P6 Deployment, P7 Maintenance. Grading focuses on everything except code generation. The full assignment is in `../Project-Requirements-2026.pdf`.

## Architecture rules
- **Agents propose, the orchestrator persists.** Agents return Pydantic models (`output_type`). Only `orchestrator.py` and `tools/workspace.py` write artefacts to disk. Exception: tools an agent calls explicitly (e.g. `run_pytest`).
- **The developer approves every phase.** Never advance a phase without `Orchestrator.approve()`.
- **Traceability first.** Every artefact element has an ID and is linked in `trace/graph.py`:
  `REQ-n` (requirement) → `UC-n` (use case) / `CLS-Name` (class) → `src/...` (file) → `test_req_n_...` (test).
  Generated code carries `# Implements: REQ-1, CLS-TodoList` comments; test names start with `test_req_<n>_`.
- **Diagrams are Mermaid** text in `showcases/<name>/design/*.mmd`.
- **One LLM entry point:** `llm.get_model()`. Always run agents through `Orchestrator._run()` so caching and mock mode work.
- **Drift detection is deterministic code**, not an LLM: `tools/drift.py` compares the class diagram with the Python AST.

## Layout
```
src/aise/config.py         settings from .env
src/aise/llm.py            OpenRouter / DeepSeek model for the Agents SDK
src/aise/orchestrator.py   phase state machine, runs agents, writes artefacts
src/aise/agents/           one module per agent, each exposes build_agent()
src/aise/tools/            workspace (files), pytest runner, drift, git
src/aise/trace/graph.py    traceability graph (trace.json per showcase)
src/aise/ui/app.py         Streamlit UI: chat + artefact tabs
showcases/<name>/          generated artefacts per showcase project
tests/                     tests for the environment itself (no LLM calls)
docs/                      decisions, report notes, AI log, architecture (see Documentation duty)
.claude/commands/          /log, /decision, /showcase
```

## Commands
```bash
source .venv/bin/activate
pytest                                   # environment tests, offline
streamlit run src/aise/ui/app.py         # start the UI
AISE_MOCK=1 streamlit run src/aise/ui/app.py   # replay cached LLM answers only
```

## Conventions
- Python 3.11+, type hints, Pydantic models for all agent outputs.
- Keep agent instructions in the agent module as a module-level `INSTRUCTIONS` string.
- Tests in `tests/` must not call the LLM. Use fake outputs.
- LLM: only `deepseek/deepseek-v4.1-flash-1017` via OpenRouter (course rule, daily budget). Never hardcode the key; never read or commit `.env` (use `.env.example`).
- Small commits with clear messages. **No AI co-author trailers** (no `Co-authored-by: Claude`, no "Generated with" lines).

## Documentation duty (IMPORTANT: the individual reports depend on it)
Each of us writes a 6-page report on the design choices, what failed, and how we used AI to build this. Record it while working, not afterwards:

| When | Where | What |
|---|---|---|
| A design or architecture choice is made or changed | `docs/decisions.md` | New `Dn` entry (Context / Decision / Why / Consequences). Never delete: mark old ones `superseded by Dn`. |
| An agent or phase works well or badly, a limit shows up | `docs/report-notes.md` under P1 to P7 | Date, what happened, evidence (file, commit, screenshot). Record failures honestly. |
| Any task done with an AI assistant | `docs/ai-log.md` | One row: date, who, tool + mode (prompting, completion, agentic), task, what worked / failed. |
| Architecture changes (agents, tools, data flow) | `docs/architecture.md` | Keep the diagram current (needed for C4). |

**Definition of done** for every task: `pytest` passes, the docs above are updated, then commit. At the end of a session run `/log`.
If you are unsure whether something is a decision worth recording: record it, briefly.

## Grading criteria to keep in mind
C1 phases beyond coding · C2 artefacts stay aligned under change · C3 usability · C4 documented agent architecture · C5 developer connected to the code (navigate requirement ↔ diagram ↔ code) · C6 three showcases end to end · C7 artefact quality (a test must fail on an injected bug). Code generation alone earns nothing.

## Showcases (planned)
- small: *Putzplan-Roulette*, CLI that assigns flat-share chores fairly, with a hall of shame (live demo)
- medium: tbd
- larger: *Buzzword-Bingo Live*, real-time multiplayer bingo for lectures, several services, LLM generates cards from slides
