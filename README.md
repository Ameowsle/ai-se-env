# aise: AI-assisted Software Engineering Environment

Course project for *Coding with AI* (University of St. Gallen, WS 2026). Group: Sebastian & Amelia.

A multi-agent system, powered by an LLM, that accompanies a developer through all phases of a software project. The developer stays in control: every phase produces visible artefacts that can be discussed, edited and approved before the next phase starts.

| Phase | Agent (and its tool) | Artefact |
|---|---|---|
| P1 Requirements | RequirementsAgent (`submit_requirements`) | `requirements.md` (asks clarifying questions first) |
| P2 Design | DesignAgent (`submit_design`) | Mermaid UML in `design/` |
| P3 Refinement | DesignAgent + DesignReviewer (the review is offered in P2 and P3) | updated diagrams, review findings |
| P4 Code | CoderAgent (`submit_code`) | `src/` |
| P5 Testing | TesterAgent (`submit_tests`), TestAnalyst (`submit_analysis`, runs the tests with its fix) | `tests/`, test report |
| P6 Deployment | DeployerAgent (`submit_deployment`) | `deploy/` (Dockerfile, compose, run script); `README.md` of the project with how to start and test it (D54) |
| P7 Maintenance | MaintenanceAgent (`submit_impact_analysis`) + drift check | `tickets/` with impact analysis and diff, changes applied one artefact at a time (D53) |

Deterministic tools (no LLM) check every step: the design check (P2/P3), the code check (P4), the bug injector and
mutation check (P5), the deployment check, a start of the app and a Docker check (P6), and the drift check (P4 to P7).
"Run and open" (P6, P7) starts the generated app in the background and opens it in the browser.
Each agent hands its answer in through a submit tool that runs the check of its phase and gives it the problems
back, so the agent can fix them before the developer sees the result (D40).

All artefacts are linked in a traceability graph (`trace.json`): requirement → use case / class → code → test. See [docs/architecture.md](docs/architecture.md).

## Setup
```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -e .
cp .env.example .env        # add the OpenRouter key
pytest                      # offline tests of the environment
streamlit run src/aise/ui/app.py
```

## Using it
The UI shows the current phase, the agent in charge and what to do next. The main action of a phase is one click
("Create the design", "Generate code", ...); questions and change requests go into the chat; every artefact can be
edited in its tab; **Approve** moves on. The Trace tab follows a requirement to its use cases, classes, code and
tests and back. In P7, paste a ticket, answer the agent's questions, then apply it.

## Demo runner
A showcase can also be produced without clicking, from a script with one developer step per line
(see `demo/*.txt` and `src/aise/runner.py`):
```bash
PYTHONPATH=src python -m aise.runner demo/1-putzplan.txt --fresh       # real model, records every answer
PYTHONPATH=src python -m aise.runner demo/1-putzplan.txt --from N      # resume at step N (e.g. after the budget ran out)
AISE_MOCK=1 PYTHONPATH=src python -m aise.runner demo/1-putzplan.txt --fresh   # replay, no LLM
```
Each run writes `showcases/<name>/run-log.md` (every step and reply), `stats.json` and `llm_calls.jsonl`.

## LLM
`deepseek/deepseek-v4.1-flash-1017` via OpenRouter (provided by the course, daily budget). Agents are built with the OpenAI Agents SDK, which works with any OpenAI-compatible endpoint.

Every LLM answer is cached in `.cache/llm/`. With `AISE_MOCK=1` the environment replays cached answers only, so a demo works without network or budget.

## Showcases
| Showcase | Size | Folder | Status |
|---|---|---|---|
| Putzplan-Roulette (flat-share chore roulette, CLI) | small | `showcases/1-putzplan` | recorded run P1 to P7, 2026-12-11 (`demo/1-putzplan.txt`) |
| WG-Kasse (shared expenses, SQLite, web front end) | medium | `showcases/2-wg-kasse` | recorded run P1 to P7, 2026-12-11 (`demo/2-wg-kasse.txt`) |
| Buzzword-Bingo Live (real-time, several services) | larger | `showcases/3-bingo` | recorded run P1 to P7, 2026-12-11 (`demo/3-bingo.txt`) |

Every folder below `showcases/` appears in the UI.

## Where to find what
| | |
|---|---|
| Architecture: agents, tools, artefact flow | [docs/architecture.md](docs/architecture.md) |
| Design decisions, including changed ones | [docs/decisions.md](docs/decisions.md) |
| Evidence per grading criterion | [evidence/README.md](evidence/README.md) |
| How we used AI to build this | [docs/ai-log.md](docs/ai-log.md) |
| Assignment | [docs/course/](docs/course/requirements-summary.md) |
