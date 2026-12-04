# Architecture

```mermaid
flowchart LR
    Dev((Developer)) <--> UI[Streamlit UI<br/>chat + artefact tabs]
    UI <--> O[Orchestrator<br/>phase state machine]
    O --> RA[RequirementsAgent]
    O --> DA[DesignAgent]
    O --> DR[DesignReviewer]
    O --> CA[CoderAgent]
    O --> TA[TesterAgent]
    O --> AN[TestAnalyst<br/>tool: read_file]
    O --> DE[DeployerAgent]
    O --> MA[MaintenanceAgent<br/>tools: read_file, trace]
    O --> T1[[run_pytest]]
    O --> T2[[drift check<br/>Mermaid vs AST]]
    O --> T3[[git commit as agent]]
    O --> T4[[design check<br/>Mermaid, sequences vs classes, coverage]]
    O <--> WS[(showcases/name<br/>requirements.md, design/*.mmd,<br/>src, tests, deploy, tickets)]
    O <--> TG[(trace.json<br/>REQ → UC/CLS → file → test)]
    RA & DA & DR & CA & TA & AN & DE & MA -.-> LLM{{DeepSeek v4.1 Flash<br/>via OpenRouter}}
```

## Principles
| Principle | How |
|---|---|
| Developer in control | Phases advance only on *Approve*. Every artefact is visible and editable in the UI. |
| Agents propose, orchestrator persists | Agents return Pydantic objects (structured output). Only the orchestrator writes files and updates the trace graph. |
| Traceability | IDs everywhere: `REQ-n`, `UC-n`, `CLS-Name`, `# Implements:` comments in code, `test_req_<n>_` test names. The graph is rebuilt from these annotations, so hand edits are picked up. |
| Consistency under change | Tickets (P7) get an impact analysis, then the orchestrator re-runs the affected agents in order requirements → design → code → tests → deployment, runs the tests and the drift check. |
| Deterministic checks | Running tests, detecting drift and checking the design are plain code, not LLM calls. |
| Design stays consistent | After every design change the design check runs: Mermaid structure, sequence participants and calls against the class diagram, requirement coverage. The DesignAgent gets one chance to correct; the rest is a warning for the developer. A question never changes the design. |
| Attribution | With `AISE_AUTOCOMMIT=1`, approved artefacts are committed with the producing agent as git author and an `Approved-by: developer` trailer. |
| Robust demo | All LLM answers are cached; `AISE_MOCK=1` replays them. |

## LLM choice
DeepSeek v4.1 Flash via OpenRouter: provided by the course with a daily budget, 1M token context, supports tool calls and structured outputs. The OpenAI Agents SDK is used as agent framework because it is model agnostic (OpenAI-compatible endpoint) and supports structured outputs, tools and handoffs.

## Known limits (to be extended)
- Use case diagrams are approximated with Mermaid flowcharts (Mermaid has no native use case diagram).
- Drift detection covers classes and public methods of Python code only.
