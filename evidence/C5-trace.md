# C5 Developer connected to the code: one requirement through the trace

- **Date:** 2026-12-11, second real run of Bingo (run started 15:35 CET), model `deepseek/deepseek-v4.1-flash-1017`.
- **Showcase:** `showcases/3-bingo` (Buzzword-Bingo Live: 25 requirements, 8 use cases, 5 classes, 10 source files, 69 tests, 1 ticket).
- **Produced by:** `PYTHONPATH=src .venv/bin/python -m aise.runner demo/3-bingo.txt --fresh`. Nothing in the showcase was written by hand except the scripted hand edit `Card.reset_marks()` (step 19 of `run-log.md`).

## Steps
1. `streamlit run src/aise/ui/app.py`, pick `3-bingo` in the sidebar, open the **Trace** tab.
2. The traceability matrix lists every requirement with its use cases, classes, files and tests.
3. In "Follow a requirement, class, file or test" pick `REQ-10` ("The game service shall record every mark per player on the server ...").
4. Open the **Code** tab, pick `src/app/player_session.py`: the `Implements:` line is shown with the text of each requirement.

The same without the UI:

```python
from aise.orchestrator import Orchestrator
g = Orchestrator("3-bingo").graph
g.downstream("REQ-10")                      # requirement -> use case, classes, files, tests
g.upstream("src/app/player_session.py")     # file -> class -> requirements, ticket
g.uncovered("requirement", "test")          # requirements no test points to
```

![Trace tab with REQ-10 selected](img/bingo-trace-REQ-10.png)

## What happened

**Forward, from the requirement** ([graph](img/bingo-trace-REQ-10-graph.png)):

| From REQ-10 to | Found |
|---|---|
| use case | UC-5 "Mark a word idempotently or unmark it" (renamed by the ticket) |
| classes | CLS-GameService, CLS-PlayerSession |
| source files | `src/app/game_service.py`, `src/app/main.py`, `src/app/player_session.py`, `src/app/static/app.js` |
| tests | 13, all named `test_req_10_...`, in `tests/test_game_service.py` (7) and `tests/test_player_session.py` (6) |
| ticket | TICKET-1 (the double-tap bug) changes REQ-10 |
| diagrams | all 9 (through the two classes) |

**Backward, from the code:**
- `src/app/player_session.py` → CLS-PlayerSession → REQ-9, REQ-10, REQ-16, REQ-24, REQ-25, and TICKET-1, which changed it.
- `tests/test_player_session.py::test_req_10_repeated_mark_cannot_lose_a_bingo` → REQ-10 → TICKET-1.

**Gaps the trace reports by itself:** REQ-18 (HTTP JSON API with the standard library only) has no test; REQ-15 and REQ-17 (polling, mobile layout) are realized by no class, because the front end was not modelled (the design review flagged this as finding 4, and the run accepted only finding 1); REQ-18 to REQ-21 have no use case (non-functional).

## What did not work
1. **The file with the bug was missing from the trace.** TICKET-1's bug was in `src/app/static/app.js`: a tap on a marked square sent `unmark`. The run's trace showed only Python files, because only `# Implements:` in `.py` files was read, although the generated `app.js`, `index.html` and `style.css` carried `// Implements:`, `<!-- Implements: -->` and `/* Implements: */`. Fixed in D36. The trace of the run was then rebuilt from the same files, without the LLM: `Orchestrator("3-bingo")._relink_code()`. The table above shows the result; before, REQ-10 reached three Python files only.
2. **The ticket's link to `app.js` is still missing.** The impact analysis named `app.js`, but at ticket time the file was not in the graph, so the "changes" links go only to `player_session.py` and `game_service.py`. Neither of them changed in behaviour: the server's `mark` was already idempotent (see C7).
3. **The trace fans out through classes.** Links are class-level, not method-level: REQ-10 reaches all 9 diagrams, and `app.js` (linked to CLS-GameService) reaches 14 requirements. The graph answers "where can REQ-10 be?", not "which line implements it?".
4. **A test link is a naming convention, not a proof.** A test belongs to REQ-n when its name starts with `test_req_n_`. All 13 tests linked to REQ-10 also pass on the code before the bug fix (C7), so the trace says "REQ-10 is verified by 13 tests" while none of them would have caught the reported bug.
