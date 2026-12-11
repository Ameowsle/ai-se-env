# AI log

How we used AI tools to build the environment (input for the individual reports, section "Which AI tools did you use, in which interaction mode, for which tasks").

| Date | Who | Tool + mode | Task | What worked / what failed |
|---|---|---|---|---|
| 2026-12-03 | Amelia | Claude Code (agentic) | Repo scaffold: orchestrator, agents, trace graph, drift check, UI, tests | Scaffold and 8 offline tests worked first time; DeepSeek smoke test: asked 5 clarifying questions, then produced 21 requirements |
| 2026-12-03 | Amelia | Claude Code (agentic) | Documentation duty in CLAUDE.md, decision log, report notes, slash commands | Worked; needs discipline to run `/log` at the end of each session |
| 2026-12-03 | Amelia | Claude Code (agentic) | Assignment summary, evidence index, CI workflow, showcase plan | Worked; summary written from the PDF, to be checked against it |
| 2026-12-03 | Amelia | Claude Code (agentic) | Issue 1: design check, single correction, question guard, review findings, directional trace, UI and 23 new offline tests | Worked offline; real LLM run blocked by the daily budget. The assistant found and fixed a logic bug in its own earlier trace code |
| 2026-12-04 | Amelia | Claude Code (agentic) | Code review of the issue 1 work, then fixes for the 8 important findings with 7 new offline tests | The review found defects that 31 green tests had missed. Fixes worked offline (38 tests). 7 smaller findings left open; still no run against the real model |
| 2026-12-04 | Amelia | Claude Code (agentic) | The 7 smaller review findings: class parser, bracket count, shortened problem list, ticket links, rationale, test guard; 5 new offline tests | Worked offline (43 tests). The guard was checked with a throwaway test that makes an unscripted call |
| 2026-12-10 | Basti | Claude Code (agentic, cloud session, Opus 5.5) | P4 to P7 hardening (code and deployment checks, ticket follow-ups and diffs, bug injection, LLM call log), demo runner and scripts for the three showcases, UI rework, 33 new offline tests | Worked offline (76 tests). The assistant's own tests exposed a stale-bytecode bug; a browser check it ran found three UI bugs the AppTest tests missed. Still no run against the real model: the cloud session has no OpenRouter key |
| 2026-12-11 | Basti | Claude Code (agentic, cloud session plus Remote Control on the Mac, Opus 5.5) | First real runs of the three showcases, diagnosis of what broke, fixes D32 to D34 with 8 new offline tests | The runs "succeeded" (exit 0) but only WG-Kasse showed real results: the assistant read the run logs instead of the exit code and found 7 defects, 3 of them only visible with the real model (client reused across event loops, empty structured answer, endless questions). 85 offline tests |
