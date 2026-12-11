# Evidence

What we can actually show for each grading criterion. A row counts as `done` only when someone else could reproduce it from the file it points to.

Rules:
- One file per criterion, named `C<n>-<topic>.md`, created when the evidence exists (not before).
- Each file states: date, showcase, the exact steps, what happened, and what did **not** work. Screenshots go to `evidence/img/`.
- Evidence comes from real runs of the environment with the LLM, never from hand-written artefacts.

| | Criterion | What we will show | Where | Status |
|---|---|---|---|---|
| C1 | Phases beyond coding | Putzplan-Roulette from a one-line description through P1 to P7: questions asked, diagrams, tests running, deployment started | [C1-end-to-end.md](C1-end-to-end.md), `showcases/1-putzplan/run-log.md` | done: all three showcases ran P1 to P7 with the real model on 2026-12-11 (run logs); C1 file covers the first P1 to P3 run |
| C2 | Alignment under change | A new requirement (Putzplan), a design change (WG-Kasse), a hand edit plus a bug ticket (Bingo): ticket, impact analysis, changed files, diff, tests and drift afterwards | [C2-alignment.md](C2-alignment.md), `showcases/*/tickets/` | done (2026-12-11) |
| C3 | Usability | The developer's path through the UI, what we changed after trying it ourselves | `C3-workflow.md`, live demo | open |
| C4 | Agent architecture | Agents, tools, LLM and artefact flow | [docs/architecture.md](../docs/architecture.md) | draft |
| C5 | Developer connected to the code | One requirement followed to its use case, class, source file and test in the Trace tab, and back from a file to its requirement | `C5-trace.md`, `showcases/*/trace.json` | open |
| C6 | End to end and scalability | Small, medium and larger side by side: requirements, classes, files, tests, LLM calls, manual interventions, what broke | [C6-scaling.md](C6-scaling.md), `showcases/*/stats.json` | done (2026-12-11) |
| C7 | Artefact quality | A real bug found by generated tests, injected bugs caught, analysed and fixed, mutation scores with the bugs no test catches | [C7-quality.md](C7-quality.md), `showcases/*/tests/mutation-report.md` | done for tests (2026-12-11); critique of sample requirements and diagrams still open |

## How the evidence is produced
`PYTHONPATH=src python -m aise.runner demo/<showcase>.txt --fresh` takes a showcase through P1 to P7 with the real
model and writes `showcases/<showcase>/run-log.md`: every developer step, the agent's reply, the duration and the LLM
calls. The evidence files quote and comment that log (C1, C2, C6), `tests/mutation-report.md` (C7) and
`tickets/TICKET-n.diff` (C2). Screenshots of the UI go to `evidence/img/`.

## Already observed
- 2026-12-03, P1: "I want a simple to-do app" led to 5 clarifying questions and no requirements; after the answers, 21 testable requirements. Details in [docs/report-notes.md](../docs/report-notes.md). Not yet a showcase run.
- 2026-12-04, P1 to P3: Putzplan-Roulette from one sentence to 34 requirements and 11 diagrams with the real model, including a why question, an alternative, a rename and an accepted review finding. Two defects of our own environment found and fixed on the way. Steps, times and failures in [C1-end-to-end.md](C1-end-to-end.md).
