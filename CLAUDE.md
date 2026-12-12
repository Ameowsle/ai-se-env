# CLAUDE.md

Instructions for AI coding assistants (Claude Code, Codex) working on this repo.

## What this is
`aise` is a multi-agent environment that guides a developer through P1 Requirements, P2 Design, P3 Refinement, P4 Code, P5 Testing, P6 Deployment, P7 Maintenance. Grading focuses on everything except code generation. The assignment is `docs/course/Project-Requirements-2026.pdf`; read our summary `docs/course/requirements-summary.md` before architectural work.

## Deadlines
| What | When |
|---|---|
| Presentation, about 12 minutes, live demo required | 2026-12-14 |
| Code submission (this repo incl. showcases) | 2026-12-16, 23:59 CET |
| Individual reports | 2026-12-30, 23:59 CET |

Prioritise by deadline and by evidence: a feature that cannot be shown in the demo or cited in `evidence/` comes last.

## Architecture rules
- **Agents propose, the orchestrator persists.** Agents return Pydantic models (`output_type`). Only `orchestrator.py` and `tools/workspace.py` write artefacts to disk. An agent's tools never write to the project.
- **Agents check themselves (D40).** An agent that produces an artefact hands its answer in through one tool, `submit_<artefact>` (`agents/selfcheck.py`, `Orchestrator._produce()`), which runs the phase's deterministic check on the proposal (in memory or in `Workspace.sandbox()`) and returns the problems. At most two answers; then the orchestrator writes the last one and checks again. If the tool run gives nothing usable, the agent answers without a tool and the orchestrator corrects once. Do not give agents read tools: context goes into the prompt (D37, D38). `AISE_SELF_CHECK=0` turns the tools off.
- **The developer approves every phase.** Never advance a phase without `Orchestrator.approve()`.
- **Traceability first.** Every artefact element has an ID and is linked in `trace/graph.py`:
  `REQ-n` (requirement) → `UC-n` (use case) / `CLS-Name` (class) → `src/...` (file) → `test_req_n_...` (test).
  Generated code carries `# Implements: REQ-1, CLS-TodoList` comments; test names start with `test_req_<n>_`.
- **Diagrams are Mermaid** text in `showcases/<name>/design/*.mmd`.
- **One LLM entry point:** `llm.get_model()`. Always run agents through `Orchestrator._produce()` (with a submit tool) or `Orchestrator._run()` (plain answer) so caching and mock mode work.
- **Drift detection is deterministic code**, not an LLM: `tools/drift.py` compares the class diagram with the Python AST.
- **Design changes go through `Orchestrator._design()`.** A question (`action: answer`) writes nothing. A change is written, checked by `tools/design_check.py` (Mermaid structure, sequence calls vs. class diagram, requirement coverage) and sent back to the DesignAgent at most once; what remains is a warning for the developer, not a gate. `design/index.json` holds the kind of every diagram and the elements with their requirement links. An update keeps the diagrams it does not return; a diagram is deleted only when the agent names it in `removed`. The design prompt holds only what the developer typed and what the DesignAgent answered, never the output of buttons, so that mock mode can replay it.
- **Trace queries follow link direction** (`downstream`, `upstream`). Never treat two requirements as related because they share a diagram or a file. For maintenance use `impact`: up to the requirements behind a node, then everything below them.

## Layout
```
src/aise/config.py         settings from .env
src/aise/llm.py            OpenRouter / DeepSeek model for the Agents SDK
src/aise/orchestrator.py   phase state machine, runs agents, writes artefacts
src/aise/agents/           one module per agent, each exposes build_agent()
src/aise/tools/            workspace (files), pytest runner, design check, drift, git, deployment check, Docker check,
                           bug injection (mutation), code navigation
src/aise/runner.py         demo runner: drives the orchestrator from demo/<showcase>.txt, writes run-log.md
src/aise/trace/graph.py    traceability graph (trace.json per showcase)
src/aise/ui/app.py         Streamlit UI: chat + artefact tabs
showcases/<name>/          generated artefacts per showcase project (+ run-log.md, stats.json, llm_calls.jsonl)
demo/                      one script of developer steps per showcase, for the demo runner
tests/                     tests for the environment itself (no LLM calls)
docs/                      decisions, report notes, AI log, architecture (see Documentation duty)
docs/course/               assignment PDF and our summary (reference only)
evidence/                  proof per grading criterion C1 to C7, index in evidence/README.md
.claude/commands/          /log, /decision, /showcase
.github/workflows/ci.yml   runs pytest on every push and pull request
```

## Commands
```bash
source .venv/bin/activate
pytest                                   # environment tests, offline
streamlit run src/aise/ui/app.py         # start the UI
AISE_MOCK=1 streamlit run src/aise/ui/app.py   # replay cached LLM answers only
AISE_MOCK=auto streamlit run src/aise/ui/app.py   # cached answer if recorded, else the real model (live demo)
AISE_SELF_CHECK=0 streamlit run src/aise/ui/app.py   # agents without submit tools (state before D40)
PYTHONPATH=src python -m aise.runner demo/1-putzplan.txt --fresh   # produce a showcase from its script
```

`AISE_SHOWCASES_DIR=<folder>` points the environment at another projects folder (used by the UI tests and for demo copies).
The LLM budget is $10 per day for the whole OpenRouter workspace and resets at 00:00 UTC; when it is used up every call fails with a 403. Develop against fake outputs (`tests/test_orchestrator.py`) and use the real model sparingly.

macOS gotcha: in a folder synced by iCloud (e.g. Desktop), files inside `.venv` get the `hidden` flag and Python 3.13+ then ignores the `.pth` file of the editable install (`No module named 'aise'`). Do not rely on `pip install -e .` for imports: `app.py` adds `src/` to `sys.path` itself, pytest uses `pythonpath = src`, and one-off scripts need `PYTHONPATH=src`.

## Conventions
- Python 3.11+, type hints, Pydantic models for all agent outputs.
- Keep agent instructions in the agent module as a module-level `INSTRUCTIONS` string.
- Tests in `tests/` must not call the LLM. Use fake outputs.
- LLM: only `deepseek/deepseek-v4.1-flash-1017` via OpenRouter (course rule, daily budget). Never hardcode the key; never read or commit `.env` (use `.env.example`).
- Small commits with clear messages. **No AI co-author trailers** (no `Co-authored-by: Claude`, no "Generated with" lines).

## Working agreements
- **We must be able to explain it.** Both of us answer questions about the system after the presentation. Prefer the simplest solution that works; if a part cannot be explained in two sentences, simplify it or ask before building it.
- **One GitHub issue per task**, labelled with the criterion it serves (C1 to C7) and assigned to one of us. Work on a branch `<issue number>-<short-name>`, open a pull request that closes the issue, merge when CI is green. Tiny fixes may go straight to `main`.
- **`main` always passes CI.** Run `pytest` before pushing.
- Two people work in parallel: do not reformat or restructure files outside your task.

## Documentation duty (IMPORTANT: the individual reports depend on it)
Each of us writes a 6-page report on the design choices, what failed, and how we used AI to build this. Record it while working, not afterwards:

| When | Where | What |
|---|---|---|
| A design or architecture choice is made or changed | `docs/decisions.md` | New `Dn` entry (Context / Decision / Why / Consequences). Never delete: mark old ones `superseded by Dn`. |
| An agent or phase works well or badly, a limit shows up | `docs/report-notes.md` under P1 to P7 | Date, what happened, evidence (file, commit, screenshot). Record failures honestly. |
| Any task done with an AI assistant | `docs/ai-log.md` | One row: date, who, tool + mode (prompting, completion, agentic), task, what worked / failed. |
| Architecture changes (agents, tools, data flow) | `docs/architecture.md` | Keep the diagram current (needed for C4). |
| Something works that proves a grading criterion | `evidence/` | Add or update the file for that criterion and its row in `evidence/README.md`. |

**Definition of done** for every task: `pytest` passes, the docs above are updated, then commit. At the end of a session run `/log`.
If you are unsure whether something is a decision worth recording: record it, briefly.

## Grading criteria to keep in mind
C1 phases beyond coding · C2 artefacts stay aligned under change · C3 usability · C4 documented agent architecture · C5 developer connected to the code (navigate requirement ↔ diagram ↔ code) · C6 three showcases end to end · C7 artefact quality (a test must fail on an injected bug). Code generation alone earns nothing.

## Showcases (planned)
Each showcase demonstrates a different kind of change, so that together they cover C2 (requirement, design, code).

| Folder | Project | Maintenance change to demonstrate |
|---|---|---|
| `1-putzplan` (small, live demo) | *Putzplan-Roulette*: CLI that assigns flat-share chores fairly, with a hall of shame | Requirement change, propagated to design, code, tests, deployment |
| `2-wg-kasse` | *WG-Kasse*: shared expenses of a flat share, SQLite, JSON API, web front end (D31, proposed) | Design change, reflected in code and tests |
| `3-bingo` (larger) | *Buzzword-Bingo Live*: real-time multiplayer bingo for lectures, several services | Hand edit of the code, detected as drift and repaired; plus a bug ticket |

Every folder below `showcases/` appears in the UI.

The generated bingo app must run without an API key: cards come from a fixed word list, LLM-generated cards are an optional extra.
