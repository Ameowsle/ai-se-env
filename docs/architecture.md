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
    O --> AN[TestAnalyst]
    O --> DE[DeployerAgent]
    O --> MA[MaintenanceAgent]
    O --> T1[[run_pytest]]
    O --> T2[[drift check<br/>Mermaid vs AST]]
    O --> T3[[git commit as agent]]
    O --> T4[[design check<br/>Mermaid, sequences vs classes, coverage]]
    O --> T5[[code check<br/>syntax, Implements lines, drift]]
    O --> T6[[deployment check<br/>COPY paths, bash -n, start run.sh]]
    O --> T7[[bug injector<br/>flip one operator, run tests]]
    O <--> WS[(showcases/name<br/>requirements.md, design/*.mmd,<br/>src, tests, deploy, tickets + diffs)]
    O <--> TG[(trace.json<br/>REQ → UC/CLS → file → test)]
    O --> LOG[(llm_calls.jsonl, run-log.md)]
    RUN[Demo runner<br/>demo/*.txt] --> O
    RA & DA & DR & CA & TA & AN & DE & MA -.-> LLM{{DeepSeek v4.1 Flash<br/>via OpenRouter}}
```

The UI and the demo runner call the same `Orchestrator` methods. The runner replays a script of developer steps
(type a message, press a button), so a showcase can be produced and recorded without clicking through the UI.

## Principles
| Principle | How |
|---|---|
| Developer in control | Phases advance only on *Approve*. Every artefact is visible and editable in the UI. |
| Agents propose, orchestrator persists | Agents return Pydantic objects (structured output). Only the orchestrator writes files and updates the trace graph. |
| Traceability | IDs everywhere: `REQ-n`, `UC-n`, `CLS-Name`, `# Implements:` comments in code, `test_req_<n>_` test names. The graph is rebuilt from these annotations, so hand edits are picked up. |
| Consistency under change | Tickets (P7) get an impact analysis, then the orchestrator re-runs the affected agents in order requirements → design → code → tests → deployment, runs the tests and the drift check. |
| Deterministic checks | Running tests, detecting drift and checking the design are plain code, not LLM calls. |
| Design stays consistent | After every design change the design check runs: Mermaid structure, sequence participants and calls against the class diagram, requirement coverage. The DesignAgent gets one chance to correct; the rest is a warning for the developer. A question never changes the design. |
| Check, correct once, then warn | The same loop for code (parses, `# Implements:` lines, drift against the class diagram) and deployment (referenced files exist, `run.sh` parses, the app starts). Drift is sent back only when the code has to follow the design; otherwise the developer chooses the direction. |
| Tests that can catch bugs | The bug injector flips one operator in the generated code and runs the tests; the bug stays until the TestAnalyst's fix or an undo. A mutation check of 10 bugs gives each showcase a test-quality number. |
| Maintenance is traceable | A ticket keeps its impact analysis, the developer's answers, the log of what each agent changed and a diff of all artefacts (`tickets/TICKET-n.diff`). |
| Attribution | With `AISE_AUTOCOMMIT=1`, approved artefacts are committed with the producing agent as git author and an `Approved-by: developer` trailer. |
| Robust demo | All LLM answers are cached; `AISE_MOCK=1` replays them, `AISE_MOCK=auto` replays recorded steps and calls the model for new ones (D34). |
| Files in the prompt, no agent tools | Every agent gets what it needs in its prompt (requirements, design, code, tests). With tools, DeepSeek returned empty structured answers (D33). |

## LLM choice
DeepSeek v4.1 Flash via OpenRouter: provided by the course with a daily budget, 1M token context, supports tool calls and structured outputs. The OpenAI Agents SDK is used as agent framework because it is model agnostic (OpenAI-compatible endpoint) and supports structured outputs, tools and handoffs.

## Known limits (to be extended)
- Use case diagrams are approximated with Mermaid flowcharts (Mermaid has no native use case diagram).
- Drift detection covers public classes and methods of Python code only (not attributes, not calls).
- Injected bugs are single operator flips; logic that is missing entirely is not simulated.
- The deployment check starts `deploy/run.sh` for 20 s; it cannot tell a slow setup from a running server.
- Diagrams are rendered by Mermaid from a CDN, so the UI needs network to show them.
- Only Python files are traced: a front end file (e.g. Bingo's `player.html`, fixed by a ticket on 2026-12-11) has no link to its requirement.
- The whole code goes into the TestAnalyst's and MaintenanceAgent's prompts; a large project would need the trace graph to select files.
