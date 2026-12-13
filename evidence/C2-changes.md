# C2 Alignment under change: three changes, one per showcase

- **Date:** 2026-12-11. Real runs with `deepseek/deepseek-v4.1-flash-1017`: Putzplan third run, WG-Kasse third run, Bingo second run.
- **Produced by:** the P7 steps of `demo/<showcase>.txt` through `aise.runner` (see each `showcases/<showcase>/run-log.md`). A ticket goes through two steps, as in the UI: the developer writes it and the MaintenanceAgent answers with an impact analysis per artefact (no file changes); "apply" then hands it to the RequirementsAgent, DesignAgent, CoderAgent, TesterAgent and DeployerAgent in that order, each on its own artefact, after which the orchestrator runs the tests, the design check and the drift check and stores the whole change as `tickets/TICKET-n.diff`.

| | Change 1 (small) | Change 2 (medium) | Change 3 (larger) |
|---|---|---|---|
| Showcase | Putzplan | WG-Kasse | Bingo |
| Kind | a new requirement | a design element (refactoring) | a hand edit of the code, then a bug ticket |
| Impact analysis | 8 s | 74 s (after a first ticket that got none) | 5 s |
| Apply | 421 s, 5 LLM calls | 100 s, 5 LLM calls | 176 s, 5 LLM calls |
| Files changed | 18 | 15 | 16 |
| Tests afterwards | 134 of 134 | 107 of 108 (108 after the wrong test was fixed) | 69 of 69 |
| Drift check afterwards | in sync | in sync | in sync |
| Ticket and diff | `showcases/1-putzplan/tickets/` | `showcases/2-wg-kasse/tickets/` | `showcases/3-bingo/tickets/` |

## Change 1 (small): a new requirement · Putzplan, third run

**Ticket (step 26):** "New requirement: a flatmate can swap their chore with another flatmate once per week; both flatmates are named in the command, and the swap is shown in the weekly table."

**Impact analysis (8 s, `tickets/TICKET-1.md`):**
| Artefact | What the MaintenanceAgent planned |
|---|---|
| requirements | new REQ-27 (`swap <a> <b>`, once per housemate per ISO week, error and unchanged file otherwise); REQ-5, REQ-7, REQ-11, REQ-14, REQ-20 to be extended; "consider whether to relax REQ-6/REQ-16" |
| design | UC-12; `swap_chores` on ChoreService, swap bookkeeping on ChoreState and Assignment, a CLI verb; new `seq_swap_chores.mmd`; `seq_show_assignments.mmd` extended |
| code | `chore_cli.py`, `chore_service.py`, `chore_state.py`, `assignment.py`, `state_store.py`, `errors.py`, `main.py`; the planner stays untouched because a swap edits assignments instead of re-planning |
| tests | successful swap, every rejection with a byte-identical JSON file, second swap in the same week, a new week, the marker surviving a reload |
| deployment | document the command; old JSON files without the swap marker must still load |

It also asked six questions (per housemate or per pair? only the current week? what if a chore is already done? removed housemates?).

**Apply (step 27, 421 s, 5 LLM calls):**
- requirements: REQ-27 as planned, REQ-28 added (a swap is an explicit exception to the fairness rule; later counts follow the new holder), REQ-5 reworded.
- design: UC-12, `seq_swap_chores.mmd`, `swap_chores`, `swapped_this_week`, `record_swap`, `swap_current_week_assignments`, `Assignment.set_housemate` in the class diagram; three other sequence diagrams updated.
- code: the five classes above; the CLI help lists `swap A B`.
- tests: `tests/test_swap_chores.py` with 28 tests (`test_req_27_...`, `test_req_28_fairness_counts_follow_the_post_swap_holder`, `test_req_11_a_file_without_swap_markers_still_loads_and_allows_a_swap`, ...), one change in `tests/test_storage.py`.
- deployment: `run.sh` shows a swap example; the Dockerfile's volume moved from `/app` to `/data`.
- **134 passed, 0 failed; design and code in sync.** In the trace REQ-27 now leads to UC-12, 4 classes, 8 source files and 13 tests.

**Where it went wrong:**
1. **Nobody answered the questions.** The script applied the ticket at once, so the agents chose: one swap per housemate per week, current week only, removed housemates rejected. The choices are sensible and written down as testable rules in REQ-27, but they were the agent's, not the developer's. REQ-28 was not asked for. In the UI the developer would answer first; the tool lets them skip it.
2. **The analysis named files that do not exist** (`tests/test_chore_cli.py`, `tests/test_state_store.py`, `README.md`, `CHANGELOG.md`). The agents that applied it put the tests into a new `test_swap_chores.py` and the documentation into `run.sh`, so no harm was done, but the plan was partly invented.
3. **An unrelated change came along.** The DeployerAgent moved the Docker volume from `/app` to `/data`. It is an improvement (a host folder mounted over `/app` hides the program), but it is not part of the ticket.
4. **The trace did not record that REQ-27 came from TICKET-1:** the ticket was linked only to ids that existed when it was analysed. Fixed for later tickets in D39.

## Change 2 (medium): a design change · WG-Kasse, third run

**Ticket (step 24):** "Design change: move the settle-up computation into its own class SettlementCalculator with a method suggest_transfers(balances) that returns the fewest transfers; the class that computes the balances delegates to it. Update the class and sequence diagrams, the code and the tests."

**First attempt, TICKET-1 (16:56 CET):** the MaintenanceAgent returned an empty analysis, twice (3 requests, 22k tokens in, 281 out), so there was nothing to apply. The tool said so and offered to analyse again or to discard; it did not pretend to have a plan. Our reading of the cause: the agent had to fetch the code with file tools instead of getting it in its prompt, and ended without an answer. After D38 (no tools; the whole design, all code and the traceability matrix in the prompt) we discarded TICKET-1 (the UI's Discard button) and ran steps 24 to 26 again at 17:03 CET.

**Impact analysis, TICKET-2 (74 s, `tickets/TICKET-2.md`):**
| Artefact | What the MaintenanceAgent planned |
|---|---|
| requirements | no change, **if** "fewest transfers" means the existing greedy matching of REQ-18 (at most n−1 transfers); if it means an optimal minimum, REQ-18 must change first |
| design | new CLS-SettlementCalculator realizing REQ-18; BalanceService holds one and delegates; keep SettleUpService as a thin façade **or** remove it and let ApiRouter call BalanceService; `classes.mmd`, `components.mmd`, only `seq_view_dashboard.mmd` of the sequence diagrams |
| code | new `settlement_calculator.py` with the greedy logic moved out of SettleUpService; `services.py`, `app_server.py`, `api_router.py`; `GET /api/settle-up` keeps its response shape |
| tests | move the three REQ-18 tests to the new class; new tests for "at most n−1 transfers", "all balances zero" and the delegation; update the wiring tests |
| deployment | none: no new dependency, no schema, port or API change |

Its two questions are the two real ambiguities of the ticket: does "fewest" mean the greedy result or an optimal one, and should SettleUpService stay? The first goes back to P1: the developer asked for a settle-up that "suggests the fewest transfers", and the RequirementsAgent wrote the greedy matching into REQ-18 with the assumption that "a globally minimal number of transfers is not guaranteed in pathological cases". The MaintenanceAgent noticed that the ticket repeats the developer's word, not the requirement's.

**Apply (step 25, 100 s, 5 LLM calls; diff in `tickets/TICKET-2.diff`, 744 lines):**
- requirements: unchanged, and the RequirementsAgent said why ("a design/code refactoring with no requirement-level behaviour change"). The tool marks this with ⚠️ because it cannot tell a correct "no change" from a missed one.
- design: CLS-SettlementCalculator in the class and component diagrams; CLS-SettleUpService removed; in `seq_view_dashboard.mmd` ApiRouter now calls `BalanceService.suggest_transfers()`, which calls `SettlementCalculator.suggest_transfers(balances)`. The DesignAgent answered the open question itself and wrote the reason into `design/rationale.md` ("it would only forward to BalanceService.suggest_transfers()").
- code: the greedy loop moved unchanged into `SettlementCalculator.suggest_transfers`; `BalanceService.suggest_transfers()` delegates; `ApiRouter` and `AppServer` rewired.
- tests: 6 new test functions (102 → 108 tests), three test files rewired from SettleUpService to the new class.
- **107 passed, 1 failed; design and code in sync.**

**The failing test is wrong, not the code.** `test_req_18_settle_up_endpoint_uses_calculator_transfer_shape`, new in this ticket, books a pizza for 10.00 paid by Anna and shared by Anna, Ben and Chiara, and expects Anna to receive 6.67. REQ-10 gives the remainder Rappen to the first name alphabetically, so Anna's share is 3.34, she is owed 6.66, and the code transfers 3.33 from Ben and 3.33 from Chiara. Another generated test in the same suite asserts exactly these shares (`test_expenses_and_settlements.py`: Anna 334, Ben 333, Chiara 333). We checked this by hand on the run's files, without the LLM. The refactoring itself kept the behaviour: the three REQ-18 tests from before the ticket, now pointed at the new class, pass, and so do the other 104 tests.

**Where it went wrong:**
1. **The tool cannot tell a wrong test from a broken change.** It reports "1 failed" and stops; the developer has to find out that the TesterAgent miscalculated a rounding rule it had tested correctly elsewhere. In P5 the TestAnalyst does exactly this; after a ticket the script did not run it. Run later in the UI (2026-12-13), the TestAnalyst rewrote the wrong test, and WG-Kasse is at 108 of 108.
2. **Nobody answered the questions,** as in change 1. This time the DesignAgent made the choice and wrote the reason down, which is the better case, but the developer was not asked.
3. **The DeployerAgent changed deployment files although the analysis said none were needed:** comments in the Dockerfile and `run.sh`, and a new `docker-compose.yml`. Nothing breaks, but none of it belongs to the ticket.
4. **The trace links the ticket to the wrong ids.** TICKET-2 "changes" REQ-1, REQ-2, REQ-3 and REQ-27, because the analysis listed them in its "no deployment change" row, but not CLS-SettlementCalculator or `settlement_calculator.py`, which it created. The second half is fixed in D39; the first is still open.

## Change 3 (larger): a hand edit of the code, then a bug ticket · Bingo, second run

### 3a Hand edit, detected as drift
| Step (`run-log.md`) | What happened |
|---|---|
| 19 `hand-edit reset_marks` | The developer adds a method `Card.reset_marks()` in `src/app/card.py` by hand (in the UI: Code tab, "Edit by hand"). |
| 20 `drift` | No LLM: "Card: methods only in code: reset_marks". |
| 21 `sync-design` | The DesignAgent adds `Card.reset_marks()` to `design/classes.mmd` and changes nothing else. It also says that the method is unused and a no-op, and asks whether it should get behaviour, a use case and a sequence diagram, instead of inventing them. |
| 22 `drift` | "Design and code are in sync." |

### 3b Bug ticket: "a player who marks the same word twice gets the field unmarked again"
- **Impact analysis (step 23, 5 s):** names REQ-9, REQ-10, REQ-25; UC-5, CLS-PlayerSession, `seq_mark_word.mmd`; `player_session.py`, `game_service.py`, `static/app.js`; four kinds of regression tests; no deployment change. It also asks whether the toggle could be intended ("If the intended behaviour is actually a deliberate toggle gesture ... tell me").
- **Apply (step 24, 176 s, 5 LLM calls):** requirements REQ-9, REQ-10, REQ-25 reworded (idempotent mark, unmark only by the explicit action); UC-5 renamed "Mark a word idempotently or unmark it"; `seq_mark_word.mmd` got an "already marked" branch; `app.js` no longer sends `unmark` when a marked square is tapped; 16 new tests; **69 passed, 0 failed**; drift: in sync. The whole change is `tickets/TICKET-1.diff` (1958 lines).

### Where propagation went wrong
1. **The fix landed in the right file, the tests did not.** The server's `PlayerSession.mark` was already idempotent (`self.marks.add(word)`); its diff is docstrings only. The bug was `toggleWord()` in `app.js`, which sent `unmark` for a marked word. 14 of the 16 new tests are server tests that also pass on the buggy code; only the 2 front-end checks fail there (C7). We checked this by reverse-applying `TICKET-1.diff` to the code only and running the 69 tests: 67 pass, 2 fail.
2. **Far more changed than needed.** `app.js` was rewritten (347 lines out, 549 in), `index.html` and `style.css` restyled, and the DeployerAgent added a health check and comments to the Dockerfile, although its own analysis said "No configuration or infrastructure change". One cause: no agent saw the front-end code in its prompt, so the CoderAgent rewrote `app.js` from the design. Fixed in D38 (every source file is in the agents' context).
3. **The log said "tests updated (TestRunner)"**, naming the runner instead of the TesterAgent; fixed in D35.
4. **The trace missed `app.js`** until D36 (C5).

## What the three changes show
- **Propagation works end to end in all three:** one sentence led to consistent changes in requirements (where needed), diagrams, code, tests and deployment, a green or nearly green suite, and a clean drift check, in 2 to 7 minutes.
- **The impact analysis is the most useful step.** All three found the right artefacts and asked the right questions; two of them named an ambiguity we had not seen when writing the ticket (fewest vs. greedy; toggle vs. bug).
- **The weak spot is scope.** In every change at least one agent changed something nobody asked for, most often the DeployerAgent. The diff per ticket makes this visible, but nothing stops it.
- **Green tests are not proof.** Change 3 was green with tests that do not test the bug; change 2 was red because of a wrong test. The developer still has to read the tests that come with a change.
