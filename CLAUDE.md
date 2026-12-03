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
- LLM: only `deepseek/deepseek-v4.1-flash-1017` via OpenRouter (course rule, daily budget). Never hardcode the key; never commit `.env`.
- Small commits. Log notable AI-assisted work in `docs/ai-log.md` (needed for the individual reports).
