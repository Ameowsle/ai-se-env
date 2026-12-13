# Architecture

```mermaid
flowchart LR
    Dev((Developer)) <--> UI[Streamlit UI<br/>chat + artefact tabs]
    RUN[Demo runner<br/>demo/*.txt] --> O
    UI <--> O[Orchestrator<br/>phase state machine,<br/>only writer of artefacts]
    O --> RA[RequirementsAgent]
    O --> DA[DesignAgent]
    O --> DR[DesignReviewer]
    O --> CA[CoderAgent]
    O --> TA[TesterAgent]
    O --> AN[TestAnalyst]
    O --> DE[DeployerAgent]
    O --> MA[MaintenanceAgent]
    RA -. submit_requirements .-> K1[[completeness check]]
    DA -. submit_design .-> K2[[design check<br/>Mermaid, sequences vs classes, coverage]]
    CA -. submit_code .-> K3[[code check<br/>syntax, Implements lines, drift]]
    TA -. submit_tests .-> K4[[test check<br/>names, pytest collects and starts]]
    AN -. submit_analysis .-> K5[[pytest with the fix<br/>in a sandbox copy]]
    DE -. submit_deployment .-> K6[[deployment check<br/>COPY paths, bash -n, CMD]]
    MA -. submit_impact_analysis .-> K7[[placeholder check]]
    O --> K2 & K3 & K6
    O --> T1[[run_pytest]]
    O --> T2[[drift check<br/>Mermaid vs AST]]
    O --> T3[[git commit as agent]]
    O --> T7[[bug injector<br/>flip one operator, run tests]]
    O <--> WS[(showcases/name<br/>requirements.md, design/*.mmd,<br/>src, tests, deploy, tickets + diffs,<br/>README.md)]
    O <--> TG[(trace.json<br/>REQ → UC/CLS → file → test)]
    O --> LOG[(llm_calls.jsonl, run-log.md)]
    RA & DA & DR & CA & TA & AN & DE & MA -.-> LLM{{DeepSeek v4.1 Flash<br/>via OpenRouter}}
```

The UI and the demo runner call the same `Orchestrator` methods. The runner replays a script of developer steps
(type a message, press a button), so a showcase can be produced and recorded without clicking through the UI.

## Agents and their tools
The orchestrator decides which agent runs, with which context, and writes what the agent hands in. The agent decides
what to propose, and checks it itself: it hands its answer in through its submit tool, which runs the check of the
phase and returns the problems; the agent fixes them and hands in once more (D40). The tools check, they never write.

| Agent | Phase | Tool | What the tool checks |
|---|---|---|---|
| RequirementsAgent | P1, tickets | `submit_requirements` | a message for the developer, one requirement or more per numbered point, unique ids, no current requirement left out unless the developer named it (D45) |
| DesignAgent | P2, P3, tickets, drift repair | `submit_design` | the design check on the merged design: Mermaid structure, sequence participants and calls against the class diagram, every requirement realized. A question (`action: answer`) passes at once and changes nothing. |
| DesignReviewer | P2, P3 | none | produces findings, not an artefact |
| CoderAgent | P4, tickets, drift repair | `submit_code` | on a sandbox copy with the proposed files: the code parses, every file has `# Implements:`, and (when the code has to follow the design) no drift against the class diagram |
| TesterAgent | P5, tickets | `submit_tests` | on a sandbox copy: there are tests, they parse, they are named `test_req_<n>_...`, every functional must requirement has a test (D49), pytest collects and starts them. A failing assertion is no problem: it may have found a bug. |
| TestAnalyst | P5 | `submit_analysis` | runs the tests with the proposed fix on a sandbox copy and reports what still fails |
| DeployerAgent | P6, tickets | `submit_deployment` | on a sandbox copy: `COPY` sources and compose paths exist, scripts parse, a start command, `python3` instead of `python` |
| MaintenanceAgent | P7 | `submit_impact_analysis` | a plan or a question, descriptions and ids that are not placeholders |

Rules of the loop: at most two answers per run (`tool_choice=required`; the run stops after an accepted answer or
the second one). No agent has a tool to read files: everything it needs is in its prompt, because read tools led to
loops and broken answers with DeepSeek (D37, D38). If the tool run gives no usable answer, the agent answers without
a tool and the orchestrator runs the same check and asks once more. `AISE_SELF_CHECK=0` switches the tools off.

## Principles
| Principle | How |
|---|---|
| Developer in control | Phases advance only on *Approve*. Every artefact is visible and editable in the UI. |
| Agents propose, orchestrator persists | Agents hand in Pydantic objects through their submit tool. Only the orchestrator writes files and updates the trace graph. |
| Agents check themselves | Each agent that produces an artefact runs the check of its phase through its submit tool and fixes what it reports, at most twice. The orchestrator checks again after writing. |
| Traceability | IDs everywhere: `REQ-n`, `UC-n`, `CLS-Name`, `# Implements:` comments in code, `test_req_<n>_` test names. The graph is rebuilt from these annotations, so hand edits are picked up. |
| Consistency under change | Tickets (P7) get an impact analysis, then the orchestrator re-runs the affected agents in order requirements → design → code → tests → deployment, runs the tests and the drift check. |
| Deterministic checks | Running tests, detecting drift and checking the design are plain code, not LLM calls. |
| Design stays consistent | After every design change the design check runs: Mermaid structure, sequence participants and calls against the class diagram, requirement coverage. The DesignAgent sees the problems through `submit_design` and gets one more answer; the rest is a warning for the developer. A question never changes the design. |
| Check, correct once, then warn | The same loop (inside the agent's submit tool) for code (parses, `# Implements:` lines, drift against the class diagram) and deployment (referenced files exist, `run.sh` parses, the app starts). Drift is sent back only when the code has to follow the design; otherwise the developer chooses the direction. |
| Approvals can go out of date | Each approved phase keeps a fingerprint of what it was built from. When that changes, the phase strip shows ⚠ and the developer generates again or approves again (D48). |
| Gaps are declared, not hidden | The agents know what aise can build. The CoderAgent and TesterAgent name requirements they could not meet or test; these do not count as verified until the agent names them as resolved (D47, D50). |
| Generated code is not trusted | Tests and run scripts run without our API key and settings (D44). |
| The deployment is tried out | "Run Docker check" (D43, developer's button, no LLM) builds the images, starts an isolated copy of the stack, asks the app over HTTP and removes everything. The result is shown to the developer; it is not a gate. |
| Tests that can catch bugs | The bug injector flips one operator in the generated code and runs the tests; the bug stays until the TestAnalyst's fix or an undo. A mutation check of 10 bugs gives each showcase a test-quality number. |
| Maintenance is traceable | A ticket keeps its impact analysis, the developer's answers, the log of what each agent changed and a diff of all artefacts (`tickets/TICKET-n.diff`). |
| Attribution | With `AISE_AUTOCOMMIT=1`, approved artefacts are committed with the producing agent as git author and an `Approved-by: developer` trailer. |
| Robust demo | All LLM answers are cached; `AISE_MOCK=1` replays them. |

## LLM choice
DeepSeek v4.1 Flash via OpenRouter: provided by the course with a daily budget, 1M token context, supports tool calls and structured outputs. The OpenAI Agents SDK is used as agent framework because it is model agnostic (OpenAI-compatible endpoint) and runs the tool loop (tool calls, `tool_choice`, a custom stop rule). Handoffs are not used: the orchestrator, not the model, decides which agent runs next, so the phase order and the approval gates stay deterministic.

## Known limits (to be extended)
- Use case diagrams are approximated with Mermaid flowcharts (Mermaid has no native use case diagram).
- Drift detection covers public classes and methods of Python code only (not attributes, not calls).
- Injected bugs are single operator flips; logic that is missing entirely is not simulated.
- "Start the app" runs `deploy/run.sh` for 20 s; it cannot tell a slow setup from a running server. The Docker check (D43) can, but it asks only one path of the app and needs Docker to be running.
- Diagrams are rendered by Mermaid from a CDN, so the UI needs network to show them.
- The submit tools carry the whole answer as tool arguments; a second answer repeats all of it (the same cost as the orchestrator's correction call before D40).
- The checks behind the tools are as good as the checks themselves: an agent optimises for passing them (D35).
