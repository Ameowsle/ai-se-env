# aise: AI-assisted Software Engineering Environment

Course project for *Coding with AI* (University of St. Gallen, WS 2026). Group: Sebastian & Amelia.

A multi-agent system, powered by an LLM, that accompanies a developer through all phases of a software project. The developer stays in control: every phase produces visible artefacts that can be discussed, edited and approved before the next phase starts.

| Phase | Agent | Artefact |
|---|---|---|
| P1 Requirements | RequirementsAgent | `requirements.md` (asks clarifying questions first) |
| P2 Design | DesignAgent | Mermaid UML in `design/` |
| P3 Refinement | DesignAgent + DesignReviewer | updated diagrams, review findings |
| P4 Code | CoderAgent | `src/` |
| P5 Testing | TesterAgent (tool: `run_pytest`) | `tests/`, test report |
| P6 Deployment | DeployerAgent | `deploy/` (Dockerfile, compose, run script) |
| P7 Maintenance | MaintenanceAgent + drift check | `tickets/`, propagated changes |

All artefacts are linked in a traceability graph (`trace.json`): requirement → use case / class → code → test. See [docs/architecture.md](docs/architecture.md).

## Setup
```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -e .
cp .env.example .env        # add the OpenRouter key
pytest                      # offline tests of the environment
streamlit run src/aise/ui/app.py
```

## LLM
`deepseek/deepseek-v4.1-flash-1017` via OpenRouter (provided by the course, daily budget). Agents are built with the OpenAI Agents SDK, which works with any OpenAI-compatible endpoint.

Every LLM answer is cached in `.cache/llm/`. With `AISE_MOCK=1` the environment replays cached answers only, so a demo works without network or budget.

## Showcases
| Showcase | Size | Folder | Status |
|---|---|---|---|
| Putzplan-Roulette (flat-share chore roulette, CLI) | small | `showcases/1-putzplan` | planned |
| tbd | medium | `showcases/2-medium` | open |
| Buzzword-Bingo Live (real-time, several services) | larger | `showcases/3-bingo` | planned |

Every folder below `showcases/` appears in the UI.

## Where to find what
| | |
|---|---|
| Architecture: agents, tools, artefact flow | [docs/architecture.md](docs/architecture.md) |
| Design decisions, including changed ones | [docs/decisions.md](docs/decisions.md) |
| Evidence per grading criterion | [evidence/README.md](evidence/README.md) |
| How we used AI to build this | [docs/ai-log.md](docs/ai-log.md) |
| Assignment | [docs/course/](docs/course/requirements-summary.md) |
